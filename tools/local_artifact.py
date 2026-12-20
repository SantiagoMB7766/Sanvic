"""Produce and verify a local internal source snapshot with a lockfile SBOM."""

import argparse
import base64
from hashlib import sha256
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from urllib.parse import quote
import zipfile

_LIMIT = 16 * 1024**2
_ROOT = (
    "README.md", "SECURITY.md", "THIRD_PARTY_NOTICES.md", "pyproject.toml", "requirements-dev.lock",
    "sanvic", "frontend", "docs/LOCAL_OPS.md", "docs/BACKEND.md",
)
_ROOT_FILES = set(_ROOT) - {"sanvic", "frontend"}
_FRONTEND_SUFFIXES = {".css", ".html", ".js", ".json", ".mjs", ".svg", ".ts", ".tsx"}
_FRONTEND_ROOT = {
    ".nvmrc", "package.json", "package-lock.json", "vite.config.ts", "tsconfig.json",
    "index.html", "eslint.config.js", "playwright.config.ts",
}
_HEX = re.compile(r"[a-f0-9]{64}")
_NAME = re.compile(r"[-a-zA-Z0-9_./@]+")
_MANIFEST = "MANIFEST.json"
_SBOM = "SBOM.cdx.json"
_METADATA_FILES = {"pyproject.toml", "requirements-dev.lock", "frontend/package-lock.json", "frontend/.nvmrc"}
_BACKEND_SMOKE = """
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from sanvic.backend.api import create_app
from sanvic.backend.config import Settings

with TemporaryDirectory() as work:
    root = Path(work)
    auth = root / "synthetic-credentials.json"
    auth.write_text(json.dumps([{
        "principal": "schema-only", "role": "reader", "expires_at_s": 1, "token_sha256": "0" * 64,
    }]), encoding="utf-8")
    auth.chmod(0o600)
    database = root / "synthetic.sqlite3"
    app = create_app(Settings(database, auth))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.get("/api/v1/health")
        if response.status_code != 200 or response.json() != {"schema_version": 1, "kind": "health", "status": "ok"}:
            raise SystemExit(1)
    with sqlite3.connect(database) as db:
        if db.execute("PRAGMA quick_check(1)").fetchone() != ("ok",):
            raise SystemExit(1)
        print(json.dumps({"sqlite_application_id": db.execute("PRAGMA application_id").fetchone()[0],
                          "sqlite_schema": db.execute("PRAGMA user_version").fetchone()[0]}))
"""


