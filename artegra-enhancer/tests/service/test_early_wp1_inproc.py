"""The v6 early interface lane's contract over the real service on the fake engine (package WP1).

SERVICE-STARTING: every class here starts the runner in process (InProc, as tests/service/test_qa_engine.py does) or the

Four machines are injected through the fake engine's switches (service/runner.py gpu_list, settings.machine_ram_gb):
a 12 GB card. Graph identity is held by tests/test_service_prompt_identity.py, which the merge run includes: nothing here
changes a plan, a graph or a prompt."""
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from engine import controls
from service import engine_options, naming, ui_facts
from service.errors import ApiError
from service.media import make_plan
from service.settings import default_ram_cap_gb
from tests.service.helpers import ServiceProcess, rmtree, tmpdir
from tests.service.test_qa_engine import FAST, InProc, wait

FIVE = 'NVIDIA GeForce RTX 5090'
MACHINES = {
    '128gb': {'ram': 127.37, 'cards': [(FIVE, 31.84), (FIVE, 31.84)]},
    '64gb': {'ram': 61.56, 'cards': [(FIVE, 31.84)]},
    '32gb': {'ram': 31.8, 'cards': [('NVIDIA GeForce RTX 4070 Ti SUPER', 16.0)]},
    '12gbcard': {'ram': 61.56, 'cards': [('NVIDIA GeForce RTX 3060', 12.0)]},
}
LIGHTER = "Uses a lighter setting to fit this computer's memory."
NOT_RECOGNISED = 'These settings are not recognised: halo_reduction.'


def machine_env(machine, **extra):
    m = MACHINES[machine]
    return dict(FAST, ENHANCER_TEST_RAM_GB=str(m['ram']), CU_FAKE_GPUS=str(len(m['cards'])),
                CU_FAKE_GPU_NAME='|'.join(n for n, _ in m['cards']), CU_FAKE_GPU_MEM_GB=str(m['cards'][0][1]),
                CU_FAKE_VRAM_FREE=','.join(str(t - 0.5) for _, t in m['cards']), **extra)


class _Machine(unittest.TestCase):
    machine = '128gb'
    extra = {}

    def setUp(self):
        self.d = tmpdir('cu-early-wp1-')
        self._env = mock.patch.dict(os.environ, machine_env(self.machine, **self.extra))
        self._env.start()
        self.s = InProc(self.d)

    def tearDown(self):
        try:
            self.s.stop()
        finally:
            self._env.stop()
            rmtree(self.d)

    @property
    def cap(self):
        return default_ram_cap_gb(MACHINES[self.machine]['ram'])

    def check_health(self, first_start):
        h = self.s.runner.health()
        m = MACHINES[self.machine]
        # the runner adds its plans_key (v6b:integrate-fix): 'off' with the fake engine and no stand-ins
        self.assertEqual({k: v for k, v in h['limits'].items() if k != 'plans_key'}, ui_facts.limits(m['ram'], self.cap))
        self.assertEqual(h['limits']['plans_key'], 'off')
        self.assertEqual(h['output'], ui_facts.output_info())
        e = h['engine']
        self.assertEqual(e['standard'], ui_facts.standard_info())
        self.assertEqual(e['arrangement'], ui_facts.arrangement())
        self.assertEqual(e['start'], ui_facts.start_info(first_start))
        self.assertEqual((e['fast']['max_mp'], e['turbo']['max_mp']), (9.4, 9.8))     # Turbo offered
        self.assertEqual(e['memory']['auto_balanced_max_gb'], 24)
        profiles = e['memory']['profiles']
        self.assertEqual([p['gpu_name'] for p in profiles], [n for n, _ in m['cards']])
        for p in profiles:
            self.assertEqual({k: p[k] for k in ('time_factor', 'measured', 'message')}, ui_facts.profile_facts(p))
            self.assertEqual(p['message'] is not None, p['changes_output'])
        return h


