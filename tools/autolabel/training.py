"""Prepare a candidate TRAIN proposal plan, without granting or running training."""
from collections.abc import Callable
from hashlib import sha256

from tools.bottle_batch import BatchPlan, ProposalView
from tools.bottle_reference import ReferenceScope

from .campaign import digest, load_json
from .conversion import ReferenceExport, _Guard, _replay
from .review import validate


def proposal_plan(
    review: bytes, manifest: bytes, media_index: bytes, provenance: bytes, schedule: bytes,
    *, export: ReferenceExport, recipient: str, resolve: Callable[[], ReferenceScope],
    current: Callable[[str], bool], clock: Callable[[], int],
) -> BatchPlan:
    """Replay the external adjudication and bind *original* primary boxes to #529.

    Only complete, externally adjudicated agendas. The caller needs permission
    to prepare the plan; its commitment must later be authorized independently
    for ``prepare_batch``. No weights, fitting, grade or pixel access here.
    """
    scope = resolve()
    guard = _Guard(scope, recipient, current, clock)
    checked = _replay(review, manifest, media_index, provenance, schedule, guard)
    if type(export) is not ReferenceExport or checked != export:
        raise ValueError("Wrong assisted reference")
    doc = load_json(review)
    if (digest(doc["plan"]) != doc["campaign"] or doc["batch"] != doc["plan"]["batch"]
            or any(d.status == "gap" for d in scope.decisions)):
        raise ValueError("Requires a complete, bound TRAIN campaign")
    views = []
    for i, (decision, entry, item) in enumerate(zip(
            scope.decisions, doc["items"], doc["plan"]["items"], strict=True)):
        guard.check()
        prediction = entry["prediction"]
        if (entry["machine"] != digest(prediction) or prediction["campaign"] != doc["campaign"]
                or prediction["index"] != i or prediction["pixels"] != decision.copy.pixels_sha256
                or entry["image"] != dict(item, session_id=decision.copy.session_id)):
            raise ValueError("Prediction binding changed")
        proposals = prediction["predictions"]
        validate(entry["row"], proposals, entry["image"])
        views.append(ProposalView(decision.copy, tuple(tuple(p["box"]) for p in proposals)))
    pin = scope.commitment()
    plan = BatchPlan(pin, sha256(checked.reference).hexdigest(),
                     digest({"recipe": doc["plan"]["recipe"], "campaign": doc["campaign"],
                             "machines": [entry["machine"] for entry in doc["items"]]}),
                     tuple(views))
    guard.check()
    return plan
