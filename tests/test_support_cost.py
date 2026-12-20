from contextlib import contextmanager
from dataclasses import replace
from multiprocessing import active_children
from time import sleep

import pytest

from test_support_provenance import plan
from tools.support_cost import Budget, measure


@contextmanager
def empty(run):
    yield lambda stages: stages["decode"].run(lambda: None)


@contextmanager
def blocked(run):
    yield lambda stages: sleep(30)


def test_resource_gate_shutdown_and_no_stale_report(tmp_path):
    run, _ = plan()
    budget = Budget(15, 5, 2**30, 1, 25, 10000, 1)

    def call(factory, limits=budget, permission=True):
        return measure(run, approved_seal=run.seal, permitted=lambda: permission,
                       factory=factory, budget=limits, work=tmp_path)

    with pytest.raises(PermissionError):
        call(empty, permission=False)
    with pytest.raises(OSError):
        call(empty, replace(budget, free_bytes=2**62))
    result = call(empty)
    assert result["stages"]["decode"]["calls"] == 1
    assert result["stages"]["extraction"] is None
    assert result["stages"]["frame"]["wall_ns"]["p95"] is None
    before = set(active_children())
    with pytest.raises(TimeoutError):
        call(blocked, replace(budget, stall_ms=400))
    assert set(active_children()) <= before


def test_fast_worker_on_coarse_system_clock(monkeypatch):
    from unittest.mock import Mock
    from tools import support_cost

    run, _ = plan()
    pipe = Mock()
    monkeypatch.setattr(support_cost, "monotonic_ns", lambda: 10**9)
    support_cost._measure(pipe, run, empty, Budget(15, 5, 2**30, 1, 25, 10000, 1))
    state, report = pipe.send.call_args.args[0]
    assert state == "complete"
    assert report["wall_ns"] > 0 and report["fps_including_load_close"] > 0
