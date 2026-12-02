"""Halo Reduction (beta) where the classic executor cannot hold its clamp (v6b:engine-fix, engine-check;
the option asked, a classic plan whose last pass has no room for the clamp ran without it, while a smaller computer, whose
classic plan is refused, ran the same image on the Large-image engine with it (151 pairs, 66 cells of engine-check's grid).
Now, with a Large-image class and REPLACE off, such a plan runs on the Large-image engine with the classic plan's own stages
and the clamp on its last pass, where that fits:

- off (no option) every plan is 5.0.2's; with the option the stages, supersamples and sizes are the classic plan's (never a
  lighter or a fuller render) and admission and the largest output are the same as without it (never a refusal);
- Bolt keeps the classic plan (Bolt on the Large-image engine is not proven), and its card is judged on the classic plan;
- tier 3, no machine class, or an output above the class's proven size: the classic plan, the option withheld, as before;
- over engine-check's grid (14 RAM figures, 7 aspects, 2x-8x, the banded finish): a computer with a Large-image class never
  loses the clamp a computer with less memory gets; the cells left are under 40 GiB (no class), where the larger computer's
  fuller supersample leaves no room for the clamp;
- the service's own checks (graphics memory, physical memory, the work drive, the processor check) turn the route back into
  the classic plan with the option withheld, through the service (an 8 GB card; the processor check pending).
Written with the code (not before it). Sizes and synthetic images only; no GPU."""
import collections
import shutil
import threading
import unittest
import uuid
from unittest import mock

from engine import banded_plan as B
from engine import executor, planner
from service import build_channel, engine_options

CELLS = [(1600, 1000, 8, 76.8), (2250, 1406, 4, 59.1), (2250, 1406, 4, 49.5), (4500, 2812, 2, 59.1), (3500, 2188, 2, 53.0)]
RAM = [31.7, 34, 36, 40, 47.1, 52, 56, 61.56, 64, 80, 96, 127.37, 192, 256]
CAPS = [round(r - max(2.5, 0.04 * r), 1) for r in RAM]
ASPECTS = [(16, 10), (4, 5), (1, 1), (3, 2), (16, 9), (2, 3), (21, 9)]
WIDTHS = list(range(400, 2000, 100)) + list(range(2000, 5000, 250)) + list(range(5000, 9600, 500))
DiskUsage = collections.namedtuple('DiskUsage', 'total used free')


def bxf(on=True):
    return mock.patch.object(B, 'BXF_AVAILABLE', on)


def stages(p):
    return [(float(s.factor), float(s.supersample), tuple(s.input_size), tuple(s.padded_size), tuple(s.render_size),
             tuple(s.output_size)) for s in p.stages]


def clamp(p):
    d = p.to_dict()
    return bool(d.get('halo_fix') or (d.get('banded') or {}).get('halo_fix'))


def admitted(p, cap):
    return bool(p.ok) and p.peak_ram_gb <= cap + 1e-9


