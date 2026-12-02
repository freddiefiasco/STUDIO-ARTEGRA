"""The v6 screens (screens loop, version 1): the workspace's rules, its one model, the demo-only switches, the host
services they use, and a load of every captured state with no QML warning.

- Session.qml: each image owns its settings; the panel edits only the checked images that have not
  started; Undo restores exactly the images a change touched, whatever is checked or viewed later, and names an image
  that started meanwhile; while Bolt's files are checked no request resolves to Bolt.
- host: --state-fixture and --capture are refused outside demo and smoke (W8); a fixture with keys no screen reads is
  refused; Save copies never enlarges, never overwrites and writes no settings file; presets are files.
- Every state tools/v6_screens.py captures loads in the real host offscreen (--smoke) with no QML warning.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCREENS = ROOT / "ui" / "qml" / "screens"

pytest.importorskip("PySide6")


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication.instance() or QGuiApplication([sys.argv[0]])
    yield app


_alive = []


def make(qapp, source):
    from PySide6.QtCore import QByteArray, QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    engine = QQmlEngine()
    comp = QQmlComponent(engine)
    comp.setData(QByteArray(source.encode()), QUrl.fromLocalFile(str(SCREENS / "probe.qml")))
    obj = comp.create()
    assert obj is not None, comp.errorString()
    QQmlEngine.setObjectOwnership(obj, QQmlEngine.ObjectOwnership.CppOwnership)
    _alive.append((engine, comp, obj))             # kept for the module: the engine and component own what they made
    return engine, obj


def spin(qapp, n=6):
    from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
    for _ in range(n):
        loop = QEventLoop()
        QTimer.singleShot(5, loop.quit)
        loop.exec()
        QCoreApplication.processEvents()


# ------------------------------------------------------------------ logic.js
@pytest.fixture(scope="module")
def logic(qapp):
    engine, obj = make(qapp, 'import QtQuick\nimport "logic.js" as L\nQtObject { function call(name, args) { return L[name].apply(null, args) } }')
    from PySide6.QtCore import Q_ARG, Q_RETURN_ARG, QMetaObject

    def call(name, *args):
        return plain(QMetaObject.invokeMethod(obj, "call", Q_RETURN_ARG("QVariant"), Q_ARG("QVariant", name), Q_ARG("QVariant", list(args))))
    call.engine = engine
    yield call


def test_durations_say_about_and_round_like_a_person(logic):
    assert logic("durationWords", 0.5) == "about 30 s"
    assert logic("durationWords", 52.2) == "about 52 min"
    assert logic("durationWords", 105) == "about 1 h 45 min"
    assert logic("durationWords", 165) == "about 2 h 45 min"
    assert logic("durationWords", 333) == "about 5 h 35 min"          # past 3 h, to 5 min


def test_a_past_time_is_said_to_the_minute(logic):
    # "took 3 h 31 min" for 12,660 s, never the estimate's 5-minute rounding
    assert logic("pastWords", 12660) == "3 h 31 min"
    assert logic("pastWords", 1500) == "25 min" and logic("pastWords", 42) == "42 s"
    assert logic("tookWords", 12660) == "Took 3 h 31 min"


def test_parts_and_passes_have_their_own_words_and_the_tick_is_a_parts_end(logic):
    # one part: the engine's pass and no tick; more parts: the part, the tick where it ends by
    # the plan's minutes (times 0.99, as the service counts progress); the service's pause message in parts
    one = {"stage": 0, "stages": 1, "partMinutes": [45.3]}
    two = {"stage": 0, "stages": 2, "partMinutes": [45.3, 45.3]}
    live = {"pass": "detail", "pass_index": 2, "passes": 2}
    assert logic("passWords", live, one) == "Adding detail, pass 2 of 2" and logic("partTick", one) == -1
    assert logic("passWords", live, two) == "Adding detail, part 1 of 2" and abs(logic("partTick", two) - 0.495) < 1e-6
    assert logic("pauseWords", "Paused after pass 1 of 2") == "after part 1 of 2"


def test_halo_reduction_reaches_the_request_only_once_the_service_lists_it(logic):
    # one rule, haloRuns(settings, listed), for the request and every word the window says about it
    s = logic("defaultSettings", {"haloReduction": True})
    off = logic("defaultSettings", None)
    assert s["haloReduction"] is True and off["haloReduction"] is False
    assert "halo_reduction" not in logic("requestOf", s, False) and logic("haloRuns", s, False) is False
    assert logic("requestOf", s, True)["halo_reduction"] is True and logic("haloRuns", s, True) is True
    assert "halo_reduction" not in logic("requestOf", off, True) and logic("haloRuns", off, True) is False   # off: as before
    assert "halo_reduction" not in logic("requestOf", s)          # no listing given: never sent
    # the stored setting stays in the settings' key, so a change of it alone is an edit with its Undo
    assert logic("settingsKey", s) != logic("settingsKey", off)
    assert logic("settingsOfEffective", {"preset": "Default", "scale": 2, "halo_reduction": True})["haloReduction"] is True


def test_clock_times_carry_their_day_past_midnight(logic, qapp):
    engine, obj = make(qapp, 'import QtQuick\nimport "logic.js" as L\nQtObject {\n'
                       'property string a: L.clockWords(new Date(2026, 10, 20, 21, 40), new Date(2026, 10, 20, 19, 10), false)\n'
                       'property string b: L.clockWords(new Date(2026, 10, 21, 1, 25), new Date(2026, 10, 20, 19, 10), false)\n'
                       'property string c: L.clockWords(new Date(2026, 10, 22, 9, 5), new Date(2026, 10, 20, 19, 10), false)\n'
                       'property string d: L.clockWords(new Date(2026, 10, 21, 1, 25), new Date(2026, 10, 20, 19, 10), true) }')
    nb = "\u00a0"
    assert obj.property("a") == "9:40" + nb + "pm"
    assert obj.property("b") == "1:25" + nb + "am tomorrow"
    assert obj.property("c") == "Sunday 9:05" + nb + "am"
    assert obj.property("d") == "01:25 tomorrow"


def test_bolt_moves_what_it_cannot_take_and_says_so(logic):
    image = {"w": 3000, "h": 2000, "scales": {"2": {"finish": {"fast_refusal": None}}}}
    rules = {"looks": ["Light", "Default"], "maxScale": 2, "maxMp": 0}
    s = logic("defaultSettings", {"scale": 4, "look": "Strong", "creativity": 60, "resemblance": 56, "restoration": 45})
    out = logic("fitToMode", s, "fast", image, rules)
    assert out["settings"]["mode"] == "fast" and out["settings"]["scale"] == 2 and out["settings"]["look"] == "Default"
    assert (out["settings"]["creativity"], out["settings"]["resemblance"], out["settings"]["restoration"]) == (50, 60, 35)
    assert [m["key"] for m in out["moved"]] == ["scale", "look"]
    assert logic("movedNote", out["moved"], "fast") == "Scale set to 2\u00d7, Look set to Default for Bolt."


def test_an_image_the_engine_refuses_for_bolt_stays_in_redux(logic):
    big = {"w": 4000, "h": 2500, "scales": {"2": {"finish": {"fast_refusal": {"reason": "size"}}}}}
    rules = {"looks": ["Light", "Default"], "maxScale": 2, "maxMp": 0}
    out = logic("fitToMode", logic("defaultSettings", None), "fast", big, rules)
    assert out["staysRedux"] is True and out["settings"]["mode"] == "standard"
    assert logic("staysWords", 1, 4, "fast") == "1 of 4 too large for Bolt stays in Redux."
    assert logic("staysWords", 1, 4, "fast", 9) == "1 of 4 over 9 MP stays in Redux."      # inside the row
    assert logic("staysWords", 12, 48, "fast", 9) == "12 of 48 over 9 MP stay in Redux."


def test_disabled_cells_say_why(logic):
    """a scale is refused by the service's own plan for each image (scales[s].ok and its
    reason), never by a size rule in the window; a scale cell is disabled only when no checked image can take it, and
    the line under the scales says, with counts, which scales the checked images can't take."""
    rules = {"looks": ["Light", "Default"], "maxScale": 2, "maxMp": 0}
    assert logic("scaleReason", 4, "fast", rules, []) == "4\u00d7 and above are Redux only."
    assert logic("lookReason", "Heavy", "fast", rules) == "Strong, Heavy and Extreme are Redux only."
    big = {"w": 4096, "h": 2816, "scales": {"4": {"ok": False, "reason": "4\u00d7 would make a 16,384 \u00d7 11,264 px image (185 MP)."},
                                           "8": {"ok": False, "reason": "8\u00d7 is too large."}}}
    small = {"w": 3000, "h": 2000, "scales": {"4": {"ok": True}, "8": {"ok": False, "reason": "8\u00d7 is too large."}}}
    redux = {"maxScale": 8}
    assert logic("scaleReason", 4, "standard", redux, [big, small, small]) == ""                       # choosable: 2 of 3 fit
    assert logic("scaleReason", 8, "standard", redux, [big, small, small]) == "8\u00d7 is too large for all 3 checked images."
    assert logic("scaleReason", 4, "standard", redux, [big]).startswith("4\u00d7 would make a 16,384")  # one image: its own words
    assert logic("scaleLimitLine", [big, small, small], "standard", redux) == "4\u00d7 would be too large for 1 of 3. 8\u00d7 would be too large for all 3."
    assert logic("scaleLimitLine", [small], "standard", redux) == "8\u00d7 would be too large for this image."
    assert logic("scaleLimitLine", [small], "fast", rules) == ""                                        # Bolt's own limit is said by the cells


