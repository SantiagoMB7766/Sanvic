"""Bounded generated inputs only. Never resolve a filename from HTTP."""

from base64 import b64encode
from collections.abc import Iterator
from dataclasses import asdict
from hashlib import sha256
from importlib.util import find_spec
import json
from math import ceil, floor
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter, process_time, sleep

import cv2

from sanvic import detection, nanodet, offline_object_recognition as mobile
from sanvic.extract_frames import snapshot
from sanvic.object_prototypes import ObjectPrototypes
from sanvic.offline_association import OfflineTemplateAssociation
from sanvic.sources import open_source
from sanvic.synthetic import object_scene_reference, stop_sign_frame
from sanvic.temporal import ObservationRef
from tools.action_dino_import import container_clock
from tools.action_annotation import digest
from tools.action_dino_lab import _pixels
from tools.physical_video_source import PhysicalVideoSource

MODELS = {
    "YOLOX-S": ("yolox_s.onnx", detection, detection.YoloXDetector),
    "NanoDet": ("nanodet_m.onnx", nanodet, nanodet.NanoDetDetector),
}
MOBILE = "mobilenetv3_small_100_Opset17.onnx"
MANIFEST = "040ab3100b76f54dccd3946d4f6b78eeaed84cf2b8dea9417c67229c77a3a48c"
BLIND = "0fb5c6d8767ce1417ad8b44e5eb3414e24a4c31e72f729210d9ee42fafeca8c1"
AVI = "7714dd642a10d4e0208627452b829e84a25978f7f9173ae81912a8b3cc614c57"


def make_example(work: Path) -> tuple[Path, str]:
    path = work / "signal.mkv"
    command = [sys.executable, "-I", str(Path(__file__).with_name("studio_video.py")), str(work)]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL) as child:
        try:
            assert child.stdin is not None
            with child.stdin, open_source("synthetic_object_moving", 2) as source:
                for _, frame in source.frames:
                    child.stdin.write(memoryview(frame))
            if child.wait(timeout=15):
                raise ValueError("Encoding failed")
        finally:
            if child.poll() is None:
                child.kill()
    return path, digest(path)


def decode_example(example: tuple[Path, str]):
    path, expected = example
    before = snapshot(path)
    if path.is_symlink() or digest(path) != expected:
        raise ValueError("Generated file changed")
    meta = container_clock(path, upright=True)
    pts = tuple(meta["pts"])
    if pts != tuple(40_000_000*i + 10_000_000*(i % 2) for i in range(50)):
        raise ValueError("Wrong generated timeline")
    yield meta
    with PhysicalVideoSource(path, pts, (640, 640, 3)) as source:
        yield from source
    if not source.report()["schedule_complete"] or snapshot(path) != before or digest(path) != expected:
        raise ValueError("Incomplete or changed video")


def pinned(path: Path, expected: str):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing generated artifact")
    with path.open("rb") as stream:
        raw = stream.read(256001)
    if len(raw) > 256000 or sha256(raw).hexdigest() != expected:
        raise ValueError("Invalid generated artifact")
    return json.loads(raw)


def fixture(root: Path) -> tuple[list, list]:
    clips = pinned(root / "batch/clips.json", MANIFEST)
    blind = pinned(root / "generated/blind.json", BLIND)
    head = pinned(root / "generated/head.json", blind["model"])
    if head["manifest"] != MANIFEST:
        raise ValueError("Wrong provenance")
    return next(c["frames"] for c in clips if c["clip"] == "c3"), blind["predictions"]["c3"]


