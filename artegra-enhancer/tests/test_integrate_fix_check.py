"""
could never reach 5.0.2's processor check, so the Large-image sizes stayed refused there. The service now says, on the
plan card (/api/inputs scales[s]), when a refused size is one only the check could lift (`probe`, with the reason's note),
asks for nothing while it answers, takes the window's request for a size the person chose (POST
/api/engine/processor-check), runs the check when the app is free, and changes /health limits.plans_key so the window
plans the image again; the size is then accepted.

In this process with the stub probe of tests/test_service3_probe.py (a script standing in for engine/bxf/selfprobe.py)
and the in-process service of tests/test_integ_large_image_job.py. Sizes and synthetic tables only."""
import os
from pathlib import Path
from unittest import mock

from engine import banded_plan
from service import bxf_probe, ui_facts
from service.errors import ApiError
from service.runner import Runner
import tests.test_integ_large_image_job as J
import tests.test_service3_g1u as G
from tests.test_service3_probe import StubProbe


class TheCheckIsReachableFromThePlanCard(G.ServiceBase):
    ram_gb = J.RAM_PC                    # a 64 GB PC (cap 59.0): 4x of 3500 x 2188 needs about 86 GB without a table

    def setUp(self):
        super().setUp()
        self.env = G.unmatched_env()
        self.stub = StubProbe(self.td, self.env)
        p = mock.patch.dict(os.environ, self.stub.vars)
        p.start()
        self.addCleanup(p.stop)
        # starting 4x of 3500 x 2188 asks for about 58 GB free in the work folder (a 122.5 MP finish's planes); these
        # tests start it to see the plan accepted and never run it, so this machine's free space is not asked
        p = mock.patch.object(Runner, '_check_free', lambda runner, path, need, label: None)
        p.start()
        self.addCleanup(p.stop)

    def join_probe(self, svc):
        t = svc.runner._probe_thread
        if t is not None:
            t.join(60)
        self.assertIsNone(svc.runner._probe_thread)

    def card(self, svc, mid):
        return svc.media.preview(svc.media.get(mid))['scales']

    def test_a_refused_size_the_check_could_lift_says_so_and_the_check_lifts_it(self):
        svc = self.service(env=self.env, probe=self.stub.command)
        mid = svc.add(J.strip_input(self.td / 'in', 'photo.png', 3500, 2188))
        key0 = svc.runner.plans_key()
        before = ui_facts.limits(J.RAM_PC, float(svc.settings.get()['ram_cap_gb']))
        sc = self.card(svc, mid)
        four = sc['4']
        self.assertFalse(four['ok'])
        self.assertEqual(four['probe']['code'], 'probe_needed')
        self.assertGreater(four['probe']['minutes'], 0)
        note = bxf_probe.say(bxf_probe.PROBE_POSSIBLE, four['probe']['minutes'])
        self.assertTrue(four['reason'].endswith(note), four['reason'])
        self.assertIn('memory', four['reason'])                                # the planner's own refusal comes first
        self.assertTrue(sc['2']['ok'] and 'probe' not in sc['2'])             # an accepted size carries nothing
        # answering the card asks for nothing (a GET has no side effect; nothing starts beside the person's images)
        self.assertIsNone(svc.runner.g1u.pending_request())
        self.assertEqual(svc.runner.plans_key(), key0)
        # the window asks for it for the size the person chose; it runs when the app is free
        got = svc.runner.request_processor_check({'media_ids': [mid], 'scale': 4})
        self.assertEqual(got['requested'], [mid])
        self.assertEqual(got['minutes'], four['probe']['minutes'])
        key1 = svc.runner.plans_key()
        self.assertNotEqual(key1, key0)                                      # the window plans the image again
        self.assertIsNotNone(svc.runner.g1u.pending_request())
        svc.runner._dispatch()                                               # nothing queued or running: it starts
        self.assertIsNotNone(svc.runner._probe_thread)
        self.join_probe(svc)
        self.assertEqual(svc.runner.g1u.source, 'local')
        self.assertNotEqual(svc.runner.plans_key(), key1)
        four = self.card(svc, mid)['4']
        self.assertTrue(four['ok'], four.get('reason'))
        self.assertNotIn('probe', four)
        job = svc.job([mid], {'scale': 4})                                   # and the start is accepted
        plan = job['items'][0]['plan']
        self.assertEqual(plan['engine'], 'banded')
        self.assertEqual(plan['banded']['finish_tier'], 'bxf')
        # the import page's figure follows the table the runner has: before the check what runs without a table
        # (about 70 MP here), after it the class's proven size, never less than the 4x it lifted
        lim = ui_facts.limits(J.RAM_PC, float(svc.settings.get()['ram_cap_gb']))
        self.assertEqual(lim['finish_table'], 'local')
        self.assertEqual(before['max_output_mp'], 70.0)
        self.assertGreaterEqual(lim['max_output_mp'], 3500 * 2188 * 16 / 1e6)
        w, h, f = lim['witness']
        self.assertTrue(svc.runner._planned({'width': w, 'height': h}, f, float(svc.settings.get()['ram_cap_gb'])).ok)

    def test_a_size_the_check_cannot_lift_says_only_the_planners_refusal_and_asks_nothing(self):
        svc = self.service(env=self.env, probe=self.stub.command)
        mid = svc.add(J.strip_input(self.td / 'in', 'photo.png', 3500, 2188))
        with mock.patch.dict(banded_plan.BANDED_PROVEN_MP, {'ws128': 100.0, 'pc64': 100.0, 'pc48': 100.0}):
            four = self.card(svc, mid)['4']                                  # 122.5 MP: above the class's proven size
            self.assertFalse(four['ok'])
            self.assertNotIn('probe', four)
            self.assertNotIn('processor', four['reason'])
            got = svc.runner.request_processor_check({'media_ids': [mid], 'scale': 4})
        self.assertEqual(got, {'requested': [], 'minutes': None})
        self.assertIsNone(svc.runner.g1u.pending_request())

    def test_a_committed_table_needs_no_check(self):
        svc = self.service(env=G.committed_env(1), probe=self.stub.command)
        mid = svc.add(J.strip_input(self.td / 'in', 'photo.png', 3500, 2188))
        four = self.card(svc, mid)['4']
        self.assertTrue(four['ok'], four.get('reason'))                      # the table applies: planned at once
        self.assertNotIn('probe', four)

    def test_the_request_is_checked(self):
        svc = self.service(env=self.env, probe=self.stub.command)
        for body in (None, {}, {'media_ids': 'm1', 'scale': 4}, {'media_ids': ['m1'], 'scale': 3}, {'media_ids': ['m1'], 'scale': True}):
            with self.assertRaises(ApiError):
                svc.runner.request_processor_check(body)
        self.assertEqual(svc.runner.request_processor_check({'media_ids': ['m000000000000'], 'scale': 4}),
                         {'requested': [], 'minutes': None})

    def test_a_failed_check_takes_the_note_away(self):
        svc = self.service(env=self.env, probe=self.stub.command)
        self.stub.mode('exit3')
        mid = svc.add(J.strip_input(self.td / 'in', 'photo.png', 3500, 2188))
        svc.runner.request_processor_check({'media_ids': [mid], 'scale': 4})
        key = svc.runner.plans_key()
        svc.runner._dispatch()
        self.join_probe(svc)
        self.assertNotEqual(svc.runner.plans_key(), key)                     # the window reads the card again
        four = self.card(svc, mid)['4']
        self.assertFalse(four['ok'])
        self.assertNotIn('probe', four)                                      # no check runs again this session
        self.assertNotIn('processor', four['reason'])


    def test_a_batch_started_while_the_check_runs_says_why_it_waits(self):
        """the check starts as soon as the app is free after the window asks; an image queued while it runs is held
        by the service with its sentence, which the window's row says (not a bare "Queued")."""
        self.held()

    def held(self):
        """The message of a small image queued while the check runs (and the job, as self.held_job)."""
        svc = self.service(env=self.env, probe=self.stub.command)
        self.stub.mode('sleep')
        big = svc.add(J.strip_input(self.td / 'in', 'photo.png', 3500, 2188))
        small = svc.add(J.strip_input(self.td / 'in', 'small.png', 640, 480))
        svc.runner.request_processor_check({'media_ids': [big], 'scale': 4})
        with mock.patch.object(bxf_probe, 'probe_seconds', return_value=1.0),                 mock.patch.object(bxf_probe, 'PROBE_KILL_GRACE_S', 0.5):
            svc.runner._dispatch()
            self.assertIsNotNone(svc.runner._probe_thread)
            job = svc.job([small], {'scale': 2})
            svc.runner._dispatch()                                           # nothing starts beside it
            self.assertEqual(svc.runner.ctx, {})
            msg = svc.item(job['id'])['message']
            self.assertTrue(msg.startswith(bxf_probe.PROBE_PREFIX), msg)
            self.held_job = svc.store.get(job['id'])
            self.join_probe(svc)
        return msg


