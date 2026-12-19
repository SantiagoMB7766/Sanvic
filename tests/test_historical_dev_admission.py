"""Fabricated custody state only; no real permissions, media or inference."""

from contextlib import contextmanager
from dataclasses import replace
import json

import pytest

from test_accel_trace import RUN, _inputs, _segment
from tools import accel_trace
from tools.accel_reference import Frozen
from tools.accel_trace import AttemptManifest, Comparison, ledger_seal
from tools.historical_dev_admission import (
    Admission, KIND, PROVENANCE, PURPOSE, ROLES, Scope, evaluate_archived,
)


class _Custody:
    """Test double: a transaction stages before commit, never a real grant."""
    def __init__(self, scope, admission):
        self.scope, self.admission = scope, admission
        self.live = True
        self.outputs = []
        self.phase = None
        self.resolved = False
        self.on_resolve = lambda: None

    def authorized(self, scope):
        return self.live and scope == self.scope

    def resolve(self, scope):
        assert self.authorized(scope)
        self.resolved = True
        self.on_resolve()
        if self.phase == "resolve":
            self.live = False
        return self.admission

    @contextmanager
    def publication(self, scope):
        pending = []

        def stage(payload):
            pending.append(payload)
            if self.phase == "stage":
                self.live = False
            if self.phase == "stage-error":
                raise OSError("private staging failed")

        if self.phase == "entry":
            self.live = False
        yield stage
        if self.phase == "commit":
            self.live = False
        if not self.authorized(scope):
            raise PermissionError("withdrawn before commit")
        for payload in pending:
            if payload not in self.outputs:
                self.outputs.append(payload)
        if self.phase == "after-commit":
            self.live = False


def _case():
    segments = tuple(_segment(i, absolute=True) for i in range(2))
    args = _inputs(*segments)
    frozen = Frozen(args["source"], tuple(s.mapping for s in segments), args["reference"], "f"*64)
    plan = Comparison(RUN, "first", args["expected"], frozen.seal, (), 1, 2, 0)
    binding = AttemptManifest(frozen.source.sha256, RUN, "first", plan.ledger,
                              tuple(s.historical_end_ns for s in segments))
    inventory = tuple((role, binding.original_sha256 if role == "original" else "b"*64)
                      for role in sorted(ROLES))
    admission = Admission(KIND, "2026-12-16T12:00:00Z", "fabricated-test-custodian",
                          PURPOSE, PROVENANCE, inventory, binding)
    scope = Scope(KIND, admission.seal, plan.seal)
    return frozen, segments, plan, scope, _Custody(scope, admission)


def _run(case):
    return evaluate_archived(*case[:4], custodian=case[4])


def test_valid_diagnostic_preserves_omissions_denominators_and_provenance():
    case = _case()
    frozen, segments, plan, scope, custody = case
    digest = _run(case)
    assert len(digest) == 64 and len(custody.outputs) == 1
    result = json.loads(custody.outputs[0])
    assert result["schema"] == "historical-score-result/v1"
    assert result["scope"]["admission_seal"] == scope.admission_seal
    assert result["admission"]["provenance"] == PROVENANCE
    assert result["native_run_attested"] is result["independent_review_verified"] is False
    assert result["result"]["scope"] == PURPOSE
    baseline = accel_trace.evaluate_dev(frozen, segments, plan, authorized=lambda _: True,
                                       resolve=lambda _: custody.admission.binding)
    assert result["result"]["report"]["counts"]["tp"] == baseline["report"].counts.tp == 1
    assert result["result"]["report"]["counts"]["fp"] == baseline["report"].counts.fp == 1
    assert result["result"]["report"]["reviewed_ns"] == baseline["report"].reviewed_ns
    assert result["result"]["negative"]["reviewed_negative_ns"] == baseline["negative"].reviewed_negative_ns
    assert result["result"]["decisions"] == baseline["decisions"]
    assert result["result"]["abstentions"] == baseline["abstentions"]


def test_same_comparison_different_admission_cannot_reuse_grant():
    case = list(_case())
    other = replace(case[4].admission, issuer="different-fabricated-issuer")
    case[3] = replace(case[3], admission_seal=other.seal)
    with pytest.raises(PermissionError):
        _run(case)
    assert not case[4].resolved and not case[4].outputs


def test_old_authentic_record_does_not_restore_revoked_permission():
    case = _case()
    case[4].live = False
    with pytest.raises(PermissionError):
        _run(case)
    assert not case[4].resolved and not case[4].outputs


@pytest.mark.parametrize("value", [1, "yes", None])
def test_only_literal_current_permission_is_accepted(value):
    case = _case()
    case[4].authorized = lambda _: value
    with pytest.raises(PermissionError):
        _run(case)
    assert not case[4].resolved and not case[4].outputs


def test_native_scope_rejected_before_authority_lookup():
    case = list(_case())
    case[3] = replace(case[3], kind="native")
    case[4].authorized = lambda _: pytest.fail("consulted authority for wrong type")
    with pytest.raises(ValueError):
        _run(case)


