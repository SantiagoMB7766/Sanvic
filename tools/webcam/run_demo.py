"""Local webcam demonstration; reuse the current checkout's engine."""

import argparse
import math
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
MODELS = {
    "yolox-s": "yolox_s.onnx",
    "nanodet": "nanodet_m.onnx",
}


def bounded_float(lower, upper):
    def parse(value):
        try:
            number = float(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError("expected a number") from exc
        if not math.isfinite(number) or not lower <= number <= upper:
            raise argparse.ArgumentTypeError(f"expected a finite number in [{lower}, {upper}]")
        return number
    return parse


def parser():
    p = argparse.ArgumentParser(
        description=__doc__,
        epilog="Use 'etiqueta --help' to track a label locally without a model.",
    )
    p.add_argument("--detector", choices=tuple(MODELS), default="yolox-s")
    p.add_argument("--model", type=Path, help="Local approved ONNX; relative to checkout")
    p.add_argument("--seconds", type=bounded_float(1, 3600), default=3600)
    p.add_argument("--fps", type=bounded_float(0.1, 5), default=1,
                   help="Maximum neural FPS; higher values increase CPU demand")
    style = p.add_mutually_exclusive_group()
    style.add_argument("--boxes", action="store_true", help="Disable approximate contours")
    style.add_argument("--fast", action="store_true", help="Use the 64 px/two-object profile")
    style.add_argument("--detail", action="store_true", help="Use the slower 96 px/four-object contour profile")
    p.add_argument("--threads", type=int, choices=(1, 2, 4), default=1,
                   help="OpenCV worker budget; try 2 if neural inference stalls the preview")
    return p


def build_command(args, root=ROOT, python=sys.executable):
    model = args.model or Path("models/public") / MODELS[args.detector]
    model = root / model
    if not model.is_file():
        raise FileNotFoundError(f"Missing approved local ONNX: {model}; see docs/WEBCAM_DEMO.md")
    command = [
        python, "-m", "sanvic.cli", "--source", "webcam",
        "--detector", args.detector, "--model", str(model),
        "--seconds", str(args.seconds), "--preview", "--preview-hold-seconds", "1.5",
        "--detection-fps", str(args.fps), "--opencv-threads", str(args.threads),
    ]
    if not args.boxes:
        command.extend(("--preview-contours", "--preview-contour-profile",
                        "standard" if args.detail else "fast" if args.fast else "balanced"))
    return command


def label_command(argv, root=ROOT, python=sys.executable):
    p = argparse.ArgumentParser(
        prog="run_demo.py etiqueta", allow_abbrev=False,
        description="Seguimiento visual local de una etiqueta. Sin grabacion ni descargas.",
    )
    p.add_argument("--camera", type=int, default=0, help="Indice de la camara")
    p.add_argument("--no-mirror", action="store_true", help="Mostrar la imagen sin reflejo")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--botella", action="store_true", help="Comprobar extremos con YOLOX-S local")
    mode.add_argument("--check-model", action="store_true", help="Verificar YOLOX-S sin abrir la camara")
    args = p.parse_args(argv)
    if not 0 <= args.camera <= 2**31 - 1:
        p.error("Indice de camara fuera de rango")
    command = [python, "-m", "tools.visual_live"]
    if args.botella or args.check_model:
        model = root / "models/public" / MODELS["yolox-s"]
        if not model.is_file():
            raise FileNotFoundError(f"Falta {model}. Consulta docs/WEBCAM_DEMO.md")
        command.extend(["--model", str(model)])
    if args.check_model:
        return command + ["--check-model"]
    command.extend(["--camera", str(args.camera)])
    if args.no_mirror:
        command.append("--no-mirror")
    return command


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    p = parser()
    try:
        if argv and argv[0] == "etiqueta":
            command = label_command(argv[1:])
            if "--check-model" not in command:
                print("Selecciona la etiqueta con un clic. R reinicia y Q cierra.", flush=True)
        else:
            command = build_command(p.parse_args(argv))
            print("Sanvic local demo. Press Q in the preview to stop.", flush=True)
        return subprocess.call(command, cwd=ROOT)
    except OSError as exc:
        p.exit(1, f"Sanvic demo: {exc}\n")
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
