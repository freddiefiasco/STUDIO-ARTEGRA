"""v6 Turbo through the service on the in-process fake engine (tests/test_integ_large_image_job.py's service; turbo:impl,
30 Nov 2026). In a developer build with CU_TURBO=1 a Turbo 2x job runs its one pass with Turbo's graph (engine/turbo_recipe.py:
Bolt's graph with the Hyper-SDXL 8-step LoRA at 1.0, no PAG, SamplerCustom at cfg 1, 4 steps), on one card, on the classic
executor, and finishes as <name>_cu2x_turbo with its record; requests Turbo cannot make are refused in Turbo's own words
before anything runs, the images it refuses for their size listed by id so the window can move them to Redux; an image
stored as Turbo whose switch has gone off fails plainly with its work kept. With the switch off every Turbo request is
refused as before. Sizes and synthetic images only."""
import json
import os
from unittest import mock

from PIL import Image

from engine import turbo_recipe
from service import build_channel, engine_options
from service import runner as R
from tests.test_integ_large_image_job import RAM_PC, Base, strip_input


def pass_graphs(svc):
    """{prefix: graph} of every pass the engine was given."""
    out = {}
    for g in svc.prompts():
        save = [n for n in g.values() if n['class_type'] == 'SaveImage']
        if save:
            out[save[0]['inputs']['filename_prefix']] = g
    return out


class Switch(Base):
    def switch(self, on):
        for p in (mock.patch.dict(os.environ, {'CU_TURBO': '1' if on else '0'}),
                  mock.patch.object(build_channel, 'CHANNEL', 'dev')):
            p.start()
            self.addCleanup(p.stop)


