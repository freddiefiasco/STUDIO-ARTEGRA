"""Halo Reduction (beta) through the service with the fake engine (the in-process service of tests/test_integ_large_image_job.py):
a job that sets halo_reduction runs it on the Large-image engine's last pass only. A 4x job (a developer build's force
switch: the Classic plan's two passes through the Large-image engine, every Large-image plan counting the banded finish)
with the setting on and its planes kept: the plan carries halo_fix 'edge3f' and its last pass dehalo_f 4.0; the last pass's
finish prompt has dehalo, the anchor plane and anchor_factor 4.0, the first pass's has none; the kept anchor plane holds the
bytes of the anchor (the original resampled to that pass's input with Pillow's bilinear, reflect-padded); the sidecar
names the halo constant. A Classic engine job with the setting on keeps its Classic plan and graph and says in its notes and
sidecar that its finish is 5.0.1's. Sizes and synthetic images only."""
import json
import unittest
import uuid
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from engine import banded_plan, planes
from service import build_channel, images
from service import runner as R
from tests.test_integ_large_image_job import Base, strip_input


def finishes(svc):
    """[(prefix, finish inputs)] of every CUFinishBanded the engine was given."""
    out = []
    for g in svc.prompts():
        for n in g.values():
            if n['class_type'] == 'CUFinishBanded':
                out.append((n['inputs']['filename_prefix'], n['inputs'], g))
    return out


