"""One host-bound read-only archive. No catalog, uploads or inference."""

from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
import sqlite3
from time import monotonic

from sanvic.backend.auth import Credential
from sanvic.detector_lifecycle import Authority, State
from tools.contact_review import ContactReview
from tools.partial_review import PartialReview
from tools.visual_delivery import ArchiveProfile, Witness
from tools.visual_audit import ReviewAudit
from tools.visual_review import _project, review_page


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
    contact: ContactReview | None = None
    partial: PartialReview | None = None

    authority: Authority | None = None
    grant: State | None = None
    audit: ReviewAudit | None = None

    def __post_init__(self):
        if self.audit is not None and (type(self.audit) is not ReviewAudit or self.authority is None
                                       or self.audit.path in (self.database, self.authority.witness)):
            raise ValueError("Invalid audit binding")
        if self.authority is not None or self.grant is not None:
            if (type(self.authority) is not Authority or type(self.grant) is not State
                    or self.database != self.authority.journal):
                raise ValueError("Invalid journal binding")
        if (not self.database.is_absolute() or type(self.reviewer) is not str or not self.reviewer
                or type(self.expires) not in (int, float) or not isfinite(self.expires)
                or not callable(self.permitted)
                or (self.contact is not None and (type(self.contact) is not ContactReview
                    or self.contact.report.session_id != self.profile.clip))
                or (self.partial is not None and (type(self.partial) is not PartialReview
                    or self.partial.archive is not self.profile))):
            raise ValueError("Invalid visual review binding")

    def allows(self, user: Credential) -> bool:
        try:
            return (user.role == "reviewer" and user.principal == self.reviewer
                    and monotonic() < self.expires and self.permitted() is True
                    and (self.authority is None or self.authority.review_active(self.grant))
                    and (self.audit is None or self.audit.permitted() is True)
                    and (self.contact is None or self.contact.allows(self.witness, self.reviewer))
                    and (self.partial is None or self.partial.allows(self.witness, self.reviewer))
                    and monotonic() < self.expires)
        except Exception:
            return False

    def page(self, start: int, allowed: Callable[[], bool]) -> dict:
        if allowed() is not True:
            raise PermissionError
        if self.authority is None:
            with closing(sqlite3.connect(self.database.as_uri() + "?mode=ro", uri=True, timeout=.2)) as db:
                db.execute("PRAGMA query_only=ON")
                page = review_page(db, self.profile, self.witness, start=start, count=32, permitted=allowed)
        else:
            if type(start) is not int or not 0 <= start < 4096 or type(self.witness) is not Witness:
                raise ValueError("Invalid journal page")
            payload = self.authority.review_delivery(self.grant, self.witness.attempt, permitted=allowed)
            page = _project(payload, self.profile, self.witness, start, 32, allowed, grant=self.grant)
        if self.contact is not None:
            if not self.contact.allows(self.witness, self.reviewer) or allowed() is not True:
                raise PermissionError
            self.contact.annotate(page)
            if not self.contact.allows(self.witness, self.reviewer) or allowed() is not True:
                raise PermissionError
        if self.partial is not None:
            if not self.partial.allows(self.witness, self.reviewer) or allowed() is not True:
                raise PermissionError
            self.partial.annotate(page)
            if not self.partial.allows(self.witness, self.reviewer) or allowed() is not True:
                raise PermissionError
        if self.authority is not None and not self.authority.review_active(self.grant):
            raise PermissionError
        if self.audit is not None:
            self.audit.annotate(self, page, allowed)
        return page
