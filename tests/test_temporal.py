import math
from decimal import Decimal

import pytest

from sanvic import temporal
from sanvic.temporal import (
    CoverageReport,
    Gap,
    Interval,
    ObservationRef,
    SessionClock,
    SessionTimeline,
    TemporalError,
)


def _clock(
    *,
    source_id: str = "camera-01",
    session_id: str = "session-01",
    time_basis: str = "capture_monotonic",
    time_quality: str = "reported",
    resolution_ns: int = 1_000_000,
) -> SessionClock:
    return SessionClock(
        source_id, session_id, time_basis, time_quality, resolution_ns  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0.0, 0),
        (5e-10, 1),
        (1.5e-9, 1),
        (1 / 1024, 976562),
        (3 / 1024, 2929688),
        (9007199.254740993, 9007199254740993),
    ],
)
def test_approved_conversion_vectors_on_stored_binary_value(seconds, expected):
    assert temporal.ns_from_seconds(seconds) == expected
    numerator, denominator = seconds.as_integer_ratio()
    assert temporal.ns_from_fraction(numerator, denominator) == expected


def test_integer_seconds_and_overflow_boundaries():
    assert temporal.ns_from_seconds(0) == 0
    assert temporal.ns_from_seconds(2) == 2_000_000_000
    assert temporal.ns_from_seconds(temporal.MAX_NS // temporal.NS_PER_SECOND) == (
        (temporal.MAX_NS // temporal.NS_PER_SECOND) * temporal.NS_PER_SECOND
    )
    with pytest.raises(TemporalError, match="^invalid_timestamp$"):
        temporal.ns_from_seconds(temporal.MAX_NS // temporal.NS_PER_SECOND + 1)


@pytest.mark.parametrize(
    "value",
    [True, False, "1", Decimal("1"), Decimal("0.5"), -1, -0.5, math.nan, math.inf, -math.inf],
)
def test_non_canonical_or_non_finite_seconds_are_rejected(value):
    with pytest.raises(TemporalError, match="^invalid_timestamp$"):
        temporal.ns_from_seconds(value)


def test_fraction_rejects_negative_or_zero_denominator():
    for numerator, denominator in [(-1, 2), (1, 0), (1, -2), (True, 2), (1, 2.0)]:
        with pytest.raises(TemporalError, match="^invalid_timestamp$"):
            temporal.ns_from_fraction(numerator, denominator)


def test_decimal_boundary_is_canonical_and_exact_above_js_safe_integer():
    assert temporal.to_decimal_string(9007199254740993) == "9007199254740993"
    assert temporal.from_decimal_string("9007199254740993") == 9007199254740993
    assert temporal.from_decimal_string(str(temporal.MAX_NS)) == temporal.MAX_NS
    for invalid in ("", "00", "01", "+1", "-1", "1.0", " 1", "1 ", "١", str(2**63)):
        with pytest.raises(TemporalError, match="^invalid_timestamp$"):
            temporal.from_decimal_string(invalid)


def test_profile_version_is_rejected_before_use():
    assert temporal.require_profile_version(1) == 1
    for invalid in (0, 2, True, "1", None):
        with pytest.raises(TemporalError, match="^unsupported_version$"):
            temporal.require_profile_version(invalid)


def test_live_capture_clock_is_relative_to_its_session_origin():
    clock = _clock()
    assert clock.relative_from_monotonic(1_000, 1_000) == 0
    assert clock.relative_from_monotonic(1_000, 1_001) == 1
    with pytest.raises(TemporalError, match="^non_monotonic$"):
        clock.relative_from_monotonic(1_001, 1_000)


def test_video_position_keeps_reported_or_estimated_quality():
    reported = _clock(time_basis="video_position", time_quality="reported", resolution_ns=40_000_000)
    estimated = _clock(time_basis="video_position", time_quality="estimated", resolution_ns=40_000_000)
    assert reported.relative_from_video_position(0) == 0
    assert estimated.relative_from_video_position(40_000_000) == 40_000_000
    assert reported.relative_from_video_position(40_000_000, origin_position_ns=40_000_000) == 0
    with pytest.raises(TemporalError, match="^non_monotonic$"):
        reported.relative_from_video_position(0, origin_position_ns=1)


@pytest.mark.parametrize(
    ("time_basis", "time_quality"),
    [
        ("synthetic", "reported"),
        ("synthetic", "estimated"),
        ("capture_monotonic", "generated"),
        ("video_position", "generated"),
        ("wall_clock", "reported"),
        ("capture_monotonic", "unknown"),
    ],
)
def test_incompatible_origin_or_quality_is_rejected(time_basis, time_quality):
    with pytest.raises(TemporalError, match="^(incompatible_basis|incompatible_quality)$"):
        _clock(time_basis=time_basis, time_quality=time_quality)


@pytest.mark.parametrize("resolution_ns", [0, -1, True, 2**63, 1.5])
def test_effective_resolution_must_be_a_positive_uint63(resolution_ns):
    with pytest.raises(TemporalError, match="^invalid_profile$"):
        _clock(resolution_ns=resolution_ns)


def test_session_ids_are_technical_and_opaque():
    for invalid in ("", " x", "x/y", "sessión", "-start", "x" * 65):
        with pytest.raises(TemporalError, match="^invalid_profile$"):
            _clock(session_id=invalid)


def test_backend_wall_clock_is_separate_and_validated():
    assert temporal.backend_wall_clock_ns(lambda: 123) == 123
    for invalid in (-1, True, 2**63, "1"):
        with pytest.raises(TemporalError, match="^invalid_timestamp$"):
            temporal.backend_wall_clock_ns(lambda value=invalid: value)  # type: ignore[return-value]


def test_stable_order_preserves_legitimate_ties_and_never_invents_ns():
    items = (
        ObservationRef("session-01", 100, 8),
        ObservationRef("session-01", 0, 1),
        ObservationRef("session-01", 100, 7),
    )
    assert temporal.stable_order(items) == (
        ObservationRef("session-01", 0, 1),
        ObservationRef("session-01", 100, 7),
        ObservationRef("session-01", 100, 8),
    )
    assert temporal.stable_order(()) == ()


def test_stable_order_rejects_mixed_sessions_and_duplicate_observations():
    with pytest.raises(TemporalError, match="^session_mixed$"):
        temporal.stable_order(
            (ObservationRef("session-01", 0, 0), ObservationRef("session-02", 0, 0))
        )
    with pytest.raises(TemporalError, match="^duplicate_observation$"):
        temporal.stable_order(
            (ObservationRef("session-01", 0, 0), ObservationRef("session-01", 0, 0))
        )


def test_intervals_are_positive_and_half_open():
    interval = Interval(10, 20)
    assert interval.duration_ns == 10
    for start, end in [(10, 10), (10, 9), (-1, 1), (0, 2**63)]:
        with pytest.raises(TemporalError, match="^invalid_coverage$"):
            Interval(start, end)


def test_event_interval_never_emits_a_collapsed_span():
    assert temporal.event_interval(0, 0) is None
    assert temporal.event_interval(0, 1) == Interval(0, 1)
    with pytest.raises(TemporalError, match="^invalid_coverage$"):
        temporal.event_interval(1, 0)


def test_gaps_are_explicit_and_censored_only_when_open():
    assert Gap(0, 10, "capture_gap", False).duration_ns == 10
    censored = Gap(10, None, "cancelled", True)
    assert censored.duration_ns is None
    invalid = (
        lambda: Gap(0, None, "capture_gap", False),
        lambda: Gap(0, 10, "capture_gap", True),
        lambda: Gap(0, 0, "capture_gap", False),
        lambda: Gap(0, 10, "unknown_reason", False),
        lambda: Gap(0, 10, "capture_gap", "yes"),  # type: ignore[arg-type]
    )
    for build in invalid:
        with pytest.raises(TemporalError, match="^invalid_gap$"):
            build()


def test_only_explicit_event_status_may_emit():
    assert temporal.emits_event("event") is True
    for status in ("observation", "skipped", "gap", "error", "abstain"):
        assert temporal.emits_event(status) is False
    with pytest.raises(TemporalError, match="^invalid_status$"):
        temporal.emits_event("alert")


def test_single_observation_closes_without_fictitious_duration():
    timeline = SessionTimeline(_clock(), max_gap_ns=1_000_000_000)
    timeline.observe(0, 0)
    report = timeline.close("source_closed")
    assert report.intervals == ()
    assert report.covered_ns == 0
    assert report.censored_tail == Gap(0, None, "source_closed", True)


def test_known_coverage_closes_at_last_observation():
    timeline = SessionTimeline(_clock(), max_gap_ns=1_000_000_000)
    timeline.observe(0, 0)
    timeline.observe(40_000_000, 1)
    report = timeline.close("source_closed")
    assert report.intervals == (Interval(0, 40_000_000),)
    assert report.covered_ns == 40_000_000
    assert report.gaps == (Gap(40_000_000, None, "source_closed", True),)


def test_gap_censors_previous_stretch_and_does_not_extend_to_next_observation():
    timeline = SessionTimeline(_clock(), max_gap_ns=1_000_000_000)
    timeline.observe(0, 0)
    timeline.observe(40_000_000, 1)
    timeline.observe(2_000_000_000, 2)
    report = timeline.close("cancelled")
    assert report.intervals == (Interval(0, 40_000_000),)
    assert report.gaps == (
        Gap(40_000_000, 2_000_000_000, "capture_gap", False),
        Gap(2_000_000_000, None, "cancelled", True),
    )
    assert report.covered_ns == 40_000_000


def test_gap_threshold_is_strict_and_one_nanosecond_over_is_a_gap():
    threshold = 1_000_000_000
    exact = SessionTimeline(_clock(), max_gap_ns=threshold)
    exact.observe(0, 0)
    exact.observe(threshold, 1)
    assert exact.close("source_closed").gaps == (
        Gap(threshold, None, "source_closed", True),
    )

    over = SessionTimeline(_clock(), max_gap_ns=threshold)
    over.observe(0, 0)
    over.observe(threshold + 1, 1)
    report = over.close("source_closed")
    assert report.intervals == ()
    assert report.gaps == (
        Gap(0, threshold + 1, "capture_gap", False),
        Gap(threshold + 1, None, "source_closed", True),
    )


def test_ties_keep_both_observations_without_adding_coverage():
    timeline = SessionTimeline(_clock(), max_gap_ns=1_000_000_000)
    timeline.observe(0, 7)
    timeline.observe(0, 8)
    timeline.observe(100, 9)
    report = timeline.close("source_closed")
    assert report.observations == 3
    assert report.ties == 1
    assert report.intervals == (Interval(0, 100),)
    assert report.covered_ns == 100


def test_tie_only_session_has_no_coverage_duration():
    timeline = SessionTimeline(_clock(), max_gap_ns=1_000_000_000)
    timeline.observe(100, 7)
    timeline.observe(100, 8)
    report = timeline.close("source_closed")
    assert report.intervals == ()
    assert report.covered_ns == 0
    assert report.ties == 1


def test_timestamp_regression_requires_a_new_session():
    timeline = SessionTimeline(_clock(), max_gap_ns=1_000_000_000)
    timeline.observe(100, 0)
    with pytest.raises(TemporalError, match="^session_reset_required$"):
        timeline.observe(99, 1)
    # The rejected observation did not move state, so the same session can continue.
    timeline.observe(101, 1)
    assert timeline.close("source_closed").intervals == (Interval(100, 101),)


def test_frame_index_must_advance_even_on_temporal_ties():
    timeline = SessionTimeline(_clock(), max_gap_ns=1_000_000_000)
    timeline.observe(0, 4)
    with pytest.raises(TemporalError, match="^duplicate_frame_index$"):
        timeline.observe(0, 4)
    with pytest.raises(TemporalError, match="^frame_index_regressed$"):
        timeline.observe(0, 3)


def test_close_is_idempotent_but_a_different_reason_is_stale():
    timeline = SessionTimeline(_clock(), max_gap_ns=1_000_000_000)
    timeline.observe(0, 0)
    first = timeline.close("cancelled")
    assert timeline.close("cancelled") == first
    with pytest.raises(TemporalError, match="^stale_session$"):
        timeline.close("source_closed")
    with pytest.raises(TemporalError, match="^stale_session$"):
        timeline.observe(1, 1)


def test_reset_invalidates_previous_state_and_requires_another_session():
    old = SessionTimeline(_clock(session_id="session-a"), max_gap_ns=1_000_000_000)
    old.observe(0, 0)
    new = old.reset(_clock(session_id="session-b"))
    assert old.closed
    assert old.report().close_reason == "reset"
    assert new.clock.session_id == "session-b"
    with pytest.raises(TemporalError, match="^stale_session$"):
        old.observe(1, 1)
    new.observe(0, 0)
    assert new.close("source_closed").intervals == ()

    with pytest.raises(TemporalError, match="^session_reset_required$"):
        old.reset(_clock(session_id="session-a"))
    with pytest.raises(TemporalError, match="^session_mixed$"):
        old.reset(_clock(source_id="other-camera", session_id="session-c"))
    with pytest.raises(TemporalError, match="^session_mixed$"):
        old.reset(
            _clock(session_id="session-c", time_basis="video_position", time_quality="estimated")
        )


def test_report_rejects_overlapping_or_inconsistent_coverage():
    with pytest.raises(TemporalError, match="^invalid_coverage$"):
        CoverageReport(
            "session-01",
            (Interval(0, 10), Interval(9, 20)),
            (),
            2,
            0,
            0,
            20,
            "source_closed",
        )
    with pytest.raises(TemporalError, match="^invalid_coverage$"):
        CoverageReport("session-01", (), (), 2, 2, 0, 1, "source_closed")


def test_coverage_rejects_interval_overlapping_a_closed_gap():
    with pytest.raises(TemporalError, match="^invalid_coverage$"):
        CoverageReport(
            "session-01",
            (Interval(0, 10),),
            (Gap(5, 8, "capture_gap", False),),
            2,
            0,
            0,
            10,
            "source_closed",
        )


def test_coverage_rejects_more_than_one_censored_tail():
    with pytest.raises(TemporalError, match="^invalid_coverage$"):
        CoverageReport(
            "session-01",
            (),
            (
                Gap(1, None, "source_closed", True),
                Gap(2, None, "source_closed", True),
            ),
            2,
            0,
            1,
            2,
            "source_closed",
        )


def test_empty_report_rejects_intervals_or_gaps():
    for intervals, gaps in [((Interval(0, 10),), ()), ((), (Gap(0, 10, "capture_gap", False),))]:
        with pytest.raises(TemporalError, match="^invalid_coverage$"):
            CoverageReport("session-01", intervals, gaps, 0, 0, None, None, "source_closed")


def test_coverage_rejects_silent_holes_and_out_of_bounds_tails():
    # first=0, last=20 but only [10,20) is explained: [0,10) is silently missing.
    with pytest.raises(TemporalError, match="^invalid_coverage$"):
        CoverageReport(
            "session-01", (Interval(10, 20),), (), 2, 0, 0, 20, "source_closed"
        )
    # A censored tail must start at the last known instant and use the close reason.
    with pytest.raises(TemporalError, match="^invalid_coverage$"):
        CoverageReport(
            "session-01",
            (Interval(0, 10),),
            (Gap(5, None, "source_closed", True),),
            2,
            0,
            0,
            10,
            "source_closed",
        )
    with pytest.raises(TemporalError, match="^invalid_coverage$"):
        CoverageReport(
            "session-01",
            (Interval(0, 10),),
            (Gap(10, None, "cancelled", True),),
            2,
            0,
            0,
            10,
            "source_closed",
        )


def test_capture_coverage_never_implies_inference_coverage():
    timeline = SessionTimeline(_clock(), max_gap_ns=1_000_000_000)
    timeline.observe(0, 0, "observation")
    timeline.observe(40_000_000, 1, "skipped")
    timeline.observe(80_000_000, 2, "observation")
    report = timeline.close("source_closed")
    assert report.covered_ns == 80_000_000
    assert report.inference_intervals == ()
    assert report.inference_covered_ns == 0
    assert report.status_counts == (
        ("observation", 2),
        ("skipped", 1),
    )

    # Only an explicit declaration adds inference coverage.
    timeline = SessionTimeline(_clock(), max_gap_ns=1_000_000_000)
    timeline.observe(0, 0)
    timeline.observe(40_000_000, 1)
    timeline.observe_inference(0, 40_000_000)
    report = timeline.close("source_closed")
    assert report.inference_intervals == (Interval(0, 40_000_000),)
    assert report.inference_covered_ns == 40_000_000
    assert report.covered_ns == 40_000_000


def test_inference_coverage_must_be_inside_capture_coverage():
    timeline = SessionTimeline(_clock(), max_gap_ns=1_000_000_000)
    timeline.observe(0, 0)
    timeline.observe(40_000_000, 1)
    timeline.observe(2_000_000_000, 2)
    timeline.observe_inference(80_000_000, 120_000_000)  # inside the capture gap
    with pytest.raises(TemporalError, match="^invalid_coverage$"):
        timeline.close("source_closed")


def test_observe_rejects_unknown_status_and_tracks_declared_statuses():
    timeline = SessionTimeline(_clock(), max_gap_ns=1_000_000_000)
    with pytest.raises(TemporalError, match="^invalid_status$"):
        timeline.observe(0, 0, "alert")
    timeline.observe(0, 0, "event")
    timeline.observe(1, 1, "abstain")
    report = timeline.close("source_closed")
    assert report.status_counts == (("abstain", 1), ("event", 1))


def test_observe_inference_is_rejected_after_close():
    timeline = SessionTimeline(_clock(), max_gap_ns=1_000_000_000)
    timeline.observe(0, 0)
    timeline.close("source_closed")
    with pytest.raises(TemporalError, match="^stale_session$"):
        timeline.observe_inference(0, 1)


@pytest.mark.parametrize(
    ("capture", "inference", "accepted"),
    [
        ((), (), True),
        ((), (Interval(0, 1),), False),
        ((Interval(0, 10),), (Interval(0, 10),), True),
        ((Interval(0, 10),), (Interval(0, 1), Interval(9, 10)), True),
        ((Interval(0, 10), Interval(10, 20)), (Interval(10, 20),), True),
        ((Interval(0, 10), Interval(10, 20)), (Interval(9, 11),), False),
        ((Interval(0, 10), Interval(12, 20)), (Interval(10, 12),), False),
        ((Interval(0, 10), Interval(12, 20)), (Interval(9, 13),), False),
        ((Interval(0, 10), Interval(12, 20)), (Interval(12, 20),), True),
        ((Interval(0, 10),), (Interval(10, 11),), False),
        ((Interval(2, 10),), (Interval(1, 2),), False),
        ((Interval(temporal.MAX_NS - 2, temporal.MAX_NS),),
         (Interval(temporal.MAX_NS - 1, temporal.MAX_NS),), True),
    ],
)
def test_inference_coverage_linear_matches_containment(capture, inference, accepted):
    gaps = tuple(
        Gap(a.end_ns, b.start_ns, "capture_gap", False)
        for a, b in zip(capture, capture[1:])
        if a.end_ns < b.start_ns
    )
    first = capture[0].start_ns if capture else 0
    last = capture[-1].end_ns if capture else 0
    gaps += (Gap(last, None, "source_closed", True),)
    assert accepted == all(
        any(c.start_ns <= v.start_ns and v.end_ns <= c.end_ns for c in capture)
        for v in inference
    )
    args = ("session-01", capture, gaps, max(1, 2 * len(capture)), 0,
            first, last, "source_closed", inference)
    if accepted:
        report = CoverageReport(*args)
        assert report.inference_covered_ns == sum(v.duration_ns for v in inference)
    else:
        with pytest.raises(TemporalError, match="^invalid_coverage$"):
            CoverageReport(*args)


def test_inference_coverage_many_ordered_spans():
    capture = tuple(Interval(i * 10, i * 10 + 8) for i in range(1000))
    inference = tuple(Interval(i * 10 + 1, i * 10 + 7) for i in range(1000))
    gaps = tuple(
        Gap(a.end_ns, b.start_ns, "capture_gap", False)
        for a, b in zip(capture, capture[1:])
    ) + (Gap(capture[-1].end_ns, None, "source_closed", True),)
    report = CoverageReport(
        "session-01", capture, gaps, 2000, 0, 0, capture[-1].end_ns,
        "source_closed", inference,
    )
    assert report.covered_ns == 8000
    assert report.inference_covered_ns == 6000