def test_result_names_follow_the_services_rule_and_never_overwrite(logic):
    assert logic("resultName", "Sample02_Kitchen_Int_V03.jpg", 2, "standard", "png8", {}) == "Sample02_Kitchen_Int_V03_cu2x.png"
    assert logic("resultName", "Sample02_Kitchen_Int_V03.jpg", 2, "fast", "tiff16", {}) == "Sample02_Kitchen_Int_V03_cu2x_bolt.tif"
    taken = {"sample02_kitchen_int_v03_cu2x.png": True, "sample02_kitchen_int_v03_cu2x_2.png": True}
    assert logic("resultName", "Sample02_Kitchen_Int_V03.jpg", 2, "standard", "png8", taken) == "Sample02_Kitchen_Int_V03_cu2x_3.png"


def test_status_words_are_icon_word_and_one_measure(logic):
    running = {"settings": logic("defaultSettings", None), "run": {"state": "running", "progress": 0.64, "cards": [0], "stages": 1}}
    st = logic("statusOf", running, {"pass": "detail", "pass_index": 2, "passes": 2})
    assert st["status"] == "working" and st["word"] == "GPU 1" and st["measure"] == "adding detail 64\u00a0%"
    # a failure as the service records it (error {text, log_ref, code}, service/runner.py): the deck's
    # short cell word by the code, the Status filter's word first; the sentence is the service's own
    gpu = "The graphics card ran out of memory. Close other programs that use it, then try again."
    failed = {"settings": logic("defaultSettings", None),
              "run": {"state": "failed", "cards": [1], "message": gpu, "error": {"text": gpu, "log_ref": "r1", "code": "gpu_oom"}}}
    st = logic("statusOf", failed, None)
    assert st["status"] == "failed" and st["word"] == "Failed: out of memory" and st["cause"] == "oom"
    assert st["sentence"] == gpu
    # the window never classes a failure by its sentence's words: no code, no class
    nocode = {"settings": logic("defaultSettings", None), "run": {"state": "failed", "cards": [1], "error": {"text": gpu}}}
    st = logic("statusOf", nocode, None)
    assert st["word"] == "Failed" and st["cause"] == "other" and st["sentence"] == gpu
    stopped = {"settings": logic("defaultSettings", None), "run": {"state": "cancelled", "progress": 0.64}}
    assert logic("statusOf", stopped, None)["sentence"] == "Stopped at detail 64 %."
    # held by Pause: the service's own item (state stopped, its message), not editable, no bar
    paused = {"settings": logic("defaultSettings", None), "run": {"state": "stopped", "progress": 0.5, "message": "Paused after pass 1 of 2"}}
    st = logic("statusOf", paused, None)
    assert st["status"] == "paused" and st["word"] == "Paused" and st["measure"] == "after part 1 of 2" and st["editable"] is False


