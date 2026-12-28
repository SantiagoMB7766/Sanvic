"""Descriptive workload for a *closed* assisted campaign, never model accuracy."""

from collections import Counter, defaultdict
from hashlib import sha256

from .campaign import Gate, digest, load_json
from .review import MAX_EXPORT, POSITIVE, validate


def _ratio(count: int, total: int) -> float | None:
    return count/total if total else None


def workload(review: bytes, trusted_sha256: str, *, gate: Gate) -> dict:
    """Require the sealed review, not live drafts. The host checks permitted use.

    The manual baseline is deliberately absent. Same-exposure acceptance is
    not detector quality; a reviewed addition can also be a duplicate recovery.
    """
    gate()
    if (type(review) is not bytes or not 0 < len(review) <= MAX_EXPORT
            or sha256(review).hexdigest() != trusted_sha256):
        raise ValueError("Wrong review version")
    doc = load_json(review)
    if (doc["schema"] != "sanvic-autolabel-review-v1" or doc["assisted"] is not True
            or doc["partition"] != "train" or doc["adjudication"] is not None
            or not doc["items"] or digest(doc["plan"]) != doc["campaign"]
            or doc["batch"] != doc["plan"]["batch"]):
        raise ValueError("Not a sealed assisted review")
    totals: Counter = Counter()
    by_condition: dict[str, Counter] = defaultdict(Counter)
    per_image = []
    for i, (entry, image) in enumerate(zip(doc["items"], doc["plan"]["items"], strict=True)):
        gate()
        machine, row = entry["prediction"], entry["row"]
        if (entry["image"] != dict(image, session_id=f"frame-{i:04d}")
                or not row["done"] or entry["rev"] < 1 or machine["index"] != i
                or machine["campaign"] != doc["campaign"] or digest(machine) != entry["machine"]
                or machine["pixels"] != image["bgr"]):
            raise ValueError("Incomplete or unbound review")
        proposals = {p["id"]: p for p in machine["predictions"]}
        validate(row, machine["predictions"], image)
        c = Counter(proposals=len(proposals), revisions=entry["rev"], active_ms=entry["active_ms"],
                    inference_ms=machine["ms"], cpu_ms=machine["cpu_ms"], calls=len(machine["passes"]),
                    alternatives=sum(len(p["duplicates"]) for p in proposals.values()))
        scope = {"Exhaustiva": "exhaustive", "Sin botellas": "explicit_absence",
                 "Parcial": "partial", "Rechazada": "excluded"}[row["decision"]]
        c[f"images_{scope}"] += 1
        for obj in row["objects"]:
            state = obj["status"]
            p = proposals.get(obj["id"])
            if p is None:
                c[f"added_{state}"] += 1
            else:
                c[state] += 1
                methods = ["source:"+p["model"], "method:"+("global" if p["method"] == "Global" else "tile"),
                           "consensus:"+("both" if any(q["model"] != p["model"]
                                                     for q in p["duplicates"]) else "one")]
                for key in methods:
                    by_condition[key][state] += 1
            if state in POSITIVE:
                c["reviewed_objects"] += 1
                c[f"objects_{scope}"] += 1
            box = p["box"] if p else obj["box"]
            for key in ("height:"+("<=1/8" if 8*(box[3]-box[1]) <= image["h"] else ">1/8"),
                        "image_occlusion:"+row["occlusion"], "lighting:"+row["lighting"]):
                by_condition[key][state if p else f"added_{state}"] += 1
        per_image.append({"index": i, "decision": row["decision"], **c})
        totals.update(c)
    n = len(per_image)
    gate()
    return {
        "images": n, "totals": dict(totals), "per_image": per_image,
        "by_condition": {k: dict(v) for k, v in by_condition.items()},
        "proposal_fractions": {k: _ratio(totals[k], totals["proposals"])
                               for k in ("accepted", "corrected", "rejected", "pending", "doubt", "ignored")},
        "manual_fraction": _ratio(totals["added_manual"], totals["reviewed_objects"]),
        "estimated_active_ms_per_image": _ratio(totals["active_ms"], n),
        "estimated_active_ms_per_object": _ratio(totals["active_ms"], totals["reviewed_objects"]),
        "manual_saving": None, "independent_accuracy": None,
    }
