import json
from pathlib import Path
import subprocess
import sys

import pytest

pytest.importorskip("fastapi")


def test_backend_compatibility_control_with_installed_runtime():
    script = Path(__file__).resolve().parents[1] / "tools/backend_compatibility.py"
    result = subprocess.run(
        [sys.executable, str(script), "--previous-python", sys.executable, "--candidate-python", sys.executable],
        capture_output=True, check=True, timeout=60, text=True,
    )
    report = json.loads(result.stdout)
    assert report["result"] == "compatible_in_synthetic_profile"
    assert report["backend_activation_approved"] is False
    assert report["events_and_reviews_before_retention"] == 2
    assert report["events_and_reviews_after_retention"] == 1
    assert report["unknown_schema_and_application"] == "rejected_by_both"
