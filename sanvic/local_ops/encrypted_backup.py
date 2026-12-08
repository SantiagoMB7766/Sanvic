"""Opt-in age v1 backups and isolated restores for synthetic instances."""

import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import select
import shutil
import sqlite3
import stat
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory, TemporaryFile
import time
from typing import BinaryIO
from uuid import uuid4

from . import backup
from .config import Config, OperationError, check_private_file, database_path, load_config, lock, private_directory

_NAME = re.compile(r"backup-(\d{8}T\d{6}Z)-[a-f0-9]{12}\.sqlite3\.age")
_STAGE = re.compile(r"stage-[a-z0-9_]{8}")
_STAGE_MARKER = "sanvic-age-v1.stage"
_RECIPIENT = re.compile(r"age1[023456789acdefghjklmnpqrstuvwxyz]{58}")
_IDENTITY = re.compile(rb"AGE-SECRET-KEY-1[023456789ACDEFGHJKLMNPQRSTUVWXYZ]{58}")
_HASH = re.compile(r"[a-f0-9]{64}")
_CHUNK = 1024**2


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise OperationError(message)


def _tool(path: Path, expected: str) -> Path:
    _require(path.is_absolute() and not path.is_symlink() and path.is_file(), "Indica el binario age aprobado.")
    info = path.stat()
    _require(info.st_size <= 64 * _CHUNK and not info.st_mode & 0o022 and os.access(path, os.X_OK)
             and info.st_uid in (0, os.getuid()) and _HASH.fullmatch(expected) is not None
             and backup._digest(path) == expected, "No coincide el binario age aprobado.")
    return path


def _age(binary: Path, arguments: list[str], source: BinaryIO, output: BinaryIO, *,
         limit: int, private_identity: Path | None = None) -> None:
    with ExitStack() as stack:
        pass_fds: tuple[int, ...] = ()
        if private_identity is not None:
            fd = os.open(private_identity, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            identity = stack.enter_context(os.fdopen(fd, "rb"))
            info = os.fstat(fd)
            _require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                     and not info.st_mode & 0o077 and info.st_nlink == 1 and info.st_size <= 8192,
                     "La identidad debe ser un archivo privado propio y externo.")
            keys = [line for line in identity.read(8193).splitlines() if line and not line.startswith(b"#")]
            _require(len(keys) == 1 and _IDENTITY.fullmatch(keys[0]) is not None, "Se requiere una identidad X25519.")
            identity.seek(0)
            arguments = [*arguments, "-i", f"/dev/fd/{fd}"]
            pass_fds = (fd,)
        source.seek(0)
        child = stack.enter_context(subprocess.Popen(
            [str(binary), *arguments], stdin=source, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            pass_fds=pass_fds, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
        ))
        pipe = child.stdout
        if pipe is None:
            raise OperationError("No se pudo iniciar age.")
        deadline = time.monotonic() + 120
        try:
            while select.select([pipe], [], [], max(0, deadline - time.monotonic()))[0]:
                data = os.read(pipe.fileno(), min(limit + 1, _CHUNK))
                if not data:
                    _require(child.wait(timeout=2) == 0, "age rechazó la operación o la autenticación.")
                    return
                limit -= len(data)
                _require(limit >= 0 and time.monotonic() < deadline, "age excedió el presupuesto de staging.")
                output.write(data)
            raise OperationError("age excedió el tiempo de operación.")
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()


def _cipher_dir(state: Path) -> Path:
    return private_directory(state / "encrypted-backups")


def _clean_staging(directory: Path) -> None:
    for path in directory.iterdir():
        if not _STAGE.fullmatch(path.name):
            continue
        info = path.lstat()
        marker = path / _STAGE_MARKER
        if stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077:
            if marker.exists() and not marker.is_symlink() and marker.is_file() and marker.stat().st_size == 0:
                shutil.rmtree(path)


