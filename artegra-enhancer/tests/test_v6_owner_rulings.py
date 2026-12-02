"""The rulings for v6 (engine/proof_gates.OWNER_RULINGS). Two switches are on by a ruling
although their rows did not pass, and nothing else:

- TURBO_PROVEN: Turbo is offered as built; Bolt stays at 2x. Its rows read PT1 and PT2
  PASS, PT3-PT6 FAIL (packet v6tp-9cbaf46).
- HALO_REDUCTION_PORTED: off by default. Its rows are not proven.

A ruling is never a pass: PASSED stays empty and every row keeps its reading. TURBO_HALO_PROVEN (PT3-H failed), BOLT_4X_PROVEN
and every other switch stay off. A ruling counts only with its constant set; the record is read from engine/proof_gates.py
alone, so no environment variable adds one, in a release build or a developer build. CPU only, no service."""
import importlib
import os
import subprocess
import sys
import unittest
from pathlib import Path
from types import MappingProxyType
from unittest import mock

from engine import executor, proof_gates
from service import build_channel, engine_options, ui_facts

ROOT = Path(__file__).resolve().parents[1]
RULED = {'TURBO_PROVEN', 'HALO_REDUCTION_PORTED'}
# every switch's reader in a release build (tests/test_v6_proof_gates.READERS)
READERS = {
    'EVERY_PLAN_PROVEN': engine_options.bes_every_plan_on,
    'HALO_REDUCTION_PORTED': engine_options.halo_ported,
    'SPEED_PORT_PROVEN': engine_options.speed_port_on,
    'SPEED_BALANCED_PROVEN': engine_options.speed_balanced_on,
    'SPEED_MULTI_PROVEN': engine_options.speed_multi_on,
    'TURBO_PROVEN': engine_options.turbo_proven,
    'TURBO_HALO_PROVEN': engine_options.turbo_halo_on,
    'SMALL_PC_MEASURED': engine_options.small_pc_measured,
    'FULLER_PLAN_PROVEN': engine_options.fuller_plan_on,
    'BOLT_4X_PROVEN': engine_options.bolt_4x_on,
}


class TheRecord(unittest.TestCase):
    def test_it_grants_exactly_turbo_and_halo_reduction(self):
        self.assertEqual(set(proof_gates.OWNER_RULINGS), RULED)
        self.assertEqual({s for s in proof_gates.GATES if proof_gates.ruled(s)}, RULED)
        for s in ('TURBO_HALO_PROVEN', 'BOLT_4X_PROVEN', 'EVERY_PLAN_PROVEN', 'FULLER_PLAN_PROVEN', 'SMALL_PC_MEASURED',
                  'SPEED_PORT_PROVEN', 'SPEED_BALANCED_PROVEN', 'SPEED_MULTI_PROVEN', 'TURBO_BALANCED_PROVEN'):
            self.assertFalse(proof_gates.ruled(s), s)
        self.assertEqual(proof_gates.ruling_problems(), [])

    def test_each_entry_names_the_decision_neutrally_and_records_the_rows_as_they_read(self):
        t, h = proof_gates.OWNER_RULINGS['TURBO_PROVEN'], proof_gates.OWNER_RULINGS['HALO_REDUCTION_PORTED']
        for r in (t, h):
            self.assertNotIn('words', r)                                    # no verbatim words in the shipped record
            self.assertTrue(r['decision'], r)
            self.assertNotIn('"', r['decision'])
        self.assertIn('Turbo is offered', t['decision'])
        self.assertIn('Bolt stays at 2x', t['decision'])
        self.assertIn('off by default', h['decision'])
        self.assertEqual((t['date'], h['date']), ('2026-12-01', '2026-12-01'))
        self.assertEqual(t['packet'], ('v6tp-9cbaf46',))
        self.assertEqual((t['rows_passed'], t['rows_not_passed']), (('PT1', 'PT2'), ('PT3', 'PT4', 'PT5', 'PT6')))
        self.assertEqual(h['rows_passed'], ())
        self.assertEqual(set(h['rows_not_passed']), set(proof_gates.rows('HALO_REDUCTION_PORTED')))
        for r in (t, h):
            self.assertTrue(r['what_it_waives'] and r['rows_read'])
        self.assertIn('TURBO_HALO_PROVEN', t['what_it_waives'])
        self.assertIn('BOLT_4X_PROVEN', t['what_it_waives'])
        self.assertIn('off by default', h['what_it_waives'])

    def test_the_record_cannot_be_changed_in_place(self):
        with self.assertRaises(TypeError):
            proof_gates.OWNER_RULINGS['BOLT_4X_PROVEN'] = {}          # read-only: a ruling is added only by a commit here
        with self.assertRaises(TypeError):
            proof_gates.OWNER_RULINGS['TURBO_PROVEN']['decision'] = 'x'

    def test_a_ruling_is_never_a_pass(self):
        self.assertEqual(proof_gates.PASSED, {})
        self.assertEqual(proof_gates.record_problems(), [])
        for s in proof_gates.GATES:
            self.assertFalse(proof_gates.granted(s), s)
        self.assertEqual(proof_gates.missing('TURBO_PROVEN'), list(proof_gates.rows('TURBO_PROVEN')))
        self.assertEqual(proof_gates.missing('HALO_REDUCTION_PORTED'), list(proof_gates.rows('HALO_REDUCTION_PORTED')))
        self.assertEqual(proof_gates.missing('TURBO_HALO_PROVEN'), ['PT3-H'])


