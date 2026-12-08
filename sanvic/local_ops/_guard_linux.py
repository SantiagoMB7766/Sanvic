"""Exec a direct service child with a Linux parent-death signal armed."""

import ctypes
import os
import signal
import sys

_PR_SET_PDEATHSIG = 1


def main(argv: list[str]) -> int:
    parent, executable, *arguments = argv
    expected_parent = int(parent)
    libc = ctypes.CDLL(None, use_errno=True)
    prctl = libc.prctl
    prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    if prctl(_PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0) != 0:
        return 125
    # A parent can die before prctl is called. Never exec after reparenting.
    if os.getppid() != expected_parent:
        return 125
    os.execv(executable, [executable, *arguments])
    return 125


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
