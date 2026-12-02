"""v6b:integrate: the second UI check's defects and the engine seams the
integration connects, each with no service.

Session.qml and logic.js run in a QML engine with no window and a scripted service (tests/test_early_fix.py's stub),
on the demo fixtures built with the real planner. The probes the check wrote
are the starting point: the asserts are the behaviour the check asked for.

  the service's sentence until they are changed or started.
- E1: the record names the engine that ran a run when it is not the arrangement's default engine.
- L1: /health limits sends the machine class's largest output, never less on a computer with more memory.
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------------ the service side (plain Python)
def _failed_writes(tree):
    """(line, keys) of every call in the runner that writes state='failed' with a literal error dict."""
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        kw = {k.arg: k.value for k in node.keywords if k.arg}
        st = kw.get("state")
        if not (isinstance(st, ast.Constant) and st.value == "failed"):
            continue
        err = kw.get("error")
        if isinstance(err, ast.Dict):
            out.append((node.lineno, {k.value for k in err.keys if isinstance(k, ast.Constant)}))
    return out


def test_every_failed_write_in_the_runner_sends_a_code():
    from service import ui_facts
    tree = ast.parse((ROOT / "service" / "runner.py").read_text(encoding="utf-8"))
    writes = _failed_writes(tree)
    assert writes, "no failed write with a literal error was found"
    for line, keys in writes:
        assert "code" in keys, f"runner.py:{line} writes a failure with no error.code"
    src = (ROOT / "service" / "runner.py").read_text(encoding="utf-8")
    for code in ("'code': 'internal'",):
        assert code in src
    assert "internal" in ui_facts.FAILURE_CODES


RAMS = [15.7, 23.6, 31.8, 39.5, 47.1, 55.0, 61.56, 95.6, 127.37, 191.6, 255.2]


def _states():
    from engine import banded_plan
    from service import ui_facts
    return {"none": ui_facts.NO_TABLE, "probe": ("bxf", banded_plan.PROBE_TABLE, "probe")}


@pytest.mark.parametrize("table", ["none", "probe"])
def test_the_largest_output_never_falls_as_memory_grows(table):
    """
    the same finish-table state, never fall as RAM grows (like for like: a 64 GB PC before its processor check below a
    """
    from service import settings, ui_facts
    state = _states()[table]
    prev = None
    for ram in RAMS:
        lim = ui_facts.limits(ram, settings.default_ram_cap_gb(ram), state)
        now = (lim["max_output_mp"], lim["max_side_px"])
        if prev is not None:
            assert now[0] >= prev[0] and now[1] >= prev[1], (ram, now, prev)
        prev = now


def test_a_finish_table_lifts_each_class_to_its_proven_size_and_none_says_what_runs_without_it():
    """the figure is the class's proven size only while a finish table applies (the 48 GB PC's 156.8 MP is its 4:5
    proof shape, 2800 x 3500 at 4x; the check scanned 16:10 only). Before it, what the planner takes here: the 64 GB PC
    makes about 70 MP, not 213 or 150 (v6b:integrate-check)."""
    from engine import banded_plan
    from service import ui_facts
    probe = _states()["probe"]
    assert ui_facts.limits(61.56, 59.0, probe)["max_output_mp"] == 213.0
    assert ui_facts.limits(127.37, 122.2, probe)["max_output_mp"] == 213.0
    assert ui_facts.limits(47.7, 45.2, probe)["max_output_mp"] == 156.0
    assert ui_facts.accepts(2800, 3500, 4, 45.2, probe)          # the 48 GB PC's proof size, with a table
    assert not ui_facts.accepts(2800, 3500, 4, 45.2, ui_facts.NO_TABLE)
    assert [ui_facts.limits(r, c, ui_facts.NO_TABLE)["max_output_mp"] for r, c in ((31.8, 29.3), (47.1, 44.6), (61.56, 59.0),
                                                                                   (127.37, 122.2))] == [11.0, 41.0, 70.0, 175.0]
    assert ui_facts.limits(61.56, 59.0, probe)["finish_table"] == "probe"
    assert ui_facts.limits(61.56, 59.0, ui_facts.NO_TABLE)["finish_table"] == "none"
    for c in banded_plan.MACHINE_CLASSES:
        cap = banded_plan.MACHINE_CLASSES[c]["min_cap"] + 7.0
        assert ui_facts.largest_output(cap, probe)[0] <= banded_plan.class_limit_mp(banded_plan.machine_class(cap)) + 1e-6


@pytest.mark.parametrize("ram,cap", [(31.8, 29.3), (47.7, 45.2), (61.56, 59.0), (127.37, 122.2)])
@pytest.mark.parametrize("table", ["none", "probe"])
def test_the_figure_is_an_image_the_service_accepts_and_the_import_line_says_it(monkeypatch, ram, cap, table):
    """the import line's figure is never more than a plan /api/inputs accepts: its witness, planned as the service
    plans an image card (media.make_plan with the table assigned as the runner assigns it), is accepted within the cap,
    and its output is at least the figure said. A larger image at the witness's shape and scale is refused."""
    from engine import banded_plan
    from service import media, ui_facts
    state = _states()[table]
    if table == "probe":
        monkeypatch.setattr(banded_plan, "BXF_TABLE", banded_plan.PROBE_TABLE, raising=False)
        monkeypatch.setattr(banded_plan, "BXF_TABLE_SOURCE", "probe", raising=False)
    else:
        monkeypatch.setattr(banded_plan, "BXF_TABLE", None, raising=False)
        monkeypatch.setattr(banded_plan, "BXF_AVAILABLE", False, raising=False)
    assert banded_plan.table_state()[0] == state[0]
    lim = ui_facts.limits(ram, cap)                              # the state read now, as /health reads it
    w, h, f = lim["witness"]
    p = media.make_plan(w, h, f, cap)
    assert p.ok and media.ram_refusal(p, cap) is None, (w, h, f, p.reason)
    assert w * h * f * f / 1e6 >= lim["max_output_mp"]
    assert lim["max_output_mp"] == int(lim["max_output_mp"])     # a whole MP, so the window's rounding says no more
    g = __import__("math").gcd(w, h)
    a, b = w // g, h // g
    q = media.make_plan(w + a, h + b, f, cap)                    # the next size of the same shape
    assert not (q.ok and media.ram_refusal(q, cap) is None) or (w + a) * (h + b) * f * f / 1e6 < lim["max_output_mp"] + 1


