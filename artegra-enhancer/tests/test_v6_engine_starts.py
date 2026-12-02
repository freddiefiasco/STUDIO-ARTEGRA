"""The engine starts a batch makes (v6b:engine-fix, engine-check). On a computer whose memory cap cannot hold the
warm-engine charge (engine_options.WARM_STAGE_PEAK_GB: 32 GB and 48 GB PCs), every classic image after the first in its
engine is given a fresh engine (Runner._admit), and the start (ENGINE_START_S, 190 s) was said only while that engine
started. Now:

- one predicate decides it, for the admission and for the estimate (engine_options.warm_charge_fits, starts_fresh);
- a plan's finish object carries engine_start_s where its images restart the engine on this computer (never on 64 GB and
  up, never for a Large-image plan), and nothing else in it changes;
- the batch estimate adds the starts: the images after the first on each card, and the first too when an engine is warm
- the window's fixture estimator (Service.qml) counts them by the same rule from the same field.
Written with the code (not before it). Sizes and synthetic images only; no GPU."""
import unittest
import uuid
from types import SimpleNamespace
from unittest import mock

from engine import banded_plan, planner
from service import engine_options as E

CAP32, CAP48, CAP64, CAP128 = 29.2, 44.6, 59.0, 122.2


class TheRule(unittest.TestCase):
    def test_one_predicate_for_the_admission_and_the_estimate(self):
        for running, cap in ((0.0, 44.6), (0.0, 59.0), (12.0, 59.0), (52.7, 122.2), (80.0, 122.2)):
            self.assertEqual(E.warm_charge_fits(running, cap), running + E.WARM_STAGE_PEAK_GB <= cap, (running, cap))
        import inspect
        from service.runner import Runner
        self.assertIn('engine_options.warm_charge_fits(sum(running), cap, warm)', inspect.getsource(Runner._admit))

    def test_which_plans_restart_their_engine(self):
        p32 = planner.plan(640, 480, 2, ram_cap_gb=CAP32)
        p48 = planner.plan(1280, 1600, 2, ram_cap_gb=CAP48)
        self.assertTrue(p32.ok and p48.ok)
        self.assertTrue(E.starts_fresh(p32, CAP32))
        self.assertTrue(E.starts_fresh(p48, CAP48))
        self.assertTrue(E.starts_fresh(p48.to_dict(), CAP48))
        for cap in (CAP64, CAP128):
            self.assertFalse(E.starts_fresh(planner.plan(1280, 1600, 2, ram_cap_gb=cap), cap))
        self.assertFalse(E.starts_fresh(p48, None))
        self.assertFalse(E.starts_fresh(planner.plan(64, 32, 2, ram_cap_gb=CAP48), CAP48))           # refused
        with mock.patch.object(banded_plan, 'BXF_AVAILABLE', True):
            big = planner.plan(1600, 1000, 8, ram_cap_gb=CAP48)                                    # Large-image
        self.assertEqual(big.engine, 'banded')
        self.assertFalse(E.starts_fresh(big, CAP48))

    def test_the_finish_object_says_it_and_nothing_else_moves(self):
        p = planner.plan(1280, 1600, 2, ram_cap_gb=CAP48)
        a = E.finish_info(p.minutes, False, True, plan=p)
        b = E.finish_info(p.minutes, False, True, plan=p, ram_cap_gb=CAP48)
        self.assertEqual(b.pop('engine_start_s'), E.ENGINE_START_S)
        self.assertEqual(a, b)
        q = planner.plan(1280, 1600, 2, ram_cap_gb=CAP64)
        self.assertEqual(E.finish_info(q.minutes, False, True, plan=q, ram_cap_gb=CAP64),
                         E.finish_info(q.minutes, False, True, plan=q))

    def test_the_starts_a_batch_makes(self):
        s = E.ENGINE_START_S / 60.0
        self.assertEqual(E.with_engine_starts(30.0, 3, 3, 1), round(30.0 + 2 * s, 1))       # the 2nd and 3rd restart
        self.assertEqual(E.with_engine_starts(30.0, 3, 3, 1, warm_now=True), round(30.0 + 3 * s, 1))
        self.assertEqual(E.with_engine_starts(10.0, 1, 1, 1), 10.0)                          # one image, cold engine
        self.assertEqual(E.with_engine_starts(10.0, 1, 1, 1, warm_now=True), round(10.0 + s, 1))
        self.assertEqual(E.with_engine_starts(20.0, 3, 3, 2), round(20.0 + s / 2, 1))        # spread as the images are
        self.assertEqual(E.with_engine_starts(20.0, 0, 3, 1), 20.0)
        self.assertIsNone(E.with_engine_starts(None, 3, 3, 1))


try:
    from tests.test_integ_large_image_job import Base, strip_input
except Exception:                     # pragma: no cover - the service harness is part of the suite
    Base = None


