"""Opt-in local comparison of an existing authorized Bottle DEV recording.

No downloads, authorization, TEST access, model training or physical verdict.
PyAV is an explicit optional decoder; results are not byte-equivalent to FFmpeg.
"""

import argparse
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import stat

import cv2
import numpy as np

from sanvic.detection import YoloXDetector
from sanvic.nanodet import NanoDetDetector
from sanvic.offline_visual_roi import VisualRoiProjection
from sanvic.temporal import MAX_NS, ObservationRef
from tools.physical_host_preflight import checkout_revision, process_memory
from tools.archive_pipeline import _configure, overlap_archive
from tools.visual_crossing_lab import _partial_gate, compare_visual_crossing_lab


_FILES = {
    'A': 'T02_A_CRUCE.MOV',
    'B': 'T02_B_NO_CRUCE.MOV',
    'C': 'T02_C_OCULTACION.MOV',
}
_ARCHIVES = (
    ('T02_RECEPCION_20261216.json', 128 * 1024),
    ('T02_TRACKING_COMPARISON_20261216.json', 1024 * 1024),
    ('T02_MULTIPOINT_GEOMETRY_RESULT_20261217.json', 128 * 1024),
)


def _mobile_clock_hz(coded_size, native_pts, expected_ns, time_base):
    if (type(time_base) is not Fraction or time_base.numerator != 1
            or time_base.denominator > 10**9
            or not 16 <= coded_size[1] < coded_size[0] <= 1280 or coded_size[1] > 720
            or not 2 <= len(native_pts) <= 1024
            or any(type(t) is not int or not 0 <= t <= MAX_NS for t in native_pts)
            or any(b <= a for a, b in zip(native_pts, native_pts[1:]))
            or expected_ns != tuple(round((t-native_pts[0])*time_base*10**9) for t in native_pts)
            or native_pts[-1] - native_pts[0] > 30*time_base.denominator):
        raise ValueError("Invalid mobile clock or orientation")
    return time_base.denominator


@dataclass(frozen=True, slots=True)
class MobileProbe:
    """Compatibility metadata only; not a grant or a calibrated profile."""
    filename: str
    size_bytes: int
    sha256: str
    coded_size: tuple[int, int]
    native_pts: tuple[int, ...]
    expected_ns: tuple[int, ...]
    time_base: Fraction

    def gaps(self, *, max_interval_ns: int) -> tuple[tuple[int, int], ...]:
        """Native PTS pairs beyond the declared limit, without rounding or filling."""
        if type(max_interval_ns) is not int or max_interval_ns <= 0:
            raise ValueError("Invalid mobile interval")
        hz = _mobile_clock_hz(self.coded_size, self.native_pts, self.expected_ns, self.time_base)
        return tuple((a, b) for a, b in zip(self.native_pts, self.native_pts[1:])
                     if (b - a) * 10**9 > max_interval_ns * hz)


@dataclass(frozen=True, slots=True)
class ArchiveProfile:
    clip: str
    filename: str
    size_bytes: int
    sha256: str
    coded_size: tuple[int, int]
    rotation: int
    working_size: tuple[int, int]
    native_pts: tuple[int, ...]
    expected_ns: tuple[int, ...]
    time_base: Fraction
    seed_box: tuple[int, int, int, int]
    projection: VisualRoiProjection
    archive_hashes: tuple[str, ...]
    mobile: bool = False

    @property
    def decoder(self) -> str:
        return ("pyav_native_pts_bgr24_upright_opencv_resize" if self.mobile
                else "pyav_native_pts_bgr24_clockwise_opencv_resize")

    def clock_hz(self) -> int:
        if type(self.mobile) is not bool or type(self.rotation) is not int or type(self.time_base) is not Fraction:
            raise ValueError("Invalid archive clock")
        if not self.mobile:
            if self.rotation != -90 or self.time_base != Fraction(1, 600):
                raise ValueError("Invalid historical clock or orientation")
            return 600
        if self.rotation != 0 or self.coded_size != self.working_size:
            raise ValueError("Invalid mobile clock or orientation")
        return _mobile_clock_hz(self.coded_size, self.native_pts, self.expected_ns, self.time_base)