def test_the_commit_names_its_count_and_a_shared_mode(logic):
    assert logic("commitWords", 12, 2, "standard", False) == "Upscale 12 images at 2\u00d7"
    assert logic("commitWords", 4, 2, "fast", False) == "Upscale 4 images in Bolt at 2\u00d7"
    assert logic("commitWords", 3, None, None, True) == "Upscale 3 more images"


# ------------------------------------------------------------------ Session.qml: scope, Undo by ids, the checking hold
FIXTURE = {
    "health": {"engine": {"ready": True, "workers": [{"gpu": 0, "state": "idle"}, {"gpu": 1, "state": "idle"}],
                          "fast": {"available": True, "reason": None, "looks": ["Light", "Default"], "max_factor": 2},
                          "turbo": {"available": False, "reason": "not_proven"}}},
    "inputs": {"items": [{"id": "m%012d" % i, "name": "image-%d.jpg" % i, "width": 3000, "height": 2000,
                          "scales": {"2": {"finish": {"standard": {"minutes": 12}, "fast": {"minutes": 6}}}}} for i in range(4)]},
    "jobs": {"jobs": []},
}


def session(qapp, fixture=None):
    src = ('import QtQuick\nQtObject {\nproperty var svc: Service { fixture: FIX }\nproperty var s: Session { service: svc }\n'
           'Component.onCompleted: s.loadFixture(FIX)\n}').replace("FIX", json.dumps(fixture or FIXTURE))
    engine, obj = make(qapp, src)
    spin(qapp)
    return engine, obj, obj.property("s"), obj.property("svc")


