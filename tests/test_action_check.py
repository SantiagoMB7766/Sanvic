"""Recovery from generated, interrupted or damaged producer releases."""

import pytest

from tests.test_action_annotation import session as session
from tools.action_annotation import digest, export, load, save
from tools.action_check import check


def test_resume_without_decode(session, monkeypatch):
    root, state = session
    version = export(root, state, "v1")
    batch = version / "batch"
    before = {p: digest(p) for p in version.rglob("*") if p.is_file()}
    monkeypatch.setattr("tools.physical_video_source.PhysicalVideoSource.__enter__", None)
    assert check(version) == (3, sum(p.stat().st_size for p in batch.glob("*.bgr")))
    assert before == {p: digest(p) for p in version.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="provisional"):
        check(version.rename(root / ".incomplete-test"))


@pytest.mark.parametrize("damage", ["missing", "corrupt", "empty", "map", "source"])
def test_damaged_release(session, damage):
    root, state = session
    version = export(root, state, "v1")
    manifest = version / "batch/clips.json"
    clips = load(manifest)
    frame = clips[-1]["frames"][0]
    bgr = manifest.parent / (frame["sha256"] + ".bgr")
    seal = version / "complete.json"
    if damage == "missing":
        bgr.unlink()
    elif damage == "corrupt":
        bgr.write_bytes(bytes(bgr.stat().st_size))
    elif damage == "empty":
        save(seal, {})
    elif damage == "source":
        (version / "c2.avi").write_bytes(b"other")
    else:
        frame["pts"] = str(int(frame["pts"]) + 1)
        save(manifest, clips)
        save(seal, {**load(seal), str(manifest.relative_to(version)): digest(manifest)})
    with pytest.raises(ValueError, match="BGR|marks.json|mapa distinto|c2"):
        check(version)
