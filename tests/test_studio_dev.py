"""Fabricated A/B vectors only. No private ledger, media, or credentials."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from hashlib import sha256
import hmac
import json
from secrets import token_bytes

import pytest

from sanvic.action_demo import BASE, PROFILE, STEP, deliver, fixture
from sanvic.alerts import ReviewRequest
from sanvic.backend.auth import Authenticator
from sanvic.temporal import Interval
from tools.studio_dev import Artifacts, Grant, Registry, Rehearsal, Replay, ReplayRepository

pytest_plugins = ("test_backend",)


def pixels(clip, context, pts):
    return f"generated:{clip}:{context}:{pts}".encode()


def inputs(clip="a", context="b"):
    events = []
    deliver(fixture(), lambda event: events.append(event) or 201)
    event, = events
    event = event.model_copy(update={"clip_id": clip*32, "context_id": context*32})
    pts = (BASE, BASE+STEP, BASE+2*STEP)
    frames = tuple((p, sha256(pixels(event.clip_id, event.context_id, p)).hexdigest()) for p in pts)
    media = b"".join(pixels(event.clip_id, event.context_id, p) for p in pts)
    mapping = json.dumps([(p-BASE, str(p)) for p in pts]).encode()
    profile = json.dumps(["action-r1", ["lift", "place"], asdict(PROFILE)],
                         sort_keys=True, separators=(",", ":")).encode()
    ledger = event.model_dump_json().encode()
    replay = Replay((event,), sha256(ledger).hexdigest(), sha256(mapping).hexdigest(), frames,
                    (Interval(pts[0], pts[1]), Interval(pts[1], pts[2])), sha256(media).hexdigest())
    return replay, (media, mapping, profile, ledger)


def vector(clip="a", context="b"):
    return inputs(clip, context)[0]


def grant(replay):
    event = replay.closure()
    return Grant("test-reviewer", event.clip_id, event.context_id, replay.seal, 101,
                 show_video=True, show_prediction=True, persist=True)


@pytest.fixture
def case(local):
    settings, headers = local
    tokens = {role: row["Authorization"].split()[1] for role, row in headers.items()}
    grants = Registry()
    key = token_bytes(32)
    records = {}
    for replay, payload in (inputs(), inputs("c", "d")):
        g = grant(replay)
        grants.update((g.principal, g.clip, g.context), g)
        mac = hmac.digest(key, replay.seal.encode("ascii"), "sha256")
        records[g.clip, g.context] = Artifacts(*payload, mac)
    log = []

    def restart():
        repo = ReplayRepository(settings, grants)
        repo.initialize()
        return Rehearsal(repo, Authenticator(settings.credentials_path),
                         lambda clip, ctx: records[clip, ctx], key, pixels,
                         lambda alert, result: log.append((alert, result)), lambda: 100)

    return restart, grants, tokens, log


def decision(row):
    return ReviewRequest(row.alert_id, 0, "confirmed_observation", "test-reviewer", "visible_example")


A = ("test-reviewer", "a"*32, "b"*32)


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
    grants.update(A, None)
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
    grants.update(A, replace(grant(a), **change))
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
        grants.update(A, None)
        return pixels(clip, context, pts)

    app = replace(app, read=interrupted)
    with pytest.raises((PermissionError, FileNotFoundError)):
        app.frame(token, a, row.alert_id, BASE+STEP)
    grants.update(A, grant(a))
    with pytest.raises((PermissionError, FileNotFoundError)):
        app.review(token, a, decision(row))
    assert not app.repo.audit(0, 10)


def test_boundaries_registry_outage_and_expiry_during_read(case, monkeypatch):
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

    with monkeypatch.context() as patch:
        patch.setattr(app.repo.registry, "resolve", offline)
        with pytest.raises(OSError):
            app.review(token, a, decision(row))
    clock = iter((100, 101))
    with pytest.raises(PermissionError):
        replace(app, clock=lambda: next(clock)).frame(token, a, row.alert_id, BASE)
    assert not app.repo.audit(0, 10)


@pytest.mark.parametrize("part", ["clip", "time_map", "profile", "ledger", "mac", "key", "rebound"])
def test_artifact_mismatch_before_read_or_write(case, part):
    restart, grants, tokens, _ = case
    app, a, token = restart(), vector(), tokens["reviewer"]
    row, _ = app.admit(tokens["ingest"], token, a)
    record = app.artifacts(*A[1:])
    if part == "key":
        app = replace(app, custody_key=token_bytes(32))
    elif part == "rebound":
        # A new grant and matching hashes cannot authenticate a substituted clip.
        record = replace(record, clip=b"substitute")
        a = replace(a, clip_sha256=sha256(record.clip).hexdigest())
        grants.update(A, grant(a))
    else:
        record = replace(record, **{part: getattr(record, part) + b"x"})
    app = replace(app, artifacts=lambda *_: record, read=lambda *_: pytest.fail("read before verification"))
    with pytest.raises(PermissionError):
        app.frame(token, a, row.alert_id, BASE)
    with pytest.raises(PermissionError):
        app.review(token, a, decision(row))
    with pytest.raises(PermissionError):
        app.admit(tokens["ingest"], token, a)
    assert restart().repo.get(row.alert_id, actions=True) == row


def test_range_requires_fresh_authorization_and_original_pts(case):
    restart, grants, tokens, log = case
    app, a, token = restart(), vector(), tokens["reviewer"]
    row, _ = app.admit(tokens["ingest"], token, a)
    pts = BASE+STEP
    data = pixels(*A[1:], pts)

    def read(span):
        return app.frame(token, a, row.alert_id, pts, byte_range=span)

    assert read((0, 5)) == data[:5]
    for invalid in [(-1, 2), (0, len(data)+1), (2, 2), (True, 4)]:
        with pytest.raises(PermissionError):
            read(invalid)
    grants.update(A, None)
    with pytest.raises(PermissionError):
        read((5, len(data)))
    assert log[-1] == (row.alert_id, False)


@pytest.mark.parametrize("fault", ["withdraw", "expire", "show_video", "show_prediction", "persist"])
def test_denial_after_sql_before_commit_rolls_back_review(case, fault, monkeypatch):
    restart, grants, tokens, _ = case
    app, a, token = restart(), vector(), tokens["reviewer"]
    row, _ = app.admit(tokens["ingest"], token, a)
    assert app.frame(token, a, row.alert_id, BASE+STEP)
    find = app.repo._find
    now = [100]

    def intercept(db, *args, **kwargs):
        result = find(db, *args, **kwargs)
        if db.total_changes:
            assert db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == 1
            if fault == "expire":
                now[0] = 101
            else:
                new = None if fault == "withdraw" else replace(grant(a), **{fault: False})
                with ThreadPoolExecutor(max_workers=1) as pool:
                    pool.submit(grants.update, A, new).result(timeout=2)
        return result

    monkeypatch.setattr(app.repo, "_find", intercept)
    with pytest.raises(PermissionError):
        replace(app, clock=lambda: now[0]).review(token, a, decision(row))
    repo = restart().repo
    assert repo.get(row.alert_id, actions=True) == row
    assert not repo.audit(0, 10)


def test_withdrawal_during_provisional_admission(case, monkeypatch):
    restart, grants, tokens, _ = case
    app = restart()
    original_clock = app.repo._clock

    def withdraw():
        grants.update(A, None)
        return original_clock()

    monkeypatch.setattr(app.repo, "_clock", withdraw)
    with pytest.raises(PermissionError):
        app.admit(tokens["ingest"], tokens["reviewer"], vector())
    assert not restart().repo.list_alerts(0, 10, pending_only=False, actions=True)


@pytest.mark.parametrize("fault", ["withdraw", "expire", "show_video", "show_prediction", "persist"])
def test_withdraw_during_final_frame_read(case, fault):
    restart, grants, tokens, _ = case
    app, a, token = restart(), vector(), tokens["reviewer"]
    row, _ = app.admit(tokens["ingest"], token, a)
    assert app.frame(token, a, row.alert_id, BASE)

    def interrupted(*args):
        change = {"expires_ns": 100} if fault == "expire" else {fault: False}
        grants.update(A, None if fault == "withdraw" else replace(grant(a), **change))
        return pixels(*args)

    with pytest.raises(PermissionError):
        replace(app, read=interrupted).review(token, a, decision(row))
    repo = restart().repo
    assert repo.get(row.alert_id, actions=True) == row
    assert not repo.audit(0, 10)