def js(obj, code):
    from PySide6.QtQml import QQmlExpression, QQmlEngine
    expr = QQmlExpression(QQmlEngine.contextForObject(obj), obj, code)
    value = expr.evaluate()
    if isinstance(value, tuple):
        value = None if value[1] else value[0]
    assert not expr.hasError(), expr.error().toString()
    return plain(value)


def plain(value):
    """A QML answer as plain Python (arrays and objects arrive as QJSValue)."""
    if hasattr(value, "toVariant"):
        value = value.toVariant()
    return value


def ids(i):
    return "m%012d" % i


def test_the_panel_edits_only_the_checked_images(qapp):
    engine, root, s, svc = session(qapp)
    js(root, f's.checkOnly(function (im) {{ return im.id === "{ids(0)}" || im.id === "{ids(1)}" }})')
    js(root, "s.setScale(4)")
    scales = js(root, "s.images.map(function (im) { return im.settings.scale })")
    assert scales == [4, 4, 2, 2]
    js(root, f's.clickRow("{ids(2)}", 0)')                 # a plain click: viewed and the only checked
    assert js(root, "s.checkedCount") == 1 and js(root, "s.viewedId") == ids(2)
    js(root, f's.checkOnly(function (im) {{ return im.id === "{ids(0)}" || im.id === "{ids(2)}" }})')
    assert js(root, 's.sharedValue("scale")') is None                  # Mixed: the two checked images differ


def test_three_looks_checked_are_mixed_on_every_slider_and_one_move_makes_all_custom(qapp):
    """Default, Light and Strong checked together: each slider's shared value is computed
    from each image's effective values (its Look's, unless Custom), so all three say Mixed (v2 showed Default's 50 /
    60 / 35, true of one image in three); moving one slider makes all three images Custom with that value, and the
    other two sliders stay Mixed. A record that names only a Look takes that Look's values when it is loaded."""
    fx = json.loads(json.dumps(FIXTURE))
    fx["item_settings"] = {ids(1): {"look": "Light"}, ids(2): {"look": "Strong", "scale": 4}}
    engine, root, s, svc = session(qapp, fx)
    assert js(root, "[s.images[1].settings.creativity, s.images[1].settings.resemblance, s.images[1].settings.restoration]") == [10, 80, 15]
    # two images on one Look share its values whatever the record held
    js(root, f's.checkOnly(function (im) {{ return im.id === "{ids(0)}" || im.id === "{ids(3)}" }})')
    assert js(root, 's.sharedValue("creativity")') == 50
    js(root, f's.checkOnly(function (im) {{ return ["{ids(0)}", "{ids(1)}", "{ids(2)}"].indexOf(im.id) >= 0 }})')
    for key in ("creativity", "resemblance", "restoration"):
        assert js(root, f's.sharedValue("{key}")') is None, key
    js(root, 's.setSlider("creativity", 40)')
    assert js(root, "s.scope.map(function (im) { return im.settings.custom })") == [True, True, True]
    assert js(root, 's.sharedValue("creativity")') == 40
    assert js(root, 's.sharedValue("resemblance")') is None and js(root, 's.sharedValue("restoration")') is None


def test_what_a_mode_moves_is_said_once_with_undo_at_the_scale_line_or_else_in_a_toast(qapp):
    """what a mode moved is said at the scale control with Undo (the session's movedNote,
    which the panel's scale line shows while its depth is the top of the Undo stack), never as a toast while the scale
    line is on screen; with the panel hidden or on its record, the toast says it; a new selection takes the note away.
    (Apply these settings to all ready images copies the viewed image's settings whole, so it moves nothing.)"""
    engine, root, s, svc = session(qapp)
    notes = []
    s.notice.connect(lambda text, action, depth: notes.append((text, action)))
    js(root, f's.checkOnly(function (im) {{ return im.id === "{ids(1)}" }})')
    js(root, "s.setScale(4)")
    js(root, 's.setMode("fast")')
    assert js(root, "s.images[1].settings.mode + '@' + s.images[1].settings.scale") == "fast@2"
    assert js(root, "s.movedNote ? s.movedNote.text : ''") == "Scale set to 2× for Bolt."
    assert js(root, "s.movedNote.depth === s.undoStack.length") is True
    assert [n for n in notes if "Scale set" in n[0]] == []      # the scale line says it, no toast
    js(root, f's.checkOnly(function (im) {{ return im.id === "{ids(0)}" }})')
    assert js(root, "s.movedNote") is None
    js(root, "s.scaleLineShown = false")
    js(root, f's.checkOnly(function (im) {{ return im.id === "{ids(2)}" }})')
    js(root, "s.setScale(4)")
    js(root, 's.setMode("fast")')
    assert ("Scale set to 2× for Bolt.", "Undo") in notes


