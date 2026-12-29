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

    def test_long_unknown_stream(self):
        count = 22750
        step = 40_000_000
        def absent():
            for i in range(count):
                yield self.track_type(self.ref_type('generated', i*step, i), None, None,
                                      None, 'missing_frame')
        result = self.evaluate_case('', absent(), expected_ns=tuple(i*step for i in range(count)),
                                    provider=lambda _: self.fail('invalid track queried'))
        self.assertEqual((result.observations, result.unknown, result.candidates), (count, count, ()))


class NativeTrackerTests(unittest.TestCase):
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
            permitted=lambda: True, source_closed=lambda: closed == [True],
        )
        self.assertEqual((report.observations, report.unknown, report.candidates), (count, count, ()))
        self.assertIn(0, seen)
        self.assertNotIn(3, seen)
        self.assertEqual(closed, [True])


if __name__ == '__main__':
    unittest.main()
