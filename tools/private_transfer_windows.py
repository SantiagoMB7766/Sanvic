"""Fail-closed NTFS reader; native APIs are loaded only on Windows.

Path stat and descriptor stat can expose different ctime meanings. Preserve
stability within each API; cross-check file identity, size, mtime and birth.
The share mode denies data writes and deletion, not metadata changes.
"""

from contextlib import contextmanager
import os
from pathlib import Path
import stat


def snapshot(info: os.stat_result) -> tuple:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def cross_check(path: os.stat_result, descriptor: os.stat_result) -> None:
    """Never ignore identity or within-view ctime to accommodate Windows."""
    if (not stat.S_ISREG(path.st_mode) or not stat.S_ISREG(descriptor.st_mode)
            or not path.st_dev or not path.st_ino or not descriptor.st_dev or not descriptor.st_ino
            or snapshot(path)[:4] != snapshot(descriptor)[:4]):
        raise ValueError("File identity or metadata mismatch")
    a = getattr(path, "st_birthtime_ns", None)
    b = getattr(descriptor, "st_birthtime_ns", None)
    if (a is None) != (b is None) or (a is not None and a != b):
        raise ValueError("File birth time mismatch")


class _Native:
    def __init__(self) -> None:
        if os.name != "nt":
            raise ValueError("Native Windows reader unavailable")
        import ctypes
        from ctypes import wintypes as w

        class Info(ctypes.Structure):
            _fields_ = [("attributes", w.DWORD), ("birth", w.FILETIME),
                        ("access", w.FILETIME), ("write", w.FILETIME),
                        ("volume", w.DWORD), ("size_high", w.DWORD),
                        ("size_low", w.DWORD), ("links", w.DWORD),
                        ("index_high", w.DWORD), ("index_low", w.DWORD)]

        class FileId(ctypes.Structure):
            _fields_ = [("volume", ctypes.c_ulonglong), ("index", ctypes.c_ubyte * 16)]

        self.ctypes, self.Info, self.FileId = ctypes, Info, FileId
        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        self.api.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID,
                                        w.DWORD, w.DWORD, w.HANDLE]
        self.api.CreateFileW.restype = w.HANDLE
        self.api.CloseHandle.argtypes = [w.HANDLE]
        self.api.CloseHandle.restype = w.BOOL
        self.api.GetFileType.argtypes = [w.HANDLE]
        self.api.GetFileType.restype = w.DWORD
        self.api.GetFileInformationByHandle.argtypes = [w.HANDLE, ctypes.POINTER(Info)]
        self.api.GetFileInformationByHandle.restype = w.BOOL
        self.api.GetFileInformationByHandleEx.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
        self.api.GetFileInformationByHandleEx.restype = w.BOOL
        self.api.GetVolumeInformationByHandleW.argtypes = [
            w.HANDLE, w.LPWSTR, w.DWORD, ctypes.POINTER(w.DWORD),
            ctypes.POINTER(w.DWORD), ctypes.POINTER(w.DWORD), w.LPWSTR, w.DWORD]
        self.api.GetVolumeInformationByHandleW.restype = w.BOOL

    def open(self, path: Path, *, directory: bool = False) -> int:
        # No UNC, device namespace, alternate streams, or reparse ancestors.
        if (not path.is_absolute() or path.anchor.startswith("\\\\")
                or len(path.drive) != 2 or path.drive[1] != ":"
                or any(":" in part for part in path.parts[1:])):
            raise ValueError("Expected an ordinary local NTFS path")
        for item in (path, *path.parents):
            if getattr(item.lstat(), "st_file_attributes", 0) & 0x400:
                raise ValueError("Reparse paths are not admitted")
        # GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING,
        # FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_SEQUENTIAL_SCAN.
        flags = 0x08200000 | (0x02000000 if directory else 0)
        h = self.api.CreateFileW(str(path), 0x80000000, 1, None, 3, flags, None)
        if h == self.ctypes.c_void_p(-1).value:
            raise self.ctypes.WinError(self.ctypes.get_last_error())
        try:
            self.info(h, directory=directory)
            fs = self.ctypes.create_unicode_buffer(32)
            if (not self.api.GetVolumeInformationByHandleW(h, None, 0, None, None, None, fs, len(fs))
                    or fs.value != "NTFS"):
                raise ValueError("Only verified local NTFS is admitted")
        except BaseException:
            self.api.CloseHandle(h)
            raise
        return h

    def info(self, h: int, *, directory: bool = False) -> tuple:
        i = self.Info()
        if (self.api.GetFileType(h) != 1
                or not self.api.GetFileInformationByHandle(h, self.ctypes.byref(i))):
            raise ValueError("Expected a verifiable disk file")
        # Python >=3.12 exposes a 64-bit volume and up to 128-bit file ID.
        # Never compare the legacy 32-bit volume serial against that value.
        identity = self.FileId()
        if not self.api.GetFileInformationByHandleEx(h, 18, self.ctypes.byref(identity),
                                                     self.ctypes.sizeof(identity)):
            raise ValueError("Full native file identity unavailable")
        index = int.from_bytes(bytes(identity.index), "little")
        if (bool(i.attributes & 0x10) != directory or i.attributes & 0x400
                or not identity.volume or not index):
            raise ValueError("Expected a regular file with stable native identity")
        birth = ((i.birth.dwHighDateTime << 32) | i.birth.dwLowDateTime) * 100 - 11644473600000000000
        write = ((i.write.dwHighDateTime << 32) | i.write.dwLowDateTime) * 100 - 11644473600000000000
        return identity.volume, index, (i.size_high << 32) | i.size_low, write, birth, i.attributes


@contextmanager
def locked_reader(path: Path, before: os.stat_result):
    """Yield a read stream and explicit pre-publication verifier while locked."""
    import msvcrt

    native = _Native()
    handle = native.open(path)
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        native.api.CloseHandle(handle)
        raise
    # open_osfhandle owns handle from here; close exactly once via the file.
    try:
        stream = os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise
    with stream:
        descriptor = os.fstat(stream.fileno())
        cross_check(before, descriptor)
        baseline = native.info(handle)
        if baseline[:4] != snapshot(descriptor)[:4]:
            raise ValueError("Native identity mismatch")
        for info in (before, descriptor):
            birth = getattr(info, "st_birthtime_ns", None)
            if birth is not None and birth != baseline[4]:
                raise ValueError("Native birth time mismatch")

        def verify() -> None:
            if snapshot(os.fstat(stream.fileno())) != snapshot(descriptor):
                raise ValueError("Descriptor changed while reading")
            current = path.lstat()
            if snapshot(current) != snapshot(before):
                raise ValueError("Source path changed while reading")
            cross_check(current, os.fstat(stream.fileno()))
            reopened = native.open(path)
            try:
                if native.info(reopened) != baseline or native.info(handle) != baseline:
                    raise ValueError("Native source changed while reading")
            finally:
                native.api.CloseHandle(reopened)

        verify()
        yield stream, verify


def check_destination_parent(path: Path) -> None:
    """Reject non-NTFS/reparse output locations in the trusted one-writer model."""
    native = _Native()
    handle = native.open(path, directory=True)
    native.api.CloseHandle(handle)
