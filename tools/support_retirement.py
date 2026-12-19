"""Isolated R3 exercise for one disposable Studio Jobs host per frozen candidate.

Not registered with Studio or its API. Calls must share the host's ASGI loop.
The host directory is dedicated to this candidate across restarts. On restart
the custodian must recheck withdrawal before constructing a new host.
"""

import asyncio
from collections.abc import Callable
from contextlib import asynccontextmanager

from tools import studio_jobs
from tools.support_provenance import digest


class CandidateHost(studio_jobs.Jobs):
    """A closed gate denies every operation, including cache reads and resume."""

    def __init__(self, *args, approved_model: str, approved_recipe: str,
                 resource_check: Callable[[str, str], bool], **kwargs):
        super().__init__(*args, **kwargs)
        if not digest(approved_model) or self.model != approved_model or not digest(approved_recipe):
            raise ValueError("Unapproved candidate")
        self._approved = approved_model
        self._recipe = approved_recipe
        self._resources = resource_check
        self.reason: str | None = None
        self.affected: frozenset[str] = frozenset()
        self._drain: asyncio.Task | None = None

    @asynccontextmanager
    async def lifespan(self):
        async with super().lifespan():
            # start returns before the child reports its actual recipe. Guard the
            # parent's INSERT itself, before Jobs creates a permit or replies.
            # TEMP keeps the gate local to this host and out of the child DB.
            def admissible(recipe):
                return (self.reason is None and self.model == self._approved
                        and recipe == self._recipe and self._available())

            self.db.create_function("candidate_admissible", 1, admissible)
            self.db.execute("""
                CREATE TEMP TRIGGER check_candidate BEFORE INSERT ON main.jobs
                WHEN candidate_admissible(NEW.recipe) IS NOT 1
                BEGIN SELECT RAISE(ABORT, 'Unapproved candidate grant'); END
            """)
            try:
                yield
            finally:
                # The IPC loop can initiate a drain without an awaiting caller.
                # Keep the journal and directory lease alive until it completes.
                if self._drain is not None:
                    await self._finish_retirement()

    async def _finish_retirement(self) -> None:
        # wait() never forwards cancellation to the child. Keep ownership
        # through repeated caller cancellation and retrieve the actual result.
        cancelled = None
        while True:
            task = self._drain
            while not task.done():
                try:
                    await asyncio.wait({task})
                except asyncio.CancelledError as exc:
                    cancelled = cancelled or exc
            if self._drain is task:
                break
            # A concurrent custodian retried a failed drain before we resumed.
            if not task.cancelled():
                task.exception()
        try:
            task.result()
        except Exception as error:
            if cancelled is not None:
                raise cancelled from error
            raise
        if cancelled is not None:
            raise cancelled

    def _available(self) -> bool:
        try:
            return self._resources(self._approved, self._recipe) is True
        except (OSError, ValueError, MemoryError):
            return False

    def _check_journal(self) -> None:
        # A mistaken directory reuse must not expose OR purge another version.
        if self.db is None or self.db.execute(
            "SELECT 1 FROM jobs WHERE NOT withdrawn AND recipe IS NOT ? LIMIT 1", (self._recipe,)
        ).fetchone():
            raise PermissionError("Incompatible candidate journal")

    async def _check_candidate(self) -> None:
        self._check_journal()
        # Consult the custodian even for the first cached read after restart.
        if not self._available():
            await self.retire("resources_unavailable")
            raise PermissionError("Candidate resources unavailable")

    async def command(self, data, owner, token, valid):
        def authorized():
            return self.reason is None and self.model == self._approved and valid()

        if not authorized():
            raise PermissionError("Candidate or session unavailable")
        await self._check_candidate()
        result = await super().command(data, owner, token, authorized)
        if not authorized():
            raise PermissionError("Candidate or session unavailable")
        await self._check_candidate()
        return result

    async def _drive(self, a, proc, valid, revision, created, nonce):
        def permitted():
            if not valid():
                return False
            # The INSERT trigger checks the initial grant. Once a key exists
            # (including resume), recheck before each reply to the child.
            if a.key is None or self._available():
                return True
            # Do not await here: the drain itself must reap this supervisor.
            self._begin_retirement("resources_unavailable")
            return False

        await super()._drive(a, proc, permitted, revision, created, nonce)

    async def retire(self, reason: str) -> None:
        """Custodian only. Deny publication before yielding, then reap and purge.

        Cancellation of the caller never reopens the gate. A failed drain can
        be retried; success means the positive permits and DB evidence are gone.
        """
        await asyncio.shield(self._begin_retirement(reason))

    def _begin_retirement(self, reason: str) -> asyncio.Task:
        if reason not in ("model_retired", "version_replaced", "resources_unavailable"):
            raise ValueError("Not a candidate-level reason")
        if self.db is None:
            raise RuntimeError("Host is not running")
        # The custodian can retire directly, without a prior command. Check
        # ownership before changing state; resource loss must still allow drain.
        self._check_journal()
        if self._drain is None or (self._drain.done() and
                                   (self._drain.cancelled() or self._drain.exception())):
            self.reason = self.reason or reason
            if self.active:
                self.active.cancelled = True
            if self.playing:
                self.playing[1].set()
            self._drain = asyncio.create_task(self._retire_all())
        return self._drain

    async def _retire_all(self) -> None:
        jobs = self.db.execute("SELECT id,owner FROM jobs WHERE NOT withdrawn").fetchall()
        self.affected |= frozenset(key for key, _ in jobs)
        self.revoking.update(jobs)
        for key, _ in jobs:
            studio_jobs.permit_path(self.directory, key).unlink(missing_ok=True)
        studio_jobs.sync_directory(self.directory)
        # Never contend for a SQLite writer while a child awaits an IPC permit.
        if self.active:
            await self.active.task
        if self.playing:
            await asyncio.gather(self.playing[2], return_exceptions=True)
        for target in jobs:
            self._withdraw(target)
        studio_jobs.purge(self.db, self.directory)
        if self.db.execute("SELECT 1 FROM jobs WHERE NOT withdrawn").fetchone():
            raise RuntimeError("Pending withdrawal")
