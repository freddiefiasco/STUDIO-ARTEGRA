"""
tested here first (red at 74fa86ab).

  idle engine holds and reuses for the next image, so a warm RTX 5090 was told "2x may fail" before every run that
  followed another (the integration's GPU walks: 17.08 GB raw, 30.7 GB by the service's own count, 19 GB floor).
  it, a moment after the service carried the batch on.
  then warned about an image the person had removed on purpose; the service deleted it from under the pause.
  answer, when it came before /api/inputs, counted as the first one, so a failed run's settings went over a later
  edit (C2-4).
  exit code, whose only recovery repeats it.

Harnesses: the real window offscreen playing recordings (tests/test_early_wp5_window.py's and tests/test_hunt2_fix.py's
probes), Session.qml with a scripted service (tests/test_early_fix.py STUB), the real window with the demo service and
the fake engine (tests/qa/drive_v6.py), and the service's own functions. Nothing uses a graphics card.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "tests" / "qa" / "drive_v6.py"
sys.path.insert(0, str(ROOT / "tools"))

GIB = 1 << 30
# the integration's GPU walks (a render node with one RTX 5090, 64 GB): each moment's /health
# engine.workers[0].vram_free_gb (raw) and engine.split.cards[0].vram_free_gb (this app's idle engine counted free)
RECORDED = {"W1-ready": ("idle", 18.95, 30.7), "W2-ready": ("idle", 17.08, 30.7), "W3-done": ("idle", 14.37, 30.7),
            "W4-done": ("idle", 15.08, 30.7), "W4-failed": ("stopped", 7.08, 30.7)}
# W5 (the same walks): a 32 GB PC's cap, the engine's Job limit and its peak when it closed in pass 1
W5_LIMIT, W5_PEAK, W5_EXIT = 31_460_635_443, 33_928_286_208, 3221225477
W4_LIMIT, W4_PEAK = int(59.1 * GIB), 33_908_170_752


@pytest.fixture(scope="module")
def band(tmp_path_factory):
    pytest.importorskip("PySide6")
    from tests.test_early_wp5_window import EVALS, PROBE, _screens
    W = _screens()
    V = W.V
    import early_wp3_screens as E
    rows = [(4, *V.IMAGES[4])]

    def fixture(state, raw, card):
        f = E.machine_base("64gb", rows)
        e = f["health"]["engine"]
        e["workers"][0].update(state=state, vram_free_gb=raw)
        if state == "stopped":
            e["workers"][0].update(pid=None, port=None)
        floor = e["split"]["floor_gb"]
        e["split"]["cards"] = [] if card is None else [{"gpu": 0, "vram_free_gb": card, "above_floor": card >= floor}]
        f["item_settings"] = {}
        f["scene"] = {"viewed": V.mid(4), "checked": [V.mid(4)]}
        return f

    evals = dict(EVALS, tip="window.tightMemory() ? window.tightMemory().tip : ''", floor="session.health.engine.split.floor_gb")
    cases = [{"name": k, "fixture": fixture(*v), "setup": [], "evals": evals} for k, v in RECORDED.items()]
    cases += [{"name": "another-app", "fixture": fixture("idle", 6.2, 6.2), "setup": [], "evals": evals},
              {"name": "raw-only", "fixture": fixture("idle", 6.2, None), "setup": [], "evals": evals}]
    tmp = tmp_path_factory.mktemp("fix2band")
    first = tmp / "first.json"
    first.write_text(json.dumps(cases[0]["fixture"]), encoding="utf-8")
    (tmp / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    (tmp / "probe.py").write_text(PROBE, encoding="utf-8")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic", PYTHONIOENCODING="utf-8")
    done = subprocess.run([sys.executable, "-B", str(tmp / "probe.py"), str(ROOT), str(tmp / "cases.json"), str(tmp / "state"), str(first)],
                          cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    line = [x for x in done.stdout.splitlines() if x.startswith("CASES ")]
    assert line and done.returncode == 0, (done.stdout + done.stderr)[-4000:]
    return json.loads(line[0][6:])


@pytest.mark.parametrize("moment", sorted(RECORDED))
def test_a_warm_idle_5090_draws_no_low_memory_band(band, moment):
    """The recorded moments of the GPU walks: the raw reading is under the 19 GB floor, the service's own figure for the
    next image is not, and each run then finished at its planned size (M1a, M2a)."""
    r = band[moment]
    assert r["floor"] == 19.0
    assert r["tight"] is False and r["cost"].get("batchState", "") != "tightMemory", r
    assert "may fail" not in json.dumps(r["cost"]), r


def test_a_card_another_program_fills_still_warns_with_the_figure_it_judged(band):
    r = band["another-app"]
    assert r["cost"]["batchState"] == "tightMemory" and r["cost"]["tightLine"] == "2× may fail on GPU 1", r
    assert r["tip"] == "GPU 1 has 6.2 GB of graphics memory free.", r


def test_with_no_service_figure_for_the_card_the_raw_reading_is_used(band):
    r = band["raw-only"]
    assert r["cost"]["batchState"] == "tightMemory" and r["tip"] == "GPU 1 has 6.2 GB of graphics memory free.", r


def test_the_regression_state_is_built_from_the_w2_ready_recording():
    import v6_screens as V
    f, _, _ = V.states()["X-warm-engine-ready"]
    e = f["health"]["engine"]
    assert e["workers"][0]["vram_free_gb"] == 17.08 and e["workers"][0]["state"] == "idle"
    assert e["split"]["cards"][0]["vram_free_gb"] == 30.7 and e["split"]["floor_gb"] == 19.0


# ====================================================================================== the real window, the demo service
def drive(scenario, tmp_path, **env_extra):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic",
               CU_FAKE_STAGE_SECONDS="3", CU_FAKE_GPUS="1", CU_LIVE_PREVIEW="off", CU_TRAY_STUB="1", PYTHONIOENCODING="utf-8")
    for name in [k for k in env if k.startswith(("CU_FAST", "CU_SPLIT", "CU_FAKE_FAULT", "V6_EARLY_FIXTURE"))]:
        env.pop(name)
    if os.name == "nt":
        env["QT_QPA_FONTDIR"] = str(Path(os.environ["SystemRoot"]) / "Fonts")
    env.update(env_extra)
    done = subprocess.run([sys.executable, "-B", str(DRIVER), scenario, str(tmp_path / "state")], cwd=ROOT, env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=500)
    return done, tmp_path / "state" / "demo"


def service_record(demo):
    """The demo service's log events and its job records, as it left them."""
    events = []
    for f in sorted((demo / "logs").glob("app-*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                events.append(json.loads(line))
    jobs = [json.loads(f.read_text(encoding="utf-8")) for f in sorted((demo / "jobs").glob("*.json"))]
    return events, jobs


@pytest.mark.parametrize("cards", ["1", "2"])
def test_finish_in_the_background_on_a_batch_pause_holds_whole_ends_the_batch_first(tmp_path, cards):
    """
    and none queued: Finish in the background carries the batch on, the app stays in the tray, and it closes only after
    the batch has ended there. Red at 74fa86ab: the host quit about 0.6 s after the service resumed, in the second pass
    (no TRAY line, the items left 'running', no batch end in the log)."""
    pytest.importorskip("PySide6")
    pytest.importorskip("PIL")
    done, demo = drive("paused_finish_held", tmp_path, CU_FAKE_GPUS=cards)
    out = done.stdout + done.stderr
    m = re.search(r"^TRAY (.*)$", done.stdout, re.M)
    assert m and done.returncode == 0 and "FOUND" not in done.stdout, out[-4000:]
    tray = json.loads(m.group(1))
    assert tray["prompt"] == "The batch is paused" and len(tray["held"]) == int(cards), tray
    assert all(x.startswith("Paused after pass 1 of") for x in tray["held"]), tray
    assert tray["hidden"] and tray["in_tray"] and tray["running_after_finish"], tray
    events, jobs = service_record(demo)
    names = [e.get("event") for e in events]
    items = [it for j in jobs for it in j["items"]]
    assert len(items) == int(cards) and all(it["state"] == "done" for it in items), [(it["state"], it.get("message")) for it in items]
    for it in items:      # each pass ran once: the first before the pause, the second after it
        starts = [e.get("stage") for e in events if e.get("event") == "stage_start" and e.get("item") == it["id"]
                  and e.get("job") == next(j["id"] for j in jobs if it in j["items"])]
        assert starts == [0, 1], (it["id"], starts)
    assert "app_close_finish_resumed" in names and "background_ended" in names and "workers_released" in names, names
    assert "item_interrupted" not in names, names


def test_a_paused_image_is_held_at_every_door_and_resume_carries_it_on(tmp_path):
    """
    DELETE /api/inputs all keep the paused image, each with the one reason; an image that never started still goes;
    Resume then finishes the paused image with no warning. Red at 74fa86ab: the Delete key removed it, the row menu said a
    running image's reason, and Resume said 'this image is no longer in the list'."""
    pytest.importorskip("PySide6")
    pytest.importorskip("PIL")
    done, _ = drive("paused_delete", tmp_path)
    m = re.search(r"^FOUND (.*)$", done.stdout, re.M)
    assert m and done.returncode == 0, (done.stdout + done.stderr)[-4000:]
    f = json.loads(m.group(1))
    reason = "A paused image stays until you resume or stop the batch."
    assert f["row_remove"] == {"disabled": True, "reason": reason}, f
    assert f["edit_remove"] == {"disabled": True, "reason": reason}, f
    assert f["table_focused"] and f["after_delete_key"] == {"in_list": True, "toast": reason}, f
    assert f["edit_remove_both_disabled"] is False
    assert f["after_remove_both"] == {"held_in_list": True, "other_in_list": False, "toast": "Removed 1 image."}, f
    assert f["service_delete"]["status"] == 409 and f["service_delete"]["body"]["error"]["code"] == "image_in_batch", f
    assert f["service_delete"]["body"]["error"]["message"] == reason
    assert len(f["paused_images"]["images"]) == 1, f
    assert "no longer in the list" not in f["toast_after_resume"] and f["held_done"] is True, f
    assert len(f["inputs_after"]) == 1, f


def test_the_service_names_why_an_image_cannot_leave_the_list():
    from service.runner import Runner
    store = SimpleNamespace(items_of_media=lambda mid: {"m1": [("j1", "i001", "stopped")], "m2": [("j1", "i002", "queued")],
                                                          "m3": [("j0", "i001", "done"), ("j2", "i001", "running")],
                                                          "m4": [("j0", "i001", "done"), ("j3", "i001", "stopped")],
                                                          "m5": [("j4", "i001", "interrupted")]}.get(mid, []))
    stub = SimpleNamespace(store=store, paused={"images": [{"job_id": "j1", "item_id": "i001"}]})
    assert Runner.media_in_use(stub, "m1") == "paused"
    assert Runner.media_in_use(stub, "m2") == "batch"
    assert Runner.media_in_use(stub, "m3") == "batch"
    assert Runner.media_in_use(stub, "m4") is None            # stopped by a person, not held by the pause: it can go
    assert Runner.media_in_use(stub, "m5") == "batch"         # carries on after a restart
    assert Runner.media_in_use(stub, "m9") is None
    assert Runner.media_in_use(SimpleNamespace(store=store, paused=None), "m1") is None


# ====================================================================================== Session with a scripted service
pytest.importorskip("PySide6")

from tests.test_early_fix import V as SV, answer, fx, mid, qapp, spin, stub_session  # noqa: E402,F401
from tests.test_early_wp3_session import js  # noqa: E402


def _paused_session(qapp):
    """Three images: one held by Pause after pass 1 of 2, one never started, one done."""
    f = fx("64gb", [4, 5, 6])
    n, w, h = SV.IMAGES[4]
    held = SV.item(4, n, w, h, "stopped", scale=4, progress=0.5, message="Paused after pass 1 of 2", started="2026-11-27T22:00:00")
    n6, w6, h6 = SV.IMAGES[6]
    done = SV.item(6, n6, w6, h6, "done", started="2026-11-27T21:00:00", finished="2026-11-27T21:10:00",
                   output=SV.DRIVE + "Out\\" + SV.out_name(n6))
    f["jobs"] = {"jobs": [SV.job("jd", "2026-11-27T20:59:00", [done], state="done"), SV.job("jp", "2026-11-27T21:59:00", [held])]}
    f["health"]["engine"]["paused"] = {"paused": True, "since": "2026-11-27T22:05:00", "after": "pass",
                                       "images": [{"job_id": "jp", "item_id": held["id"]}]}
    return stub_session(qapp, f)


def test_the_one_rule_keeps_a_paused_image_whatever_door_removes_it(qapp):
    root = _paused_session(qapp)
    a, b, c = mid(4), mid(5), mid(6)
    assert js(root, f"s.heldReason(s.byId['{a}'])") == "A paused image stays until you resume or stop the batch."
    assert js(root, f"s.removable(s.byId['{b}'])") is True and js(root, f"s.removable(s.byId['{c}'])") is True
    js(root, f"s.checkOnly(function (x) {{ return x.id === '{a}' }}); s.removeChecked()")
    spin(qapp)
    assert js(root, f"!!s.byId['{a}']") is True
    assert js(root, "notices")[-1] == "A paused image stays until you resume or stop the batch."
    js(root, "s.checkAll(true); s.removeChecked()")
    spin(qapp)
    assert js(root, "s.images.map(function (im) { return im.id })") == [a]
    # Redo of a Remove that held a paused image removes only what can go
    js(root, "s.undo()")
    spin(qapp)
    js(root, "s.redo()")
    spin(qapp)
    assert js(root, f"!!s.byId['{a}']") is True
    assert js(root, f"s.takeOut(['{a}']).length") == 0


def test_a_queued_image_says_why_it_stays(qapp):
    f = fx("64gb", [4])
    n, w, h = SV.IMAGES[4]
    f["jobs"] = {"jobs": [SV.job("jq", "2026-11-27T21:59:00", [SV.item(4, n, w, h, "queued")])]}
    root = stub_session(qapp, f)
    assert js(root, f"s.heldReason(s.byId['{mid(4)}'])") == "A queued image stays until you take it out of the batch."


def test_a_refused_delete_brings_the_row_back_and_says_why(qapp):
    """The service keeps an image a job holds (409 image_in_batch): a window that removed its row takes the service's
    list again and says the service's sentence."""
    f = fx("64gb", [4, 5])
    root = stub_session(qapp, f)
    js(root, "svc.connected = false; svc.fixtureMode = false")
    items = json.dumps(f["inputs"]["items"])
    answer(root, '''if (method === "DELETE") return { err: { code: "image_in_batch", status: 409, message: "This image is in the batch. Take it out of the batch or let it finish first." }, data: null }
    if (method === "GET" && path.indexOf("/api/inputs") === 0) return { err: null, data: { items: %s } }
    if (method === "GET" && path.indexOf("/api/jobs") === 0) return { err: null, data: { jobs: [] } }
    return null''' % items)
    js(root, f"s.checkOnly(function (x) {{ return x.id === '{mid(4)}' }}); s.removeChecked()")
    spin(qapp, 10)
    assert js(root, f"!!s.byId['{mid(4)}']") is True
    assert "This image is in the batch. Take it out of the batch or let it finish first." in js(root, "notices")


def test_a_resume_keeps_the_batch_running_until_the_jobs_answer_after_it(qapp):
    """/health says the pause has ended before /api/jobs says the held image is queued again: the batch must not read as
    ended in between (the tray closed the app there)."""
    root = _paused_session(qapp)
    assert js(root, "s.running") is True
    # the service's answers after the resume: /health not paused; /api/jobs answered only when the test says so
    js(root, "s.health = Object.assign({}, s.health, { engine: Object.assign({}, s.health.engine, { paused: { paused: false, since: null, images: [], after: 'pass' } }) })")
    js(root, "s.resumeAsked()")
    assert js(root, "s.running") is True
    n, w, h = SV.IMAGES[4]
    q = SV.item(4, n, w, h, "queued", scale=4, progress=0.5)
    answer(root, '''if (method === "GET" && path.indexOf("/api/jobs") === 0) return { err: null, data: { jobs: [%s] } }
    return null''' % json.dumps(SV.job("jp", "2026-11-27T21:59:00", [q])))
    js(root, "svc.connected = false; svc.fixtureMode = false; s.resumeAnswered()")
    assert js(root, "s.running") is True                      # still waiting for the jobs answer
    spin(qapp, 6)
    assert js(root, "s.resuming") is False and js(root, "s.running") is True
    assert js(root, f"s.byId['{mid(4)}'].run.state") == "queued"


def test_a_resume_that_carries_nothing_on_ends_after_its_answer(qapp):
    root = _paused_session(qapp)
    js(root, "s.health = Object.assign({}, s.health, { engine: Object.assign({}, s.health.engine, { paused: { paused: false, since: null, images: [], after: 'pass' } }) })")
    n, w, h = SV.IMAGES[4]
    c = SV.item(4, n, w, h, "cancelled", scale=4, progress=0.5)
    answer(root, '''if (method === "GET" && path.indexOf("/api/jobs") === 0) return { err: null, data: { jobs: [%s] } }
    return null''' % json.dumps(SV.job("jp", "2026-11-27T21:59:00", [c], state="cancelled")))
    js(root, "svc.connected = false; svc.fixtureMode = false; s.resumeAsked(); s.resumeAnswered()")
    spin(qapp, 6)
    assert js(root, "s.resuming") is False and js(root, "s.running") is False


def test_the_tray_waits_for_the_services_end_of_the_batch():
    src = (ROOT / "ui" / "qml" / "Main.qml").read_text(encoding="utf-8")
    assert "function onRunningChanged() { window.maybeLeaveTray() } function onHealthChanged() { window.maybeLeaveTray() }" in src
    assert "if (!serviceInBackground() || Date.now() - trayIdleSince > 60000) window.leaveTray()" in src
    assert "if (resumes) session.resumeAsked()" in src and "if (resumes) session.resumeAnswered()" in src


def test_a_poll_answer_before_the_images_is_not_the_first_jobs_answer(qapp):
    """C2-4: the 1 s poll's /api/jobs answered before firstLoad's /api/inputs merged nothing, yet set jobsSeen, so the
    chained answer put the failed run's 4x over the 2x the person chose after it."""
    base = fx("64gb", [4])
    n, w, h = SV.IMAGES[4]
    it = SV.item(4, n, w, h, "failed", scale=4, started="2026-11-27T22:00:00", finished="2026-11-27T22:05:00", message="Out of memory")
    jobs = [SV.job("jf", "2026-11-27T21:59:00", [it], state="done")]
    stored = {mid(4): {"mode": "standard", "scale": 2, "look": "Default"}}
    root = stub_session(qapp, None, prefs={"itemSettings": stored})
    js(root, "svc.connected = false; svc.fixtureMode = false")
    answer(root, '''if (method === "GET" && path.indexOf("/api/inputs") === 0) return { err: null, data: { items: %s } }
    if (method === "GET" && path.indexOf("/api/jobs") === 0) return { err: null, data: { jobs: %s } }
    return null''' % (json.dumps(base["inputs"]["items"]), json.dumps(jobs)))
    js(root, "s.refreshJobs(); s.firstLoad()")           # the poll's jobs request goes first, so it is answered first
    spin(qapp, 12)
    im = js(root, f's.byId["{mid(4)}"]')
    assert im["run"]["state"] == "failed"
    assert im["settings"]["scale"] == 2
    assert js(root, "s.jobsSeen") is True


def _bolt_refused_done(qapp, earlier=False):
    """A 10 MP image chosen in Bolt on the 64 GB PC (Bolt takes 9.4 MP), so it ran in Redux; done (and, earlier=True, an
    earlier version made in Bolt at 2x of a smaller crop is not modelled: the earlier version is a Redux 4x)."""
    f = fx("64gb", [9], settings={mid(9): {"mode": "fast", "scale": 2, "look": "Default"}})
    n, w, h = SV.IMAGES[9]
    jobs = []
    if earlier:
        old = SV.item(9, n, w, h, "done", scale=4, started="2026-11-27T20:00:00", finished="2026-11-27T20:30:00",
                      output=SV.DRIVE + "Out\\" + SV.out_name(n, 4))
        jobs.append(SV.job("jo", "2026-11-27T19:59:00", [old], state="done"))
    new = SV.item(9, n, w, h, "done", scale=2, started="2026-11-27T22:00:00", finished="2026-11-27T22:10:00",
                  output=SV.DRIVE + "Out\\" + SV.out_name(n))
    jobs.append(SV.job("jn", "2026-11-27T21:59:00", [new], state="done"))
    f["jobs"] = {"jobs": jobs}
    root = stub_session(qapp, f)
    assert js(root, f"s.byId['{mid(9)}'].limitMode") == "fast"
    return root


def test_upscale_again_from_the_record_of_the_last_run_keeps_the_bolt_choice(qapp):
    """C2-3: the record passes its version always; for the image's last run the mode the person chose stays, as the
    row menu's Upscale again keeps it."""
    a = mid(9)
    root = _bolt_refused_done(qapp)
    js(root, f"s.upscaleAgain('{a}', false, s.byId['{a}'].run.effective, {{ jobId: 'jn', itemId: s.byId['{a}'].run.itemId }})")
    rec = js(root, f"s.byId['{a}']")
    root2 = _bolt_refused_done(qapp)
    js(root2, f"s.upscaleAgain('{a}', false)")              # the row menu's
    row = js(root2, f"s.byId['{a}']")
    assert rec["limitMode"] == row["limitMode"] == "fast"
    assert rec["settings"]["mode"] == row["settings"]["mode"] == "standard"
    assert rec["limit"] == row["limit"] and rec["limit"] != ""


def test_upscale_again_from_an_earlier_version_takes_that_versions_mode(qapp):
    a = mid(9)
    root = _bolt_refused_done(qapp, earlier=True)
    v = js(root, f"s.byId['{a}'].versions[0]")
    assert v["jobId"] == "jo"
    js(root, f"s.upscaleAgain('{a}', false, s.byId['{a}'].versions[0].effective, {{ jobId: 'jo', itemId: '{v['itemId']}' }})")
    im = js(root, f"s.byId['{a}']")
    assert im["limitMode"] == "" and im["settings"]["mode"] == "standard" and im["settings"]["scale"] == 4


def test_the_panel_passes_the_records_run_with_its_version():
    src = (ROOT / "ui" / "qml" / "screens" / "Panel.qml").read_text(encoding="utf-8")
    assert 's.upscaleAgain(recordImage.id, false, recordEff, recordRunKey)' in src
    assert 's.upscaleAgain(recordImage.id, true, recordEff, recordRunKey)' in src


@pytest.fixture(scope="module")
def again_walks(tmp_path_factory):
    """C2-3 in the real window (the host playing a recording, tests/test_hunt2_fix.py's probe): a 10 MP image chosen in
    Bolt on the 64 GB PC (Bolt takes 9.4 MP) ran in Redux and is done; Upscale again… from the record (the panel, not in
    Compare) and from the row menu."""
    from tests.test_hunt2_fix import PROBE, _KeepV6Screens, _builders, _done
    tmp = tmp_path_factory.mktemp("fix2again")
    with _KeepV6Screens():
        E, W, V = _builders()
        a = V.mid(9)

        def fixture():
            f = E.machine_base("64gb", [(9, *V.IMAGES[9])])
            f["item_settings"] = {a: {"mode": "fast", "scale": 2, "look": "Default"}}
            f["jobs"] = {"jobs": [_done(V, 9, 2, "jd9", "2026-11-27T21:59:00")]}
            f["scene"] = {"viewed": a, "checked": []}
            return f
        read = {"limitMode": f"session.byId['{a}'].limitMode", "mode": f"session.byId['{a}'].settings.mode",
                "limit": f"session.byId['{a}'].limit", "run": f"session.byId['{a}'].run"}
        cases = [{"name": "record", "fixture": fixture(), "steps": [
                     {"js": f"session.view('{a}')"}, {"sleep": 0.3},
                     {"eval": {"before": f"session.byId['{a}'].limitMode", "recordRun": "workspace.panel.recordRunKey"}},
                     {"js": "workspace.panel.recordAct('Upscale again…')"}, {"sleep": 0.2}, {"eval": read}]},
                 {"name": "row", "fixture": fixture(), "steps": [
                     {"js": f"session.view('{a}')"}, {"sleep": 0.3},
                     {"js": f"window.rowItems({{ kind: 'image', im: session.byId['{a}'] }}).filter(function (x) {{ return x.text === 'Upscale again…' }})[0].act()"},
                     {"sleep": 0.2}, {"eval": read}]}]
        first = tmp / "first.json"
        W.fixture_file("X-early-import-nofigure", first)
    (tmp / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    (tmp / "probe.py").write_text(PROBE, encoding="utf-8")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic", PYTHONIOENCODING="utf-8")
    done = subprocess.run([sys.executable, "-B", str(tmp / "probe.py"), str(ROOT), str(tmp / "cases.json"), str(tmp / "state"), str(first)],
                          cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=220)
    line = [x for x in done.stdout.splitlines() if x.startswith("CASES ")]
    assert line and done.returncode == 0, (done.stdout + done.stderr)[-4000:]
    return json.loads(line[0][6:])


def test_the_records_upscale_again_and_the_row_menus_agree_in_the_window(again_walks):
    r, m = again_walks["record"], again_walks["row"]
    assert not r.get("__errors") and not m.get("__errors"), (r, m)
    assert r["before"] == "fast", r
    assert r["run"] is None and m["run"] is None                   # both left the run for a new one
    assert r["limitMode"] == m["limitMode"] == "fast", (r, m)
    assert r["mode"] == m["mode"] == "standard" and r["limit"] == m["limit"] != "", (r, m)
    assert r["recordRun"]["jobId"] == "jd9", r                    # the record described the image's last run


def test_a_crash_at_the_engines_memory_limit_is_told_from_its_jobs_facts():
    from service import ui_facts
    assert ui_facts.crash_at_memory_limit(W5_LIMIT, 4 * GIB, W5_PEAK) is True              # W5: past its limit
    assert ui_facts.crash_at_memory_limit(W5_LIMIT, None, W5_LIMIT - int(0.5 * GIB)) is True   # within the headroom
    assert ui_facts.crash_at_memory_limit(W4_LIMIT, 4 * GIB, W4_PEAK) is False              # W4: killed, far from its limit
    assert ui_facts.crash_at_memory_limit(W5_LIMIT, W5_PEAK, W5_PEAK) is False              # an earlier image's peak
    assert ui_facts.crash_at_memory_limit(None, 4 * GIB, W5_PEAK) is False                  # no limit known
    assert ui_facts.crash_at_memory_limit(W5_LIMIT, 4 * GIB, None) is False


class _Proc:
    def __init__(self, limit, peak):
        self.lim = {"job_memory_limit": limit, "peak_job_memory_used": peak}

    def limits(self):
        return dict(self.lim)


class _Worker:
    def __init__(self, limit, peak, code=W5_EXIT):
        self.proc, self.code = _Proc(limit, peak), code

    def exit_code(self):
        return self.code

    def log_file(self):
        return Path("worker.log")


@pytest.mark.parametrize("factor,advice", [(2, "This size may be too large for this computer's memory."), (4, "Try a smaller upscale.")])
def test_the_w5_crash_is_a_memory_failure_in_plain_words(factor, advice):
    from service.runner import Runner
    f = Runner._crash_failure(SimpleNamespace(_engine_job_memory=Runner._engine_job_memory), _Worker(W5_LIMIT, W5_PEAK), 0, 1,
                              {"factor": factor, "stages": [{"minutes": 8.3}]}, "p1", 4 * GIB)
    assert f.code == "ram_oom" and f.event == "worker_crashed" and f.kill_worker
    assert f.text == "The engine closed when it reached its memory limit (29.3 GB). " + advice
    assert str(W5_EXIT) not in f.text
    assert f.data["exit_code"] == W5_EXIT and f.data["job_memory_limit"] == W5_LIMIT and f.data["peak_job_memory_used"] == W5_PEAK


def test_a_crash_far_from_the_limit_stays_an_engine_failure():
    from service.runner import Runner
    f = Runner._crash_failure(SimpleNamespace(_engine_job_memory=Runner._engine_job_memory), _Worker(W4_LIMIT, W4_PEAK), 0, 2,
                              {"factor": 4, "stages": [{"minutes": 3}, {"minutes": 3}]}, "p1", 4 * GIB)
    assert f.code == "engine"
    assert f.text == "The engine closed unexpectedly during pass 1 of 2 (exit code 3221225477). It is restarted for the next image."


def test_a_worker_with_no_job_is_never_a_memory_failure():
    from service.runner import Runner
    w = SimpleNamespace(proc=None, exit_code=lambda: 1, log_file=lambda: Path("x.log"))
    f = Runner._crash_failure(SimpleNamespace(_engine_job_memory=Runner._engine_job_memory), w, 0, 1, {"factor": 2}, "p", None)
    assert f.code == "engine"


@pytest.mark.parametrize("scale,machine,offered", [(2, "64gb", [("two", True), ("same", False)]), (4, "128gb", [("two", False)])])
def test_the_window_offers_what_changes_something_for_the_w5_failure(qapp, scale, machine, offered):
    """The window's cell and recoveries for the service's ram_oom: at 2x, the smallest scale, no smaller upscale exists, so
    it is shown disabled and Try again stays; at 4x the smaller upscale is the recovery (on a PC whose planner admits the
    image's 4x, so the row says the failure, not a size refusal)."""
    from service.runner import Runner
    f = Runner._crash_failure(SimpleNamespace(_engine_job_memory=Runner._engine_job_memory), _Worker(W5_LIMIT, W5_PEAK), 0, 1,
                              {"factor": scale, "stages": [{"minutes": 8.3}]}, "p1", 4 * GIB)
    fixture = fx(machine, [4], settings={mid(4): {"mode": "standard", "scale": scale, "look": "Default"}})
    n, w, h = SV.IMAGES[4]
    it = SV.item(4, n, w, h, "failed", scale=scale, started="2026-11-27T22:00:00", finished="2026-11-27T22:01:00",
                 message=f.text, error={"text": f.text, "log_ref": "4104d115", "code": f.code})
    fixture["jobs"] = {"jobs": [SV.job("jw5", "2026-11-27T21:59:00", [it], state="failed")]}
    root = stub_session(qapp, fixture)
    st = js(root, f"L.statusOf(s.byId['{mid(4)}'], null)")
    assert st["status"] == "failed" and st["word"] == "Failed: out of memory" and st["sentence"] == f.text
    rec = js(root, f"s.recoveriesOf(s.byId['{mid(4)}'])")
    assert [(r["how"], bool(r.get("disabled"))) for r in rec] == offered