def test_health_never_waits_for_the_figure(monkeypatch):
    """/health is read every second; a figure with a finish table can take seconds. Until it is known the figure
    without a table stands (a table only adds sizes), said as pending, and the next answer has it."""
    import threading
    from engine import banded_plan
    from service import ui_facts
    gate = threading.Event()
    real = ui_facts.accepts
    slow_state = ("bxf", banded_plan.PROBE_TABLE, "test-slow")

    def slow(w, h, f, cap, state):
        if state[2] == "test-slow":
            gate.wait(10)
        return real(w, h, f, cap, state)
    monkeypatch.setattr(ui_facts, "accepts", slow)
    first = ui_facts.limits(61.56, 59.0, slow_state, wait=False)
    assert first["figure_pending"] is True and first["max_output_mp"] == 70.0 and first["finish_table"] == "none"
    gate.set()
    for _ in range(200):
        got = ui_facts.limits(61.56, 59.0, slow_state, wait=False)
        if not got["figure_pending"]:
            break
        __import__("time").sleep(0.05)
    assert got["figure_pending"] is False and got["max_output_mp"] == 213.0 and got["finish_table"] == "test-slow"


def test_health_sends_the_figure_with_the_runners_table():
    """the service's /health builds limits without waiting (health_facts)."""
    src = (ROOT / "service" / "ui_facts.py").read_text(encoding="utf-8")
    assert "h['limits'] = limits(ram_gb, ram_cap_gb, wait=False)" in src


# ------------------------------------------------------------------ the window side (Session.qml and logic.js)
pytest.importorskip("PySide6")

from tests.test_early_fix import V, answer, fx, image, js, mid, qapp, sent, spin, status, stub_session  # noqa: F401,E402


