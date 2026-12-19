import json

import pytest

from test_detector_soak_pair import report_for
from tools.detector_soak_review import _timing, review
from tools.detector_soak_summary import compare_soaks


def test_slow_intervals_include_ends_but_not_threshold():
    rows = [
        dict(inference_wall_seconds=t, forwards=1, wall_ns=(t + 1) * 10**9)
        for t in (4, 4, 2, 2, 3, 2, 2, 2, 5)
    ]
    result = _timing(rows)
    assert result["spans"] == [
        dict(first=0, last=1, start_s=0, end_s=10),
        dict(first=8, last=8, start_s=29, end_s=35),
    ]
    assert result["median_ms"] == 2000 and result["max_ms"] == 5000
    assert result["slow_inference_share"] == pytest.approx(13 / 26)


def bundle(folder, mixed=False):
    for blocks, cycles in [(3, 2), (60, 20)]:
        pair = []
        for name in ("yolox-s", "nanodet"):
            row = report_for(name, blocks, cycles)
            if mixed and blocks == 60:
                row["revision"]["sha"] = "2" * 40
            for b in row["blocks"]:
                b["inference_wall_seconds"] = 1.0
            pair.append(row)
            (folder / f"{name}-{blocks}.json").write_text(
                json.dumps(row), encoding="utf-8"
            )
        summary = dict(
            revision=row["revision"]["sha"],
            environment=row["environment"],
            blocks=blocks,
            results=compare_soaks(*pair),
        )
        (folder / f"summary-{blocks}.json").write_text(
            json.dumps(summary), encoding="utf-8"
        )


def test_recompute_both_and_detect_modified_summary(tmp_path):
    bundle(tmp_path)
    assert all(not x["spans"] for x in review(tmp_path).values())
    p = tmp_path / "summary-3.json"
    d = json.loads(p.read_bytes())
    d["results"][0]["deterministic"] = 1
    p.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(ValueError, match="Summary"):
        review(tmp_path)


def test_separately_valid_profiles_from_different_revisions(tmp_path):
    bundle(tmp_path, mixed=True)
    with pytest.raises(ValueError, match="Mixed"):
        review(tmp_path)


@pytest.mark.parametrize("data", [b'{"x":1,"x":1}', b" " * (1024**2 + 1)])
def test_bad_files(tmp_path, data):
    (tmp_path / "yolox-s-3.json").write_bytes(data)
    with pytest.raises(ValueError):
        review(tmp_path)
