"""Pair preparation with fabricated schedules; no model, reference or PNG reads by the check."""

from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
import json

import pytest

import test_bottle_scope as single
from tools import bottle_pair as pair
from tools import bottle_handoff as hand
from tools import bottle_production as prod
from tools.bottle_scope import _check_selection


def _review(root, partition="train"):
    single.examples.generate(root, partition)
    m = root/"prepared"
    corpus = hand.Corpus(partition, m/"manifest.jsonl", m/"media-index.jsonl",
                         m/"provenance.jsonl", root/"references")
    request = prod.Request(corpus, root/"plan", single.examples._digest(root/"plan"),
                           root/"schedule", m, "baseline", root/"y.onnx", root/"left")
    other = replace(request, role="candidate", weights=root/"n.onnx", destination=root/"right")
    a, b = single._scope(request), single._scope(other)
    copies = tuple(replace(x, permission_sha256="7"*64) for x in b.copies)
    return pair.PairReview(a, replace(b, valid_from=115, valid_until=190, copies=copies), 20)


@pytest.fixture
def review(tmp_path):
    return _review(tmp_path.resolve())


def _pins(review):
    left = single._pin(review.baseline)
    right = single._pin(review.candidate)
    payload = ["bottle-pair-metadata-train-v1", left, right, review.reserve_seconds]
    return (sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest(), left, right)


def _run(review, **overrides):
    allowed = _pins(review)
    kw = dict(recipient="lab", resolve=lambda: review,
              current=lambda key: key in allowed, clock=lambda: 120)
    return pair.check_pair(**(kw | overrides))


def _request(review, **updates):
    return replace(review, candidate=replace(
        review.candidate, request=replace(review.candidate.request, **updates)))


def test_one_pass_on_five_shared_metadata_files_only(review, monkeypatch):
    r = review.baseline.request
    expected = [r.plan, r.corpus.manifest, r.corpus.provenance, r.corpus.media_index, r.schedule]
    # Missing other assets cannot affect the metadata check; neither request
    # could actually be run on this tree.
    r.corpus.annotations.unlink()
    for png in (r.media_root/"images").iterdir():
        png.unlink()
    opened = []
    real = hand._regular

    @contextmanager
    def observe(path):
        assert path in expected
        opened.append(path)
        with real(path) as stream:
            yield stream

    monkeypatch.setattr(hand, "_regular", observe)
    monkeypatch.setattr(prod, "_load", lambda *args: pytest.fail("Attempted inference"))
    assert _run(review) == pair.PairSummary(_pins(review)[0], r.plan_sha256, 3, 120, 190)
    assert opened == expected
    assert not r.destination.exists() and not review.candidate.request.destination.exists()


@pytest.mark.parametrize("name", ["version", "geometry_sha256", "exposure_sha256", "recipe_sha256"])
def test_two_individually_consistent_scopes_can_disagree_on_preparation(review, name):
    b = review.candidate
    other = replace(b.copies[1], **{name: "r3" if name == "version" else "9"*64})
    altered = replace(b, copies=(b.copies[0], other, b.copies[2]))
    _check_selection(review.baseline, lambda: None)
    _check_selection(altered, lambda: None)
    with pytest.raises(ValueError, match="Different prepared"):
        _run(replace(review, candidate=altered))


def test_permission_can_differ_but_both_records_are_still_bound(review):
    a, b = review.baseline, review.candidate
    assert a.copies[0].permission_sha256 != b.copies[0].permission_sha256
    altered = replace(review, candidate=replace(b, copies=a.copies))
    assert _run(altered).review_sha256 != _run(review).review_sha256
    with pytest.raises(PermissionError):
        _run(altered, current=lambda key: key in _pins(review))


def test_unselected_history_and_holds_are_part_of_the_pair(review):
    b = review.candidate
    for variant in (replace(b, withheld_sha256=frozenset()),
                    replace(b, origins=b.origins[::-1]),
                    replace(b, origins=(*b.origins[:-1], replace(b.origins[-1], exposed=False)))):
        _check_selection(variant, lambda: None)
        with pytest.raises(ValueError, match="histories"):
            _run(replace(review, candidate=variant))


@pytest.mark.parametrize("change", ["order", "missing", "both_wrong", "missing_origin", "held"])
def test_selection_and_history_must_also_match_the_pinned_metadata(review, change):
    def changed(scope):
        if change == "order":
            return replace(scope, copies=scope.copies[::-1])
        if change == "missing":
            return replace(scope, copies=scope.copies[:-1])
        if change == "missing_origin":
            return replace(scope, origins=scope.origins[1:])
        if change == "held":
            return replace(scope, withheld_sha256=frozenset({scope.origins[0].sha256}))
        row = replace(scope.copies[0], pixels_sha256="a"*64)
        return replace(scope, copies=(row, *scope.copies[1:]))
    with pytest.raises((ValueError, PermissionError)):
        _run(pair.PairReview(changed(review.baseline), changed(review.candidate), 10))


@pytest.mark.parametrize("field", [
    "media_root", "plan", "schedule", "plan_sha256", "manifest", "media_index", "annotations", "provenance",
])
def test_plan_and_file_names_must_match_exactly_before_any_read(review, field, monkeypatch):
    r = review.candidate.request
    path = r.plan.parent/"other"
    if hasattr(r.corpus, field):
        other = _request(review, corpus=replace(r.corpus, **{field: path}))
    else:
        other = _request(review, **{field: "1"*64 if field == "plan_sha256" else path})
    monkeypatch.setattr(hand, "_regular", lambda *args: pytest.fail("Opened files"))
    with pytest.raises(ValueError, match="same plan"):
        _run(other)


