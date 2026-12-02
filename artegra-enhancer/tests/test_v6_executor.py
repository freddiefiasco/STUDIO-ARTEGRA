"""
rather than one per class): one switch makes the Large-image engine the executor of every plan 5.0.1 makes, with the classic
executor as the fallback wherever the Large-image engine cannot run the plan here. The switch is off until v6's registered
blind comparison; with it off every plan is 5.0.2's (the identity tests' G0a and G0b hold). Sizes only; no image is read."""
import os
import unittest
from unittest import mock

from engine import banded_plan as B
from engine import executor, planner
from service import build_channel, engine_options

CAPS = {'pc32': 29.2, 'pc48': 45.2, 'pc64': 59.0, 'ws128': 122.2}
SIZES = [(1200, 800), (1280, 1600), (2048, 2048), (2560, 1440), (3500, 2188), (2800, 3500), (512, 512), (777, 1600)]


def bxf():
    return mock.patch.object(B, 'BXF_AVAILABLE', True)


def stages(p):
    return [(s.factor, s.supersample, tuple(s.input_size), tuple(s.padded_size), tuple(s.render_size),
             tuple(s.output_size)) for s in p.stages]


class TheSwitchIsOffUntilV6sProof(unittest.TestCase):
    def test_the_flag_is_off_and_names_its_proof(self):
        self.assertFalse(executor.EVERY_PLAN_PROVEN)
        self.assertIn('blind comparison', executor.EVERY_PLAN_SOURCE)
        self.assertFalse(engine_options.bes_every_plan_on())

    def test_off_every_plan_is_5_0_2s(self):
        for w, h in SIZES:
            for f in (2, 4, 6, 8):
                for cap in CAPS.values():
                    a = planner.plan(w, h, f, ram_cap_gb=cap)
                    b = planner.plan_502(w, h, f, ram_cap_gb=cap)
                    self.assertEqual(a.to_dict(), b.to_dict(), (w, h, f, cap))
                    self.assertNotIn('fallback', a.to_dict())

    def test_a_release_build_never_reads_the_proof_switch(self):
        with mock.patch.object(build_channel, 'CHANNEL', 'release'), mock.patch.dict(os.environ, {'CU_BES_EVERY_PLAN': '1'}):
            self.assertFalse(engine_options.bes_every_plan_on())
        with mock.patch.object(build_channel, 'CHANNEL', 'dev'), mock.patch.dict(os.environ, {'CU_BES_EVERY_PLAN': '1'}):
            self.assertTrue(engine_options.bes_every_plan_on())
        with mock.patch.object(build_channel, 'CHANNEL', 'dev'), mock.patch.dict(os.environ, {'CU_BES_EVERY_PLAN': '0'}), \
                mock.patch.object(executor, 'EVERY_PLAN_PROVEN', True):
            self.assertFalse(engine_options.bes_every_plan_on())