class TheRoute(unittest.TestCase):
    def test_a_withheld_classic_plan_runs_its_own_stages_on_the_large_image_engine(self):
        with bxf():
            for w, h, f, cap in CELLS:
                off = planner.plan(w, h, f, ram_cap_gb=cap)
                self.assertEqual(off.to_dict(), planner.plan_502(w, h, f, ram_cap_gb=cap).to_dict())
                self.assertEqual((off.engine, off.ok), ('classic', True), (w, h, f, cap))
                withheld = planner.plan_502(w, h, f, ram_cap_gb=cap, halo_reduction=True)
                self.assertIsNotNone(withheld.halo_withheld_gb, (w, h, f, cap))        # no room for the classic clamp
                on = planner.plan(w, h, f, ram_cap_gb=cap, halo_reduction=True)
                c = on.banded or {}
                self.assertEqual(on.engine, 'banded', (w, h, f, cap))
                self.assertEqual((c.get('replace'), c.get('replace_plan'), c.get('forced'), c.get('halo_fix')),
                                 (True, 'halo', False, B.HALO_REDUCTION))
                self.assertEqual(stages(on), stages(off))                              # never lighter, never fuller
                self.assertEqual(on.output_size, off.output_size)
                self.assertLessEqual(on.peak_ram_gb, cap)
                for s, o in zip(on.stages, off.stages):                                # honest time (REPLACE's ratio)
                    self.assertGreaterEqual(s.minutes, round(o.minutes * executor.BES_STAGE_TIME_RATIO, 1) - 0.05)
                self.assertEqual(on.classic_plan.halo_withheld_gb, withheld.halo_withheld_gb)
                self.assertIsNone(on.classic_plan.halo_fix)
                self.assertTrue(executor.is_replace(on))

    def test_bolt_keeps_the_classic_plan_and_its_card_reads_the_classic_plan(self):
        with bxf():
            for w, h, f, cap in CELLS:
                p = planner.plan(w, h, f, ram_cap_gb=cap, halo_reduction=True, mode='fast')
                self.assertEqual(p.engine, 'classic')
                self.assertIsNotNone(p.halo_withheld_gb)
            on = planner.plan(3500, 2188, 2, ram_cap_gb=53.0, halo_reduction=True)
            self.assertEqual(on.engine, 'banded')
            self.assertIsNone(engine_options.fast_plan_refusal(on))     # Bolt 2x at s2 of the classic plan it stands for
            self.assertIsNone(engine_options.fast_plan_refusal(planner.plan(3500, 2188, 2, ram_cap_gb=53.0)))

    def test_never_a_refusal_where_the_route_cannot_run(self):
        with bxf(False):                                                # tier 3: the Large-image clamp needs the banded finish
            p = planner.plan(1600, 1000, 8, ram_cap_gb=76.8, halo_reduction=True)
            self.assertEqual((p.ok, p.engine), (True, 'classic'))
            self.assertIsNotNone(p.halo_withheld_gb)
        with bxf():
            p = planner.plan(1200, 750, 4, ram_cap_gb=33.5, halo_reduction=True)        # no Large-image class
            self.assertEqual((p.ok, p.engine), (True, 'classic'))
            self.assertIsNotNone(p.halo_withheld_gb)
            with mock.patch.object(B, 'class_limit_mp', lambda *a, **k: 1.0):           # above the class's proven size
                p = planner.plan(1600, 1000, 8, ram_cap_gb=76.8, halo_reduction=True)
                self.assertEqual((p.ok, p.engine), (True, 'classic'))
        p = planner.plan(1600, 1000, 8, ram_cap_gb=76.8, halo_reduction=True, render_cap=120.0)
        self.assertEqual(p.engine, 'classic')                           # non-default caps: 5.0.1's planner only

    def test_with_replace_on_the_executor_gives_the_clamp_as_before(self):
        with bxf():
            for w, h, f, cap in CELLS:
                p = planner.plan(w, h, f, ram_cap_gb=cap, halo_reduction=True, replace=True)
                self.assertEqual(p.engine, 'banded')
                self.assertNotEqual((p.banded or {}).get('replace_plan'), 'halo')
                self.assertTrue(clamp(p))


class TheOwnersRuleForTheOption(unittest.TestCase):
    def sweep(self):
        by = {}
        for a, b in ASPECTS:
            for w in WIDTHS:
                h = max(64, round(w * b / a))
                for f in (2, 4, 6, 8):
                    if w * h * f * f > 600e6 and f > 2:
                        continue
                    for cap in CAPS:
                        off = planner.plan(w, h, f, ram_cap_gb=cap)
                        on = planner.plan(w, h, f, ram_cap_gb=cap, halo_reduction=True)
                        by.setdefault((w, h, f), []).append((cap, off, on))
        return by

    def test_a_computer_with_a_large_image_class_never_loses_the_clamp_a_smaller_one_gets(self):
        lost, small = [], []
        with bxf():
            for key, rows in self.sweep().items():
                for i, (cap, off, on) in enumerate(rows):
                    self.assertEqual(admitted(on, cap), admitted(off, cap), (key, cap))      # never a refusal
                    if admitted(on, cap):
                        self.assertEqual(tuple(on.output_size), tuple(off.output_size), (key, cap))
                    if not admitted(on, cap) or clamp(on):
                        continue
                    if any(admitted(o2, c2) and clamp(o2) for c2, _, o2 in rows[:i]):
                        (lost if B.machine_class(cap) is not None else small).append((key, cap))
        self.assertEqual(lost, [])
        # engine-check counted 7 such cells under 40 GiB (no class): the larger computer's fuller supersample has no room
        self.assertLessEqual(len(small), 7, small)
        self.assertTrue(all(cap < 40.0 for _, cap in small))


