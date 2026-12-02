"""

Session.qml and logic.js run in a QML engine with no window, with a scripted service (every request answered by the test,
as the service answers it) and the demo fixtures built with the real planner (tools/early_wp3_screens.py), so each refusal
and each failure sentence is the service's own. Main's words for the same states are in tests/test_early_fix_window.py,
and the live walks in tests/test_early_fix_live.py.

  for some images moves them to Redux and starts the rest; "Started" and "Upscaling" come after the answer.
"""
from __future__ import annotations

import ast
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]

# ------------------------------------------------------------------ the service side (plain Python)


def _runner_stub(ram_cap=29.3):
    return SimpleNamespace(settings=SimpleNamespace(get=lambda: {"ram_cap_gb": ram_cap}))


def _status(exc_type, message, interrupted=False):
    msgs = [["execution_error", {"exception_type": exc_type, "exception_message": message}]]
    if interrupted:
        msgs = [["execution_interrupted", {}]]
    return {"status_str": "error", "messages": msgs}


@pytest.mark.parametrize("exc,msg,code", [
    ("torch.OutOfMemoryError", "CUDA out of memory. Tried to allocate 2.00 GiB", "gpu_oom"),
    ("RuntimeError", "CUDA error: out of memory", "gpu_oom"),
    ("MemoryError", "Unable to allocate 1.47 GiB for an array", "ram_oom"),
    ("RuntimeError", "The paging file is too small for this operation to complete", "ram_oom"),
    ("RuntimeError", "[enforce fail at alloc_cpu.cpp:114] DefaultCPUAllocator: not enough memory", "ram_oom"),
    ("ValueError", "a node failed", "engine"),
])
def test_the_engines_error_is_classed_and_said_by_one_rule(exc, msg, code):
    from service.runner import Runner
    stub = _runner_stub()
    stub._engine_error = lambda *a, **kw: Runner._engine_error(stub, *a, **kw)
    got_code, text = Runner._engine_error(stub, _status(exc, msg), 0, 1, 2)
    assert got_code == code
    assert Runner._engine_error_text(stub, _status(exc, msg), 0, 1, 2) == text
    if code == "ram_oom":
        assert "system memory" in text and "graphics" not in text
    if code == "gpu_oom":
        assert "graphics card" in text


def test_an_interrupted_engine_is_an_engine_failure():
    from service.runner import Runner
    assert Runner._engine_error(_runner_stub(), _status("", "", interrupted=True), 0, 2, 4)[0] == "engine"


def test_every_failure_the_runner_raises_has_a_code():
    """Every ItemFailure raise site names an event the code table knows (or its own code): a new failure gets a class."""
    from service import ui_facts
    tree = ast.parse((ROOT / "service" / "runner.py").read_text(encoding="utf-8"))
    sites = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "ItemFailure":
            kw = {k.arg: k.value for k in node.keywords}
            event = kw.get("event")
            code = kw.get("code")
            sites.append((node.lineno, event.value if isinstance(event, ast.Constant) else None, code is not None))
    assert len(sites) >= 20
    for line, event, has_code in sites:
        assert event is not None, f"runner.py:{line} raises ItemFailure with no literal event"
        assert has_code or event in ui_facts.FAILURE_EVENT_CODES, f"runner.py:{line}: event {event!r} has no code"
    assert set(ui_facts.FAILURE_EVENT_CODES.values()) <= set(ui_facts.FAILURE_CODES)


def test_an_item_failure_carries_its_code():
    from service.runner import ItemFailure
    assert ItemFailure("x", event="disk_full").code == "disk_full"
    assert ItemFailure("x", event="output_name").code == "output_unwritable"
    assert ItemFailure("x", event="disk_check_failed").code == "work_folder"
    assert ItemFailure("x", event="engine_error", code="ram_oom").code == "ram_oom"
    assert ItemFailure("x", event="something_new").code == "engine"


def test_a_failed_card_says_whether_the_service_tries_it_again():
    from service.workers import Worker
    failed = SimpleNamespace(state="failed", start_failures=2, next_start_after=time.monotonic() + 40)
    info = Worker.retry_info(failed)
    assert info["retrying"] is True and info["start_failures"] == 2 and info["retry_limit"] is None
    assert 35 <= info["retry_in_s"] <= 40
    ready = SimpleNamespace(state="ready", start_failures=0, next_start_after=0.0)
    assert Worker.retry_info(ready) == {"start_failures": 0, "retrying": False, "retry_limit": None, "retry_in_s": None}