class ThePlanCardWithoutTheCheck(J.Base):
    def test_with_the_check_off_the_card_is_501s(self):
        """The fake engine with no stand-ins (the demo service, every live walk): G1u is off, and the card is unchanged."""
        svc = J.InProcessService(self.td / 'state', J.RAM_PC)
        mid = svc.add(J.strip_input(self.td / 'in', 'photo.png', 3500, 2188))
        four = svc.media.preview(svc.media.get(mid))['scales']['4']
        self.assertNotIn('probe', four)
        self.assertEqual(svc.runner.plans_key(), 'off')


# ------------------------------------------------------------------ both halves joined: the window on the service's answers
try:                                     # the window half needs Qt; the service half above runs without it
    from tests.test_early_fix import qapp  # noqa: F401,E402
except Exception:                        # pragma: no cover
    qapp = None
def test_the_window_reaches_the_check_and_starts_the_size_it_lifted(qapp):
    """
    the window's Session.qml on the scripted service of tests/test_early_fix.py, each request passed to the real runner
    as the window sent it. Added at 4x, the 3500 x 2188 image is refused with the check's note and the scale stays
    choosable; the window asks for the check (once); the check runs when the app is free; /health limits.plans_key
    changes; the window reads /api/inputs again; the image is Ready, and the start the window posts is accepted."""
    import json
    import pytest
    if qapp is None:
        pytest.skip("PySide6 is not installed")
    from tests.test_early_fix import js, spin, stub_session
    case = TheCheckIsReachableFromThePlanCard('test_the_request_is_checked')
    case.setUp()
    try:
        svc = case.service(env=case.env, probe=case.stub.command)
        m = svc.add(J.strip_input(case.td / 'in', 'photo.png', 3500, 2188))
        cap = float(svc.settings.get()['ram_cap_gb'])
        items = lambda: [svc.media.preview(svc.media.get(m))]                       # noqa: E731
        health = lambda: {'limits': dict(ui_facts.limits(J.RAM_PC, cap), plans_key=svc.runner.plans_key())}  # noqa: E731
        root = stub_session(qapp, prefs={"newImages": {"mode": "standard", "look": "Default", "scale": 4}})
        js(root, "svc.connected = false; svc.fixtureMode = false; s.healthSeen = true")
        js(root, "s.health = %s" % json.dumps(health()))
        js(root, "s.plansChanged(s.health)")
        js(root, "s.mergeInputs(%s, true)" % json.dumps(items()))
        spin(qapp, 3)
        im = js(root, f's.byId["{m}"]')
        assert im["settings"]["scale"] == 4
        st = js(root, f'L.statusOf(s.byId["{m}"], null)')
        assert st["status"] == "tooLarge" and "measures this computer's processor" in st["sentence"], st
        assert js(root, f'L.scaleReason(4, "standard", s.rulesRedux, [s.byId["{m}"]])') == ""
        posted = [r for r in js(root, "svc.sent") if r["path"] == "/api/engine/processor-check"]
        assert [r["body"] for r in posted] == [{"media_ids": [m], "scale": 4}], posted
        assert svc.runner.request_processor_check(posted[0]["body"])["requested"] == [m]
        svc.runner._dispatch()
        case.join_probe(svc)
        assert svc.runner.g1u.source == 'local'
        # the window's next /health: the key changed, so it reads /api/inputs again, answered by the service now
        js(root, "svc.answer = function (method, path, body) { if (method === 'GET' && path === '/api/inputs') return "
                 "{ err: null, data: { items: %s } }; return null }" % json.dumps(items()))
        js(root, "s.health = %s" % json.dumps(health()))
        js(root, "s.plansChanged(s.health)")
        spin(qapp, 4)
        st = js(root, f'L.statusOf(s.byId["{m}"], null)')
        assert st["status"] == "ready", st
        assert js(root, "s.readyChecked.map(function (im) { return im.id })") == [m]
        # the start the window posts is the one the service accepts
        js(root, "svc.answer = function (method, path, body) { if (method === 'POST' && path === '/api/jobs') return "
                 "{ err: null, data: { id: 'j1', created: '2026-11-29T01:00:00', items: [] } }; return null }")
        js(root, 's.startGroups("Out", false, false, false)')
        spin(qapp, 4)
        body = [r["body"] for r in js(root, "svc.sent") if r["path"] == "/api/jobs"][-1]
        assert body["media_ids"] == [m] and body["settings"]["scale"] == 4
        job = svc.job(body["media_ids"], body["settings"])
        assert job['items'][0]['plan']['engine'] == 'banded'
        assert job['items'][0]['plan']['banded']['finish_tier'] == 'bxf'
    finally:
        case.tearDown()
        case.doCleanups()


