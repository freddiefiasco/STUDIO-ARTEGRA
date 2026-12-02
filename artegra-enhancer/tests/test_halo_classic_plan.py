"""Halo Reduction (beta) on the classic executor: the plan, the graph and the
service. Written with the planner, graph and runner code (not before it). Sizes and synthetic images only; no GPU.

- the planner: with the option off every plan is the one made before the option existed (5.0.1's keys, values and
  stages); with it on a classic plan keeps its stages, supersamples and sizes, carries halo_fix 'edge3f' and its LAST
  stage's dehalo_f (output px per original px), the clamp's memory on that stage's peak and its time in its minutes; where
  the clamp does not fit the cap the plan runs without it and says the figure (halo_withheld_gb), so admission and the
  largest output are the same with the option on and off on every machine, and a larger machine never
  withholds it where a smaller one gives it;
- the graph: apply_halo_reduction leaves a graph without the option the same object; with it, only the finish's inputs
  are added, and for a later pass one LoadImage after every other node (no node renumbered); the threaded finish is
  refused beside it;
- the runner: the last pass only gets it; a later last pass writes its anchor (the bytes: images.halo_anchor) beside
  its input; the notes say nothing when the clamp runs and the figure when it is withheld; a plan with it is not the same
  plan as one without (kept passes are not reused across the option);
- the speed port never runs on a stage with it, and its memory charge is kept when the port is planned;
- the fake engine checks the new inputs as the node does;
- through the service (the in-process fake engine, the listing on as in tests/test_integ_halo_reduction.py): a 2x and a 4x
  classic job run it on their last pass, the 4x with the anchor; with the setting off the prompts are 5.0.1's."""
import json
import unittest
import uuid
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from engine import graph_v5t, planner
from service import engine_options, images, util
from service import runner as R

CAPS = (29.2, 44.6, 52.0, 59.0, 122.2)
SIZES = ((640, 480), (1200, 800), (1280, 1600), (1920, 1080), (2800, 3500), (3500, 2188), (512, 2048))


def grid():
    for w, h in SIZES:
        for f in (2, 4, 6, 8):
            for cap in CAPS:
                yield w, h, f, cap