def job_with(i, state, **kw):
    n, w, h = V.IMAGES[i]
    it = V.item(i, n, w, h, state, mode="standard", **kw)
    it["timings"]["queued"] = "2026-11-28T01:00:00"
    return V.job("jA", "2026-11-28T01:00:00", [it], state="running" if state not in ("done", "failed") else "done")


def row(root, i):
    st = status(root, i)
    return {"status": st["status"], "word": st["word"], "sentence": st["sentence"],
            "editable": js(root, f's.isEditable(s.byId["{mid(i)}"])'),
            "limit": image(root, i).get("limit"), "limitMode": image(root, i).get("limitMode")}


RUN_KW = {"queued": {}, "running": {"progress": 0.4, "cards": [0], "started": "2026-11-28T01:00:01"},
          "done": {"cards": [0], "output": "Out\\a_cu2x.png", "started": "2026-11-28T01:00:01", "finished": "2026-11-28T01:03:00"}}


@pytest.mark.parametrize("state,want,editable", [("queued", "queued", True), ("running", "working", False), ("done", "done", False)])
def test_a_bolt_refused_image_reads_its_runs_state_not_its_limit(qapp, state, want, editable):
    """Bolt picked for two images; the 4000 x 2500 one is refused and runs in Redux. Each run state the service
    answers replaces the limit word; the chosen mode stays on the image (for Upscale again and the stored settings)."""
    root = stub_session(qapp, fx("64gb", [9, 4]))
    js(root, 's.setMode("fast")')
    assert status(root, 9)["status"] == "limit"
    js(root, "s.mergeJob(%s)" % json.dumps(job_with(9, state, **RUN_KW[state])))
    spin(qapp, 2)
    got = row(root, 9)
    assert got["status"] == want, got
    assert got["editable"] is editable, got
    assert "Redux" not in got["word"], got
    assert got["limitMode"] == "fast", got
    if state != "queued":
        assert mid(9) not in js(root, "s.editableChecked.map(function (im) { return im.id })")


def test_a_failed_bolt_refused_image_says_the_services_failure_and_its_recoveries(qapp):
    root = stub_session(qapp, fx("64gb", [9, 4]))
    js(root, 's.setMode("fast")')
    err = V.service_error("gpu_oom", machine="64gb")
    js(root, "s.mergeJob(%s)" % json.dumps(job_with(9, "failed", cards=[0], error=err, started="2026-11-28T01:00:01",
                                                    finished="2026-11-28T01:03:00")))
    spin(qapp, 2)
    st = status(root, 9)
    assert st["status"] == "failed" and st["sentence"] == err["text"], st
    recs = js(root, f's.recoveriesOf(s.byId["{mid(9)}"])')
    assert recs and recs[0]["how"] == "memory", recs


def test_a_start_with_one_group_refused_says_both_and_the_refused_rows_keep_the_sentence(qapp):
    """Save beside each image, two source folders; the service refuses the group whose Enhanced folder it cannot
    write and takes the other. The last words say both; the refused row says the service's sentence until it changes."""
    root = stub_session(qapp, fx("64gb", [9, 4]))
    refusal = "The output folder cannot be written to: Access is denied."
    answer(root, '''if (method === "POST" && path === "/api/jobs") {
        if (String(body.output_dir).indexOf("Sample03") >= 0) return { err: { code: "bad_output_dir", status: 400,
            message: "%s" } }
        return { err: null, data: { id: "j" + body.media_ids.join(""), created: "2026-11-28T01:00:00", items: [] } }
    }
    return null''' % refusal)
    js(root, "notices = []")
    js(root, 's.startGroups("Out", false, false, true)')
    spin(qapp, 10)
    notices = js(root, "notices")
    assert notices == ["Upscaling 1 image. 1 could not start. " + refusal], notices
    st = status(root, 9)
    assert st["status"] == "notStarted" and st["sentence"] == refusal, st
    # changed (a new Look for the checked images), the refusal is no longer its word
    js(root, 's.setLook("Light")')
    spin(qapp, 2)
    assert image(root, 9)["settings"]["look"] == "Light"
    assert status(root, 9)["status"] != "notStarted"


