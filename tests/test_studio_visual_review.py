"""Authenticated review of a generated, verified SQLite delivery."""

from contextlib import closing
from dataclasses import replace
import json
import sqlite3
from time import monotonic

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from sanvic.backend.api import create_app
from sanvic.backend.auth import new_credential
from sanvic.backend.config import Settings
from tools.studio import attach
from tools.studio_visual_review import VisualReview
from tools.visual_delivery import deliver
from test_visual_delivery import recorded


@pytest.fixture
def host(tmp_path):
    payload, profile, witness, _ = recorded(tmp_path)
    archive = tmp_path / "verified #1.db"
    with closing(sqlite3.connect(archive)) as db:
        assert deliver(db, payload, profile, witness, permitted=lambda: True)
    settings = Settings(tmp_path / "review.db", tmp_path / "credentials.json")
    headers, records = {}, []
    for name, role in (("chosen", "reviewer"), ("other", "reviewer"), ("reader", "reader")):
        token, credential = new_credential(name, role, 600)
        headers[name] = {"Authorization": "Bearer " + token}
        records.append(dict(credential.model_dump(), token_sha256=credential.token_sha256.get_secret_value()))
    settings.credentials_path.write_text(json.dumps(records))
    settings.credentials_path.chmod(0o600)
    grant = VisualReview(archive, profile, witness, "chosen", monotonic()+60, lambda: True)

    def launch(binding):
        app = create_app(settings)
        attach(app, settings, tmp_path, None, visual_review=binding)
        return TestClient(app, base_url="http://127.0.0.1")

    return launch, grant, headers


def test_bound_reviewer_reads_projection_only(host):
    launch, grant, headers = host
    before = grant.database.read_bytes()
    with launch(grant) as client:
        assert client.get("/studio/visual-page-0").status_code == 401
        for name in ("other", "reader"):
            assert "visualReview" not in client.get("/studio/models", headers=headers[name]).json()
            for path in ("visual-live", "visual-page-0"):
                assert client.get("/studio/"+path, headers=headers[name]).status_code == 403
        client.headers.update(headers["chosen"])
        assert client.get("/studio/models").json()["visualReview"] is True
        assert client.get("/studio/visual-live").json() == {"active": True}
        result = client.get("/studio/visual-page-0?speed=1")
        assert result.headers["cache-control"] == "no-store"
        assert result.json()["physical"] == "abstain"
        assert [f["pts"] for f in result.json()["frames"]] == ["0", "24", "48"]
        assert grant.witness.attempt not in result.text and "pixels" not in result.text
        assert client.post("/studio/visual-page-0").status_code == 405
        for suffix in ("-1", "00", "1", "128", "other"):
            assert client.get("/studio/visual-page-"+suffix).status_code == 404
    assert grant.database.read_bytes() == before


def test_denial_expiry_revocation_and_missing_file(host):
    launch, grant, headers = host
    def unavailable():
        raise OSError("private details")
    for binding in (None, replace(grant, expires=0), replace(grant, permitted=lambda: 1),
                    replace(grant, permitted=unavailable)):
        with launch(binding) as client:
            client.headers.update(headers["chosen"])
            assert "visualReview" not in client.get("/studio/models").json()
            assert client.get("/studio/visual-live").status_code == 403
            assert client.get("/studio/visual-page-0").status_code == 403
    grant.database.unlink()
    with launch(grant) as client:
        assert client.get("/studio/visual-page-0", headers=headers["chosen"]).status_code == 404
        assert not grant.database.exists()


def test_revoke_after_sql_read_before_response(host, monkeypatch):
    launch, grant, headers = host
    live = True
    original = VisualReview.page
    def revoke(self, start, allowed):
        nonlocal live
        page = original(self, start, allowed)
        live = False
        return page
    monkeypatch.setattr(VisualReview, "page", revoke)
    with launch(replace(grant, permitted=lambda: live)) as client:
        client.headers.update(headers["chosen"])
        result = client.get("/studio/visual-page-0")
        assert result.status_code == 403 and "frames" not in result.text
        assert client.get("/studio/visual-live").status_code == 403