class ThePlanner(unittest.TestCase):
    def test_off_is_the_plan_made_before_the_option_existed(self):
        for w, h, f, cap in grid():
            a = planner.plan(w, h, f, ram_cap_gb=cap)
            b = planner.plan(w, h, f, ram_cap_gb=cap, halo_reduction=False)
            self.assertEqual(a.to_dict(), b.to_dict())
            d = a.to_dict()
            self.assertNotIn('halo_fix', d)
            self.assertNotIn('halo_withheld_gb', d)
            self.assertFalse(any('dehalo_f' in s for s in d['stages']), (w, h, f, cap))

    def test_on_keeps_the_stages_and_adds_the_clamp_to_the_last_one(self):
        seen = 0
        for w, h, f, cap in grid():
            off = planner.plan(w, h, f, ram_cap_gb=cap)
            on = planner.plan(w, h, f, ram_cap_gb=cap, halo_reduction=True)
            with self.subTest(w=w, h=h, f=f, cap=cap):
                if not (off.ok and off.engine == 'classic' and off.peak_ram_gb <= cap):
                    continue                                         # the classic executor does not run it here
                self.assertTrue(on.ok)
                self.assertEqual(on.engine, 'classic')
                self.assertEqual(on.output_size, off.output_size)
                key = lambda p: [(s.factor, s.supersample, s.input_size, s.padded_size, s.render_size, s.output_size)
                                 for s in p.stages]
                self.assertEqual(key(on), key(off))                  # never a lighter render
                self.assertEqual(on.ram_limited, off.ram_limited)
                last = on.stages[-1]
                out_mp = last.output_size[0] * last.output_size[1] / 1e6
                if on.halo_fix is None:                              # withheld: the clamp does not fit this cap
                    self.assertIsNotNone(on.halo_withheld_gb)
                    self.assertGreater(on.halo_withheld_gb, cap)
                    self.assertEqual(on.peak_ram_gb, off.peak_ram_gb)
                    self.assertEqual(on.minutes, off.minutes)
                    continue
                seen += 1
                self.assertEqual(on.halo_fix, 'edge3f')
                self.assertIsNone(on.halo_withheld_gb)
                self.assertEqual([s.dehalo_f for s in on.stages[:-1]], [None] * (len(on.stages) - 1))
                self.assertAlmostEqual(last.dehalo_f, float(last.factor) * last.input_size[0] / w)
                self.assertAlmostEqual(last.dehalo_f, on.output_size[0] / w, delta=0.05 * f)
                want = round(planner.stage_peak(last) + planner.halo_charge_gb(out_mp), 1)
                self.assertEqual(on.peak_ram_gb, max(off.peak_ram_gb, want))
                self.assertLessEqual(on.peak_ram_gb, cap)
                self.assertGreater(last.minutes, off.stages[-1].minutes)
                self.assertEqual(on.minutes, round(sum(s.minutes for s in on.stages), 1))
                d = on.to_dict()
                self.assertEqual(d['halo_fix'], 'edge3f')
                self.assertEqual(d['stages'][-1]['dehalo_f'], last.dehalo_f)
        self.assertGreater(seen, 40)

    def test_admission_is_the_same_with_the_option_on_and_off_on_every_machine(self):
        """With the banded finish available (a processor a committed finish table covers), every image is admitted with
        """
        from engine import banded_plan
        with mock.patch.object(banded_plan, 'BXF_AVAILABLE', True):
            for w, h, f, cap in grid():
                off = planner.plan(w, h, f, ram_cap_gb=cap)
                on = planner.plan(w, h, f, ram_cap_gb=cap, halo_reduction=True)
                adm = lambda p: bool(p.ok and p.peak_ram_gb <= cap)
                self.assertEqual(adm(on), adm(off), (w, h, f, cap))
                if adm(off):
                    self.assertEqual(on.output_size, off.output_size)

    def test_the_clamp_is_withheld_only_within_its_own_charge_of_the_cap(self):
        """Withheld (never a refusal, never a lighter render) exactly where 5.0.1's last stage plus the clamp's charge is over
        the cap. So on a cap between a plan's peak and that peak plus the charge (about 0.5 GiB for a 30 MP result, under 2
        GiB for any classic plan) the image runs without the clamp and says so, while a slightly smaller cap that gets a
        lighter plan from 5.0.1 anyway runs it (a known narrow band)."""
        w, h = 3500, 2188
        caps = [52.0 + 0.1 * i for i in range(20)]
        given = []
        for cap in caps:
            off = planner.plan(w, h, 2, ram_cap_gb=cap)
            on = planner.plan(w, h, 2, ram_cap_gb=cap, halo_reduction=True)
            self.assertEqual(on.ok and on.peak_ram_gb <= cap, off.ok and off.peak_ram_gb <= cap, cap)
            last = off.stages[-1]
            mp = last.output_size[0] * last.output_size[1] / 1e6
            over = round(planner.stage_peak(last) + planner.halo_charge_gb(mp), 1) > cap
            self.assertEqual(on.halo_fix is None, over, cap)
            self.assertEqual(on.halo_withheld_gb is not None, over, cap)
            given.append(on.halo_fix is not None)
        self.assertIn(True, given)
        self.assertIn(False, given)
        for w_, h_, f, cap in grid():
            off = planner.plan(w_, h_, f, ram_cap_gb=cap)
            if off.ok and off.engine == 'classic' and off.peak_ram_gb <= cap:
                last = off.stages[-1]
                self.assertLess(planner.halo_charge_gb(last.output_size[0] * last.output_size[1] / 1e6), 2.5)

    def test_the_charge_covers_the_measured_rise(self):
        """planner.HALO_CLASSIC_*: the classic whole-image finish's process peak commit rose 3.5-13.9 B per output px
        with the clamp (0.8-50 MP, two scenes, one finish per fresh process, the largest
        """
        for mp, rise_b_per_px in ((0.79, 7.6), (3.15, 9.4), (12.58, 9.2), (28.31, 13.9), (50.33, 13.7)):
            self.assertGreater(planner.halo_charge_gb(mp) * 2 ** 30, rise_b_per_px * mp * 1e6)
        self.assertEqual((planner.HALO_CLASSIC_BASE_GB, planner.HALO_CLASSIC_B_PER_OUTPUT_PX), (0.0625, 16.0))


