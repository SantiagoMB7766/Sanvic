from fractions import Fraction

import pytest

from tools.studio_segments import rehearsal


@pytest.mark.parametrize("width,height,rate,count,rotated", [
    (128, 96, 5, 12, False), (160, 90, 30, 265, True), (64, 128, 24, 600, False),
])
def test_generated_session_preserves_unobserved_seams(width, height, rate, count, rotated):
    pytest.importorskip("av")
    plan = rehearsal(width, height, rate, count, rotated)
    assert sum(s["count"] for s in plan["segments"]) == count
    assert all(1 <= s["count"] <= 256 for s in plan["segments"])
    assert len(plan["seams"]) == len(plan["segments"]) - 1
    spans = sum(int(s["last_ns"]) - int(s["first_ns"]) for s in plan["segments"])
    withheld = sum(int(b) - int(a) for a, b in [plan["prefix"], *plan["seams"], plan["tail"]])
    assert spans + withheld == round(Fraction(count * 10**9, rate))
