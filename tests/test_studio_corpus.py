import json

import pytest

from tools.studio_corpus import inventory


def row(split, name):
    return dict(clip=name, session=name, group=name, split=split, permit="approved:" + split,
                sha256=name*64, video=name+".avi", width=16, height=16, duration="1000000000",
                frames=[dict(index=i, pts=str(i*100000000), edge="start" if not i else "covered",
                             target="lift") for i in range(6)])


def test_inventory_exposes_overlapping_support_and_leakage(tmp_path):
    path = tmp_path / "input.json"
    train, dev = row("train", "a"), row("dev", "b")
    dev["frames"][3]["edge"] = "uncovered"
    path.write_text(json.dumps([train, dev]))
    report = inventory(path)["splits"]
    assert report["train"]["sessions"] == 1
    assert report["train"]["overlapping_window_targets"] == {"lift": 2}
    assert "lift" in report["dev"]["missing_targets"]
    dev["group"] = train["group"]
    path.write_text(json.dumps([train, dev]))
    with pytest.raises(ValueError, match="leakage"):
        inventory(path)


def test_inventory_rejects_non_development_split_before_paths(tmp_path):
    path = tmp_path / "input.json"
    path.write_text('[{"split":"other"}]')
    with pytest.raises(ValueError, match="TRAIN/DEV"):
        inventory(path)