class TurboThroughTheService(Switch):
    def test_a_2x_turbo_job_runs_turbos_graph_on_one_card_and_is_named_turbo(self):
        self.switch(True)
        svc = self.service()
        h = svc.runner.health()['engine']['turbo']
        self.assertTrue(h['available'], h)
        self.assertEqual((h['max_factor'], h['looks'], h['max_mp']), (2, ['Default'], 9.8))
        mid = svc.add(strip_input(self.td / 'in', 'card.png', 640, 480))
        job = svc.job([mid], {'scale': 2, 'mode': 'turbo', 'seed': '20261102'})
        it = job['items'][0]
        self.assertEqual(job['effective']['mode'], 'turbo')
        self.assertEqual([float(s['supersample']) for s in it['plan']['stages']], [2.0])
        self.assertEqual(svc.run_all(), [])
        done = self.done(svc, job['id'])
        self.assertEqual((done['run']['mode'], done['run']['split'], done['run']['faster'], done['run']['match_earlier']),
                         ('turbo', False, False, False))
        self.assertEqual(done['run']['factor'], round(0.37 * 0.66, 3))
        self.assertTrue(done['output'].endswith('card_cu2x_turbo.png'), done['output'])
        with Image.open(done['output']) as im:
            self.assertEqual(im.size, (1280, 960))
        (prefix, g), = pass_graphs(svc).items()
        from engine import controls
        params, _ = R.resolve_settings({'scale': 2, 'mode': 'turbo', 'seed': '20261102'})
        st = it['plan']['stages'][0]
        live = engine_options.live_mode(svc.runner.detailed_info()['on'])
        want, info = turbo_recipe.build(prefix + '.png', st['padded_size'][0], st['padded_size'][1],
                                        controls.stage_params(params, 0), prefix, live_preview=live)
        self.assertEqual(json.dumps(g, sort_keys=True), json.dumps(want, sort_keys=True))   # the recipe's own graph
        cls = [n['class_type'] for n in g.values()]
        self.assertNotIn('KSampler', cls)
        self.assertEqual(cls.count('SamplerCustom'), 2)
        side = json.loads(open(done['sidecar'], encoding='utf8').read())
        self.assertEqual(side['engine']['graph'], 'engine/turbo_recipe.py')
        self.assertEqual(side['engine']['turbo'], info['turbo'])
        self.assertIsNone(side['engine']['fast'])
        self.assertEqual(side['effective']['mode'], 'turbo')

    def test_a_turbo_image_says_its_first_item_cost_only_when_its_engine_starts_for_it(self):
        """
        image's models at its start (a fresh service's first image; on a 32 GB PC every later image too, whose engine starts
        fresh for memory) says its first-item cost (engine_options.TURBO_FIRST_ITEM_S) in its run's minutes; a Turbo image in
        a warm engine does not; a Redux image says what it said before."""
        from service.store import run_view
        self.switch(True)
        for ram_gb, later_starts in ((RAM_PC, False), (31.7, True)):
            svc = self.service(state=f'state-{ram_gb}', ram_gb=ram_gb)
            mids = [svc.add(strip_input(self.td / f'in-{ram_gb}', f'{n}.png', 640, 480, seed=i)) for i, n in enumerate('ab')]
            job = svc.job(mids, {'scale': 2, 'mode': 'turbo'})
            self.assertEqual(svc.run_all(), [])
            first, second = svc.store.get(job['id'])['items']
            for it, starts in ((first, True), (second, later_starts)):
                self.assertEqual(it['state'], 'done', (ram_gb, it.get('message')))
                run = run_view(it, it.get('effective'))
                plain = float(it['plan']['minutes']) * float(run['factor'])
                if starts:
                    self.assertEqual(it['run']['start_s'], engine_options.TURBO_FIRST_ITEM_S, ram_gb)
                    self.assertEqual(run['minutes'], round(plain + engine_options.TURBO_FIRST_ITEM_S / 60.0, 1), ram_gb)
                else:
                    self.assertNotIn('start_s', it['run'], ram_gb)
                    self.assertEqual(run['minutes'], round(plain, 1), ram_gb)
            redux = svc.job([mids[0]], {'scale': 2})
            self.assertEqual(svc.run_all(), [])
            self.assertNotIn('start_s', self.done(svc, redux['id'])['run'])

    def test_bolt_and_redux_jobs_are_unchanged_with_turbo_on(self):
        graphs = {}
        for on in (False, True):
            with mock.patch.dict(os.environ, {'CU_TURBO': '1' if on else '0'}), \
                    mock.patch.object(build_channel, 'CHANNEL', 'dev'):
                svc = self.service(state=f'state-{on}')
                mid = svc.add(strip_input(self.td / f'in-{on}', 'card.png', 640, 480))
                got = {}
                for mode in ('standard', 'fast'):
                    job = svc.job([mid], {'scale': 2, 'mode': mode})
                    self.assertEqual(svc.run_all(), [])
                    self.done(svc, job['id'])
                    g = next(g for k, g in pass_graphs(svc).items() if job['id'] in k)
                    got[mode] = json.dumps(g, sort_keys=True).replace(job['id'], 'JOB')
                graphs[on] = got
        self.assertEqual(graphs[True], graphs[False])

    def test_requests_turbo_cannot_make_are_refused_in_its_words(self):
        self.switch(True)
        svc = self.service()
        small = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
        big = svc.add(strip_input(self.td / 'in', 'big.png', 4096, 2560))
        tested = svc.add(strip_input(self.td / 'in', 'tested.png', 2802, 3500))       # one pad unit over 2800 x 3500
        for settings, reason, words in (({'scale': 4, 'mode': 'turbo'}, 'scale', 'Turbo upscales 2× only'),
                                        ({'scale': 2, 'mode': 'turbo', 'preset': 'Light'}, 'look', 'Turbo works at Default only'),
                                        ({'scale': 2, 'mode': 'turbo', 'custom': True, 'creativity': 70}, 'look',
                                         'Turbo works at Default only')):
            with self.assertRaises(R.ApiError) as cm:
                svc.job([small], settings)
            self.assertEqual((cm.exception.code, cm.exception.data['reason']), ('turbo_unavailable', reason))
            self.assertIn(words, cm.exception.message)
        with self.assertRaises(R.ApiError) as cm:
            svc.job([small, big, tested], {'scale': 2, 'mode': 'turbo'})
        e = cm.exception
        self.assertEqual(e.code, 'turbo_unavailable')
        self.assertEqual(sorted((r['media_id'], r['reason']) for r in e.data['refused_ids']),
                         sorted([(big, 'size'), (tested, 'size')]))
        self.assertEqual(e.message, 'Turbo has been tested on images up to 2800 × 3500 px (about 9.8 MP). Use Redux for '
                                    'larger images.')
        job = svc.job([small], {'scale': 2, 'mode': 'turbo'})       # the window posts the rest again without them
        self.assertEqual(job['effective']['mode'], 'turbo')
        with self.assertRaises(R.ApiError) as cm:                  # Turbo runs on the classic executor only
            svc.job([small], {'scale': 2, 'mode': 'turbo'}, force='banded')
        self.assertEqual(cm.exception.code, 'turbo_unavailable')
        self.assertIn('Classic engine', cm.exception.message)

    def test_the_plan_cards_and_the_estimate_say_turbos_time_and_its_refusals(self):
        self.switch(True)
        svc = self.service()
        small = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
        big = svc.add(strip_input(self.td / 'in', 'big.png', 4096, 2560))
        r = svc.runner
        rec = svc.media.get(small)
        p = r._planned(rec, 2, float(svc.settings.get()['ram_cap_gb']))
        fi = r.finish_info(p.minutes, p)
        self.assertEqual(fi['turbo']['factor'], round(0.37 * 0.66, 3))
        self.assertIsNone(fi['turbo_refusal'])
        est = r.estimate({'media_ids': [small, big], 'settings': {'scale': 2}})
        t = est['modes']['turbo']
        self.assertTrue(t['available'])
        self.assertIs(t['measured'], False)                 # a paper factor until PT1 measures Turbo's own time
        self.assertEqual(t['images'], 1)
        self.assertEqual(t['minutes'], fi['single']['turbo']['minutes'])
        self.assertEqual([x['media_id'] for x in t['refused']], [big])
        self.assertIn('Turbo has been tested on images up to 2800 × 3500 px (about 9.8 MP)', t['refused'][0]['reason'])

    def test_the_full_setting_runs_on_turbos_own_plan(self):
        """
        one classic pass at supersample 2 (render 11200 x 14000), planned within 59.0 GB, while Redux keeps its lighter
        supersample-1.5 plan; the plan card, the estimate and the job all say Turbo's own plan."""
        self.switch(True)
        svc = self.service(ram_gb=RAM_PC)
        cap = float(svc.settings.get()['ram_cap_gb'])
        self.assertEqual(cap, 59.0)
        mid = svc.add(strip_input(self.td / 'in', 'portrait.png', 2800, 3500))
        own = engine_options.turbo_plan(2800, 3500, 2, cap)
        job = svc.job([mid], {'scale': 2, 'mode': 'turbo'})
        st, = job['items'][0]['plan']['stages']
        self.assertEqual((st['supersample'], st['render_size'], job['items'][0]['plan']['peak_ram_gb']),
                         (2.0, [11200, 14000], own.peak_ram_gb))
        self.assertLessEqual(own.peak_ram_gb, cap)
        svc.runner.cancel_item(job['id'], job['items'][0]['id'])
        redux = svc.job([mid], {'scale': 2})
        self.assertEqual([s['supersample'] for s in redux['items'][0]['plan']['stages']], [1.5])
        svc.runner.cancel_item(redux['id'], redux['items'][0]['id'])
        card = svc.runner.finish_info(redux['items'][0]['plan']['minutes'], svc.runner._planned(svc.media.get(mid), 2, cap))
        self.assertEqual(card['turbo']['minutes'], round(own.minutes * round(0.37 * 0.66, 3), 1))
        est = svc.runner.estimate({'media_ids': [mid], 'settings': {'scale': 2}})['modes']['turbo']
        self.assertEqual((est['images'], est['refused'], est['minutes']), (1, [], card['single']['turbo']['minutes']))

    def test_under_replace_a_turbo_image_runs_its_own_plan_on_the_classic_executor_and_says_why(self):
        """REPLACE (CU_BES_EVERY_PLAN=1, a developer build): a Redux image of the size runs on the Large-image engine, and a
        Turbo image runs Turbo's own plan on the classic executor, its plan saying why (engine/executor.py 'mode')."""
        self.switch(True)
        with mock.patch.dict(os.environ, {'CU_BES_EVERY_PLAN': '1'}):
            self.assertTrue(engine_options.bes_every_plan_on())
            svc = self.service(ram_gb=RAM_PC)
            cap = float(svc.settings.get()['ram_cap_gb'])
            rec = {'width': 1200, 'height': 800}
            p = svc.runner._planned(rec, 2, cap, mode='turbo')
            self.assertEqual((getattr(p, 'engine', 'classic'), getattr(p, 'fallback', None)), ('classic', 'mode'))
            self.assertEqual([s.supersample for s in p.stages], [2.0])
            self.assertEqual(p.peak_ram_gb, engine_options.turbo_plan(1200, 800, 2, cap).peak_ram_gb)
            self.assertIsNone(engine_options.turbo_plan_reason(p, cap))

    @staticmethod
    def route_plan(svc, body):
        """POST /api/plan through the handler (api._Handler.r_plan), as tests/test_service3_fixes.py calls it."""
        from types import SimpleNamespace
        from service import api
        h_ = object.__new__(api._Handler)
        h_.app = SimpleNamespace(runner=svc.runner, media=svc.media, store=svc.store, log=svc.log, settings=svc.settings)
        got = {}
        h_._body = lambda: dict(body)
        h_._json = lambda status, b: got.update(status=status, body=b)
        api._Handler.r_plan(h_, {})
        return got

    def test_the_plan_endpoint_in_turbo_plans_turbos_own_plan(self):
        """POST /api/plan with mode 'turbo' answers with Turbo's own plan (2800 x 3500 on a 64 GB PC: supersample 2, render
        11200 x 14000, Turbo's peak), where Redux's answer is its supersample-1.5 plan; on a 32 GB PC's cap 3500 x 2188 is
        refused in Turbo's words with Turbo's own figure."""
        self.switch(True)
        svc = self.service(ram_gb=RAM_PC)
        body = {'width': 2800, 'height': 3500, 'scale': 2}
        turbo = self.route_plan(svc, dict(body, mode='turbo'))['body']
        redux = self.route_plan(svc, body)['body']
        self.assertTrue(turbo['ok'], turbo)
        self.assertEqual([(s['supersample'], s['render_size']) for s in turbo['stages']], [(2.0, [11200, 14000])])
        self.assertEqual(turbo['peak_ram_gb'], engine_options.turbo_plan(2800, 3500, 2, 59.0).peak_ram_gb)
        self.assertEqual([s['supersample'] for s in redux['stages']], [1.5])
        small = self.service(state='state-32', ram_gb=31.7)
        with self.assertRaises(R.ApiError) as cm:
            self.route_plan(small, {'width': 3500, 'height': 2188, 'scale': 2, 'mode': 'turbo'})
        self.assertEqual((cm.exception.code, cm.exception.data['reason']), ('turbo_unavailable', 'memory_all'))
        self.assertIn('Turbo needs about 50 GB of memory', cm.exception.message)

    def test_the_estimates_turbo_row_reads_turbos_own_plan(self):
        """On a 32 GB PC's cap 1920 x 1080 at 2x is lightened for Redux (its row warns ram_limited) and runs at supersample
        2 in Turbo: Turbo's row carries no lighter-setting warning, and counts Turbo's own peak."""
        self.switch(True)
        svc = self.service(ram_gb=31.7)
        hd = svc.add(strip_input(self.td / 'in', 'hd.png', 1920, 1080))
        modes = svc.runner.estimate({'media_ids': [hd], 'settings': {'scale': 2}})['modes']
        codes = {k: [w.get('code') for w in modes[k].get('warnings') or []] for k in ('standard', 'turbo')}
        self.assertIn('ram_limited', codes['standard'])
        self.assertNotIn('ram_limited', codes['turbo'])
        self.assertEqual(modes['turbo']['images'], 1)

    def test_a_turbo_memory_refusal_names_turbos_own_figure(self):
        """On a 32 GB PC's cap (29.2) 3500 x 2188 is refused in Turbo for memory with Turbo's own figure (about 50 GB), not
        Redux's lightest plan's, and 1920 x 1080 runs in Turbo."""
        self.switch(True)
        svc = self.service(ram_gb=31.7)
        cap = float(svc.settings.get()['ram_cap_gb'])
        self.assertEqual(cap, 29.2)
        big = svc.add(strip_input(self.td / 'in', 'big.png', 3500, 2188))
        hd = svc.add(strip_input(self.td / 'in', 'hd.png', 1920, 1080))
        with self.assertRaises(R.ApiError) as cm:
            svc.job([big], {'scale': 2, 'mode': 'turbo'})
        self.assertEqual((cm.exception.code, cm.exception.data['reason']), ('turbo_unavailable', 'memory_all'))
        self.assertIn('Turbo needs about 50 GB of memory', cm.exception.message)
        job = svc.job([hd], {'scale': 2, 'mode': 'turbo'})
        st, = job['items'][0]['plan']['stages']
        self.assertEqual(st['supersample'], 2.0)
        self.assertLessEqual(job['items'][0]['plan']['peak_ram_gb'], cap)
        with self.assertRaises(R.ApiError) as cm:
            svc.job([hd], {'scale': 2, 'mode': 'fast'})              # Bolt's model still refuses it there
        self.assertEqual(cm.exception.code, 'fast_unavailable')
        est = svc.runner.estimate({'media_ids': [hd], 'settings': {'scale': 2}})['modes']['turbo']
        self.assertEqual(est['images'], 1)
        self.assertIn('small_pc', [w.get('code') for w in est.get('warnings') or []])     # PT5 mark 2: the note's code

    def test_per_image_settings_take_turbo_and_its_limits(self):
        self.switch(True)
        svc = self.service()
        mid = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
        job = svc.job([mid], {'scale': 2})
        ref = [{'job_id': job['id'], 'item_id': job['items'][0]['id']}]
        out = svc.runner.set_item_settings(ref, {'scale': 2, 'mode': 'turbo'})
        self.assertEqual(out['refused'], [], out)
        self.assertEqual(svc.store.get(job['id'])['items'][0]['effective']['mode'], 'turbo')
        out = svc.runner.set_item_settings(ref, {'scale': 4, 'mode': 'turbo'})
        self.assertEqual([(r['code'], r['reason']) for r in out['refused']],
                         [('turbo_unavailable', 'Turbo upscales 2× only. Use Redux for larger sizes.')])

    def test_a_stored_turbo_image_whose_switch_went_off_fails_plainly_and_keeps_its_work(self):
        with mock.patch.dict(os.environ, {'CU_TURBO': '1'}), mock.patch.object(build_channel, 'CHANNEL', 'dev'):
            svc = self.service()
            mid = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
            job = svc.job([mid], {'scale': 2, 'mode': 'turbo'})
        self.switch(False)
        svc2 = self.service()                        # a restart on the same state with the switch off
        self.assertFalse(svc2.runner.health()['engine']['turbo']['available'])
        self.assertEqual(svc2.run_all(), [])
        it = svc2.item(job['id'])
        self.assertEqual(it['state'], 'failed', it)
        self.assertIn('Turbo is not available', it['message'])
        side = svc2.runner._sidecar(svc2.store.get(job['id']), it, {}, 'x' * 64, (1, 1))     # the record still reads
        self.assertEqual(side['effective']['mode'], 'turbo')

    def test_listed_halo_reduction_is_withheld_from_turbo_until_its_own_row_passes(self):
        """Turbo with Halo Reduction (beta) is its own row (PT3-H, engine_options.TURBO_HALO_PROVEN): while
        it has not passed, a Turbo image that asks for the option runs Turbo's finish without it and says so, and a Redux
        image of the same service takes it as before."""
        self.switch(True)
        with mock.patch.dict(os.environ, {'CU_FAKE_HALO': '1'}):
            self.assertFalse(engine_options.turbo_halo_on())
            svc = self.service()
            mid = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
            job = svc.job([mid], {'scale': 2, 'mode': 'turbo', 'halo_reduction': True})
            it = job['items'][0]
            self.assertIsNone(it['plan'].get('halo_fix'))
            self.assertIn(R.HALO_TURBO_NOTE, it['notes'])
            redux = svc.job([mid], {'scale': 2, 'halo_reduction': True})
            self.assertEqual(redux['items'][0]['plan'].get('halo_fix'), 'edge3f')
            self.assertNotIn(R.HALO_TURBO_NOTE, redux['items'][0]['notes'])
            self.assertEqual(svc.run_all(), [])
            self.done(svc, job['id'])
        g = next(g for k, g in pass_graphs(svc).items() if job['id'] in k)
        fin = [n['inputs'] for n in g.values() if n['class_type'] == 'ClaudeV4Finish']
        self.assertEqual([f.get('dehalo', 'off') for f in fin], ['off'])

    def test_with_its_proof_switch_turbos_last_pass_takes_it_on_the_classic_finish(self):
        """PT3-H's arm (a developer build with CU_HALO_REDUCTION=1): the option's clamp on Turbo's only pass, the graph
        Turbo's with Halo Reduction's post-pass."""
        self.switch(True)
        with mock.patch.dict(os.environ, {'CU_HALO_REDUCTION': '1'}):
            self.assertTrue(engine_options.turbo_halo_on())
            svc = self.service()
            mid = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
            job = svc.job([mid], {'scale': 2, 'mode': 'turbo', 'halo_reduction': True})
            self.assertEqual(job['items'][0]['plan'].get('halo_fix'), 'edge3f')
            self.assertNotIn(R.HALO_TURBO_NOTE, job['items'][0]['notes'])
            self.assertEqual(svc.run_all(), [])
            self.done(svc, job['id'])
        (prefix, g), = pass_graphs(svc).items()
        fin = [n['inputs'] for n in g.values() if n['class_type'] == 'ClaudeV4Finish']
        self.assertEqual([f.get('dehalo') for f in fin], ['edge3f'])
        self.assertEqual(sum(n['class_type'] == 'SamplerCustom' for n in g.values()), 2)


