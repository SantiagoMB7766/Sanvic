import unittest
from dataclasses import replace
from tools.contact_transition_lab import Profile, Sample, transitions

# Fabricated profile/measurements exclusively for algorithm tests, NOT a
# frozen physical SANVIC acceptance profile.
P = Profile(1000, 10000, 3000, 150_000_000, 100_000_000, 2, 600_000_000)
T = 100_000_000
VALUES = {'C': ((-300, 300), True, True), 'A': ((15000, 16000), False, True),
          'M': ((4000, 5000), None, True), 'U': (None, None, False),
          'W': ((0, 30000), None, True), 'X': ((15000, 16000), True, True)}


def seq(letters):
    return [Sample(i, i*T, 0, *VALUES[k], i > 0) for i, k in enumerate(letters)]


def events(s):
    return list(transitions(s, P))


class Tests(unittest.TestCase):
    def test_roundtrip(self):
        a, b = events(seq('CCMAAAMCC'))
        self.assertEqual((a.action, a.bracket_start_ns, a.bracket_end_ns, a.confirmed_ns),
                         ('lift', T, 3*T, 4*T))
        self.assertEqual((b.action, b.bracket_start_ns, b.bracket_end_ns, b.confirmed_ns),
                         ('deposit', 5*T, 7*T, 8*T))

    def test_supported_slide(self):
        self.assertEqual(events(seq('CCCCCCCC')), [])

    def test_incomplete(self):
        self.assertEqual(events(seq('CCMA')), [])

    def test_chatter(self):
        self.assertEqual(events(seq('CCACACCC')), [])

    def test_unobservable_geometry(self):
        for letters in ('CCUAA', 'CCWAA', 'CCXAA'):
            self.assertEqual(events(seq(letters)), [])

    def test_gap(self):
        s = seq('CCMAA')
        self.assertEqual(events(s[:2] + s[3:]), [])

    def test_occlusion(self):
        s = seq('CCMAA')
        s[2] = replace(s[2], continuous_from_previous=False)
        self.assertEqual(events(s), [])

    def test_new_segment(self):
        s = seq('CCMAA')
        self.assertEqual(events(s[:2] + [replace(x, segment=1) for x in s[2:]]), [])

    def test_timeout(self):
        self.assertEqual(events(seq('CCMMMMMMAA')), [])

    def test_only_one_per_transition(self):
        self.assertEqual([x.action for x in events(seq('CCMAAAAAAAAA'))], ['lift'])

    def test_unconfirmed_origin(self):
        self.assertEqual(events(seq('CMAAA')), [])

    def test_invalid_clock(self):
        s = seq('CCMAA')
        s[2] = replace(s[2], pts_ns=s[1].pts_ns)
        with self.assertRaises(ValueError):
            events(s)

    def test_time_gap_without_frame_gap(self):
        s = seq('CCMAA')
        s = s[:2] + [replace(x, pts_ns=x.pts_ns+T) for x in s[2:]]
        self.assertEqual(events(s), [])

    def test_uncorroborated_support(self):
        s = seq('CCMAAA')
        s = [replace(x, supported=None) if i>=3 else x for i,x in enumerate(s)]
        self.assertEqual(events(s), [])

    def test_exact_thresholds(self):
        s = seq('CCAA')
        s = [replace(x, gap_um=(-100,1000)) if i<2 else replace(x,gap_um=(10000,11000))
             for i,x in enumerate(s)]
        self.assertEqual([x.action for x in events(s)], ['lift'])