class OnTheLargeImageEngineRunsThePlan5_0_1Makes(unittest.TestCase):
    def test_same_stages_and_every_classic_value_only_the_executor_moves(self):
        moved = 0
        with bxf():
            for w, h in SIZES:
                for f in (2, 4):
                    for name in ('pc64', 'ws128'):
                        cap = CAPS[name]
                        classic = planner.plan_502(w, h, f, ram_cap_gb=cap)
                        p = planner.plan(w, h, f, ram_cap_gb=cap, replace=True)
                        if not (classic.ok and classic.engine == 'classic' and classic.peak_ram_gb <= cap):
                            self.assertEqual(p.to_dict(), classic.to_dict(), (w, h, f, name))   # 5.0.2's routing stands
                            continue
                        # a plan 5.0.1 lightened for memory runs unlightened when the Large-image engine fits it:
                        # the stages 5.0.1 makes with the memory to spare, every classic value of them
                        unlightened = p.engine == 'banded' and p.banded.get('replace_plan') == 'unlightened'
                        want = stages(planner.plan_501(w, h, f)) if unlightened else stages(classic)
                        self.assertTrue(classic.ram_limited or not unlightened, (w, h, f, name))
                        self.assertEqual(stages(p), want, (w, h, f, name))
                        self.assertEqual((p.factor, tuple(p.input_size), tuple(p.output_size)),
                                         (classic.factor, tuple(classic.input_size), tuple(classic.output_size)))
                        if p.engine == 'banded':
                            moved += 1
                            self.assertTrue(executor.is_replace(p.to_dict()))
                            self.assertIs(p.banded['forced'], False)
                            self.assertEqual(p.banded['mode'], 'redux')
                            self.assertIn(p.banded['replace_plan'], ('forced', 'unlightened'))     # 'fuller' has its own switch
                            self.assertEqual(p.classic_plan.to_dict(), classic.to_dict())
                        else:
                            self.assertIn(p.fallback, executor.FALLBACKS, (w, h, f, name))
        self.assertGreater(moved, 4)

    def test_a_replace_stage_is_said_at_no_less_than_the_classic_stages_time_times_the_measured_ratio(self):
        with bxf():
            for w, h, f in ((3500, 2188, 2), (1280, 1600, 4), (1200, 800, 4)):
                classic = planner.plan_502(w, h, f, ram_cap_gb=CAPS['pc64'])
                p = planner.plan(w, h, f, ram_cap_gb=CAPS['pc64'], replace=True)
                self.assertEqual(p.engine, 'banded')
                for s, c in zip(p.stages, classic.stages):
                    self.assertGreaterEqual(s.minutes, round(c.minutes * executor.BES_STAGE_TIME_RATIO, 1) - 0.05)
                self.assertEqual(p.minutes, round(sum(s.minutes for s in p.stages), 1))
        self.assertEqual(executor.BES_STAGE_TIME_RATIO, 1.31)

    def test_admission_with_the_switch_on_is_admission_with_it_off(self):
        with bxf():
            for w, h in SIZES:
                for f in (2, 4, 6, 8):
                    for cap in CAPS.values():
                        a = planner.plan_502(w, h, f, ram_cap_gb=cap)
                        b = planner.plan(w, h, f, ram_cap_gb=cap, replace=True)
                        self.assertEqual(a.ok and a.peak_ram_gb <= cap, b.ok and b.peak_ram_gb <= cap, (w, h, f, cap))

    def test_a_plan_5_0_1_lightens_is_taken_with_its_lightened_stages(self):
        with bxf():
            classic = planner.plan_502(2800, 3500, 2, ram_cap_gb=CAPS['pc64'])
            self.assertTrue(classic.ok and classic.stages[0].supersample < 2.0)
            p = planner.plan(2800, 3500, 2, ram_cap_gb=CAPS['pc64'], replace=True)
            self.assertEqual(stages(p), stages(classic))


class TheFallbackNeverRefusesAPlan5_0_1Runs(unittest.TestCase):
    def assert_classic(self, p, classic, why):
        self.assertEqual(p.engine, 'classic')
        self.assertEqual(p.fallback, why)
        d = p.to_dict()
        self.assertEqual(d['fallback'], why)
        d.pop('fallback'), d.pop('fallback_detail', None)
        self.assertEqual(d, classic.to_dict())

    def test_a_32_gb_pc_has_no_large_image_class(self):
        classic = planner.plan_502(1200, 800, 2, ram_cap_gb=CAPS['pc32'])
        self.assertTrue(classic.ok)
        self.assert_classic(planner.plan(1200, 800, 2, ram_cap_gb=CAPS['pc32'], replace=True), classic, 'no_class')

    def test_bolt_keeps_the_classic_executor_until_banded_bolt_is_proven(self):
        self.assertFalse(B.BOLT_BANDED)
        classic = planner.plan_502(3500, 2188, 2, ram_cap_gb=CAPS['pc64'])
        with bxf():
            p = planner.plan(3500, 2188, 2, ram_cap_gb=CAPS['pc64'], replace=True, mode='fast')
        self.assert_classic(p, classic, 'bolt_not_proven')

    def test_turbo_and_unknown_modes_keep_the_classic_executor(self):
        classic = planner.plan_502(2048, 2048, 2, ram_cap_gb=CAPS['pc64'])
        for mode in ('turbo', 'nonsense'):
            self.assert_classic(planner.plan(2048, 2048, 2, ram_cap_gb=CAPS['pc64'], replace=True, mode=mode),
                                classic, 'mode')

    def test_above_the_classes_proven_size(self):
        classic = planner.plan_502(3500, 2188, 2, ram_cap_gb=CAPS['pc64'])
        with bxf(), mock.patch.dict(B.BANDED_PROVEN_MP, {k: 1.0 for k in B.BANDED_PROVEN_MP}):
            p = planner.plan(3500, 2188, 2, ram_cap_gb=CAPS['pc64'], replace=True)
        self.assert_classic(p, classic, 'above_proven')

    def test_a_forced_plan_the_large_image_planner_refuses(self):
        classic = planner.plan_502(200, 200, 2, ram_cap_gb=CAPS['pc64'])           # a one-window canvas (render 800 px)
        with bxf():
            p = planner.plan(200, 200, 2, ram_cap_gb=CAPS['pc64'], replace=True)
        self.assert_classic(p, classic, 'forced_refused')
        self.assertTrue(p.fallback_detail)

    def test_refusals_and_large_image_plans_are_5_0_2s(self):
        with bxf():
            for w, h, f, cap in ((3500, 2188, 4, CAPS['pc64']), (2800, 3500, 8, CAPS['pc64']), (64, 64, 2, CAPS['pc64'])):
                a = planner.plan(w, h, f, ram_cap_gb=cap, replace=True)
                b = planner.plan_502(w, h, f, ram_cap_gb=cap)
                if not (b.ok and b.engine == 'classic' and b.peak_ram_gb <= cap):
                    self.assertEqual(a.to_dict(), b.to_dict(), (w, h, f))

    def test_every_fallback_has_plain_words(self):
        for k, text in executor.FALLBACKS.items():
            self.assertTrue(text and text == text.strip() and not text.endswith('.'), k)
        with self.assertRaises(ValueError):
            executor.fallback(planner.plan_502(2048, 2048, 2, ram_cap_gb=59.0), 'made_up')


