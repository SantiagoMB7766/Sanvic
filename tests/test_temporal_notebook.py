"""Execute the checked-in synthetic evaluation notebook without Jupyter."""
import json
from pathlib import Path


def execute_notebook(filename, count):
    path = Path(__file__).resolve().parents[1] / "notebooks" / filename
    notebook = json.loads(path.read_text(encoding="utf-8"))
    assert notebook["nbformat"] == 4
    cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert len(cells) == count
    namespace = {"__name__": "__main__"}
    for index, cell in enumerate(cells):
        assert cell["execution_count"] is None
        assert cell["outputs"] == []
        # Only the version-controlled, reviewed synthetic notebook is executed.
        exec(compile("".join(cell["source"]), f"{path}:cell{index}", "exec"), namespace)
    return namespace


def test_temporal_evaluation_notebook():
    namespace = execute_notebook("01_temporal_evaluation.ipynb", 4)
    total = namespace["total"]
    assert total.counts.tp == total.counts.fp == total.counts.fn == total.counts.unknown == 1
    assert total.reviewed_observed_ns == 13_000_000_000
    assert total.counts.late_quantile_ns(95, include_missed=True) is None


def test_paired_temporal_notebook():
    import pytest

    lab = execute_notebook("02_paired_temporal.ipynb", 6)
    expected = {"velocity": (3, 0, 1), "head": (2, 1, 2), "agreement": (2, 0, 2)}
    assert len(lab["aligned"]) == 7
    extra = dict(lab["outputs"]["head"], extra=((), ()))
    with pytest.raises(ValueError, match="unmatched prediction sessions"):
        list(lab["trials_for"](extra))
    assert lab["head"].size == 5763
    for mode, counts in expected.items():
        total, groups = lab["reports"][mode]
        assert set(groups) == {"a", "b", "c"}
        assert (total.counts.tp, total.counts.fp, total.counts.fn) == counts
        assert total.observed_ns == (3100000000 if mode == "agreement" else 4300000000)
        assert not lab["outputs"][mode]["lost"][1]
        run = lab["run"]
        rows = lab["cases"]["up"][1]
        assert not run("eof", rows[:10], mode)[1]
        delayed = tuple((t + (300000000 if i >= 8 else 0), s) for i, (t, s) in enumerate(rows))
        assert not run("gap", delayed, mode)[1]
        with pytest.raises(ValueError, match="unordered"):
            run("bad", rows[:2] + rows[1:], mode)
    assert not run("uncertain", rows, "velocity", epsilon=.1)[1]

    for mode in expected:
        total, groups = lab["reports"][mode]
        fraction = .75 if mode == "velocity" else .5
        assert lab["latency"](total, 250000000) == (210000000, None, fraction)
        assert lab["latency"](total, 209999999)[2] == 0
        assert lab["latency"](groups["c"], 250000000)[2] is None
        if mode == "head":
            assert lab["sweep"][mode, .026] is total
        else:
            assert 0 < lab["sweep"][mode, .024].observed_ns < total.observed_ns
            assert lab["sweep"][mode, .026].observed_ns == 0
            assert lab["sweep"][mode, .026].counts.fn == 4

    for result in lab["comparisons"].values():
        assert result["delta"]["recall"] == -.25
        assert result["leave_one_group_out"]["a"]["recall"] == 0
        stats = result["bootstrap"]["metrics"]["recall"]
        assert stats["defined"] + stats["undefined"] == 1000
        assert stats["undefined"] > 0 and stats["percentile_95"] is None
    with pytest.raises(ValueError, match="unpaired"):
        lab["paired"](groups, {"a": groups["a"]})

    check = lab["excludes_contact"]
    bands = lab["bands"]
    assert check(*bands, 100000000, 17999)
    assert not check(*bands, 100000000, 18000)
    assert not check((-1, 0), (-1, 0), 1, 0)
    with pytest.raises(ValueError, match="incompatible"):
        check(*bands, 1, 0)
    with pytest.raises(ValueError, match="invalid"):
        check(*bands, True, 12)


def test_generated_video_to_notebook(tmp_path):
    """Check the lossless import, declared clock and a pixel-derived velocity."""
    from hashlib import sha256

    import cv2
    import numpy as np

    from tools.action_dino_import import import_clips
    from tools.action_dino_lab import _pixels

    origin, step = 2**53 + 1, 100_000_000
    clips = []
    for name in ("rise", "still", "lost"):
        path = tmp_path / (name + ".avi")
        writer = cv2.VideoWriter(str(path), cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*"FFV1"),
                                 10, (64, 48))
        frames = []
        try:
            assert writer.isOpened()
            for i in range(13):
                image = np.zeros((48, 64, 3), dtype=np.uint8)
                y = 30 if name == "still" else 30 - min(5, max(0, i-4))
                item = dict(index=i, pts=str(origin + step*i), edge="covered" if i else "start")
                if name == "lost" and i == 8:
                    item["status"] = "occlusion"
                else:
                    image[y:y+3, 10:13] = 255
                    item["target"] = "lift" if name != "still" and 5 <= i <= 9 else "idle"
                writer.write(image)
                frames.append(item)
        finally:
            writer.release()
        clips.append(dict(clip=name, session=name, group="static" if name == "still" else "moving",
                          split="dev", permit="approved:dev", frames=frames, width=64, height=48,
                          video=path.name, sha256=sha256(path.read_bytes()).hexdigest(),
                          duration=str(origin + 13*step)))
    source, batch = tmp_path / "input.json", tmp_path / "batch"
    source.write_text(json.dumps(clips), encoding="utf-8")
    import_clips(source, batch)
    lab = execute_notebook("02_paired_temporal.ipynb", 6)
    predictions = {}
    for clip in json.loads((batch / "clips.json").read_bytes()):
        rows = []
        for i, frame in enumerate(clip["frames"]):
            timestamp = int(frame["pts"])
            assert timestamp == origin + i*step
            sample = None
            if frame["status"] == "ok":
                pixels = _pixels(batch, frame)
                ys, _ = np.nonzero(pixels[:, :, 0])
                assert len(ys) == 9
                # Ten pixels per unit, upwards positive. No target passed to the notebook.
                sample = (-float(ys.mean()) / 10, np.zeros(384))
            rows.append((timestamp, sample))
        name = clip["clip"]
        _, predictions[name] = lab["run"](name, rows, "velocity")
    action, = predictions["rise"]
    assert action.label == 0
    assert action.span == lab["Interval"](origin + 5*step, origin + 10*step)
    assert action.confirmation_ns == origin + 7*step
    assert predictions["still"] == predictions["lost"] == ()
