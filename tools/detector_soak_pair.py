"""Run the two public CPU adapters in separate processes on generated inputs."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import urlopen

from sanvic import detection, nanodet
from sanvic.object_dataset import new_output
from tools.detector_soak_summary import compare_soaks
from tools.physical_host_preflight import checkout_revision

_ROOT = Path(__file__).resolve().parents[1]
_ZOO = (
    "https://media.githubusercontent.com/media/opencv/opencv_zoo/"
    "48b10fa505aeb51fbd127fc60a5c660040e823b7/models/"
)
_MODELS = (
    ("yolox-s", "yolox_s.onnx", "yolox", detection),
    ("nanodet", "nanodet_m.onnx", "nanodet", nanodet),
)


def _prepare(path: Path, slug: str, adapter, fetch: bool) -> None:
    size, digest = adapter.MODEL_SIZE_BYTES, adapter.MODEL_SHA256
    if path.exists() or path.is_symlink() or not fetch:
        detection._verified_model_bytes(path, size, digest)
        return
    name = "object_detection_" + slug
    print(f"Descargando {name} desde OpenCV Zoo...", flush=True)
    with urlopen(f"{_ZOO}{name}/{name}_2022nov.onnx", timeout=60) as stream:
        data = stream.read(size + 1)
    if len(data) != size or sha256(data).hexdigest() != digest:
        raise ValueError("Descarga incompatible con el export aprobado")
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(handle.name)
    try:
        with handle:
            handle.write(data)
        os.link(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _run(name, model, report, blocks, cycles):
    command = [
        sys.executable,
        "-m",
        "tools.detector_soak",
        "--detector",
        name,
        "--model",
        str(model),
        "--report",
        str(report),
        "--blocks",
        str(blocks),
        "--cycles",
        str(cycles),
        "--retention",
        "16",
    ]
    subprocess.run(
        command,
        cwd=_ROOT,
        check=True,
        timeout=180 if blocks == 3 else 2700,
        env={**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"},
    )
    with report.open("rb") as stream:
        raw = stream.read(1024**2 + 1)
    if len(raw) > 1024**2:
        raise ValueError("Informe inesperadamente grande")
    return json.loads(raw)


def run_pair(*, fetch: bool, extended: bool) -> Path:
    revision = checkout_revision()
    if (
        not revision["sha"]
        or revision["tracked_changes"] is not False
        or revision["untracked_files"] is not False
    ):
        raise ValueError("Hace falta una copia Git limpia. Usa un worktree nuevo.")
    models = _ROOT / "models" / "public"
    for _, filename, slug, adapter in _MODELS:
        _prepare(models / filename, slug, adapter, fetch)
    reports = _ROOT / "reports"
    reports.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="o03-", dir=reports))
    print("Carpeta local", folder.relative_to(_ROOT), flush=True)
    profiles = [(3, 2)]
    if extended:
        profiles.append((60, 20))
    for blocks, cycles in profiles:
        pair = []
        for name, filename, _, _ in _MODELS:
            print(f"{name} · {3 * blocks * cycles} inferencias en CPU", flush=True)
            data = _run(
                name,
                models / filename,
                folder / f"{name}-{blocks}.json",
                blocks,
                cycles,
            )
            if (
                data["revision"] != revision
                or len(data["blocks"]) != blocks
                or data["cycles_per_block"] != cycles
                or data["retention"] != 16
            ):
                raise ValueError("Cambio de revisión o perfil inesperado")
            pair.append(data)
        summary = compare_soaks(*pair)
        if not all(row["deterministic"] and row["memory_available"] for row in summary):
            raise ValueError("Salidas divergentes o memoria no disponible")
        if checkout_revision() != revision:
            raise ValueError("La copia Git cambió durante la prueba")
        with new_output(folder / f"summary-{blocks}.json") as out:
            json.dump(
                dict(
                    revision=revision["sha"],
                    environment=pair[0]["environment"],
                    blocks=blocks,
                    results=summary,
                ),
                out,
                indent=2,
                allow_nan=False,
            )
            out.write("\n")
        for row in summary:
            print(
                f"{row['model_id']}  {row['forwards_per_s']:.2f} inf/s  "
                f"{row['mean_inference_ms']:.2f} ms  {row['detections']} detecciones"
            )
    print(
        "Resumen para compartir", (folder / f"summary-{blocks}.json").relative_to(_ROOT)
    )
    return folder


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "--fetch-models",
        action="store_true",
        help="Descargar solo los dos exports públicos ausentes (unos 40 MB)",
    )
    parser.add_argument(
        "--extended",
        action="store_true",
        help="Tras la prueba breve, ejecutar 3600 inferencias por modelo",
    )
    args = parser.parse_args(argv)
    try:
        run_pair(fetch=args.fetch_models, extended=args.extended)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