def test_contact_is_bound_to_attempt_and_has_a_separate_live_gate(host):
    from tools.contact_review import ContactReview
    from tools.contact_transition_lab import DiagnosticReport, EvidenceRun

    launch, grant, headers = host
    live = [True]
    run = EvidenceRun(0, 2, 0, 80000000, 1, "unknown", "missing_witness", None)
    report = DiagnosticReport(grant.profile.clip, 3, 0, 0, 0, 3, (), (run,))
    contact = ContactReview(grant.witness, grant.reviewer, report, lambda: live[0])
    path = "/studio/visual-page-0"
    for wrong in (replace(contact, reviewer="other"),
                  replace(contact, witness=replace(grant.witness, native="e"*64)),
                  replace(contact, permitted=lambda: 1)):
        with launch(replace(grant, contact=wrong)) as client:
            assert client.get(path, headers=headers["chosen"]).status_code == 403
    with launch(replace(grant, contact=contact)) as client:
        client.headers.update(headers["chosen"])
        response = client.get(path)
        assert response.headers["cache-control"] == "no-store"
        page = response.json()
        assert page["physical"] == "abstain"
        assert page["frames"][0]["contact_lab"] == dict(
            first=0, last=2, reason="missing_witness", state="unknown", cut=None)
        assert grant.witness.native not in response.text
        live[0] = False
        for route in (path, "/studio/visual-live"):
            assert client.get(route).status_code == 403

def test_partial_projection_is_optional_bound_and_revocable(host):
    from sanvic.offline_bottle_tracking import PartialSupport
    from sanvic.temporal import ObservationRef
    from tools.partial_review import PartialReview

    launch, grant, headers = host
    live = [True]
    region = PartialSupport(ObservationRef(grant.profile.clip, 40_000_000, 1), "top",
                            ((20., 30.), (49., 31.), (48., 50.), (19., 49.)), .9, .2)
    partial = PartialReview(grant.profile, grant.witness, grant.reviewer, (region,), lambda: live[0])
    path = "/studio/visual-page-0"
    with launch(grant) as client:
        assert "partial_diagnostics" not in client.get(path, headers=headers["chosen"]).json()
    for wrong in (replace(partial, reviewer="other"),
                  replace(partial, witness=replace(grant.witness, native="e"*64)),
                  replace(partial, permitted=lambda: 1)):
        with launch(replace(grant, partial=wrong)) as client:
            assert client.get(path, headers=headers["chosen"]).status_code == 403
    with launch(replace(grant, partial=partial)) as client:
        response = client.get(path, headers=headers["chosen"])
        data = response.json()
        assert response.headers["cache-control"] == "no-store"
        assert data["physical"] == "abstain" and data["partial_diagnostics"] is True
        assert data["frames"][1]["partial_lab"]["corners"] == [list(p) for p in region.corners]
        assert "partial_lab" not in data["frames"][0]
        assert "contact_lab" not in data["frames"][1]
        assert grant.witness.attempt not in response.text and "pixels" not in response.text
        live[0] = False
        for route in (path, "/studio/visual-live"):
            denied = client.get(route, headers=headers["chosen"])
            assert denied.status_code == 403 and "partial_lab" not in denied.text