class TheOptionThroughTheService(Base):
    def setUp(self):
        """v6 (v6b:memory-port): the service lists and takes the setting only where the engine applies it
        (ui_facts.halo_listed, engine_options.HALO_REDUCTION_PORTED, off until the classic path carries it). These cases are
        5.0.2's own path for it, so they run with the listing on."""
        super().setUp()
        from engine import proof_gates
        from service import engine_options
        p = mock.patch.object(engine_options, 'HALO_REDUCTION_PORTED', True)
        p.start()
        self.addCleanup(p.stop)
        from tests.proof_grant import grant
        rows = grant('HALO_REDUCTION_PORTED')
        g = mock.patch.dict(proof_gates.PASSED, rows)          # its gate (v6b:engine-fix): listed only with its rows passed
        g.start()
        self.addCleanup(g.stop)

    def test_a_4x_job_runs_it_on_its_last_pass_with_the_anchor(self):
        svc = self.service()
        src = self.td / 'in'
        mid = svc.add(strip_input(src, 'card.png', 640, 480))
        body = {'client_request_id': uuid.uuid4().hex, 'media_ids': [mid], 'settings': {'scale': 4, 'halo_reduction': True},
                'output_dir': str(svc.cfg.default_output_dir), 'dev_force_engine': 'banded', 'dev_keep_planes': True}
        with mock.patch.object(banded_plan, 'BXF_AVAILABLE', True), mock.patch.object(build_channel, 'CHANNEL', 'dev'):
            job, _ = svc.runner.create_job(body)
            plan = job['items'][0]['plan']
            self.assertEqual(plan['engine'], 'banded')
            self.assertEqual(plan['banded']['halo_fix'], 'edge3f')
            self.assertEqual([s.get('dehalo_f') for s in plan['stages']], [None, 4.0])
            self.assertNotIn('dehalo_f', plan['stages'][0])
            self.assertEqual(job['items'][0]['notes'], [])
            self.assertEqual(svc.run_all(), [])
        it = self.done(svc, job['id'])
        fins = finishes(svc)
        by_stage = {p.rsplit('_s', 1)[1]: inp for p, inp, _ in fins}
        self.assertEqual(sorted(by_stage), ['0', '1'])
        self.assertFalse({'dehalo', 'anchor', 'anchor_factor'} & set(by_stage['0']))
        last = by_stage['1']
        self.assertEqual((last['dehalo'], last['anchor_factor']), ('edge3f', 4.0))
        g = next(g for p, inp, g in fins if p.endswith('_s1'))
        anchor_node = g[last['anchor'][0]]
        self.assertEqual(anchor_node['class_type'], 'CUPlaneInput')
        self.assertTrue(anchor_node['inputs']['plane'].endswith('planes/s1/anchor.plane'), anchor_node['inputs']['plane'])
        # the kept anchor plane: the anchor bytes
        st = plan['stages'][1]
        kept = sorted((svc.cfg.work_dir / job['id'] / it['id']).rglob('anchor.plane'))
        self.assertEqual(len(kept), 1, kept)
        with Image.open(src / 'card.png') as im:
            orig = np.asarray(im.convert('RGB'))
        iw, ih = st['input_size']
        want = images.pad_reflect(np.asarray(Image.fromarray(orig).resize((iw, ih), Image.BILINEAR)), tuple(st['padded_size']))
        got = planes.validate(kept[0]).read_rows(0, st['padded_size'][1])
        self.assertEqual(got.shape, want.shape)
        self.assertEqual(int(np.count_nonzero(got != want)), 0)
        side = json.loads(Path(it['sidecar']).read_text(encoding='utf8'))
        self.assertEqual(side['engine']['halo_fix'], 'edge3f')
        self.assertIs(side['effective']['halo_reduction'], True)

    def test_the_halo_route_runs_through_the_service_to_done(self):
        """v6b:engine-fix (executor.halo_route): a classic plan whose last pass has no room for the clamp (here made
        so by a charge too large for any computer) runs on the Large-image engine with its own stages and the clamp, to done:
        the plan is the route's (replace_plan 'halo', the classic's supersamples), the last pass's finish has dehalo, the
        anchor and anchor_factor 4.0 and the first has none, and the sidecar names the halo constant. Its first run anywhere
        (H-R6 is its GPU row)."""
        from engine import planner
        svc = self.service()
        src = self.td / 'in'
        mid = svc.add(strip_input(src, 'card.png', 640, 480))
        body = {'client_request_id': uuid.uuid4().hex, 'media_ids': [mid], 'settings': {'scale': 4, 'halo_reduction': True},
                'output_dir': str(svc.cfg.default_output_dir), 'dev_keep_planes': True}
        classic = planner.plan_502(640, 480, 4, ram_cap_gb=float(svc.settings.get()['ram_cap_gb']))
        with mock.patch.object(banded_plan, 'BXF_AVAILABLE', True), mock.patch.object(build_channel, 'CHANNEL', 'dev'), \
                mock.patch.object(planner, 'halo_charge_gb', lambda out_mp: 1000.0):
            job, _ = svc.runner.create_job(body)
            plan = job['items'][0]['plan']
            self.assertEqual(plan['engine'], 'banded')
            self.assertEqual((plan['banded']['replace_plan'], plan['banded']['replace'], plan['banded']['forced']),
                             ('halo', True, False))
            self.assertEqual(plan['banded']['halo_fix'], 'edge3f')
            self.assertNotIn('fallback', plan)
            self.assertEqual([s['supersample'] for s in plan['stages']], [float(s.supersample) for s in classic.stages])
            self.assertEqual([s.get('dehalo_f') for s in plan['stages']], [None, 4.0])
            self.assertEqual(svc.run_all(), [])
        it = self.done(svc, job['id'])
        by_stage = {p.rsplit('_s', 1)[1]: inp for p, inp, _ in finishes(svc)}
        self.assertEqual(sorted(by_stage), ['0', '1'])
        self.assertFalse({'dehalo', 'anchor', 'anchor_factor'} & set(by_stage['0']))
        self.assertEqual((by_stage['1']['dehalo'], by_stage['1']['anchor_factor']), ('edge3f', 4.0))
        side = json.loads(Path(it['sidecar']).read_text(encoding='utf8'))
        self.assertEqual(side['engine']['halo_fix'], 'edge3f')
        self.assertIs(side['effective']['halo_reduction'], True)

    def test_a_classic_job_runs_it_on_its_last_pass(self):
        """v6 (v6b:memory-port): the Classic engine carries the option too. A 2x job keeps its Classic plan's stages and
        graph with the finish's one input added; the setting off is 5.0.1's plan and graphs; no note; the sidecar names it."""
        svc = self.service()
        mid = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
        on = svc.job([mid], {'scale': 2, 'halo_reduction': True})
        off = svc.job([mid], {'scale': 2})
        a, b = on['items'][0], off['items'][0]
        self.assertNotIn('engine', a['plan'])
        self.assertEqual(a['plan']['halo_fix'], 'edge3f')
        self.assertEqual([s.get('dehalo_f') for s in a['plan']['stages']], [2.0])
        strip = lambda p: [{k: v for k, v in s.items() if k not in ('dehalo_f', 'minutes')} for s in p['stages']]
        self.assertEqual(strip(a['plan']), strip(b['plan']))
        self.assertNotIn('halo_fix', b['plan'])
        self.assertEqual((a['notes'], b['notes']), ([], []))
        self.assertEqual(svc.run_all(), [])
        fins = [(n['inputs']['filename_prefix'] if 'filename_prefix' in n['inputs'] else None, n)
                for g in svc.prompts() for n in g.values() if n['class_type'] == 'ClaudeV4Finish']
        self.assertEqual(sorted(str(n['inputs'].get('dehalo')) for _, n in fins), ['None', 'edge3f'])
        self.assertFalse(any('anchor' in n['inputs'] for _, n in fins))
        side = json.loads(Path(self.done(svc, on['id'])['sidecar']).read_text(encoding='utf8'))
        self.assertEqual(side['engine']['halo_fix'], 'edge3f')
        self.assertNotIn(R.HALO_CLASSIC_NOTE, side['notes'])
        side_off = json.loads(Path(self.done(svc, off['id'])['sidecar']).read_text(encoding='utf8'))
        self.assertNotIn('halo_fix', side_off['engine'])

    def test_a_classic_4x_job_gives_its_last_pass_the_anchor(self):
        svc = self.service()
        src = self.td / 'in'
        mid = svc.add(strip_input(src, 'card.png', 640, 480))
        written = {}
        real = images.save_png_atomic

        def save(arr, path, **kw):
            if str(path).endswith('_anchor.png'):
                written[Path(path).name] = np.array(arr)
            return real(arr, path, **kw)
        with mock.patch.object(R.images, 'save_png_atomic', save):
            job = svc.job([mid], {'scale': 4, 'halo_reduction': True})
            plan = job['items'][0]['plan']
            self.assertNotIn('engine', plan)
            self.assertEqual([s.get('dehalo_f') for s in plan['stages']], [None, 4.0])
            self.assertEqual(svc.run_all(), [])
        self.done(svc, job['id'])
        graphs = svc.prompts()
        fin = {}
        for g in graphs:
            for k, n in g.items():
                if n['class_type'] == 'ClaudeV4Finish':
                    save_node = next(x for x in g.values() if x['class_type'] == 'SaveImage')
                    fin[save_node['inputs']['filename_prefix'].rsplit('_s', 1)[1]] = (g, k, n)
        self.assertEqual(sorted(fin), ['0', '1'])
        self.assertFalse({'dehalo', 'anchor', 'anchor_factor'} & set(fin['0'][2]['inputs']))
        g, k, n = fin['1']
        self.assertEqual((n['inputs']['dehalo'], n['inputs']['anchor_factor']), ('edge3f', 4.0))
        anchor = g[n['inputs']['anchor'][0]]
        self.assertEqual(anchor['class_type'], 'LoadImage')
        self.assertEqual(n['inputs']['anchor'][0], str(max(int(x) for x in g)))
        self.assertEqual(list(written), [anchor['inputs']['image']])
        st = plan['stages'][1]
        with Image.open(src / 'card.png') as im:
            orig = np.asarray(im.convert('RGB'))
        want = images.halo_anchor(orig, st['input_size'], st['padded_size'])
        got = written[anchor['inputs']['image']]
        self.assertEqual(got.shape, want.shape)
        self.assertEqual(int(np.count_nonzero(got != want)), 0)

    def test_a_setting_that_is_not_true_or_false_is_refused_at_submit(self):
        svc = self.service()
        mid = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
        with self.assertRaises(R.ApiError) as cm:
            svc.job([mid], {'scale': 2, 'halo_reduction': 'yes'})
        self.assertEqual(cm.exception.code, 'bad_settings')
        self.assertIn('Halo Reduction (beta)', cm.exception.message)


if __name__ == '__main__':
    unittest.main()
