"""Local deployment settings and resource budgets."""

from dataclasses import dataclass
from pathlib import Path
import re


@dataclass(frozen=True, slots=True)
class Settings:
    db_path: Path
    credentials_path: Path
    max_events: int = 10_000
    max_db_mib: int = 32
    retention_seconds: int = 7 * 86_400
    sweep_seconds: int = 60
    synthetic_maintenance: bool = False
    action_contexts: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        ranges = (
            (self.max_events, 1, 100_000),
            (self.max_db_mib, 1, 1024),
            (self.retention_seconds, 1, 365 * 86_400),
            (self.sweep_seconds, 1, 3600),
        )
        if any(type(value) is not int or not low <= value <= high for value, low, high in ranges):
            raise ValueError("Invalid backend resource settings")

        if self.action_contexts and (
            self.synthetic_maintenance
            or any(not re.fullmatch(r"[a-f0-9]{32}", value)
                   for binding in self.action_contexts for value in binding)
            or len(dict(self.action_contexts)) != len(self.action_contexts)
        ):
            raise ValueError("Invalid local action context bindings")
