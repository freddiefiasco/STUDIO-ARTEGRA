"""
speed port's records in a real job (the fake engine runs the graph the service sends).

1 A Bolt request made while Bolt's files are being checked waits once, before the runner's lock is taken: /health
  answers while it waits, and n images wait once, not n times.
2 After the progress feed drops and reconnects in the middle of a pass, the live picture takes the pass and its index
  from the next frame of the pass (every engine frame carries them); `pass` is not None after the reconnect.
4 The provisional run of a batch's images is planned with the whole batch counted as waiting and not behind the
  topology in use, so only a lone image is planned as shared."""
import io
import json
import os
import threading
import time
import unittest
from unittest import mock

from PIL import Image

from service import build_channel, gpu_policy, live, runner
from tests.service.helpers import rmtree, tmpdir
from tests.service.test_qa_engine import FAST, InProc, wait

CHECKING = 'Bolt is not ready yet: its files are still being checked. Try again in a moment.'


class WaitOnceOutsideTheLock(unittest.TestCase):
    def setUp(self):
        self.d = tmpdir('cu-gate1-')
        self._env = mock.patch.dict(os.environ, dict(FAST, CU_FAST_TEST='1', CU_FAKE_STAGE_SECONDS='30'))
        self._env.start()
        from engine import fast_recipe
        self._recipe = fast_recipe.RECIPE
        self.s = InProc(self.d)

    def tearDown(self):
        from engine import fast_recipe
        try:
            self.s.stop()
        finally:
            fast_recipe.RECIPE = self._recipe
            self._env.stop()
            rmtree(self.d)

    def checking(self, r, held):
        return [mock.patch.object(r, '_fast_check_due', return_value=True),
                mock.patch.object(r, '_refresh_health', return_value=None),
                mock.patch.object(r, '_snap_ready', held), mock.patch.object(r, '_fast_files_ok', None),
                mock.patch.object(runner, 'FAST_CHECK_WAIT_S', 4.0)]

    def test_n_images_wait_once_and_health_answers_meanwhile(self):
        s, r = self.s, self.s.runner
        jid = s.job(s.inputs(4), {'scale': 2})
        wait(lambda: s.item(jid, 'i001')['state'] == 'running' or None, timeout=60)
        waiting = [{'job_id': jid, 'item_id': i} for i in ('i002', 'i003', 'i004')]
        held = threading.Event()
        patches = self.checking(r, held)
        for p in patches:
            p.start()
        try:
            self.assertEqual(r.fast_info()['reason'], 'checking')
            out = {}

            def ask():
                t0 = time.monotonic()
                out['res'] = r.set_item_settings(waiting, {'scale': 2, 'mode': 'fast', 'preset': 'Default'})
                out['s'] = time.monotonic() - t0
            th = threading.Thread(target=ask)
            th.start()
            time.sleep(0.3)
            t0 = time.monotonic()
            h = r.health()
            health_s = time.monotonic() - t0
            got_lock = r._lock.acquire(timeout=0.5)
            if got_lock:
                r._lock.release()
            th.join(30)
            self.assertTrue(got_lock, 'the runner lock was held while the request waited')
            self.assertLess(health_s, 2.6)      # /health's own start-up wait is 2 s; the request waits 4 s
            self.assertIn('engine', h)
            self.assertGreaterEqual(out['s'], 3.9)
            self.assertLess(out['s'], 2 * 4.0, 'three images waited more than once')
            self.assertEqual(out['res']['applied'], [])
            self.assertEqual([x['reason'] for x in out['res']['refused']], [CHECKING] * 3)
        finally:
            for p in reversed(patches):
                p.stop()
        r.cancel_job(jid)

    def test_a_requeue_waits_before_the_lock(self):
        s, r = self.s, self.s.runner
        jid = s.job(s.inputs(2), {'scale': 2})
        wait(lambda: s.item(jid, 'i001')['state'] == 'running' or None, timeout=60)
        r.cancel_item(jid, 'i002')
        wait(lambda: s.item(jid, 'i002')['state'] == 'cancelled' or None, timeout=30)
        held = threading.Event()
        patches = self.checking(r, held)
        for p in patches:
            p.start()
        try:
            err = {}

            def ask():
                try:
                    r.requeue_item(jid, 'i002', settings={'scale': 2, 'mode': 'fast', 'preset': 'Default'})
                except Exception as e:      # the ApiError the route answers with
                    err['e'] = e
            th = threading.Thread(target=ask)
            th.start()
            time.sleep(0.3)
            got_lock = r._lock.acquire(timeout=0.5)
            if got_lock:
                r._lock.release()
            th.join(30)
            self.assertTrue(got_lock, 'the runner lock was held while the requeue waited')
            self.assertEqual(getattr(err.get('e'), 'message', None), CHECKING)
        finally:
            for p in reversed(patches):
                p.stop()
        r.cancel_job(jid)


