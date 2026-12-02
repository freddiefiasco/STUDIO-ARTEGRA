"""v6: a classic image that starts in a warm engine (one that has already run a classic image) peaked higher in its
first pass than any plan counts (35.7-45.5 GiB measured against 31.6 fresh, engine_options.WARM_STAGE_PEAK_GB). The service
charges that figure when it fits the memory cap with the images running now; otherwise it starts the engine fresh for the
image. On 32 GB and 48 GB PCs every classic image so gets a fresh engine. The rule only ever adds an engine start: an image
5.0.1's admission admits is admitted. The plans themselves are 5.0.1's."""
import itertools
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from service import engine_options, memory_policy
from service.runner import Runner
from tests.service.helpers import rmtree, tmpdir
from tests.service.test_qa_engine import FAST, InProc, wait

WARM = engine_options.WARM_STAGE_PEAK_GB


class StubWorker:
    def __init__(self, warm):
        self.warm_classic, self.stopped_for_memory, self.stops = warm, False, []
        self.proc, self.fake, self.gpu = SimpleNamespace(pid=4242), None, 0

    def where(self):
        return 'GPU 1'

    def stop(self, reason, kill=False):
        self.stops.append(reason)
        self.warm_classic = False
        self.proc = None


class StubStore:
    def __init__(self, need, others=None):
        self.plan = {'peak_ram_gb': need, 'stages': [{'factor': 2.0}]}
        self.others = others or {}

    def item(self, jid, iid):
        return {'plan': self.others.get((jid, iid), self.plan), 'name': 'x.png'}

    def update_item(self, *a, **k):
        return None


def admit(need, running, cap, memory, reusable, warm, mode='comfy', engine=None, large=None):
    """Runner._admit itself, on a bare runner with the readings stubbed: (admitted, the worker, the charge). large: (peak,
    planes, worst) GiB of a Large-image image running on another card, so the physical-memory check runs too."""
    r = Runner.__new__(Runner)
    r.mode, r.ctx, r._held, r._warm_charge, r.g1u = mode, {}, {}, {}, None
    others = {}
    if large is not None:
        others[('j2', 'i2')] = {'peak_ram_gb': large[0], 'engine': 'banded', 'stages': [{'factor': 2.0}]}
        r.ctx[('j2', 'i2')] = SimpleNamespace(worker_released=False, worker=SimpleNamespace(proc=None, gpu=1))
        r._physical_gb = lambda j, it: ((large[1], large[2]) if (j, it['plan'].get('engine')) == ('j2', 'banded')
                                         else (0.0, float(it['plan']['peak_ram_gb'])))
    r.store = StubStore(need, others)
    if engine:
        r.store.plan['engine'] = engine
    r.settings = SimpleNamespace(get=lambda: {'ram_cap_gb': cap})
    r.log = SimpleNamespace(info=lambda *a, **k: None, warn=lambda *a, **k: None, debug=lambda *a, **k: None)
    r._finishing_gb = lambda include_classic=False: list(running)
    r._kept_gb = lambda worker: []
    r._idle_engines = lambda worker: []
    w = StubWorker(warm)
    with mock.patch.object(memory_policy, 'system_memory', lambda: dict(memory)), \
            mock.patch.object(memory_policy, 'process_private_gb', lambda pid: reusable):
        ok = r._admit('j', 'i', w)
    return ok, w, r._warm_charge.get(('j', 'i'))


MEMORY = {'plenty': {'avail_phys_gb': 200.0, 'commit_available_gb': 300.0, 'commit_growth_gb': 0.0},
          'tight': {'avail_phys_gb': 30.0, 'commit_available_gb': 20.0, 'commit_growth_gb': 0.0},
          'phys': {'avail_phys_gb': 80.0, 'total_phys_gb': 127.4, 'commit_available_gb': 300.0, 'commit_growth_gb': 0.0}}