class TheServiceChecksFallBackToo(unittest.TestCase):
    """service/runner.Runner._planned: the graphics-memory, physical-memory, work-drive and processor checks of a
    Large-image start turn a REPLACE plan back into its classic plan (never a refusal)."""

    def runner(self, problem):
        from service.runner import Runner
        r = Runner.__new__(Runner)
        r._replace_problem = lambda plan, params=None, mode=None: problem
        return r

    def test_each_service_cause(self):
        rec = {'width': 3500, 'height': 2188}
        classic = planner.plan_502(3500, 2188, 2, ram_cap_gb=CAPS['pc64'])
        with bxf(), mock.patch.object(engine_options, 'bes_every_plan_on', lambda: True):
            ran = self.runner(None)._planned(rec, 2, CAPS['pc64'])
            self.assertEqual(ran.engine, 'banded')
            for why in ('graphics_memory', 'physical_memory', 'work_disk', 'processor_check'):
                p = self.runner(why)._planned(rec, 2, CAPS['pc64'])
                self.assertEqual((p.engine, p.fallback), ('classic', why))
                self.assertEqual(stages(p), stages(classic))

    def test_off_the_runner_plans_as_5_0_2(self):
        rec = {'width': 3500, 'height': 2188}
        p = self.runner('graphics_memory')._planned(rec, 2, CAPS['pc64'])
        self.assertEqual(p.to_dict(), planner.plan_502(3500, 2188, 2, ram_cap_gb=CAPS['pc64']).to_dict())


if __name__ == '__main__':
    unittest.main()


class TheFakeEnginesAnyFaultIsAnImages(unittest.TestCase):
    """5.0.2 times a card of 24 GiB or less with its own prompt before the card's first image (service/card_factor.py). A
    fake-engine fault meant for 'any prompt' is an image's (the early interface walks inject one), never that prompt's."""

    def test_the_card_timing_prompt_never_takes_an_any_fault(self):
        from service import card_factor, fake_comfy
        self.assertEqual(fake_comfy.CARD_TIMING_PREFIX, card_factor.CAL_PREFIX)
        f = fake_comfy.FakeComfy.__new__(fake_comfy.FakeComfy)
        f.faults, f.fault_dir = fake_comfy.parse_faults('oom'), None
        fake_comfy._fired_memory.discard('oom@any')
        self.assertIsNone(f._take_fault(('oom',), 0, card_factor.CAL_PREFIX + '_0123456789ab'))
        self.assertEqual(f._take_fault(('oom',), 0, 'cu_j1_i1_s0'), 'oom')
        fake_comfy._fired_memory.discard('oom@any')