def jpeg(color, size):
    buf = io.BytesIO()
    Image.new('RGB', size, color).save(buf, format='JPEG', quality=95)
    return buf.getvalue()


def canvas():
    src = Image.new('RGB', (512, 512), (90, 90, 90))
    return live.LiveCanvas('j1', 'i001', 'm1', 0, 1, (512, 512), 2.0, (512, 512), {'structure': '19', 'detail': '15'},
                           'detailed', [0], source=src, run_order=['detail', 'structure'], groups=True)


def frame(c, kind, node, pass_no, step=0, **extra):
    meta = {'kind': kind, 'image': kind == 'win', 'source': 'taesd', 'node': node, 'pass': pass_no, 'step': step, 'steps': 4,
            'rect_latent': [0, 0, 32, 32], 'canvas_latent': [128, 128], 'card': 0}
    meta.update(extra)
    c.on_frame(meta, jpeg((200, 40, 40), (256, 256)) if kind == 'win' else b'')


class ThePassAfterAReconnect(unittest.TestCase):
    def test_the_pass_is_taken_from_any_frame_of_it(self):
        c = canvas()
        frame(c, 'init', '15', 1, step=-1)
        frame(c, 'win', '15', 1, step=0)
        self.assertEqual((c.snapshot('/x')['pass'], c.snapshot('/x')['pass_index']), ('detail', 1))
        # the feed drops: pass 1 ends and pass 2's init frame is lost; the first frames after the reconnect are pass 2's
        frame(c, 'start', '19', 2, step=1)
        frame(c, 'win', '19', 2, step=1)
        snap = c.snapshot('/x')
        self.assertEqual((snap['pass'], snap['pass_index']), ('structure', 2))

    def test_a_canvas_that_never_saw_an_init_names_the_pass(self):
        c = canvas()
        frame(c, 'group', '15', 1, step=2, state='start', index=0, n=2, total=4, windows_latent=[[0, 0, 32, 32]], phase='cfg')
        snap = c.snapshot('/x')
        self.assertIsNotNone(snap['pass'])
        self.assertEqual((snap['pass'], snap['pass_index']), ('detail', 1))
        frame(c, 'win', '15', 1, step=2)
        self.assertEqual(c.snapshot('/x')['pass'], 'detail')

    def test_frames_without_a_pass_change_nothing(self):
        c = canvas()
        frame(c, 'init', '15', 1, step=-1)
        c.on_frame({'kind': 'start', 'node': '19', 'step': 1, 'steps': 4, 'rect_latent': [0, 0, 32, 32], 'card': 0})
        self.assertEqual(c.snapshot('/x')['pass'], 'detail')