def _upright(frame):
    from tools.action_annot_pts import _display_matrix

    if frame.is_corrupt or _display_matrix(frame) is not None:
        raise ValueError("Expected upright video without a display transform")


def probe_mobile_source(path: Path, *, expected_sha256: str,
                        permitted: Callable[[], bool]) -> MobileProbe:
    """Check a private DEV original before geometry or inference is available.

    This is metadata only. A later mobile_profile always verifies the original
    again and requires the operation's current permission.
    """
    if permitted() is not True:
        raise PermissionError("Mobile preflight unavailable")
    import av
    from tools.action_annot_pts import OPTIONS

    def gate():
        if permitted() is not True:
            raise PermissionError("Mobile preflight unavailable")

    if (not path.is_absolute() or path.anchor.startswith(chr(92)*2)
            or path.is_symlink() or not path.is_file()
            or not re.fullmatch("[a-f0-9]{64}", expected_sha256)):
        raise ValueError("Invalid mobile input")
    with path.open("rb") as handle:
        identity = _identity(handle)
        if not 0 < identity[2] <= 256 * 1024**2:
            raise ValueError("Mobile file size")
        digest = hashlib.sha256()
        remaining = identity[2]
        while remaining:
            gate()
            block = handle.read(min(remaining, 1024**2))
            if not block:
                raise ValueError("Truncated input")
            digest.update(block)
            remaining -= len(block)
        if digest.hexdigest() != expected_sha256 or _identity(handle) != identity:
            raise ValueError("Unexpected mobile source")
        handle.seek(0)
        ticks = []
        gate()
        with av.open(handle, options=OPTIONS) as media:
            if len(media.streams.video) != 1:
                raise ValueError("Ambiguous mobile stream")
            stream = media.streams.video[0]
            size = (stream.cctx.width, stream.cctx.height)
            unit = stream.time_base
            if (not 16 <= size[1] < size[0] <= 1280 or size[1] > 720
                    or stream.frames > 1024 or not unit or unit.numerator != 1
                    or unit.denominator > 10**9 or stream.sample_aspect_ratio not in (None, 1)):
                raise ValueError("Unsupported mobile stream")
            unit = Fraction(unit.numerator, unit.denominator)
            frames = iter(media.decode(stream))
            while True:
                gate()
                frame = next(frames, None)
                if frame is None:
                    break
                gate()
                _upright(frame)
                if (len(ticks) >= 1024 or type(frame.pts) is not int or frame.time_base != unit
                        or (frame.width, frame.height) != size):
                    raise ValueError("Invalid mobile frame")
                ticks.append(frame.pts)
            if len(ticks) < 2 or stream.frames not in (0, len(ticks)):
                raise ValueError("Incomplete mobile source")
        if _identity(handle) != identity:
            raise ValueError("Source changed")
    gate()
    native_pts = tuple(ticks)
    times = tuple(round((t-native_pts[0])*unit*10**9) for t in native_pts)
    _mobile_clock_hz(size, native_pts, times, unit)
    gate()
    return MobileProbe(path.name, identity[2], expected_sha256, size, native_pts, times, unit)


