"""Generated clocks and evidence only. No archive or detector setup."""
from dataclasses import replace

from sanvic.offline_bottle_tracking import VisualTrack
from sanvic.temporal import ObservationRef, SessionClock
from tools.contact_review import contact_observer
from tools.contact_transition_lab import GapWitness, Profile
from tools.visual_delivery import Witness
from test_visual_crossing_execute import fixture

import pytest


@pytest.mark.parametrize("cut", [False, True])
def test_confirmation_across_page_edge(tmp_path, cut):
    _, archive = fixture(tmp_path, 34)
    seal = Witness("a"*64, "b"*64, "c"*64, "d"*64)
    clock = SessionClock("generated", archive.clip, "video_position", "reported", 1666667)
    tracks = tuple(VisualTrack(ObservationRef(archive.clip, ns, i), (.5, .5),
                               ((0., 0.), (1., 0.), (1., 1.), (0., 1.)), 1,
                               "seed" if not i else "reacquired" if cut and i == 31 else "flow")
                   for i, ns in enumerate(archive.expected_ns))
    retained = []

    def provider(track):
        supported = track.ref.frame_index < 31
        bounds = (-50, 50) if supported else (12000, 13000)
        return GapWitness(track.ref, 1, bounds, supported, True, True)

    observer = contact_observer(
        archive, clock, Profile(1000, 10000, 3000, 150000000, 40000000, 2, 600000000),
        provider=provider, attempt=seal.attempt, evaluate_allowed=lambda: True,
        reviewer="chosen", review_allowed=lambda: True, retain=retained.append)
    for args in ((archive, seal, tracks, False), (archive, replace(seal, attempt="f"*64), tracks, True),
                 (replace(archive), seal, tracks, True)):
        with pytest.raises(ValueError):
            observer(*args, lambda: True)
    assert not retained
    observer(archive, seal, tracks, True, lambda: True)
    with pytest.raises(ValueError):
        observer(archive, seal, tracks, True, lambda: True)
    binding, = retained
    frames = [dict(index=i, ns=str(t)) for i, t in enumerate(archive.expected_ns)]
    for start in (0, 32):
        binding.annotate(dict(total_frames=34, start=start, frames=frames[start:start+32]))
    events = [f["contact_lab"]["candidate"] for f in frames if "candidate" in f["contact_lab"]]
    if cut:
        assert frames[31]["contact_lab"]["cut"] == "reacquired"
        assert not events
    else:
        assert events == [dict(action="lift", old=30, new=31, confirmed=32)]
        assert "candidate" in frames[32]["contact_lab"]
    frames[33]["ns"] = "0"
    with pytest.raises(ValueError):
        binding.annotate(dict(total_frames=34, start=32, frames=frames[32:]))
