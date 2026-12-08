"""Paired isolated reproduction of the image payload read regression.

Exact helpers copied from main 266b1f1 and the candidate. No models or media.
"""
import hashlib
import os
from pathlib import Path
import stat
import sys
import time
import tracemalloc
import tempfile
import statistics
import json
import platform

def baseline(root: Path, relative: str, expected: str, limit: int) -> bytes:
    path = (root / relative).resolve(strict=True)
    if not path.is_relative_to(root):
        raise ValueError("Image outside explicit source root")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise ValueError("Expected a nonempty regular image within byte budget")
        payload = handle.read(limit + 1)
    # Decode these exact bytes, not a path that might now refer to other data.
    if len(payload) > limit or hashlib.sha256(payload).hexdigest() != expected:
        raise ValueError("Image byte budget or SHA-256 mismatch")
    return payload


def candidate(root: Path, relative: str, expected: str, limit: int) -> bytes:
    path = (root / relative).resolve(strict=True)
    if not path.is_relative_to(root):
        raise ValueError("Image outside explicit source root")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise ValueError("Expected a nonempty regular image within byte budget")
        if info.st_size >= sys.maxsize:
            raise ValueError("Image size exceeds addressable read budget")
        # Read the observed size, not the potentially much larger budget.
        payload = handle.read(info.st_size)
        if len(payload) != info.st_size or handle.read(1):
            raise ValueError("Image size changed during read")
    # Decode these exact bytes, not a path that might now refer to other data.
    if len(payload) > limit or hashlib.sha256(payload).hexdigest() != expected:
        raise ValueError("Image byte budget or SHA-256 mismatch")
    return payload


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        p = root / 'sample.bin'
        data = bytes(range(256)) * 4
        p.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        results = {}
        for name, fn in [('baseline', baseline), ('candidate', candidate)]:
            try:
                assert fn(root, p.name, digest, 2**63 - 1) == data
                results[name] = 'success'
            except Exception as exc:
                results[name] = type(exc).__name__
        assert results == {'baseline': 'OverflowError', 'candidate': 'success'}, results
        cases = {}
        for size in (1024, 1024**2, 16 * 1024**2):
            data = (bytes(range(256)) * (size // 256))
            p.write_bytes(data)
            digest = hashlib.sha256(data).hexdigest()
            repeats = 7
            loops = 100 if size == 1024 else (30 if size == 1024**2 else 4)
            runs = {name: [] for name in ('baseline', 'candidate')}
            peaks = {name: [] for name in runs}
            for i in range(repeats):
                order = [('baseline', baseline), ('candidate', candidate)]
                if i % 2:
                    order.reverse()
                for name, fn in order:
                    assert fn(root, p.name, digest, 16 * 1024**2) == data
                    t = time.process_time_ns()
                    for _ in range(loops):
                        assert fn(root, p.name, digest, 16 * 1024**2) == data
                    runs[name].append((time.process_time_ns() - t) / loops)
                    tracemalloc.start()
                    assert fn(root, p.name, digest, 16 * 1024**2) == data
                    peaks[name].append(tracemalloc.get_traced_memory()[1])
                    tracemalloc.stop()
            cases[str(size)] = {'loops': loops, 'repetitions': repeats, 'cpu_ns_per_call': runs,
                'tracemalloc_peak_bytes': peaks, 'medians': {n: {'cpu_ns': statistics.median(runs[n]),
                    'tracemalloc_peak_bytes': statistics.median(peaks[n])} for n in runs}}
        print(json.dumps({'python': platform.python_version(), 'platform': platform.platform(),
                          'cpu': next((x.split(':', 1)[1].strip() for x in Path('/proc/cpuinfo').read_text().splitlines() if x.startswith('model name')), 'unknown'),
                          'max_budget_regression': results, 'cases': cases}, indent=2))

if __name__ == '__main__':
    main()
