"""Verify a closed local editor history against *external* commitments, read-only."""
from hashlib import sha256
import math
import os
from pathlib import Path
import re

from .campaign import (
    Gate, MAX_EXPORT, digest, encode, load_json, private_directory, read_file, read_record,
)
from .review import check_delivery, text, validate


def verify_archive(
    folder: Path, *, campaign_sha256: str, review_sha256: str, gate: Gate,
    receipts: bool = True,
) -> bytes:
    """Return canonical review bytes only after replaying every saved revision.

    The host must authorize the closed immutable archive and supply two
    independently retained commitments. ``receipts=False`` is exclusively
    for an explicitly identified pre-receipt release. Never infer the
    format from missing files. Do not repair, relaunch or inspect drafts.
    """
    def check() -> None:
        gate()
        if os.path.lexists(folder / "retencion.json"):
            raise PermissionError("Archive on hold")

    check()
    private_directory(folder)
    if (type(receipts) is not bool or any(type(pin) is not str or not re.fullmatch("[0-9a-f]{64}", pin)
                                          for pin in (campaign_sha256, review_sha256))):
        raise ValueError("Missing or invalid external commitments")
    seal = (review_sha256 + "\n").encode()
    if read_file(folder / "review.sha256", 65, repair=False) != seal:
        raise ValueError("Wrong archive seal")
    check()
    data = read_file(folder / "review.json", MAX_EXPORT, repair=False)
    if sha256(data).hexdigest() != review_sha256:
        raise ValueError("Substituted review")
    doc = load_json(data)
    if doc["campaign"] != campaign_sha256 or encode(doc) != data:
        raise ValueError("Wrong campaign or serialization")
    check_delivery(doc, check)
    plan = read_record(folder / "campaign.json", repair=False)
    if digest(plan) != campaign_sha256:
        raise ValueError("Wrong stored plan")
    # Count the expected files too: a valid prefix cannot hide extra revisions.
    expected = 0
    for i, item in enumerate(doc["items"]):
        check()
        prediction = read_record(folder / f"machine-{i:04}.json", repair=False)
        expected += 1
        parent = binding = digest(prediction)
        if binding != item["machine"]:
            raise ValueError("Wrong original proposals")
        active = 0
        for r in range(1, item["rev"]+1):
            check()
            entry = read_record(folder / f"review-{i:04}-{r:08}.json", repair=False)
            expected += 1
            if (entry["parent"] != parent or entry["machine"] != binding
                    or type(entry["index"]) is not int or entry["index"] != i
                    or type(entry["rev"]) is not int or entry["rev"] != r
                    or entry["campaign"] != campaign_sha256
                    or not text(entry["action"], 80) or not entry["action"].strip()
                    or type(entry["utc"]) not in (float, int) or not math.isfinite(entry["utc"])
                    or type(entry["active_ms"]) is not int or not 0 <= entry["active_ms"] <= 3_600_000):
                raise ValueError("Wrong history binding")
            validate(entry["row"], prediction["predictions"], item["image"])
            active += entry["active_ms"]
            parent = digest(entry)
            if receipts:
                check()
                ack = read_file(folder / f"ack-{i:04}-{r:08}.sha256", 64, repair=False)
                expected += 1
                if ack != parent.encode():
                    raise ValueError("Wrong receipt")
        if (parent != item["parent"] or active != item["active_ms"]
                or encode(entry["row"]) != encode(item["row"])):
            raise ValueError("History does not end at the sealed state")
    check()
    if sum(p.name.startswith(("review-", "ack-", "machine-")) for p in folder.iterdir()) != expected:
        raise ValueError("Unexpected archive entries")
    check()
    return data
