"""v6b:qa-fix-1 (30 Nov 2026): the defects v6b:qa-1 and the three hunts found at 13fd7050, each fixed at its root and
tested here (red at 13fd7050 unless a test says it is a guard).

- The window's findings (INT-B4X, H2-1 to H2-20) are in the sections
  below, each under its id.

Harnesses: the host itself (a smoke run), Session.qml with a scripted service (tests/test_early_fix.py STUB), the real
window offscreen playing recordings (tests/test_hunt2_fix.py PROBE), and the service's own functions. Nothing uses a
graphics card, and nothing reads or writes the installed app's folders.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_a_smoke_run_compiles_its_qml_into_its_own_state_folder(tmp_path):
    """The host sets QML_DISK_CACHE_PATH to the run's state folder before Qt starts. The child is given a decoy folder
    (never an unset variable: Qt would then write into the installed app's folder again, the defect itself), so the
    host must replace it, and the compiled files must be where it says."""
    pytest.importorskip("PySide6")
    decoy = tmp_path / "decoy"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8", QML_DISK_CACHE_PATH=str(decoy),
               TEMP=str(tmp_path), TMP=str(tmp_path))
    done = subprocess.run([sys.executable, "-B", "-m", "host.app", "--smoke", "--state", str(tmp_path / "state")], cwd=ROOT,
                          env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    assert done.returncode == 0, (done.stdout + done.stderr)[-3000:]
    own = list((tmp_path / "state" / "demo" / "qmlcache").rglob("*.qmlc"))
    assert len(own) >= 10, "the run's compiled QML is in its own state folder"
    assert not decoy.exists() or not list(decoy.rglob("*.qmlc")), "nothing went where the caller's variable pointed"


def test_production_runs_keep_qts_own_cache_and_demo_runs_set_theirs_before_the_application():
    """A read of host.app: the variable is set only for demo runs (smoke, capture, fixture and setup walks are demo
    runs), and before QApplication, since Qt reads it when the first QML file is compiled."""
    src = (ROOT / "host" / "app.py").read_text(encoding="utf-8")
    at = src.index('os.environ["QML_DISK_CACHE_PATH"] = str(state / "qmlcache")')
    assert src.rindex("if demo:", 0, at) > src.index("state = state_folder(state, demo)")
    assert at < src.index("app = QApplication([sys.argv[0]])")


def test_the_suite_compiles_into_a_folder_of_its_own():
    cache = os.environ.get("QML_DISK_CACHE_PATH", "")
    assert cache != ""
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        assert not Path(cache).resolve().is_relative_to(Path(local) / "Studio Artegra")


def test_the_tracked_tree_passes_the_public_scan():
    """
    paths for days. This runs it over the files git lists (tracked, and untracked ones not ignored), so a change that
    adds one is red here. Its blobs in the history are the history-fix bundle's (--history)."""
    from tools.public_scan import scan
    assert scan(ROOT) == []


# ====================================================================================== the window: Session.qml, scripted
pytest.importorskip("PySide6")

import json  # noqa: E402

from tests.test_early_fix import answer, fx, image, sent, status, stub_session  # noqa: E402,F401
from tests.test_early_wp3_session import E, V, js, mid, qapp, spin  # noqa: E402,F401


def count_list_changes(root):
    js(root, "s.imagesChanged.connect(function () { notices = notices.concat(['(list)']) })")
    js(root, "notices = []")


def list_changes(root):
    return js(root, "notices").count("(list)")


def history(n, versions=2, running=None):
    """n images, each with `versions` finished jobs of its own (Try again, Upscale again: hunt-2's load case); `running`:
    the index of one image whose newest job runs."""
    rows = [(i, "Sample02_Load_%03d.jpg" % i, 3000, 2000) for i in range(n)]
    f = E.machine_base("128gb", rows)
    f["item_settings"] = {}
    f["scene"] = {"checked": []}
    jobs = []
    for i in range(n):
        for k, sc in enumerate((2, 4)[:versions]):
            it = V.item(i, "Sample02_Load_%03d.jpg" % i, 3000, 2000, "done", scale=sc, output="Out\\Sample02_Load_%03d_cu%dx.png" % (i, sc),
                        started="2026-11-27T2%d:00:00" % k, finished="2026-11-27T2%d:10:00" % k)
            jobs.append(V.job("j%04d%d" % (i, k), "2026-11-27T2%d:%02d:%02d" % (k, (i // 60) % 60, i % 60), [it], state="done"))
    if running is not None:
        it = V.item(running, "Sample02_Load_%03d.jpg" % running, 3000, 2000, "running", progress=0.3, cards=[0], started="2026-11-27T23:00:00")
        jobs.append(V.job("jrun", "2026-11-27T23:00:00", [it], state="running"))
    f["jobs"] = {"jobs": jobs}
    return f


def jobs_answer(root, jobs):
    answer(root, 'if (path.indexOf("/api/jobs?") === 0) return { err: null, data: { jobs: %s } }; return null' % json.dumps(jobs))


# ====================================================================================== H2-9: one assignment per refresh
def test_a_refresh_that_changes_nothing_leaves_the_list_alone(qapp):
    """60 images with 120 finished jobs: the poll's answer repeats them, and the list (and every binding on it) is not
    touched (hunt-2: once per job, 537 ms of the window's thread per poll)."""
    f = history(60)
    root = stub_session(qapp, f)
    before = js(root, "JSON.stringify(s.images)")
    count_list_changes(root)
    jobs_answer(root, f["jobs"]["jobs"])
    js(root, "s.refreshJobs()")
    spin(qapp, 6)
    assert list_changes(root) == 0
    assert js(root, "JSON.stringify(s.images)") == before


def test_a_refresh_with_one_change_assigns_the_list_once_and_merges_it(qapp):
    f = history(30, running=7)
    root = stub_session(qapp, f)
    count_list_changes(root)
    jobs = json.loads(json.dumps(f["jobs"]["jobs"]))
    jobs[-1]["items"][0].update(progress=0.6, eta_s=40)
    jobs_answer(root, jobs)
    js(root, "s.refreshJobs()")
    spin(qapp, 6)
    assert list_changes(root) == 1
    assert image(root, 7)["run"]["progress"] == 0.6 and len(image(root, 7)["versions"]) == 2
    # the same answer again: nothing more
    js(root, "s.refreshJobs()")
    spin(qapp, 6)
    assert list_changes(root) == 1


def test_merging_one_answer_at_once_gives_what_merging_job_by_job_gave(qapp):
    """The window's state after a refresh is the one the job-by-job merge made: runs, versions, queue places."""
    f = history(12, running=3)
    n, w, h = V.IMAGES[4] if False else ("Sample02_Load_005.jpg", 3000, 2000)
    q = [V.item(i, "Sample02_Load_%03d.jpg" % i, 3000, 2000, "queued") for i in (5, 6)]
    f["jobs"]["jobs"].append(V.job("jq1", "2026-11-27T23:10:00", q, state="queued"))
    f["jobs"]["jobs"].append(V.job("jq2", "2026-11-27T23:11:00", [V.item(8, "Sample02_Load_008.jpg", 3000, 2000, "queued")], state="queued"))
    a = stub_session(qapp, dict(f, jobs={"jobs": []}))
    jobs_answer(a, f["jobs"]["jobs"])
    js(a, "s.refreshJobs()")
    spin(qapp, 6)
    b = stub_session(qapp, dict(f, jobs={"jobs": []}))
    js(b, "var js_ = %s; js_.sort(function (x, y) { return String(x.created).localeCompare(String(y.created)) }); "
          "js_.forEach(function (j) { s.mergeJob(j) })" % json.dumps(f["jobs"]["jobs"]))
    spin(qapp, 6)
    got = js(a, "s.images.map(function (im) { return [im.id, im.run ? [im.run.state, im.run.queuePlace, im.run.jobId] : null, (im.versions || []).length] })")
    assert got == js(b, "s.images.map(function (im) { return [im.id, im.run ? [im.run.state, im.run.queuePlace, im.run.jobId] : null, (im.versions || []).length] })")
    assert [g[1][1] for g in got if g[1] and g[1][0] == "queued"] == [1, 2, 3]


# ====================================================================================== H2-2: a start the engine does not answer
UNREACHABLE = '{ err: { code: "unreachable", status: 0, message: "The engine is not answering." } }'
TIMEOUT = '{ err: { code: "timeout", status: 0, message: "The engine did not answer in time. It may be busy; the window keeps trying." } }'


def queued_job(root, body_js="body"):
    """the service's answer for a start: one queued item per image, its job named by the request"""
    return ('{ err: null, data: { id: "j" + %(b)s.client_request_id.slice(0, 6), created: "2026-11-30T09:00:00", items: '
            '%(b)s.media_ids.map(function (m, k) { return { id: "i00" + (k + 1), media_id: m, state: "queued", '
            'effective: { mode: "standard", scale: 2, preset: "Default" }, run: { mode: "standard", cards: [] }, timings: { queued: "2026-11-30T09:00:00" } } }) } }'
            % {"b": body_js})


def start_two(qapp, first):
    base = fx("64gb", [4, 5])
    root = stub_session(qapp, base)
    js(root, "var posts = 0")
    answer(root, 'if (method === "POST" && path === "/api/jobs") { return %s } return null' % first)
    js(root, "notices = []")
    js(root, 's.startGroups("Out", false, false, false)')
    spin(qapp, 8)
    return root


@pytest.mark.parametrize("first", [UNREACHABLE, TIMEOUT])
def test_a_start_the_engine_does_not_answer_waits_and_goes_once_it_answers(qapp, first):
    root = start_two(qapp, first)
    assert js(root, "notices") == ["2 images wait for the engine."]
    for i in (4, 5):
        st = status(root, i)
        assert st["status"] == "waiting" and st["word"] == "Waiting for the engine", st
        assert not image(root, i).get("startRefused")
    assert js(root, "s.running") is True and js(root, "s.held.length") == 1
    # /health answers again: the same request goes again, once
    answer(root, 'if (method === "POST" && path === "/api/jobs") return %s; return null' % queued_job(root))
    js(root, "s.releaseHeld()")
    spin(qapp, 8)
    posts = sent(root, "/api/jobs")
    assert len(posts) == 2 and posts[0]["body"] == posts[1]["body"], posts
    assert js(root, "s.held.length") == 0
    for i in (4, 5):
        assert image(root, i)["run"]["state"] == "queued" and image(root, i)["run"]["jobId"].startswith("j")
    js(root, "s.releaseHeld()")
    spin(qapp, 4)
    assert len(sent(root, "/api/jobs")) == 2, "nothing more is posted"


def test_a_refusal_after_the_engine_answers_is_said_on_the_rows(qapp):
    root = start_two(qapp, UNREACHABLE)
    answer(root, 'if (method === "POST" && path === "/api/jobs") return { err: { code: "bad_output_dir", status: 400, '
                 'message: "The folder Out cannot be written to. Choose another folder." } }; return null')
    js(root, "notices = []; s.releaseHeld()")
    spin(qapp, 8)
    for i in (4, 5):
        st = status(root, i)
        assert st["status"] == "notStarted" and st["sentence"] == "The folder Out cannot be written to. Choose another folder.", st
    assert js(root, "s.running") is False
    assert js(root, "notices") == ["The folder Out cannot be written to. Choose another folder."]


def test_a_start_that_never_gets_an_answer_is_held_a_bounded_number_of_times(qapp):
    root = start_two(qapp, TIMEOUT)
    for _ in range(int(js(root, "s.engineReposts"))):
        js(root, "s.releaseHeld()")
        spin(qapp, 6)
    assert js(root, "s.held.length") == 0
    posts = sent(root, "/api/jobs")
    assert len(posts) == 1 + int(js(root, "s.engineReposts")) and len({json.dumps(p["body"]) for p in posts}) == 1
    st = status(root, 4)
    assert st["status"] == "notStarted" and st["sentence"].startswith("The engine did not answer in time."), st


def test_stop_batch_and_take_out_drop_a_held_start(qapp):
    root = start_two(qapp, UNREACHABLE)
    js(root, f's.stopImage("{mid(4)}")')
    assert status(root, 4)["status"] == "ready" and image(root, 4)["run"] is None
    assert js(root, "s.held.length") == 1 and js(root, "s.held[0].media_ids") == [mid(5)]
    assert js(root, "s.held[0].body") is None, "what is left goes as a new request"
    js(root, "s.stopBatch()")
    spin(qapp, 4)
    assert js(root, "s.held.length") == 0 and status(root, 5)["status"] == "ready" and js(root, "s.running") is False
    js(root, "s.releaseHeld()")
    spin(qapp, 4)
    assert len(sent(root, "/api/jobs")) == 1


def test_a_held_start_taken_out_while_it_is_posted_again_is_cancelled(qapp):
    root = start_two(qapp, UNREACHABLE)
    answer(root, 'if (method === "POST" && path === "/api/jobs") return %s; return null' % queued_job(root))
    js(root, "s.releaseHeld(); s.stopBatch()")
    spin(qapp, 8)
    assert [r["path"] for r in sent(root, "/cancel")] and js(root, "s.running") is False


def test_a_first_post_that_reached_the_service_late_is_its_run_not_a_second_job(qapp):
    """The late job is merged by the refresh while the window holds the start; the post again returns it (the service's
    find_request), and it is never cancelled."""
    root = start_two(qapp, TIMEOUT)
    body = sent(root, "/api/jobs")[0]["body"]
    late = {"id": "jlate1", "created": "2026-11-30T09:00:00", "items": [
        {"id": "i00%d" % (k + 1), "media_id": m, "state": "queued", "effective": {"mode": "standard", "scale": 2, "preset": "Default"},
         "run": {"mode": "standard", "cards": []}, "timings": {"queued": "2026-11-30T09:00:00"}} for k, m in enumerate(body["media_ids"])]}
    js(root, "s.mergeJob(%s)" % json.dumps(late))
    assert image(root, 4)["run"]["jobId"] == "jlate1"
    # posted again, it is the same request: the service answers with the job it made for it
    answer(root, 'if (method === "POST" && path === "/api/jobs") return { err: null, data: %s }; return null' % json.dumps(late))
    js(root, "s.releaseHeld()")
    spin(qapp, 8)
    assert not sent(root, "/cancel")
    assert image(root, 4)["run"]["state"] == "queued" and image(root, 4)["run"]["jobId"] == "jlate1"


# ====================================================================================== H2-11: a removal the engine does not get
def remove_one(qapp, err):
    base = fx("64gb", [4, 5])
    root = stub_session(qapp, base)
    js(root, "svc.connected = false; svc.fixtureMode = false")      # live requests, no poller of its own
    answer(root, 'if (method === "DELETE") return %s; return null' % err)
    js(root, f's.checkOnly(function (im) {{ return im.id === "{mid(5)}" }}); s.removeChecked()')
    spin(qapp, 6)
    return root


def test_a_removal_the_engine_did_not_get_is_sent_again_when_it_answers(qapp):
    root = remove_one(qapp, UNREACHABLE)
    assert js(root, "s.images.length") == 1 and js(root, "Object.keys(s.unsentDeletes)") == [mid(5)]
    # an /api/inputs answer meanwhile still lists it: it does not come back
    items = fx("64gb", [4, 5])["inputs"]["items"]
    js(root, "s.mergeInputs(%s, false)" % json.dumps(items))
    assert js(root, "s.images.length") == 1
    answer(root, "return null")
    js(root, "s.sendUnsent()")
    spin(qapp, 6)
    assert [r["path"] for r in sent(root, "/api/inputs/") if r["method"] == "DELETE"] == ["/api/inputs/" + mid(5)] * 2
    assert js(root, "Object.keys(s.unsentDeletes)") == [] and js(root, "Object.keys(s.deleting)") == []


def test_undo_of_a_removal_the_engine_did_not_get_puts_the_row_back_as_it_was(qapp):
    root = remove_one(qapp, UNREACHABLE)
    js(root, "notices = []; s.undo()")
    spin(qapp, 6)
    im = image(root, 5)
    assert im and not im.get("restoring") and js(root, "s.images.length") == 2
    assert not [r for r in sent(root, "/api/inputs") if r["method"] == "POST"], "nothing is added back: the service has it"
    assert js(root, "Object.keys(s.unsentDeletes)") == [] and js(root, "notices") == ["Restored 1 image."]
    js(root, "s.sendUnsent()")
    spin(qapp, 4)
    assert len([r for r in sent(root, "/api/inputs/") if r["method"] == "DELETE"]) == 1


def test_undo_while_the_removal_is_unanswered_keeps_the_row_when_the_answer_is_no_answer(qapp):
    """The Undo comes before the DELETE's answer (it waits for it); the answer is that the engine did not get it."""
    base = fx("64gb", [4, 5])
    root = stub_session(qapp, base)
    js(root, "svc.connected = false; svc.fixtureMode = false")
    answer(root, 'if (method === "DELETE") return %s; return null' % UNREACHABLE)
    js(root, f's.checkOnly(function (im) {{ return im.id === "{mid(5)}" }}); s.removeChecked(); s.undo()')
    assert image(root, 5)["restoring"] is True
    spin(qapp, 6)
    im = image(root, 5)
    assert im and not im.get("restoring") and im["id"] == mid(5) and js(root, "s.images.length") == 2
    assert not [r for r in js(root, "svc.sent") if r["method"] == "POST" and r["path"] == "/api/inputs"]
    assert js(root, "Object.keys(s.unsentDeletes)") == [] and js(root, "s.restoring.length") == 0


# ====================================================================================== the window: the real window, recordings
# tests/test_hunt2_fix.py's probe with the extra steps hunt-2 walked with (wheel bursts at a point, drops, a method of a named
# item, the picture panes, the focused item, any key)
EXTRA = r"""
    elif "wheel" in s:
        it = named(s["wheel"])
        p = it.mapToScene(QPointF(it.width() * s.get("fx", 0.5), it.height() * s.get("fy", 0.5)))
        from PySide6.QtGui import QWheelEvent
        for _ in range(s.get("n", 1)):
            ev = QWheelEvent(p, win().mapToGlobal(p), QPoint(0, s.get("pixel", 0)), QPoint(0, s["delta"]), Qt.NoButton, Qt.NoModifier,
                             Qt.NoScrollPhase, False)
            QGuiApplication.sendEvent(win(), ev)
    elif "drop" in s:
        from PySide6.QtCore import QMimeData, QUrl
        from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
        md = QMimeData()
        md.setUrls([QUrl(x) for x in s["drop"]])
        c = win().contentItem()
        pt = QPointF(c.width() / 2, c.height() / 2)
        QGuiApplication.sendEvent(win(), QDragEnterEvent(QPoint(int(pt.x()), int(pt.y())), Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier))
        QGuiApplication.sendEvent(win(), QDragMoveEvent(QPoint(int(pt.x()), int(pt.y())), Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier))
        QGuiApplication.sendEvent(win(), QDropEvent(pt, Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier))
    elif "invoke" in s:
        try:
            it = named(s["invoke"])
        except Exception:
            it = named(s["invoke"], visible=False)
        QMetaObject.invokeMethod(it, s["method"])
    elif "panes" in s:
        rows = []
        for it in items_under(win().contentItem()):
            if it.objectName() == "picturePane" and it.isVisible():
                pic = next((c for c in items_under(it) if c.objectName() == "screenPicture"), None)
                rows.append({"pane_source": str(it.property("source").toString()),
                             "picture_source": str(pic.property("source").toString()) if pic else None})
        got[s["panes"]] = rows
    elif "copyfile" in s:
        import shutil
        shutil.copyfile(s["copyfile"][0], s["copyfile"][1])
    elif "focusname" in s:
        fi = win().activeFocusItem()
        got[s["focusname"]] = None if fi is None else {"name": fi.objectName(), "class": fi.metaObject().className()}
    elif "qtkey" in s:
        QTest.keyClick(win(), getattr(Qt, "Key_" + s["qtkey"]), mods(s.get("mods")))
"""


def _probe():
    from tests.test_hunt2_fix import PROBE
    probe = PROBE.replace('    elif "prop" in s:', EXTRA.strip("\n") + '\n    elif "prop" in s:', 1)
    assert 'elif "wheel" in s' in probe
    return probe


def png(path, rgb, size=(96, 64)):
    from PIL import Image
    Image.new("RGB", size, rgb).save(path)
    return path


ROWS = "session.checkedImages.map(function (im) { return im.id })"


def row_act(m, text):
    return ("(function () { var im = session.byId['%s']; var it = window.rowItems({ kind: 'image', id: im.id, im: im })"
            ".filter(function (x) { return x.text === '%s' })[0]; if (!it) return 'no item'; if (it.disabled) return 'disabled'; it.act(); return 'ok' })()") % (m, text)


def row_texts(m):
    return ("(function () { var im = session.byId['%s']; return window.rowItems({ kind: 'image', id: im.id, im: im })"
            ".filter(function (x) { return !x.separator }).map(function (x) { return x.text }) })()") % m


def _window_cases(tmp):
    from tests.test_hunt2_fix import _builders, _done
    E, W, V = _builders()
    out = {}

    def ready(idx, viewed=None, checked=None, machine="128gb"):
        f = E.machine_base(machine, [(i, *V.IMAGES[i]) for i in idx])
        f["scene"] = {"viewed": mid(viewed if viewed is not None else idx[0]),
                      "checked": [mid(i) for i in (checked if checked is not None else idx)]}
        return f
    a, b, c, d = mid(4), mid(5), mid(6), mid(7)
    # ------------------------------------------------ H2-3: a row's own acts leave the checks as they are
    f = ready([4, 5, 6, 7], viewed=4, checked=[4, 5, 6])
    f["jobs"] = {"jobs": [_done(V, 7, 2, "jd7", "2026-11-27T21:00:00")]}
    out["h23_row_acts"] = {"fixture": f, "steps": [
        {"eval": {"checked_at_start": ROWS}},
        {"eval": {"copies": row_act(d, "Save copies…")}}, {"sleep": 0.3},
        {"eval": {"copies_results": "copiesDialog.results.map(function (r) { return r.im.id })", "checked_after_copies": ROWS}},
        {"js": "copiesDialog.open = false"}, {"sleep": 0.2},
        {"eval": {"remove": row_act(d, "Remove")}}, {"sleep": 0.2},
        {"eval": {"checked_after_remove": ROWS, "images_after_remove": "session.images.length", "ready_checked": "session.readyChecked.length"}},
        {"key": "Z", "mods": ["ctrl"]}, {"sleep": 0.3},
        {"eval": {"images_after_undo": "session.images.length", "checked_after_undo": ROWS}},
        # a row's Remove of a checked image: Undo puts its check back with the others
        {"eval": {"remove_checked_row": row_act(b, "Remove")}}, {"sleep": 0.2},
        {"eval": {"checked_after_remove_b": ROWS}},
        {"key": "Z", "mods": ["ctrl"]}, {"sleep": 0.3},
        {"eval": {"checked_after_undo_b": ROWS}},
    ]}
    # ------------------------------------------------ H2-3: Clear finished
    f = ready([4, 5, 6], viewed=4, checked=[4, 5])
    f["jobs"] = {"jobs": [_done(V, 6, 2, "jd6", "2026-11-27T21:00:00")]}
    out["h23_clear_finished"] = {"fixture": f, "steps": [
        {"js": "window.barItems(1).filter(function (x) { return x.text === 'Clear finished' })[0].act()"}, {"sleep": 0.2},
        {"eval": {"checked_after_clear": ROWS, "images_after_clear": "session.images.map(function (im) { return im.id })"}},
        {"key": "Z", "mods": ["ctrl"]}, {"sleep": 0.3},
        {"eval": {"checked_after_undo": ROWS, "images_after_undo": "session.images.length"}},
    ]}
    # ------------------------------------------------ H2-20: the batch summary's Save copies…
    f = ready([4, 5, 6, 7], viewed=7, checked=[4])
    f["jobs"] = {"jobs": [_done(V, 5, 2, "jd5", "2026-11-27T20:00:00"), _done(V, 6, 2, "jd6", "2026-11-27T20:30:00"),
                          _done(V, 7, 2, "jd7", "2026-11-27T21:00:00")]}
    out["h220_summary_copies"] = {"fixture": f, "steps": [
        {"js": f"session.batchIds = ['{d}']; session.batchStarted = Date.now() - 60000; session.lastSummary = null; session.finishBatchIfDone()"},
        {"sleep": 0.2},
        {"eval": {"summary": "session.summaryWords()", "status_acts": "window.statusState().act"}},
        {"js": "window.statusAction(window.statusState().act.indexOf('copies'))"}, {"sleep": 0.3},
        {"eval": {"copies_results": "copiesDialog.results.map(function (r) { return r.im.id })", "checked_after": ROWS}},
        {"js": "copiesDialog.open = false"}, {"sleep": 0.2},
        # Save copies from the menu afterwards copies the checked images, as before
        {"js": f"session.checkOnly(function (im) {{ return ['{b}', '{c}'].indexOf(im.id) >= 0 }}); window.openCopies()"}, {"sleep": 0.3},
        {"eval": {"menu_copies_results": "copiesDialog.results.map(function (r) { return r.im.id })"}},
        {"js": "copiesDialog.open = false"},
    ]}
    out.update(_view_cases(tmp, E, V, ready))
    out.update(_words_cases(tmp, E, V, ready))
    return out


FAILURE_CODES = ("gpu_oom", "ram_oom", "disk_full", "output_unwritable", "work_folder", "too_large", "mode_unavailable", "engine", "internal")
STATUS = "(function () { var st = window.statusState(); return { middle: st.middle, actions: (st.actions || []).map(function (a) { return a.text }), act: st.act || [], more: (st.more || []).map(function (m) { return m.text }) } })()"
RECORD = "JSON.stringify(workspace.panel.recordRows())"


# a table row's drawn word: [truncated, width, implicit width] of the first text that says it, null when none is drawn
DRAWN_WORD = ("(function (w) { var v = workspace.fileTable.table.view; for (var i = 0; i < v.count; ++i) { var it = v.itemAtIndex(i); var hit = null; "
              "(function walk(x) { if (hit || !x) return; if (x.text === w && x.truncated !== undefined) { hit = x; return } "
              "for (var k = 0; k < x.children.length; ++k) walk(x.children[k]) })(it); if (hit) return [hit.truncated, hit.width, hit.implicitWidth] } return null })(%s)")


def _words_cases(tmp, E, V, ready):
    from service import ui_facts
    assert set(FAILURE_CODES) == set(ui_facts.FAILURE_CODES), "every code the service sends"
    from tests.test_hunt2_fix import _done
    out = {}
    a, b = mid(4), mid(5)
    for code in FAILURE_CODES:
        f = ready([4], checked=[4])
        n, w, h = V.IMAGES[4]
        err = V.service_error(code) if code in ("gpu_oom", "ram_oom", "engine") else {"text": "The image did not finish (" + code + ").", "log_ref": "app-20261130.jsonl#12", "code": code}
        it = V.item(4, n, w, h, "failed", scale=4, cards=[0, 1] if code == "engine" else [0], error=err, message=err["text"],
                    mode="fast" if code == "mode_unavailable" else "standard",
                    started="2026-11-27T22:00:00", finished="2026-11-27T22:05:00")
        f["jobs"] = {"jobs": [V.job("jf", "2026-11-27T21:59:00", [it], state="done")]}
        out["qa12_" + code] = {"fixture": f, "steps": [
            {"js": f"session.view('{a}')"}, {"sleep": 0.2},
            {"eval": {"status": STATUS, "row_menu": row_texts(a)}},
        ]}
    # ------------------------------------------------ HUNT1-1: the record's Match earlier results row is the run's
    def record_fixture(mode, frozen, matched, prefs_on):
        f = ready([4], checked=[])
        job = _done(V, 4, 2, "jd4", "2026-11-27T21:00:00", mode=mode)
        run = job["items"][0]["run"]
        if frozen is not None:
            run["frozen"] = frozen
        run["match_earlier"] = matched
        f["jobs"] = {"jobs": [job]}
        f["settings"]["match_earlier"] = prefs_on
        return f
    for name, args in {"redux_made_before_the_switch": ("standard", True, False, True), "bolt_with_the_switch_on": ("fast", True, False, True),
                       "redux_matched_switch_off": ("standard", True, True, False), "unfrozen_run": ("standard", None, True, True)}.items():
        out["h11_" + name] = {"fixture": record_fixture(*args), "steps": [
            {"js": f"session.view('{a}'); workspace.panel.view = 'list'"}, {"sleep": 0.3},
            {"eval": {"record": RECORD, "prefs_match": "session.serviceSettings ? session.serviceSettings.match_earlier : null"}},
        ]}
    # ------------------------------------------------ HUNT1-2: the band while the queue waits for the processor check
    import v6_screens as VV
    held, _, _ = VV.states()["X-check-held"]
    out["h12_check_held"] = {"fixture": held, "steps": [
        {"sleep": 0.3},
        {"eval": {"cost": "window.costState()", "finish_known": "window.batchFinish.known", "hold": "session.checkHold", "tray": "window.trayText()",
                  "times": "workspace.fileTable.entries.map(function (e, i) { var r = workspace.fileTable.table.rows[i]; return [e.im.run ? e.im.run.state : '', r ? r.time : ''] })"}},
    ]}
    deep = str(tmp / "a-long-folder-name-for-the-studio-renders" / "Sample02 Gallery Interior Renders" / "folder-locked" / "Enhanced")
    long_words = "The folder " + deep + " cannot be written to (Access is denied). Choose another folder."
    for size in ((1280, 800), (960, 540)):
        f = ready([4, 5], viewed=5, checked=[5])
        f["jobs"] = {"jobs": [_done(V, 4, 2, "jd4", "2026-11-27T21:00:00")]}
        out["qa15_%dx%d" % size] = {"fixture": f, "steps": [
            {"js": "window.width = %d; window.height = %d" % size}, {"sleep": 0.4},
            {"js": f"session.batchIds = ['{a}', '{b}']; session.batchStarted = Date.now() - 60000; session.lastSummary = null; "
                   f"session.setStartRefused(['{b}'], {json.dumps(long_words)}, 'bad_output_dir'); "
                   f"window.toast(L.startWords(1, L.shortRefusals([{{ ids: ['{b}'], message: {json.dumps(long_words)}, dir: {json.dumps(deep)} }}])), '', -1)"},
            {"sleep": 0.4},
            {"prop": {"toast_truncated": ["toastWords", "truncated"], "toast_lines": ["toastWords", "lineCount"]}},
            {"eval": {"toast_text": "toastItem.text", "toast_h": "toastItem.height", "toast_w": "toastItem.width", "canvas_w": "workspace.canvas.width",
                      "row": f"L.statusOf(session.byId['{b}'], null)", "row_menu": row_texts(b), "row_word_drawn": DRAWN_WORD % json.dumps("Not started: can't save"),
                      "summary": "(function () { session.finishBatchIfDone(); return [session.summaryWords(), window.statusState().shortWords] })()"}},
            {"js": "toastItem.shown = false; window.width = 1920; window.height = 1080"}, {"sleep": 0.3},
        ]}
    return out


CANVAS = "[workspace.canvas.zoom, workspace.canvas.cx, workspace.canvas.cy]"
# the picture's point (0..1 of its width and height) under a point of the canvas, as PictureView places the picture
UNDER = ("(function (fx, fy) { var cv = workspace.canvas, s = cv.shownZoom / cv.dpr, w = cv.vw * s, h = cv.vh * s, "
         "px = cv.width * fx, py = cv.height * fy; return [w <= cv.paneW ? (px - (cv.paneW - w) / 2) / w : cv.cx + (px - cv.paneW / 2) / w, "
         "h <= cv.paneH ? (py - (cv.paneH - h) / 2) / h : cv.cy + (py - cv.paneH / 2) / h] })(%s, %s)")
# the name of the table row that holds the keyboard focus ("" when none does)
FOCUS_ROW = "(function () { for (var p = window.activeFocusItem; p; p = p.parent) if (p.neighbours !== undefined) return p.name; return '' })()"
IN_TABLE = "(function () { for (var p = window.activeFocusItem; p; p = p.parent) if (p === workspace.fileTable) return true; return false })()"


# a render on a studio share opened by its name, with a space, a # and a % in its name (an invented server)
SHARE_URL = "file://fileserver-example/Projects/Sample02%20Gallery/Renders/Sample02%20dropped%20%2350%25.png"


def _view_cases(tmp, E, V, ready):
    from PySide6.QtCore import QUrl
    out = {}
    a, b = mid(4), mid(5)
    pics = tmp / "pics"
    pics.mkdir(parents=True, exist_ok=True)
    pa, pb = png(pics / "a.png", (200, 40, 40)), png(pics / "b.png", (40, 200, 40))
    late = pics / "late.png"                      # not there when the window first asks for it
    # ------------------------------------------------ H2-1: Try again on a picture that did not load, then another image
    f = ready([4, 5], checked=[4])
    f["media"] = {a: {"proxy": late.as_uri(), "thumb": pa.as_uri()}, b: {"proxy": pb.as_uri(), "thumb": pb.as_uri()}}
    out["h21_reload"] = {"fixture": f, "steps": [
        {"js": f"session.view('{a}')"}, {"sleep": 0.8},
        {"panes": "failed_first"},
        {"copyfile": [str(pa), str(late)]},
        {"invoke": "picturePane", "method": "reloadPicture"}, {"sleep": 0.6},
        {"panes": "after_try_again"},
        {"js": f"session.view('{b}')"}, {"sleep": 0.6},
        {"panes": "after_viewing_other"},
        {"js": f"session.view('{a}')"}, {"sleep": 0.6},
        {"panes": "back_to_first"},
    ]}
    # ------------------------------------------------ H2-6: the wheel
    f = ready([4], checked=[4])
    f["media"] = {a: {"proxy": pa.as_uri(), "thumb": pa.as_uri()}}
    out["h26_wheel"] = {"fixture": f, "steps": [
        {"js": f"session.view('{a}')"}, {"sleep": 0.4},
        {"eval": {"fit": "workspace.canvas.zoom"}},
        {"wheel": "canvas", "delta": 12, "n": 10}, {"sleep": 0.2},
        {"eval": {"after_ten_small_events": "workspace.canvas.zoom"}},
        {"js": "workspace.canvas.fit()"}, {"sleep": 0.1},
        {"wheel": "canvas", "delta": 12, "n": 9}, {"sleep": 0.1},
        {"eval": {"after_nine_small_events": "workspace.canvas.zoom"}},
        {"js": "workspace.canvas.fit()"}, {"sleep": 0.1},
        {"wheel": "canvas", "delta": 120, "n": 1}, {"sleep": 0.1},
        {"eval": {"after_one_notch": "workspace.canvas.zoom"}},
        # off the centre, from 100 %: the point under the pointer stays under it
        {"js": "workspace.canvas.actual(); workspace.canvas.cx = 0.5; workspace.canvas.cy = 0.5"}, {"sleep": 0.1},
        {"eval": {"under_before": UNDER % (0.3, 0.35)}},
        {"wheel": "canvas", "delta": 120, "n": 1, "fx": 0.3, "fy": 0.35}, {"sleep": 0.1},
        {"eval": {"after_off_centre": CANVAS, "under_after": UNDER % (0.3, 0.35)}},
        {"wheel": "canvas", "delta": -120, "n": 1, "fx": 0.3, "fy": 0.35}, {"sleep": 0.1},
        {"eval": {"after_back": CANVAS, "under_back": UNDER % (0.3, 0.35)}},
        {"js": "workspace.canvas.fit()"},
    ]}
    # ------------------------------------------------ H2-7: zoomed in, then the viewed image starts
    n4, w4, h4 = V.IMAGES[4]
    n5, w5, h5 = V.IMAGES[5]
    f = ready([4, 5, 6, 7], checked=[4])
    f["jobs"] = {"jobs": [_done_of(V, 7)]}
    q4 = V.job("jq4", "2026-11-27T23:00:00", [V.item(4, n4, w4, h4, "queued")], state="queued")
    q5 = V.job("jq5", "2026-11-27T23:01:00", [V.item(5, n5, w5, h5, "queued")], state="queued")
    out["h27_zoom_start"] = {"fixture": f, "steps": [
        # the first image viewed after the launch, then started
        {"js": f"session.view('{a}')"}, {"sleep": 0.3},
        {"js": "workspace.canvas.actual(); workspace.canvas.pan(-0.05, -0.04)"}, {"sleep": 0.1},
        {"eval": {"a_zoomed": CANVAS}},
        {"js": "session.mergeJob(JSON.parse(" + json.dumps(json.dumps(q4)) + "))"}, {"sleep": 0.2},
        {"eval": {"a_after_start": CANVAS, "a_state": f"session.byId['{a}'].run.state"}},
        # reached from another Ready image, then started
        {"js": f"session.view('{mid(6)}')"}, {"sleep": 0.2},
        {"js": f"session.view('{b}')"}, {"sleep": 0.2},
        {"eval": {"b_fit_on_view": CANVAS}},
        {"js": "workspace.canvas.actual(); workspace.canvas.pan(-0.05, 0)"}, {"sleep": 0.1},
        {"eval": {"b_zoomed": CANVAS}},
        {"js": "session.mergeJob(JSON.parse(" + json.dumps(json.dumps(q5)) + "))"}, {"sleep": 0.2},
        {"eval": {"b_after_start": CANVAS}},
        # another image viewed: Fit and centred
        {"js": f"session.view('{mid(7)}')"}, {"sleep": 0.2},
        {"eval": {"other_image": CANVAS}},
    ]}
    # ------------------------------------------------ H2-4, H2-5: the table's rows change count while scrolled and focused
    rows = [(i, "Sample02_Batch_%02d.jpg" % i, 3000, 2000) for i in range(30)]
    f = E.machine_base("128gb", rows)
    f["scene"] = {"viewed": mid(25), "checked": [mid(i) for i in range(30)]}
    extra = E.machine_media_record(31, "Sample02_Batch_31.jpg", 3000, 2000, "128gb")
    tv = "workspace.fileTable.table.view"
    out["h24_table_count"] = {"fixture": f, "steps": [
        {"js": "workspace.tableShown = true; workspace.resizeTable(1); workspace.resizeTable(1)"}, {"sleep": 0.3},
        {"js": tv + ".positionViewAtIndex(25, ListView.Contain)"}, {"sleep": 0.2},
        {"js": tv + ".itemAtIndex(25).forceActiveFocus(Qt.TabFocusReason)"}, {"sleep": 0.1},
        {"eval": {"before": "[" + tv + ".contentY, " + IN_TABLE + "]", "first_row_item": tv + ".itemAtIndex(0) !== null"}},
        {"js": "session.mergeInputs([JSON.parse(" + json.dumps(json.dumps(extra)) + ")], false)"}, {"sleep": 0.3},
        {"eval": {"after_one_more_row": "[" + tv + ".contentY, " + IN_TABLE + "]", "rows": "workspace.fileTable.entries.length",
                  "focused_row_name": FOCUS_ROW}},
        {"key": "Down"}, {"sleep": 0.1},
        {"eval": {"viewed_after_down": "session.viewed ? session.viewed.name : ''"}},
        # a filter that hides rows above the focused one keeps the focused row and its place in the list
        {"js": "workspace.fileTable.filter = 'Ready'"}, {"sleep": 0.2},
        {"eval": {"after_filter": "[" + IN_TABLE + ", " + FOCUS_ROW + "]"}},
        {"js": "workspace.fileTable.filter = 'All'"}, {"sleep": 0.2},
        # F6 into the table with its first row scrolled away
        {"js": tv + ".positionViewAtIndex(29, ListView.End); workspace.canvas.forceActiveFocus()"}, {"sleep": 0.2},
        {"js": f"session.view('{mid(20)}')"}, {"sleep": 0.1},
        {"js": tv + ".positionViewAtIndex(0, ListView.Beginning)"}, {"sleep": 0.1},
        {"eval": {"row20_made": tv + ".itemAtIndex(20) !== null"}},
        {"js": "window.cycleRegion(1); window.cycleRegion(1)"}, {"sleep": 0.1},
        {"focusname": "focus_after_f6"},
        {"eval": {"focused_after_f6": FOCUS_ROW}},
        {"key": "Down"}, {"sleep": 0.1},
        {"eval": {"viewed_after_f6_down": "session.viewed ? session.viewed.name : ''"}},
    ]}
    # ------------------------------------------------ H2-4: the Delete key removes the focused row: the focus stays in the list
    rows = [(i, "Sample02_Batch_%02d.jpg" % i, 3000, 2000) for i in range(8)]
    f = E.machine_base("128gb", rows)
    f["scene"] = {"viewed": mid(3), "checked": [mid(i) for i in (3, 4, 5)]}
    out["h24_delete_focused"] = {"fixture": f, "steps": [
        {"js": "workspace.tableShown = true"}, {"sleep": 0.2},
        {"js": tv + ".itemAtIndex(3).forceActiveFocus(Qt.TabFocusReason)"}, {"sleep": 0.1},
        {"key": "Delete"}, {"sleep": 0.4},
        {"eval": {"images": "session.images.length", "focused": FOCUS_ROW, "in_table": IN_TABLE}},
        {"key": "Down"}, {"sleep": 0.1},
        {"eval": {"viewed_after_down": "session.viewed ? session.viewed.name : ''"}},
    ]}
    # ------------------------------------------------ H2-10: files dropped from a share by its name, and from a drive
    f = ready([4], checked=[4])
    local = pics / "dropped #1 50% local.png"
    png(local, (90, 90, 90))
    out["h210_drop"] = {"fixture": f, "steps": [
        {"drop": [SHARE_URL, QUrl.fromLocalFile(str(local)).toString()]}, {"sleep": 0.3},
        {"eval": {"posted": "service.sent.filter(function (r) { return r.path === '/api/inputs' }).map(function (r) { return r.body.paths })",
                  "expect": json.dumps([QUrl(SHARE_URL).toLocalFile(), QUrl.fromLocalFile(str(local)).toLocalFile()])}},
    ]}
    return out


def _done_of(V, i):
    from tests.test_hunt2_fix import _done
    return _done(V, i, 2, "jd%d" % i, "2026-11-27T21:00:00")


@pytest.fixture(scope="module")
def win(tmp_path_factory):
    import early_wp5_screens as W
    from tests.test_hunt2_fix import _KeepV6Screens
    tmp = tmp_path_factory.mktemp("qafix1win")
    with _KeepV6Screens():
        cases = _window_cases(tmp)
        first = tmp / "first.json"
        W.fixture_file("X-early-import-nofigure", first)
    (tmp / "cases.json").write_text(json.dumps([dict(c, name=k) for k, c in cases.items()]), encoding="utf-8")
    script = tmp / "probe.py"
    script.write_text(_probe(), encoding="utf-8")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic", PYTHONIOENCODING="utf-8")
    done = subprocess.run([sys.executable, "-B", str(script), str(ROOT), str(tmp / "cases.json"), str(tmp / "state"), str(first)],
                          cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=400)
    line = [x for x in done.stdout.splitlines() if x.startswith("CASES ")]
    assert line and done.returncode == 0, (done.stdout + done.stderr)[-4000:]
    return json.loads(line[0][6:])


def walk(win, name, *keys):
    got = win[name]
    assert not got.get("__errors"), got.get("__errors")
    for k in keys:
        v = got.get(k)
        assert not (isinstance(v, dict) and "__probe_error" in v), (k, v)
    return got


# ====================================================================================== H2-3, H2-20: the checks stay the person's
def test_a_rows_save_copies_and_remove_leave_the_checks_and_undo_puts_them_back(win):
    g = walk(win, "h23_row_acts", "checked_at_start", "copies_results", "checked_after_remove", "checked_after_undo")
    three = [mid(4), mid(5), mid(6)]
    assert g["checked_at_start"] == three
    assert g["copies"] == "ok" and g["copies_results"] == [mid(7)] and g["checked_after_copies"] == three
    assert g["remove"] == "ok" and g["checked_after_remove"] == three and g["ready_checked"] == 3 and g["images_after_remove"] == 3
    assert g["images_after_undo"] == 4 and g["checked_after_undo"] == three, "the row put back unchecked, as it was"
    assert g["remove_checked_row"] == "ok" and g["checked_after_remove_b"] == [mid(4), mid(6)]
    assert g["checked_after_undo_b"] == three


def test_clear_finished_keeps_the_ready_images_checked(win):
    g = walk(win, "h23_clear_finished", "checked_after_clear", "checked_after_undo")
    assert g["images_after_clear"] == [mid(4), mid(5)] and g["checked_after_clear"] == [mid(4), mid(5)]
    assert g["images_after_undo"] == 3 and g["checked_after_undo"] == [mid(4), mid(5)]


def test_the_batch_summarys_save_copies_copies_that_batch_and_keeps_the_checks(win):
    g = walk(win, "h220_summary_copies", "summary", "copies_results", "checked_after", "menu_copies_results")
    assert g["summary"].startswith("1 done.") and "copies" in g["status_acts"]
    assert g["copies_results"] == [mid(7)], "the summary's one image, not every finished one"
    assert g["checked_after"] == [mid(4)]
    assert g["menu_copies_results"] == [mid(5), mid(6)]

# ====================================================================================== the view: H2-1, H2-4, H2-5, H2-6, H2-7, H2-10
def test_try_again_on_a_picture_keeps_every_pane_on_its_own_image(win):
    g = walk(win, "h21_reload", "after_try_again", "after_viewing_other", "back_to_first")
    for moment in ("after_try_again", "after_viewing_other", "back_to_first"):
        assert g[moment], moment
        for pane in g[moment]:
            assert pane["picture_source"] == pane["pane_source"], (moment, pane)
    assert any("b.png" in p["pane_source"] for p in g["after_viewing_other"])


def test_the_wheel_steps_per_notch_and_zooms_about_the_pointer(win):
    g = walk(win, "h26_wheel", "after_ten_small_events", "after_one_notch", "under_before", "under_after", "under_back")
    assert g["fit"] == 0
    assert g["after_ten_small_events"] == g["after_one_notch"] == 0.25, "ten small events are one notch: one step"
    assert g["after_nine_small_events"] == 0, "less than a notch is no step yet"
    zoom, cx, cy = g["after_off_centre"]
    assert zoom == 2 and cx < 0.5 and cy < 0.5
    assert abs(g["under_after"][0] - g["under_before"][0]) < 0.002 and abs(g["under_after"][1] - g["under_before"][1]) < 0.002
    assert g["after_back"][0] == 1 and abs(g["under_back"][0] - g["under_before"][0]) < 0.002


def test_starting_the_viewed_image_keeps_its_zoom_and_another_image_starts_at_fit(win):
    g = walk(win, "h27_zoom_start", "a_zoomed", "a_after_start", "b_zoomed", "b_after_start", "other_image")
    assert g["a_zoomed"][0] == 1 and g["a_state"] == "queued"
    assert g["a_after_start"] == g["a_zoomed"]
    assert g["b_fit_on_view"] == [0, 0.5, 0.5]
    assert g["b_after_start"] == g["b_zoomed"] and g["b_zoomed"][0] == 1
    assert g["other_image"] == [0, 0.5, 0.5]


def test_a_new_row_or_a_filter_keeps_the_tables_place_and_the_focused_row(win):
    g = walk(win, "h24_table_count", "before", "after_one_more_row", "viewed_after_down", "after_filter")
    y, focused = g["before"]
    assert y > 0 and focused is True
    assert g["after_one_more_row"] == [y, True] and g["rows"] == 31
    assert g["focused_row_name"] == "Sample02_Batch_25.jpg"
    assert g["viewed_after_down"] == "Sample02_Batch_26.jpg"
    assert g["after_filter"] == [True, "Sample02_Batch_26.jpg"]


def test_the_delete_key_on_the_focused_row_leaves_the_focus_on_the_row_in_its_place(win):
    g = walk(win, "h24_delete_focused", "images", "focused", "viewed_after_down")
    assert g["images"] == 5 and g["in_table"] is True
    assert g["focused"] == "Sample02_Batch_06.jpg"
    assert g["viewed_after_down"] == "Sample02_Batch_07.jpg"


def test_f6_into_a_scrolled_table_focuses_the_viewed_row(win):
    g = walk(win, "h24_table_count", "focus_after_f6", "focused_after_f6", "viewed_after_f6_down")
    assert g["focus_after_f6"]["class"] != "AeTable_QMLTYPE" and "AeTable_" not in g["focus_after_f6"]["class"].replace("AeTableRow", "")
    assert g["focused_after_f6"] == "Sample02_Batch_20.jpg"
    assert g["viewed_after_f6_down"] == "Sample02_Batch_21.jpg"


def test_a_file_dropped_from_a_share_by_its_name_is_posted_as_its_path(win):
    g = walk(win, "h210_drop", "posted", "expect")
    share, local = g["expect"]
    assert g["posted"] == [[share.replace("/", "\\"), local.replace("/", "\\")]]
    assert g["posted"][0][0].startswith("\\\\fileserver-example\\") and "#50%" in g["posted"][0][0] and " dropped " in g["posted"][0][0]


def test_the_drop_address_rule(qapp):
    """L.localPathOf over the address forms Qt gives (QUrl.fromLocalFile), against Qt's own reading of each."""
    from PySide6.QtCore import QUrl
    from tests.test_hunt2_fix import LOGIC
    from tests.test_early_wp3_session import make
    engine, root = make(qapp, LOGIC)
    for url in (SHARE_URL, "file://fileserver-example/share/a.png", QUrl.fromLocalFile(str(ROOT / "a b #1 %.png")).toString()):
        assert js(root, "L.localPathOf(%s)" % json.dumps(url)) == QUrl(url).toLocalFile().replace("/", "\\"), url

def _failed(i, err, scale=2, cards=(0,)):
    from tests.test_early_fix import failed_job
    return failed_job(i, err, scale=scale, cards=cards)


def test_an_engine_failure_offers_a_changed_request_beside_try_again(qapp):
    base = fx("128gb", [4])
    base["jobs"] = {"jobs": [_failed(4, V.service_error("engine", cards=[0, 1]), cards=(0, 1))]}
    root = stub_session(qapp, base)
    got = js(root, f's.recoveriesOf(s.byId["{mid(4)}"])')
    assert [r["how"] for r in got] == ["same", "memory", "one"]
    assert not any(r.get("disabled") for r in got)
    base["jobs"] = {"jobs": [_failed(4, V.service_error("engine"))]}
    root = stub_session(qapp, base)
    assert [r["how"] for r in js(root, f's.recoveriesOf(s.byId["{mid(4)}"])')] == ["same", "memory"]


def test_less_memory_waits_for_the_other_images_of_the_batch(qapp):
    """A failed for the card's memory while B runs; the service refuses a memory change while any image runs."""
    base = fx("128gb", [4, 5])
    n, w, h = V.IMAGES[5]
    job = _failed(4, V.service_error("gpu_oom", scale=4), scale=4, cards=(1,))
    job["items"].append(V.item(5, n, w, h, "running", progress=0.3, cards=[0], started="2026-11-27T22:01:00"))
    base["jobs"] = {"jobs": [job]}
    root = stub_session(qapp, base)
    got = js(root, f's.recoveriesOf(s.byId["{mid(4)}"])')
    assert got[0]["how"] == "memory" and got[0]["disabled"] is True
    assert got[0]["reason"] == "Use less memory can be turned on once the other images in this batch finish."
    assert [r["how"] for r in got if not r.get("disabled")] == ["two"]
    # B finishes: it is offered again
    done = json.loads(json.dumps(job))
    done["items"][1].update(state="done", progress=1, output="Out\\b_cu2x.png", timings={"started": "2026-11-27T22:01:00", "finished": "2026-11-27T22:09:00"})
    js(root, "s.mergeJob(%s)" % json.dumps(done))
    assert js(root, f's.recoveriesOf(s.byId["{mid(4)}"])')[0] == {"how": "memory", "disabled": False, "reason": ""}


def test_a_memory_change_the_service_never_takes_queues_nothing(qapp):
    base = fx("128gb", [4])
    base["jobs"] = {"jobs": [_failed(4, V.service_error("gpu_oom", scale=4), scale=4, cards=(1,))]}
    root = stub_session(qapp, base)
    answer(root, '''if (path === "/api/settings") return { err: { code: "engine_busy", status: 409,
        message: "Wait for the current images and previews to finish before changing the memory profile." } }; return null''')
    js(root, "s.retryLater.interval = 5; notices = []")
    js(root, f's.retry("{mid(4)}", "memory")')
    spin(qapp, 60)
    assert len([r for r in sent(root, "/api/settings") if r["method"] == "POST"]) == 20
    assert not sent(root, "/requeue")
    assert js(root, "notices") == ["Use less memory could not be turned on, so the image was not queued again. Wait for the current "
                                   "images and previews to finish before changing the memory profile."]
    # taken at once: the image is queued again with it
    root = stub_session(qapp, base)
    js(root, "notices = []")
    js(root, f's.retry("{mid(4)}", "memory")')
    spin(qapp, 8)
    assert sent(root, "/requeue") and js(root, "notices")[0] == "The next images use less memory."


# ====================================================================================== INT-B4X: Bolt 4x's own size limit
def _bolt4x(monkeypatch, on=True):
    from service import engine_options as eo
    monkeypatch.setattr(eo, "bolt_4x_on", lambda: on)
    rows = [(4, "Sample02_Wide.jpg", 2400, 1600), (5, "Sample02_Small.jpg", 1600, 1200)]
    f = E.machine_base("64gb", rows)
    f["item_settings"] = {}
    f["scene"] = {"checked": [mid(4), mid(5)]}
    fast = f["health"]["engine"]["fast"]
    fast["max_factor"] = eo.bolt_max_factor()
    if eo.fast_max_mp_4x() is not None:
        fast["max_mp_4x"] = eo.fast_max_mp_4x()
    return f, eo


def test_bolt_at_4x_says_its_own_limit_before_the_start(qapp, monkeypatch):
    f, eo = _bolt4x(monkeypatch)
    assert f["health"]["engine"]["fast"]["max_mp_4x"] == 2.3
    assert f["inputs"]["items"][0]["scales"]["4"]["finish"]["fast_refusal"]["reason"] == "size"   # 3.84 MP: over 2.3 at 4x
    assert f["inputs"]["items"][0]["scales"]["2"]["finish"]["fast_refusal"] is None
    root = stub_session(qapp, prefs={"newImages": {"mode": "fast", "look": "Default", "scale": 4}})
    js(root, "s.health = %s" % json.dumps(f["health"]))
    js(root, "s.mergeInputs(%s, true)" % json.dumps(f["inputs"]["items"]))
    spin(qapp)
    wide, small = image(root, 4), image(root, 5)
    assert wide["settings"]["mode"] == "standard" and wide["limitMode"] == "fast" and wide["settings"]["scale"] == 4
    assert wide["limit"] == "Over 2.3 MP: runs in Redux"
    assert small["settings"]["mode"] == "fast" and small["settings"]["scale"] == 4 and not small.get("limit")
    assert js(root, f'L.staysFigure([s.byId["{mid(4)}"]], "fast", s.rulesFast)') == 2.3
    # the same image at 2x is Bolt's: no limit
    js(root, f's.setScale(2, ["{mid(4)}"])')
    assert js(root, f'L.refusesSize(s.byId["{mid(4)}"], "fast", s.rulesFast, 2)') is False


def test_bolt_at_4x_says_its_limit_when_the_scale_is_changed_to_4x(qapp, monkeypatch):
    """The ordinary route: the image is in Bolt at 2x, and the person picks 4x (the panel's scale, Session.edit)."""
    f, eo = _bolt4x(monkeypatch)
    root = stub_session(qapp, prefs={"newImages": {"mode": "fast", "look": "Default", "scale": 2}})
    js(root, "s.health = %s" % json.dumps(f["health"]))
    js(root, "s.mergeInputs(%s, true)" % json.dumps(f["inputs"]["items"]))
    spin(qapp)
    assert image(root, 4)["settings"]["mode"] == "fast" and not image(root, 4).get("limit")
    js(root, "s.setScale(4)")                       # both checked: the panel's scale
    wide, small = image(root, 4), image(root, 5)
    assert wide["settings"]["scale"] == 4 and wide["settings"]["mode"] == "standard" and wide["limitMode"] == "fast"
    assert wide["limit"] == "Over 2.3 MP: runs in Redux" and status(root, 4)["status"] == "limit"
    assert small["settings"]["scale"] == 4 and small["settings"]["mode"] == "fast" and not small.get("limit")
    # back to 2x: Bolt takes it again
    js(root, "s.setScale(2)")
    wide = image(root, 4)
    assert wide["settings"]["mode"] == "fast" and wide["settings"]["scale"] == 2 and not wide.get("limit")


def test_with_bolt_at_2x_only_nothing_changes(qapp, monkeypatch):
    """The gate off (today): Bolt's 4x is a scale it does not make, so a 4x choice moves to 2x as before, and the
    refusal read is 2x's."""
    f, eo = _bolt4x(monkeypatch, on=False)
    assert "max_mp_4x" not in f["health"]["engine"]["fast"]
    root = stub_session(qapp, prefs={"newImages": {"mode": "fast", "look": "Default", "scale": 4}})
    js(root, "s.health = %s" % json.dumps(f["health"]))
    js(root, "s.mergeInputs(%s, true)" % json.dumps(f["inputs"]["items"]))
    spin(qapp)
    wide = image(root, 4)
    assert wide["settings"]["mode"] == "fast" and wide["settings"]["scale"] == 2 and not wide.get("limit")
    assert js(root, "s.rulesFast.maxMp4x") == 0

@pytest.mark.parametrize("code", FAILURE_CODES)
def test_every_failure_offers_more_than_the_same_request(win, code):
    """
    row menu has the failure's details (Save support details..., Open logs), as the status row's menu does."""
    g = walk(win, "qa12_" + code, "status", "row_menu")
    st, menu = g["status"], g["row_menu"]
    assert st["middle"] == "failure", st                 # its More menu: st.more, then Save support details..., Open logs
    assert "Save support details…" in menu and "Open logs" in menu, menu
    changed = [t for t in menu if t.startswith("Try again") and t != "Try again"]
    if code in ("gpu_oom", "ram_oom", "too_large", "engine", "mode_unavailable"):
        assert changed or st["more"], (code, menu, st)
    if code == "engine":
        assert st["actions"] == ["Try again"] and st["act"] == ["retry:same"]
        assert st["more"] == ["Try again using less memory", "Try again on one card"], st
        assert menu[:3] == ["Try again", "Try again using less memory", "Try again on one card"], menu


def _record_words(g):
    return json.dumps(g["record"])


def test_the_records_match_earlier_row_is_the_runs_never_the_switch(win):
    """a Redux result made before the switch, and a Bolt draft (a Bolt run never matches), never show it with
    the switch on; a matched run keeps it with the switch off; a run that is not frozen says nothing."""
    for name in ("redux_made_before_the_switch", "bolt_with_the_switch_on", "unfrozen_run"):
        g = walk(win, "h11_" + name, "record")
        assert "Match earlier" not in _record_words(g) and "Matched" not in _record_words(g), (name, g["record"])
    assert walk(win, "h11_bolt_with_the_switch_on", "prefs_match")["prefs_match"] is True
    g = walk(win, "h11_redux_matched_switch_off", "record", "prefs_match")
    assert g["prefs_match"] is False
    rows = json.loads(g["record"])
    assert {"label": "Match earlier results", "value": "On"} in rows or any("Match earlier results: On" in str(r.get("tip", "")) for r in rows), rows


def test_while_the_processor_check_holds_the_queue_the_band_says_the_hold(win):
    g = walk(win, "h12_check_held", "cost", "finish_known", "hold", "times")
    assert g["hold"].startswith("Waiting for the processor check")
    assert g["finish_known"] is False
    cost = g["cost"]
    assert cost["line1"] == "Waiting for the processor check" and cost["line2"] == "Time known when it ends", cost
    assert "Done around" not in json.dumps(cost) and cost["tip"].startswith(g["hold"])
    assert all(t == "" for state, t in g["times"] if state == "queued"), g["times"]
    assert "done around" not in g["tray"] and " left" not in g["tray"], g["tray"]      # the tray reads the same unknown finish


@pytest.mark.parametrize("size", ["1280x800", "960x540"])
def test_a_long_refusal_is_said_whole_and_the_row_and_summary_keep_it(win, size):
    g = walk(win, "qa15_" + size, "toast_truncated", "toast_lines", "row", "row_menu", "summary")
    assert g["toast_text"].startswith("Upscaling 1 image. 1 could not start. The folder ")
    assert "\\…\\folder-locked\\Enhanced cannot be written to" in g["toast_text"], g["toast_text"]
    assert g["toast_text"].endswith("Choose another folder.")
    assert g["toast_truncated"] is False and g["toast_lines"] <= 3, g
    assert g["toast_w"] <= g["canvas_w"] - 32 + 0.5
    assert g["row"]["status"] == "notStarted" and g["row"]["word"] == "Not started: can't save"
    assert g["row"]["sentence"].endswith("Choose another folder.") and "a-long-folder-name" in g["row"]["sentence"], "the row keeps it whole"
    assert "Choose another folder…" in g["row_menu"]
    assert g["row_word_drawn"] is not None and g["row_word_drawn"][0] is False, g["row_word_drawn"]   # drawn whole
    words, short = g["summary"]
    assert words.startswith("1 done, 1 not started.") and short == "1 done, 1 not started"


def test_show_file_says_why_when_it_cannot_open_the_result(tmp_path):
    """HUNT3-3, live: the real window, the demo service (fake engine) and its dry-run open."""
    from tests.test_integrate_fix2 import drive
    done, demo = drive("show_moved", tmp_path, CU_OPEN_DRYRUN="1")
    line = [x for x in done.stdout.splitlines() if x.startswith("FOUND ")]
    assert line and done.returncode == 0, (done.stdout + done.stderr)[-4000:]
    got = json.loads(line[0][6:])
    assert got["output_exists"] is True and got["in_place_toast"] == ""
    assert got["moved_toast"] == "Could not open the file location. That file or folder no longer exists."
    last = got["activity"][-1]
    assert last["kind"] == "warning" and last["text"] == got["moved_toast"] and last["technical"].startswith("log ")
    # HUNT1-1 on the service's own answer: the done run is frozen and did not match earlier results, so the record has no row
    assert got["run_match"] == [False, False] and got["record_match_row"] is False


def test_a_start_and_a_removal_made_while_the_engine_is_away_reach_it_once_when_it_answers(tmp_path):
    """H2-2, H2-11, live: the real window and the demo service, the window's requests pointed at a port nothing listens on
    (hunt-2's live2 walk), then back."""
    from tests.test_integrate_fix2 import drive
    done, demo = drive("engine_away", tmp_path)
    line = [x for x in done.stdout.splitlines() if x.startswith("FOUND ")]
    assert line and done.returncode == 0, (done.stdout + done.stderr)[-4000:]
    got = json.loads(line[0][6:])
    a, b, c = got["ids"]
    away = got["while_away"]
    assert [r for r in away["rows"] if r[0] == a] == [[a, "waiting", "Waiting for the engine"]], away
    assert away["held"] == 1 and away["toast"] == "1 image waits for the engine."
    assert away["commit_tip"] == "A batch started now begins when the engine is ready."
    assert got["after_remove"] == {"window": [a, c], "unsent": [b]}
    assert got["service_jobs_for_a"] == 1, "the start went once"
    assert got["service_inputs"] == got["window_ids"] == sorted([a, c]) and got["unsent_after"] == []


def test_a_long_folder_in_a_refusal_is_said_short_and_a_short_one_as_it_is(qapp, tmp_path):
    from tests.test_hunt2_fix import LOGIC
    from tests.test_early_wp3_session import make
    engine, root = make(qapp, LOGIC)
    deep = str(tmp_path / "Projects" / "Sample02 Gallery" / "Renders" / "Interior" / "Day" / "Enhanced")
    short = deep.split("\\")[0] + "\\…\\Day\\Enhanced"
    assert js(root, "L.shortPath(%s)" % json.dumps(deep)) == short
    assert js(root, "L.shortPath(%s)" % json.dumps("Out")) == "Out"
    msg = "The folder " + deep + " cannot be written to (Access is denied). Choose another folder."
    got = js(root, "L.shortRefusals([{ ids: ['a'], message: %s, dir: %s }])" % (json.dumps(msg), json.dumps(deep)))
    assert got[0]["message"] == "The folder " + short + " cannot be written to (Access is denied). Choose another folder."
    assert js(root, "L.shortRefusals([{ ids: ['a'], message: 'No.' }])")[0]["message"] == "No."


def test_a_start_refused_for_its_folder_says_it_short_in_the_toast_and_whole_on_the_row(qapp, tmp_path):
    deep = str(tmp_path / "Projects" / "Sample02 Gallery" / "Renders" / "Interior" / "folder-locked")
    base = fx("64gb", [4, 5])
    root = stub_session(qapp, base)
    answer(root, '''if (method === "POST" && path === "/api/jobs") {
        if (body.media_ids.indexOf("%(b)s") >= 0) return { err: { code: "bad_output_dir", status: 400,
            message: "The folder " + body.output_dir + " cannot be written to (Access is denied). Choose another folder." } }
        return { err: null, data: { id: "jok", created: "2026-11-30T09:00:00", items: [] } } }
        return null''' % {"b": mid(5)})
    # two groups (two settings), each posted to the deep folder
    js(root, f's.edit("Look", function (st) {{ return {{ settings: L.withLook(st, "Light") }} }}, "", false, ["{mid(5)}"])')
    js(root, "notices = []")
    js(root, "s.startGroups(%s, false, false, false)" % json.dumps(deep))
    spin(qapp, 10)
    short = deep.split("\\")[0] + "\\…\\Interior\\folder-locked"
    assert js(root, "notices") == ["Upscaling 1 image. 1 could not start. The folder " + short
                                   + " cannot be written to (Access is denied). Choose another folder."]
    st = status(root, 5)
    assert st["word"] == "Not started: can't save" and deep in st["sentence"]