def test_undo_restores_exactly_the_images_it_changed(qapp):
    """
    door and Ctrl+Z call the same Undo): exactly the two images go back, the third keeps its own settings."""
    engine, root, s, svc = session(qapp)
    js(root, f's.checkOnly(function (im) {{ return im.id === "{ids(0)}" || im.id === "{ids(1)}" }})')
    js(root, 's.setMode("fast")')
    js(root, f's.clickRow("{ids(3)}", 0)')
    js(root, "s.setScale(6)")
    js(root, f's.clickRow("{ids(2)}", 0)')
    js(root, "s.undo()")                                     # undoes the scale of image 3 only
    js(root, "s.undo()")                                     # undoes Bolt on images 0 and 1, whatever is checked now
    modes = js(root, "s.images.map(function (im) { return im.settings.mode + '@' + im.settings.scale })")
    assert modes == ["standard@2", "standard@2", "standard@2", "standard@2"]
    js(root, "s.redo()")
    assert js(root, "s.images.map(function (im) { return im.settings.mode })") == ["fast", "fast", "standard", "standard"]


def test_undo_names_an_image_that_started_meanwhile(qapp):
    engine, root, s, svc = session(qapp)
    notes = []
    s.notice.connect(lambda text, action, depth: notes.append(text))
    js(root, f's.checkOnly(function (im) {{ return im.id === "{ids(0)}" || im.id === "{ids(1)}" }})')
    js(root, 's.setMode("fast")')
    js(root, 's.mergeJob({ id: "j1", created: "2026-11-20T19:00:00", items: [{ id: "i001", media_id: "%s", state: "running", progress: 0.2, '
             'effective: { mode: "fast", scale: 2, preset: "Default", creativity: 50, resemblance: 60, restoration: 35, protect: [], seed: "1", output_format: "png8" } }] })' % ids(0))
    js(root, "s.undo()")
    assert js(root, "s.images.map(function (im) { return im.settings.mode })")[:2] == ["fast", "standard"]
    assert "1 image had already started and stays in Bolt." in notes


def test_a_slider_drag_is_one_undo(qapp):
    engine, root, s, svc = session(qapp)
    js(root, f's.checkOnly(function (im) {{ return im.id === "{ids(0)}" }})')
    for v in (51, 55, 61, 70):
        js(root, f's.setSlider("creativity", {v})')
    assert js(root, "s.undoStack.length") == 1
    js(root, "s.undo()")
    assert js(root, "s.images[0].settings.creativity") == 50 and js(root, "s.images[0].settings.custom") is False


def test_apply_to_all_ready_images_is_one_undo(qapp):
    engine, root, s, svc = session(qapp)
    js(root, f's.checkOnly(function (im) {{ return im.id === "{ids(0)}" }})')
    js(root, "s.setScale(4)")
    js(root, f's.view("{ids(0)}")')
    js(root, "s.applyToAllReady()")
    assert js(root, "s.images.map(function (im) { return im.settings.scale })") == [4, 4, 4, 4]
    js(root, "s.undo()")
    assert js(root, "s.images.map(function (im) { return im.settings.scale })") == [4, 2, 2, 2]


def test_no_request_resolves_to_bolt_while_its_files_are_checked(qapp):
    """During checking Bolt can't be chosen, and images already set to Bolt are held in
    the window: no job is posted for them until the files are checked."""
    fx = json.loads(json.dumps(FIXTURE))
    fx["item_settings"] = {ids(0): {"mode": "fast"}, ids(1): {"mode": "standard"}}
    fx["health"]["engine"]["fast"] = {"available": False, "reason": "checking"}
    engine, root, s, svc = session(qapp, fx)
    js(root, f's.checkOnly(function (im) {{ return im.id === "{ids(2)}" }})')
    js(root, 's.setMode("fast")')
    assert js(root, "s.images[2].settings.mode") == "standard"            # not choosable meanwhile
    js(root, f's.checkOnly(function (im) {{ return im.id === "{ids(0)}" || im.id === "{ids(1)}" }})')
    assert js(root, 's.startGroups("out", true, true)') == 2
    spin(qapp)
    posted = [r for r in js(root, "svc.sent") if r["path"] == "/api/jobs"]
    assert len(posted) == 1 and posted[0]["body"]["media_ids"] == [ids(1)]
    assert "mode" not in posted[0]["body"]["settings"]                     # Redux is the service's default mode
    assert js(root, "s.held.length") == 1 and js(root, "s.images[0].run.held") == "Waiting for Bolt's files"