class TheServiceFallsBack(unittest.TestCase):
    """Runner._planned: the route meets the Large-image start's own checks and falls back to the classic plan, the option
    withheld (never a refusal)."""

    def runner(self, problem):
        from service.runner import Runner
        r = Runner.__new__(Runner)
        r.calls = []
        r._replace_problem = lambda plan, params=None, mode=None: r.calls.append(mode) or problem
        return r

    def test_each_service_cause(self):
        rec = {'width': 1600, 'height': 1000}
        with bxf():
            ran = self.runner(None)._planned(rec, 8, 76.8, halo=True)
            self.assertEqual(((ran.banded or {}).get('replace_plan'), ran.engine), ('halo', 'banded'))
            for why in ('graphics_memory', 'physical_memory', 'work_disk', 'processor_check'):
                p = self.runner(why)._planned(rec, 8, 76.8, halo=True)
                self.assertEqual((p.engine, p.fallback), ('classic', why))
                self.assertIsNotNone(p.halo_withheld_gb)
                self.assertIsNone(p.halo_fix)
            r = self.runner('graphics_memory')
            p = r._planned(rec, 8, 76.8, mode='fast', halo=True)             # Bolt: the classic plan, no check asked
            self.assertEqual((p.engine, r.calls), ('classic', []))
            self.assertNotIn('fallback', p.to_dict())
            off = self.runner('graphics_memory')._planned(rec, 8, 76.8)
            self.assertEqual(off.to_dict(), planner.plan_502(1600, 1000, 8, ram_cap_gb=76.8).to_dict())

    def test_a_forced_developer_job_keeps_5_0_2s_forced_plan_in_its_own_mode(self):
        """dev_force_engine 'banded' with the option on a cell the route takes: the job gets 5.0.2's forced plan of the
        classic stages in its own run mode (Bolt included), exactly as before the route existed, never the Redux route."""
        with bxf(), mock.patch.object(build_channel, 'CHANNEL', 'dev'):
            for (w, h, f, cap) in ((1600, 1000, 8, 76.8), (3500, 2188, 2, 53.0), (3500, 2188, 2, 59.0)):
                classic = planner.plan_502(w, h, f, ram_cap_gb=cap, halo_reduction=True)
                for mode in ('standard', 'fast'):
                    got = self.runner(None)._planned({'width': w, 'height': h}, f, cap, force='banded', mode=mode, halo=True)
                    want = B.plan_forced(planner.plan_502(w, h, f, ram_cap_gb=cap, halo_reduction=True), cap, mode=mode,
                                         halo=True)
                    self.assertEqual(got.to_dict(), want.to_dict(), (w, h, f, cap, mode))
                    self.assertNotEqual((got.banded or {}).get('replace_plan'), 'halo')
                self.assertTrue(classic.ok)


try:
    from tests.test_integ_large_image_job import Base, strip_input
except Exception:                     # pragma: no cover - the service harness is part of the suite
    Base = None


if Base is not None:
    class ThroughTheService(Base):
        """The real checks at submit, on the fake engine (a developer build listing the option): an 80 GB computer (cap
        76.8), 8x of 1600 x 1000. A 32 GB card runs the route; an 8 GB card (no Large-image class for it) and a pending
        processor check turn it back into the classic plan, the option withheld. The work drive is the test's too (512 GiB
        free): the route's planes need about 54 GiB free, more than a CI machine may have, and no job here runs."""
        ram_gb = 80.0

        def submit(self, svc, mid):
            body = {'client_request_id': uuid.uuid4().hex, 'media_ids': [mid], 'output_dir': str(svc.cfg.default_output_dir),
                    'settings': {'scale': 8, 'halo_reduction': True}}
            job, _ = svc.runner.create_job(body)
            return job['items'][0]['plan']

        def setUp(self):
            super().setUp()
            for p in (bxf(), mock.patch.object(build_channel, 'CHANNEL', 'dev'),
                      mock.patch.dict('os.environ', {'CU_HALO_REDUCTION': '1'}),
                      mock.patch.object(shutil, 'disk_usage', lambda path: DiskUsage(1 << 40, 1 << 39, 1 << 39))):
                p.start()
                self.addCleanup(p.stop)

        def test_the_route_and_its_fallbacks(self):
            svc = self.service()
            self.assertEqual(float(svc.settings.get()['ram_cap_gb']), 76.8)
            mid = svc.add(strip_input(self.td / 'in', 'wide.png', 1600, 1000))
            plan = self.submit(svc, mid)
            self.assertEqual(plan.get('engine'), 'banded', plan.get('fallback'))      # a fallback names its cause
            self.assertEqual((plan['engine'], plan['banded']['replace_plan'], plan['banded']['halo_fix']),
                             ('banded', 'halo', 'edge3f'))
            with mock.patch.dict('os.environ', {'CU_FAKE_GPU_MEM_GB': '8'}):
                plan = self.submit(svc, mid)
            self.assertNotIn('engine', plan)
            self.assertEqual(plan['fallback'], 'graphics_memory')
            self.assertIsNotNone(plan['halo_withheld_gb'])
            self.assertNotIn('halo_fix', plan)

            class Pending:
                enabled = True
                ready = threading.Event()
            with mock.patch.object(svc.runner, 'g1u', Pending()), \
                    mock.patch.object(svc.runner, '_g1u_settle', lambda *a, **k: None):
                plan = self.submit(svc, mid)
            self.assertNotIn('engine', plan)
            self.assertEqual(plan['fallback'], 'processor_check')
            self.assertNotIn('halo_fix', plan)


if __name__ == '__main__':
    unittest.main()
