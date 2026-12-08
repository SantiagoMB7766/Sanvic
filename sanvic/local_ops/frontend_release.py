"""Local selection of frontend assets, independent of the installed runtime."""

from pathlib import Path
import re

from .config import OperationError, read_json

FILE = "update-history.json"
RELEASES = "frontend-releases"
DIGEST = re.compile(r"[a-f0-9]{64}")
VERSION = re.compile(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}(?:[a-z]{1,3}[0-9]{1,6})?")


def selection(state: Path) -> dict:
    try:
        value = read_json(state / FILE)
    except FileNotFoundError:
        return {"format": 1, "active": None, "previous": None, "pending": None, "entries": []}
    if (not isinstance(value, dict) or type(value.get("format")) is not int or value["format"] != 1
            or not isinstance(value.get("entries"), list)
            or not {"active", "previous", "pending"} <= value.keys()):
        raise OperationError("Selección de versión inválida.")
    for key in ("active", "previous"):
        entry = value[key]
        if entry is not None and (not isinstance(entry, dict)
                                  or not isinstance(entry.get("sha256"), str)
                                  or not DIGEST.fullmatch(entry["sha256"])
                                  or not isinstance(entry.get("version"), str)
                                  or not VERSION.fullmatch(entry["version"])):
            raise OperationError("Referencia de versión inválida.")
    return value


def active_dist(state: Path) -> Path | None:
    active = selection(state)["active"]
    if active is None:
        return None
    directory = state / RELEASES / active["sha256"]
    if directory.parent.is_symlink() or directory.is_symlink() or not (directory / "index.html").is_file():
        raise OperationError("Falta el frontend seleccionado.")
    return directory