@pytest.fixture
def journal_run(host, tmp_path, monkeypatch):
    from dataclasses import asdict
    from hashlib import sha256
    import cv2
    from sanvic import detection
    from sanvic.detector_lifecycle import Authority, Candidate
    from sanvic.temporal import SessionClock
    from tools.contact_review import contact_observer
    from tools.contact_transition_lab import GapWitness, Profile
    from tools.partial_review import partial_observer
    from tools.visual_delivery import run_local_archive
    from test_visual_crossing_execute import Frame, fixture, opener
    from test_visual_crossing_lab import FixtureDetector, bottle

    launch, old, headers = host
    now = [1]
    authority = Authority(tmp_path / "source.db", tmp_path / "anchor.db", now=lambda: now[0])
    candidate = Candidate(detection.MODEL_ID)
    grant = authority.grant(authority.provision(), candidate, expires_ns=100)
    calls = []

    class Local(FixtureDetector):
        def __init__(self, path, settings):
            super().__init__([(bottle(i*4),) for i in range(6)])

        def metadata(self):
            return dict(model_id=candidate.model_id, model_sha256=candidate.model,
                        backend="opencv_cpu", settings=asdict(candidate.settings))

        def detect(self, frame):
            calls.append(self.calls)
            return super().detect(frame)

    monkeypatch.setattr(detection, "YoloXDetector", Local)
    monkeypatch.setattr("sanvic.detector_lifecycle._recheck_model", lambda *args: None)

    def run(native=False, *, before_capture=None, obscure=(), bridge=False, measurements=None, rim=None):
        path, profile = fixture(tmp_path, 6)
        frames = [Frame(4*i, 24*i) for i in range(6)]
        open_video = opener(frames, [])
        if native == "mobile":
            from test_visual_mobile import mobile
            from tools.visual_crossing_execute import mobile_profile
            av = pytest.importorskip("av")
            path = tmp_path / "upright.mp4"
            profile = mobile_profile(path, **mobile(path, draw=rim[0] if rim else None))
            open_video = av.open
        elif native:
            av = pytest.importorskip("av")
            with av.open(str(path), "w", options={"video_track_timescale": "600"}) as out:
                stream = out.add_stream("mpeg4", rate=25)
                stream.cctx.width, stream.cctx.height = profile.coded_size
                stream.cctx.pix_fmt = "yuv420p"
                stream.cctx.time_base = profile.time_base
                for item in frames:
                    frame = av.VideoFrame.from_ndarray(item.pixels, format="bgr24")
                    frame.pts, frame.time_base = item.pts, item.time_base
                    out.mux(stream.encode(frame))
                out.mux(stream.encode())
            profile = replace(profile, size_bytes=path.stat().st_size,
                              sha256=sha256(path.read_bytes()).hexdigest())
            open_video = av.open

        def provider(track):
            if track.ref.frame_index in obscure:
                return None
            if bridge and track.ref.frame_index == 2:
                return GapWitness(track.ref, track.segment, (4000, 5000), False, True, True)
            on_table = track.ref.frame_index not in ((3, 4, 5) if bridge else (2, 3))
            return GapWitness(track.ref, track.segment, (-50, 50) if on_table else (12000, 13000),
                              on_table, True, True)

        if before_capture is not None:
            before_capture(profile)
        seals, contacts, regions = [], [], []
        options = dict(attempt="1"*64, reviewer=old.reviewer, review_allowed=lambda: True)
        observer = contact_observer
        inputs = dict(provider=provider)
        if measurements is not None:
            from tools.contact_gap import projective_contact_observer
            observer = projective_contact_observer
            inputs = dict(source_sha256=profile.sha256, readings=measurements(profile))
        observe = observer(
            profile, SessionClock("generated", profile.clip, "video_position", "reported", 1666667),
            Profile(1000, 10000, 3000, 150000000, 40000000, 2, 600000000),
            **inputs, evaluate_allowed=lambda: True, retain=contacts.append, **options)
        capture_options = dict(committed_tracks=observe)
        if rim is not None:
            from tools.contact_rim import RimPlan
            plan = RimPlan(profile, options["attempt"], rim[1](profile),
                           SessionClock("generated", profile.clip, "video_position", "reported", 1666667),
                           Profile(1000, 10000, 3000, 150000000, 40000000, 2, 600000000),
                           old.reviewer, rim[2], options["review_allowed"], contacts.append)
            capture_options = dict(rim_plan=plan)
        partial = partial_observer(profile, retain=regions.append, **options)
        threads, cl = cv2.getNumThreads(), cv2.ocl.useOpenCL()
        try:
            assert run_local_archive(
                tmp_path, profile, authority, grant, candidate, tmp_path / "model", open_video,
                attempt=options["attempt"], revision="a"*40, decoder_version=av.__version__ if native else "fixture",
                witness_sink=seals.append, permitted=lambda: True, **capture_options,
                committed_partials=partial, partial_permitted=lambda: True)
        finally:
            cv2.setNumThreads(threads)
            cv2.ocl.setUseOpenCL(cl)
        path.unlink()
        return replace(old, database=authority.journal, profile=profile, witness=seals[0],
                       authority=authority, grant=grant, contact=contacts[0], partial=regions[0])

    return run, launch, headers, calls, now