def test_each_settings_group_is_its_own_job_and_drafts_go_to_drafts(qapp):
    fx = json.loads(json.dumps(FIXTURE))
    fx["item_settings"] = {ids(0): {"mode": "fast"}, ids(1): {"mode": "standard"}, ids(2): {"mode": "standard", "scale": 4}}
    engine, root, s, svc = session(qapp, fx)
    js(root, f's.checkOnly(function (im) {{ return im.id !== "{ids(3)}" }})')
    js(root, 's.startGroups("results", true, true)')
    spin(qapp)
    jobs = [r["body"] for r in js(root, "svc.sent") if r["path"] == "/api/jobs"]
    assert sorted(len(j["media_ids"]) for j in jobs) == [1, 1, 1]
    bolt = [j for j in jobs if j["settings"].get("mode") == "fast"][0]
    assert bolt["output_dir"].endswith("\\Drafts")
    assert all(len(j["client_request_id"]) == 32 for j in jobs)


# ------------------------------------------------------------------ times: the service's estimate, never the window's sum
SIZES = [(3840, 2400), (3840, 2399), (3000, 2000), (4000, 2500)]       # the last is too large for Bolt (the planner says)


class _Stub:
    """The service's runner.estimate on a stub runner: the real planner, finish factors and Bolt refusals, two cards."""
    def __init__(self, sizes):
        from service import engine_options
        self._eo = engine_options
        self.sizes = {"m%012d" % i: s for i, s in enumerate(sizes)}
        self.media = self
        self.settings = self

    def get(self, key=None):
        if key is None:
            return {"ram_cap_gb": 122.2, "gpus": [0, 1]}
        w, h = self.sizes[key]
        return {"width": w, "height": h}

    def fast_info(self):
        return {"available": True, "reason": None, "message": None}

    def turbo_info(self):
        # Turbo is offered, so the estimate has its row too; the service's own answer, file read
        return self._eo.turbo_info(True)

    def finish_info(self, minutes, plan=None):
        return self._eo.finish_info(minutes, False, True, plan=plan, cards={"standard": 2, "fast": 1})

    def estimate(self, body):
        from service.runner import Runner
        return Runner.estimate(self, body)


def _estimate_fixture(sizes, checked, settings):
    from service import engine_options, media
    fin = lambda m, p: engine_options.finish_info(m, False, True, plan=p, cards={"standard": 2, "fast": 1})
    fx = json.loads(json.dumps(FIXTURE))
    fx["inputs"] = {"items": [{"id": "m%012d" % i, "name": "image-%d.jpg" % i, "width": w, "height": h,
                               "scales": media.scales_for(w, h, 122.2, fin)} for i, (w, h) in enumerate(sizes)]}
    # the cap in force, as a recording's /api/settings carries it (the stub runner's and the scales' 122.2): the estimate
    # spreads a batch as far as the memory cap lets images run together
    fx["settings"] = {"available_gpus": [{"index": 0}, {"index": 1}], "ram_cap_gb": 122.2}
    fx["item_settings"] = settings
    fx["scene"] = {"checked": checked}
    return fx


def test_the_recordings_estimate_is_the_services_own(qapp):
    """Service.qml answers /api/estimate from a recording by runner.estimate's rule: for exactly the images asked about,
    one image alone at its `single` time, a batch spread over the two cards, Bolt's refusals listed."""
    stub = _Stub(SIZES)
    fx = _estimate_fixture(SIZES, [ids(i) for i in range(4)], {})
    engine, root, s, svc = session(qapp, fx)
    for chosen in ([0], [0, 1], [0, 1, 2, 3], [3]):
        body = {"media_ids": [ids(i) for i in chosen], "settings": {"scale": 2, "preset": "Default"}}
        want = stub.estimate(json.loads(json.dumps(body)))
        got = js(root, "svc.estimateAnswer(svc.fixture, %s)" % json.dumps(body))
        for mode in ("standard", "fast"):
            assert got["modes"][mode]["minutes"] == want["modes"][mode]["minutes"], (chosen, mode)
            assert [r["media_id"] for r in got["modes"][mode]["refused"]] == [r["media_id"] for r in want["modes"][mode]["refused"]]