class TurboOff(Switch):
    def test_off_every_turbo_request_is_refused_as_before(self):
        self.switch(False)
        svc = self.service()
        mid = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
        with self.assertRaises(R.ApiError) as cm:
            svc.job([mid], {'scale': 2, 'mode': 'turbo'})
        self.assertEqual((cm.exception.code, cm.exception.message, cm.exception.data),
                         ('turbo_unavailable', 'Turbo is not available in this build.', {'reason': 'not_proven'}))
        self.assertFalse(engine_options.turbo_proven())


class TurboOnEveryCard(Switch):
    """Consumer hardware first (the owner): on 8, 12, 16, 24 and 32 GB cards, at Auto and Balanced, an image Bolt takes
    at 2x Default is taken by Turbo with the same stages and the same notes (a card too small for the classic plan's peak
    gets 5.0.2's spill note, never a refusal), its planned peak Turbo's own; an image Bolt refuses Turbo either runs on its
    own plan (2800 x 3500: supersample 2 on a 64 GB PC) or refuses for the same reason. Original settings (the reference
    profile) on an 8 GB card are the case that spills, so the notes are compared there too."""
    SIZES = ((640, 480), (2048, 2048), (3500, 2188), (2800, 3500))
    CARDS = {8: 7.99, 12: 11.99, 16: 15.99, 24: 23.99, 32: 31.84}

    def test_the_same_admission_as_bolt_on_every_card_and_profile(self):
        self.switch(True)
        svc = self.service()
        mids = {wh: svc.add(strip_input(self.td / 'in', f'{wh[0]}x{wh[1]}.png', *wh)) for wh in self.SIZES}
        noted = 0
        for gb, total in self.CARDS.items():
            card = {'index': 0, 'uuid': f'GPU-{gb}', 'name': f'NVIDIA Test {gb} GB', 'mem_total_gb': total,
                    'mem_free_gb': total - 1.0}
            svc.runner.gpu_list = lambda max_age=None, c=card: ([dict(c)], None)
            for profile in ('auto', 'balanced', 'reference'):
                svc.settings.update({'memory_profile': profile}, [0])
                for wh, mid in mids.items():
                    got = {}
                    for mode in ('fast', 'turbo'):
                        try:
                            job = svc.job([mid], {'scale': 2, 'mode': mode})
                            it = job['items'][0]
                            got[mode] = ('ok', json.dumps(it['plan'], sort_keys=True), it['notes'])
                            svc.runner.cancel_item(job['id'], it['id'])
                        except R.ApiError as e:
                            got[mode] = ('refused', (e.data or {}).get('reason'), None)
                    case = (gb, profile, wh)
                    if got['fast'][0] == 'ok':
                        self.assertEqual(got['turbo'][0], 'ok', case)
                        tp, bp = json.loads(got['turbo'][1]), json.loads(got['fast'][1])
                        self.assertEqual(tp['peak_ram_gb'], engine_options.turbo_plan(*wh, 2).peak_ram_gb, case)
                        self.assertEqual(dict(tp, peak_ram_gb=None), dict(bp, peak_ram_gb=None), case)
                        self.assertEqual(got['turbo'][2], got['fast'][2], case)
                        noted += bool(got['turbo'][2])
                    elif got['turbo'][0] == 'ok':
                        self.assertEqual([s['supersample'] for s in json.loads(got['turbo'][1])['stages']], [2.0], case)
                    else:
                        self.assertEqual(got['turbo'][1], got['fast'][1], case)
                    if wh == (2800, 3500):
                        self.assertEqual(got['turbo'][0], 'ok', case)     # the full setting on every card
        self.assertGreater(noted, 0)                     # the small-card spill note was met, in both modes alike
        self.assertEqual(svc.run_all(), [])


