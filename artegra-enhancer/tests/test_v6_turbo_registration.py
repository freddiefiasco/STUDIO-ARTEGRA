"""Turbo's proof rows are registered (turbo:freeze, 30 Nov 2026): PT1-PT6 and PT3-H count only from
the packet that holds their marks (v6tp), the judged rows only with their blind tally, and no pass is recorded: PASSED stays
1 Dec 2026), its rows recorded as they read (PT1 and PT2 PASS, PT3-PT6 FAIL); TURBO_HALO_PROVEN stays False
(PT3-H failed). The pass record's own rules are tested with the ruling taken out (no_rulings)."""
import os
import unittest
from unittest import mock

from engine import proof_gates
from service import build_channel, engine_options
from tests.proof_grant import grant, no_rulings

TURBO_ROWS = ('PT1', 'PT2', 'PT3', 'PT4', 'PT5', 'PT6')


class TurboRowsAreRegistered(unittest.TestCase):
    def test_every_turbo_row_is_registered_in_the_turbo_packet(self):
        for r in TURBO_ROWS + ('PT3-H',):
            self.assertNotIn(r, proof_gates.UNREGISTERED, r)
            self.assertEqual(proof_gates.REGISTERED_IN.get(r), 'v6tp', r)
        self.assertEqual(proof_gates.rows('TURBO_PROVEN'), TURBO_ROWS)
        self.assertEqual(proof_gates.rows('TURBO_HALO_PROVEN'), ('PT3-H',))

    def test_the_rows_that_need_eyes_are_judged(self):
        for r in ('PT3', 'PT4', 'PT6'):
            self.assertIn(r, proof_gates.JUDGED, r)
        for r in ('PT1', 'PT2', 'PT5', 'PT3-H'):
            self.assertNotIn(r, proof_gates.JUDGED, r)
        self.assertNotIn('PT4', proof_gates.NEEDS_HARDWARE)
        self.assertFalse(set(TURBO_ROWS) & set(proof_gates.NEEDS_HARDWARE))

    def test_no_row_has_a_pass_and_turbo_is_on_by_the_owner_s_ruling_only(self):
        self.assertIs(engine_options.TURBO_PROVEN, True)
        self.assertIs(engine_options.TURBO_HALO_PROVEN, False)
        self.assertEqual(proof_gates.PASSED, {})
        self.assertFalse(proof_gates.granted('TURBO_PROVEN'))
        self.assertFalse(proof_gates.granted('TURBO_HALO_PROVEN'))
        self.assertTrue(proof_gates.ruled('TURBO_PROVEN'))
        self.assertFalse(proof_gates.ruled('TURBO_HALO_PROVEN'))
        for env in ('1', '0'):
            with mock.patch.object(build_channel, 'CHANNEL', 'release'), mock.patch.dict(os.environ, {'CU_TURBO': env}):
                self.assertTrue(engine_options.turbo_proven())        # a release build never reads the proof switch
            with mock.patch.object(build_channel, 'CHANNEL', 'release'), mock.patch.dict(os.environ, {'CU_HALO_REDUCTION': env}):
                self.assertFalse(engine_options.turbo_halo_on())
        with mock.patch.object(build_channel, 'CHANNEL', 'release'), no_rulings():
            self.assertFalse(engine_options.turbo_proven())           # without the ruling, no pass: off


class APassCountsOnlyAsRegistered(unittest.TestCase):
    def test_the_whole_gate_passed_grants_turbo_and_every_row_is_needed(self):
        rec = grant('TURBO_PROVEN')
        self.assertEqual(proof_gates.record_problems(rec), [])
        self.assertTrue(proof_gates.granted('TURBO_PROVEN', rec))
        with mock.patch.object(build_channel, 'CHANNEL', 'release'), mock.patch.object(engine_options, 'TURBO_PROVEN', True), \
                mock.patch.dict(os.environ, {'CU_TURBO': ''}), no_rulings():
            with mock.patch.dict(proof_gates.PASSED, rec):
                self.assertTrue(engine_options.turbo_proven())
            for r in TURBO_ROWS:
                part = {k: v for k, v in rec.items() if k != r}
                self.assertEqual(proof_gates.missing('TURBO_PROVEN', part), [r])
                with mock.patch.dict(proof_gates.PASSED, part, clear=True):
                    self.assertFalse(engine_options.turbo_proven(), r)

    def test_a_judged_turbo_row_needs_its_blind_tally(self):
        for r in ('PT3', 'PT4', 'PT6'):
            rec = grant('TURBO_PROVEN')
            self.assertEqual(rec[r].get('blind_tally'), 'test-tally')
            rec[r] = {k: v for k, v in rec[r].items() if k != 'blind_tally'}
            self.assertEqual(proof_gates.missing('TURBO_PROVEN', rec), [r])

    def test_a_pass_from_another_packet_never_counts(self):
        rec = dict(grant('TURBO_PROVEN'), PT1={'run': 'r', 'packet': 'v6mp-am2-078eb11', 'verdict': 'PASS'})
        self.assertEqual(proof_gates.missing('TURBO_PROVEN', rec), ['PT1'])
        self.assertTrue(proof_gates.record_problems(rec))
        rec = dict(grant('TURBO_PROVEN'), PT2={'run': 'r', 'packet': 'v6tp-0000000', 'verdict': 'FAIL'})
        self.assertEqual(proof_gates.missing('TURBO_PROVEN', rec), ['PT2'])

    def test_a_held_back_row_keeps_turbo_off_whatever_the_record_says(self):
        # a later tip that held a row back again (for example PT4 frozen in a later round) keeps the switch off with a full record
        with mock.patch.dict(proof_gates.UNREGISTERED, {'PT4': 'held back'}), \
                mock.patch.object(build_channel, 'CHANNEL', 'release'), mock.patch.object(engine_options, 'TURBO_PROVEN', True), \
                mock.patch.dict(proof_gates.PASSED, grant('TURBO_PROVEN')), no_rulings():
            self.assertEqual(proof_gates.missing('TURBO_PROVEN'), ['PT4'])
            self.assertFalse(engine_options.turbo_proven())


class OneSwitchForEveryClass(unittest.TestCase):
    def test_no_separate_balanced_switch_and_turbo_needs_the_small_card_row(self):
        # TURBO_BALANCED_PROVEN is retired (turbo:impl); Turbo reaches a Balanced worker only through
        # TURBO_PROVEN, whose gate holds PT6 (the 16 and 12 GB cards under Balanced)
        self.assertNotIn('TURBO_BALANCED_PROVEN', proof_gates.GATES)
        self.assertFalse(hasattr(engine_options, 'TURBO_BALANCED_PROVEN'))
        self.assertIn('PT6', proof_gates.rows('TURBO_PROVEN'))
        self.assertIn('PT5', proof_gates.rows('TURBO_PROVEN'))

    def test_turbo_with_halo_reduction_is_its_own_switch(self):
        self.assertNotIn('PT3-H', proof_gates.rows('TURBO_PROVEN'))
        rec = grant('TURBO_PROVEN')
        self.assertTrue(proof_gates.granted('TURBO_PROVEN', rec))
        self.assertFalse(proof_gates.granted('TURBO_HALO_PROVEN', rec))
        self.assertTrue(proof_gates.granted('TURBO_HALO_PROVEN', dict(rec, **grant('TURBO_HALO_PROVEN'))))


if __name__ == '__main__':
    unittest.main()