def test_the_job_refusal_names_each_refused_image_with_its_reason():
    """create_job's 400 fast_unavailable carries refused_ids [{media_id, reason}] beside the names (names can repeat)."""
    src = (ROOT / "service" / "runner.py").read_text(encoding="utf-8")
    assert "'refused_ids': [{'media_id': mid, 'reason': bad[0]} for _, bad, mid in fast_refused]" in src


def test_the_fake_engine_has_a_system_memory_fault():
    from service import fake_comfy
    assert "ramoom" in fake_comfy.FAULT_KINDS
    assert fake_comfy.parse_faults("ramoom") == [("ramoom", None)]


def test_a_copy_whose_profile_cannot_be_read_is_flagged_for_the_window(tmp_path):
    """
    the window's toast can say it (Main.copiesWords; tests/test_early_fix_window.py)."""
    pytest.importorskip("PIL")
    from PIL import Image
    from host.workspace_qt import UNREAD_PROFILE, save_copy
    src = tmp_path / "odd.png"
    Image.new("RGB", (40, 30), (120, 90, 60)).save(src, icc_profile=b"not a colour profile")
    (tmp_path / "out").mkdir()
    target, notes = save_copy(src, tmp_path / "out", "odd_client", "png8", 92, 0)
    assert notes == [UNREAD_PROFILE] and Path(target).is_file()
    src2 = (ROOT / "host" / "workspace_qt.py").read_text(encoding="utf-8")
    assert '"profile_unread": UNREAD_PROFILE in notes' in src2


# ------------------------------------------------------------------ the window side (Session.qml and logic.js)
pytest.importorskip("PySide6")

from tests.test_early_wp3_session import E, V, js, make, mid, qapp, spin  # noqa: F401,E402

STUB = '''import QtQuick
import "logic.js" as L
QtObject {
    id: root
    // a scripted service: answer(method, path, body) gives { err, data } (the test sets it); every request is kept
    property var svc: QtObject {
        property bool fixtureMode: true
        property bool connected: true
        property var sent: []
        property var answer: null
        function mediaUrl(p) { return String(p) }
        function url(p) { return String(p) }
        function request(method, path, body, cb) {
            sent = sent.concat([{ method: method, path: String(path), body: body ? JSON.parse(JSON.stringify(body)) : null }])
            var a = answer ? answer(method, String(path), body) : null
            a = a || { err: null, data: { ok: true } }
            Qt.callLater(function () { if (cb) cb(a.err || null, a.data === undefined ? null : a.data, a.err ? 400 : 200) })
        }
        function get(p, cb, o) { request("GET", p, null, cb) }
        function post(p, b, cb, o) { request("POST", p, b || {}, cb) }
        function del(p, cb, o) { request("DELETE", p, null, cb) }
    }
    property var prefsStore: ({})
    property var prefs: QtObject {
        function value(k, d) { return root.prefsStore.hasOwnProperty(k) ? JSON.parse(JSON.stringify(root.prefsStore[k])) : d }
        function setValue(k, v) { var m = Object.assign({}, root.prefsStore); m[k] = JSON.parse(JSON.stringify(v)); root.prefsStore = m }
        function legacy(a, b) { return null }
    }
    property var notices: []
    property var s: Session { service: root.svc; prefs: root.prefs; onNotice: (t, a, d) => root.notices = root.notices.concat([t]) }
}'''


def stub_session(qapp, fixture=None, prefs=None):
    engine, root = make(qapp, STUB)
    if prefs:
        js(root, "prefsStore = " + json.dumps(prefs))
    if fixture is not None:
        js(root, "s.loadFixture(%s)" % json.dumps(fixture))
    spin(qapp)
    return root


def rows(*idx):
    return [(i, *V.IMAGES[i]) for i in idx]


def fx(machine, idx, checked=None, settings=None, **kw):
    f = E.machine_base(machine, rows(*idx), **kw)
    f["item_settings"] = settings or {}
    f["scene"] = {"checked": [mid(i) for i in (checked if checked is not None else idx)]}
    return f


def answer(root, script):
    """script: JS body of answer(method, path, body) returning { err, data } or null."""
    js(root, "svc.answer = function (method, path, body) { %s }" % script)


