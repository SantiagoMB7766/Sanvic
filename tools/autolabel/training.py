"""Prepare a candidate TRAIN proposal plan, without granting or running training."""
from collections.abc import Callable
from hashlib import sha256

from tools.bottle_batch import BatchPlan, ProposalView
from tools.bottle_reference import ReferenceScope

from .campaign import digest, load_json
from .conversion import ReferenceExport, _Guard, _replay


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
    if "plan" not in doc or any(d.status == "gap" for d in scope.decisions):
        raise ValueError("Requires a complete, bound TRAIN campaign")
    views = []
    for decision, entry in zip(scope.decisions, doc["items"], strict=True):
        guard.check()
        proposals = entry["prediction"]["predictions"]
        views.append(ProposalView(decision.copy, tuple(tuple(p["box"]) for p in proposals)))
    pin = scope.commitment()
    plan = BatchPlan(pin, sha256(checked.reference).hexdigest(),
                     digest({"recipe": doc["plan"]["recipe"], "campaign": doc["campaign"],
                             "machines": [entry["machine"] for entry in doc["items"]]}),
                     tuple(views))
    guard.check()
    return plan
