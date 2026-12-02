"""v6 Bolt at 4x (v6 may prove Bolt at 4x and ship it once proven):
Bolt's recipe (engine/fast_recipe.py, 5.0.1's, frozen: one 2x stage at supersample 2) on each 2x stage of a 4x plan, only
where both stages run at supersample 2, on the classic executor, behind engine_options.BOLT_4X_PROVEN and its gate's row
B4-2 and B4-32 (v6b:engine-fix: B4-1 is withdrawn; CU_BOLT_4X for the proof runs, developer builds only). Written with the
code (not before it), and shown red
against the tree before it (5 of 6 failed). No GPU.

- off (the shipped state): every answer is the one made before Bolt 4x existed: Bolt's largest scale 2, 4x refused for its
  scale in the same words, the same times;
- the switch is read in developer builds only, and the constant alone moves nothing (its gate);
- on: 4x plans whose two stages run at supersample 2 are Bolt's; a 4x plan with a lighter stage is refused for its size, in
  words that name both figures; 6x and 8x stay Redux's; 2x is unchanged;
- the first pass of Bolt 4x is Bolt 2x's own graph for the same input, parameters and seed (the same stage, the same
  stage parameters); the second is the recipe's graph for its own input, with the second stage's seed;
- the time: the first stage at the measured Bolt factor, the later one at Redux's (no Bolt factor is measured for it).
"""
import json
import os
import unittest
from unittest import mock

from engine import controls, fast_recipe, planner, proof_gates
from service import build_channel, engine_options as E


def bolt4x(on=True):
    """A developer build with CU_BOLT_4X set to on (1) or off (0)."""
    return [mock.patch.object(build_channel, 'CHANNEL', 'dev'), mock.patch.dict(os.environ, {'CU_BOLT_4X': '1' if on else '0'})]


class On(unittest.TestCase):
    def setUp(self):
        for p in bolt4x(True):
            p.start()
            self.addCleanup(p.stop)


class Off(unittest.TestCase):
    def test_off_bolts_largest_scale_is_2_and_4x_is_refused_in_the_same_words(self):
        self.assertFalse(E.bolt_4x_on())
        self.assertEqual(E.bolt_max_factor(), 2)
        self.assertEqual(E.fast_info()['max_factor'], 2)
        p4 = planner.plan(1200, 800, 4, ram_cap_gb=59.0)
        self.assertEqual(E.fast_plan_refusal(p4), 'scale')
        r = E.fast_refusal({'mode': 'fast', 'scale': 4}, E.fast_info())
        self.assertEqual(r, ('scale', 'Bolt upscales 2× only. Choose Redux for 4× and above.'))
        self.assertEqual(E.fast_refusal_text('size'), E.FAST_REFUSALS['size'])
        self.assertIsNone(E.fast_max_mp_4x())
        p2 = planner.plan(1200, 800, 2, ram_cap_gb=59.0)
        self.assertEqual(E.fast_eta(p2), E.eta_factor(mode='fast'))
        self.assertIsNone(E.fast_stage_factors(p2))
        self.assertNotIn('stage_factors', E.run_info('fast', plan=p2))
        self.assertEqual(E.run_info('fast', plan=p2)['factor'], E.eta_factor(mode='fast'))
        fi = E.finish_info(10.0, fast_available=True, plan=p4)
        self.assertIsNone(fi['fast'])
        self.assertEqual(fi['fast_refusal'], {'reason': 'scale', 'message': E.FAST_REFUSALS['scale']})

    def test_the_release_build_ignores_the_switch_and_the_constant_alone_moves_nothing(self):
        with mock.patch.dict(os.environ, {'CU_BOLT_4X': '1'}), mock.patch.object(build_channel, 'CHANNEL', 'release'):
            self.assertFalse(E.bolt_4x_on())
            with mock.patch.object(E, 'BOLT_4X_PROVEN', True):
                self.assertFalse(E.bolt_4x_on())                       # no row of its gate has passed
                from tests.proof_grant import grant, registered
                with mock.patch.dict(proof_gates.PASSED, grant('BOLT_4X_PROVEN')):
                    self.assertTrue(E.bolt_4x_on())
        self.assertEqual(proof_gates.rows('BOLT_4X_PROVEN'), ('B4-2', 'B4-32'))
        self.assertIn('B4-2', proof_gates.rows('EVERY_PLAN_PROVEN'))
        self.assertNotIn('B4-2', proof_gates.UNREGISTERED)
        self.assertIn('B4-1', proof_gates.WITHDRAWN)
        self.assertIn('CU_BOLT_4X', E.PROOF_SWITCHES)


