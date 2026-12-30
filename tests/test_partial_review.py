from dataclasses import replace

import pytest

from sanvic.offline_bottle_tracking import PartialSupport
from sanvic.temporal import ObservationRef
from test_visual_crossing_execute import fixture
from tools.partial_review import PartialReview, partial_observer
from tools.visual_delivery import Witness


def setup(tmp_path):
    _, archive = fixture(tmp_path, n=5)
    witness = Witness("1"*64, "2"*64, "3"*64, "4"*64)

    def region(i):
        return PartialSupport(ObservationRef(archive.clip, archive.expected_ns[i], i),
                              "top", ((20., 30.), (49., 31.), (48., 50.), (19., 49.)), .91, .21)
    return archive, witness, region


def page(archive, start, stop):
    width, height = archive.projection.grid_size
    return dict(start=start, stop=stop, total_frames=len(archive.expected_ns),
                grid=dict(width=width, height=height),
                frames=[dict(index=i, ns=str(archive.expected_ns[i]), pts=str(archive.native_pts[i]))
                        for i in range(start, stop)])


def test_partial_review_discloses_only_current_exact_native_page(tmp_path):
    archive, witness, region = setup(tmp_path)
    result = PartialReview(archive, witness, "reviewer", (region(1), region(4)), lambda: True)
    assert result.allows(witness, "reviewer")
    assert not result.allows(witness, "other")
    assert not result.allows(replace(witness, native="a"*64), "reviewer")
    first = page(archive, 0, 3)
    result.annotate(first)
    assert first["partial_diagnostics"] is True
    assert [i for i, row in enumerate(first["frames"]) if "partial_lab" in row] == [1]
    assert first["frames"][1]["partial_lab"] == dict(side="top", corners=region(1).corners,
                                                    min_ncc=.91, separation=.21)
    other = page(archive, 3, 5)
    result.annotate(other)
    assert "partial_lab" not in other["frames"][0]
    assert other["frames"][1]["partial_lab"]["corners"] == region(4).corners
    assert "ref" not in other["frames"][1]["partial_lab"]


@pytest.mark.parametrize("change", [
    {"side": "hidden"}, {"min_ncc": True}, {"min_ncc": float("nan")}, {"min_ncc": .4},
    {"separation": -1}, {"separation": float("inf")}, {"separation": .01},
    {"corners": ((0., 0.), (0., 0.), (1., 1.), (0., 1.))},
    {"corners": ((20., 30.), (49., 31.), (48., 50.), (-1., 49.))},
    {"corners": ((20., 30.), (48., 50.), (49., 31.), (19., 49.))},
    {"corners": ((10**400, 30.), (49., 31.), (48., 50.), (19., 49.))},
    {"corners": ((True, 30.), (49., 31.), (48., 50.), (19., 49.))},
])
def test_partial_region_malformed_rejected(tmp_path, change):
    archive, witness, region = setup(tmp_path)
    with pytest.raises(ValueError):
        PartialReview(archive, witness, "reviewer", (replace(region(1), **change),), lambda: True)


def test_partial_regions_must_be_ordered_unique_and_bound(tmp_path):
    archive, witness, region = setup(tmp_path)
    for regions in ((region(0),), (region(2), region(1)), (region(1), region(1)),
                    (replace(region(1), ref=ObservationRef("other", 40_000_000, 1)),),
                    (replace(region(1), ref=ObservationRef(archive.clip, 41_000_000, 1)),)):
        with pytest.raises(ValueError):
            PartialReview(archive, witness, "reviewer", regions, lambda: True)


def test_partial_page_validation_and_revocation_are_before_projection(tmp_path):
    archive, witness, region = setup(tmp_path)
    good = PartialReview(archive, witness, "reviewer", (region(1),), lambda: True)
    bad = page(archive, 0, 3)
    bad["frames"][2]["ns"] = "9007199254740993"
    with pytest.raises(ValueError):
        good.annotate(bad)
    assert "partial_diagnostics" not in bad and "partial_lab" not in bad["frames"][1]
    gates = iter((True, False))
    revoked = replace(good, permitted=lambda: next(gates))
    denied = page(archive, 0, 3)
    with pytest.raises(PermissionError):
        revoked.annotate(denied)
    assert "partial_diagnostics" not in denied and "partial_lab" not in denied["frames"][1]


def test_partial_observer_one_attempt_and_separate_review_gate(tmp_path):
    archive, witness, region = setup(tmp_path)
    retained = []
    live = [False]

    def make():
        return partial_observer(archive, attempt=witness.attempt, reviewer="reviewer",
                                review_allowed=lambda: live[0], retain=retained.append)

    for actual, seal, closed in ((replace(archive), witness, True),
                                 (archive, replace(witness, attempt="9"*64), True),
                                 (archive, witness, False)):
        with pytest.raises(ValueError):
            make()(actual, seal, (region(1),), closed, lambda: True)
    with pytest.raises(PermissionError):
        make()(archive, witness, (region(1),), True, lambda: False)
    assert not retained
    observer = make()
    observer(archive, witness, (region(1),), True, lambda: True)
    assert not retained[0].allows(witness, "reviewer")
    live[0] = True
    assert retained[0].allows(witness, "reviewer")
    with pytest.raises(ValueError):
        observer(archive, witness, (), True, lambda: True)
    assert len(retained) == 1