class TheSwitches(unittest.TestCase):
    def test_in_a_release_build_only_the_two_ruled_switches_are_on(self):
        with mock.patch.object(build_channel, 'CHANNEL', 'release'):
            on = {s for s, read in READERS.items() if read()}
        self.assertEqual(on, RULED)
        self.assertIs(engine_options.TURBO_PROVEN, True)
        self.assertIs(engine_options.HALO_REDUCTION_PORTED, True)
        for name, g in proof_gates.GATES.items():
            if name in RULED:
                continue
            mod = importlib.import_module(g['where'][:-3].replace('/', '.'))
            self.assertIs(getattr(mod, name), False, name)
        self.assertFalse(executor.every_plan_proven())

    def test_a_ruling_alone_moves_nothing_and_neither_does_its_constant_alone(self):
        with mock.patch.object(build_channel, 'CHANNEL', 'release'):
            for name in RULED:
                with mock.patch.object(engine_options, name, False):
                    self.assertFalse(READERS[name](), name)            # the ruling without its constant
                with mock.patch.object(proof_gates, 'OWNER_RULINGS', MappingProxyType({})):
                    self.assertFalse(READERS[name](), name)            # the constant without the ruling (PASSED empty)
            for name in set(READERS) - RULED:
                mod = executor if name in ('EVERY_PLAN_PROVEN', 'FULLER_PLAN_PROVEN') else engine_options
                with mock.patch.object(mod, name, True):
                    self.assertFalse(READERS[name](), name)            # no ruling: a constant alone stays off

    def test_no_environment_variable_adds_a_ruling_or_turns_a_switch_on_in_a_release_build(self):
        every = {e: '1' for e in engine_options.PROOF_SWITCHES}
        every.update({'CU_OWNER_RULINGS': 'BOLT_4X_PROVEN,TURBO_HALO_PROVEN', 'CU_FAKE_HALO': '1', 'CU_BOLT_4X': '1'})
        with mock.patch.object(build_channel, 'CHANNEL', 'release'), mock.patch.dict(os.environ, every):
            self.assertEqual({s for s, read in READERS.items() if read()}, RULED)
        with mock.patch.object(build_channel, 'CHANNEL', 'release'), \
                mock.patch.dict(os.environ, {e: '0' for e in engine_options.PROOF_SWITCHES}):
            self.assertEqual({s for s, read in READERS.items() if read()}, RULED)   # nor turns a ruled one off
        # a fresh interpreter with those variables set reads the same record
        code = ('from engine import proof_gates; from service import engine_options as E; '
                'print(sorted(proof_gates.OWNER_RULINGS), E.bolt_4x_on(), E.turbo_halo_on(), E.speed_port_on())')
        env = dict(os.environ, **every, PYTHONPATH=str(ROOT))
        out = subprocess.run([sys.executable, '-B', '-c', code], cwd=str(ROOT), env=env, capture_output=True, text=True,
                             timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "['HALO_REDUCTION_PORTED', 'TURBO_PROVEN'] False False False")

    def test_turbo_is_offered_and_halo_reduction_stays_withheld_from_turbo_images(self):
        with mock.patch.object(build_channel, 'CHANNEL', 'release'):
            info = engine_options.turbo_info(files_ok=True)
            self.assertTrue(info['available'])
            self.assertEqual((info['looks'], info['max_factor']), (['Default'], 2))
            self.assertNotIn('halo', info)                            # the window reads the absent fact as off
            self.assertFalse(engine_options.turbo_halo_on())
            # a Turbo plan asked for with the option is the plan without it (the service runs it without, with its note)
            self.assertEqual(engine_options.turbo_plan(1200, 800, 2, 59.0, halo=True).to_dict(),
                             engine_options.turbo_plan(1200, 800, 2, 59.0).to_dict())
            self.assertFalse(engine_options.bolt_4x_on())
            self.assertEqual(engine_options.fast_info()['max_factor'], 2)   # Bolt stays at 2x

    def test_halo_reduction_is_listed_off_by_default(self):
        with mock.patch.object(build_channel, 'CHANNEL', 'release'):
            self.assertTrue(ui_facts.halo_listed())
            control = ui_facts.halo_control()
            self.assertIs(control['default'], False)
            self.assertEqual(control['label'], 'Halo Reduction (beta)')
            self.assertIn('halo_reduction', ui_facts.controls_answer({'modes': []}))


if __name__ == '__main__':
    unittest.main()
