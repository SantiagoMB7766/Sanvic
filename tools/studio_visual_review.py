"""One host-bound read-only archive. No catalog, uploads or inference."""

from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
import sqlite3
from time import monotonic

from sanvic.backend.auth import Credential
from tools.visual_delivery import ArchiveProfile, Witness
from tools.visual_review import review_page


@dataclass(frozen=True, slots=True)
class VisualReview:
    """Trusted host supplies one immutable binding and a live, thread-safe gate.

    The gate must cover this exact copy, witness, recipient and operation.
    Expiry is a monotonic deadline. A new grant requires a new host binding.
    """

    database: Path
    profile: ArchiveProfile
    witness: Witness
    reviewer: str
    expires: float
    permitted: Callable[[], bool]

    def __post_init__(self):
        if (not self.database.is_absolute() or type(self.reviewer) is not str or not self.reviewer
                or type(self.expires) not in (int, float) or not isfinite(self.expires)
                or not callable(self.permitted)):
            raise ValueError("Invalid visual review binding")

    def allows(self, user: Credential) -> bool:
        try:
            return (user.role == "reviewer" and user.principal == self.reviewer
                    and monotonic() < self.expires and self.permitted() is True
                    and monotonic() < self.expires)
        except Exception:
            return False

    def page(self, start: int, allowed: Callable[[], bool]) -> dict:
        if not allowed():
            raise PermissionError
        with closing(sqlite3.connect(self.database.as_uri() + "?mode=ro", uri=True, timeout=.2)) as db:
            db.execute("PRAGMA query_only=ON")
            return review_page(db, self.profile, self.witness, start=start, count=32, permitted=allowed)
