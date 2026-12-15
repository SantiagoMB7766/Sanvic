"""Prepare independent offline review sheets without embedding any media."""

import json
from pathlib import Path
import re
from time import time


def sheet(task: str, digest: str, classes: list[str], reviewer: str, expires: int,
          *, authorized: bool = False) -> str:
    """Trusted custodian supplies a single authorized, metadata-free JPEG digest."""
    if (authorized is not True or reviewer not in ("A", "B") or
            not re.fullmatch(r"Y16-\d{3}", task) or not re.fullmatch("[0-9a-f]{64}", digest)
            or type(expires) is not int or not time() < expires <= time()+3600
            or len(set(classes)) != 14 or len(classes) != 14
            or not all(re.fullmatch(r"[\w -]{1,48}", c) for c in classes)):
        raise PermissionError
    data = dict(task=task, digest=digest, classes=classes, reviewer=reviewer, expires=expires)
    return Path(__file__).with_suffix(".html").read_text().replace("__CONFIG__", json.dumps(data))


def discrepancies(a: dict, b: dict) -> list[str]:
    """Custodian only, after both submissions; exact disagreement is not a verdict."""
    if (a["reviewer"], b["reviewer"]) != ("A", "B") or any(
            a[k] != b[k] for k in ("task", "digest", "classes")):
        raise ValueError("Unpaired sheets")
    return [k for k in ("decision", "boxes", "note") if a[k] != b[k]]
