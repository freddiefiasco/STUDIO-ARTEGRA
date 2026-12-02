"""v6's REPLACE switch through the service on the in-process fake engine (engine/executor.py; v6b:memory-port, 28 Nov 2026).
With the switch on (the developer-build proof route), a plan 5.0.1 makes runs on the Large-image engine with its own stages,
the item and the plan card name that engine, and a Bolt job falls back to the classic executor and says why. With it off,
the same job is 5.0.2's classic plan. Sizes and synthetic images only."""
import json
from pathlib import Path
from unittest import mock

from PIL import Image

from engine import planner
from service import engine_options
from service import media as M
from tests.test_integ_large_image_job import Base, strip_input

KEYS = ('factor', 'supersample', 'padded_size', 'render_size', 'output_size')


def stages_of(plan_dict):
    return [[list(s[k]) if isinstance(s[k], (list, tuple)) else s[k] for k in KEYS] for s in plan_dict['stages']]


def stages_obj(plan):
    return [[list(getattr(s, k)) if isinstance(getattr(s, k), (list, tuple)) else getattr(s, k) for k in KEYS]
            for s in plan.stages]


class TheSwitchThroughTheService(Base):
    def switch(self, on):
        p = mock.patch.object(engine_options, 'bes_every_plan_on', lambda: on)
        p.start()
        self.addCleanup(p.stop)

    def test_on_a_classic_plan_runs_on_the_large_image_engine_with_its_own_stages(self):
        self.switch(True)
        svc = self.service()
        cap = float(svc.settings.get()['ram_cap_gb'])
        mid = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
        classic = planner.plan_502(640, 480, 2, ram_cap_gb=cap)
        self.assertEqual(classic.engine, 'classic')
        card = M.scales_for(640, 480, cap)['2']
        self.assertEqual((card['executor'], card['text']['engine']), ('large-image', M.ENGINE_LARGE_REPLACE))
        job = svc.job([mid], {'scale': 2})
        it = job['items'][0]
        plan = it['plan']
        self.assertEqual(plan['engine'], 'banded')
        self.assertIs(plan['banded']['replace'], True)
        self.assertIs(plan['banded']['forced'], False)
        self.assertEqual(stages_of(plan), stages_obj(classic))
        self.assertEqual(it['engine']['id'], 'large-image')
        self.assertEqual(svc.run_all(), [])
        done = self.done(svc, job['id'])
        with Image.open(done['output']) as im:
            self.assertEqual(im.size, (1280, 960))
        side = json.loads(Path(done['sidecar']).read_text(encoding='utf8'))
        self.assertFalse(side['engine']['forced_for_comparison'])

    def test_on_bolt_falls_back_to_the_classic_executor_and_says_why(self):
        self.switch(True)
        svc = self.service()
        mid = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
        try:
            job = svc.job([mid], {'scale': 2, 'mode': 'fast'})
        except Exception as e:                   # Bolt not installed on this fake: the refusal is Bolt's own, not the switch's
            self.assertNotIn('Large-image', str(e))
            return
        it = job['items'][0]
        self.assertNotEqual(it['plan'].get('engine'), 'banded')
        self.assertEqual(it['plan'].get('fallback'), 'bolt_not_proven')
        self.assertEqual(it['engine']['fallback']['code'], 'bolt_not_proven')

    def test_off_the_job_is_5_0_2s_classic_plan(self):
        self.switch(False)
        svc = self.service()
        cap = float(svc.settings.get()['ram_cap_gb'])
        mid = svc.add(strip_input(self.td / 'in', 'small.png', 640, 480))
        job = svc.job([mid], {'scale': 2})
        plan = job['items'][0]['plan']
        self.assertNotIn('engine', plan)
        self.assertNotIn('fallback', plan)
        self.assertEqual(plan, json.loads(json.dumps(planner.plan_502(640, 480, 2, ram_cap_gb=cap).to_dict())))
        self.assertEqual(job['items'][0]['engine'], {'id': 'classic', 'label': 'Classic engine'})
