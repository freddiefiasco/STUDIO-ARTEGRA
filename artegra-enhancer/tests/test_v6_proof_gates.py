"""v6's proof gates (engine/proof_gates.py): every unproven v6 switch names the registered rows it needs, and counts only once
each has a pass in the record. A constant set alone moves nothing in a release build; a developer build's proof switch still
HALO_REDUCTION_PORTED on without a pass (tests/test_v6_owner_rulings.py); the pass record's own rules are tested here with the
rulings taken out (no_rulings), and they hold as before."""
import importlib
import os
import unittest
from unittest import mock

from engine import executor, proof_gates
from service import build_channel, engine_options, ui_facts
from tests.proof_grant import grant, no_rulings, registered

READERS = {
    'EVERY_PLAN_PROVEN': (executor, engine_options.bes_every_plan_on, 'CU_BES_EVERY_PLAN'),
    'HALO_REDUCTION_PORTED': (engine_options, engine_options.halo_ported, 'CU_HALO_REDUCTION'),
    'SPEED_PORT_PROVEN': (engine_options, engine_options.speed_port_on, 'CU_SPEED_PORT'),
    'SPEED_BALANCED_PROVEN': (engine_options, engine_options.speed_balanced_on, 'CU_SPEED_BALANCED'),
    'SPEED_MULTI_PROVEN': (engine_options, engine_options.speed_multi_on, 'CU_SPEED_MULTI'),
    'TURBO_PROVEN': (engine_options, engine_options.turbo_proven, 'CU_TURBO'),
    'TURBO_HALO_PROVEN': (engine_options, engine_options.turbo_halo_on, 'CU_HALO_REDUCTION'),
    'SMALL_PC_MEASURED': (engine_options, engine_options.small_pc_measured, None),
    'FULLER_PLAN_PROVEN': (executor, engine_options.fuller_plan_on, 'CU_FULLER_PLAN'),
    'BOLT_4X_PROVEN': (engine_options, engine_options.bolt_4x_on, 'CU_BOLT_4X'),
}