def mobile_profile(path: Path, *, clip: str, expected_sha256: str, permitted: Callable[[], bool],
                   seed_box: tuple[int, int, int, int], grid_size: tuple[int, int],
                   homographies: tuple[np.ndarray, ...], point_height_mm: float,
                   camera_height_mm: tuple[float, float], body_degrees: tuple[float, float]) -> ArchiveProfile:
    """Prepare a trusted private DEV original and measured scene for inference."""
    if permitted() is not True:
        raise PermissionError("Mobile preflight unavailable")
    if (not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", clip)
            or type(seed_box) is not tuple or len(seed_box) != 4
            or any(type(x) is not int for x in seed_box)
            or not 0 <= seed_box[0] < seed_box[2] <= grid_size[0]
            or not 0 <= seed_box[1] < seed_box[3] <= grid_size[1]):
        raise ValueError("Invalid mobile input")
    source = probe_mobile_source(path, expected_sha256=expected_sha256, permitted=permitted)
    size = source.coded_size
    geometry = dict(native_size=size, grid_size=grid_size, point_height_mm=point_height_mm,
                    camera_height_mm=camera_height_mm, body_degrees=body_degrees)
    projection = VisualRoiProjection(homographies, **geometry)
    geometry["matrices"] = [np.asarray(h, dtype=np.float64).tolist() for h in homographies]

    def seal(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()

    profile = ArchiveProfile(clip, source.filename, source.size_bytes, source.sha256, size, 0, size,
                             source.native_pts, source.expected_ns, source.time_base, seed_box, projection,
                             (seal([list(source.native_pts), str(source.time_base), size, 0]),
                              seal(seed_box), seal(geometry)), mobile=True)
    profile.clock_hz()
    if permitted() is not True:
        raise PermissionError("Mobile preflight unavailable")
    return profile


def _read_json(path, limit):
    with path.open('rb') as handle:
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('Archive metadata exceeds budget')
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def _size(value):
    if (type(value) not in (tuple, list) or len(value) != 2
            or any(type(v) is not int or not 24 <= v <= 3840 for v in value)
            or value[0] * value[1] > 3840 * 2160):
        raise ValueError('Invalid archived dimensions')
    return tuple(value)


def read_archive_profile(directory: Path, clip: str) -> ArchiveProfile:
    """Extract only the fixed source/geometry/seed profile, never verdicts."""
    if clip not in _FILES:
        raise ValueError('Unknown archived clip')
    loaded = [_read_json(directory / name, limit) for name, limit in _ARCHIVES]
    receipt, tracking, multi = (value for value, _ in loaded)
    filename = _FILES[clip]
    meta = receipt['timeline'][filename]
    stream = meta['stream']
    size_bytes, digest = meta['bytes'], meta['sha256']
    matches = [row for row in receipt['files'] if row['name'] == filename]
    if (type(size_bytes) is not int or not 1 <= size_bytes <= 2**30
            or type(digest) is not str or len(digest) != 64
            or any(ch not in '0123456789abcdef' for ch in digest)
            or len(matches) != 1 or matches[0]['size_bytes'] != size_bytes
            or matches[0]['sha256'] != digest or matches[0]['drive_sha256'] != digest
            or matches[0]['match'] is not True):
        raise ValueError('Inconsistent archived file identity')
    coded = _size((stream['width'], stream['height']))
    rotations = [row['rotation'] for row in stream.get('side_data_list', ()) if 'rotation' in row]
    if len(rotations) != 1 or type(rotations[0]) is not int or rotations[0] != -90:
        raise ValueError('Expected archived clockwise quarter-turn')
    nominal = receipt['nominal_geometry'][clip]
    native = _size(nominal['size_oriented_px'])
    if native != coded[::-1]:
        raise ValueError('Archived orientation mismatch')
    h, w, channels = meta['candidate_working_bgr_shape_hw3']
    working = _size((w, h))
    if channels != 3 or w != 1200 or h != round(native[1] * w / native[0]):
        raise ValueError('Archived working grid mismatch')
    grid = (600, round(h / 2))
    pts = tuple(meta['native_pts'])
    times = tuple(meta['pts_ns_nearest_even'])
    if stream['time_base'] != '1/600':
        raise ValueError('Unexpected archived time base')
    base = Fraction(1, 600)
    if (not 2 <= len(pts) <= 4096 or len(pts) != len(times)
            or meta['decoded_frame_count'] != len(pts)
            or meta['all_frame_pts_equal_best_effort'] is not True
            or meta['strictly_increasing'] is not True
            or any(type(t) is not int or not 0 <= t <= MAX_NS for t in pts + times)
            or any(b <= a for a, b in zip(pts, pts[1:]))
            or any(b <= a for a, b in zip(times, times[1:]))
            or times != tuple(round((t - pts[0]) * base * 1_000_000_000) for t in pts)):
        raise ValueError('Invalid archived native agenda')
    seed = tracking['profile']['seeds_preview_900'][clip]
    if (type(seed) is not list or len(seed) != 4
            or any(type(v) is not int or not 0 <= v <= 900 for v in seed)):
        raise ValueError('Invalid archived seed')
    x0, y0, x1, y1 = seed
    v = grid[1]
    denom = round(h * 900 / w / 2)
    box = (round(x0 * 600 / 900), round(y0 * v / denom * .5),
           round(x1 * 600 / 900), round(y1 * v / denom * .5))
    projection = VisualRoiProjection(
        (np.array(nominal['H_px_to_nominal_mm']),
         np.array(multi['views'][clip]['fit_all_H'])),
        native_size=native, grid_size=grid, point_height_mm=255.,
        camera_height_mm=(970., 1030.), body_degrees=(16.5, 17.),
    )
    return ArchiveProfile(clip, filename, size_bytes, digest, coded, -90,
                          working, pts, times, base, box, projection,
                          tuple(digest for _, digest in loaded))


def _identity(handle):
    meta = os.fstat(handle.fileno())
    if not stat.S_ISREG(meta.st_mode):
        raise ValueError('Expected a regular local video file')
    return (meta.st_dev, meta.st_ino, meta.st_size, meta.st_mtime_ns, meta.st_ctime_ns)


def _decoded_frames(path, profile, open_video, status, *, wait_grid=None):
    profile.clock_hz()
    with path.open('rb') as handle:
        identity = _identity(handle)
        if identity[2] != profile.size_bytes:
            raise ValueError('Archived video size mismatch')
        digest = hashlib.sha256()
        remaining = profile.size_bytes
        while remaining:
            chunk = handle.read(min(1024 * 1024, remaining))
            if not chunk:
                raise ValueError('Archived video truncated during verification')
            digest.update(chunk)
            remaining -= len(chunk)
        if (handle.read(1) or digest.hexdigest() != profile.sha256
                or _identity(handle) != identity):
            raise ValueError('Archived video digest or identity mismatch')
        handle.seek(0)
        count = 0
        options = {}
        if profile.mobile:
            from tools.action_annot_pts import OPTIONS
            options = {"options": OPTIONS}
        with open_video(handle, **options) as container:
            streams = container.streams.video
            if len(streams) != 1 or streams[0].time_base != profile.time_base:
                raise ValueError('Unexpected video stream/time base')
            for frame in container.decode(streams[0]):
                if (count >= len(profile.native_pts) or type(frame.pts) is not int
                        or frame.pts != profile.native_pts[count]
                        or frame.time_base != profile.time_base
                        or (frame.width, frame.height) != profile.coded_size):
                    raise ValueError('Native video frame/PTS mismatch')
                if profile.mobile:
                    _upright(frame)
                pixels = frame.to_ndarray(format='bgr24')
                if (type(pixels) is not np.ndarray or pixels.dtype != np.uint8
                        or pixels.shape != (*profile.coded_size[::-1], 3)):
                    raise ValueError('Unexpected decoded BGR grid')
                oriented = pixels if profile.mobile else cv2.rotate(pixels, cv2.ROTATE_90_CLOCKWISE)
                working = cv2.resize(oriented, profile.working_size, interpolation=cv2.INTER_LINEAR)
                small = cv2.resize(working, profile.projection.grid_size, interpolation=cv2.INTER_AREA)
                ns = profile.expected_ns[count]
                index = count
                count += 1
                # Optional virtual file cadence. The gate sees only an index;
                # neither the grid nor the native clock can be substituted.
                if wait_grid is not None:
                    wait_grid(index)
                yield ObservationRef(profile.clip, ns, index), small
            if count != len(profile.native_pts):
                raise ValueError('Incomplete native video agenda')
        if _identity(handle) != identity:
            raise ValueError('Archived video changed during decoding')
    # Only successful decoder exhaustion, full agenda and resource closure.
    status['closed'] = True


def run_archive(directory, profile, detector, open_video, *, observe=None, overlap_permitted=None,
                wait_grid=None, parallel_recovery=False, track_sink=None,
                partial_sink=None, partial_permitted=None):
    """Caller confirms admission and stability; this is not an access gate."""
    _partial_gate(partial_sink, partial_permitted)
    extra = (dict(partial_sink=partial_sink, partial_permitted=partial_permitted)
             if partial_sink is not None else {})
    status = {'closed': False}
    source = _decoded_frames(directory / profile.filename, profile, open_video, status,
                             wait_grid=wait_grid)
    schedule = (nullcontext((source, detector)) if overlap_permitted is None else
                overlap_archive(source, detector, permitted=overlap_permitted, clip=profile.clip,
                                expected_ns=profile.expected_ns, grid=profile.projection.grid_size))
    recovery = (ThreadPoolExecutor(2, "archive-recovery", initializer=_configure)
                if parallel_recovery else nullcontext())
    with schedule as (frames, adapter), recovery as pool:
        result = compare_visual_crossing_lab(
            profile.clip, frames, expected_ns=profile.expected_ns, source_closed=lambda: status['closed'],
            seed_box=profile.seed_box, projection=profile.projection,
            boundary_mm=302.5, uncertainty_mm=0, max_span_ns=2_000_000_000,
            detector=adapter, observe=observe, recovery_pool=pool, track_sink=track_sink, **extra,
        )
    if overlap_permitted is not None:
        # The consumer only times its wait; this is not inference latency.
        timing = result["timing"]
        timing["detector_wait"] = timing.pop("detector")
    if not status['closed']:
        raise RuntimeError('No complete archive comparison')
    return dict(result, native_pts_verified=True, video_sha256=profile.sha256,
                archive_sha256=list(profile.archive_hashes), profile='mobile_dev_v2' if profile.mobile else 't02_archived_visual_v1',
                decoder=profile.decoder,
                historical_pixel_equivalence_validated=False,
                physical_validated=False, reference_used=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--directory', type=Path, required=True,
                        help='Local authorized archive directory (three metadata JSONs and selected MOV)')
    parser.add_argument('--clip', choices=tuple(_FILES), required=True)
    parser.add_argument('--detector', choices=('yolox-s', 'nanodet'), default='yolox-s')
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True, help='New private local JSON')
    args = parser.parse_args(argv)
    try:
        # The existing optional decoder is never installed or downloaded here.
        import av

        profile = read_archive_profile(args.directory, args.clip)
        if args.report.exists():
            raise ValueError('Report already exists')
        cv2.setNumThreads(1)
        cv2.ocl.setUseOpenCL(False)
        memory_before = process_memory()
        factory = YoloXDetector if args.detector == 'yolox-s' else NanoDetDetector
        detector = factory(args.model)
        memory_loaded = process_memory()
        result = run_archive(args.directory, profile, detector, lambda handle: av.open(handle, mode='r'))
        result.update(
            model=detector.metadata(), revision=checkout_revision(),
            environment=dict(os=platform.system(), machine=platform.machine(),
                             python=platform.python_version(), numpy=np.__version__,
                             opencv=cv2.__version__, pyav=av.__version__,
                             opencv_threads=cv2.getNumThreads(), opencl=cv2.ocl.useOpenCL()),
            memory_before_model=memory_before, memory_after_model=memory_loaded,
            memory_after_run=process_memory(),
        )
        payload = json.dumps(result, indent=2, allow_nan=False) + '\n'
        with args.report.open('x', encoding='utf-8') as destination:
            destination.write(payload)
    except (ImportError, OSError, ValueError, TypeError, KeyError, RuntimeError, cv2.error) as error:
        parser.error(str(error))
    print(json.dumps({key: result[key] for key in ('baseline', 'hybrid', 'observation_pairs')},
                     allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