if Base is not None:
    class ThroughTheService(Base):
        """Runner.estimate and the scale cards on the fake engine: three classic 2x images on a 48 GB PC (cap 44.6) and on a
        64 GB PC (cap 59.0)."""

        def images(self, svc, n=3):
            return [svc.add(strip_input(self.td / 'in', f'img{k}.png', 640 + 16 * k, 480)) for k in range(n)]

        def plans(self, svc, mids, cap):
            return [planner.plan(640 + 16 * k, 480, 2, ram_cap_gb=cap) for k in range(len(mids))]

        def test_a_48_gb_pc_counts_the_engine_starts(self):
            self.ram_gb = 47.1
            svc = self.service('s48')
            cap = float(svc.settings.get()['ram_cap_gb'])
            self.assertEqual(cap, CAP48)
            mids = self.images(svc)
            est = svc.runner.estimate({'media_ids': mids, 'settings': {'scale': 2}})
            fins = [svc.runner.finish_info(p.minutes, p) for p in self.plans(svc, mids, cap)]
            self.assertTrue(all(f['engine_start_s'] == E.ENGINE_START_S for f in fins))
            spread = round(sum(f['standard']['minutes'] for f in fins) / 1, 1)
            self.assertEqual(est['modes']['standard']['minutes'], round(spread + 2 * E.ENGINE_START_S / 60.0, 1))
            one = svc.runner.estimate({'media_ids': mids[:1], 'settings': {'scale': 2}})
            self.assertEqual(one['modes']['standard']['minutes'], fins[0]['single']['standard']['minutes'])
            svc.worker.warm_classic = True                            # an engine that has run a classic image
            one = svc.runner.estimate({'media_ids': mids[:1], 'settings': {'scale': 2}})
            self.assertEqual(one['modes']['standard']['minutes'],
                             round(fins[0]['single']['standard']['minutes'] + E.ENGINE_START_S / 60.0, 1))
            card = next(it for it in svc.media.list() if it['id'] == mids[0])['scales']['2']
            self.assertEqual(card.get('finish', {}).get('engine_start_s', E.ENGINE_START_S), E.ENGINE_START_S)

        def test_a_64_gb_pc_is_as_before(self):
            self.ram_gb = 61.56
            svc = self.service('s64')
            cap = float(svc.settings.get()['ram_cap_gb'])
            self.assertEqual(cap, CAP64)
            mids = self.images(svc)
            est = svc.runner.estimate({'media_ids': mids, 'settings': {'scale': 2}})
            fins = [svc.runner.finish_info(p.minutes, p) for p in self.plans(svc, mids, cap)]
            self.assertFalse(any('engine_start_s' in f for f in fins))
            self.assertEqual(est['modes']['standard']['minutes'], round(sum(f['standard']['minutes'] for f in fins) / 1, 1))


class TheWindowsEstimatorCountsThemToo(unittest.TestCase):
    """Service.qml's fixture estimator reads finish.engine_start_s and counts the starts by with_engine_starts' rule (a
    recording knows of no warm engine). Read from the file (the QML run itself is the early contract's)."""

    def test_the_rule_is_in_the_estimator(self):
        from pathlib import Path
        qml = (Path(__file__).resolve().parents[1] / 'ui' / 'qml' / 'screens' / 'Service.qml').read_text(encoding='utf-8')
        self.assertIn('fin.engine_start_s', qml)
        self.assertIn('Math.max(0, fresh[key] - cards)', qml)
        self.assertIn('rows[key].length === 1 ? add : add / cards', qml)

    def test_the_estimator_and_the_service_agree_on_a_48_gb_pc(self):
        try:
            import PySide6  # noqa: F401
        except Exception:
            self.skipTest('PySide6 is not installed here')
        from tests.test_early_wp3_session import js, make, qapp  # noqa: F401
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        cap = CAP48
        items, fins = [], []
        for k in range(3):
            p = planner.plan(640 + 16 * k, 480, 2, ram_cap_gb=cap)
            f = E.finish_info(p.minutes, False, True, plan=p, ram_cap_gb=cap)
            fins.append(f)
            items.append({'id': f'm{k}', 'width': 640 + 16 * k, 'height': 480,
                          'scales': {'2': {'ok': True, 'finish': f, 'warnings': []}}})
        fixture = {'health': {'engine': {'fast': {'available': True}}}, 'inputs': {'items': items},
                   'settings': {'ram_cap_gb': cap, 'gpus': [0]}}
        from tests.test_early_contract import estimator
        engine, root = estimator(app, fixture)
        got = js(root, 'svc.estimateAnswer(svc.fixture, %s)' % __import__('json').dumps(
            {'media_ids': ['m0', 'm1', 'm2'], 'settings': {'scale': 2}}))
        want = E.with_engine_starts(round(sum(f['standard']['minutes'] for f in fins), 1), 3, 3, 1)
        self.assertEqual(got['modes']['standard']['minutes'], want)


if __name__ == '__main__':
    unittest.main()