class PauseResumeStop(Switch):
    def test_a_paused_turbo_image_waits_and_runs_as_turbo_on_resume(self):
        self.switch(True)
        svc = self.service()
        mid = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
        svc.runner.pause()
        job = svc.job([mid], {'scale': 2, 'mode': 'turbo'})
        self.assertEqual(svc.run_all(timeout=5), [])
        self.assertEqual(svc.item(job['id'])['state'], 'queued')         # no new image starts while paused
        svc.runner.resume()
        self.assertEqual(svc.run_all(), [])
        done = self.done(svc, job['id'])
        self.assertEqual(done['run']['mode'], 'turbo')
        self.assertTrue(done['output'].endswith('_cu2x_turbo.png'))

    def test_a_stopped_turbo_image_queued_again_is_still_turbo(self):
        self.switch(True)
        svc = self.service()
        mid = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
        job = svc.job([mid], {'scale': 2, 'mode': 'turbo'})
        iid = job['items'][0]['id']
        svc.runner.stop_item(job['id'], iid)
        self.assertEqual(svc.item(job['id'])['state'], 'stopped')
        svc.runner.requeue_item(job['id'], iid)
        self.assertEqual(svc.item(job['id'])['effective']['mode'], 'turbo')
        self.assertEqual(svc.run_all(), [])
        done = self.done(svc, job['id'])
        self.assertEqual(done['run']['mode'], 'turbo')


