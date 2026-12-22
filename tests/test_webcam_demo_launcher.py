"""Exercise the launcher without opening a camera or downloading weights."""
import importlib.util
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "webcam_demo", Path(__file__).resolve().parents[1] / "tools/webcam/run_demo.py"
)
demo = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(demo)


def test_default_contour_and_budget(tmp_path):
    model = tmp_path / "models/public/yolox_s.onnx"
    model.parent.mkdir(parents=True)
    model.touch()
    args = demo.parser().parse_args([])
    command = demo.build_command(args, tmp_path, "python")
    assert command[:5] == ["python", "-m", "sanvic.cli", "--source", "webcam"]
    assert command[command.index("--model") + 1] == str(model)
    assert "--preview-contours" in command
    assert command[command.index("--preview-contour-profile") + 1] == "balanced"
    assert command[command.index("--detection-fps") + 1] == "1"
    assert command[command.index("--opencv-threads") + 1] == "1"
    assert "--report" not in command and "--objects-jsonl" not in command


def test_nanodet_boxes_and_custom_limits(tmp_path):
    model = tmp_path / "models/public/nanodet_m.onnx"
    model.parent.mkdir(parents=True)
    model.touch()
    args = demo.parser().parse_args(["--detector", "nanodet", "--boxes", "--seconds", "60", "--fps", "3"])
    command = demo.build_command(args, tmp_path, "python")
    assert command[command.index("--model") + 1] == str(model)
    assert command[command.index("--detector") + 1] == "nanodet"
    assert command[command.index("--seconds") + 1] == "60.0"
    assert command[command.index("--detection-fps") + 1] == "3.0"
    assert "--preview-contours" not in command


def test_custom_model_with_spaces(tmp_path):
    model = tmp_path / "local weights.onnx"
    model.touch()
    args = demo.parser().parse_args(["--model", model.name])
    command = demo.build_command(args, tmp_path, "python")
    assert command[command.index("--model") + 1] == str(model)


def test_missing_model_fails_before_launch(tmp_path):
    with pytest.raises(FileNotFoundError, match="Missing approved local ONNX"):
        demo.build_command(demo.parser().parse_args([]), tmp_path, "python")


@pytest.mark.parametrize("flag,value", [
    ("--fps", "0"), ("--fps", "6"), ("--fps", "nan"), ("--fps", "inf"),
    ("--seconds", "0"), ("--seconds", "3601"), ("--seconds", "nan"),
    ("--seconds", "invalid"),
])
def test_invalid_limits(flag, value):
    with pytest.raises(SystemExit) as exc:
        demo.parser().parse_args([flag, value])
    assert exc.value.code == 2


def test_main_preserves_child_status(monkeypatch, tmp_path):
    model = tmp_path / "model.onnx"
    model.touch()
    calls = []

    def fake_call(command, *, cwd):
        calls.append((command, cwd))
        return 7

    monkeypatch.setattr(demo.subprocess, "call", fake_call)
    assert demo.main(["--model", str(model)]) == 7
    assert len(calls) == 1
    assert calls[0][1] == demo.ROOT


def test_detailed_profile_and_threads(tmp_path):
    model = tmp_path / "model.onnx"
    model.touch()
    args = demo.parser().parse_args(["--model", str(model), "--detail", "--threads", "2"])
    command = demo.build_command(args, tmp_path, "python")
    assert command[command.index("--preview-contour-profile") + 1] == "standard"
    assert command[command.index("--opencv-threads") + 1] == "2"


@pytest.mark.parametrize("flags", [["--boxes", "--detail"], ["--threads", "0"], ["--threads", "8"]])
def test_invalid_visual_options(flags):
    with pytest.raises(SystemExit) as exc:
        demo.parser().parse_args(flags)
    assert exc.value.code == 2


def test_fast_remains_explicit(tmp_path):
    model = tmp_path / "model.onnx"
    model.touch()
    args = demo.parser().parse_args(["--model", str(model), "--fast"])
    command = demo.build_command(args, tmp_path, "python")
    assert command[command.index("--preview-contour-profile") + 1] == "fast"


def test_label_mode_needs_no_model_and_preserves_child_status(monkeypatch, tmp_path):
    calls = []
    monkeypatch.chdir(tmp_path)

    def launch(command, *, cwd):
        calls.append((command, cwd))
        return 9

    monkeypatch.setattr(demo.subprocess, "call", launch)
    assert demo.main(["etiqueta", "--no-mirror", "--camera", "1"]) == 9
    assert calls == [([demo.sys.executable, "-m", "tools.visual_live",
                       "--camera", "1", "--no-mirror"], demo.ROOT)]
    assert demo.label_command([], tmp_path, "python") == [
        "python", "-m", "tools.visual_live", "--camera", "0"]


@pytest.mark.parametrize("flag", ["--botella", "--check-model"])
def test_label_model_is_explicit_local_and_probe_never_opens_camera(tmp_path, flag):
    root = tmp_path / "Sanvic local"
    with pytest.raises(FileNotFoundError):
        demo.label_command([flag], root)
    model = root / "models/public/yolox_s.onnx"
    model.parent.mkdir(parents=True)
    model.touch()
    args = demo.label_command([flag], root, "python")
    options = ["--check-model"] if flag == "--check-model" else ["--camera", "0"]
    assert args == ["python", "-m", "tools.visual_live", "--model", str(model), *options]


@pytest.mark.parametrize("flags", [
    ["--camera", "-1"], ["--camera", "2147483648"], ["--fps", "3"],
    ["--check-model", "--botella"], ["--bot"], ["--model", "file.onnx"],
])
def test_bad_label_options_never_launch(monkeypatch, flags):
    monkeypatch.setattr(demo.subprocess, "call", lambda *a, **k: pytest.fail("unexpected launch"))
    with pytest.raises(SystemExit) as exc:
        demo.main(["etiqueta", *flags])
    assert exc.value.code == 2


def test_windows_label_shortcut_passes_help_without_opening_a_camera(tmp_path):
    import os
    import subprocess

    shortcut = demo.ROOT / "tools/webcam/Seguir-Etiqueta.cmd"
    assert shortcut.read_text().splitlines()[-1] == '"%~dp0Run-Webcam.cmd" etiqueta %*'
    if os.name == "nt" and (demo.ROOT / ".venv/Scripts/python.exe").is_file():
        result = subprocess.run([str(shortcut), "--help"], cwd=tmp_path, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=15, check=True)
        assert b"--botella" in result.stdout and b"--check-model" in result.stdout