@pytest.mark.parametrize("phase", ["denied", "resolve", "project", "evaluate", "entry", "stage", "commit", "stage-error"])
def test_withdrawal_or_publication_failure_never_commits(phase, monkeypatch):
    case = _case()
    custody = case[4]
    custody.phase = phase
    if phase == "denied":
        custody.live = False
    target = "project" if phase == "project" else "evaluate_action_trials"
    original = getattr(accel_trace, target)

    def withdraw(*a, **kw):
        result = original(*a, **kw)
        if phase in ("project", "evaluate"):
            custody.live = False
        return result

    monkeypatch.setattr(accel_trace, target, withdraw)
    with pytest.raises(OSError if phase == "stage-error" else PermissionError):
        _run(case)
    assert custody.outputs == []
    if phase == "denied":
        assert not custody.resolved


@pytest.mark.parametrize("bad", ["native", "missing", "candidate", "trace", "date", "kind", "purpose", "provenance", "original", "duplicate"])
def test_substituted_or_invalid_admission_fails_before_project(bad, monkeypatch):
    case = _case()
    custody = case[4]
    a = custody.admission
    if bad == "native":
        custody.admission = a.binding
    elif bad == "missing":
        custody.admission = None
    elif bad in ("candidate", "trace", "original"):
        custody.admission = replace(a, inventory=tuple((k, "d"*64 if k == bad else v) for k, v in a.inventory))
    elif bad == "duplicate":
        custody.admission = replace(a, inventory=a.inventory + (a.inventory[0],))
    else:
        field = "issued_at_utc" if bad == "date" else bad
        custody.admission = replace(a, **{field: "invalid"})
    monkeypatch.setattr(accel_trace, "project", lambda *a, **kw: pytest.fail("replayed invalid admission"))
    with pytest.raises(ValueError):
        _run(case)
    assert not custody.outputs


@pytest.mark.parametrize("bad", ["original_sha256", "run", "attempt", "ledger", "float", "bool", "seam", "tail", "local"])
def test_resealed_binding_still_requires_exact_absolute_manifest(bad, monkeypatch):
    case = list(_case())
    frozen, segments, plan, scope, custody = case
    b = custody.admission.binding
    if bad in ("float", "bool", "seam", "tail"):
        ends = list(b.ends_ns)
        index = 1 if bad == "tail" else 0
        ends[index] = float(ends[index]) if bad == "float" else True if bad == "bool" else ends[index]+1
        b = replace(b, ends_ns=tuple(ends))
    elif bad == "local":
        case[1] = tuple(_segment(i) for i in range(2))
    else:
        b = replace(b, **{bad: "d"*64})
    inventory = tuple((k, b.original_sha256 if k == "original" else v) for k, v in custody.admission.inventory)
    custody.admission = replace(custody.admission, inventory=inventory, binding=b)
    if bad not in ("float", "bool"):
        case[3] = custody.scope = replace(scope, admission_seal=custody.admission.seal)
    monkeypatch.setattr(accel_trace, "project", lambda *a, **kw: pytest.fail("replayed invalid binding"))
    with pytest.raises(ValueError):
        _run(case)
    assert not custody.outputs


def test_input_snapshot_survives_mutation_during_custody_resolution():
    case = _case()
    case[4].on_resolve = lambda: case[1][0].rows[4].update(scores=[0., 0., 1.])
    _run(case)
    assert len(case[4].outputs) == 1
    # Caller was changed, while the evaluated ledger was its pre-resolution snapshot.
    assert ledger_seal(case[0].source, case[1], run=RUN, attempt="first", reference=case[0].reference) != case[2].ledger


@pytest.mark.parametrize("field,value", [("iou_numerator", True), ("max_transition_gap_ns", False),
                                         ("cuts_ns", (float(2**53),)), ("iou_denominator", 0)])
def test_resealed_invalid_plan_is_rejected(field, value):
    case = list(_case())
    case[2] = replace(case[2], **{field: value})
    case[3] = case[4].scope = replace(case[3], comparison_seal=case[2].seal)
    with pytest.raises(ValueError):
        _run(case)
    assert not case[4].resolved and not case[4].outputs


def test_withdrawal_after_commit_returns_confirmed_receipt_not_rollback():
    case = _case()
    custody = case[4]
    custody.phase = "after-commit"
    digest = _run(case)
    assert len(digest) == 64 and len(custody.outputs) == 1
    assert custody.live is False
    # The committed publication has a receipt. A later call needs a new check,
    # and cannot restore permission by presenting that receipt or the old record.
    with pytest.raises(PermissionError):
        _run(case)
    assert len(custody.outputs) == 1


def test_identical_retry_is_deduplicated_by_transaction_custodian():
    case = _case()
    first = _run(case)
    assert _run(case) == first
    assert len(case[4].outputs) == 1