@pytest.mark.parametrize("native", [False, True, "mobile"])
def test_journal_to_studio_without_second_delivery(journal_run, native):
    run, launch, headers, calls, now = journal_run
    binding = run(native)
    paths = binding.database, binding.authority.witness
    original = [p.read_bytes() for p in paths]
    with closing(sqlite3.connect(binding.database)) as db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='visual_v1'").fetchall()
        assert db.execute("SELECT count(*) FROM receipts").fetchone() == (7,)
    with launch(binding) as client:
        route = "/studio/visual-page-0"
        assert client.get(route, headers=headers["other"]).status_code == 403
        client.headers.update(headers["chosen"])
        for _ in range(2):
            response = client.get(route)
            assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
            page = response.json()
            hz = 90000 if native == "mobile" else 600
            assert page["ticks_per_second"] == hz
            assert [r["pts"] for r in page["frames"]] == [str(i*hz//25) for i in range(6)]
            assert page["physical"] == "abstain" and page["partial_diagnostics"]
            assert [(r["index"], r["contact_lab"]["candidate"]["action"]) for r in page["frames"]
                    if "candidate" in r["contact_lab"]] == [(3, "lift"), (5, "deposit")]
            assert binding.grant.domain not in response.text and "pixels" not in response.text
        assert calls == list(range(6))
        assert [p.read_bytes() for p in paths] == original
        now[0] = 100
        assert client.get(route).status_code == client.get("/studio/visual-live").status_code == 403


@pytest.mark.parametrize("fault", ["receipt", "bundle", "anchor", "stop", "other", "scope"])
def test_no_fallback_to_unverified_journal(journal_run, fault):
    run, launch, headers, _, _ = journal_run
    binding = run()
    if fault == "receipt" or fault == "bundle":
        with closing(sqlite3.connect(binding.database)) as db:
            db.execute("DELETE FROM receipts" if fault == "receipt"
                       else "UPDATE local_delivery SET payload=x'01'")
            db.commit()
    elif fault == "anchor":
        binding.authority.witness.unlink()
    elif fault == "stop":
        binding.authority.stop(binding.grant, "retired")
    elif fault == "other":
        binding = replace(binding, witness=replace(binding.witness, attempt="9"*64),
                          contact=None, partial=None)
    else:
        binding = replace(binding, permitted=lambda: 1)
    with launch(binding) as client:
        r = client.get("/studio/visual-page-0", headers=headers["chosen"])
        assert r.status_code == 403 and "frames" not in r.text
    if fault == "anchor":
        assert not binding.authority.witness.exists()


def test_journal_preserves_existing_projection_and_blocks_late_stop(journal_run, monkeypatch):
    from tools.visual_review import review_page

    run, launch, headers, _, _ = journal_run
    binding = replace(run(), contact=None, partial=None)
    with closing(sqlite3.connect(binding.database)) as source, closing(sqlite3.connect(":memory:")) as db:
        raw, = source.execute("SELECT payload FROM local_delivery").fetchone()
        assert deliver(db, raw, binding.profile, binding.witness, permitted=lambda: True)
        expected = review_page(db, binding.profile, binding.witness, permitted=lambda: True, count=32)
    assert binding.page(0, lambda: True) == expected
    original = VisualReview.page

    def stop_after_projection(self, start, allowed):
        result = original(self, start, allowed)
        self.authority.stop(self.grant, "replaced")
        return result

    monkeypatch.setattr(VisualReview, "page", stop_after_projection)
    with launch(binding) as client:
        r = client.get("/studio/visual-page-0", headers=headers["chosen"])
        assert r.status_code == 403 and "frames" not in r.text


def test_journal_requires_exact_grant_and_witness(journal_run, tmp_path):
    run, launch, headers, _, _ = journal_run
    binding = replace(run(), contact=None, partial=None)
    for changes in (dict(authority=None), dict(grant=None), dict(database=tmp_path / "other")):
        with pytest.raises(ValueError):
            replace(binding, **changes)
    for changes in (dict(generation=True), dict(generation=4), dict(domain="f"*32)):
        bad = replace(binding, grant=replace(binding.grant, **changes))
        with launch(bad) as client:
            assert client.get("/studio/visual-page-0", headers=headers["chosen"]).status_code == 403
    bad = replace(binding, witness=replace(binding.witness, native="f"*64))
    with launch(bad) as client:
        assert client.get("/studio/visual-page-0", headers=headers["chosen"]).status_code == 404
    with pytest.raises(PermissionError):
        binding.authority.review_delivery(binding.grant, binding.witness.attempt, permitted=lambda: 1)


def _evaluate_fixture(journal_run, labels, obscure=(), bridge=False, measurements=None, rim=None):
    from tools.contact_evaluation import Window, evaluate_mobile_contact, reference_digest

    run, _, _, calls, now = journal_run
    _, user = new_credential("chosen", "reviewer", 600)
    windows = tuple(Window(i*3600, (i+1)*3600, label) for i, label in enumerate(labels))
    sealed = []

    def freeze(profile):
        assert not calls
        sealed.append(reference_digest(profile, windows))

    binding = run("mobile", before_capture=freeze, obscure=obscure, bridge=bridge,
                  measurements=measurements, rim=rim)
    args = dict(binding=binding, user=user, windows=windows, expected_digest=sealed[0],
                permitted=lambda: True)
    return evaluate_mobile_contact, args, calls, now


@pytest.mark.parametrize("label,outcome", [("lift", "matched"), ("none", "false_candidate"),
                                           ("unknown", "unjudged"), ("deposit", "false_candidate")])
def test_contact_reference_ledger(journal_run, label, outcome):
    evaluate, args, calls, _ = _evaluate_fixture(
        journal_run, ("none", label, "none", "deposit", "none"))
    paths = args["binding"].database, args["binding"].authority.witness
    original = [p.read_bytes() for p in paths]
    result = evaluate(**args)
    assert result == evaluate(**args)
    assert original == [p.read_bytes() for p in paths] and len(calls) == 6
    assert result["physical"] == "abstain"
    assert [row["status"] for row in result["events"]] == [outcome, "matched"]
    assert result["events"][1]["delay_ticks"] == (3600, 7200)
    assert result["events"][0]["bracket"] == (3600, 7200)
    assert result["counts"].get("missed", 0) == int(label == "deposit")
    assert result["counts"].get("unknown_windows", 0) == int(label == "unknown")
    assert sum(sum(row["ticks"].values()) for row in result["windows"]) == 18000
    assert result["coverage"]["span_ticks"] == 18000


def test_contact_lost_evidence_preserves_miss(journal_run):
    evaluate, args, _, _ = _evaluate_fixture(
        journal_run, ("none", "lift", "none", "deposit", "none"), obscure=(2,))
    result = evaluate(**args)
    assert not result["events"]
    assert result["counts"]["missed"] == result["counts"]["positives"] == 2
    assert sum(w["ticks"].get("unknown", 0) for w in result["windows"]) == 7200


def test_contact_schedule_and_grants(journal_run):
    from tools.contact_evaluation import Window, reference_digest

    evaluate, args, _, now = _evaluate_fixture(
        journal_run, ("none", "lift", "none", "deposit", "none"))
    binding = args["binding"]
    windows = args["windows"]
    for bad in ((), windows[:-1], windows[1:], windows[::-1], windows + windows,
                (Window(False, 18000, "none"),), (Window(0, 18000, "slide"),),
                (Window(0, 1, "unknown"), Window(1, 18000, "none"))):
        with pytest.raises(ValueError):
            reference_digest(binding.profile, bad)
    with pytest.raises(ValueError):
        evaluate(**dict(args, windows=(Window(0, 18000, "none"),)))
    with pytest.raises(PermissionError):
        evaluate(**dict(args, user=new_credential("other", "reviewer", 600)[1]))
    for contact in (None, replace(binding.contact, permitted=lambda: False),
                    replace(binding.contact, witness=replace(binding.witness, native="e"*64))):
        with pytest.raises(PermissionError):
            evaluate(**dict(args, binding=replace(binding, contact=contact)))
    grants = iter([True]*8 + [False])
    with pytest.raises(PermissionError):
        evaluate(**dict(args, permitted=lambda: next(grants, False)))
    now[0] = 100
    with pytest.raises(PermissionError):
        evaluate(**args)


def test_contact_boundary_is_not_an_arbitrary_match(journal_run):
    evaluate, args, _, _ = _evaluate_fixture(
        journal_run, ("none", "lift", "unknown", "none", "none"), bridge=True)
    result = evaluate(**args)
    assert result["exposure_ticks"] == {"bounded": 10800, "intermediate": 7200}
    assert result["counts"]["boundary"] == result["counts"]["unresolved"] == 1
    assert result["counts"]["matched"] == result["counts"]["missed"] == 0
    assert result["events"][0]["bracket"] == (3600, 10800)
    assert result["events"][0]["delay_ticks"] is None


def _readings(profile):
    from sanvic.temporal import ObservationRef
    from tools.contact_gap import Reading, Vertical

    vertical = Vertical((139950, 140050), (39950, 40050), (-160100, -159900), (99900, 100100))
    for i, pts in enumerate(profile.native_pts):
        supported = i not in (2, 3)
        visible = (139950, 140050) if supported else (119950, 120050)
        yield Reading(ObservationRef(profile.clip, profile.expected_ns[i], i), pts, 1, vertical,
                      visible, 0 if supported else 500, supported, True, True)


@pytest.mark.parametrize("condition", ["bounded", "hidden", "wide", "unsupported",
                                       "uncalibrated", "lost", "discontinuous", "slide"])
def test_projective_measurement_to_verified_journal(journal_run, condition):
    def schedule(profile):
        rows = list(_readings(profile))
        if condition == "lost":
            rows[2] = None
        elif condition == "slide":
            for i in (2, 3):
                rows[i] = replace(rows[i], visible=rows[0].visible, supported=True, hidden_um=0)
        else:
            edit = {"bounded": {}, "hidden": dict(hidden_um=None), "wide": dict(hidden_um=7000),
                    "unsupported": dict(supported=None), "uncalibrated": dict(geometry_verified=False),
                    "discontinuous": dict(continuity_verified=False)}
            rows[2] = replace(rows[2], **edit[condition])
        return tuple(rows)

    labels = ("none",)*5 if condition == "slide" else ("none", "lift", "none", "deposit", "none")
    evaluate, args, calls, _ = _evaluate_fixture(journal_run, labels, measurements=schedule)
    result = evaluate(**args)
    assert result["physical"] == "abstain" and len(calls) == 6
    assert sum(result["exposure_ticks"].values()) == 18000
    if condition == "bounded":
        assert [e["action"] for e in result["events"]] == ["lift", "deposit"]
        assert result["counts"]["matched"] == 2
    elif condition == "discontinuous":
        # The cut forbids the lift. The two airborne rows establish a fresh origin.
        assert [e["action"] for e in result["events"]] == ["deposit"]
        assert result["counts"]["missed"] == result["counts"]["matched"] == 1
        assert result["exposure_ticks"]["cut"] == 3600
    else:
        assert not result["events"]
        assert result["counts"]["missed"] == (0 if condition == "slide" else 2)
        if condition in ("lost", "hidden", "wide", "uncalibrated"):
            assert result["exposure_ticks"]["unknown"] == 7200


def test_projective_binding_rejects_misalignment_and_withdrawal(journal_run):
    from sanvic.temporal import SessionClock
    from tools.contact_gap import projective_contact_observer
    from tools.contact_transition_lab import Profile

    run, _, _, _, _ = journal_run
    binding = run("mobile")
    p = binding.profile
    rows = tuple(_readings(p))
    options = dict(archive=p, clock=SessionClock("generated", p.clip, "video_position", "reported", 1),
                   profile=Profile(1000, 10000, 3000, 150000000, 40000000, 2, 600000000),
                   attempt=binding.witness.attempt, source_sha256=p.sha256, readings=rows,
                   evaluate_allowed=lambda: True, reviewer="chosen", review_allowed=lambda: True,
                   retain=lambda result: pytest.fail("No publication"))
    for bad in (dict(source_sha256="0"*64), dict(readings=rows[1:]), dict(readings=rows[::-1])):
        with pytest.raises(ValueError):
            projective_contact_observer(**dict(options, **bad))
    for change in (dict(pts=False), dict(pts=1), dict(ref=rows[1].ref), dict(segment=True),
                   dict(supported=1), dict(visible=(200000, 201000))):
        with pytest.raises(ValueError):
            projective_contact_observer(**dict(options, readings=(replace(rows[0], **change), *rows[1:])))
    grants = iter((True, True, False))
    with pytest.raises(PermissionError):
        projective_contact_observer(**dict(options, evaluate_allowed=lambda: next(grants)))


def _rim_scene(mode, allowed=lambda: True):
    import cv2
    from tools.contact_gap import Vertical
    from tools.contact_rim import RimView

    def draw(image, i):
        if mode == "missing" and i == 2:
            return
        y = 130 if i in (2, 3) else 150
        cv2.ellipse(image, (80+4*i, y), (19, 10), 0, 0, 360, (240,)*3, -1)
        if mode == "ambiguous" and i == 2:
            cv2.ellipse(image, (170, y), (19, 10), 0, 0, 360, (240,)*3, -1)

    def views(profile):
        plane = Vertical((160000,)*2, (60000,)*2, (-140000,)*2, (85000,)*2)
        return tuple(RimView(t, 1, (40, 110, 225, 176), plane, 1450, 0,
                             None if mode == "uncorroborated" else i not in (2, 3),
                             True, True) for i, t in enumerate(profile.native_pts))
    return draw, views, allowed


@pytest.mark.parametrize("mode", ["bounded", "ambiguous", "missing", "uncorroborated"])
def test_rim_single_capture_and_evaluation(journal_run, mode):
    evaluate, args, calls, _ = _evaluate_fixture(
        journal_run, ("none", "lift", "none", "deposit", "none"), rim=_rim_scene(mode))
    result = evaluate(**args)
    assert result["physical"] == "abstain" and len(calls) == 6
    assert sum(result["exposure_ticks"].values()) == 18000
    if mode == "bounded":
        assert [e["action"] for e in result["events"]] == ["lift", "deposit"]
        assert result["counts"]["matched"] == 2
    else:
        assert result["counts"]["missed"] == 2
        if mode != "uncorroborated":
            assert result["exposure_ticks"]["unknown"] == 7200


def test_rim_withdrawal_before_delivery(journal_run):
    run, _, _, calls, _ = journal_run
    with pytest.raises(PermissionError, match="Rim measurement withdrawn"):
        run("mobile", rim=_rim_scene("bounded", lambda: len(calls) < 3))
    assert len(calls) == 3