def test_separate_locations_no_metadata_aliases(review):
    a = review.baseline.request
    for dest in (a.destination, a.destination/"nested", a.destination.parent, a.media_root,
                 a.media_root/"new", a.weights, a.corpus.manifest, a.destination.with_name("LEFT")):
        with pytest.raises(ValueError, match="destinations"):
            _run(_request(review, destination=dest))
    for path in (a.corpus.annotations, a.plan, a.weights, a.media_root/"images"/"x", a.plan/"file",
                 a.media_root, a.media_root/"images"):
        with pytest.raises(ValueError, match="names"):
            _run(_request(review, weights=path))
    x = a.weights.with_name("é")
    y = a.weights.with_name("e\u0301")
    left = replace(review.baseline, request=replace(a, weights=x))
    with pytest.raises(ValueError, match="names"):
        _run(replace(_request(review, weights=y), baseline=left))


@pytest.mark.parametrize("field", ["plan", "schedule", "manifest", "media_index", "provenance"])
def test_changed_shared_metadata_rejected(review, field):
    r = review.baseline.request
    path = getattr(r.corpus if hasattr(r.corpus, field) else r, field)
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises((ValueError, PermissionError)):
        _run(review)


@pytest.mark.parametrize("duplicate", ["source", "pixels"])
def test_repeated_input_rejected_even_if_common_to_both_arms(review, duplicate, monkeypatch):
    def altered(scope):
        x, y, z = scope.copies
        if duplicate == "source":
            y = replace(y, original_sha256=x.original_sha256)
        else:
            y = replace(y, pixels_sha256=x.pixels_sha256, width=x.width, height=x.height)
        return replace(scope, copies=(x, y, z))

    monkeypatch.setattr(hand, "_regular", lambda *args: pytest.fail("Opened files"))
    with pytest.raises(ValueError, match="Repeated"):
        _run(pair.PairReview(altered(review.baseline), altered(review.candidate), 15))


def test_both_arms_agree_but_no_arm_is_launched(review, monkeypatch):
    # A legitimate shared permission record is possible if it covers both
    # purposes. The host still has two distinct production commitments.
    b = replace(review.candidate, copies=review.baseline.copies)
    review = replace(review, candidate=b)
    monkeypatch.setattr(prod, "_capture", lambda *args: pytest.fail("Attempted inference"))
    valid = _pins(review)
    assert len(set(valid)) == 3
    assert _run(review, current=lambda key: key in valid).images_per_arm == 3
    for missing in valid:
        with pytest.raises(PermissionError):
            _run(review, current=lambda key: key in valid and key != missing)


@pytest.mark.parametrize("seconds", [0, -1, True, 1.0, 2**63, None])
def test_invalid_reserve(review, seconds):
    with pytest.raises(ValueError):
        replace(review, reserve_seconds=seconds)


def test_both_intervals_apply_with_inclusive_start_and_exclusive_expiry(review):
    assert _run(review, clock=lambda: 115).checked_at == 115
    assert _run(review, clock=lambda: 170).common_until == 190
    for t in (114, 171, 190, 200, True, 115.0):
        with pytest.raises(PermissionError):
            _run(review, clock=lambda: t)
    late = replace(review, baseline=replace(review.baseline, valid_from=171))
    with pytest.raises(PermissionError, match="window"):
        _run(late, clock=lambda: 171)
    no_overlap = replace(review, baseline=replace(review.baseline, valid_from=190))
    with pytest.raises(PermissionError, match="window"):
        _run(no_overlap, clock=lambda: 190)
    shorter = replace(review, reserve_seconds=5)
    with pytest.raises(PermissionError):
        _run(shorter, current=lambda key: key in _pins(review))


def test_three_live_records_and_monotonic_clock_through_return(review):
    consulted = []
    _run(review, current=lambda key: consulted.append(key) is None)
    rounds = len(consulted)//3
    assert rounds >= 11 and consulted == list(_pins(review))*rounds
    for i in range(len(consulted)):
        allowed = iter([True]*i + [False])
        with pytest.raises(PermissionError):
            _run(review, current=lambda key: next(allowed))
    for i in range(1, rounds):
        for wrong in (119, 171):
            ticks = iter([120]*i + [wrong])
            with pytest.raises(PermissionError):
                _run(review, clock=lambda: next(ticks))


def test_host_identity_and_scope_type_before_opening(review, monkeypatch):
    monkeypatch.setattr(hand, "_regular", lambda *args: pytest.fail("Opened files"))
    with pytest.raises(ValueError):
        replace(review, baseline=review.candidate)
    with pytest.raises(ValueError):
        replace(review, candidate=None)
    for kw in (dict(resolve=lambda: None), dict(current=lambda key: 1), dict(recipient="other")):
        with pytest.raises(PermissionError):
            _run(review, **kw)
    with pytest.raises(PermissionError):
        _run(replace(review, candidate=replace(review.candidate, recipient="other")))


def test_dev_validation_is_outside_this_train_preparation(tmp_path):
    with pytest.raises(PermissionError):
        _run(_review(tmp_path.resolve(), "validation"))