class TrackGateTests(unittest.TestCase):
    def setUp(self):
        from sanvic.offline_bottle_tracking import VisualTrack
        from sanvic.temporal import ObservationRef, SessionClock
        from tools.contact_transition_lab import GapWitness, evaluate_contact_tracks_lab

        self.track_type, self.witness_type = VisualTrack, GapWitness
        self.ref_type = ObservationRef
        self.clock = SessionClock('lab', 'generated', 'video_position', 'reported', T)
        self.evaluate = evaluate_contact_tracks_lab
        self.calls = []

    def tracks(self, letters, *, origin=0):
        corners = ((0., 0.), (1., 0.), (1., 1.), (0., 1.))
        return [self.track_type(self.ref_type('generated', origin+i*T, i), (.5, .5),
                                corners, 1, 'seed' if i == 0 else 'flow')
                for i in range(len(letters))]

    def evaluate_case(self, letters, tracks=None, **options):
        def provide(track):
            i = track.ref.frame_index
            self.calls.append(i)
            return self.witness_type(track.ref, track.segment, *VALUES[letters[i]], True)

        params = dict(expected_ns=tuple(i*T for i in range(len(letters))), profile=P,
                      provider=provide, permitted=lambda: True, source_closed=lambda: True)
        params.update(options)
        return self.evaluate(self.clock, self.tracks(letters) if tracks is None else tracks,
                             **params)

    def test_report_and_exact_clock(self):
        letters = 'CCMAAAMCC'
        origin = 2**53 + 1
        report = self.evaluate_case(letters, self.tracks(letters, origin=origin),
                                    expected_ns=tuple(origin+i*T for i in range(len(letters))))
        self.assertEqual((report.contact, report.airborne, report.intermediate, report.unknown),
                         (4, 3, 2, 0))
        self.assertEqual([x.action for x in report.candidates], ['lift', 'deposit'])
        self.assertEqual(report.candidates[0].bracket_start_ns, origin+T)
        self.assertEqual(self.calls, list(range(len(letters))))

    def test_missing_and_recovery_cannot_bridge(self):
        tracks = self.tracks('CCMAA')
        tracks[2] = replace(tracks[2], center=None, corners=None, segment=None,
                            reason='missing_frame')
        tracks[3] = replace(tracks[3], segment=2, reason='reacquired',
                            break_reason='recovery_break')
        tracks[4] = replace(tracks[4], segment=2)
        report = self.evaluate_case('CCMAA', tracks)
        self.assertEqual(report.candidates, ())
        self.assertEqual(report.unknown, 1)
        self.assertEqual(self.calls, [0, 1, 3, 4])

    def test_recovery_even_with_reused_segment(self):
        tracks = self.tracks('CCMAA')
        tracks[2] = replace(tracks[2], reason='reacquired')
        self.assertEqual(self.evaluate_case('CCMAA', tracks).candidates, ())

    def test_fresh_transition_after_break(self):
        tracks = self.tracks('CCMAAMCC')
        tracks[2] = replace(tracks[2], center=None, corners=None, segment=None,
                            reason='missing_frame')
        tracks[3:] = [replace(t, segment=2) for t in tracks[3:]]
        tracks[3] = replace(tracks[3], reason='reacquired', break_reason='recovery_break')
        report = self.evaluate_case('CCMAAMCC', tracks)
        self.assertEqual([(x.action, x.segment) for x in report.candidates], [('deposit', 2)])

    def test_no_physics_from_visual_tracks(self):
        result = self.evaluate_case('CCMAA', provider=lambda _: None)
        self.assertEqual((result.unknown, result.candidates), (5, ()))

    def test_bound_witness(self):
        def provide(t):
            return self.witness_type(replace(t.ref, frame_index=t.ref.frame_index+1),
                                     t.segment, *VALUES['C'], True)
        with self.assertRaises(ValueError):
            self.evaluate_case('CCMAA', provider=provide)

    def test_wrong_session_clock_or_segment(self):
        tracks = self.tracks('CCMAA')
        for broken in (replace(tracks[4].ref, session_id='other'),
                       replace(tracks[4].ref, timestamp_ns=3*T),
                       replace(tracks[4].ref, frame_index=3)):
            with self.assertRaises(ValueError):
                self.evaluate_case('CCMAA', tracks[:4]+[replace(tracks[4], ref=broken)])
        with self.assertRaises(ValueError):
            self.evaluate_case('CCMAA', provider=lambda t: self.witness_type(
                t.ref, 2, *VALUES['C'], True))

    def test_incomplete_extra_or_unsealed_never_return_early_candidate(self):
        tracks = self.tracks('CCMAAA')
        for source in (tracks[:-1], tracks+[tracks[-1]]):
            with self.assertRaises(ValueError):
                self.evaluate_case('CCMAAA', source)
        with self.assertRaises(ValueError):
            self.evaluate_case('CCMAAA', tracks, source_closed=lambda: False)

    def test_revocation_after_candidate(self):
        def provide(track):
            i = track.ref.frame_index
            self.calls.append(i)
            return self.witness_type(track.ref, track.segment, *VALUES['CCMAAA'[i]], True)
        with self.assertRaises(PermissionError):
            self.evaluate_case('CCMAAA', provider=provide, permitted=lambda: len(self.calls) < 6)
        self.assertEqual(self.calls, list(range(6)))

    def test_source_error_and_close(self):
        closed = []
        def broken():
            try:
                yield from self.tracks('CCMAA')
                raise OSError('generated failure')
            finally:
                closed.append(True)
        with self.assertRaises(OSError):
            self.evaluate_case('CCMAA', broken())
        self.assertEqual(closed, [True])

    def test_invalid_schedule_never_consumed(self):
        def unexpected():
            self.fail('source consumed before schedule validated')
            yield
        for schedule in ((0, 0), (False,), (), (0, 2**63)):
            with self.assertRaises(ValueError):
                self.evaluate_case('CC', unexpected(), expected_ns=schedule)

    def test_diagnostic_causes_and_exact_bounds(self):
        letters = 'CCMAAUWX'
        origin = 2**53 + 1
        plain = self.evaluate_case(letters)
        self.assertFalse(hasattr(plain, 'runs'))
        report = self.evaluate_case(letters, self.tracks(letters, origin=origin),
                                    expected_ns=tuple(origin+i*T for i in range(len(letters))),
                                    diagnostics=True)
        self.assertEqual([r.reason for r in report.runs], [
            'supported', 'unknown_support', 'separated', 'unverified_geometry',
            'wide_bounds', 'conflicting_support'])
        self.assertEqual(report.runs[0].last_ns, origin+T)
        self.assertEqual(report.runs[-1].last, len(letters)-1)
        self.assertEqual([c.action for c in report.candidates], ['lift'])

    def test_interval_diagnostics_keep_existing_states(self):
        measurements = [(None, None), ((-500, -1), False), ((2000, 3000), False)]
        def witness(t):
            gap, support = measurements[t.ref.frame_index]
            return self.witness_type(t.ref, t.segment, gap, support, True, True)
        result = self.evaluate_case('MMM', provider=witness, diagnostics=True)
        self.assertEqual([(r.state, r.reason) for r in result.runs],
                         [('unknown', 'missing_bounds'), ('unknown', 'negative_gap'),
                          ('intermediate', 'below_separation')])
        self.assertEqual(result.candidates, ())

    def test_loss_causes_and_untrusted_reason(self):
        tracks = self.tracks('CCCCC')
        for i, reason in enumerate(('ambiguous', 'scale_jump', 'private detail')):
            tracks[i] = replace(tracks[i], center=None, segment=None, reason=reason)
        report = self.evaluate_case('CCCCC', tracks, provider=lambda _: None, diagnostics=True)
        self.assertEqual([r.reason for r in report.runs],
                         ['ambiguous', 'scale_jump', 'tracking_lost', 'missing_witness'])
        self.assertEqual(report.unknown, 5)
        self.assertEqual(report.candidates, ())

    def test_runs_do_not_join_unsupported_continuity(self):
        tracks = self.tracks('CCCCCC')
        tracks[2] = replace(tracks[2], reason='reacquired')
        def witness(t):
            return self.witness_type(t.ref, t.segment, *VALUES['C'], t.ref.frame_index != 4)
        result = self.evaluate_case('CCCCCC', tracks, provider=witness, diagnostics=True)
        self.assertEqual([(r.first, r.last, r.cut_before) for r in result.runs],
                         [(0, 1, None), (2, 3, 'reacquired'), (4, 5, 'unverified_continuity')])

    def test_diagnostic_gate_and_clock_cut(self):
        with self.assertRaises(ValueError):
            self.evaluate_case('C', diagnostics=1)
        with self.assertRaises(ValueError):
            self.evaluate_case('CCMAA', diagnostics=True, source_closed=lambda: False)
        live = [True]
        def close():
            live[0] = False
            return True
        with self.assertRaises(PermissionError):
            self.evaluate_case('CCMAA', diagnostics=True, source_closed=close,
                               permitted=lambda: live[0])
        tracks = self.tracks('CC')
        tracks[1] = replace(tracks[1], ref=self.ref_type('generated', 2*T, 1))
        report = self.evaluate_case('CC', tracks, expected_ns=(0, 2*T), diagnostics=True)
        self.assertEqual(report.runs[-1].cut_before, 'clock_gap')

    def test_long_unknown_stream(self):
        count = 22750
        step = 40_000_000
        def absent():
            for i in range(count):
                yield self.track_type(self.ref_type('generated', i*step, i), None, None,
                                      None, 'missing_frame')
        result = self.evaluate_case('', absent(), expected_ns=tuple(i*step for i in range(count)),
                                    provider=lambda _: self.fail('invalid track queried'))
        detailed = self.evaluate_case('', absent(), expected_ns=tuple(i*step for i in range(count)),
                                      diagnostics=True)
        self.assertEqual(len(detailed.runs), 1)
        self.assertEqual(detailed.runs[0].last_ns, (count-1)*step)
        self.assertEqual((result.observations, result.unknown, result.candidates), (count, count, ()))