def sent(root, path_part):
    return [r for r in js(root, "svc.sent") if path_part in r["path"]]


def image(root, i):
    return js(root, f's.byId["{mid(i)}"]')


def status(root, i):
    return js(root, f'L.statusOf(s.byId["{mid(i)}"], null)')


def test_an_image_bolt_refuses_is_added_in_redux_with_its_limit_word(qapp):
    """Preferences > New images in Bolt; the service's answer for the 4000 x 2500 render refuses it for its size."""
    base = fx("64gb", [9, 4])
    root = stub_session(qapp, prefs={"newImages": {"mode": "fast", "look": "Default", "scale": 2}})
    js(root, "s.health = %s" % json.dumps(base["health"]))
    js(root, "s.mergeInputs(%s, true)" % json.dumps(base["inputs"]["items"]))
    spin(qapp)
    big, small = image(root, 9), image(root, 4)
    assert big["scales"]["2"]["finish"]["fast_refusal"]["reason"] == "size"
    assert big["settings"]["mode"] == "standard" and big["limitMode"] == "fast"
    assert big["limit"] == "Over %g MP: runs in Redux" % V.fast_max_mp()
    assert status(root, 9)["status"] == "limit" and status(root, 9)["word"] == big["limit"]
    assert small["settings"]["mode"] == "fast" and not small.get("limit")
    # the mode list and header still show the choice
    assert js(root, "L.sharedMode(s.images)") == "fast"


def test_the_answer_for_an_image_coming_later_fits_it_again(qapp):
    base = fx("64gb", [9])
    root = stub_session(qapp, prefs={"newImages": {"mode": "fast"}})
    js(root, "s.health = %s" % json.dumps(base["health"]))
    first = json.loads(json.dumps(base["inputs"]["items"]))
    for sc in first[0]["scales"].values():
        sc.get("finish", {}).pop("fast_refusal", None)
    js(root, "s.mergeInputs(%s, true)" % json.dumps(first))
    assert image(root, 9)["settings"]["mode"] == "fast"
    # the scales answer that refuses it arrives (the next /api/inputs answer)
    js(root, "s.mergeInputs(%s, false)" % json.dumps(base["inputs"]["items"]))
    assert image(root, 9)["settings"]["mode"] == "standard" and image(root, 9)["limitMode"] == "fast"


def test_the_rules_coming_later_fit_waiting_images_again(qapp):
    base = fx("64gb", [4])
    root = stub_session(qapp, prefs={"newImages": {"mode": "fast", "scale": 4}})
    js(root, "s.mergeInputs(%s, true)" % json.dumps(base["inputs"]["items"]))
    assert image(root, 4)["settings"]["scale"] == 4          # no rules yet: nothing moves
    js(root, "s.health = %s" % json.dumps(base["health"]))
    spin(qapp)
    assert image(root, 4)["settings"]["scale"] == 2 and image(root, 4)["settings"]["mode"] == "fast"


REFUSE_BOLT = '''
    if (method === "POST" && path === "/api/jobs") {
        var fast = body.settings.mode === "fast"
        var big = body.media_ids.filter(function (m) { return m === "%(big)s" })
        if (fast && big.length) return { err: { code: "fast_unavailable", status: 400, message: "Bolt works on images up to about 9 MP. Choose Redux for larger images.",
                                                data: { reason: "size", refused: ["x"], refused_ids: [{ media_id: "%(big)s", reason: "size" }] } } }
        return { err: null, data: { id: "j" + body.media_ids.join(""), created: "2026-11-27T22:00:00", items: [] } }
    }
    return null'''