class TheSpeedPort(unittest.TestCase):
    def test_a_stage_with_the_clamp_never_runs_the_port_and_keeps_its_charge(self):
        p = mock.patch.object(engine_options, 'speed_port_on', lambda: True)
        p.start()
        self.addCleanup(p.stop)
        on = planner.plan(1280, 1600, 4, ram_cap_gb=122.2, halo_reduction=True, speed_port=True)
        self.assertEqual(on.halo_fix, 'edge3f')
        self.assertIs(on.stages[-1].speed, False)
        self.assertIs(on.stages[0].speed, True)
        last = on.stages[-1]
        mp = last.output_size[0] * last.output_size[1] / 1e6
        self.assertGreaterEqual(on.peak_ram_gb, round(planner.stage_peak(last) + planner.halo_charge_gb(mp), 1))
        st = on.to_dict()['stages'][-1]
        self.assertEqual(engine_options.speed_port_for(st)[2], 'halo')


def pass_graph(k=0, n=1):
    g, _ = graph_v5t.build_product('cu_x_s0.png', 1200, 800, {**_params(), 'seed': 1}, 'cu_x_s0', f=2, s=2)
    return g


def _params():
    from engine import controls
    p, _ = controls.resolve({})
    return controls.stage_params(p, 0)


class TheGraph(unittest.TestCase):
    def test_without_the_option_the_graph_is_the_same_object(self):
        g = pass_graph()
        self.assertIs(graph_v5t.apply_halo_reduction(g), g)
        self.assertIs(graph_v5t.apply_halo_reduction(g, None), g)
        with self.assertRaises(ValueError):
            graph_v5t.apply_halo_reduction(g, None, 'a.png', 4.0)

    def test_a_first_pass_gets_the_finish_input_only(self):
        g = pass_graph()
        before = json.dumps(g, sort_keys=True)
        h = graph_v5t.apply_halo_reduction(g, 'edge3f')
        self.assertEqual(json.dumps(g, sort_keys=True), before)       # the built graph is not changed in place
        self.assertEqual(sorted(h), sorted(g))
        diff = [k for k in g if g[k] != h[k]]
        self.assertEqual(len(diff), 1)
        self.assertEqual(h[diff[0]]['class_type'], 'ClaudeV4Finish')
        extra = {k: v for k, v in h[diff[0]]['inputs'].items() if k not in g[diff[0]]['inputs']}
        self.assertEqual(extra, {'dehalo': 'edge3f'})

    def test_a_later_pass_gets_the_anchor_as_a_new_last_node(self):
        g = pass_graph()
        h = graph_v5t.apply_halo_reduction(g, 'edge3f', 'cu_x_s1_anchor.png', 4.0)
        new = [k for k in h if k not in g]
        self.assertEqual(new, [str(max(int(k) for k in g) + 1)])
        self.assertEqual(h[new[0]], {'class_type': 'LoadImage', 'inputs': {'image': 'cu_x_s1_anchor.png'}})
        fin = next(k for k, n in h.items() if n['class_type'] == 'ClaudeV4Finish')
        self.assertEqual(h[fin]['inputs']['anchor'], [new[0], 0])
        self.assertEqual(h[fin]['inputs']['anchor_factor'], 4.0)
        for k in g:
            if k != fin:
                self.assertEqual(g[k], h[k], k)

    def test_the_multi_card_pass_keeps_the_option_and_the_anchor(self):
        """The runner applies the option before add_multigpu (one image over several cards): that post-pass keeps the
        finish's inputs and the anchor node."""
        h = graph_v5t.apply_halo_reduction(pass_graph(), 'edge3f', 'cu_x_s1_anchor.png', 4.0)
        m = graph_v5t.add_multigpu(h, 2)
        fin = [n for n in m.values() if n['class_type'] == 'ClaudeV4Finish']
        self.assertEqual(len(fin), 1)
        inp = fin[0]['inputs']
        self.assertEqual((inp['dehalo'], inp['anchor_factor']), ('edge3f', 4.0))
        self.assertEqual(m[inp['anchor'][0]], {'class_type': 'LoadImage', 'inputs': {'image': 'cu_x_s1_anchor.png'}})

    def test_values_outside_the_set_and_the_threaded_finish_are_refused(self):
        g = pass_graph()
        for args in (('edge3',), ('edge3f', 'a.png', 0.5), ('edge3f', 'a.png', True)):
            with self.assertRaises(ValueError):
                graph_v5t.apply_halo_reduction(g, *args)
        t = graph_v5t.apply_speed_port(g, 4, False)
        with self.assertRaises(ValueError) as cm:
            graph_v5t.apply_halo_reduction(t, 'edge3f')
        self.assertIn('threads', str(cm.exception))


class _W:
    def __init__(self, d):
        self.input_dir = Path(d)