def inventory(models: Path, root: Path | None) -> dict:
    status = {}
    for name, (file, module, _) in MODELS.items():
        try:
            detection._verified_model_bytes(models / file, module.MODEL_SIZE_BYTES, module.MODEL_SHA256)
            status[name] = "Verificado"
        except (ValueError, OSError):
            status[name] = "Incompatible" if (models / file).exists() else "Ausente"
    if (models / MOBILE).is_file():
        try:
            detection._verified_model_bytes(models / MOBILE, mobile.MODEL_BYTES, mobile.MODEL_SHA256)
            for name in MODELS:
                status[name + "+MobileNet"] = status[name]
        except (ValueError, OSError):
            status["MobileNet"] = "Incompatible"
    if root:
        if find_spec("av") and (root / "c3.avi").is_file():
            status["AVI"] = "Validar al ejecutar"
        try:
            fixture(root)
            status["DINO"] = "Replay verificado"
        except (ValueError, OSError):
            status["DINO"] = "Incompatible"
    return status


def reference_crop(frame, index: int):
    box = object_scene_reference("moving", index)[0].box
    return frame[round(640*box.y1):round(640*box.y2), round(640*box.x1):round(640*box.x2)]


class DrawingControl:
    """Same-drawing positive control only, never a trained semantic category."""

    def __init__(self, models: Path):
        self.encoder = mobile.MobileNetEmbedding(models / MOBILE)
        self.catalog = ObjectPrototypes(self.encoder.dimension)
        self.catalog.add("control", self.encoder.extract(reference_crop(stop_sign_frame(), 0)))

    def check(self, crop) -> dict:
        try:
            vector = self.encoder.extract(crop)
        except (mobile.InsufficientDetail, mobile.InvalidCrop):
            return {"reason": "insufficient_detail", "similarity": None, "label": None}
        # Same fixed self-check as test_exact_local_onnx_produces_reproducible_unit_embedding.
        return asdict(mobile.recognize(self.catalog, vector, min_similarity=.99, min_margin=0.0))


def image(frame) -> str:
    ok, encoded = cv2.imencode(".jpg", frame)
    if not ok:
        raise ValueError("Encoding failed")
    return b64encode(encoded).decode("ascii")


def original(root: Path, speed: int = 1) -> Iterator[dict]:
    """Pull one frame at a time; pace without dropping or inventing observations."""
    path = root / "c3.avi"
    if speed not in (1, 2, 4) or path.is_symlink() or not path.is_file():
        raise ValueError("Invalid generated source")
    with path.open("rb") as stream:
        raw = stream.read(608071)
    if sha256(raw).hexdigest() != AVI:
        raise ValueError("Wrong video")
    with TemporaryDirectory() as work:
        local = Path(work) / "c3.avi"
        local.write_bytes(raw)
        meta = container_clock(local, upright=True)
        pts = tuple(meta["pts"])
        if pts != tuple(range(0, 8_000_000_000, 200_000_000)) or meta["duration"] != 8_000_000_000:
            raise ValueError("Unexpected container clock")
        yield dict(count=len(pts), step=200, mode=f"AVI FFV1 · directo simulado ×{speed} · sin inferencia")
        with PhysicalVideoSource(local, pts, (128, 128, 3)) as source:
            epoch = perf_counter()
            for index, (timestamp, pixels) in enumerate(source):
                deadline = epoch + timestamp / (speed * 1e9)
                delay = deadline - perf_counter()
                if delay > 0:
                    sleep(delay)
                late = perf_counter() - deadline
                before = perf_counter()
                jpeg = image(pixels)
                yield dict(index=index, pts=str(timestamp), boxes=[], jpeg=jpeg,
                           late_ms=late*1000, encoding=perf_counter()-before)
        if not source.report()["schedule_complete"]:
            raise ValueError("Incomplete schedule")


