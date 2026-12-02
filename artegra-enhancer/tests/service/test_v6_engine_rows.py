"""v6 engine and service rows the UI depends on, on the fake engine:

  also after a restart, carries on from the next pass (the finished pass is not rendered again).
- ENG-8 The split policy's saving per megapixel depends on the mode."""
import os
import unittest
from unittest import mock

from service import gpu_policy as gp
from tests.service.helpers import rmtree, tmpdir
from tests.service.test_qa_engine import FAST, InProc, wait

CARDS_128GB = [{'index': 0, 'name': 'NVIDIA GeForce RTX 5090', 'mem_free_gb': 31.0, 'mem_total_gb': 31.84, 'sm_count': 170},
            {'index': 1, 'name': 'NVIDIA GeForce RTX 5090', 'mem_free_gb': 31.4, 'mem_total_gb': 31.84, 'sm_count': 170}]


class SplitSavingByMode(unittest.TestCase):
    def test_bolt_saves_its_own_measured_seconds(self):
        self.assertAlmostEqual(gp.split_saving_s(67.1, 2), 67.1 * 3.4)
        self.assertAlmostEqual(gp.split_saving_s(67.1, 2, 'fast'), 75.1, delta=0.5)      # FS2 on S4
        self.assertEqual(gp.split_saving_s(67.1, 2, 'turbo'), 0.0)

    def test_a_lone_bolt_image_whose_saving_is_under_the_switch_stays_on_its_warm_card(self):
        cur = gp.Topology('lanes', [(0,), (1,)])
        mp = 40.0      # Redux would save 136 s here, Bolt about 45 s: under the 68 s switch
        redux = gp.plan_topology(CARDS_128GB, [0, 1], queued=1, running=0, current=cur, waiting_mp=mp)
        bolt = gp.plan_topology(CARDS_128GB, [0, 1], queued=1, running=0, current=cur, waiting_mp=mp, mode='fast')
        self.assertEqual(redux.mode, 'split')
        self.assertEqual(bolt.mode, 'lanes')
        self.assertIn('switch', bolt.reason)


class Base(unittest.TestCase):
    env = dict(FAST)

    def setUp(self):
        self.d = tmpdir('cu-rows-')
        self._env = mock.patch.dict(os.environ, self.env)
        self._env.start()
        self.s = InProc(self.d)

    def tearDown(self):
        try:
            self.s.stop()
        finally:
            self._env.stop()
            rmtree(self.d)


class PauseBetweenPasses(Base):
    env = dict(FAST, CU_FAKE_STAGE_SECONDS='2.0')

    def test_pause_keeps_the_pass_and_resume_goes_on_after_a_restart(self):
        s, r = self.s, self.s.runner
        jid = s.job(s.inputs(1), {'scale': 4})          # two passes
        wait(lambda: s.item(jid)['state'] == 'running' and s.item(jid)['stage_index'] == 0 or None, timeout=60)
        info = r.pause()
        self.assertTrue(info['paused'])
        wait(lambda: s.item(jid)['state'] == 'stopped' or None, timeout=60, what='the image to stop after its pass')
        it = s.raw(jid)
        self.assertEqual((it['stage_index'], it['message']), (1, 'Paused after pass 1 of 2'))
        self.assertTrue((s.work(jid) / 'stage0.png').is_file())
        other = s.job(s.inputs(1, start=3), {'scale': 2})
        import time
        time.sleep(1.5)
        self.assertEqual(s.item(other)['state'], 'queued')    # nothing new starts while paused
        self.assertEqual(r.health()['engine']['paused']['images'], [{'job_id': jid, 'item_id': 'i001'}])
        s.restart()
        r = s.runner
        self.assertTrue(r.pause_info()['paused'])            # the pause survives a restart
        time.sleep(1.0)
        self.assertEqual(s.item(other)['state'], 'queued')
        renders_before = len([x for x in s.renders() if f'cu_{jid}_i001_s0' in str(x)])
        self.assertGreaterEqual(renders_before, 1)
        r.resume()
        wait(lambda: s.item(jid)['state'] == 'done' or None, timeout=120)
        wait(lambda: s.item(other)['state'] == 'done' or None, timeout=120)
        self.assertFalse(r.pause_info()['paused'])
        renders_after = len([x for x in s.renders() if f'cu_{jid}_i001_s0' in str(x)])
        self.assertEqual(renders_after, renders_before, 'the finished pass was rendered again')
        self.assertTrue(any(e.get('event') == 'item_paused' for e in s.events()))

    def test_an_image_in_its_last_pass_finishes(self):
        s, r = self.s, self.s.runner
        jid = s.job(s.inputs(1), {'scale': 2})          # one pass
        wait(lambda: s.item(jid)['state'] == 'running' or None, timeout=60)
        r.pause()
        wait(lambda: s.item(jid)['state'] == 'done' or None, timeout=60)
        r.resume()


class Estimate(Base):
    env = dict(FAST, CU_FAKE_GPUS='2', CU_FAST_TEST='1')

    def setUp(self):
        from engine import fast_recipe
        self._recipe = fast_recipe.RECIPE
        super().setUp()

    def tearDown(self):
        from engine import fast_recipe
        try:
            super().tearDown()
        finally:
            fast_recipe.RECIPE = self._recipe

    def test_per_mode_minutes_for_the_checked_images(self):
        s, r = self.s, self.s.runner
        mids = s.inputs(3)
        one = r.estimate({'media_ids': mids[:1], 'settings': {'scale': 2}})
        three = r.estimate({'media_ids': mids, 'settings': {'scale': 2, 'mode': 'fast'}})
        self.assertEqual(set(three['modes']), {'standard', 'fast', 'turbo'})
        # Turbo is offered, and with this test's stand-in Bolt recipe it has no recipe to build on
        self.assertEqual((three['modes']['turbo']['available'], three['modes']['turbo']['reason']), (False, 'no_recipe'))
        plan = r.media.preview(r.media.get(mids[0]))['scales']['2']['finish']
        self.assertEqual(one['modes']['standard']['minutes'], plan['single']['standard']['minutes'])
        self.assertEqual(three['modes']['standard']['images'], 3)
        self.assertAlmostEqual(three['modes']['standard']['minutes'], round(3 * plan['standard']['minutes'] / 2, 1), delta=0.11)
        self.assertLess(three['modes']['fast']['minutes'], three['modes']['standard']['minutes'])
        nobolt = r.estimate({'media_ids': mids, 'settings': {'scale': 4}})
        self.assertEqual(nobolt['modes']['fast']['images'], 0)
        self.assertEqual(len(nobolt['modes']['fast']['refused']), 3)
        self.assertIn('2×', nobolt['modes']['fast']['refused'][0]['reason'])
        gone = r.estimate({'media_ids': ['m000000000000'], 'settings': {}})
        self.assertEqual(gone['modes']['standard']['images'], 0)
        self.assertIsNone(gone['modes']['standard']['minutes'])


if __name__ == '__main__':
    unittest.main()