class TheRunner(unittest.TestCase):
    def test_only_the_last_pass_gets_it_and_a_later_one_writes_its_anchor(self):
        import tempfile
        plan = planner.plan(640, 480, 4, ram_cap_gb=59.0, halo_reduction=True).to_dict()
        self.assertEqual(plan['halo_fix'], 'edge3f')
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            rng = np.random.default_rng(1)
            orig = rng.integers(0, 256, (480, 640, 3), dtype=np.uint8)
            Image.fromarray(orig).save(td / 'input.png')
            w = _W(td / 'in')
            w.input_dir.mkdir()
            run = R.Runner.__new__(R.Runner)
            st0, st1 = plan['stages']
            self.assertEqual(R.Runner._classic_halo(run, plan, st0, 0, 2, w, td, 'cu_j_i_s0'), (None, None, None))
            fix, name, f = R.Runner._classic_halo(run, plan, st1, 1, 2, w, td, 'cu_j_i_s1')
            self.assertEqual((fix, name, f), ('edge3f', 'cu_j_i_s1_anchor.png', 4.0))
            got = np.asarray(Image.open(w.input_dir / name).convert('RGB'))
            want = images.pad_reflect(np.asarray(Image.fromarray(orig).resize(tuple(st1['input_size']), Image.BILINEAR)),
                                      tuple(st1['padded_size']))
            self.assertEqual(got.shape, want.shape)
            self.assertEqual(int(np.count_nonzero(got != want)), 0)
            one = planner.plan(640, 480, 2, ram_cap_gb=59.0, halo_reduction=True).to_dict()
            self.assertEqual(R.Runner._classic_halo(run, one, one['stages'][0], 0, 1, w, td, 'cu_j_k_s0'),
                             ('edge3f', None, None))
            off = planner.plan(640, 480, 4, ram_cap_gb=59.0).to_dict()
            self.assertEqual(R.Runner._classic_halo(run, off, off['stages'][1], 1, 2, w, td, 'cu_j_m_s1'),
                             (None, None, None))
            bad = json.loads(json.dumps(plan))
            bad['stages'][1].pop('dehalo_f')
            with self.assertRaises(R.ItemFailure):
                R.Runner._classic_halo(run, bad, bad['stages'][1], 1, 2, w, td, 'cu_j_n_s1')

    def test_the_notes(self):
        on = planner.plan(1280, 1600, 4, ram_cap_gb=59.0, halo_reduction=True)
        self.assertEqual(R.halo_notes(on, {'halo_reduction': True}), [])
        self.assertEqual(R.halo_notes(on.to_dict(), {'halo_reduction': True}), [])
        cap = next(c for c in (52.0 + 0.1 * i for i in range(20))
                   if planner.plan(3500, 2188, 2, ram_cap_gb=c, halo_reduction=True).halo_withheld_gb)
        held = planner.plan(3500, 2188, 2, ram_cap_gb=cap, halo_reduction=True)
        notes = R.halo_notes(held, {'halo_reduction': True})
        self.assertEqual(notes, [R.HALO_MEMORY_NOTE.format(gb=held.halo_withheld_gb)])
        self.assertIn('Halo Reduction (beta) was not applied to this image', notes[0])
        self.assertIn(f'{held.halo_withheld_gb:.0f} GB', notes[0])
        self.assertEqual(R.halo_notes(held, {}), [])

    def test_a_plan_with_the_clamp_is_not_the_same_plan_as_one_without(self):
        on = planner.plan(1280, 1600, 4, ram_cap_gb=59.0, halo_reduction=True).to_dict()
        off = planner.plan(1280, 1600, 4, ram_cap_gb=59.0).to_dict()
        self.assertFalse(util.same_plan(on, off))
        self.assertTrue(util.same_plan(on, json.loads(json.dumps(on))))
        self.assertTrue(util.same_plan(off, json.loads(json.dumps(off))))
        stored = {k: v for k, v in off.items()}                       # a plan stored before the option existed
        self.assertTrue(util.same_plan(stored, planner.plan(1280, 1600, 4, ram_cap_gb=59.0)))


class TheFakeEngine(unittest.TestCase):
    def test_it_checks_the_new_inputs_as_the_node_does(self):
        src = Path(R.__file__).with_name('fake_comfy.py').read_text(encoding='utf8')
        self.assertIn("'dehalo', 'anchor', 'anchor_factor'", src)
        self.assertIn('the anchor', src)


if __name__ == '__main__':
    unittest.main()
