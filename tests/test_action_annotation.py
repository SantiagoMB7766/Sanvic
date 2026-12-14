"""Generated footage only. The lock-only suite supplies explicit container ticks."""

from copy import deepcopy
from importlib.util import find_spec
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.test_action_dino_generated import BASE, STEP, generate
from tools import action_annotation as app
from tools import action_dino_import as importer


@pytest.fixture
def session(tmp_path, monkeypatch):
    root = tmp_path / "session"
    generate(root)
    state = {"role": "producer", "clips": []}
    rows = app.load(root/"input.json")
    if find_spec("av") is None:
        # The lock does not include PyAV. Replace only the optional container probe.
        lengths = {r["video"]: len(r["frames"]) for r in rows}

        def probe(command, **kwargs):
            n = lengths[Path(command[-1]).name]
            meta = dict(width=128, height=128, unit="1/5", ticks=list(range(n)),
                        pts=[STEP*i for i in range(n)], duration=STEP*n)
            return SimpleNamespace(returncode=0, stdout=json.dumps(meta))

        monkeypatch.setattr(importer.subprocess, "run", probe)
    for row in rows:
        n = len(row["frames"])
        clip, _ = app.scan(root, row["video"])
        assert clip["pts"] == [STEP*i for i in range(n)]
        clip.update({k: row[k] for k in ("clip", "group", "session", "split")})
        clip.update(edges={}, marks=[[0, 4, "idle"], [4, 12, "lift"], [12, 14, "reach"],
                                     [14, 16, "slide"], [16, 24, "place"],
                                     [24, 26, "ambiguous"], [26, n-1, "idle"]])
        state["clips"].append(clip)
    test = state["clips"][-1]
    test.update(edges={"12": "cut", "24": "uncovered", "32": "reset"},
                marks=[[0, 39, "visible"], [39, 40, "visible"]],
                map=dict(original="f"*64, sha256=test["sha256"], first=70,
                         pts=[str(BASE+i*STEP) for i in range(40)], duration=str(BASE+40*STEP)))
    return root, state


def test_private_release_and_retry(session):
    root, state = session
    app.save(root/"annotation.json", state)
    moved = (root/"c2.avi").rename(root/"held")
    with pytest.raises(ValueError, match="c2"):
        app.export(root, state, "v1")
    assert not (root/"v1").exists()
    moved.rename(root/"c2.avi")
    dest = app.export(root, app.load(root/"annotation.json"), "v1")
    clips = app.load(dest/"batch/clips.json")
    assert clips[0]["frames"][24]["status"] == "ambiguous"
    assert clips[0]["frames"][26]["edge"] == "uncovered"
    test = clips[-1]["frames"]
    assert all("target" not in f for f in test)
    assert test[0]["pts"] == str(BASE) and test[-1]["index"] == 109
    assert [f["edge"] for f in test if f["edge"] != "covered"] == [
        "start", "cut", "uncovered", "reset"]
    state["clips"][0]["marks"].clear()
    app.save(root/"annotation.json", state)
    assert app.load(dest/"marks.json")["clips"][0]["marks"]
    assert all(app.digest(dest/p) == h for p, h in app.load(dest/"complete.json").items())
    with pytest.raises(FileExistsError):
        app.export(root, state, "v1")


def test_reference_and_controls(session):
    root, state = session
    clip = state["clips"][-1]
    clip["marks"] = [[0, 8, "lift"], [8, 12, "idle"], [12, 20, "place"],
                     [20, 24, "occlusion"], [24, 39, "ambiguous"]]
    ref = app.compile_clip(clip, True)
    assert ref["reference"] == [[0, str(BASE), str(BASE+8*STEP)],
                                [1, str(BASE+12*STEP), str(BASE+20*STEP)]]
    assert len(ref["reviewed"]) == 19
    with pytest.raises(ValueError, match="etiqueta"):
        app.compile_clip(clip, False)
    for marks, reason in (([[0, 15, "lift"], [15, 39, "idle"]], "soporte"),
                          ([[3, 5, "idle"]], "sin adjudicar"),
                          ([[0, 6, "idle"], [5, 39, "idle"]], "solapamiento"),
                          ([[0, 40, "idle"]], "intervalo")):
        with pytest.raises(ValueError, match=reason):
            app.compile_clip(dict(clip, marks=marks), True)
    for key in ("group", "session", "sha256"):
        bad = deepcopy(state)
        bad["clips"][1][key] = bad["clips"][0][key]
        with pytest.raises(ValueError):
            app.check_sources(bad)
    clip["map"]["original"] = state["clips"][0]["sha256"]
    with pytest.raises(ValueError, match="duplicado"):
        app.check_sources(state)
    clip["map"]["pts"][1] = str(BASE+STEP+1)
    with pytest.raises(ValueError, match="PTS"):
        app.check_sources(state)


def test_save_interruption(tmp_path, monkeypatch):
    path = tmp_path/"work.json"
    app.save(path, {"revision": 1})
    def interrupt(*args):
        raise KeyboardInterrupt
    monkeypatch.setattr(app.os, "fsync", interrupt)
    with pytest.raises(KeyboardInterrupt):
        app.save(path, {"revision": 2})
    assert app.load(path) == {"revision": 1}


def test_segments_keep_separate_review_exposure(session):
    _, state = session
    first = state["clips"][-1]
    second = deepcopy(first)
    second.update(clip="part2", sha256="e"*64)
    first.update(edges={}, marks=[[0, 39, "idle"]])
    second.update(edges={}, marks=[[0, 39, "idle"]])
    second["map"].update(sha256=second["sha256"], first=110,
                         pts=[str(BASE+(40+i)*STEP) for i in range(40)],
                         duration=str(BASE+80*STEP))
    review = {"role": "review", "clips": [second, first]}
    app.check_sources(review)
    a, b = [app.compile_clip(part, True) for part in (first, second)]
    assert a["reviewed"][-1][1] == str(BASE+39*STEP)
    assert b["reviewed"][0][0] == str(BASE+40*STEP)
    assert not a["boundaries"] and not b["boundaries"]
    second["session"] = "other"
    with pytest.raises(ValueError, match="sesión"):
        app.check_sources(review)