def test_a_start_bolt_refuses_for_one_image_starts_the_rest_and_says_so_after_the_answer(qapp):
    """The check's broken flow reached without the add-time fit: a stored limit-free Bolt image the service refuses."""
    base = fx("64gb", [9, 4], settings={mid(9): {"mode": "fast"}, mid(4): {"mode": "fast"}})
    root = stub_session(qapp)
    js(root, "s.loadFixture(%s)" % json.dumps(base))
    # as an older recording or a stale answer leaves it: in Bolt with no limit word
    js(root, f'(function () {{ var l = s.images.slice(); for (var i = 0; i < l.length; ++i) if (l[i].id === "{mid(9)}") {{ var im = Object.assign({{}}, l[i]); '
             f'im.settings = L.copySettings(im.settings); im.settings.mode = "fast"; im.limit = ""; im.limitMode = ""; l[i] = im }} s.images = l }})()')
    answer(root, REFUSE_BOLT % {"big": mid(9)})
    js(root, "notices = []")
    n = js(root, 's.startGroups("Out", false, false, false)')
    assert n == 2
    assert js(root, "notices") == [], "nothing is said before the service answers"
    assert not any(a["kind"] == "started" for a in js(root, "s.activity"))
    spin(qapp, 12)
    jobs = sent(root, "/api/jobs")
    assert len(jobs) == 3
    posted = [(r["body"]["media_ids"], r["body"]["settings"].get("mode", "standard")) for r in jobs[1:]]
    assert sorted(posted) == sorted([([mid(4)], "fast"), ([mid(9)], "standard")])
    assert js(root, "notices") == ["Upscaling 2 images."]
    assert image(root, 9)["limitMode"] == "fast" and image(root, 9)["settings"]["mode"] == "standard"
    assert status(root, 9)["word"].startswith("Over ")


def test_a_start_the_service_refuses_whole_says_its_sentence_and_nothing_else(qapp):
    base = fx("64gb", [4], settings={mid(4): {"mode": "fast"}})
    root = stub_session(qapp, base)
    answer(root, '''if (method === "POST" && path === "/api/jobs") return { err: { code: "fast_unavailable", status: 400,
        message: "Bolt is not available.", data: { reason: "no_recipe" } } }; return null''')
    js(root, "notices = []")
    js(root, 's.startGroups("Out", false, false, false)')
    spin(qapp, 8)
    assert len(sent(root, "/api/jobs")) == 1, "a refusal for another reason is not posted again"
    assert js(root, "notices") == ["Bolt is not available."]
    assert not any(a["kind"] == "started" for a in js(root, "s.activity"))


@pytest.mark.parametrize("machine,big,reason", [("64gb", 9, "size"), ("32gb", 0, "memory")])
def test_picking_bolt_stores_the_limit_of_an_image_it_refuses(qapp, machine, big, reason):
    base = fx(machine, [big, 4])
    if machine == "32gb":
        # re-based (tests/integrate_premises.py): Bolt refuses 2x of 2048 x 1280 for memory there, takes 1200 x 750
        from tests import integrate_premises as P
        P.with_size(base, "32gb", big, P.SMALL_32)
        P.with_size(base, "32gb", 4, P.BOLT_OK_32)
    root = stub_session(qapp, base)
    assert image(root, big)["scales"]["2"]["finish"]["fast_refusal"]["reason"] == reason
    js(root, 's.setMode("fast")')
    st = status(root, big)
    assert st["status"] == "limit" and image(root, big)["limitMode"] == "fast"
    if reason == "memory":
        assert st["word"] == "Runs in Redux" and st["sentence"] == "Too large for Bolt on this computer: runs in Redux."
    else:
        assert st["word"] == "Over %g MP: runs in Redux" % V.fast_max_mp()
    assert image(root, 4)["settings"]["mode"] == "fast"
    assert js(root, "s.undoStack.length") == 1
    # undo puts both back as they were; redo brings the limit back with the chosen mode
    js(root, "s.undo()")
    assert status(root, big)["status"] == "ready" and not image(root, big).get("limitMode")
    assert image(root, 4)["settings"]["mode"] == "standard"
    js(root, "s.redo()")
    assert status(root, big)["status"] == "limit" and image(root, big)["limitMode"] == "fast"
    assert image(root, 4)["settings"]["mode"] == "fast"


def test_picking_bolt_for_a_refused_image_alone_is_an_edit_with_an_undo(qapp):
    base = fx("64gb", [9])
    root = stub_session(qapp, base)
    js(root, 's.setMode("fast")')
    assert js(root, "s.undoStack.length") == 1 and status(root, 9)["status"] == "limit"


def test_a_later_change_keeps_the_chosen_mode_and_its_limit(qapp):
    base = fx("64gb", [9, 4])
    root = stub_session(qapp, base)
    js(root, 's.setMode("fast")')
    js(root, 's.setLook("Light")')
    assert status(root, 9)["status"] == "limit" and image(root, 9)["settings"]["look"] == "Light"
    # the band's split reads the stored limit (Main.costState: N in Bolt, M in Redux)
    assert js(root, "s.readyChecked.filter(function (im) { return im.limit }).length") == 1


