"""Fabricated A/B vectors only. No private ledger, media, or credentials."""

from dataclasses import replace
from hashlib import sha256

import pytest

from sanvic.action_demo import BASE, STEP, deliver, fixture
from sanvic.alerts import ReviewRequest
from sanvic.backend.auth import Authenticator
from sanvic.backend.storage import Repository
from sanvic.temporal import Interval
from tools.studio_dev import Grant, Rehearsal, Replay

pytest_plugins = ("test_backend",)


def pixels(clip, context, pts):
    return f"generated:{clip}:{context}:{pts}".encode()


def vector(clip="a", context="b"):
    events = []
    deliver(fixture(), lambda event: events.append(event) or 201)
    event, = events
    event = event.model_copy(update={"clip_id": clip*32, "context_id": context*32})
    pts = (BASE, BASE+STEP, BASE+2*STEP)
    frames = tuple((p, sha256(pixels(event.clip_id, event.context_id, p)).hexdigest()) for p in pts)
    return Replay((event,), "1"*64, "2"*64, frames, (Interval(pts[0], pts[1]), Interval(pts[1], pts[2])))


def grant(replay):
    event = replay.closure()
    return Grant("test-reviewer", event.clip_id, event.context_id, replay.seal, 101,
                 show_video=True, show_prediction=True, persist=True)


@pytest.fixture
def case(local):
    settings, headers = local
    tokens = {role: row["Authorization"].split()[1] for role, row in headers.items()}
    grants = {"a"*32: grant(vector()), "c"*32: grant(vector("c", "d"))}
    log = []

    def restart():
        repo = Repository(settings)
        repo.initialize()
        return Rehearsal(repo, Authenticator(settings.credentials_path),
                         lambda user, clip, ctx: grants.get(clip), pixels,
                         lambda alert, result: log.append((alert, result)), lambda: 100)

    return restart, grants, tokens, log


def decision(row):
    return ReviewRequest(row.alert_id, 0, "confirmed_observation", "test-reviewer", "visible_example")


def test_restart_revoke_a_preserve_history_and_b(case):
    restart, grants, tokens, log = case
    app, a, b, token = restart(), vector(), vector("c", "d"), tokens["reviewer"]
    with pytest.raises(PermissionError):
        app.admit(token, token, a)
    row, created = app.admit(tokens["ingest"], token, a)
    assert created
    at = BASE+STEP
    assert app.frame(token, a, row.alert_id, at) == pixels("a"*32, "b"*32, at)
    saved = app.review(token, a, decision(row))
    app = restart()
    assert app.admit(tokens["ingest"], token, a) == (saved, False)
    assert app.review(token, a, decision(row)) == saved
    assert len(app.repo.audit(0, 10)) == 1
    other, _ = app.admit(tokens["ingest"], token, b)
    with pytest.raises(PermissionError):
        app.frame(token, a, other.alert_id, at)
    del grants["a"*32]
    app = restart()
    with pytest.raises(PermissionError):
        app.frame(token, a, row.alert_id, at)
    with pytest.raises(PermissionError):
        app.admit(tokens["ingest"], token, a)
    assert app.repo.get(row.alert_id, actions=True) == saved
    assert app.frame(token, b, other.alert_id, at) == pixels("c"*32, "d"*32, at)
    assert log == [(row.alert_id, True), (other.alert_id, False), (row.alert_id, False), (other.alert_id, True)]


@pytest.mark.parametrize("role", ["reader", "admin", "ingest", "other"])
def test_only_bound_reviewer(case, role):
    restart, _, tokens, _ = case
    app, a = restart(), vector()
    row, _ = app.admit(tokens["ingest"], tokens["reviewer"], a)
    with pytest.raises(PermissionError):
        app.frame(tokens[role], a, row.alert_id, BASE)
    with pytest.raises(PermissionError):
        app.review(tokens[role], a, decision(row))
    assert not app.repo.audit(0, 10)


@pytest.mark.parametrize("change", [
    {"expires_ns": 100}, {"context": "d"*32}, {"clip": "c"*32}, {"show_prediction": False},
    {"show_video": False}, {"persist": False}, {"seal": "0"*64},
])
def test_scope_and_expiry_checked_again_before_save(case, change):
    restart, grants, tokens, _ = case
    app, a, token = restart(), vector(), tokens["reviewer"]
    row, _ = app.admit(tokens["ingest"], token, a)
    assert app.frame(token, a, row.alert_id, BASE)
    grants["a"*32] = replace(grant(a), **change)
    if "persist" in change:
        assert app.frame(token, a, row.alert_id, BASE+STEP)
    else:
        with pytest.raises(PermissionError):
            app.frame(token, a, row.alert_id, BASE+STEP)
    with pytest.raises(PermissionError):
        app.review(token, a, decision(row))
    assert not app.repo.audit(0, 10)


def test_ambiguous_time_missing_coverage_or_rebinding_cannot_create_event(case):
    restart, _, tokens, _ = case
    app, a = restart(), vector()
    event = a.closure()
    for bad in (replace(a, frames=a.frames*2), replace(a, events=a.events*2),
                replace(a, covered=a.covered[:1]), replace(a, frames=a.frames[1:]),
                replace(a, ledger_sha256="3"*64), replace(a, map_sha256="4"*64),
                replace(a, events=(event.model_copy(update={"profile_sha256": "0"*64}),)),
                replace(a, events=(event.model_copy(update={"context_id": "d"*32}),))):
        with pytest.raises((ValueError, PermissionError)):
            app.admit(tokens["ingest"], tokens["reviewer"], bad)
    assert not app.repo.list_alerts(0, 10, pending_only=False, actions=True)


@pytest.mark.parametrize("fault", ["withdraw", "corrupt", "missing"])
def test_fail_during_read_no_bytes_or_decision(case, fault):
    restart, grants, tokens, _ = case
    app, a, token = restart(), vector(), tokens["reviewer"]
    row, _ = app.admit(tokens["ingest"], token, a)

    def interrupted(clip, context, pts):
        if fault == "missing":
            raise FileNotFoundError
        if fault == "corrupt":
            return b"other"
        del grants[clip]
        return pixels(clip, context, pts)

    app = replace(app, read=interrupted)
    with pytest.raises((PermissionError, FileNotFoundError)):
        app.frame(token, a, row.alert_id, BASE+STEP)
    grants["a"*32] = grant(a)
    with pytest.raises((PermissionError, FileNotFoundError)):
        app.review(token, a, decision(row))
    assert not app.repo.audit(0, 10)


def test_boundaries_registry_outage_and_expiry_during_read(case):
    restart, _, tokens, _ = case
    app, a, token = restart(), vector(), tokens["reviewer"]
    row, _ = app.admit(tokens["ingest"], token, a)
    for pts in (BASE-1, BASE+1, BASE+2*STEP+1, float(BASE)):
        with pytest.raises(PermissionError):
            app.frame(token, a, row.alert_id, pts)
    with pytest.raises(PermissionError):
        app.review(token, a, replace(decision(row), audit_ref="test-other"))

    def offline(*args):
        raise OSError("offline")

    with pytest.raises(OSError):
        replace(app, resolve=offline).review(token, a, decision(row))
    clock = iter((100, 101))
    with pytest.raises(PermissionError):
        replace(app, clock=lambda: next(clock)).frame(token, a, row.alert_id, BASE)
    assert not app.repo.audit(0, 10)
