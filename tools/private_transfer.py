"""Split/reassemble trusted local bytes; never upload, decode or change originals.

Run outside Git in a private local directory, with a single writer. The manifest
is private and is not an authenticity proof. Join requires a source SHA-256
obtained independently through the authorized private channel.
"""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import tempfile


MAX_CHUNK = 128 * 1024**2
MAX_PARTS = 4096
BUFFER = 1024**2
MAX_MANIFEST = 2 * 1024**2


def _regular(path: Path) -> os.stat_result:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Expected a regular local file")
    return info


def _snapshot(info: os.stat_result) -> tuple:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _destination(path: Path) -> None:
    if (path.exists() or path.is_symlink() or path.anchor.startswith("\\\\")
            or not path.parent.is_dir()
            or any((p / ".git").exists() for p in (path.resolve(), *path.resolve().parents))):
        raise ValueError("Choose a new private local destination outside Git")


def _hash(value: str) -> bool:
    return type(value) is str and re.fullmatch("[a-f0-9]{64}", value) is not None


def split_file(source: Path, destination: Path, chunk_bytes: int = MAX_CHUNK) -> Path:
    """One streaming pass over the source; chunks are byte ranges, not videos."""
    _destination(destination)
    before = _regular(source)
    if source.anchor.startswith("\\\\"):
        raise ValueError("Expected a local source")
    if (type(chunk_bytes) is not int or not 1 <= chunk_bytes <= MAX_CHUNK
            or not 0 < before.st_size <= chunk_bytes * MAX_PARTS):
        raise ValueError("Invalid source size or chunk budget")
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".incomplete-transfer-") as temp:
        stage = Path(temp)
        full = sha256()
        parts = []
        with source.open("rb") as src:
            if _snapshot(os.fstat(src.fileno())) != _snapshot(before):
                raise ValueError("Source changed before reading")
            remaining = before.st_size
            while remaining:
                size = min(chunk_bytes, remaining)
                name = f"part{len(parts):06d}.bin"
                part_hash = sha256()
                with (stage / name).open("xb") as out:
                    left = size
                    while left:
                        data = src.read(min(BUFFER, left))
                        if not data:
                            raise ValueError("Source truncated")
                        out.write(data)
                        part_hash.update(data)
                        full.update(data)
                        left -= len(data)
                    out.flush()
                    os.fsync(out.fileno())
                parts.append(dict(name=name, bytes=size, sha256=part_hash.hexdigest()))
                remaining -= size
            if src.read(1) or _snapshot(os.fstat(src.fileno())) != _snapshot(before):
                raise ValueError("Source changed while reading")
        if _snapshot(_regular(source)) != _snapshot(before):
            raise ValueError("Source replaced while reading")
        manifest = dict(schema=1, bytes=before.st_size, sha256=full.hexdigest(),
                        chunk_bytes=chunk_bytes, parts=parts)
        with (stage / "manifest.json").open("x", encoding="utf8") as out:
            json.dump(manifest, out, sort_keys=True, indent=2)
            out.flush()
            os.fsync(out.fileno())
        # Trusted directory, one writer; this does not provide a cross-process lock.
        _destination(destination)
        stage.rename(destination)
    return destination / "manifest.json"


def _unique(items: list) -> dict:
    data = dict(items)
    if len(data) != len(items):
        raise ValueError("Duplicate manifest key")
    return data


def _manifest(root: Path, expected_sha256: str) -> dict:
    if root.is_symlink() or not root.is_dir() or root.anchor.startswith("\\\\"):
        raise ValueError("Expected a trusted local package")
    path = root / "manifest.json"
    _regular(path)
    with path.open("rb") as stream:
        data = stream.read(MAX_MANIFEST+1)
    if len(data) > MAX_MANIFEST:
        raise ValueError("Manifest budget exceeded")
    m = json.loads(data, object_pairs_hook=_unique)
    if (not _hash(expected_sha256) or type(m) is not dict
            or set(m) != {"schema", "bytes", "sha256", "chunk_bytes", "parts"}
            or type(m["schema"]) is not int or m["schema"] != 1
            or m["sha256"] != expected_sha256
            or type(m["chunk_bytes"]) is not int or not 1 <= m["chunk_bytes"] <= MAX_CHUNK
            or type(m["bytes"]) is not int or not 0 < m["bytes"] <= MAX_PARTS*MAX_CHUNK
            or type(m["parts"]) is not list or not 1 <= len(m["parts"]) <= MAX_PARTS):
        raise ValueError("Invalid manifest or independent source digest")
    total = 0
    names = {"manifest.json"}
    for i, part in enumerate(m["parts"]):
        name = f"part{i:06d}.bin"
        if (type(part) is not dict or set(part) != {"name", "bytes", "sha256"}
                or part["name"] != name or not _hash(part["sha256"])
                or type(part["bytes"]) is not int or not 1 <= part["bytes"] <= m["chunk_bytes"]
                or (i < len(m["parts"])-1 and part["bytes"] != m["chunk_bytes"])):
            raise ValueError("Invalid part inventory")
        names.add(name)
        total += part["bytes"]
    if total != m["bytes"] or {p.name for p in root.iterdir()} != names:
        raise ValueError("Missing/extra parts or inconsistent total")
    return m


def join_file(root: Path, destination: Path, expected_sha256: str) -> Path:
    """Verify every byte and the external digest before exclusive publication."""
    _destination(destination)
    m = _manifest(root, expected_sha256)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".incomplete-transfer-") as temp:
        stage = Path(temp) / "verified"
        full = sha256()
        with stage.open("xb") as out:
            for part in m["parts"]:
                path = root / part["name"]
                before = _regular(path)
                if before.st_size != part["bytes"]:
                    raise ValueError("Part size mismatch")
                hashed = sha256()
                with path.open("rb") as src:
                    if _snapshot(os.fstat(src.fileno())) != _snapshot(before):
                        raise ValueError("Part replaced before reading")
                    left = part["bytes"]
                    while left:
                        data = src.read(min(BUFFER, left))
                        if not data:
                            raise ValueError("Part truncated")
                        out.write(data)
                        hashed.update(data)
                        full.update(data)
                        left -= len(data)
                    if (src.read(1) or hashed.hexdigest() != part["sha256"]
                            or _snapshot(os.fstat(src.fileno())) != _snapshot(before)):
                        raise ValueError("Part changed or digest mismatch")
            if full.hexdigest() != expected_sha256:
                raise ValueError("Reconstructed source digest mismatch")
            out.flush()
            os.fsync(out.fileno())
        os.chmod(stage, 0o600)
        # Hard-link publication cannot replace an occupied file, including a symlink.
        os.link(stage, destination)
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    split = sub.add_parser("split")
    split.add_argument("source", type=Path)
    split.add_argument("destination", type=Path)
    split.add_argument("--chunk-mib", type=int, default=128)
    join = sub.add_parser("join")
    join.add_argument("package", type=Path)
    join.add_argument("destination", type=Path)
    join.add_argument("--expected-sha256", required=True)
    args = parser.parse_args()
    try:
        if args.operation == "split":
            split_file(args.source.absolute(), args.destination.absolute(), args.chunk_mib*1024**2)
        else:
            join_file(args.package.absolute(), args.destination.absolute(), args.expected_sha256)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(2, f"Transfer incomplete ({type(exc).__name__}); no verified output published.\n")
    print("Complete locally. Keep the package and its manifest private; original unchanged.")


if __name__ == "__main__":
    main()
