"""Local-only diagnostic of the authorized 33-frame demo package; no events."""

import argparse
from collections import Counter
from dataclasses import asdict
from fractions import Fraction
import hashlib
import json
from math import ceil, isfinite
from pathlib import Path
import platform
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns, process_time_ns
from zipfile import BadZipFile, ZipFile

import cv2
import numpy as np

from sanvic.offline_physical_replay import compare_image_reference, replay_image_geometry
from sanvic.resources import peak_rss_bytes


MAX_BYTES = 16 * 1024**2
MEMBERS = {'demo.mp4', 'provenance.json', 'README.txt'}


def read_package(path: Path, destination: Path) -> tuple[int, ...]:
    """Validate the known demo format; extract only video to a private temp path."""
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError('package_size')
    with ZipFile(path) as archive:
        infos = archive.infolist()
        if (len(infos) != len(MEMBERS) or {i.filename for i in infos} != MEMBERS
                or any(i.flag_bits & 1 for i in infos)
                or sum(i.file_size for i in infos) > MAX_BYTES
                or archive.getinfo('provenance.json').file_size > 65536):
            raise ValueError('package_members')
        if archive.testzip() is not None:
            raise ValueError('package_crc')
        p = json.loads(archive.read('provenance.json'))
        if (p['derived_frames'] != 33 or p['derived_width'] != 720
                or p['derived_height'] != 700 or p['derived_time_base'] != '1/600'
                or p['included_source_indices'] != [70, 102]
                or len(p['mapping']) != 33):
            raise ValueError('package_profile')
        times = []
        for i, row in enumerate(p['mapping']):
            pts = row['relative_pts']
            ns = row['relative_ns']
            if (type(pts) is not int or type(ns) is not int or pts < 0
                    or row['derived_index'] != i or row['source_index'] != 70+i
                    or ns != round(Fraction(pts, 600)*1_000_000_000)
                    or (i == 0 and ns != 0)
                    or (i > 0 and not 0 < ns-times[-1] <= 80_000_000)):
                raise ValueError('package_schedule')
            times.append(ns)
        digest = hashlib.sha256()
        with archive.open('demo.mp4') as source, destination.open('xb') as out:
            total = 0
            while chunk := source.read(65536):
                total += len(chunk)
                if total > MAX_BYTES:
                    raise ValueError('video_size')
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != p['derived_sha256']:
            raise ValueError('video_digest')
    return tuple(times)


def geometry_profile(path: Path) -> dict:
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
    try:
        ok, frame = cap.read()
        if not ok or frame.shape != (700, 720, 3) or frame.dtype != np.uint8:
            raise ValueError('first_frame')
        hsv = cv2.cvtColor(frame[525:], cv2.COLOR_BGR2HSV)
        red = (((hsv[:, :, 0] <= 10) | (hsv[:, :, 0] >= 170))
               & (hsv[:, :, 1] >= 100) & (hsv[:, :, 2] >= 60))
        cols = np.flatnonzero(red.mean(axis=0) >= .8)
        if not cols.size or not np.all(np.diff(cols) == 1):
            raise ValueError('boundary_ambiguous')
        x = (int(cols[0])+int(cols[-1])+1)//2
        return dict(hue=(90, 135), saturation_min=80, value_min=40,
                    min_area=300, max_area=50000, boundary_x=x,
                    scale_px=max(x, 720-x), padding_px=2)
    finally:
        cap.release()


def read_reference(path: Path) -> tuple[str, ...]:
    with path.open('rb') as source:
        raw = source.read(65537)
    if len(raw) > 65536:
        raise ValueError('reference_size')
    record = json.loads(raw)
    if (type(record) is not dict or record.get('profile') != 'image_projection_manual_v1'
            or type(record.get('labels')) is not list or len(record['labels']) != 33
            or any(type(label) is not str or label not in
                   ('positive', 'negative', 'straddling', 'unknown') for label in record['labels'])):
        raise ValueError('reference_profile')
    return tuple(record['labels'])


def run_package(package: Path, *, reference: Path | None = None) -> dict:
    labels = read_reference(reference) if reference is not None else None
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    with TemporaryDirectory(prefix='sanvic-replay-') as tmp:
        path = Path(tmp) / 'demo.mp4'
        expected = read_package(package, path)
        profile = geometry_profile(path)
        closed = []

        def observations():
            cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
            try:
                if not cap.isOpened():
                    raise ValueError('capture_open')
                while True:
                    ok, frame = cap.read()
                    if not ok:
                        break
                    if frame.shape != (700, 720, 3) or frame.dtype != np.uint8:
                        raise ValueError('frame_profile')
                    pts = float(cap.get(cv2.CAP_PROP_POS_MSEC))
                    if not isfinite(pts) or pts < 0:
                        raise ValueError('timestamp')
                    yield round(Fraction(*pts.as_integer_ratio())*1_000_000), frame
                    del frame
            finally:
                start = perf_counter_ns()
                cap.release()
                closed.append(perf_counter_ns()-start)

        wall, cpu = perf_counter_ns(), process_time_ns()
        report = replay_image_geometry(observations(), expected_ns=expected,
                                       geometry=profile, margin=.08, max_gap_ns=80_000_000,
                                       max_crossing_ns=2_000_000_000, max_step_px=32,
                                       min_area_ratio=.75)
        wall, cpu = perf_counter_ns()-wall, process_time_ns()-cpu
        timings = sorted(r.duration_ns for r in report.rows)
        result = dict(kind='image_geometry_diagnostic', complete=report.complete,
                    reason=report.reason, frames=len(report.rows), expected_frames=len(expected),
                    adjacent_hypotheses=sum(r.adjacent_hypothesis for r in report.rows),
                    side_counts=dict(Counter(r.side for r in report.rows)),
                    image_coverage_ns=report.image_coverage_ns,
                    bracket_ns=[report.rows[i].timestamp_ns for i in report.image_bracket]
                    if report.image_bracket is not None else None,
                    p50_ns=median(timings) if timings else None,
                    p95_ns=timings[ceil(.95*len(timings))-1] if timings else None,
                    wall_ns=wall, cpu_ns=cpu, release_ns=closed[0] if closed else None,
                    peak_rss_bytes=peak_rss_bytes(), physical_event_emitted=False,
                    environment=dict(system=platform.system(), machine=platform.machine(),
                                     python=platform.python_version(), opencv=cv2.__version__,
                                     numpy=np.__version__, opencv_threads=cv2.getNumThreads()))
        if labels is not None:
            result['reference_agreement'] = asdict(compare_image_reference(report, labels))
        return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path, help='Private local demo ZIP')
    parser.add_argument('--reference', type=Path, help='Optional private manual image reference JSON')
    args = parser.parse_args()
    try:
        result = run_package(args.package, reference=args.reference)
    except (OSError, ValueError, TypeError, KeyError, BadZipFile, cv2.error, RuntimeError):
        print(json.dumps({'kind': 'image_geometry_diagnostic', 'reason': 'invalid_or_unreadable_package',
                          'physical_event_emitted': False}))
        return 2
    print(json.dumps(result, allow_nan=False))
    return 0 if result['complete'] and result['bracket_ns'] is not None else 1


if __name__ == '__main__':
    raise SystemExit(main())