class TheBatchsFirstAnswer(unittest.TestCase):
    def setUp(self):
        self.d = tmpdir('cu-gate4-')
        self._env = mock.patch.dict(os.environ, dict(FAST, CU_FAKE_GPUS='2', CU_FAKE_STAGE_SECONDS='30'))
        self._env.start()
        self.s = InProc(self.d)

    def tearDown(self):
        try:
            self.s.stop()
        finally:
            self._env.stop()
            rmtree(self.d)

    def test_a_batch_is_planned_one_image_per_card_and_a_lone_image_as_before(self):
        s, r = self.s, self.s.runner
        calls = []
        real = r._cards_if_started

        def spy(mode, match, plan, queued=1, running=0):
            calls.append((queued, running))
            return real(mode, match, plan, queued, running)
        lone = s.job(s.inputs(1), {'scale': 2})
        wait(lambda: s.item(lone, 'i001')['state'] == 'running' or None, timeout=60)
        with mock.patch.object(r, '_cards_if_started', side_effect=spy):
            # the topology in use is the lone image's; before the fix the batch read it and every image showed it
            r._topology = gpu_policy.Topology('split', [(0, 1)], 'test: one image on both cards')
            jid = s.job(s.inputs(3, start=5), {'scale': 2})
            job = s.store.get(jid)
        self.assertTrue(calls)
        self.assertTrue(all(q >= 3 and run == 0 for q, run in calls[-3:]), calls)
        self.assertEqual([it['run']['split'] for it in job['items']], [False, False, False])
        r.cancel_job(jid)
        r.cancel_job(lone)


class SpeedPortRecords(unittest.TestCase):
    """With the port's proof switch on (CU_SPEED_PORT=1), the graph the service sends carries `threads` and `fast`, and the
    stage's timings say what ran; with it off the graph and the records are the Beta's (test_service_prompt_identity)."""

    def setUp(self):
        self.d = tmpdir('cu-speed-')

    def tearDown(self):
        rmtree(self.d)

    def run_one(self, on):
        env = dict(FAST, CU_SPEED_PORT='1' if on else '0')
        with mock.patch.object(build_channel, 'CHANNEL', 'dev'), mock.patch.dict(os.environ, env):   # a proof switch: dev only
            s = InProc(self.d / ('on' if on else 'off'))
            try:
                jid = s.job(s.inputs(1), {'scale': 2})
                wait(lambda: s.item(jid)['state'] == 'done' or None, timeout=120)
                prompts = s.prompts()
                assert len(prompts) == 1, sorted(prompts)
                g = next(iter(prompts.values()))
                g = g.get('prompt', g)
                return g, s.raw(jid)
            finally:
                s.stop()

    def test_on_and_off(self):
        g_off, it_off = self.run_one(False)
        g_on, it_on = self.run_one(True)
        self.assertFalse(any('threads' in n['inputs'] or 'fast' in n['inputs'] for n in g_off.values()))
        self.assertNotIn('speed_port', it_off['timings']['stages'][0])
        self.assertNotIn('speed', it_off['plan']['stages'][0])
        fin = [n for n in g_on.values() if n['class_type'] == 'ClaudeV4Finish']
        dat = [n for n in g_on.values() if n['class_type'] == 'ClaudeUpscaleModelTiled']
        self.assertEqual(len(fin), 1)
        self.assertGreaterEqual(fin[0]['inputs']['threads'], 2)
        self.assertEqual([n['inputs']['fast'] for n in dat], [True])
        rec = it_on['timings']['stages'][0]['speed_port']
        self.assertEqual((rec['finish_threads'], rec['dat2_masks'], rec['off_because']),
                         (fin[0]['inputs']['threads'], 'fake', None))
        self.assertIs(it_on['plan']['stages'][0]['speed'], True)
        strip = lambda g: {k: dict(v, inputs={a: b for a, b in v['inputs'].items() if a not in ('threads', 'fast')})
                           for k, v in g.items()}
        a, b = strip(g_on), strip(g_off)
        names = lambda g: json.dumps(g)
        self.assertEqual(sorted(a), sorted(b))
        self.assertEqual([v['class_type'] for k, v in sorted(a.items())], [v['class_type'] for k, v in sorted(b.items())])


if __name__ == '__main__':
    unittest.main()