def test_the_stored_settings_keep_the_chosen_mode(qapp):
    base = fx("64gb", [9, 4])
    root = stub_session(qapp, base)
    # a live service (storeSettings keeps nothing for a recording): its /health is the recording's
    answer(root, 'if (path === "/health") return { err: null, data: %s }; return null' % json.dumps(base["health"]))
    js(root, "svc.fixtureMode = false")
    spin(qapp, 4)
    js(root, 's.setMode("fast")')
    stored = js(root, 'prefsStore.itemSettings')
    assert stored[mid(9)]["mode"] == "fast" and stored[mid(4)]["mode"] == "fast"


def test_a_recording_with_a_limit_field_gets_its_words_from_the_service_answer(qapp):
    base = fx("64gb", [9, 4], settings={mid(9): {"mode": "standard", "limitMode": "fast", "limit": "anything"}})
    root = stub_session(qapp, base)
    assert image(root, 9)["limit"] == "Over %g MP: runs in Redux" % V.fast_max_mp()


FAIL_KINDS = ["gpu_oom", "ram_oom", "engine"]


def failed_job(i, err, scale=2, cards=(0,)):
    n, w, h = V.IMAGES[i]
    it = V.item(i, n, w, h, "failed", scale=scale, cards=list(cards), error=err, message=err["text"],
                started="2026-11-27T22:00:00", finished="2026-11-27T22:05:00")
    it["timings"]["queued"] = "2026-11-27T21:59:00"
    return V.job("j1", "2026-11-27T21:59:00", [it], state="done")


@pytest.mark.parametrize("kind", FAIL_KINDS)
def test_a_failure_shows_the_services_sentence_and_its_class_by_code(qapp, kind):
    base = fx("64gb", [4])
    err = V.service_error(kind, machine="64gb")
    base["jobs"] = {"jobs": [failed_job(4, err)]}
    root = stub_session(qapp, base)
    st = status(root, 4)
    assert st["sentence"] == err["text"]
    assert st["cause"] == {"gpu_oom": "oom", "ram_oom": "ram"}.get(kind, "other")
    assert st["word"] == ("Failed: out of memory" if kind != "engine" else "Failed")


@pytest.mark.parametrize("text", [
    "The result could not be named in Full res\\Sample House: [WinError 5] Access is denied.",
    "The result could not be named in Renders: [Errno 30] Read-only file system.",
    "The app work folder could not be checked (The device is not ready).",
])
def test_no_failure_is_classed_by_its_words(qapp, text):
    """The check's probe: an output folder named Full res is not a full drive, read-only is not an unreadable file."""
    base = fx("64gb", [4])
    code = "work_folder" if "work folder" in text else "output_unwritable"
    base["jobs"] = {"jobs": [failed_job(4, {"text": text, "log_ref": "r", "code": code})]}
    root = stub_session(qapp, base)
    st = status(root, 4)
    assert st["word"] == "Failed" and st["cause"] == "other" and st["sentence"] == text


def recoveries(root, i):
    return js(root, f's.recoveriesOf(s.byId["{mid(i)}"])')


def test_one_card_and_a_card_already_light_drop_the_recoveries_that_change_nothing(qapp):
    """A 12 GB card (Auto runs it balanced) on a one-card PC, at 2x: only plain Try again is left."""
    base = fx("12gbcard", [4])
    base["jobs"] = {"jobs": [failed_job(4, V.service_error("gpu_oom", machine="12gbcard"))]}
    root = stub_session(qapp, base)
    assert [p["name"] for p in base["health"]["engine"]["memory"]["profiles"]] == ["balanced"]
    got = recoveries(root, 4)
    assert [r["how"] for r in got] == ["two", "same"]
    assert got[0]["disabled"] is True and got[0]["reason"] == "This image is already at 2×."


def test_a_large_card_offers_less_memory_and_one_card_only_when_it_ran_on_two(qapp):
    base = fx("128gb", [4])
    base["jobs"] = {"jobs": [failed_job(4, V.service_error("gpu_oom", scale=4), scale=4, cards=(1,))]}
    root = stub_session(qapp, base)
    assert [r["how"] for r in recoveries(root, 4)] == ["memory", "two"]
    base["jobs"] = {"jobs": [failed_job(4, V.service_error("gpu_oom", scale=4, cards=[0, 1]), scale=4, cards=(0, 1))]}
    root = stub_session(qapp, base)
    assert [r["how"] for r in recoveries(root, 4)] == ["memory", "one", "two"]