def _json(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def _hash(data: bytes) -> str:
    return sha256(data).hexdigest()


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Clave JSON repetida.")
        result[key] = value
    return result


def _validate_tree(names: set[str]) -> None:
    # A valid snapshot extracts to the same tree on case-sensitive and default macOS volumes.
    paths: dict[str, str] = {}
    for name in sorted(names):
        for path in (PurePosixPath(name), *PurePosixPath(name).parents):
            spelling = path.as_posix()
            if paths.setdefault(spelling.lower(), spelling) != spelling or (spelling != name and spelling in names):
                raise ValueError("Rutas ambiguas en el artefacto.")


def _allowed(name: str) -> bool:
    path = PurePosixPath(name)
    if not _NAME.fullmatch(name) or path.is_absolute() or path.as_posix() != name or ".." in path.parts:
        return False
    if name in _ROOT_FILES or path.parent.as_posix() == "frontend" and path.name in _FRONTEND_ROOT:
        return True
    if any(part.startswith(".") or part in {"node_modules", "dist", "data", "models", "reports"}
           for part in path.parts):
        return False
    return ((path.parts[0] == "sanvic" and path.suffix == ".py")
            or (path.parts[:2] in {("frontend", directory) for directory in ("src", "public", "scripts", "tests")}
                and path.suffix in _FRONTEND_SUFFIXES | {".py"}))


def _sources(repo: Path, commit: str) -> dict[str, bytes]:
    with subprocess.Popen(
        ["git", "-C", str(repo), "archive", "--format=tar", commit, "--", *_ROOT],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    ) as process:
        assert process.stdout is not None
        data = process.stdout.read(_LIMIT + 1)
        if len(data) > _LIMIT:
            process.kill()
            raise ValueError("El contenido de Git excede el presupuesto.")
        if process.wait(timeout=10) != 0:
            raise ValueError("No se pudo leer el commit de Git.")
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        for item in archive:
            if not _allowed(item.name):
                continue
            if not item.isfile() or item.name in files:
                raise ValueError("Entrada no regular o repetida en el snapshot.")
            handle = archive.extractfile(item)
            if handle is None:
                raise ValueError("Archivo de Git incompleto.")
            with handle:
                files[item.name] = handle.read()
    return files


def _sbom(files: dict[str, bytes], version: str) -> bytes:
    components = []
    lock = files["requirements-dev.lock"].decode()
    for requirement in lock.replace("\\\n", "").splitlines():
        if not requirement or requirement.lstrip().startswith("#"):
            continue
        match = re.fullmatch(
            r"([a-zA-Z0-9_.-]+)==([a-zA-Z0-9_.+!]+)\s*(?:;\s*([a-zA-Z0-9_ .*'\"!<>=()]+?))?"
            r"\s+((?:--hash=sha256:[a-f0-9]{64}\s*)+)", requirement,
        )
        if match is None:
            raise ValueError("Entrada del lock Python fuera del formato fijado con SHA-256.")
        name, pinned, marker, hashes = match.groups()
        component = {
            "type": "library", "name": name, "version": pinned, "purl": f"pkg:pypi/{name}@{quote(pinned, safe='')}",
            "hashes": [{"alg": "SHA-256", "content": value} for value in re.findall(r"sha256:([a-f0-9]{64})", hashes)],
            "properties": [{"name": "sanvic:scope", "value": "locked-candidates"},
                           {"name": "sanvic:python-marker", "value": marker or ""}],
        }
        components.append(component)
    packages = json.loads(files["frontend/package-lock.json"], object_pairs_hook=_unique_object)["packages"]
    for path, entry in sorted(packages.items()):
        if not path:
            continue
        name = path.split("node_modules/")[-1]
        pinned = entry["version"]
        properties = [{"name": "sanvic:npm-lock-entry", "value": path}]
        component = {
            "type": "library", "name": name, "version": pinned,
            "purl": f"pkg:npm/{quote(name, safe='/')}@{quote(pinned, safe='')}",
            "properties": properties,
        }
        algorithm, separator, encoded = entry.get("integrity", "").partition("-")
        if separator and algorithm == "sha512":
            digest = base64.b64decode(encoded, validate=True)
            if len(digest) != 64:
                raise ValueError("Digest SHA-512 npm inválido.")
            component["hashes"] = [{"alg": "SHA-512", "content": digest.hex()}]
        else:
            owner, _, _ = path.rpartition("/node_modules/")
            if not entry.get("inBundle") or not packages.get(owner, {}).get("integrity", "").startswith("sha512-"):
                raise ValueError("Entrada del lock npm sin integridad SHA-512.")
            properties.append({"name": "sanvic:npm-bundled-in", "value": owner})
        if entry.get("license"):
            component["licenses"] = [{"license": {"name": entry["license"]}}]
        components.append(component)
    return _json({"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
                  "metadata": {"component": {"type": "application", "name": "sanvic-edge", "version": version}},
                  "components": components})


def build(repo: Path, ref: str, output: Path) -> str:
    commit = subprocess.check_output(
        ["git", "-C", str(repo), "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"],
        text=True, timeout=5,
    ).strip()
    files = _sources(repo, commit)
    _validate_tree(set(files) | {_MANIFEST, _SBOM})
    project = tomllib.loads(files["pyproject.toml"].decode())["project"]
    files[_SBOM] = _sbom(files, project["version"])
    files[_MANIFEST] = _json({
        "format": 1, "commit": commit, "version": project["version"],
        "license_status": "internal; source-license-agreement-pending",
        "requires_python": project["requires-python"], "node_version": files["frontend/.nvmrc"].decode().strip(),
        "files": {name: {"sha256": _hash(data), "bytes": len(data)} for name, data in sorted(files.items())},
    })
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as handle:
        staging = Path(handle.name)
        try:
            with zipfile.ZipFile(handle, "w") as archive:
                for name, data in sorted(files.items()):
                    entry = zipfile.ZipInfo(name)
                    entry.create_system = 3
                    entry.external_attr = 0o100644 << 16
                    archive.writestr(entry, data)
            handle.flush()
            handle.seek(0)
            result = _hash(handle.read(_LIMIT + 1))
            if handle.tell() > _LIMIT:
                raise ValueError("El artefacto supera el presupuesto.")
            os.fsync(handle.fileno())
            os.link(staging, output)
            return result
        finally:
            handle.close()  # Windows cannot unlink a live NamedTemporaryFile.
            staging.unlink(missing_ok=True)


def _verified_archive(artifact: Path, expected: str) -> tuple[bytes, dict]:
    if not _HEX.fullmatch(expected):
        raise ValueError("Formato de huella inválido.")
    if os.name == "nt":
        if __package__ or __name__ != "__main__":
            from tools.private_transfer_windows import locked_reader
        else:
            from private_transfer_windows import locked_reader
        with locked_reader(artifact.absolute(), artifact.lstat()) as (stream, check):
            data = stream.read(_LIMIT + 1)
            check()
    else:
        with os.fdopen(os.open(artifact, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("El artefacto debe ser un archivo regular.")
            data = stream.read(_LIMIT + 1)
    if len(data) > _LIMIT or _hash(data) != expected:
        raise ValueError("La huella aprobada no coincide.")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        names = {entry.filename for entry in entries}
        if (len(entries) != len(names) or not (_METADATA_FILES | {_MANIFEST, _SBOM}) <= names
                or sum(entry.file_size for entry in entries) > _LIMIT
                or any(entry.compress_type != zipfile.ZIP_STORED
                       or not stat.S_ISREG(entry.external_attr >> 16)
                       or entry.orig_filename != entry.filename
                       or (entry.filename not in {_MANIFEST, _SBOM} and not _allowed(entry.filename))
                       for entry in entries)):
            raise ValueError("Entradas inválidas en el artefacto.")
        _validate_tree(names)
        manifest = json.loads(archive.read(_MANIFEST), object_pairs_hook=_unique_object)
        if (type(manifest["format"]) is not int or manifest["format"] != 1
                or not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", manifest["commit"])
                or manifest["license_status"] != "internal; source-license-agreement-pending"
                or manifest["files"].keys() != names - {_MANIFEST}):
            raise ValueError("El manifiesto no coincide con los miembros.")
        for name, metadata in manifest["files"].items():
            contents = archive.read(name)
            if metadata != {"bytes": len(contents), "sha256": _hash(contents)}:
                raise ValueError("El contenido no coincide con el manifiesto.")
        inputs = {name: archive.read(name) for name in _METADATA_FILES}
        project = tomllib.loads(inputs["pyproject.toml"].decode())["project"]
        if (manifest["version"] != project["version"] or manifest["requires_python"] != project["requires-python"]
                or manifest["node_version"] != inputs["frontend/.nvmrc"].decode().strip()
                or archive.read(_SBOM) != _sbom(inputs, project["version"])):
            raise ValueError("Metadatos o SBOM incoherentes con las fuentes.")
        return data, manifest


def verify(artifact: Path, expected: str) -> dict:
    _, manifest = _verified_archive(artifact, expected)
    return {"commit": manifest["commit"], "version": manifest["version"],
            "files": len(manifest["files"]) + 1, "valid": True}


def compare(reference: Path, reference_pin: str, candidate: Path, candidate_pin: str) -> dict:
    """Find compatibility boundaries that changed; never infer safe activation."""
    _, old = _verified_archive(reference, reference_pin)
    _, new = _verified_archive(candidate, candidate_pin)
    baseline, proposed = old["files"], new["files"]
    changed = {path for path in baseline.keys() | proposed.keys() if baseline.get(path) != proposed.get(path)}
    return {
        "version_before": old["version"], "version_candidate": new["version"],
        "python_requirement_changed": old["requires_python"] != new["requires_python"],
        "python_lock_changed": "requirements-dev.lock" in changed,
        "npm_lock_changed": "frontend/package-lock.json" in changed,
        "frontend_api_binding_changed": "frontend/src/api/generated.ts" in changed,
        "backend_sources_changed": sorted(path for path in changed if path.startswith("sanvic/backend/")),
        "sqlite_storage_source_changed": "sanvic/backend/storage.py" in changed,
        "backend_activation_approved": False,
    }


def stage_backend(artifact: Path, expected: str, wheelhouse: Path, destination: Path,
                  expected_openapi: str) -> dict:
    """Prepare a pinned candidate offline; no persistent instance is opened or changed."""
    data, manifest = _verified_archive(artifact, expected)
    if not _HEX.fullmatch(expected_openapi) or sys.version_info[:2] != (3, 12):
        raise ValueError("Se necesita Python 3.12 y la huella OpenAPI aprobada.")
    if not wheelhouse.is_dir():
        raise ValueError("Se necesita un directorio local de wheels previamente preparado.")
    destination = destination.absolute()
    destination.mkdir(mode=0o700)
    source = destination / "source"
    source.mkdir(mode=0o700)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name in manifest["files"]:
            path = source / name
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(archive.read(name))
    env = {key: os.environ[key] for key in ("PATH", "TMPDIR", "LANG") if key in os.environ}
    env.update(PIP_CONFIG_FILE=os.devnull, PIP_DISABLE_PIP_VERSION_CHECK="1",
               PIP_NO_INDEX="1", PYTHONNOUSERSITE="1", HOME=str(destination))
    venv = destination / "venv"
    python = str(venv / "bin/python")
    commands = [
        [sys.executable, "-I", "-m", "venv", str(venv)],
        [python, "-I", "-m", "pip", "install", "--no-index", "--only-binary=:all:", "--require-hashes",
         "--find-links", str(wheelhouse.resolve()), "-r", str(source / "requirements-dev.lock")],
        [python, "-I", "-m", "pip", "install", "--no-index", "--no-build-isolation", "--no-deps", "-e", ".[backend]"],
        [python, "-I", "-m", "pip", "check"],
    ]
    for argv in commands:
        subprocess.run(argv, cwd=source, env=env, check=True, timeout=180, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    specification = subprocess.check_output(
        [python, "-I", str(source / "frontend/scripts/openapi.py")],
        cwd=source, env=env, timeout=30, stderr=subprocess.DEVNULL,
    )
    signature = _hash(_json(json.loads(specification)))
    if signature != expected_openapi:
        raise ValueError("El OpenAPI generado no coincide con la referencia.")
    smoke = json.loads(subprocess.check_output([python, "-I", "-c", _BACKEND_SMOKE], cwd=source, env=env,
                                               timeout=30, stderr=subprocess.DEVNULL))
    report = {"version": manifest["version"], "commit": manifest["commit"], "openapi_sha256": signature,
              "offline_dependency_check": True, "synthetic_health": True, "empty_database_schema": smoke,
              "backend_activation_approved": False}
    with (destination / "PREPARED.json").open("xb") as stream:
        stream.write(_json(report))
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    create = commands.add_parser("build")
    create.add_argument("--repo", type=Path, default=Path.cwd())
    create.add_argument("--ref", default="HEAD")
    create.add_argument("--output", type=Path, required=True)
    check = commands.add_parser("verify")
    check.add_argument("--artifact", type=Path, required=True)
    check.add_argument("--sha256", required=True)
    comparison = commands.add_parser("compare")
    comparison.add_argument("--reference", type=Path, required=True)
    comparison.add_argument("--reference-sha256", required=True)
    comparison.add_argument("--candidate", type=Path, required=True)
    comparison.add_argument("--candidate-sha256", required=True)
    stage = commands.add_parser("stage-backend")
    stage.add_argument("--artifact", type=Path, required=True)
    stage.add_argument("--sha256", required=True)
    stage.add_argument("--wheelhouse", type=Path, required=True)
    stage.add_argument("--destination", type=Path, required=True)
    stage.add_argument("--openapi-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "build":
            result = {"sha256": build(args.repo, args.ref, args.output)}
        elif args.action == "verify":
            result = verify(args.artifact, args.sha256)
        elif args.action == "compare":
            result = compare(args.reference, args.reference_sha256, args.candidate, args.candidate_sha256)
        else:
            result = stage_backend(args.artifact, args.sha256, args.wheelhouse, args.destination, args.openapi_sha256)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError,
            tarfile.TarError, zipfile.BadZipFile):
        print("No se pudo verificar o construir el snapshot local; revisa SHA, rutas y locks.", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