def test_mode_rows_and_the_cost_band_are_the_services_time_for_the_checked_images(qapp):
    """
    Redux). Each mode's row is the service's time for exactly these images in that mode, the one Bolt refuses at its
    Redux time; the batch time is the same sum. Never the per-image, one-card minutes added up in the window."""
    stub = _Stub(SIZES)
    settings = {ids(i): {"mode": "fast"} for i in range(3)}
    settings[ids(3)] = {"mode": "standard", "limit": "Runs in Redux", "limitMode": "fast"}
    fx = _estimate_fixture(SIZES, [ids(i) for i in range(4)], settings)
    engine, root, s, svc = session(qapp, fx)
    for _ in range(20):
        spin(qapp)
        if js(root, "s.estimate !== null && s.estimate.modes.fast !== undefined"):
            break
    est = js(root, "s.estimate")
    req = {"scale": 2, "preset": "Default", "protect": ["people", "furniture", "vehicles", "windows"], "seed": "20261102", "output_format": "png8"}
    ask = lambda chosen: stub.estimate({"media_ids": [ids(i) for i in chosen], "settings": dict(req)})["modes"]
    redux_all = ask([0, 1, 2, 3])["standard"]["minutes"]
    bolt = ask([0, 1, 2])["fast"]["minutes"] + ask([3])["standard"]["minutes"]
    assert est["modes"]["standard"]["minutes"] == pytest.approx(redux_all)
    assert est["modes"]["fast"]["minutes"] == pytest.approx(bolt)
    assert est["minutes"] == pytest.approx(bolt)                                     # the batch as set: 3 in Bolt, 1 in Redux
    # v1's fault: one-card minutes added up in the window, about double on two cards
    one_card_sum = sum(js(root, "s.byId['%s'].scales['2'].finish.standard.minutes" % ids(i)) for i in range(4))
    assert est["modes"]["standard"]["minutes"] < 0.75 * one_card_sum


def test_every_geometry_figure_in_the_screens_is_named():
    """Every position, size, gap, margin and padding in ui/qml/screens and the window is a token, a named property, or
    carries its reason ("// px: ..."). v1 left about 52 raw figures; this fails on the first one added unnamed."""
    sys.path.insert(0, str(ROOT / "tools"))
    import screens_literals
    rows = screens_literals.scan()
    assert rows == [], rows[:5]


# ------------------------------------------------------------------ the tray: a labelled proxy
def test_the_tray_says_the_batch_progress_and_steps_aside_where_there_is_no_tray(qapp):
    """Offscreen has no notification area, so this is the tray's in-run proxy: its tooltip words, and that a host with
    no tray (or in a capture or smoke run) reports it unavailable, so the window closes and the service finishes."""
    from host.tray_qt import TrayBridge, tooltip
    assert tooltip(4, 12, "about 1 h 20 min left") == "Artegra Enhancer: 4 of 12 done, about 1 h 20 min left"
    assert tooltip(0, 0, "") == "Artegra Enhancer"
    assert len(tooltip(10 ** 6, 10 ** 6, "x" * 300)) <= 127                      # Windows cuts tooltips at 127
    off = TrayBridge(ROOT / "installer" / "ArtegraEnhancer.ico", enabled=False)
    assert off.available is False and off.show("Artegra Enhancer: 1 of 2 done") is False


# ------------------------------------------------------------------ host switches and services
def test_state_fixtures_and_captures_are_refused_outside_demo_and_smoke(tmp_path):
    from host import app
    for switch in ("--state-fixture", "--capture"):
        with pytest.raises(SystemExit) as stop:
            app.main([switch, str(tmp_path / "x.json")])
        assert stop.value.code == 2


def test_a_fixture_holds_only_what_screens_read(tmp_path):
    from host import state_fixture
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"health": {"engine": {"ready": True}}, "media": {"m1": {"proxy": "a.jpg"}}}), encoding="utf-8")
    data = state_fixture.load(good)
    assert data["media"]["m1"]["proxy"].startswith("file:")
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"health": {}, "network": "anything"}), encoding="utf-8")
    with pytest.raises(state_fixture.FixtureError):
        state_fixture.load(bad)