def test_system_memory_never_offers_the_graphics_memory_profile(qapp):
    base = fx("128gb", [4])
    base["jobs"] = {"jobs": [failed_job(4, V.service_error("ram_oom", scale=4), scale=4)]}
    root = stub_session(qapp, base)
    assert [r["how"] for r in recoveries(root, 4)] == ["two"]
    base["jobs"] = {"jobs": [failed_job(4, V.service_error("ram_oom"))]}
    root = stub_session(qapp, base)
    assert [r["how"] for r in recoveries(root, 4)] == ["two", "same"]


def test_try_again_on_one_card_says_the_switch_it_turned_off(qapp):
    base = fx("128gb", [4])
    base["jobs"] = {"jobs": [failed_job(4, V.service_error("gpu_oom", cards=[0, 1]), cards=(0, 1))]}
    root = stub_session(qapp, base)
    js(root, "notices = []")
    js(root, f's.retry("{mid(4)}", "one")')
    spin(qapp, 8)
    assert [r["body"] for r in sent(root, "/api/settings") if r["method"] == "POST"] == [{"split": False}]
    assert sent(root, "/requeue")
    assert js(root, "notices")[0] == "Use both GPUs for one image is now off for the next images. Turn it on again in Preferences."
    # a refused change is said and nothing is requeued
    root = stub_session(qapp, base)
    answer(root, '''if (path === "/api/settings") return { err: { code: "bad", message: "No." } }; return null''')
    js(root, "notices = []")
    js(root, f's.retry("{mid(4)}", "one")')
    spin(qapp, 8)
    assert not sent(root, "/requeue") and js(root, "notices") == ["Try again on one card could not change the setting. No."]


def test_the_smaller_upscale_asks_for_the_services_smallest_scale(qapp):
    base = fx("128gb", [4])
    base["jobs"] = {"jobs": [failed_job(4, V.service_error("gpu_oom", scale=4), scale=4, cards=(1,))]}
    root = stub_session(qapp, base)
    js(root, f's.retry("{mid(4)}", "two")')
    spin(qapp, 6)
    assert sent(root, "/requeue")[0]["body"]["settings"]["scale"] == min(base["health"]["engine"]["standard"]["scales"])


def test_a_recovery_clears_the_last_summary_and_the_next_one_is_the_new_runs(qapp):
    """after Try again succeeds, the status row's summary is made again from the new run, never the failure."""
    base = fx("64gb", [4])
    job = failed_job(4, V.service_error("gpu_oom"))
    base["jobs"] = {"jobs": [job]}
    base["scene"]["batch"] = {"ids": [mid(4)], "started": "2026-11-27T21:59:00"}
    root = stub_session(qapp, base)
    js(root, "s.finishBatchIfDone()")
    assert js(root, "s.summaryWords()").startswith("0 done, 1 failed.")
    state = {"now": "failed"}
    queued = json.loads(json.dumps(job))
    queued["items"][0].update(state="queued", error=None, message="Waiting", timings={"queued": "2026-11-27T22:06:00"})
    done = json.loads(json.dumps(job))
    done["items"][0].update(state="done", error=None, message="Done", output="Out\\x_cu2x.png",
                            timings={"queued": "2026-11-27T22:06:00", "started": "2026-11-27T22:06:00", "finished": "2026-11-27T22:08:00"})
    answer(root, '''if (path.indexOf("/requeue") >= 0) return { err: null, data: { ok: true } }
        if (path.indexOf("/api/jobs?") === 0) return { err: null, data: { jobs: [%s] } }
        return null''' % json.dumps(job))
    js(root, f's.retry("{mid(4)}", "same")')
    spin(qapp, 8)
    # the refresh still says failed (an answer read before the requeue): no summary is made from it
    assert js(root, "s.lastSummary") is None
    answer(root, '''if (path.indexOf("/api/jobs?") === 0) return { err: null, data: { jobs: [%s] } }; return null''' % json.dumps(queued))
    js(root, "s.refreshJobs()")
    spin(qapp, 6)
    assert js(root, "s.lastSummary") is None and js(root, "s.running") is True
    answer(root, '''if (path.indexOf("/api/jobs?") === 0) return { err: null, data: { jobs: [%s] } }; return null''' % json.dumps(done))
    js(root, "s.refreshJobs()")
    spin(qapp, 6)
    assert js(root, "s.summaryWords()").startswith("1 done.")