def test_a_start_refused_whole_still_says_only_the_services_sentence(qapp):
    root = stub_session(qapp, fx("64gb", [4]))
    answer(root, '''if (method === "POST" && path === "/api/jobs") return { err: { code: "bad_output_dir", status: 400,
        message: "The output folder cannot be written to: Access is denied." } }; return null''')
    js(root, "notices = []")
    js(root, 's.startGroups("Out", false, false, false)')
    spin(qapp, 8)
    assert js(root, "notices") == ["The output folder cannot be written to: Access is denied."]


RESTART_REFUSAL = "The output folder cannot be written to: Access is denied."
ENDED_RUNS = [
    ("failed", {"cards": [0], "started": "2026-11-28T01:00:01", "finished": "2026-11-28T01:03:00"}),
    ("stopped", {"cards": [0], "progress": 0.4, "started": "2026-11-28T01:00:01"}),
    ("cancelled", {}),
]


def _ended_job(state, kw):
    n, w, h = V.IMAGES[4]
    kw = dict(kw)
    if state == "failed":
        kw["error"] = V.service_error("gpu_oom", machine="64gb")
    it = V.item(4, n, w, h, state, mode="standard", **kw)
    it["timings"]["queued"] = "2026-11-28T01:00:00"
    return V.job("jA", "2026-11-28T01:00:00", [it], state="done")


@pytest.mark.parametrize("state,kw", ENDED_RUNS)
def test_a_refused_restart_of_an_image_whose_run_ended_says_the_refusal(qapp, state, kw):
    """an image whose last run failed, stopped or was taken out of the batch is started again and the service
    refuses the start. Its row says the service's sentence, not the old run's state, also after the refresh merges the
    old run again; a change to the image or a new run clears it."""
    root = stub_session(qapp, fx("64gb", [4]))
    old = _ended_job(state, kw)
    js(root, "s.mergeJob(%s)" % json.dumps(old))
    spin(qapp, 2)
    assert js(root, "s.readyChecked.map(function (im) { return im.id })") == [mid(4)]
    answer(root, '''if (method === "POST" && path === "/api/jobs") return { err: { code: "bad_output_dir", status: 400,
        message: "%s" } }; return null''' % RESTART_REFUSAL)
    js(root, "notices = []")
    js(root, 's.startGroups("Out", false, false, false)')
    spin(qapp, 6)
    assert js(root, "notices") == [RESTART_REFUSAL]
    got = row(root, 4)
    # (v6b:qa-fix-1, the word names the refusal's reason, by its code bad_output_dir)
    assert got["status"] == "notStarted" and got["word"] == "Not started: can't save" and got["sentence"] == RESTART_REFUSAL, got
    assert got["editable"] is True, got
    # the refresh answers the same ended run again (every few seconds): the refusal stays
    js(root, "s.mergeJob(%s)" % json.dumps(old))
    spin(qapp, 2)
    assert row(root, 4)["sentence"] == RESTART_REFUSAL
    # still Ready to start (the person fixes the folder and starts it again)
    assert js(root, "s.readyChecked.map(function (im) { return im.id })") == [mid(4)]
    # a new run of it (the start taken this time) clears it
    n, w, h = V.IMAGES[4]
    it2 = V.item(4, n, w, h, "queued", mode="standard")
    it2["timings"]["queued"] = "2026-11-28T02:00:00"
    js(root, "s.mergeJob(%s)" % json.dumps(V.job("jB", "2026-11-28T02:00:00", [it2], state="running")))
    spin(qapp, 2)
    assert row(root, 4)["status"] == "queued" and not image(root, 4).get("startRefused")


@pytest.mark.parametrize("state,kw", ENDED_RUNS[:1])
def test_a_refused_restart_is_cleared_when_the_image_changes(qapp, state, kw):
    """once the image is changed (a new Look) the refusal is no longer its word: the old run's state is said."""
    root = stub_session(qapp, fx("64gb", [4]))
    js(root, "s.mergeJob(%s)" % json.dumps(_ended_job(state, kw)))
    spin(qapp, 2)
    answer(root, '''if (method === "POST" && path === "/api/jobs") return { err: { code: "bad_output_dir", status: 400,
        message: "%s" } }; return null''' % RESTART_REFUSAL)
    js(root, 's.startGroups("Out", false, false, false)')
    spin(qapp, 6)
    assert row(root, 4)["sentence"] == RESTART_REFUSAL
    js(root, 's.setLook("Light")')
    spin(qapp, 2)
    assert row(root, 4)["status"] == state.replace("cancelled", "notStarted")