class NativeTrackerTests(unittest.TestCase):
    def test_scaled_competitor_cannot_bridge_contact_transition(self):
        import cv2
        import numpy as np
        from sanvic.offline_bottle_tracking import TrackingProfile
        from sanvic.temporal import ObservationRef, SessionClock
        from tools.contact_transition_lab import GapWitness, stream_contact_transitions_lab

        image = np.full((180, 240), 80, np.uint8)
        image[55:95, 55:105] = np.random.default_rng(42).integers(0, 256, (40, 50), np.uint8)
        pair = image.copy()
        pair[110:144, 150:192] = cv2.resize(image[55:95, 55:105], (42, 34))
        ns = tuple(i*40_000_000 for i in range(10))
        clock = SessionClock('lab', 'generated', 'video_position', 'reported', 1)
        seen = []

        def provider(track):
            i = track.ref.frame_index
            seen.append(i)
            return GapWitness(track.ref, track.segment, *VALUES['C' if i < 5 else 'A'], True)

        def run(guard):
            frames = ((ObservationRef('generated', stamp, i), pair if i == 4 else image)
                      for i, stamp in enumerate(ns))
            return stream_contact_transitions_lab(
                clock, frames, seed_box=(55, 55, 105, 95), tracking_profile=TrackingProfile(),
                expected_ns=ns, profile=P, provider=provider, permitted=lambda: True,
                source_closed=lambda: True, diagnostics=True, seed_guard=guard)

        self.assertEqual([x.action for x in run(False).candidates], ['lift'])
        seen.clear()
        report = run(True)
        self.assertEqual(report.candidates, ())
        self.assertEqual(report.unknown, 1)
        self.assertNotIn(4, seen)
        self.assertEqual(report.runs[1].reason, 'ambiguous')
        self.assertEqual(report.runs[2].cut_before, 'reacquired')

    def test_real_tracker_stream_keeps_physical_abstention(self):
        import numpy as np
        from sanvic.offline_bottle_tracking import TrackingProfile
        from sanvic.temporal import ObservationRef, SessionClock
        from tools.contact_transition_lab import stream_contact_transitions_lab

        step = 40_000_000
        count = 8
        clock = SessionClock('lab', 'generated', 'video_position', 'reported', step)
        frame = np.full((120, 180), 80, np.uint8)
        frame[40:70, 50:90] = np.random.default_rng(16).integers(0, 256, (30, 40), np.uint8)
        seen, closed = [], []

        def frames():
            try:
                for i in range(count):
                    yield ObservationRef('generated', i*step, i), None if i == 3 else frame
            finally:
                closed.append(True)

        def provider(track):
            seen.append(track.ref.frame_index)
            return None

        report = stream_contact_transitions_lab(
            clock, frames(), seed_box=(50, 40, 90, 70), tracking_profile=TrackingProfile(),
            expected_ns=tuple(i*step for i in range(count)), profile=P, provider=provider,
            permitted=lambda: True, source_closed=lambda: closed == [True], diagnostics=True,
        )
        self.assertEqual((report.observations, report.unknown, report.candidates), (count, count, ()))
        self.assertIn('missing_frame', [r.reason for r in report.runs])
        self.assertIn('missing_witness', [r.reason for r in report.runs])
        self.assertIn(0, seen)
        self.assertNotIn(3, seen)
        self.assertEqual(closed, [True])


    def test_partial_diagnostics_wait_for_close_and_omit_physical_witness(self):
        from unittest.mock import patch
        from sanvic.offline_bottle_tracking import PartialSupport, TrackingProfile, VisualTrack
        from sanvic.temporal import ObservationRef, SessionClock
        from tools.contact_transition_lab import stream_contact_transitions_lab

        closed = []
        ns = tuple(i*T for i in range(4))

        class Tracker:
            def __init__(self, *args, **kwargs):
                assert kwargs['partial_support'] and kwargs['seed_guard']

            def update(self, ref, gray):
                self.partial = PartialSupport(ref, 'left', ((1., 1.),)*4, .9, .4)
                return VisualTrack(ref, None, None, None, 'appearance_changed')

            def close(self):
                closed.append(True)

        def run(**options):
            params = dict(seed_guard=True, diagnostics=True, partial_support=True,
                          source_closed=lambda: bool(closed), permitted=lambda: True)
            params.update(options)
            frames = ((ObservationRef('generated', stamp, i), None) for i, stamp in enumerate(ns))
            with patch('sanvic.offline_bottle_tracking.BottleTracker', Tracker):
                return stream_contact_transitions_lab(
                    SessionClock('lab', 'generated', 'video_position', 'reported', T),
                    frames, seed_box=(50, 40, 90, 70), tracking_profile=TrackingProfile(),
                    expected_ns=ns, profile=P, provider=lambda _: self.fail('unexpected witness'), **params)

        for flags in (dict(seed_guard=False), dict(diagnostics=False), dict(partial_support=1)):
            with self.assertRaises(ValueError):
                run(**flags)
        self.assertFalse(closed)
        result = run()
        self.assertEqual([r.ref.timestamp_ns for r in result.partials], list(ns))
        self.assertEqual((result.unknown, result.candidates), (4, ()))
        with self.assertRaises(ValueError):
            run(source_closed=lambda: False)
        closed.clear()
        with self.assertRaises(PermissionError):
            run(permitted=lambda: not closed)