def test_the_window_says_the_services_hold_for_the_check(qapp):
    """the row and the status row of an image the service holds for the processor check say the service's sentence
    (with its upper bound), in the waiting form a held image uses; the window's words match the service's constants."""
    import json
    import pytest
    if qapp is None:
        pytest.skip("PySide6 is not installed")
    from tests.test_early_fix import js, stub_session
    case = TheCheckIsReachableFromThePlanCard('test_a_batch_started_while_the_check_runs_says_why_it_waits')
    case.setUp()
    try:
        msg = case.held()
        job = case.held_job
    finally:
        case.tearDown()
        case.doCleanups()
    job = json.loads(json.dumps(job, default=str))
    job['items'][0]['message'] = msg                                         # as the service said it while the check ran
    root = stub_session(qapp)
    m = job['items'][0]['media_id']
    js(root, "s.images = [%s]" % json.dumps({"id": m, "name": "small.png", "w": 640, "h": 480, "scales": {},
                                              "settings": {"scale": 2, "mode": "standard"}, "run": None, "versions": []}))
    js(root, "s.mergeJob(%s)" % json.dumps(job))
    st = js(root, 'L.statusOf(s.byId["%s"], null)' % m)
    assert st["status"] == "waiting" and st["word"] == "Waiting for the processor check" and st["sentence"] == msg, st
    assert js(root, "L.CHECK_PREFIX") == bxf_probe.PROBE_PREFIX
    assert js(root, "L.READING_WAIT") == bxf_probe.PROBE_READING
    assert js(root, "L.checkWait({ state: 'queued', message: 'Waiting' })") == ""
    src = (Path(__file__).resolve().parents[1] / "ui" / "qml" / "Main.qml").read_text(encoding="utf-8")
    assert 'im.run.state === "queued" && L.checkWait(im.run) !== ""' in src