def test_a_paused_run_is_never_said_as_a_refused_start(qapp):
    """a run held by Pause is not an ended run (Resume carries it on): a stale refusal word is never said over it."""
    root = stub_session(qapp)
    paused = {"state": "stopped", "message": "Paused after pass 1 of 2", "progress": 0.5}
    im = {"id": "m1", "run": paused, "startRefused": RESTART_REFUSAL, "settings": {"scale": 2}}
    assert js(root, "L.statusOf(%s, null).status" % json.dumps(im)) == "paused"
    assert js(root, "L.endedRun(%s)" % json.dumps(paused)) is False


def test_the_status_row_says_a_failure_only_for_a_row_that_says_failed():
    """the status row's failure form (its recoveries) follows the row's own status, so a failed image whose new
    start was refused does not offer the failure's recoveries beside the refusal."""
    src = (ROOT / "ui" / "qml" / "Main.qml").read_text(encoding="utf-8")
    assert 'im.run.state === "failed" && L.statusOf(im, null).status === "failed"' in src


def _bolt_unusable(base):
    h = json.loads(json.dumps(base["health"]))
    h["engine"]["fast"]["available"] = False
    h["engine"]["fast"]["reason"] = "files_missing"
    return h


def test_new_images_in_bolt_while_bolt_cannot_be_used_run_in_redux_with_the_reason(qapp):
    """Preferences > New images in Bolt on a PC whose Bolt the service says cannot be used (not 'checking')."""
    base = fx("64gb", [4])
    root = stub_session(qapp, prefs={"newImages": {"mode": "fast", "look": "Default", "scale": 2}})
    js(root, "s.health = %s" % json.dumps(_bolt_unusable(base)))
    js(root, "s.mergeInputs(%s, true)" % json.dumps(base["inputs"]["items"]))
    spin(qapp)
    assert image(root, 4)["settings"]["mode"] == "standard"
    got = row(root, 4)
    assert got["status"] == "limit" and got["limitMode"] == "fast", got
    assert got["word"] == "Runs in Redux" and got["sentence"] == "Bolt can't be used, so it runs in Redux.", got
    answer(root, '''if (method === "POST" && path === "/api/jobs") return { err: null, data: { id: "j1",
        created: "2026-11-28T01:00:00", items: [] } }; return null''')
    js(root, "notices = []")
    js(root, 's.startGroups("Out", false, false, false)')
    spin(qapp, 8)
    posted = [r["body"] for r in sent(root, "/api/jobs")]
    assert posted and all((b["settings"].get("mode") or "standard") == "standard" for b in posted), posted
    assert js(root, "notices") == ["Upscaling 1 image."]


def test_a_mode_that_becomes_usable_again_takes_back_the_images_chosen_in_it(qapp):
    """the service's answer that Bolt can be used fits a waiting image back into Bolt (its limit's words go)."""
    base = fx("64gb", [4])
    root = stub_session(qapp, prefs={"newImages": {"mode": "fast", "look": "Default", "scale": 2}})
    js(root, "s.health = %s" % json.dumps(_bolt_unusable(base)))
    js(root, "s.mergeInputs(%s, true)" % json.dumps(base["inputs"]["items"]))
    spin(qapp)
    assert image(root, 4)["settings"]["mode"] == "standard"
    js(root, "s.health = %s" % json.dumps(base["health"]))
    spin(qapp, 3)
    assert image(root, 4)["settings"]["mode"] == "fast"
    assert row(root, 4)["status"] == "ready"


