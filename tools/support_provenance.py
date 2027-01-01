"""Private, in-memory cross-checks. Never load a model or confer authority."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
import re
from typing import Mapping

from sanvic.offline_multi_crossing_evaluation import (
    MAX_TRIALS, MultiCrossingTrial, evaluate_multi_crossing_sessions,
)
from tools.mvp16 import fingerprint


def digest(value: object) -> bool:
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


@dataclass(frozen=True)
class Run:
    """Local index to external seals; never publish this index or its fingerprint."""

    candidate: str
    resources: str
    recipe: str
    taxonomy: str
    source: str
    geometry: str
    admissions: str
    groups: str
    reference: str
    evaluator: str
    protocol: str
    environment: str
    hardware: str
    profile: str
    commit: str
    partition: str

    def __post_init__(self) -> None:
        if self.partition not in ("dev", "validation"):
            raise ValueError("Only isolated development or validation inputs")
        if type(self.commit) is not str or not re.fullmatch("[0-9a-f]{40}", self.commit):
            raise ValueError("Missing full code revision")
        for key, value in asdict(self).items():
            if key not in ("partition", "commit") and not digest(value):
                raise ValueError(f"Missing or invalid identity: {key}")

    @property
    def seal(self) -> str:
        return fingerprint(asdict(self))

    def differences(self, actual: "Run") -> tuple[str, ...]:
        return tuple(k for k, v in asdict(self).items() if getattr(actual, k) != v)


def inventory_seal(resources: Mapping[str, dict]) -> str:
    """Index the custodian's already verified inventory; no paths or resource reads."""
    if not resources:
        raise ValueError("Missing inventory")
    for key, entry in resources.items():
        if (type(key) is not str or not key or type(entry) is not dict
                or set(entry) != {"bytes", "sha256"} or not digest(entry["sha256"])
                or type(entry["bytes"]) is not int or entry["bytes"] <= 0):
            raise ValueError("Incomplete inventory")
    return fingerprint(dict(resources))


def preflight(
    expected: Run, observed: Run, *, approved_seal: str, version: str, status: int,
    flags: Mapping[str, bool], resources: Mapping[str, dict], segments: Mapping[str, dict],
    required_segments: frozenset[str], attestations: Mapping[str, bool],
) -> tuple[str, ...]:
    """Inspect only trusted status projections (#280 7733825550), never the package.

    required_segments and approved_seal must originate outside the candidate.
    No empty result constitutes a grant or authorizes a run.
    """
    errors = list(expected.differences(observed))
    if approved_seal != expected.seal:
        errors.append("unapproved_plan")
    if expected.partition != "dev":
        errors.append("not_isolated_dev")
    if version != "sanvic-custodia-v4/1":
        errors.append("unsupported_custody")
    if type(status) is not int or status != 0:
        errors.append("incomplete_inventory" if type(status) is int and status == 2 else "verification_failed")
    try:
        if inventory_seal(resources) != expected.resources:
            errors.append("inventory_changed")
    except ValueError:
        errors.append("invalid_inventory")
    for key in ("modelo_congelado_existente", "manifiesto_verificado", "compatibilidad_estructural",
                "elegibilidad_evaluacion", "evaluacion_autorizada"):
        if flags.get(key) is not True:
            errors.append(key)
    if flags.get("evaluacion_completada") is not False:
        errors.append("unknown_or_already_completed")
    if not required_segments or segments.keys() != required_segments:
        errors.append("segment_inventory")
    for key in ("descriptor", "integral"):
        if any(type(s) is not dict or s.get(key) is not True for s in segments.values()):
            errors.append(f"segment_{key}")
    for key in ("isolated", "rights", "source_verified", "clock_verified", "reference_sealed",
                "independent_review", "protocol_frozen", "compatible_profile", "permission_current"):
        if attestations.get(key) is not True:
            errors.append(key)
    return tuple(errors)