class TheRule(unittest.TestCase):
    def test_it_only_ever_adds_an_engine_start(self):
        cases = 0
        for need, running, cap, mem, reusable, mode in itertools.product(
                (8.0, 25.2, 31.2, 40.0, 52.7), ([], [20.0], [31.0, 12.0]), (29.2, 44.6, 59.0, 122.2),
                ('plenty', 'tight'), (0.0, 30.0), ('comfy', 'fake')):
            before, _, _ = admit(need, running, cap, MEMORY[mem], reusable, warm=False, mode=mode)
            after, w, charge = admit(need, running, cap, MEMORY[mem], reusable, warm=True, mode=mode)
            key = (need, running, cap, mem, reusable, mode)
            if before:
                self.assertTrue(after, key)         # never a hold where 5.0.1 admits
                cases += 1
            if after and need < WARM:
                # admitted in a warm engine only with the warm figure charged within the cap; else started fresh
                self.assertTrue((charge == WARM and sum(running) + WARM <= cap and not w.stops)
                                or (charge is None and w.stops == [engine_options.FRESH_ENGINE_REASON]
                                    and w.stopped_for_memory), key)
            if need >= WARM:
                self.assertEqual((w.stops, charge), ([], None), key)       # its own plan already counts as much
        self.assertGreater(cases, 100)

    def test_beside_a_running_large_image_image_too(self):
        # the physical-memory check runs (an image on the Large-image engine is running): it reads the plan's own need
        cases = 0
        for need, cap, mem, reusable, large in itertools.product(
                (8.0, 25.2, 31.2), (59.0, 122.2), ('plenty', 'tight', 'phys'), (0.0, 30.0),
                ((20.0, 6.0, 26.0), (40.0, 30.0, 70.0), (30.0, 12.0, 42.0))):
            before, _, _ = admit(need, [], cap, MEMORY[mem], reusable, warm=False, large=large)
            after, w, charge = admit(need, [], cap, MEMORY[mem], reusable, warm=True, large=large)
            if before:
                cases += 1
                self.assertTrue(after, (need, cap, mem, reusable, large))
        self.assertGreater(cases, 20)

    def test_32_and_48_gb_pcs_start_every_classic_image_fresh(self):
        for cap in (29.2, 44.6):
            ok, w, charge = admit(25.2, [], cap, MEMORY['plenty'], 30.0, warm=True)
            self.assertEqual((ok, w.stops, charge), (True, [engine_options.FRESH_ENGINE_REASON], None))

    def test_64_gb_pcs_charge_a_warm_engine_and_start_fresh_beside_a_running_image(self):
        ok, w, charge = admit(25.2, [], 59.0, MEMORY['plenty'], 30.0, warm=True)
        self.assertEqual((ok, w.stops, charge), (True, [], WARM))
        ok, w, charge = admit(25.2, [31.0], 59.0, MEMORY['plenty'], 30.0, warm=True)    # 31 + 46.9 > 59: fresh
        self.assertEqual((ok, w.stops, charge), (True, [engine_options.FRESH_ENGINE_REASON], None))

    def test_a_fresh_engine_and_a_large_image_plan_are_left_alone(self):
        ok, w, charge = admit(25.2, [], 29.2, MEMORY['plenty'], 0.0, warm=False)
        self.assertEqual((ok, w.stops, charge), (True, [], None))
        r = Runner.__new__(Runner)
        self.assertIsNone(r._warm_need(StubWorker(True), {'engine': 'banded', 'peak_ram_gb': 25.2}, 25.2))
        self.assertEqual(r._warm_need(StubWorker(True), {'peak_ram_gb': 25.2}, 25.2), WARM)
        self.assertIsNone(r._warm_need(StubWorker(False), {'peak_ram_gb': 25.2}, 25.2))
        self.assertIsNone(r._warm_need(None, {'peak_ram_gb': 25.2}, 25.2))

    def test_the_figure_is_the_measured_warm_peak_with_the_models_margin(self):
        self.assertEqual(WARM, round(1.03 * 45.49, 1))
        self.assertEqual(engine_options.SMALL_JOB_PEAK_GB, round(1.03 * 33.14, 1))


class ThroughTheService(unittest.TestCase):
    """Two images in one job on one card, through the in-process service and the fake engine."""

    def setUp(self):
        self.d = tmpdir('cu-fresh-')

    def tearDown(self):
        rmtree(self.d)

    def run_two(self, ram):
        with mock.patch.dict('os.environ', dict(FAST, ENHANCER_TEST_RAM_GB=str(ram))):
            s = InProc(self.d / f'ram{ram:g}')
            try:
                jid = s.job(s.inputs(2), {'scale': 2})
                wait(lambda: all(s.item(jid, iid)['state'] == 'done' for iid in ('i001', 'i002')) or None, timeout=120)
                w = next(iter(s.runner.workers.values()))
                return w.starts, None, [s.item(jid, iid)['state'] for iid in ('i001', 'i002')]
            finally:
                s.stop()

    def test_a_32_gb_pc_starts_the_second_image_in_a_fresh_engine(self):
        starts, _, states = self.run_two(31.7)          # cap 29.2
        self.assertEqual(states, ['done', 'done'])
        self.assertEqual(starts, 2)

    def test_a_128_gb_pc_keeps_the_warm_engine(self):
        starts, _, states = self.run_two(127.37)        # cap 122.2
        self.assertEqual(states, ['done', 'done'])
        self.assertEqual(starts, 1)


if __name__ == '__main__':
    unittest.main()
