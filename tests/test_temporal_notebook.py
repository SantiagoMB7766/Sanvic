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


def test_virtual_video_to_notebook(tmp_path):
    """Compare indistinguishable DEV observations after the real importer."""
    from dataclasses import asdict
    from fractions import Fraction as Q
    from hashlib import file_digest, sha256

    import cv2
    import numpy as np

    from sanvic.offline_virtual_lab import base_side, fixtures, observations, truth_at
    from tools.action_dino_import import import_clips
    from tools.action_dino_lab import _pixels

    origin = 2**53 + 1
    dense = tuple(Q(i, 10) for i in range(11))
    sparse = (Q(0), Q(1))
    scenes = fixtures()
    cases = [(scene, dense) for scene in scenes]
    cases += [(scene, sparse) for scene in scenes if scene.group == "time_pair"]
    groups = {}
    clips = []
    expected = {}
    for k, (scene, times) in enumerate(cases):
        name = f"v{k}"
        group = groups.setdefault(scene.group, f"g{len(groups)}")
        step = int((times[1] - times[0]) * 10**9)
        path = tmp_path / (name + ".avi")
        writer = cv2.VideoWriter(str(path), cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*"FFV1"),
                                 10**9 / step, (160, 128))
        frames = []
        expected[name] = []
        try:
            assert writer.isOpened()
            for i, (pts, image) in enumerate(observations(scene, times)):
                seen = bool((image[:, :, 1] == 220).any())
                # The importer requires a DEV target. This placeholder is not
                # a physical reference, is never used for fit, and is stripped below.
                item = dict(index=i, pts=str(origin + pts), edge="covered" if i else "start")
                if seen:
                    item["target"] = "idle"
                else:
                    item["status"] = "occlusion"
                writer.write(image)
                frames.append(item)
                expected[name].append((origin + pts, sha256(image.tobytes()).hexdigest() if seen else None))
        finally:
            writer.release()
        with path.open("rb") as stream:
            digest = file_digest(stream, "sha256").hexdigest()
        clips.append(dict(clip=name, session=name, group=group, split="dev", permit="approved:dev",
                          frames=frames, width=160, height=128, video=path.name, sha256=digest,
                          duration=str(origin + int(times[-1] * 10**9) + step)))

    source, batch = tmp_path / "input.json", tmp_path / "batch"
    source.write_text(json.dumps(clips), encoding="utf-8")
    import_clips(source, batch)
    lab = execute_notebook("02_paired_temporal.ipynb", 6)
    imported = json.loads((batch / "clips.json").read_bytes())
    assert len(imported) == 11 and len({clip["group"] for clip in imported}) == 7
    signatures, decisions, naive = {}, {}, {}
    admitted = 0
    for clip in imported:
        name = clip["clip"]
        rows, right_edges, signature = [], [], []
        gate = None
        for i, frame in enumerate(clip["frames"]):
            timestamp = int(frame["pts"])
            sample, right, digest = None, None, None
            if frame["status"] == "ok":
                pixels = _pixels(batch, {key: frame[key] for key in ("sha256", "height", "width")})
                digest = sha256(pixels.tobytes()).hexdigest()
                ys, xs = np.nonzero(np.all(pixels == (0, 220, 0), axis=2))
                assert len(xs)
                if i == 0:
                    _, gx = np.nonzero(np.all(pixels == (100, 100, 100), axis=2))
                    gate = int(gx.max())
                right = int(xs.max())
                # Diagnostic vertical signal only, not a physical crossing label.
                y = -float(ys.mean()) / 10
                vector = np.zeros(384)
                vector[0] = y
                sample = y, vector
                admitted += 1
            else:
                assert "target" not in frame and "sha256" not in frame
                assert frame["edge"] == "uncovered"
                assert clip["frames"][i + 1]["edge"] == "uncovered"
            rows.append((timestamp, sample))
            right_edges.append(right)
            signature.append((timestamp, digest))
        assert signature == expected[name]
        signatures[name] = signature
        # The estimator receives only PTS and pixel-derived vectors; use the
        # same opaque session for all replays to remove identity as a signal.
        decisions[name] = {
            mode: lab["run"]("virtual", rows, mode) for mode in lab["modes"]
        }
        assert gate is not None
        naive[name] = None if None in right_edges else any(x > gate for x in right_edges)

    assert admitted == 102
    assert len(list(batch.glob("*.bgr"))) == len({
        digest for signature in signatures.values() for _, digest in signature if digest is not None
    })
    for a, b in (("v0", "v1"), ("v9", "v10")):
        assert signatures[a] == signatures[b]
        assert decisions[a] == decisions[b]
        assert naive[a] == naive[b]
    assert all(result == ((), ()) for name in ("v9", "v10") for result in decisions[name].values())
    for observed, _ in decisions["v6"].values():
        assert all(not (cell.start_ns < origin + 500_000_000 < cell.end_ns)
                   for cell in observed)

    def sealed_predictions():
        report = {
            name: {mode: [[asdict(cell) for cell in observed],
                          [asdict(candidate) for candidate in predicted]]
                   for mode, (observed, predicted) in modes.items()}
            for name, modes in decisions.items()
        }
        return sha256(json.dumps([report, naive], sort_keys=True).encode()).hexdigest()

    seal = sealed_predictions()
    # Open the fixture-specific physical reference only after replay/seal.
    # This is a generated counterexample, not blinded or adopted T01 truth.
    reference = {
        f"v{k}": base_side(truth_at(scene, Q(0))) == "left"
        and any(base_side(truth_at(scene, t)) == "right" for t in (Q(1, 2), Q(1)))
        for k, (scene, _) in enumerate(cases)
    }
    assert reference["v0"] and not reference["v1"]
    assert not reference["v9"] and reference["v10"]
    assert {name for name, positive in reference.items() if positive} == {"v0", "v5", "v6", "v10"}
    assert {name for name, value in naive.items() if value is True} == {"v0", "v1", "v2", "v5", "v7"}
    assert {name for name, value in naive.items() if value is None} == {"v6"}
    assert sealed_predictions() == seal