def associated():
    """Only for the known drawing: a fixed initial crop of its lettering."""
    initial = (210, 250, 320, 320)
    with open_source("synthetic_object_moving", 2) as source:
        tracker = None
        try:
            for index, (_, frame) in enumerate(source.frames):
                ref = ObservationRef("drawing", index*40_000_000, index)
                if index == 0:
                    tracker = OfflineTemplateAssociation(
                        ref, frame, initial, radius=10, distinct_radius=2, max_error=.02,
                        min_separation=.005, min_texture=.03, max_gap_ns=40_000_000)
                    track = dict(box=initial, reason="initial")
                elif tracker is not None:
                    match = tracker.update(ref, frame, scene_valid=True)
                    track = dict(box=match.box, reason=match.reason, error=match.error)
                    if match.box is None:
                        tracker.close()
                        tracker = None
                else:
                    track = dict(box=None, reason="lost")
                yield index, frame, track
        finally:
            if tracker is not None:
                tracker.close()


def analyse(profile: str, models: Path, root: Path | None, live: dict | None = None,
            speed: int = 1, example: tuple[Path, str] | None = None) -> Iterator[dict]:
    start, cpu = perf_counter(), process_time()
    inference = load = encoding = 0.0
    if profile == "AVI" and root:
        for item in original(root, speed):
            encoding += item.pop("encoding", 0)
            yield item
    elif profile == "Trayectoria":
        yield dict(count=50, step=40, mode="Plantilla inicial manual · sin red neuronal")
        for index, frame, track in associated():
            before = perf_counter()
            jpeg = image(frame)
            encoding += perf_counter() - before
            yield dict(index=index, pts=str(index*40_000_000), boxes=[], track=track, jpeg=jpeg)
    elif profile in ("DINO", "DINO-CPU"):
        if root is None:
            raise ValueError("Missing generated fixture")
        frames, rows = fixture(root)
        if profile == "DINO-CPU":
            if not live or live["rows"] != rows:
                raise ValueError("Unverified predictions")
            rows, load, inference = live["rows"], live["load"], live["inference"]
            cpu -= live["cpu"]
        yield dict(count=len(frames), step=200,
                   mode="Inferencia DINOv2 CPU verificada" if live else "Replay DINOv2 · símbolos generados")
        for i, (frame, row) in enumerate(zip(frames, rows[:-1], strict=True)):
            if (frame["index"], frame["pts"]) != (row["index"], row["pts"]):
                raise ValueError("Timeline mismatch")
            pixels = _pixels(root / "batch", frame)
            before = perf_counter()
            jpeg = image(pixels)
            encoding += perf_counter() - before
            yield dict(row, jpeg=jpeg, boxes=[], eof=rows[-1]["eof"] if i == len(frames)-1 else None)
    else:
        detector = None
        control = None
        if profile.endswith("+MobileNet"):
            before = perf_counter()
            control = DrawingControl(models)
            load = perf_counter()-before
            profile = profile.removesuffix("+MobileNet")
        if profile != "Video":
            file, _, constructor = MODELS[profile]
            detector = constructor(models / file)
            load += detector.metadata()["load_wall_seconds"]
        mode = "Inferencia CPU" if detector else "Sin inferencia"
        with open_source("synthetic_object_moving", 2) as source:
            frames = ((round(t*1e9), frame) for t, frame in source.frames)
            if example:
                frames = decode_example(example)
                meta = next(frames)
                yield dict(count=50, step=0, mode=mode + " · MKV FFV1 VFR", duration=str(meta["duration"]))
            else:
                yield dict(count=50, step=40, mode=mode)
            for index, (pts, frame) in enumerate(frames):
                before = perf_counter()
                boxes = [asdict(d) for d in detector.detect(frame)] if detector else []
                reference = None
                if control:
                    reference = control.check(reference_crop(frame, index))
                    for box in boxes:
                        x, y, right, bottom = box["box_xyxy"]
                        box["control"] = control.check(frame[floor(y):ceil(bottom), floor(x):ceil(right)])
                if detector:
                    inference += perf_counter() - before
                before = perf_counter()
                jpeg = image(frame)
                encoding += perf_counter() - before
                yield dict(index=index, pts=str(pts), boxes=boxes, jpeg=jpeg, reference=reference)
    yield dict(seconds=perf_counter()-start, cpu=process_time()-cpu, load=load,
               inference=inference, encoding=encoding)