class Workstation(_Machine):
    machine = '128gb'

    def test_health_inputs_estimate_job_and_live(self):
        s, r = self.s, self.s.runner
        self.check_health(first_start=True)
        mids = s.inputs(2, size=(1600, 1000))
        for it in s.media.list():
            for f, sc in it['scales'].items():
                self.assertIn('ram_limited', sc)
                self.assertEqual(sc['warnings'], [], f)                   # two 5090s at 122.2: nothing to warn of
        est = r.estimate({'media_ids': mids, 'settings': {'scale': 2}})
        self.assertIs(est['modes']['standard']['measured'], True)
        self.assertEqual(est['modes']['standard']['warnings'], [])
        self.assertIs(est['modes']['turbo']['measured'], False)
        with mock.patch.dict(os.environ, {'CU_FAKE_STAGE_SECONDS': '2.0'}):
            jid = s.job(mids[:1], {'scale': 4})
            self.assertEqual(s.item(jid)['engine'], {'id': 'classic', 'label': 'Classic engine'})
            self.assertEqual(r.store.list()[0]['items'][0]['engine'], ui_facts.item_engine())     # GET /api/jobs
            live = wait(lambda: next((x for x in r.live_summary()['items'] if x['job_id'] == jid), None), 60,
                        'the live picture')
            self.assertEqual(live['pass_starts'], ui_facts.pass_starts(s.item(jid)['plan']))
            self.assertEqual(len(live['pass_starts']), 2)
            wait(lambda: s.item(jid)['state'] == 'done', 120, 'done')
        h = self.check_health(first_start=False)                          # an engine has started on this state
        self.assertTrue((s.cfg.workers_dir / ui_facts.START_MARKER).is_file())
        s.restart()
        self.assertIs(s.runner.health()['engine']['start']['first_start'], False)


class SixtyFourGB(_Machine):
    machine = '64gb'

    def test_a_lighter_supersample_is_said_before_and_kept_after(self):
        s, r = self.s, self.s.runner
        self.check_health(first_start=True)
        # v6b:memory-port (28 Nov 2026): 5.0.1's model plans 3840 x 2400 at supersample 2 on 64 GB (58.7 GB), so the
        # lightened case is 3860 x 2412 (59.3 GB at supersample 2); its 4x is the Large-image engine's or refused, never
        # flagged lighter
        mid = s.inputs(1, size=(3860, 2412))[0]
        sc = next(it for it in s.media.list() if it['id'] == mid)['scales']
        self.assertTrue(sc['2']['ok'] and sc['2']['ram_limited'])
        self.assertEqual(sc['2']['warnings'], [{'code': 'ram_limited', 'gpus': [], 'measured': False, 'message': LIGHTER}])
        self.assertEqual((sc['4']['ram_limited'], sc['4']['warnings']), (False, []))
        est = r.estimate({'media_ids': [mid], 'settings': {'scale': 2}})['modes']
        self.assertIs(est['standard']['measured'], True)                  # one 5090, original settings
        self.assertEqual(est['standard']['warnings'], sc['2']['warnings'])
        self.assertEqual(est['fast']['refused'][0]['reason'], engine_options.FAST_REFUSALS['memory'])     # 5.0.1's words
        r.pause()                                                         # the job is held: no 7,680 px fake render
        jid = s.job([mid], {'scale': 2})
        self.assertIs(s.item(jid)['plan']['ram_limited'], True)          # the job's plan keeps the flag


