"""Turbo's admission with the speed port on (for the tip that re-registers Turbo's rows, since the carry rule
counts admission among what they measure). Turbo's memory refusals are judged on Turbo's own plan made at this computer's
cap, as the job makes it (Runner._planned), so the speed port's term counts only where it fits: with the port granted
2800 x 3500 on a 64 GB PC and 3060 x 3060 where Bolt runs at supersample 2. With the port off nothing changes (every
registered item and both PT5 class edges give the same answer). CPU only."""
import os
import unittest
from unittest import mock

from engine import planner
from service import build_channel, engine_options as E


class TheSpeedPortOn(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(build_channel, 'CHANNEL', 'dev'),
                  mock.patch.dict(os.environ, {'CU_TURBO': '1', 'CU_SPEED_PORT': '1'})):
            p.start()
            self.addCleanup(p.stop)
        self.assertTrue(E.speed_port_on() and E.turbo_proven())

    def test_turbo_admits_what_its_job_plan_fits(self):
        for (w, h), cap in (((3060, 3060), 61.1), ((2800, 3500), 61.1), ((1920, 1080), 29.3), ((3000, 2000), 44.9)):
            with self.subTest(size=(w, h), cap=cap):
                job = E.turbo_plan(w, h, 2, cap)
                self.assertTrue(job.ok and job.peak_ram_gb <= cap)
                base = planner.plan(w, h, 2, ram_cap_gb=cap)
                self.assertIsNone(E.turbo_plan_reason(base, cap))
                self.assertIsNone(E.turbo_refusal({'mode': 'turbo', 'scale': 2, 'preset': 'Default'}, E.turbo_info(), base, cap))

    def test_an_image_its_job_plan_does_not_fit_is_refused_with_the_jobs_figure(self):
        w, h, cap = 1856, 1160, 29.2                      # PT5's E32 next width, refused at 29.3 GiB with the port off
        base = planner.plan(w, h, 2, ram_cap_gb=cap)
        self.assertEqual(E.turbo_plan_reason(base, cap), 'memory')
        job = E.turbo_plan(w, h, 2, cap)
        self.assertEqual(E.turbo_need_gb(base, cap), job.peak_ram_gb)
        reason, text = E.turbo_refusal({'mode': 'turbo', 'scale': 2, 'preset': 'Default'}, E.turbo_info(), base, cap)
        self.assertEqual(reason, 'memory')
        self.assertIn('about %.0f GB' % job.peak_ram_gb, text)


class TheSpeedPortOff(unittest.TestCase):
    def test_the_answers_are_the_frozen_tips(self):
        with mock.patch.object(build_channel, 'CHANNEL', 'dev'), mock.patch.dict(os.environ, {'CU_TURBO': '1', 'CU_SPEED_PORT': '0'}):
            self.assertFalse(E.speed_port_on())
            for (w, h), cap, want in (((1855, 1159), 29.2, None), ((1856, 1160), 29.2, 'memory'), ((3140, 1962), 44.6, None),
                                      ((3141, 1963), 44.6, 'memory'), ((2800, 3500), 59.0, None)):
                with self.subTest(size=(w, h), cap=cap):
                    base = planner.plan(w, h, 2, ram_cap_gb=cap)
                    self.assertEqual(E.turbo_plan_reason(base, cap), want)


if __name__ == '__main__':
    unittest.main()