class TheGates(unittest.TestCase):
    def test_every_gate_is_read_and_every_switch_is_off_but_the_two_the_owner_ruled(self):
        self.assertEqual(set(proof_gates.GATES), set(READERS))
        for name, g in proof_gates.GATES.items():
            mod = importlib.import_module(g['where'][:-3].replace('/', '.'))
            self.assertIs(getattr(mod, name), name in proof_gates.OWNER_RULINGS, name)
            self.assertTrue(g['rows'], name)
            self.assertEqual(len(set(g['rows'])), len(g['rows']), name)

    def test_nothing_has_passed_yet(self):
        self.assertEqual(proof_gates.PASSED, {})
        self.assertEqual(proof_gates.record_problems(), [])
        for name in proof_gates.GATES:
            self.assertFalse(proof_gates.granted(name), name)

    def test_the_lists_name_rows_of_the_gates(self):
        known = {r for g in proof_gates.GATES.values() for r in g['rows']}
        self.assertLessEqual(set(proof_gates.UNREGISTERED), known)
        self.assertLessEqual(set(proof_gates.NEEDS_HARDWARE), known)
        need = proof_gates.rows('EVERY_PLAN_PROVEN')
        for r in ('B4-2', 'W-R1', 'W-R2', 'C-REAL', 'PC48-REAL', 'C-R12', 'C-R16', 'P48-R', 'T-W1', 'U-1S'):
            self.assertIn(r, need)
        self.assertNotIn('B4-1', need)                       # engine-check: withdrawn, replaced by B4-2
        # engine-check-2: a real 32 GB PC (no Large-image class: REPLACE falls back there) never grants REPLACE
        self.assertNotIn('PC32-REAL', need)
        self.assertNotIn('PC-REAL', need)
        self.assertIn('PC32-REAL', proof_gates.rows('SMALL_PC_MEASURED'))
        self.assertNotIn('PC48-REAL', proof_gates.rows('SMALL_PC_MEASURED'))
        # the halo switch needs GPU rows at 2x, 4x, 6x and 8x on both executors, and Bolt
        # with the option, a workstation last pass above 100 MP, an image split over two cards, and the halo route
        self.assertEqual(sorted(proof_gates.rows('HALO_REDUCTION_PORTED')),
                         sorted([f'H-{e}{f}' for e in 'BC' for f in (2, 4, 6, 8)] + ['H-C2B', 'H-W1', 'H-S2', 'H-R6']))
        # Bolt 4x: the judged row and the 32 GB emulation row
        self.assertEqual(proof_gates.rows('BOLT_4X_PROVEN'), ('B4-2', 'B4-32'))

    def test_a_record_entry_needs_its_run_packet_and_verdict(self):
        self.assertTrue(proof_gates.record_problems({'Q-1': {'verdict': 'PASS'}}))
        self.assertTrue(proof_gates.record_problems({'X-9': {'run': 'r', 'packet': 'p', 'verdict': 'PASS'}}))
        self.assertTrue(proof_gates.record_problems({'Q-1': {'run': 'r', 'packet': 'v6mp-3a3c205', 'verdict': 'FAIL'}}))
        with registered('EVERY_PLAN_PROVEN'):
            self.assertEqual(proof_gates.record_problems(grant('EVERY_PLAN_PROVEN')), [])
            self.assertTrue(proof_gates.granted('EVERY_PLAN_PROVEN', grant('EVERY_PLAN_PROVEN')))
            part = dict(grant('EVERY_PLAN_PROVEN'))
            part.pop('U-1S')
            self.assertEqual(proof_gates.missing('EVERY_PLAN_PROVEN', part), ['U-1S'])
        # an entry without its run or packet never counts (granted used to read the verdict alone)
        for bad in ({'verdict': 'PASS'}, {'run': 'r', 'verdict': 'PASS'}, {'packet': 'v6mp-3a3c205', 'verdict': 'PASS'}):
            rec = dict(grant('SMALL_PC_MEASURED'), **{'M6n-1': bad})
            self.assertEqual(proof_gates.missing('SMALL_PC_MEASURED', rec), ['M6n-1'])

    def test_a_pass_counts_only_from_the_packet_that_registers_the_row(self):
        known = {r for g in proof_gates.GATES.values() for r in g['rows']}
        # turbo:freeze (30 Nov 2026): Turbo's rows are registered too (v6tp), so every row of every gate names its packet
        self.assertEqual(known - set(proof_gates.REGISTERED_IN), set())
        self.assertLessEqual(set(proof_gates.REGISTERED_IN), known)
        rec = dict(grant('SMALL_PC_MEASURED'), **{'M6n-1': {'run': 'r', 'packet': 'v6mp-am1-2ee00ef', 'verdict': 'PASS'}})
        self.assertEqual(proof_gates.missing('SMALL_PC_MEASURED', rec), ['M6n-1'])
        self.assertTrue(proof_gates.record_problems(rec))

    def test_a_judged_row_needs_its_blind_tally(self):
        self.assertEqual(set(proof_gates.JUDGED), {'B4-2', 'U-2J', 'PT3', 'PT4', 'PT6'})
        rec = grant('FULLER_PLAN_PROVEN')
        self.assertTrue(proof_gates.granted('FULLER_PLAN_PROVEN', rec))
        rec['U-2J'] = {k: v for k, v in rec['U-2J'].items() if k != 'blind_tally'}
        self.assertEqual(proof_gates.missing('FULLER_PLAN_PROVEN', rec), ['U-2J'])