class SourceLifecycleTests(unittest.TestCase):
    def run_source(self, *, schedule=(0,), refs=(0,), deny_at=None, fail_at=None):
        from unittest.mock import patch

        from sanvic.offline_bottle_tracking import TrackingProfile, VisualTrack
        from sanvic.temporal import ObservationRef, SessionClock
        from tools.contact_transition_lab import stream_contact_transitions_lab

        trace = self.trace = []
        allowed = True
        index = 0

        class Reader:
            def __iter__(self):
                nonlocal allowed
                trace.append('open')
                if deny_at == 'open':
                    allowed = False
                return self

            def __next__(self):
                nonlocal allowed, index
                trace.append('read')
                if fail_at == 'read':
                    raise OSError('reader failed')
                if index == len(refs):
                    raise StopIteration
                ref = ObservationRef('generated', refs[index], index)
                index += 1
                if deny_at == 'read':
                    allowed = False
                return ref, None

            def close(self):
                nonlocal allowed
                trace.append('reader_close')
                if deny_at == 'reader_close':
                    allowed = False
                if fail_at == 'reader_close':
                    raise OSError('reader close failed')

        class Tracker:
            def __init__(self, *args, **kwargs):
                trace.append('tracker_open')
                if fail_at == 'tracker_open':
                    raise OSError('tracker open failed')

            def update(self, ref, gray):
                trace.append('update')
                if fail_at == 'update':
                    raise OSError('tracker update failed')
                return VisualTrack(ref, None, None, None, 'missing_frame')

            def close(self):
                trace.append('tracker_close')
                if fail_at == 'tracker_close':
                    raise OSError('tracker close failed')

        def permitted():
            return allowed and deny_at != 'initial'

        def certified():
            trace.append('certify')
            return trace[-3:] == ['reader_close', 'tracker_close', 'certify']

        with patch('sanvic.offline_bottle_tracking.BottleTracker', Tracker):
            return stream_contact_transitions_lab(
                SessionClock('lab', 'generated', 'video_position', 'reported', T),
                Reader(), seed_box=(50, 40, 90, 70), tracking_profile=TrackingProfile(),
                expected_ns=schedule, profile=P, provider=lambda _: None,
                permitted=permitted, source_closed=certified,
            )

    def test_denial_never_opens_reader(self):
        with self.assertRaises(PermissionError):
            self.run_source(deny_at='initial')
        self.assertEqual(self.trace, [])

    def test_invalid_schedule_never_opens_reader(self):
        for schedule in ((), (0, 0), (1,), (False,)):
            with self.subTest(schedule=schedule), self.assertRaises(ValueError):
                self.run_source(schedule=schedule)
            self.assertEqual(self.trace, [])

    def test_single_open_and_close_before_certification(self):
        report = self.run_source()
        self.assertEqual(report.observations, 1)
        self.assertEqual(self.trace, ['tracker_open', 'open', 'read', 'update', 'read',
                                      'reader_close', 'tracker_close', 'certify'])

    def test_revocation_on_open_prevents_read(self):
        with self.assertRaises(PermissionError):
            self.run_source(deny_at='open')
        self.assertEqual(self.trace, ['tracker_open', 'open', 'reader_close', 'tracker_close'])

    def test_revocation_during_read_prevents_tracking(self):
        with self.assertRaises(PermissionError):
            self.run_source(deny_at='read')
        self.assertEqual(self.trace, ['tracker_open', 'open', 'read', 'reader_close', 'tracker_close'])

    def test_revocation_on_close_prevents_certificate(self):
        with self.assertRaises(PermissionError):
            self.run_source(deny_at='reader_close')
        self.assertEqual(self.trace[-2:], ['reader_close', 'tracker_close'])
        self.assertNotIn('certify', self.trace)

    def test_reader_and_tracker_errors_both_close(self):
        for fail_at in ('read', 'update', 'reader_close', 'tracker_close'):
            with self.subTest(fail_at=fail_at), self.assertRaises(OSError):
                self.run_source(fail_at=fail_at)
            self.assertEqual(self.trace[-2:], ['reader_close', 'tracker_close'])
            self.assertNotIn('certify', self.trace)

    def test_tracker_constructor_failure_never_opens_reader(self):
        with self.assertRaises(OSError):
            self.run_source(fail_at='tracker_open')
        self.assertEqual(self.trace, ['tracker_open'])

    def test_wrong_or_extra_frame_not_processed(self):
        for refs, updates in (((1,), 0), ((0, T), 1)):
            with self.subTest(refs=refs), self.assertRaises(ValueError):
                self.run_source(refs=refs)
            self.assertEqual(self.trace.count('update'), updates)
            self.assertEqual(self.trace[-2:], ['reader_close', 'tracker_close'])
            self.assertNotIn('certify', self.trace)


if __name__ == '__main__':
    unittest.main()
