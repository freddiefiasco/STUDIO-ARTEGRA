"""v6 Bolt at 4x through the service on the in-process fake engine (tests/test_integ_large_image_job.py's service; v6b:memory-port,
29 Nov 2026): in a developer build with CU_BOLT_4X=1 a Bolt 4x job runs both of its passes with Bolt's recipe (the LoRA and
its 8 steps on each pass), its first pass the graph a Bolt 2x job of the same image makes, and finishes; with the switch
off the same request is refused for its scale in Bolt's words. Sizes and synthetic images only."""
import json
import os
from unittest import mock

from PIL import Image

from service import build_channel
from service import runner as R
from tests.test_integ_large_image_job import Base, strip_input


def stage_graphs(svc):
    """{prefix: graph} of every pass the engine was given."""
    out = {}
    for g in svc.prompts():
        save = [n for n in g.values() if n['class_type'] == 'SaveImage']
        if save:
            out[save[0]['inputs']['filename_prefix']] = g
    return out


def canon(g, prefix):
    """A pass graph with its job's own names taken out (its input and output names), for comparing two jobs' passes."""
    s = json.dumps(g, sort_keys=True)
    return s.replace(prefix, 'PREFIX')


class BoltAt4xThroughTheService(Base):
    def switch(self, on):
        for p in (mock.patch.dict(os.environ, {'CU_BOLT_4X': '1' if on else '0'}),
                  mock.patch.object(build_channel, 'CHANNEL', 'dev')):
            p.start()
            self.addCleanup(p.stop)

    def test_on_a_4x_bolt_job_runs_both_passes_with_bolts_recipe(self):
        self.switch(True)
        svc = self.service()
        if not svc.runner.fast_info().get('available'):
            self.skipTest('Bolt is not offered by this fake engine: ' + str(svc.runner.fast_info().get('reason')))
        mid = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
        two = svc.job([mid], {'scale': 2, 'mode': 'fast'})
        self.assertEqual(svc.run_all(), [])
        self.done(svc, two['id'])
        g2 = stage_graphs(svc)
        four = svc.job([mid], {'scale': 4, 'mode': 'fast'})
        it = four['items'][0]
        self.assertEqual([float(s['supersample']) for s in it['plan']['stages']], [2.0, 2.0])
        self.assertEqual(it['run']['mode'], 'fast')
        self.assertEqual(len(it['run'].get('stage_factors') or []), 2)
        self.assertEqual(svc.run_all(), [])
        done = self.done(svc, four['id'])
        with Image.open(done['output']) as im:
            self.assertEqual(im.size, (2560, 1920))
        g4 = {k: v for k, v in stage_graphs(svc).items() if k not in g2}
        self.assertEqual(sorted(k.rsplit('_s', 1)[1] for k in g4), ['0', '1'])
        for k, g in g4.items():
            self.assertTrue(any(n['class_type'] == 'LoraLoaderModelOnly' for n in g.values()), k)
            ks = [n['inputs'] for n in g.values() if n['class_type'] == 'KSampler']
            self.assertTrue(ks and all(x['steps'] == 8 for x in ks), k)
        (p2, a), = g2.items()
        p40 = next(k for k in g4 if k.endswith('_s0'))
        self.assertEqual(canon(g4[p40], p40), canon(a, p2))         # the first pass is Bolt 2x's own graph
        side = json.loads(open(done['sidecar'], encoding='utf8').read())
        self.assertEqual(side['engine']['graph'], 'engine/fast_recipe.py')

    def test_off_a_4x_bolt_request_is_refused_for_its_scale(self):
        self.switch(False)
        svc = self.service()
        if not svc.runner.fast_info().get('available'):
            self.skipTest('Bolt is not offered by this fake engine')
        mid = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
        with self.assertRaises(R.ApiError) as cm:
            svc.job([mid], {'scale': 4, 'mode': 'fast'})
        self.assertIn('Bolt upscales 2× only', cm.exception.message)