def test_a_mode_unavailable_failure_offers_redux_first(qapp):
    """a Bolt image failed at its start as mode_unavailable; the service says to queue it again in Redux."""
    n, w, h = V.IMAGES[4]
    base = fx("64gb", [4])
    err = {"text": "Bolt is not available, so this image was not upscaled. Queue it again in Redux.", "log_ref": "r",
           "code": "mode_unavailable"}
    it = V.item(4, n, w, h, "failed", mode="fast", cards=[0], error=err, message=err["text"],
                started="2026-11-28T01:00:01", finished="2026-11-28T01:00:02")
    it["timings"]["queued"] = "2026-11-28T01:00:00"
    base["jobs"] = {"jobs": [V.job("j1", "2026-11-28T01:00:00", [it], state="done")]}
    root = stub_session(qapp, base)
    answer(root, 'if (path.indexOf("/requeue") >= 0) return { err: null, data: { ok: true } }; return null')
    recs = js(root, f's.recoveriesOf(s.byId["{mid(4)}"])')
    assert recs[0]["how"] == "redux", recs
    js(root, f's.retry("{mid(4)}", "redux")')
    spin(qapp, 6)
    req = [r["body"] for r in sent(root, "/requeue")]
    assert req and (req[0]["settings"].get("mode") or "standard") == "standard", req


@pytest.mark.parametrize("a,b,want", [
    # 02:30 at +11:00 (15:30Z) is before 02:10 at +10:00 (16:10Z), though its text sorts after
    ("2026-04-05T02:30:00+11:00", "2026-04-05T02:10:00+10:00", -1),
    ("2026-11-28T01:00:00", "2026-11-28T01:00:00", 0),
    ("2026-11-28T01:00:01", "", 1),
])
def test_the_services_times_are_ordered_as_times(qapp, a, b, want):
    """Upscale again compared ISO text with a local offset; a daylight-saving change misordered it."""
    root = stub_session(qapp)
    assert js(root, "L.timeOrder(%s, %s)" % (json.dumps(a), json.dumps(b))) == want


ARR_TWO = {"kind": "two", "default_engine": "classic"}
ARR_NO_DEFAULT = {"kind": "two"}
ARR_REPLACE = {"kind": "replace", "default_engine": "large-image", "fallback_engine": "classic"}


@pytest.mark.parametrize("engine,arr,want", [
    ({"id": "classic", "label": "Classic engine"}, ARR_TWO, None),          # the default engine: no row (P4)
    # (v6b:integrate attempt 2): 5.0.2's reason for a Large-image run, a sentence in the roomy row's tooltip
    ({"id": "large-image", "label": "Large-image engine"}, ARR_TWO,
     {"label": "Engine", "value": "Large-image", "tip": "This size is beyond the Classic engine on this computer.",
      "reason": "this size is beyond the Classic engine on this computer"}),
    ({"id": "large-image", "label": "Large-image engine"}, ARR_REPLACE, None),
    ({"id": "classic", "label": "Classic engine", "fallback": {"code": "vram", "text": "Not enough graphics memory."}}, ARR_REPLACE,
     {"label": "Engine", "value": "Classic", "tip": "Not enough graphics memory.", "reason": "Not enough graphics memory."}),
    # the executor's fragments are lower case with no full stop (engine/executor.py FALLBACKS): a sentence in the tooltip
    ({"id": "classic", "label": "Classic engine", "fallback": {"code": "bolt_not_proven", "text": "Bolt on the Large-image engine is not proven yet"}},
     ARR_REPLACE, {"label": "Engine", "value": "Classic", "tip": "Bolt on the Large-image engine is not proven yet.",
                   "reason": "Bolt on the Large-image engine is not proven yet"}),
    ({"id": "classic", "label": "Classic engine"}, None, None),
    ({"id": "large-image", "label": "Large-image engine"}, ARR_NO_DEFAULT, None),   # no default said: unknown
    (None, ARR_TWO, None),
])
def test_the_record_names_the_engine_that_ran_while_two_run(qapp, engine, arr, want):
    """E1: the Made with record's Engine row, in 5.0.2's words, for a run on an engine other than the arrangement's
    default; absent arrangement, default or engine is unknown (no row)."""
    root = stub_session(qapp)
    health = {"engine": {"arrangement": arr}} if arr else {"engine": {}}
    assert js(root, "L.engineRecordRow(%s, %s)" % (json.dumps(engine), json.dumps(health))) == want


