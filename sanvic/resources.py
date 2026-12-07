"""Process resource measurements shared by local entry points."""

import sys


def peak_rss_bytes() -> int | None:
    """Return the process-lifetime RSS high-water mark where units are known."""
    if sys.platform not in ("linux", "darwin"):
        return None
    import resource

    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value * (1024 if sys.platform == "linux" else 1))