def model_card(run: Run, *, approved_seal: str, metadata: Mapping[str, str],
               evaluations: tuple[dict, ...] = ()) -> dict:
    """Private draft. Only attach externally authorized counts bound to this run."""
    if approved_seal != run.seal:
        raise ValueError("Changed evaluation plan")
    fields = ("name version purpose architecture origin license domain inputs outputs classes "
              "dependencies hardware_profile limitations unsupported_uses datasets generalization "
              "abstention retirement compatibility").split()
    if any(k not in fields or type(v) is not str or not v.strip() for k, v in metadata.items()):
        raise ValueError("Invalid card metadata")
    results = []
    seen = set()
    for item in evaluations:
        if (item.get("run") != approved_seal or item.get("authorized") is not True
                or not digest(item.get("result")) or item["result"] in seen or not item.get("counts")):
            raise ValueError("Missing, duplicated or unrelated evaluation")
        counts = {}
        for metric, pair in item["counts"].items():
            if (not isinstance(metric, str) or not metric or type(pair) not in (tuple, list)
                    or len(pair) != 2 or any(type(n) is not int or n < 0 for n in pair)
                    or (pair[1] == 0 and pair[0] != 0)):
                raise ValueError("Missing or invalid metric denominator")
            counts[metric] = dict(numerator=pair[0], denominator=pair[1], defined=pair[1] > 0)
        seen.add(item["result"])
        results.append(dict(result=item["result"], counts=counts))
    return dict(draft=True, identity=asdict(run), metadata=dict(metadata),
                missing=[k for k in fields if k not in metadata] + ([] if results else ["evaluations"]),
                evaluations=results)


def temporal_model_card(
    run: Run, *, approved_seal: str, metadata: Mapping[str, str],
    trials: tuple[MultiCrossingTrial, ...], tolerance_ns: int,
    approved_input: str, permitted: Callable[[str, str], bool],
) -> dict:
    """Recompute a private DEV draft from a frozen, independently pinned batch.

    The custodian supplies both pins and an effective grant for this exact
    combination. No caller-supplied scores or counts enter the card.
    """
    if (type(run) is not Run or run.partition != "dev" or not digest(approved_seal)
            or run.seal != approved_seal or not digest(approved_input)):
        raise ValueError("Expected an approved DEV run and input")

    def authorize() -> None:
        if permitted(approved_seal, approved_input) is not True:
            raise PermissionError("Temporal review unavailable")

    authorize()
    if (type(trials) is not tuple or not 1 <= len(trials) <= MAX_TRIALS
            or any(type(t) is not MultiCrossingTrial or type(t.predictions) is not tuple
                   for t in trials)):
        raise ValueError("Expected frozen temporal trials")

    # Use the evaluator's aggregate bounds and full plan checks before
    # hashing rows. Empty streams do not consume the actual predictions.
    plans = tuple(MultiCrossingTrial(t.plan, ()) for t in trials)
    evaluate_multi_crossing_sessions(plans, tolerance_ns=tolerance_ns)
    if (run.reference != fingerprint([fingerprint(asdict(t.plan)) for t in trials])
            or run.groups != fingerprint([[t.plan.initial.session_id, t.plan.windows[0].group]
                                          for t in trials])):
        raise ValueError("Temporal reference or family changed")
    observations = []
    for trial in trials:
        if len(trial.predictions) > len(trial.plan.expected_ns):
            raise ValueError("Too many predictions")
        observations.append(fingerprint([fingerprint(asdict(r)) for r in trial.predictions]))
    if approved_input != fingerprint([approved_seal, tolerance_ns, observations]):
        raise ValueError("Unbound tolerance or prediction stream")
    authorize()
    report = evaluate_multi_crossing_sessions(trials, tolerance_ns=tolerance_ns)
    total = report.total
    metrics = total.metrics
    counts = {
        "recall": (metrics.tp, metrics.positive_windows),
        "precision_known": (metrics.tp, metrics.tp + metrics.fp_known),
        "missed_positive_windows": (metrics.fn, metrics.positive_windows),
        "false_alarms_per_negative_window": (metrics.negative_fp, metrics.negative_windows),
        "mandatory_violations_per_slot": (metrics.mandatory_violations, total.scheduled_slots),
        "ambiguous_emissions_per_slot": (metrics.ambiguous_emissions, total.scheduled_slots),
        "mean_delay_upper_ns_on_hits": (sum(metrics.delay_upper_ns), len(metrics.delay_upper_ns)),
        "missing_frames": (total.missing_frames, total.scheduled_frames),
        "abstentions": (total.abstentions, total.scheduled_slots),
        "supported_slots": (total.supported_slots, total.scheduled_slots),
        "evaluable_object_ns": (metrics.evaluable_ns, metrics.scheduled_ns),
    }
    result = fingerprint([approved_input, asdict(report)])
    card = model_card(run, approved_seal=approved_seal, metadata=metadata,
                      evaluations=(dict(run=approved_seal, result=result, authorized=True,
                                        counts=counts),))
    authorize()
    return card