def test_bolts_figure_is_not_said_for_an_image_kept_in_redux_for_another_reason(qapp):
    root = stub_session(qapp, fx("64gb", [9]))
    js(root, 's.setMode("fast")')
    assert js(root, f'L.staysFigure([s.byId["{mid(9)}"]], "fast", s.rulesFast)') == js(root, "s.rulesFast.maxMp")
    im = image(root, 9)
    im["limitReason"] = "unusable"
    assert js(root, "L.staysFigure([%s], 'fast', s.rulesFast)" % json.dumps(im)) == 0


HALO_ROW = {"label": "Halo Reduction (beta)", "value": "On"}
MATCHED_ROW = {"label": "Match earlier results", "value": "On"}       # (v6b:qa-fix-1, the run's own fact)
LIGHTER_ROW = {"label": "Lighter setting", "value": "To fit this computer's memory"}
LARGE_ROW = {"label": "Engine", "value": "Large-image"}
CLASSIC_ROW = {"label": "Engine", "value": "Classic", "tip": "this computer has less memory than the Large-image engine plans for"}
DESCRIBED_ROW = {"label": "Description", "value": "Late afternoon light on the harbour"}


@pytest.mark.parametrize("extra", [[HALO_ROW], [LARGE_ROW], [MATCHED_ROW], [CLASSIC_ROW], []])
def test_one_short_optional_row_stays_a_row_of_its_own(qapp, extra):
    """a short panel holds one optional row of one line (X-halo-record's lead ends 701 against the band's 704)."""
    root = stub_session(qapp)
    assert js(root, "L.foldRecordRows(%s, false)" % json.dumps(extra + [None])) == extra
    assert js(root, "L.foldRecordRows(%s, true)" % json.dumps(extra + [None])) == extra


@pytest.mark.parametrize("extra,value", [
    ([LARGE_ROW, MATCHED_ROW], "2 details"),          # the check's CHK-large-matched
    ([CLASSIC_ROW, LIGHTER_ROW], "2 details"),        # CHK-replace-32gb-lighter
    ([HALO_ROW, LIGHTER_ROW], "2 details"),           # CHK-two-halo-lighter (no Engine row, the earlier overflow)
    ([DESCRIBED_ROW, HALO_ROW, MATCHED_ROW, LIGHTER_ROW, CLASSIC_ROW], "5 details"),
    ([LIGHTER_ROW], "Lighter setting"),               # one row whose words take more than a line
    ([DESCRIBED_ROW], "Description"),
])
def test_optional_rows_share_one_line_on_a_short_panel(qapp, extra, value):
    """two or more optional rows, or one that takes more than a line, are one row on a short panel ("Also"), with
    every row's words in its tooltip; where the panel is roomy each stays a row of its own."""
    root = stub_session(qapp)
    got = js(root, "L.foldRecordRows(%s, false)" % json.dumps(extra))
    assert len(got) == 1 and got[0]["label"] == "Also" and got[0]["value"] == value, got
    tip = got[0]["tip"]
    for r in extra:
        assert r["label"] + ": " + r["value"] in tip, (r, tip)
    assert js(root, "L.foldRecordRows(%s, true)" % json.dumps(extra)) == extra


def test_the_folded_engine_says_its_reason_in_5_0_2s_form(qapp):
    """
    'Engine: Large-image (this size is beyond the Classic engine on this computer)'."""
    root = stub_session(qapp)
    got = js(root, "L.foldRecordRows(%s, false)" % json.dumps([HALO_ROW, CLASSIC_ROW]))
    assert got[0]["tip"] == ("Halo Reduction (beta): On. Engine: Classic (this computer has less memory than the Large-image "
                             "engine plans for).")


def test_the_panel_draws_the_optional_rows_through_the_fold():
    """Panel.recordRows puts every optional row through L.foldRecordRows with the panel's own roominess."""
    src = (ROOT / "ui" / "qml" / "screens" / "Panel.qml").read_text(encoding="utf-8")
    assert "rows = rows.concat(L.foldRecordRows(extra, panel.roomyRecord))" in src
    assert 'extra.push({ label: "Description"' in src
    # Match earlier results, as the run was frozen (v6b:qa-fix-1; tests/test_qa_fix1.py)
    assert "extra.push(L.matchedRecordRow(panel.recordMatched))" in src
    # Halo Reduction (beta) by the plan it ran with (v6b:integrate attempt 2; tests/test_integrate_halo_record.py)
    assert "extra.push(L.haloRecordRow(e, panel.recordPlan, " in src
    assert "extra.push(L.lighterRecordRow(panel.recordPlan))" in src
    assert "extra.push(L.engineRecordRow(panel.recordEngine, panel.health))" in src