class TheCardFactor(Switch):
    """A small card's time factor is its measured seconds per sampler window of the product stack (service/card_factor.py):
    a Turbo pass (cfg 1, no PAG) samples each window faster, so its timing records must not make the card read faster than
    it is for every other image. A Bolt pass on the same card folds as before."""
    def test_a_turbo_pass_leaves_the_cards_factor_and_a_bolt_pass_folds_as_before(self):
        from service import card_factor
        self.switch(True)
        svc = self.service()
        card = {'index': 0, 'uuid': 'GPU-12', 'name': 'NVIDIA Test 12 GB', 'mem_total_gb': 11.99, 'mem_free_gb': 11.0}
        svc.runner.gpu_list = lambda max_age=None: ([dict(card)], None)
        svc.runner.card_factors.record(card, 0.6)               # measured before: 0.6 s a window
        before = svc.runner.card_factors.factor(card)
        mid = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
        with mock.patch.dict(os.environ, {'CU_FAKE_WINDOW_S': '0.3'}):
            job = svc.job([mid], {'scale': 2, 'mode': 'turbo'})
            self.assertEqual(svc.run_all(), [])
            self.done(svc, job['id'])
            self.assertEqual(svc.runner.card_factors.factor(card), before)
            self.assertTrue(any(e.get('event') == 'card_timing_not_folded' for e in svc.events()))
            bolt = svc.job([mid], {'scale': 2, 'mode': 'fast'})
            self.assertEqual(svc.run_all(), [])
            self.done(svc, bolt['id'])
        self.assertLess(svc.runner.card_factors.factor(card), before)  # Bolt's 0.3 s windows fold in (EWMA)
        self.assertTrue(R.timing_folds({'1': {'class_type': 'KSampler'}}))
        self.assertFalse(R.timing_folds({'1': {'class_type': 'SamplerCustom'}}))
        self.assertGreater(before, card_factor.REF_S_PER_WINDOW)