class BoltFourTimesIsJudged(unittest.TestCase):
    """engine-check: Bolt 4x could flip on memory, graph and time marks alone (B4-1 registered no quality decision).
    """

    def test_b4_1_is_withdrawn_and_no_pass_of_it_counts(self):
        self.assertIn('B4-1', proof_gates.WITHDRAWN)
        self.assertNotIn('B4-1', {r for g in proof_gates.GATES.values() for r in g['rows']})
        old = {'B4-1': {'run': 'r', 'packet': 'v6mp-am1-2ee00ef', 'verdict': 'PASS'}}
        self.assertTrue(proof_gates.record_problems(old))
        rec = dict(grant('BOLT_4X_PROVEN'), **old)
        rec.pop('B4-2')
        self.assertFalse(proof_gates.granted('BOLT_4X_PROVEN', rec))

    def test_the_lead_confirmed_the_bar_so_a_pass_of_b4_2_counts(self):
        # UNREGISTERED), so a passing B4-2 with its tally now counts toward BOLT_4X_PROVEN and EVERY_PLAN_PROVEN.
        self.assertNotIn('B4-2', proof_gates.UNREGISTERED)
        with mock.patch.object(build_channel, 'CHANNEL', 'release'), mock.patch.object(engine_options, 'BOLT_4X_PROVEN', True), \
                mock.patch.object(executor, 'EVERY_PLAN_PROVEN', True), \
                mock.patch.dict(proof_gates.PASSED, dict(grant('BOLT_4X_PROVEN'), **grant('EVERY_PLAN_PROVEN'))):
            self.assertTrue(engine_options.bolt_4x_on())
            self.assertTrue(executor.every_plan_proven())
        with mock.patch.object(build_channel, 'CHANNEL', 'release'), mock.patch.object(engine_options, 'BOLT_4X_PROVEN', True):
            self.assertFalse(engine_options.bolt_4x_on())                 # no row has passed: still off
            self.assertEqual(engine_options.bolt_max_factor(), 2)

    def test_b4_2_needs_its_blind_tally(self):
        with registered('BOLT_4X_PROVEN'):
            rec = grant('BOLT_4X_PROVEN')
            self.assertTrue(proof_gates.granted('BOLT_4X_PROVEN', rec))
            rec['B4-2'] = {k: v for k, v in rec['B4-2'].items() if k != 'blind_tally'}
            self.assertEqual(proof_gates.missing('BOLT_4X_PROVEN', rec), ['B4-2'])


class TheSwitchesReadTheirGate(unittest.TestCase):
    def test_a_constant_alone_moves_nothing_in_a_release_build(self):
        for name, (mod, read, env) in READERS.items():
            held = [r for r in proof_gates.rows(name) if r in proof_gates.UNREGISTERED]
            with mock.patch.object(build_channel, 'CHANNEL', 'release'), mock.patch.object(mod, name, True), \
                    mock.patch.dict(os.environ, {env: ''} if env else {}), no_rulings():
                self.assertFalse(read(), name)
                with mock.patch.dict(proof_gates.PASSED, grant(name)):
                    self.assertEqual(read(), not held, name)           # a row held back never counts
                    with registered(name):
                        self.assertTrue(read(), name)

    def test_a_record_alone_moves_nothing(self):
        for name, (mod, read, env) in READERS.items():
            with mock.patch.object(build_channel, 'CHANNEL', 'release'), mock.patch.dict(proof_gates.PASSED, grant(name)), \
                    mock.patch.object(mod, name, False):
                self.assertFalse(read(), name)

    def test_a_developer_build_proof_switch_runs_the_path_for_its_proof(self):
        for name, (mod, read, env) in READERS.items():
            if env is None:
                continue
            with mock.patch.object(build_channel, 'CHANNEL', 'dev'), mock.patch.dict(os.environ, {env: '1'}):
                self.assertTrue(read(), name)

    def test_the_halo_switch_is_listed_only_through_its_gate_or_the_owner_s_ruling(self):
        with mock.patch.object(build_channel, 'CHANNEL', 'release'):
            self.assertTrue(ui_facts.halo_listed())
            with mock.patch.object(engine_options, 'HALO_REDUCTION_PORTED', False):
                self.assertFalse(ui_facts.halo_listed())            # the ruling alone moves nothing
            with no_rulings():
                self.assertFalse(ui_facts.halo_listed())
                with mock.patch.object(engine_options, 'HALO_REDUCTION_PORTED', True):
                    self.assertFalse(ui_facts.halo_listed())
                    with mock.patch.dict(proof_gates.PASSED, grant('HALO_REDUCTION_PORTED')):
                        self.assertTrue(ui_facts.halo_listed())
        with mock.patch.object(build_channel, 'CHANNEL', 'dev'), mock.patch.dict(os.environ, {'CU_HALO_REDUCTION': '1'}):
            self.assertTrue(ui_facts.halo_listed())


if __name__ == '__main__':
    unittest.main()