def inventory(directory: Path, config: Config) -> list[dict]:
    records = []
    now = time.time()
    for path in sorted(directory.iterdir()):
        info = path.lstat()
        match = _NAME.fullmatch(path.name)
        if not match or not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
            records.append({"status": "invalid_entry", "bytes": info.st_size})
            continue
        try:
            stamp = datetime.strptime(match[1], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        except ValueError:
            records.append({"status": "invalid_entry", "bytes": info.st_size})
            continue
        records.append({"name": path.name, "bytes": info.st_size, "status": "unverified",
                        "retention_due": now - stamp.timestamp() >= config.backup_max_age_days * 86400})
    return records


def _pack(source: Path, archive: BinaryIO, recipients: list[str], created: datetime) -> None:
    metadata = {
        "kind": "sanvic-backup-encrypted", "format": 1, "created_at_utc": created.isoformat(),
        "size_bytes": source.stat().st_size, "sha256": backup._digest(source), **backup._inspect(source),
        "recipient_sha256": [sha256(recipient.encode()).hexdigest() for recipient in recipients],
    }
    data = json.dumps(metadata, sort_keys=True).encode()
    with tarfile.open(fileobj=archive, mode="w", format=tarfile.USTAR_FORMAT) as tar, source.open("rb") as database:
        for name, size, stream in (("manifest.json", len(data), io.BytesIO(data)),
                                   ("snapshot.sqlite3", metadata["size_bytes"], database)):
            member = tarfile.TarInfo(name)
            member.size, member.mode = size, 0o600
            tar.addfile(member, stream)


def _unpack(stream: BinaryIO, snapshot: Path, limit: int) -> dict:
    stream.seek(0)
    with ExitStack() as stack:
        header = tarfile.TarInfo.frombuf(stream.read(512), "ascii", "strict")
        _require(header.name == "manifest.json" and header.type == tarfile.REGTYPE and 0 < header.size <= 8192,
                 "Manifiesto cifrado inválido.")
        metadata = json.loads(stream.read(header.size))
        _require(isinstance(metadata, dict), "Manifiesto cifrado inválido.")
        fingerprints = metadata.get("recipient_sha256")
        _require(isinstance(fingerprints, list) and len(fingerprints) == 2
                 and all(isinstance(item, str) and _HASH.fullmatch(item) for item in fingerprints)
                 and fingerprints[0] != fingerprints[1], "Destinatarios del manifiesto inválidos.")
        created = datetime.fromisoformat(metadata["created_at_utc"])
        _require(created.utcoffset() == timezone.utc.utcoffset(None), "Fecha del manifiesto inválida.")
        stream.read(-header.size % 512)
        header = tarfile.TarInfo.frombuf(stream.read(512), "ascii", "strict")
        _require(header.name == "snapshot.sqlite3" and header.type == tarfile.REGTYPE and 0 < header.size <= limit
                 and metadata["kind"] == "sanvic-backup-encrypted" and type(metadata["format"]) is int
                 and metadata["format"] == 1 and metadata["size_bytes"] == header.size, "Formato interno inválido.")
        remaining = header.size
        target = stack.enter_context(os.fdopen(os.open(snapshot, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"))
        while remaining:
            data = stream.read(min(_CHUNK, remaining))
            _require(bool(data), "Instantánea truncada.")
            target.write(data)
            remaining -= len(data)
        tail = stream.read(tarfile.RECORDSIZE + 1)
        _require((-header.size % 512) + 1024 <= len(tail) <= tarfile.RECORDSIZE and not any(tail)
                 and len(tail) % 512 == (-header.size % 512), "Terminación de archivo inválida.")
    _require(backup._digest(snapshot) == metadata["sha256"], "Hash interno de SQLite incorrecto.")
    inspected = backup._inspect(snapshot)
    for name in ("application_id", "schema_version", "events", "reviews", "oldest_event_ns", "newest_event_ns"):
        _require(inspected[name] == metadata[name], "Manifiesto SQLite incoherente.")
    return {**inspected, "sha256": metadata["sha256"], "size_bytes": header.size, "created_at_utc": created}


def _run(args: argparse.Namespace, state: Path, config: Config) -> dict:
    directory = _cipher_dir(state)
    _clean_staging(directory)
    if args.action == "list":
        return {"encrypted": inventory(directory, config), "plaintext": len(backup.list_backups(state))}
    binary = _tool(args.age, args.age_sha256)
    limit = config.backup_max_mib * _CHUNK
    _require(shutil.disk_usage(directory).free >= 3 * limit, "Espacio insuficiente para staging privado.")
    with TemporaryDirectory(prefix="stage-", dir=directory) as work:
        staging = Path(work)
        (staging / _STAGE_MARKER).touch(mode=0o600, exist_ok=False)
        snapshot = staging / "snapshot.sqlite3"
        if args.action in ("create", "migrate"):
            recipients = args.recipient
            _require(len(set(recipients)) == 2 and all(_RECIPIENT.fullmatch(item) for item in recipients),
                     "Se requieren dos destinatarios X25519 distintos.")
            paths = [path for path in directory.iterdir() if path != staging]
            clear = backup._backup_directory(state, create=False)
            if clear.exists():
                paths.extend(clear.iterdir())
            _require(sum(path.name.endswith((".sqlite3.age", ".sqlite3")) for path in paths) < config.backup_keep,
                     "Inventario lleno; revisar retención manualmente.")
            budget = limit - sum(path.lstat().st_size for path in paths)
            _require(budget > 0, "Cuota agotada; se conservan todas las copias anteriores.")
            created = datetime.now(timezone.utc)
            if args.action == "create":
                source = database_path(state, config)
                _require(source.stat().st_size <= budget, "SQLite excede el presupuesto de copia.")
                backup.snapshot(source, snapshot, max_bytes=budget)
            else:
                verified = backup.verify(state, args.name)
                created = datetime.fromtimestamp(verified["created_at_unix"], timezone.utc)
                _require(verified["size_bytes"] <= budget, "La copia clara excede el presupuesto.")
                shutil.copyfile(clear / backup._valid_name(args.name), snapshot)
                _require(backup._digest(snapshot) == verified["sha256"], "La copia clara cambió durante la migración.")
            _require(snapshot.stat().st_size <= budget, "La instantánea excede el presupuesto.")
            temporary = staging / "ciphertext"
            with TemporaryFile(dir=staging) as archive, temporary.open("xb") as encrypted:
                _pack(snapshot, archive, recipients, created)
                _age(binary, ["-r", recipients[0], "-r", recipients[1]], archive, encrypted, limit=budget)
            name = f"backup-{created:%Y%m%dT%H%M%SZ}-{uuid4().hex[:12]}.sqlite3.age"
            backup._fsync(temporary)
            os.link(temporary, directory / name)
            backup._fsync(directory)
            return {"name": name, "bytes": temporary.stat().st_size, "cipher": "age-v1"}

        matched_name = _NAME.fullmatch(args.name)
        if matched_name is None:
            raise OperationError("Nombre de copia cifrada inválido.")
        ciphertext = directory / args.name
        check_private_file(ciphertext)
        _require(ciphertext.stat().st_size <= limit, "Copia fuera del presupuesto.")
        identity = args.identity.expanduser().absolute()
        _require(not identity.resolve().is_relative_to(state), "La identidad debe estar fuera de la instancia.")
        with ciphertext.open("rb") as encrypted, TemporaryFile(dir=staging) as archive:
            _age(binary, ["-d"], encrypted, archive, limit=limit + tarfile.RECORDSIZE * 2, private_identity=identity)
            metadata = _unpack(archive, snapshot, limit)
        _require(f'{metadata["created_at_utc"]:%Y%m%dT%H%M%SZ}' == matched_name[1],
                 "La fecha de la copia no coincide con el manifiesto autenticado.")
        if args.action == "restore":
            result = backup.publish_restore(state, config, snapshot, metadata, target=args.to, replace=False)
            return {key: result[key] for key in ("restored_events", "restored_reviews", "purged_events")}
        return {"valid": True, "cipher": "age-v1", "sqlite": "ok"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", required=True, type=Path)
    parser.add_argument("--age", type=Path)
    parser.add_argument("--age-sha256")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("list")
    for action in ("create", "migrate", "verify", "restore"):
        command = actions.add_parser(action)
        if action != "create":
            command.add_argument("name")
        if action in ("create", "migrate"):
            command.add_argument("--recipient", nargs=2, required=True)
        else:
            command.add_argument("--identity", type=Path, required=True)
        if action == "restore":
            command.add_argument("--to", type=Path, required=True)
    args = parser.parse_args(argv)
    os.umask(0o077)
    try:
        path = args.state_dir.expanduser()
        _require(path.is_dir(), "Usa una instancia sintética existente.")
        state = private_directory(path)
        config = load_config(state)
        if args.action != "list":
            _require(args.age is not None and args.age_sha256 is not None, "Se necesita un binario age verificado.")
        with ExitStack() as stack:
            for name in ("control.lock", "services.lock", "backups.lock"):
                if name != "services.lock" or args.action == "restore":
                    _require(stack.enter_context(lock(state / name)) is not None,
                             "Instancia ocupada; para restaurar, detén los servicios.")
            if args.action == "restore":
                destination = args.to.expanduser().absolute()
                _require(not destination.resolve().is_relative_to(state), "Restaura a un destino aislado nuevo.")
            result = _run(args, state, config)
        print(json.dumps(result, sort_keys=True))
    except OperationError as error:
        print(error, file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError, KeyError, tarfile.TarError, sqlite3.Error, subprocess.SubprocessError):
        print("No se completó la operación cifrada; no se muestran datos de entrada.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