def test_a_requeued_image_removed_before_the_answer_holds_no_later_summary(qapp):
    """
    summary."""
    base = fx("64gb", [4, 5])
    job = failed_job(4, V.service_error("gpu_oom"))
    n, w, h = V.IMAGES[5]
    job["items"].append(V.item(5, n, w, h, "done", cards=[0], output="Out\\y_cu2x.png", started="2026-11-27T22:00:00",
                               finished="2026-11-27T22:04:00"))
    base["jobs"] = {"jobs": [job]}
    root = stub_session(qapp, base)
    answer(root, 'if (path.indexOf("/requeue") >= 0) return { err: null, data: { ok: true } }\n'
                 'if (path.indexOf("/api/jobs?") === 0) return { err: null, data: { jobs: [%s] } }\n'
                 'return null' % json.dumps(job))
    js(root, f's.retry("{mid(4)}", "same")')
    spin(qapp, 8)
    assert list(js(root, "s.requeuePending")) == [mid(4)]
    js(root, f's.checkOnly(function (im) {{ return im.id === "{mid(4)}" }}); s.removeChecked()')
    js(root, f's.batchIds = ["{mid(5)}"]; s.lastSummary = null; s.finishBatchIfDone()')
    assert js(root, "s.summaryWords()").startswith("1 done.")
    assert js(root, "s.requeuePending") == {}


def test_a_card_is_retrying_only_when_the_service_says_so(qapp):
    root = stub_session(qapp, fx("128gb", [4]))
    assert js(root, 's.cardRetry({ state: "failed", retrying: true, start_failures: 2, retry_limit: null })') == \
        {"retrying": True, "failures": 2, "limit": 0}
    assert js(root, 's.cardRetry({ state: "failed", starts: 0 })')["retrying"] is False      # an older answer: off
    assert js(root, 's.cardRetry({ state: "idle", retrying: true })')["retrying"] is False


def test_the_drawn_fallback_is_the_services_describe():
    """The constants in logic.js are /api/controls' facts today (engine/controls.py describe); the window uses the
    service's once it answers, these only before (the parity is pinned so a drawn first frame never differs)."""
    from engine import controls
    d = controls.describe()
    src = (ROOT / "ui" / "qml" / "screens" / "logic.js").read_text(encoding="utf-8")
    order = [p["name"] for p in d["presets"]]
    assert 'var LOOK_ORDER = ' + json.dumps(order).replace('","', '", "') in src
    for p in d["presets"]:
        v = p["values"]
        assert "%s: [%d, %d, %d]" % (p["name"], v["creativity"], v["resemblance"], v["restoration"]) in src
    prot = [p["key"] for p in d["protect"] if p["default"]]
    assert "var PROTECT_DEFAULT = " + json.dumps(prot).replace('","', '", "') in src
    assert 'var DEFAULT_SEED = "%s"' % d["default_seed"] in src


def test_the_services_control_facts_replace_the_fallback_even_after_images_exist(qapp):
    from engine import controls
    d = json.loads(json.dumps(controls.describe()))
    for p in d["presets"]:
        if p["name"] == "Default":
            p["values"] = {"creativity": 52, "resemblance": 61, "restoration": 36}
    d["default_seed"] = "777"
    d["protect"] = [dict(p, default=(p["key"] == "people")) for p in d["protect"]]
    base = fx("64gb", [4, 5])
    root = stub_session(qapp, base)
    assert js(root, f's.byId["{mid(4)}"].settings.creativity') == 50
    js(root, "s.controls = %s" % json.dumps(d))           # /api/controls answers after the images (firstLoad's race)
    spin(qapp)
    assert js(root, 'L.lookValues("Default")') == [52, 61, 36]
    assert js(root, f's.byId["{mid(4)}"].settings.creativity') == 52
    assert js(root, 'L.effectiveValue(s.byId["%s"].settings, "resemblance")' % mid(4)) == 61
    assert js(root, "s.sharedValue('creativity')") == 52
    assert js(root, "L.defaultSettings(null).seed") == "777"
    assert js(root, "L.defaultSettings(null).protect") == ["people"]
    assert js(root, "L.LOOK_ORDER") == [p["name"] for p in d["presets"]]