def _liftable(base, i, scale=4, minutes=25):
    """The service's answer for image i at `scale` on a PC whose processor is not measured yet: the planner refuses it,
    and the processor check could lift it (Runner.scale_probe; tests/test_integrate_fix_check.py drives the service)."""
    f = json.loads(json.dumps(base))
    for it in f["inputs"]["items"]:
        if it["id"] == mid(i):
            sc = it["scales"][str(scale)]
            sc.update(ok=False, probe={"code": "probe_needed", "minutes": minutes},
                      reason="This upscale would need about 86 GB of memory, more than the 59 GB the app may use. Choose a "
                             "smaller upscale or a smaller image. The app measures this computer's processor for the "
                             "Large-image engine when it is free (up to about %d minutes), and this size may fit after that." % minutes)
    return f


def test_a_size_the_check_could_lift_is_choosable_and_the_window_asks_for_the_check_once(qapp):
    """the row says the service's refusal with its note; the scale cell stays choosable (choosing the size is what
    asks for the check); the window asks the service for the check for the size the person chose, once."""
    base = _liftable(fx("64gb", [4], settings={mid(4): {"scale": 4}}), 4)
    root = stub_session(qapp, base)
    im = image(root, 4)
    assert im["settings"]["scale"] == 4
    st = status(root, 4)
    assert st["status"] == "tooLarge" and "measures this computer's processor" in st["sentence"], st
    assert js(root, f'L.scaleReason(4, "standard", s.rulesRedux, [s.byId["{mid(4)}"]])') == ""
    assert js(root, f'L.checkCanLift(s.byId["{mid(4)}"], 4).code') == "probe_needed"
    assert js(root, f'L.checkCanLift(s.byId["{mid(4)}"], 2)') is None
    assert not sent(root, "/api/engine/processor-check")            # a recording (fixture mode) asks for nothing
    js(root, "svc.connected = false; svc.fixtureMode = false")
    js(root, "s.askChecks()")
    spin(qapp, 2)
    js(root, "s.askChecks()")
    spin(qapp, 2)
    asked = [r["body"] for r in sent(root, "/api/engine/processor-check")]
    assert asked == [{"media_ids": [mid(4)], "scale": 4}], asked
    # still not startable: the check has not run
    assert js(root, "s.readyChecked.map(function (im) { return im.id })") == []


def test_when_the_planners_table_changes_the_window_plans_the_images_again(qapp):
    """/health limits.plans_key changes once the check lands; the window reads /api/inputs again and the size the
    check lifted is Ready to start."""
    plain = fx("64gb", [4], settings={mid(4): {"scale": 4}})
    base = _liftable(plain, 4)
    root = stub_session(qapp, base)
    js(root, "svc.connected = false; svc.fixtureMode = false; s.healthSeen = true")
    js(root, 's.plansChanged({ limits: { plans_key: "k1" } })')        # the first answer only sets the key
    spin(qapp, 2)
    assert not sent(root, "/api/inputs")
    lifted = plain["inputs"]["items"]
    for it in lifted:
        if it["id"] == mid(4):
            it["scales"]["4"].update(ok=True, reason=None)
            it["scales"]["4"].pop("probe", None)
    answer(root, 'if (method === "GET" && path === "/api/inputs") return { err: null, data: { items: %s } }; return null'
           % json.dumps(lifted))
    js(root, 's.plansChanged({ limits: { plans_key: "k1" } })')        # unchanged: nothing
    spin(qapp, 2)
    assert not sent(root, "/api/inputs")
    js(root, 's.plansChanged({ limits: { plans_key: "k2" } })')
    spin(qapp, 4)
    assert len(sent(root, "/api/inputs")) == 1
    assert status(root, 4)["status"] == "ready"
    assert js(root, "s.readyChecked.map(function (im) { return im.id })") == [mid(4)]
