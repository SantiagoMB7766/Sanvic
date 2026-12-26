from contextlib import contextmanager
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
from io import BytesIO
import json

import cv2
import numpy as np
import pytest

from sanvic.offline_reviewed_crop import ReviewedCrop
from tools import reviewed_frames as rf


def selection():
    # 90 degrees clockwise, non-square frame, VFR and omitted middle frame.
    matrix = (0, 65536, 0, -65536, 0, 0, 0, 0, 1 << 30)
    data = BytesIO()
    expected, selected = {}, []
    for i, t in enumerate((6, 31, 57)):
        data.write(json.dumps([24, 16, matrix, "1/600", t], separators=(",", ":")).encode()+b"\n")
        if i == 1:
            continue
        image = np.arange(16*24*3, dtype=np.uint8).reshape(16, 24, 3) + i
        data.write(image.tobytes())
        crop = ReviewedCrop(16, 24, i, 3, 10+i, 21)
        expected[i] = np.rot90(image, -1)[3:21, i:10+i].copy()
        selected.append(rf.Selection(i, crop, sha256(expected[i]).hexdigest()))
    data.write(b'["end",81]\n')
    return rf.Plan("a"*64, 24, 16, matrix, Fraction(1, 600), (6, 31, 57), 81,
                   tuple(selected)), data.getvalue(), expected


def reader(monkeypatch, raw):
    @contextmanager
    def open_frames(source, plan):
        yield BytesIO(raw)
    monkeypatch.setattr(rf, "_reader", open_frames)


def test_vfr_crop_sequence_and_recheck(monkeypatch, tmp_path):
    plan, raw, expected = selection()
    reader(monkeypatch, raw)
    dest = tmp_path/"result"
    pin = plan.digest()
    receipt = rf.derive(tmp_path/"input", dest, plan, lambda p: p == pin)
    rf.verify(dest, plan, receipt)
    rows = json.loads((dest/"receipt.json").read_text())["rows"]
    assert [r["ns"] for r in rows] == [10000000, 95000000]
    assert len(list(dest.iterdir())) == 3
    for i, pixels in expected.items():
        np.testing.assert_array_equal(cv2.imread(str(dest/f"frame-{i:04d}.png")), pixels)
    with pytest.raises(ValueError):
        rf.verify(dest, replace(plan, ticks=(6, 32, 57)), receipt)
    with pytest.raises(ValueError):
        rf.derive(tmp_path/"input", dest, plan, lambda p: True)
    (dest/"frame-0002.png").write_bytes((dest/"frame-0000.png").read_bytes())
    with pytest.raises(ValueError):
        rf.verify(dest, plan, receipt)


@pytest.mark.parametrize("case", ["missing", "extra", "pts", "pixels", "clock", "matrix", "end"])
def test_no_partial_output(monkeypatch, tmp_path, case):
    plan, raw, _ = selection()
    changed = {
        "missing": raw[:-1], "extra": raw+b"\n", "pts": raw.replace(b",31]", b",32]"),
        "pixels": raw.replace(bytes(range(226)), bytes(226)),
        "clock": raw.replace(b"1/600", b"1/599"),
        "matrix": raw.replace(b"65536", b"65535"), "end": raw.replace(b",81]", b",82]"),
    }[case]
    assert changed != raw
    reader(monkeypatch, changed)
    with pytest.raises(ValueError):
        rf.derive(tmp_path/"input", tmp_path/"out", plan, lambda _: True)
    assert not list(tmp_path.iterdir())


def test_guard_before_open_and_withdrawal_after_last_read(monkeypatch, tmp_path):
    plan, raw, _ = selection()
    for denied in (1, False, None):
        with pytest.raises(PermissionError):
            rf.derive(tmp_path/"missing", tmp_path/"out", plan, lambda _: denied)
    reader(monkeypatch, raw)
    checks = iter([True]*8+[False])
    with pytest.raises(PermissionError):
        rf.derive(tmp_path/"in", tmp_path/"out", plan, lambda _: next(checks))
    assert not list(tmp_path.iterdir())


def test_bad_plan_fails_before_io():
    plan, _, _ = selection()
    a, b = plan.selected
    for q in ((), (b, a), (a, a), (replace(a, index=True),), (replace(b, index=3),),
              (replace(a, bgr_sha256=""),)):
        with pytest.raises(ValueError):
            replace(plan, selected=q)
    for updates in (dict(ticks=(7, 7, 56)), dict(matrix=None), dict(end_tick=56),
                    dict(ticks=(True, 31, 56)), dict(unit=0.1), dict(ticks=(7, 31, 56))):
        with pytest.raises(ValueError):
            replace(plan, **updates)
