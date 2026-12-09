import random
import runpy
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "docs/experiments/044-queue-model.py"
MODULE = runpy.run_path(str(SCRIPT))
simulate = MODULE["simulate"]
POLICIES = MODULE["POLICIES"]


def tick_oracle(arrivals, horizon, policy, freshness):
    """Independent integer-clock oracle; intentionally inefficient and test-only."""
    rows = [{"arrival": t, "service": d, "status": "offered"} for t, d in arrivals]
    offered = {t: i for i, (t, _) in enumerate(arrivals)}
    queue = []
    worker = None
    latest = None
    peak = known = fresh = area2 = 0
    for t in range(horizon + 1):
        if worker is not None and rows[worker]["finish"] == t:
            rows[worker]["status"] = "completed"
            latest = rows[worker]["arrival"]
            worker = None
        if worker is None and queue:
            worker = queue.pop(0)
            rows[worker].update(start=t, finish=t + rows[worker]["service"], status="in_flight")
        if t in offered:
            i = offered[t]
            if worker is None:
                worker = i
                rows[i].update(start=t, finish=t + rows[i]["service"], status="in_flight")
            elif policy == "no_pending" or (queue and policy == "keep_first"):
                rows[i]["status"] = "rejected"
            else:
                if queue:
                    rows[queue.pop(0)]["status"] = "replaced"
                queue.append(i)
                rows[i]["status"] = "pending"
        peak = max(peak, int(worker is not None) + len(queue))
        if t < horizon and latest is not None:
            known += 1
            age = t - latest
            fresh += age < freshness
            area2 += 2 * age + 1
    return rows, peak, known, fresh, area2


@pytest.mark.parametrize("policy", POLICIES)
def test_oracle_and_conservation(policy):
    rng = random.Random(44)
    for _ in range(300):
        horizon = rng.randint(1, 80)
        arrivals = [(t, rng.randint(1, 30)) for t in range(horizon) if rng.random() < 0.3]
        freshness = rng.randint(0, 30)
        result = simulate(arrivals, horizon, policy, freshness)
        expected = tick_oracle(arrivals, horizon, policy, freshness)
        assert (result["records"], result["peak_resident_jobs"], result["known_ms"],
                result["fresh_ms"], result["age_integral_twice_ms2"]) == expected
        assert sum(result["counts"].values()) == len(arrivals)
        assert result["unknown_ms"] + result["fresh_ms"] + result["stale_ms"] == horizon
        assert result["peak_resident_jobs"] <= (1 if policy == "no_pending" else 2)


def test_tie_promotion_and_horizon_censoring():
    result = simulate([(0, 4), (1, 4), (4, 10)], 8, "keep_latest", 5)
    assert [row["status"] for row in result["records"]] == ["completed", "completed", "in_flight"]
    assert result["records"][1]["start"] == 4
    assert result["records"][2]["start"] == 8
    assert result["known_ms"] == 4
    assert result["fresh_ms"] == 1
    assert result["age_integral_twice_ms2"] == 48


def test_no_observations_and_replacement():
    assert simulate([], 10, "keep_latest", 0)["mean_age_when_known_ms"] is None
    result = simulate([(0, 10), (1, 1), (2, 1)], 3, "keep_latest", 10)
    assert [r["status"] for r in result["records"]] == ["in_flight", "replaced", "pending"]
    assert result["unknown_ms"] == 3


@pytest.mark.parametrize("arrivals,horizon,policy,freshness", [
    ([], 0, "keep_latest", 1), ([], True, "keep_latest", 1),
    ([], 10, "invalid", 1), ([], 10, "keep_latest", -1),
    ([], 10, "keep_latest", True), ([(0, 0)], 10, "keep_latest", 1),
    ([(0, 1), (0, 2)], 10, "keep_latest", 1), ([(10, 1)], 10, "keep_latest", 1),
    ([(False, 1)], 10, "keep_latest", 1), ([(0, True)], 10, "keep_latest", 1),
    ([(-1, 1)], 10, "keep_latest", 1),
])
def test_invalid(arrivals, horizon, policy, freshness):
    with pytest.raises(ValueError):
        simulate(arrivals, horizon, policy, freshness)


def test_constant_service_latest_dominates_first_in_age_not_throughput():
    rng = random.Random(440)
    for _ in range(300):
        horizon = rng.randint(1, 80)
        duration = rng.randint(1, 30)
        arrivals = [(t, duration) for t in range(horizon) if rng.random() < 0.3]
        freshness = rng.randint(0, 30)
        first = simulate(arrivals, horizon, "keep_first", freshness)
        latest = simulate(arrivals, horizon, "keep_latest", freshness)
        assert latest["counts"]["completed"] == first["counts"]["completed"]
        assert latest["known_ms"] == first["known_ms"]
        assert latest["age_integral_twice_ms2"] <= first["age_integral_twice_ms2"]
        assert latest["fresh_ms"] >= first["fresh_ms"]