class ThirtyTwoGB(_Machine):
    machine = '32gb'

    def test_every_image_is_refused_in_the_planners_words_and_the_card_is_named(self):
        """v6b:memory-port (28 Nov 2026): with 5.0.1's model a 32 GB PC makes 2x of 1200 x 800 (27.1 GB) and refuses its 4x
        and larger in the planner's words."""
        s, r = self.s, self.s.runner
        h = self.check_health(first_start=True)
        self.assertEqual((h['limits']['ram_class_gb'], h['limits']['ram_cap_gb']), (32, 29.3))
        self.assertEqual([p['message'] for p in h['engine']['memory']['profiles']],
                         ['GPU 1 has 16 GB of graphics memory, so it works in smaller pieces. Results can differ slightly '
                          'and take longer. The time is not measured on such cards yet.'])
        mids = s.inputs(1, size=(1200, 800))
        scales = s.media.list()[0]['scales']
        self.assertTrue(scales['2']['ok'])
        for f, sc in scales.items():
            if f == '2':
                continue
            self.assertFalse(sc['ok'], f)
            self.assertEqual((sc['ram_limited'], sc['warnings']), (False, []))
            self.assertTrue(sc['reason'].startswith('This upscale would need about'), sc['reason'])
        est = r.estimate({'media_ids': mids, 'settings': {'scale': 4}})['modes']
        for m in ('standard', 'fast'):
            self.assertEqual((est[m]['minutes'], est[m]['measured'], est[m]['warnings']), (None, False, []))
        with self.assertRaises(ApiError) as e:
            s.job(mids, {'scale': 4})
        self.assertEqual(e.exception.code, 'plan_refused')


class TwelveGBCard(_Machine):
    machine = '12gbcard'

    def test_the_small_card_is_said_on_every_scale_that_runs_and_in_the_estimate(self):
        s, r = self.s, self.s.runner
        h = self.check_health(first_start=True)
        msg = h['engine']['memory']['profiles'][0]['message']
        self.assertTrue(msg.startswith('GPU 1 has 12 GB of graphics memory'))
        mids = s.inputs(1, size=(2048, 2048))
        for f, sc in s.media.list()[0]['scales'].items():
            small = [w for w in sc['warnings'] if w['code'] == 'small_card']
            self.assertEqual(small, [{'code': 'small_card', 'gpus': [0], 'measured': False, 'message': msg}]
                             if sc['ok'] else [], f)
        est = r.estimate({'media_ids': mids, 'settings': {'scale': 2}})['modes']
        for m in ('standard', 'fast'):
            self.assertIs(est[m]['measured'], False)
            self.assertIn({'code': 'small_card', 'gpus': [0], 'measured': False, 'message': msg}, est[m]['warnings'])
        # the same words plan_check already says, on the same flag (/api/plan)
        plan = r.plan_check(make_plan(2048, 2048, 2, self.cap))
        self.assertTrue(any('output and speed may differ' in n for n in plan['text']['notes']))


# ------------------------------------------------------------------------------------------------ Halo Reduction (beta)
class HaloNotListed(_Machine):
    machine = '64gb'
    extra = {'CU_FAKE_HALO': '0'}

    def test_not_listed_it_is_refused_everywhere_by_name(self):
        s, r = self.s, self.s.runner
        doc = naming.controls_doc(controls.describe())
        self.assertNotIn('halo_reduction', ui_facts.controls_answer(doc, r))
        mids = s.inputs(1)
        for call in (lambda: s.job(mids, {'halo_reduction': True}),
                     lambda: r.estimate({'media_ids': mids, 'settings': {'halo_reduction': True}})):
            with self.assertRaises(ApiError) as e:
                call()
            self.assertEqual((e.exception.status, e.exception.code, e.exception.message), (400, 'bad_settings', NOT_RECOGNISED))
        self.assertEqual(r.store.list(), [])                               # no job was made