def test_save_copies_never_enlarges_never_overwrites_and_writes_no_settings_file(tmp_path):
    pytest.importorskip("PIL")
    from PIL import Image
    from host.workspace_qt import save_copy
    src = tmp_path / "master.png"
    Image.new("RGB", (400, 200), (120, 140, 160)).save(src)
    out = tmp_path / "copies"
    out.mkdir()
    a, _ = save_copy(src, out, "master_client", "jpeg", 92, 100)
    b, _ = save_copy(src, out, "master_client", "jpeg", 92, 4000)        # asked larger: kept at its own size
    assert a.name == "master_client.jpg" and b.name == "master_client_2.jpg"
    assert Image.open(a).size == (100, 50) and Image.open(b).size == (400, 200)
    assert sorted(p.suffix for p in out.iterdir()) == [".jpg", ".jpg"]


def test_save_copies_beside_each_result_puts_each_copy_in_its_own_folder(tmp_path, qapp):
    """results from two projects copied beside each result, each copy in a folder named Copies
    in its own result's folder, never in the other project's."""
    pytest.importorskip("PIL")
    import time
    from PIL import Image
    from host.workspace_qt import WorkspaceBridge
    a, b = tmp_path / "Sample01" / "Enhanced", tmp_path / "Sample02" / "Enhanced"
    for f in (a, b):
        f.mkdir(parents=True)
    Image.new("RGB", (64, 32), (90, 90, 90)).save(a / "one_cu2x.png")
    Image.new("RGB", (64, 32), (90, 90, 90)).save(b / "two_cu2x.png")
    bridge = WorkspaceBridge(tmp_path / "state", ROOT, demo=True)
    got = []
    bridge.copiesFinished.connect(got.append)
    bridge.saveCopies({"items": [{"path": str(a / "one_cu2x.png"), "stem": "one_cu2x_client", "folder": str(a / "Copies")},
                                 {"path": str(b / "two_cu2x.png"), "stem": "two_cu2x_client", "folder": str(b / "Copies")}],
                       "format": "jpeg", "quality": 90, "long_edge": 0, "folder": ""})
    deadline = time.monotonic() + 30
    while not got and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.05)
    assert got and not got[0]["failed"], got
    assert [p.name for p in (a / "Copies").iterdir()] == ["one_cu2x_client.jpg"]
    assert [p.name for p in (b / "Copies").iterdir()] == ["two_cu2x_client.jpg"]


def test_presets_are_files_and_studio_presets_are_read_only(tmp_path, qapp):
    from host.workspace_qt import STUDIO_PRESETS, WorkspaceBridge
    bridge = WorkspaceBridge(tmp_path, ROOT, demo=True)
    assert [p["name"] for p in bridge.presets][:3] == [p["name"] for p in STUDIO_PRESETS]
    assert bridge.savePreset("Interior", {"scale": 2}) == "A studio preset has this name. Choose another name."
    assert bridge.savePreset("Hotel lobby", {"scale": 4, "look": "Light", "unknown": 1}) == ""
    saved = json.loads((tmp_path / "presets" / "Hotel lobby.json").read_text(encoding="utf-8"))
    assert saved == {"name": "Hotel lobby", "settings": {"scale": 4, "look": "Light"}}
    assert bridge.deletePreset("Print master") == "Studio presets can't be removed."
    assert bridge.deletePreset("Hotel lobby") == "" and not (tmp_path / "presets" / "Hotel lobby.json").exists()


# ------------------------------------------------------------------ every captured state loads with no QML warning
def _smoke(name, fixture_path, state):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic")
    r = subprocess.run([sys.executable, "-B", "-m", "host.app", "--smoke", "--state", str(state), "--state-fixture", str(fixture_path)],
                       cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    return name, r.returncode, (r.stdout + r.stderr)[-2000:]


def test_every_state_loads_in_the_real_host_with_no_qml_warning(tmp_path):
    sys.path.insert(0, str(ROOT / "tools"))
    import v6_screens
    states = v6_screens.states()
    jobs = []
    for name, (fixture, scenes, note) in states.items():
        f = json.loads(json.dumps(fixture))
        f["media"] = {}
        # what the capture maps onto the media before the host reads the fixture
        f.pop("media_alias", None)
        f.pop("version_results", None)
        sc = f.get("scene", {})
        sc.pop("whatsNewPicture", None)
        f.pop("region_error", None)
        if "setup" in sc:
            sc["setup"].pop("picture", None)
            sc["setup"].pop("beforePicture", None)
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(f), encoding="utf-8")
        jobs.append((name, path, tmp_path / ("state-" + name)))
    with ThreadPoolExecutor(max_workers=2) as pool:          # at most two heavy processes at once
        results = list(pool.map(lambda j: _smoke(*j), jobs))
    failed = [(n, out) for n, code, out in results if code != 0 or '"smoke": true' not in out]
    assert failed == [], failed[:3]
    assert len(results) == len(states) >= 40