class TheSwitchOn(On):
    def test_4x_plans_at_supersample_2_are_bolts_and_others_are_refused_plainly(self):
        self.assertTrue(E.bolt_4x_on())
        self.assertEqual(E.bolt_max_factor(), 4)
        self.assertEqual(E.fast_info()['max_factor'], 4)
        p = planner.plan(1200, 800, 4, ram_cap_gb=59.0)
        self.assertEqual([float(s.supersample) for s in p.stages], [2.0, 2.0])
        self.assertIsNone(E.fast_plan_refusal(p))
        self.assertIsNone(E.fast_refusal({'mode': 'fast', 'scale': 4}, E.fast_info(), p))
        big = planner.plan(2000, 1500, 4, ram_cap_gb=122.2)            # 3 MP: the second stage is lighter than 2
        self.assertTrue(big.ok)
        self.assertNotEqual([float(s.supersample) for s in big.stages], [2.0, 2.0])
        self.assertEqual(E.fast_plan_refusal(big), 'size')
        self.assertEqual(E.fast_refusal_text('size'), E.BOLT_4X_REFUSALS['size'])
        self.assertIn('about 2 MP at 4×', E.BOLT_4X_REFUSALS['size'])
        for f in (6, 8):
            pf = planner.plan(800, 600, f, ram_cap_gb=122.2)
            self.assertEqual(E.fast_plan_refusal(pf), 'scale', f)
            self.assertEqual(E.fast_refusal({'mode': 'fast', 'scale': f}, E.fast_info()),
                             ('scale', 'Bolt upscales 2× and 4× only. Choose Redux for 6× and 8×.'))
        p2 = planner.plan(1200, 800, 2, ram_cap_gb=59.0)
        self.assertIsNone(E.fast_plan_refusal(p2))
        self.assertEqual(E.fast_max_mp_4x(), 2.3)

    def test_the_size_limit_is_the_render_cap_of_the_second_stage(self):
        """Every 4x plan Bolt takes renders its second stage at supersample 2 within the caps; the largest such input is
        about 2.3 MP (150 / 8^2), whatever its shape, on a computer with memory to spare."""
        for w, h in ((1200, 800), (1500, 1500), (1910, 1210), (1210, 1910), (2400, 960)):
            p = planner.plan(w, h, 4, ram_cap_gb=122.2)
            full = [float(s.supersample) for s in p.stages] == [2.0, 2.0]
            self.assertEqual(E.fast_plan_refusal(p) is None, full, (w, h))
            if full:
                self.assertLessEqual(p.stages[-1].render_size[0] * p.stages[-1].render_size[1] / 1e6, planner.RENDER_CAP_MP)
                self.assertLessEqual(w * h / 1e6, 2.35)

    def test_the_time_says_the_measured_factor_on_the_first_stage_only(self):
        p = planner.plan(1200, 800, 4, ram_cap_gb=59.0)
        f, later = E.eta_factor(mode='fast'), E.eta_factor(True)
        m = [s.minutes for s in p.stages]
        self.assertEqual(E.fast_eta(p), round((f * m[0] + later * m[1]) / sum(m), 3))
        self.assertGreater(E.fast_eta(p), f)                           # never said faster than measured
        self.assertEqual(E.fast_stage_factors(p), [f, later])
        run = E.run_info('fast', plan=p)
        self.assertEqual(run['factor'], E.fast_eta(p))
        self.assertEqual(run['stage_factors'], [f, later])
        fi = E.finish_info(sum(m), fast_available=True, plan=p)
        self.assertEqual(fi['fast']['factor'], E.fast_eta(p))


class TheGraphs(On):
    def test_the_first_pass_is_bolt_2xs_own_graph_and_the_second_its_recipes(self):
        params, _ = controls.resolve({'seed': 1234})
        p2 = planner.plan(1200, 800, 2, ram_cap_gb=59.0).to_dict()
        p4 = planner.plan(1200, 800, 4, ram_cap_gb=59.0).to_dict()
        keys = ('factor', 'supersample', 'input_size', 'padded_size', 'render_size', 'output_size')
        self.assertEqual({k: p4['stages'][0][k] for k in keys}, {k: p2['stages'][0][k] for k in keys})
        build = lambda st, k: fast_recipe.build('cu_x.png', st['padded_size'][0], st['padded_size'][1],
                                                controls.stage_params(params, k), 'cu_x', f=2, s=2)
        g2, i2 = build(p2['stages'][0], 0)
        g40, i40 = build(p4['stages'][0], 0)
        self.assertEqual(json.dumps(g40, sort_keys=True), json.dumps(g2, sort_keys=True))
        self.assertEqual(i40['fast'], i2['fast'])
        g41, i41 = build(p4['stages'][1], 1)
        self.assertEqual(tuple(i41['output']), tuple(p4['stages'][1]['output_size']))
        self.assertTrue(any(n['class_type'] == 'LoraLoaderModelOnly' for n in g41.values()))
        seeds = lambda g: sorted({n['inputs']['seed'] for n in g.values() if n['class_type'] == 'KSampler'})
        self.assertEqual(seeds(g41), [controls.stage_params(params, 1)['seed']])
        self.assertNotEqual(seeds(g41), seeds(g40))


if __name__ == '__main__':
    unittest.main()