class HaloListedOnTheFake(_Machine):
    machine = '64gb'
    extra = {'CU_FAKE_HALO': '1', 'CU_FAKE_STAGE_SECONDS': '0.6'}

    def test_listed_accepted_echoed_and_absent_when_off(self):
        s, r = self.s, self.s.runner
        doc = naming.controls_doc(controls.describe())
        self.assertEqual(ui_facts.controls_answer(doc, r)['halo_reduction'],
                         {'key': 'halo_reduction', 'label': 'Halo Reduction (beta)', 'default': False, 'caveat_from_factor': 4})
        mids = s.inputs(3)
        on = s.job(mids[:1], {'halo_reduction': True})
        off = s.job(mids[1:2], {'halo_reduction': False})
        plain = s.job(mids[2:3], {})
        self.assertIs(s.item(on)['effective']['halo_reduction'], True)
        self.assertIs(r.store.get(on)['effective']['halo_reduction'], True)
        for jid in (off, plain):
            self.assertNotIn('halo_reduction', s.item(jid)['effective'])
        self.assertEqual(json.dumps(s.item(off)['effective'], sort_keys=True),
                         json.dumps(s.item(plain)['effective'], sort_keys=True))      # off: the record as before
        for jid in (on, off, plain):
            wait(lambda: s.item(jid)['state'] == 'done', 60, 'done')
        side = json.loads(Path(s.item(on)['sidecar']).read_text(encoding='utf-8'))
        self.assertIs(side['effective']['halo_reduction'], True)
        self.assertNotIn('halo_reduction', json.loads(Path(s.item(plain)['sidecar']).read_text(encoding='utf-8'))['effective'])
        # 5.0.2's setting (v6b:memory-port): on adds halo_reduction to the engine's parameters, which the planner carries to
        # the last pass; every other parameter is the same with it on and off
        self.assertIs(side['effective']['engine'].pop('halo_reduction'), True)
        self.assertEqual(side['effective']['engine'], s.item(off)['effective']['engine'])
        est = r.estimate({'media_ids': mids[:1], 'settings': {'halo_reduction': True}})
        self.assertIsNotNone(est['modes']['standard']['minutes'])

    def test_new_settings_and_queue_again_take_it_and_a_restart_without_the_listing_refuses_it(self):
        s, r = self.s, self.s.runner
        r.pause()
        jid = s.job(s.inputs(1), {})
        res = r.set_item_settings([{'job_id': jid, 'item_id': 'i001'}], {'halo_reduction': True})
        self.assertEqual(len(res['applied']), 1)
        self.assertIs(res['applied'][0]['effective']['halo_reduction'], True)
        self.assertIs(s.item(jid)['effective']['halo_reduction'], True)
        r.cancel_item(jid, 'i001')
        wait(lambda: s.item(jid)['state'] == 'cancelled', 30, 'cancelled')
        r.requeue_item(jid, 'i001', settings={'halo_reduction': True, 'scale': 2})
        self.assertIs(s.item(jid)['effective']['halo_reduction'], True)
        # the service restarts with no listing: the queued image never runs while its record says On
        self.s.stop()
        os.environ['CU_FAKE_HALO'] = '0'
        self.s = s = InProc(self.d)
        doc = naming.controls_doc(controls.describe())
        self.assertNotIn('halo_reduction', ui_facts.controls_answer(doc, s.runner))
        s.runner.resume()
        wait(lambda: s.item(jid)['state'] in ('done', 'failed'), 60, 'the image to end')
        self.assertEqual(s.item(jid)['state'], 'failed')
        self.assertTrue(s.item(jid)['message'])


class HaloOverHttp(unittest.TestCase):
    """GET /api/controls and /health through the real handler (service/api.py r_controls), on the fake engine."""
    def setUp(self):
        self.d = tmpdir('cu-early-wp1-http-')
        self.svcs = []

    def tearDown(self):
        for s in self.svcs:
            s.kill()
        rmtree(self.d)

    def service(self, name, **env):
        s = ServiceProcess(self.d / name, env=dict(machine_env('64gb'), **env), output_dir=self.d / 'out')
        self.svcs.append(s)
        return s.start()

    def test_the_listing_follows_the_switch_and_health_carries_the_contract(self):
        off = self.service('off', CU_FAKE_HALO='0')
        code, doc, _ = off.get('/api/controls')
        self.assertEqual(code, 200)
        self.assertNotIn('halo_reduction', doc)
        code, h, _ = off.get('/health')
        self.assertEqual(code, 200)
        for key in ('limits', 'output'):
            self.assertIn(key, h)
        for key in ('standard', 'start', 'arrangement'):
            self.assertIn(key, h['engine'])
        self.assertEqual(h['limits']['ram_class_gb'], 64)
        on = self.service('on')
        code, doc, _ = on.get('/api/controls')
        self.assertEqual(doc['halo_reduction']['label'], 'Halo Reduction (beta)')
        self.assertIs(doc['halo_reduction']['default'], False)


if __name__ == '__main__':
    unittest.main()
