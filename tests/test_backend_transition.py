from pathlib import Path
import sys

import pytest

pytest.importorskip("fastapi")

from tools.backend_transition import exercise


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX backend handoff uses pass_fds")
def test_real_backend_transition_preserves_writes_and_fails_closed():
    python = Path(sys.executable)
    result = exercise(python, python)
    assert result["admitted_write_drained"] and result["new_admission_rejected"]
    assert result["drain_timeout"] == "failed_closed"
    assert result["recovered_failures"] == 3
    assert (result["rollback_events"], result["rollback_reviews"]) == (2, 1)
    assert result["incompatible_schema"] == "rejected_before_start"
    assert result["persistent_activation"] is False
