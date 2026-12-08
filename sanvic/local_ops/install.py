"""Reproduce the frontend and backend from the repository's existing locks."""

import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from .config import (
    ROOT, ROLES, Config, OperationError, access_path, database_path,
    private_directory, write_json,
)


def _step(argv: list[str], description: str, *, capture=False, cwd=ROOT, env=None) -> str:
    try:
        result = subprocess.run(argv, cwd=cwd, env=env, text=True, check=True,
                                capture_output=capture, timeout=300)
        return result.stdout.strip() if capture else ""
    except (OSError, subprocess.SubprocessError):
        raise OperationError(f"Falló {description}. Corrige el entorno y repite el comando.") from None


def tools() -> tuple[str, str, dict]:
    if sys.version_info[:2] != (3, 12):
        raise OperationError("La instalación operativa requiere Python 3.12; usa python3.12.")
    node, npm = shutil.which("node"), shutil.which("npm")
    wanted = (ROOT / "frontend/.nvmrc").read_text().strip()
    if not node or not npm or _step([node, "--version"], "la verificación de Node", capture=True) != f"v{wanted}":
        raise OperationError(f"Se necesita Node.js {wanted} y npm en PATH; usa una instalación oficial verificada.")
    return node, npm, {"node": wanted, "npm": _step([npm, "--version"], "la verificación de npm", capture=True)}


def provision(state: Path, *, lifetime_seconds: int = 86_400) -> None:
    path = state / f"access-{secrets.token_hex(8)}"
    path.mkdir(mode=0o700)
    identities = [argument for name, role in ROLES.items() for argument in ("--identity", f"{name}:{role}")]
    result = _step(
        [str(state / "venv/bin/python"), "-m", "sanvic.backend", "provision",
         "--credentials", str(path / "credentials.json"), "--lifetime-seconds", str(lifetime_seconds),
         *identities],
        "la generación de credenciales", capture=True,
    )
    write_json(path / "tokens.json", json.loads(result))
    # Publish both files together; a failed rotation leaves the previous generation usable.
    write_json(state / "access.json", path.name)


def initialize_db(state: Path, config: Config) -> None:
    path = database_path(state, config)
    credentials = access_path(state) / "credentials.json"
    _step(
        [str(state / "venv/bin/python"), "-c",
         "import sys; from pathlib import Path; from sanvic.backend.config import Settings; "
         "from sanvic.backend.storage import Repository; from sanvic.backend.auth import Authenticator; "
         "db, credentials = map(Path, sys.argv[1:3]); Authenticator(credentials); "
         "Repository(Settings(db, credentials, *map(int, sys.argv[3:]))).initialize()",
         str(path), str(credentials), str(config.max_events), str(config.max_db_mib),
         str(config.retention_seconds), str(config.sweep_seconds)],
        "la inicialización SQLite (comprueba permisos, esquema y límite de tamaño)", capture=True,
    )


def install(state: Path, config: Config) -> dict:
    node, npm, versions = tools()
    database_path(state, config)
    (state / "runtime.json").unlink(missing_ok=True)
    venv = private_directory(state / "venv")
    python = str(venv / "bin/python")
    _step([sys.executable, "-m", "venv", str(venv)], "la creación del entorno virtual")
    _step([python, "-m", "pip", "install", "--require-hashes", "--only-binary=:all:",
           "-r", str(ROOT / "requirements-dev.lock")], "la instalación del lock Python")
    _step([python, "-m", "pip", "install", "--no-build-isolation", "--no-deps",
           "-e", ".[test,quality,backend]"], "la instalación de Sanvic")
    _step([python, "-m", "pip", "check"], "la verificación de dependencias Python")
    frontend = private_directory(state / "frontend")
    npm_env = os.environ | {"PATH": f"{Path(node).parent}{os.pathsep}{os.environ.get('PATH', '')}",
                            "SANVIC_PYTHON": python}
    with TemporaryDirectory(prefix="frontend-build-", dir=state) as directory:
        staging = Path(directory) / "frontend"
        staging.mkdir(mode=0o700)
        for name in ("package.json", "package-lock.json", "vite.config.ts", "tsconfig.json", "index.html"):
            shutil.copyfile(ROOT / "frontend" / name, staging / name)
        for name in ("public", "src", "scripts"):
            shutil.copytree(ROOT / "frontend" / name, staging / name)
        _step([npm, "ci", "--include=dev", "--ignore-scripts", "--no-audit", "--no-fund"],
              "la instalación del lock npm", cwd=staging, env=npm_env)
        _step([npm, "run", "contract", "--", "--check"], "la verificación OpenAPI", cwd=staging, env=npm_env)
        _step([npm, "run", "build"], "la compilación del frontend", cwd=staging, env=npm_env)
        if not (staging / "dist/index.html").is_file():
            raise OperationError("La compilación no produjo el frontend esperado.")
        old = frontend.rename(Path(directory) / "previous")
        try:
            staging.rename(frontend)
        except OSError:
            old.rename(frontend)
            raise
    if not (state / "access.json").exists():
        provision(state)
    initialize_db(state, config)
    versions.update(json.loads(_step(
        [python, "-c", "import json, platform, sqlite3; from importlib.metadata import version; "
         "print(json.dumps({'python': platform.python_version(), 'sqlite': sqlite3.sqlite_version, "
         "**{p: version(p) for p in ('sanvic-edge', 'fastapi', 'uvicorn')}}))"],
        "la lectura de versiones Python", capture=True,
    )))
    lock_data = json.loads((frontend / "package-lock.json").read_text())
    versions["vite"] = lock_data["packages"]["node_modules/vite"]["version"]
    write_json(state / "runtime.json", {"node_path": str(Path(node).resolve()), "versions": versions})
    return versions
