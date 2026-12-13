"""Offline annotation of approved, local clips. See docs/ACTION_ANNOTATION.md."""

from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import cv2

from sanvic.extract_frames import snapshot
from sanvic.offline_action_evaluation import ReferenceAction, partition_action_trial
from sanvic.temporal import Interval
from tools.action_dino_import import _plan, import_clips
from tools.action_dino_lab import PROFILE, TARGETS, _ns, _unique, inspect_clips, validate
from tools.physical_video_source import PhysicalVideoSource


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def video(root: Path, name: str) -> Path:
    path = root / name
    if (name != path.name or ":" in name or "\\" in name or path.is_symlink()
            or path.suffix.lower() not in {".avi", ".mov", ".mp4", ".mkv"}
            or not path.is_file()):
        raise ValueError(f"Vídeo local ausente o inválido: {name}")
    return path


def scan(root: Path, name: str) -> tuple[dict, list[bytes]]:
    path = video(root, name)
    before = snapshot(path)
    result = subprocess.run([sys.executable, "-I", str(Path(__file__).with_name(
        "action_annot_pts.py")), str(path)], capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise ValueError(f"{name}: {result.stderr.strip() or 'fallo al leer PTS'}")
    meta = json.loads(result.stdout)
    schedule = tuple(t - meta["pts"][0] for t in meta["pts"])
    previews = []
    w, h = meta["width"], meta["height"]
    ratio = min(640/w, 360/h, 1)
    with PhysicalVideoSource(path, schedule, (h, w, 3)) as source:
        for _, frame in source:
            small = cv2.resize(frame, (round(w*ratio), round(h*ratio)))
            previews.append(cv2.imencode(".ppm", small)[1].tobytes())
    meta.update(video=name, sha256=digest(path))
    if snapshot(path) != before or not source.report()["schedule_complete"]:
        raise ValueError(f"{name}: lectura incompleta o archivo modificado")
    return meta, previews


def save(path: Path, state: dict) -> None:
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        new = Path(tmp) / "state"
        with new.open("x", encoding="utf8") as stream:
            json.dump(state, stream, sort_keys=True, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        new.replace(path)


def load(path: Path) -> dict:
    return json.loads(path.read_bytes(), object_pairs_hook=_unique)


def labels(clip: dict, blind: bool) -> list[str | None]:
    result = [None] * len(clip["pts"])
    allowed = {"visible"} if blind else set(TARGETS)
    for a, b, label in clip["marks"]:
        if (type(a) is not int or type(b) is not int or not 0 <= a < b <= len(result)
                or (b == len(result) and a != b-1)
                or label not in allowed | {"ambiguous", "occlusion", "absent", "error"}):
            raise ValueError(f"{clip['clip']}: intervalo o etiqueta inválida")
        if any(result[a:b]):
            raise ValueError(f"{clip['clip']}: solapamiento en [{a},{b})")
        result[a:b] = [label] * (b-a)
    return result


def timeline(clip: dict) -> tuple[list[int], int, int]:
    """Optional authenticated 1:1 derivative map; no resampling or interpolation."""
    pts = clip["pts"]
    if "map" not in clip:
        return pts, 0, clip["duration"]
    data = clip["map"]
    if (set(data) != {"original", "sha256", "first", "pts", "duration"}
            or not re.fullmatch("[a-f0-9]{64}", data["original"])
            or data["sha256"] != clip["sha256"] or type(data["first"]) is not int
            or not 0 <= data["first"] <= 2**63-len(pts) or not isinstance(data["pts"], list)):
        raise ValueError(f"{clip['clip']}: identidad o índice de mapa inválido")
    mapped = [_ns(t) for t in data["pts"]]
    duration = _ns(data["duration"])
    if (len(mapped) != len(pts) or duration <= mapped[-1]
            or any(t-mapped[0] != p-pts[0] for t, p in zip(mapped, pts))):
        raise ValueError(f"{clip['clip']}: mapa PTS incompatible")
    return mapped, data["first"], duration


def check_sources(state: dict) -> None:
    if state["role"] not in ("producer", "review") or not 1 <= len(state["clips"]) <= 64:
        raise ValueError("Se necesitan 1..64 clips")
    used = set()
    owners = {}
    for clip in state["clips"]:
        name, split = clip["clip"], clip["split"]
        if split not in ("train", "dev", "test") or (state["role"] == "review" and split != "test"):
            raise ValueError(f"{name}: partición inválida")
        for key in ("clip", "group", "session"):
            value = clip[key]
            if not re.fullmatch("[a-z0-9]{1,32}", value):
                raise ValueError(f"{name}: {key} requiere 1..32 letras minúsculas o dígitos")
            if owners.setdefault((key, value), split) != split:
                raise ValueError(f"{name}: {key} compartido entre particiones")
        timeline(clip)
        original = clip.get("map", {}).get("original", clip["sha256"])
        if {name, original, clip["sha256"]} & used:
            raise ValueError(f"{name}: ID, original o derivado duplicado")
        used.update((name, original, clip["sha256"]))


def edges(clip: dict) -> list[str]:
    pts, _, _ = timeline(clip)
    result = ["start"] + ["covered" if b-a <= PROFILE.max_gap_ns else "uncovered"
                          for a, b in zip(pts, pts[1:])]
    for k, kind in clip["edges"].items():
        if (not k.isdecimal() or not 0 < int(k) < len(pts) or str(int(k)) != k
                or kind not in ("cut", "reset", "uncovered")):
            raise ValueError(f"{clip['clip']}: borde inválido {k}")
        result[int(k)] = kind
    return result


def compile_clip(clip: dict, review: bool) -> dict:
    name = clip["clip"]
    blind = not review and clip["split"] == "test"
    values = labels(clip, blind)
    pts, first, duration = timeline(clip)
    boundaries = edges(clip)
    if None in values[:-1]:
        raise ValueError(f"{name}: sin adjudicar desde #{first+values.index(None)}")
    for a, b, label in clip["marks"]:
        if label in ("lift", "place"):
            for i in range(a+1, min(b+1, len(pts))):
                if boundaries[i] != "covered":
                    raise ValueError(f"{name}: acción sin soporte en borde #{first+i}")
    values[-1] = values[-1] or "ambiguous"
    frames = []
    for i, value in enumerate(values):
        status = "ok" if value in TARGETS or value == "visible" else value
        edge = boundaries[i]
        if edge == "covered" and (status != "ok" or frames[-1]["status"] != "ok"):
            edge = "uncovered"
        row = dict(index=i+first, pts=str(pts[i]), status=status, edge=edge)
        if not blind and status == "ok":
            row["target"] = value
        frames.append(row)
    fields = {k: clip[k] for k in ("clip", "group", "session", "split", "sha256")}
    if not review:
        suffix = Path(clip["video"]).suffix.lower()
        return dict(**fields, video=name+suffix, width=clip["width"], height=clip["height"],
                    duration=str(duration), permit="approved:"+clip["split"], frames=frames)
    # Exposure comes only from adjudicated cells, never from producer decisions.
    reviewed = []
    actions = []
    for a, b, label in sorted(clip["marks"]):
        if label not in TARGETS or b == len(pts):
            continue
        for i in range(a, b):
            if boundaries[i+1] == "covered":
                reviewed.append([str(pts[i]), str(pts[i+1])])
        if label in ("lift", "place"):
            actions.append([TARGETS[label], str(pts[a]), str(pts[b])])
    return dict(**fields, duration=str(duration), first=first, pts=list(map(str, pts)),
                reviewed=reviewed, reference=actions,
                boundaries=[[str(pts[i]), edge] for i, edge in enumerate(boundaries)
                            if edge not in ("start", "covered")])


def verify(root: Path, clip: dict) -> list[bytes]:
    meta, images = scan(root, clip["video"])
    for key, value in meta.items():
        if clip[key] != value:
            raise ValueError(f"{clip['clip']}: {key} cambió; restaurar original")
    return images


def after_seal(source: dict, test: dict, replay, ref: dict) -> tuple:
    """Custodian only: use after authenticating the input, replay and reference."""
    for key in ("clip", "group", "session", "split", "duration"):
        if source[key] != ref[key] or test[key] != ref[key]:
            raise ValueError(f"Referencia incompatible: {key}")
    expected = [(ref["first"]+i, t) for i, t in enumerate(ref["pts"])]
    if (source["sha256"] != ref["sha256"] or test["split"] != "test"
            or replay.clip != test["clip"] or replay.group != test["group"]
            or replay.duration_ns != _ns(test["duration"])):
        raise ValueError("Identidad de test incompatible")
    for row in (source, test):
        if [(f["index"], f["pts"]) for f in row["frames"]] != expected:
            raise ValueError("Mapa de test incompatible")
        physical = [[f["pts"], f["edge"]] for f in row["frames"]
                    if f.get("edge") in ("cut", "reset")]
        if physical != [pair for pair in ref["boundaries"] if pair[1] in ("cut", "reset")]:
            raise ValueError("Cortes de test incompatibles")
    trial = replay.trial(
        tuple(Interval(_ns(a), _ns(b)) for a, b in ref["reviewed"]),
        tuple(ReferenceAction(label, Interval(_ns(a), _ns(b))) for label, a, b in ref["reference"]))
    return partition_action_trial(trial, tuple(_ns(t) for t, kind in physical if kind == "cut"))


def export(root: Path, state: dict, version: str) -> Path:
    """Single local editor. A release exists only after the final rename."""
    if not re.fullmatch("[a-z0-9]{1,32}", version):
        raise ValueError("Versión: 1..32 letras minúsculas o dígitos")
    dest = root / version
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(f"{version} ya existe; elige otra versión")
    check_sources(state)
    review = state["role"] == "review"
    rows = [compile_clip(c, review) for c in state["clips"]]
    if not review:
        plans = [_plan(row, root)[0] for row in rows]
        support, blind = inspect_clips(plans, before_decode=True)
        problems = []
        for split, found in support.items():
            missing = sorted(TARGETS.keys() - found)
            ids = ", ".join(c["clip"] for c in rows if c["split"] == split)
            if missing:
                problems.append(f"{split} ({ids or 'sin clips'}): faltan ventanas de {missing}")
        if not blind:
            problems.append("test: falta ventana ciega")
        if problems:
            raise ValueError("Se requieren 5 cuadros consecutivos válidos.\n" + "\n".join(problems))
    with tempfile.TemporaryDirectory(dir=root, prefix=".incomplete-") as tmp:
        stage = Path(tmp)
        save(stage / "marks.json", state)
        for clip, row in zip(state["clips"], rows, strict=True):
            try:
                verify(root, clip)
                if not review:
                    shutil.copyfile(video(root, clip["video"]), stage / row["video"])
            except (ValueError, OSError) as exc:
                raise ValueError(f"{clip['clip']}: video/PTS: {exc}") from exc
        if review:
            save(stage / "references.json", rows)
        else:
            save(stage / "input.json", rows)
            import_clips(stage / "input.json", stage / "batch")
            validate(load(stage / "batch/clips.json"))
        files = [p for p in stage.iterdir() if p.is_file()]
        if not review:
            files.append(stage / "batch/clips.json")
        save(stage / "complete.json", {str(p.relative_to(stage)): digest(p) for p in files})
        stage.rename(dest)
    return dest
