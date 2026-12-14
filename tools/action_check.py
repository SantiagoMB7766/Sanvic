"""Comprobar una versión local del productor sin decodificar ni ajustar."""

import argparse
from pathlib import Path
import re

from tools.action_annotation import check_sources, compile_clip, digest, load, video
from tools.action_dino_import import _plan
from tools.action_dino_lab import _pixels, validate


def check(root: Path) -> tuple[int, int]:
    """Return clip count and BGR payload bytes for a trusted local release."""
    if root.is_symlink() or not root.is_dir() or not re.fullmatch("[a-z0-9]{1,32}", root.name):
        raise ValueError("Indica una versión publicada (p. ej. v1), no una carpeta provisional")
    batch = root / "batch"
    seal = root / "complete.json"
    if seal.is_symlink() or not seal.is_file() or batch.is_symlink() or not batch.is_dir():
        raise ValueError("Falta complete.json o batch/ del productor; revisa la versión")
    hashes = load(seal)
    if not isinstance(hashes, dict):
        raise ValueError("complete.json inválido")

    def checked(path: Path) -> dict | list:
        key = str(path.relative_to(root))
        if path.is_symlink() or not path.is_file() or digest(path) != hashes.get(key):
            raise ValueError(f"Falta o no coincide: {key}")
        return load(path)

    state = checked(root / "marks.json")
    check_sources(state)
    if state["role"] != "producer":
        raise ValueError("Se requiere una versión del productor")
    rows = checked(root / "input.json")
    if rows != [compile_clip(c, False) for c in state["clips"]]:
        raise ValueError("Las marcas no corresponden a input.json")
    manifest = batch / "clips.json"
    clips = checked(manifest)
    validate(clips)
    expected = {"marks.json", "input.json", str(manifest.relative_to(root))}
    sizes: dict[str, int] = {}
    for row, clip in zip(rows, clips, strict=True):
        name = row["video"]
        expected.add(name)
        if hashes.get(name) != row["sha256"] or digest(video(root, name)) != row["sha256"]:
            raise ValueError(f"{row['clip']}: copia de vídeo alterada")
        plan, _ = _plan(row, root)
        for frame, planned in zip(clip["frames"], plan["frames"], strict=True):
            if frame["status"] != "ok":
                continue
            key = frame["sha256"]
            path = batch / f"{key}.bgr"
            try:
                if path.is_symlink() or not path.is_file():
                    raise ValueError("BGR ausente")
                sizes[key] = _pixels(batch, frame).nbytes
            except (OSError, ValueError) as exc:
                raise ValueError(f"{clip['clip']} #{frame['index']}: BGR ausente o alterado") from exc
            planned["sha256"] = key
        if plan != clip:
            raise ValueError(f"{row['clip']}: mapa distinto en batch/clips.json")
    if set(hashes) != expected:
        raise ValueError("Inventario inesperado en complete.json")
    return len(clips), sum(sizes.values())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", type=Path)
    args = parser.parse_args()
    try:
        count, size = check(args.version.absolute())
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        parser.error(f"{exc}. Recupera la copia íntegra o vuelve al editor y exporta otra versión.")
    print(f"Lote coherente: {count} clips, {size} bytes BGR. Siguiente: laboratorio con batch/clips.json")


if __name__ == "__main__":
    main()
