"""Current-process RSS supplement for the opt-in detector soak only."""

from collections.abc import Callable
from pathlib import Path
import re
import sys

_LINUX_ROLLUP = Path('/proc/self/smaps_rollup')
_MAX_BYTES = 16_384
_RSS_LINE = re.compile(rb'Rss:[ \t]+([0-9]{1,16})[ \t]+kB[ \t]*')


def _linux_current_rss() -> int | None:
    """Read the kernel's rollup RSS in bytes, or explicitly leave it unknown."""
    try:
        with _LINUX_ROLLUP.open('rb') as stream:
            data = stream.read(_MAX_BYTES + 1)
    except OSError:
        return None
    if len(data) > _MAX_BYTES:
        return None
    rows = [line for line in data.splitlines() if line.startswith(b'Rss:')]
    if len(rows) != 1:
        return None
    match = _RSS_LINE.fullmatch(rows[0])
    if match is None:
        return None
    kib = int(match[1])
    return kib * 1024 if kib > 0 else None


def sample_soak_memory(sample_native: Callable[[], dict]) -> dict:
    """Preserve the native peak and supplement Linux current RSS if available.

    Linux rollup and getrusage use different accounting and sampling instants.
    Their numbers need not be ordered; never infer one from the other.
    On an unsupported host or unavailable rollup, retain the native report.
    """
    native = sample_native()
    if (sys.platform != 'linux' or native['status'] != 'available'
            or native['method'] != 'getrusage_peak_rss'
            or native['current_resident_bytes'] is not None):
        return native
    current = _linux_current_rss()
    if current is None:
        return native
    return dict(native, method='smaps_rollup_rss_getrusage_peak', current_resident_bytes=current)
