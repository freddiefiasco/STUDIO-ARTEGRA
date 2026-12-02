"""

Two harnesses, neither starts a service, an engine or a graphics-card job:

- the real window, offscreen, as WP5's probe runs it (host.app --demo --state-fixture: the host plays recordings built
  with the real planner and starts no service); each case loads a recording, then types, clicks, presses keys and reads
  Main's state (PROBE below, a variant of tests/test_early_wp5_window.py's that also sends keys and pointer moves);
- Session.qml and logic.js with a scripted service (tests/test_early_fix.py STUB) for the session's own rules;
- plain Python for the host's Save copies, the first window's size and the package.

"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

SEED_MAX = "9223372036854775807"
LOGIC = 'import QtQuick\nimport "logic.js" as L\nQtObject { }'

pytest.importorskip("PySide6")

from tests.test_early_fix import V as SV, answer, fx, mid, qapp, spin, stub_session  # noqa: E402,F401
from tests.test_early_wp3_session import js, make  # noqa: E402


# ====================================================================================== the window probe
PROBE = r'''
import json, os, sys, time
from pathlib import Path
ROOT = Path(sys.argv[1]); CASES = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")); STATE = Path(sys.argv[3])
FIRST = sys.argv[4]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtQml, QtWidgets
from PySide6.QtCore import QEvent, QMetaObject, QPoint, QPointF, QTimer, Qt
from PySide6.QtGui import QGuiApplication, QKeyEvent
from PySide6.QtQml import QQmlExpression
from PySide6.QtTest import QTest
from host import app as host
engines, results = [], {}

class CapturedEngine(QtQml.QQmlApplicationEngine):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        engines.append(self)

def win():
    return engines[0].rootObjects()[0]

def js(code):
    w = win()
    expr = QQmlExpression(QtQml.QQmlEngine.contextForObject(w), w, code)
    v = expr.evaluate()
    if isinstance(v, tuple):
        v = None if v[1] else v[0]
    if hasattr(v, "toVariant"):
        v = v.toVariant()
    if expr.hasError():
        raise RuntimeError(code[:90] + ": " + expr.error().toString())
    return v

def items_under(root):
    stack = list(root.childItems()) if root is not None else []
    while stack:
        it = stack.pop(0)
        yield it
        stack.extend(it.childItems())

def named(name, visible=True):
    """An item by its objectName, or by one property ("label=Long edge")."""
    key, _, want = name.partition("=") if "=" in name else ("", "", name)
    for it in items_under(win().contentItem()):
        if not (it.isVisible() or not visible):
            continue
        if (it.property(key) == want) if key else it.objectName() == want:
            return it
    raise RuntimeError("no item named " + name)

def editor(it):
    """A field's TextInput (AeField's input), found among its children."""
    for c in items_under(it):
        if c.metaObject().className().startswith("QQuickTextInput"):
            return c
    raise RuntimeError("no text input under " + it.objectName())

def type_text(text):
    for ch in text:
        for kind in (QEvent.KeyPress, QEvent.KeyRelease):
            QGuiApplication.sendEvent(win(), QKeyEvent(kind, ord(ch.upper()), Qt.NoModifier, ch))

KEYS = {k: getattr(Qt, "Key_" + k) for k in ("Return", "Enter", "Tab", "Space", "Menu", "F10", "F11", "F6", "Left", "Right", "Up",
                                              "Down", "PageDown", "PageUp", "Escape", "Home", "End", "A", "L", "Z", "Delete")}
MODS = {"ctrl": Qt.ControlModifier, "shift": Qt.ShiftModifier, "alt": Qt.AltModifier}

def mods(names):
    m = Qt.NoModifier
    for n in names or []:
        m |= MODS[n]
    return m

def centre(it):
    p = it.mapToScene(QPointF(it.width() / 2, it.height() / 2))
    return QPoint(int(p.x()), int(p.y()))

def step(s, got):
    if "js" in s:
        js(s["js"])
    elif "focus" in s:
        it = named(s["focus"])
        (editor(it) if s.get("input") else it).forceActiveFocus()
    elif "select_all" in s:
        QMetaObject.invokeMethod(editor(named(s["select_all"])), "selectAll")
    elif "type" in s:
        type_text(s["type"])
    elif "keyevent" in s:
        kind = QEvent.KeyPress if s["keyevent"] == "press" else QEvent.KeyRelease
        k = KEYS[s["key"]]
        text = " " if k == Qt.Key_Space else ("\r" if k == Qt.Key_Return else "")
        QGuiApplication.sendEvent(win(), QKeyEvent(kind, k, mods(s.get("mods")), text, bool(s.get("repeat")), 1))
    elif "key" in s:
        QTest.keyClick(win(), KEYS[s["key"]], mods(s.get("mods")))
    elif "click" in s:
        QTest.mouseClick(win(), Qt.LeftButton, mods(s.get("mods")), centre(named(s["click"])))
    elif "hover" in s:
        QTest.mouseMove(win(), centre(named(s["hover"])))
    elif "eval" in s:
        for k, e in s["eval"].items():
            try:
                got[k] = json.loads(js("JSON.stringify(" + e + ")"))
            except Exception as exc:
                got[k] = {"__probe_error": str(exc)}
    elif "scene_y" in s:
        for k, name in s["scene_y"].items():
            got[k] = named(name, visible=False).mapToScene(QPointF(0, 0)).y()
    elif "files" in s:                         # what is in a folder on disk now (the copies the host wrote)
        for k, p in s["files"].items():
            got[k] = sorted(os.listdir(p)) if os.path.isdir(p) else []
    elif "prop" in s:
        for k, (name, prop) in s["prop"].items():
            try:
                v = named(name, visible=False).property(prop)
                got[k] = v.toVariant() if hasattr(v, "toVariant") else v
            except Exception as exc:
                got[k] = {"__probe_error": str(exc)}

RESET = ("[upscaleDialog, copiesDialog, prefsDialog, savePresetDialog, managePresets, confirm].forEach(function (d) { d.open = false }); "
         "menus.close(); workspace.panelsHidden = false; workspace.canvas.chooseView('single'); workspace.canvas.zoom = 0; "
         "workspace.canvas.cx = 0.5; workspace.canvas.cy = 0.5; workspace.canvas.beforeOn = false; workspace.canvas.spaceBefore = false; "
         "workspace.tableShown = true; workspace.fileTable.filter = 'All'; workspace.fileTable.sortKey = 'added'; "
         "workspace.panel.view = 'list'; workspace.panel.foldOpen = false")

def steps():
    yield 0.8
    win().requestActivate()
    for case in CASES:
        got = {}
        try:
            js(RESET)
        except Exception as exc:
            got["__reset"] = str(exc)
        yield 0.1
        if case.get("fixture") is not None:
            js("session.images = []; session.batchIds = []; session.batchStarted = 0; session.lastSummary = null; "
               "session.lostEngine = false; session.restartAttempt = 0; session.restoredCount = 0; session.undoStack = []; session.redoStack = []")
            yield 0.1
            js("service.fixture =JSON.parse(" + json.dumps(json.dumps(case["fixture"])) + "); session.loadFixture(service.fixture)")
            t0 = time.monotonic()
            while time.monotonic() - t0 < 4 and not js("session.readyChecked.length === 0 || (session.estimate !== null && session.estimate.known)"):
                yield 0.1
        win().requestActivate()
        for s in case.get("steps", []):
            if "sleep" in s:
                yield s["sleep"]
                continue
            if "wait" in s:                    # until a condition in the window holds (at most its timeout)
                t0 = time.monotonic()
                while time.monotonic() - t0 < s.get("timeout", 8) and not js(s["wait"]):
                    yield 0.1
                continue
            try:
                step(s, got)
            except Exception as exc:
                got.setdefault("__errors", []).append(str(exc)[:300])
            yield 0.06
        results[case["name"]] = got

class App(QtWidgets.QApplication):
    def exec(self):
        gen = steps()
        def tick():
            try:
                QTimer.singleShot(int(next(gen) * 1000), tick)
            except StopIteration:
                print("CASES " + json.dumps(results), flush=True)
                js("window.closingAccepted = true")
                QtWidgets.QApplication.instance().exit(0)
            except Exception as exc:
                import traceback; traceback.print_exc()
                print("CASES " + json.dumps(results), flush=True)
                QtWidgets.QApplication.instance().exit(3)
        QTimer.singleShot(300, tick)
        return super().exec()

QtQml.QQmlApplicationEngine = CapturedEngine
QtWidgets.QApplication = App
raise SystemExit(host.main(["--demo", "--state", str(STATE), "--state-fixture", FIRST,
                            "--update-fixture", str(ROOT / "tests" / "fixtures" / "github-releases" / "with-beta-2.json")]))
'''


def _builders():
    import early_wp3_screens as E
    import early_wp5_screens as W
    return E, W, W.V


def _done(V, i, scale=2, job="jd1", created="2026-11-27T21:59:00", look="Default", mode="standard", out_size=None,
          project="Sample02 Gallery"):
    n, w, h = V.IMAGES[i]
    it = V.item(i, n, w, h, "done", scale=scale, look=look, mode=mode,
                output=V.DRIVE + "Projects\\" + project + "\\Enhanced\\" + V.out_name(n, scale, mode),
                started="2026-11-27T22:00:00", finished="2026-11-27T22:20:00")
    if out_size:
        it["plan"]["output_size"] = list(out_size)
    return V.job(job, created, [it], state="done")


def _cases(tmp=None):
    """name -> {fixture, steps}: each is one walk in the window. tmp: a folder for walks that write real files."""
    E, W, V = _builders()
    mid = V.mid
    cases = {}

    def ready(idx, viewed=None, checked=None, machine="128gb"):
        f = E.machine_base(machine, [(i, *V.IMAGES[i]) for i in idx])
        f["scene"] = {"viewed": mid(viewed if viewed is not None else idx[0]),
                      "checked": [mid(i) for i in (checked if checked is not None else idx)]}
        return f

    f = ready([4, 5])
    one, two = mid(4), mid(5)
    cases["fields"] = {"fixture": f, "steps": [
        {"js": "workspace.panel.view = 'settings'; workspace.panel.foldOpen = true"}, {"sleep": 0.4},
        {"focus": "panel_description", "input": True}, {"type": "oak, brass"},
        # a refresh of the images (mergeJob replaces them every few seconds) while the person types
        {"js": "session.images = session.images.map(function (im) { return Object.assign({}, im) })"}, {"sleep": 0.2},
        {"prop": {"typed_after_refresh": ["panel_description", "text"]}},
        {"eval": {"prompt_while_typing": f"session.byId['{one}'].settings.prompt"}},
        # the focus leaves the field (a click on the picture): the typed words are taken for both checked images
        {"focus": "canvas"}, {"sleep": 0.2},
        {"eval": {"prompts": f"[session.byId['{one}'].settings.prompt, session.byId['{two}'].settings.prompt]"}},
        # Variation: more digits than the service takes, then Ctrl+Enter with the caret still in the field
        {"focus": "panel_variation", "input": True}, {"select_all": "panel_variation"}, {"type": "98765432109876543210123"},
        {"prop": {"variation_shown": ["panel_variation", "text"]}},
        {"key": "Return", "mods": ["ctrl"]}, {"sleep": 0.3},
        {"eval": {"seeds": f"[session.byId['{one}'].settings.seed, session.byId['{two}'].settings.seed]",
                  "upscale_open": "upscaleDialog.open"}},
        {"js": "upscaleDialog.open = false"}, {"sleep": 0.2},
        # typing for the two checked images, then the checks change before the focus leaves: the words go to the two
        {"js": "workspace.panel.view = 'settings'; workspace.panel.foldOpen = true"}, {"sleep": 0.3},
        {"focus": "panel_description", "input": True}, {"select_all": "panel_description"}, {"type": "walnut"},
        {"js": f"session.checkOnly(function (im) {{ return im.id === '{two}' }})"}, {"sleep": 0.1},
        {"focus": "canvas"}, {"sleep": 0.2},
        {"eval": {"prompts_after_checks": f"[session.byId['{one}'].settings.prompt, session.byId['{two}'].settings.prompt]"}},
    ]}
    f = ready([4], checked=[4])
    f["jobs"] = {"jobs": [_done(V, 4)]}
    cases["copies_fields"] = {"fixture": f, "steps": [
        {"js": f"session.checkOnly(function (im) {{ return im.id === '{one}' }}); window.openCopies()"}, {"sleep": 0.5},
        {"focus": "label=Long edge", "input": True}, {"type": "3000"},
        {"focus": "a11yName=Add to each name", "input": True}, {"select_all": "a11yName=Add to each name"}, {"type": "_forclient"},
        {"eval": {"long_edge_after_tab": "copiesDialog.longEdge"}},
        # Save copies takes the field still being typed in (no focus move); the host is asked for copies of a result
        # file that does not exist, so it saves none and says why
        {"js": "window.saveCopies(copiesDialog)"},
        {"eval": {"suffix_after_save_path": "copiesDialog.suffix", "example": "copiesDialog.example"}},
        {"js": "copiesDialog.open = false"},
    ]}
    f = ready([4, 10], checked=[4])
    f["jobs"] = {"jobs": [_done(V, 4, 2, "jd1", "2026-11-27T21:00:00"), _done(V, 4, 4, "jd2", "2026-11-27T22:00:00"),
                          _done(V, 10, 2, "jd3", "2026-11-27T22:30:00", project="Sample04 Street")]}
    a, b = mid(4), mid(10)
    older_row = ("(function () { var im = session.byId['%s']; var e = { kind: 'version', id: im.id, im: im, version: im.versions[0] }; "
                 "window.rowItems(e).filter(function (x) { return x.text === 'Save copies…' })[0].act(); "
                 "return copiesDialog.results.map(function (r) { return r.v.jobId }) })()") % a
    cases["copies_rows"] = {"fixture": f, "steps": [
        {"eval": {"versions": f"session.byId['{a}'].versions.map(function (v) {{ return v.jobId }})"}},
        {"eval": {"row_copies": older_row}}, {"sleep": 0.3},
        {"eval": {"first_folder": "copiesDialog.folder"}},
        {"js": "copiesDialog.open = false"}, {"sleep": 0.2},
        {"js": f"session.checkOnly(function (im) {{ return im.id === '{b}' }}); window.openCopies()"}, {"sleep": 0.3},
        {"eval": {"second_folder": "copiesDialog.folder", "second_versions": "copiesDialog.results.map(function (r) { return r.v.jobId })"}},
        {"js": "copiesDialog.open = false"},
    ]}
    # ---------------------------------------------------------------- C2-1, C2-2: Save copies pressed, and its end said
    # the results are real files in tmp, so the real host makes real copies: the older version's row, its Save copies
    # button pressed, then a second request with one result whose file is gone. What is read: the files the host wrote,
    # the toast and the Activity entry Main makes of the host's answer (onCopiesFinished, from the worker thread)
    if tmp is not None:
        from PIL import Image
        enh, other = tmp / "Sample02 Gallery" / "Enhanced", tmp / "Sample04 Street" / "Enhanced"
        enh.mkdir(parents=True)
        jobs = [_done(V, 4, 2, "jd1", "2026-11-27T21:00:00"), _done(V, 4, 4, "jd2", "2026-11-27T22:00:00"),
                _done(V, 10, 2, "jd3", "2026-11-27T22:30:00", project="Sample04 Street")]
        for j, folder in zip(jobs, (enh, enh, other)):
            it = j["items"][0]
            it["output"] = str(folder / it["output"].rsplit("\\", 1)[-1])
        for j in jobs[:2]:                           # jd3's result file is gone (moved or deleted since)
            Image.new("RGB", (60, 40), (120, 110, 100)).save(j["items"][0]["output"])
        f = ready([4, 10], checked=[4])
        f["jobs"] = {"jobs": jobs}
        ended = "window.copiesInFlight === 0 && !workspaceBridge.copying"
        last = "(function () { var e = session.activity[session.activity.length - 1]; return { kind: e.kind, text: e.text } })()"
        row_open = ("(function () { var im = session.byId['%s']; var e = { kind: 'version', id: im.id, im: im, version: im.versions[0] }; "
                    "window.rowItems(e).filter(function (x) { return x.text === 'Save copies…' })[0].act(); "
                    "return copiesDialog.results.map(function (r) { return r.v.jobId }) })()") % a
        jobs_of = "copiesDialog.results.map(function (r) { return r.v.jobId })"
        cases["copies_press"] = {"fixture": f, "steps": [
            # the dialog's choices as it first opens (the earlier walks typed their own name ending)
            {"js": "copiesDialog.suffix = '_client'; copiesDialog.format = 'jpeg'; copiesDialog.longEdge = 0; copiesDialog.folderChosen = false"},
            {"eval": {"versions":f"session.byId['{a}'].versions.map(function (v) {{ return v.jobId }})"}},
            {"eval": {"row_open": row_open}}, {"sleep": 0.4},
            {"click": "text=Save copies"}, {"sleep": 0.1},
            {"eval": {"open_after_press": "copiesDialog.open"}},
            {"wait": ended}, {"sleep": 0.1},
            {"files": {"copies_first": str(enh / "Copies")}},
            {"eval": {"toast_first": "toastItem.text", "activity_first": last}},
            # a later opening that is not from a row never takes an earlier row's version: closed directly (as the
            # scene reset and Esc paths do), then opened as the capture's scene opens it
            {"eval": {"row_again": row_open}}, {"sleep": 0.3},
            {"js": "copiesDialog.open = false"}, {"sleep": 0.2},
            {"js": "window.sceneRequest = JSON.stringify({ dialog: 'copies' })"}, {"sleep": 0.4},
            {"eval": {"scene_versions": jobs_of}},
            {"js": "copiesDialog.open = false"}, {"sleep": 0.2},
            # the second request: the image's latest version, and a result whose file is gone
            {"js": f"session.checkOnly(function (im) {{ return im.id === '{a}' || im.id === '{b}' }}); window.openCopies()"}, {"sleep": 0.4},
            {"eval": {"second_versions": jobs_of, "second_beside": "copiesDialog.beside"}},
            {"click": "text=Save copies"}, {"sleep": 0.1},
            {"wait": ended}, {"sleep": 0.1},
            {"files": {"copies_second": str(enh / "Copies")}},
            {"eval": {"toast_second": "toastItem.text", "activity_second": last}},
            {"js": "copiesDialog.open = false"},
        ]}
    f = ready([4, 5], checked=[4])
    f["item_settings"] = {mid(4): {"mode": "standard", "scale": 4, "look": "Default", "seed": "123", "prompt": "oak"}}
    apply_named = ("(function (name) { var it = window.presetItems().filter(function (x) { return x.text === name })[0]; it.act(); "
                   "return true })")
    cases["presets"] = {"fixture": f, "steps": [
        {"js": f"session.view('{a}'); session.checkOnly(function (im) {{ return im.id === '{a}' }})"},
        {"eval": {"applied": apply_named + "('Interior')"}},
        {"eval": {"after_studio": f"[session.byId['{a}'].settings.seed, session.byId['{a}'].settings.prompt, session.byId['{a}'].settings.scale, "
                                  f"session.byId['{a}'].settings.outputFormat]"}},
        {"js": "session.setProtectOn(false)"}, {"sleep": 0.1},
        {"eval": {"save_words": "window.presetWords(savePresetDialog.st)"}},
        {"js": "window.savePresetAs('Round two off')"}, {"sleep": 0.2},
        {"eval": {"saved": "workspaceBridge.presets.filter(function (p) { return p.name === 'Round two off' }).map(function (p) { return p.settings.protectOn })"}},
        {"js": f"session.checkOnly(function (im) {{ return im.id === '{mid(5)}' }})"},
        {"eval": {"applied_off": apply_named + "('Round two off')"}},
        {"eval": {"other_protect": f"session.byId['{mid(5)}'].settings.protectOn"}},
        {"js": "workspaceBridge.deletePreset('Round two off')"},
    ]}
    f = ready([4, 5], checked=[])
    f["jobs"] = {"jobs": [_done(V, 4, 4, "jd1", "2026-11-27T21:00:00", look="Strong")]}
    cases["preset_of_done"] = {"fixture": f, "steps": [
        {"js": f"session.view('{a}')"}, {"sleep": 0.1},
        {"eval": {"done_settings": "[savePresetDialog.st.scale, savePresetDialog.st.look, session.viewed.settings.scale]"}},
        # an image chosen in Bolt that runs in Redux for its size: its preset keeps Bolt
        {"js": f"var im = Object.assign({{}}, session.byId['{mid(5)}']); im.limitMode = 'fast'; im.limit = 'Runs in Redux'; "
               f"im.settings = Object.assign({{}}, im.settings, {{ mode: 'standard' }}); "
               f"session.images = session.images.map(function (x) {{ return x.id === im.id ? im : x }}); session.view(im.id)"},
        {"eval": {"limited_mode": "savePresetDialog.st.mode"}},
    ]}
    f = ready([5, 4], checked=[5, 4])
    f["item_settings"] = {mid(5): {"mode": "fast", "scale": 2, "look": "Light"}}
    cases["mixed_modes"] = {"fixture": f, "steps": [
        {"js": "workspace.panel.view = 'settings'"}, {"sleep": 0.3},
        {"eval": {"modes": f"[session.byId['{mid(5)}'].settings.mode, session.byId['{a}'].settings.mode, session.images[0].id === '{mid(5)}']",
                  "bolt_top": "session.rulesFast.maxScale"}},
        {"prop": {"cells": ["panel_scale", "cells"]}},
        {"js": "session.setScale(4)"}, {"sleep": 0.1},
        {"eval": {"scales": f"[session.byId['{mid(5)}'].settings.scale, session.byId['{a}'].settings.scale]",
                  "moved": "session.movedNote ? session.movedNote.text : ''"}},
        # a slider moved for both: the Redux image takes it, the Bolt image keeps its Light
        {"js": "session.setSlider('creativity', 70)"}, {"sleep": 0.1},
        {"eval": {"after_slider": f"[session.byId['{mid(5)}'].settings.look, session.byId['{mid(5)}'].settings.custom, "
                                  f"session.byId['{a}'].settings.custom, session.byId['{a}'].settings.creativity]"}},
    ]}
    f = ready([4, 5, 6, 7], checked=[])
    f["jobs"] = {"jobs": [_done(V, 4, 2, "jd1", "2026-11-27T21:00:00"), _done(V, 4, 4, "jd2", "2026-11-27T22:00:00")]}
    cases["table_order"] = {"fixture": f, "steps": [
        {"js": "workspace.fileTable.sortKey = 'image'; workspace.fileTable.ascending = true; session.checkAll(false)"}, {"sleep": 0.2},
        {"eval": {"shown": "workspace.fileTable.entries.filter(function (e) { return e.kind === 'image' }).map(function (e) { return e.im.name })"}},
        {"js": "var ft = workspace.fileTable, k = ft.entries.map(function (e) { return e.kind }); "
               "var rows = []; k.forEach(function (x, i) { if (x === 'image') rows.push(i) }); "
               "ft.table.rowClicked(rows[1], 0); ft.table.rowClicked(rows[3], Qt.ShiftModifier)"}, {"sleep": 0.1},
        {"eval": {"range": "session.checkedImages.map(function (im) { return im.name }).sort()"}},
        {"js": "session.checkAll(true)"}, {"sleep": 0.2},
        {"prop": {"header_chosen": ["accessibleName=Check all", "chosen"], "header_mixed": ["accessibleName=Check all", "mixed"]}},
        {"js": "workspace.fileTable.filter = 'Done'"}, {"sleep": 0.2},
        {"js": "session.checkAll(false); workspace.fileTable.table.checkAll(true)"}, {"sleep": 0.1},
        {"eval": {"filtered_check": "session.checkedImages.map(function (im) { return im.id })"}},
    ]}
    f = ready([4], checked=[])
    f["jobs"] = {"jobs": [_done(V, 4, 2, "jd1", "2026-11-27T21:00:00", look="Strong"), _done(V, 4, 4, "jd2", "2026-11-27T22:00:00")]}
    cases["record_again"] = {"fixture": f, "steps": [
        {"js": f"session.view('{a}'); workspace.canvas.chooseView('compare')"}, {"sleep": 0.3},
        {"js": "workspace.canvas.activePane = 1"}, {"sleep": 0.1},
        {"eval": {"record": "workspace.panel.recordVersionWords()"}},
        {"js": "workspace.panel.recordAct('Upscale again…')"}, {"sleep": 0.1},
        {"eval": {"again": f"[session.byId['{a}'].settings.scale, session.byId['{a}'].settings.look]"}},
        {"js": "workspace.canvas.chooseView('single')"},
    ]}
    f = ready([4, 5])
    in_region = "(function (r) { for (var p = window.activeFocusItem; p; p = p.parent) if (p === r) return true; return false })"
    cases["hidden_focus"] = {"fixture": f, "steps": [
        {"js": "workspace.panel.view = 'settings'"}, {"sleep": 0.3},
        {"focus": "panel_slider_creativity"}, {"sleep": 0.1},
        {"eval": {"slider_focused": in_region + "(workspace.panel)", "creativity": f"session.byId['{a}'].settings.creativity"}},
        {"js": "workspace.panelsHidden = true"}, {"sleep": 0.2},       # what F11 does
        {"eval": {"panel_after_f11": in_region + "(workspace.panel)"}},
        {"key": "Right"}, {"key": "Right"}, {"sleep": 0.1},
        {"eval": {"creativity_after_keys": f"session.byId['{a}'].settings.creativity"}},
        {"js": "workspace.panelsHidden = false"}, {"sleep": 0.2},
        {"js": "workspace.fileTable.table.view.itemAtIndex(0).forceActiveFocus()"}, {"sleep": 0.1},
        {"eval": {"row_focused": in_region + "(workspace.fileTable)"}},
        {"js": "window.toggleTable()"}, {"sleep": 0.2},
        {"eval": {"table_after_collapse": in_region + "(workspace.fileTable)"}},
        {"key": "Space"}, {"sleep": 0.1},
        {"eval": {"checks_after_space": "session.checkedImages.length"}},
        {"eval": {"f6_hits_hidden": "(function () { workspace.canvas.forceActiveFocus(); var hit = false; for (var i = 0; i < 6; ++i) { "
                                    "window.cycleRegion(1); if (" + in_region + "(workspace.fileTable)) hit = true } return hit })()"}},
        {"js": "window.toggleTable()"}, {"sleep": 0.1},
    ]}
    f = ready([4, 5], checked=[4])
    f["jobs"] = {"jobs": [_done(V, 4, 2, "jd1", "2026-11-27T21:00:00")]}
    sp = lambda kind, rep=False: {"keyevent": kind, "key": "Space", "repeat": rep}
    cases["space_hold"] = {"fixture": f, "steps": [
        {"js": f"session.view('{a}'); workspace.fileTable.table.view.itemAtIndex(1).forceActiveFocus(); Ae.notePointer()"},
        {"hover": "canvas"}, {"sleep": 0.2},
        {"eval": {"checked_before": "session.checkedImages.map(function (im) { return im.id })"}},
        sp("press"), sp("release", True), sp("press", True), sp("release", True), sp("press", True), sp("release", True), sp("press", True),
        {"eval": {"before_while_held": "workspace.canvas.spaceBefore", "checked_while_held": "session.checkedImages.map(function (im) { return im.id })"}},
        sp("release"), {"sleep": 0.1},
        {"eval": {"before_after_release": "workspace.canvas.spaceBefore"}},
        # by keyboard, with the focus on a row: one flip per press, however long it is held
        {"js": "workspace.fileTable.table.view.itemAtIndex(1).forceActiveFocus(); Ae.noteKeyboard()"},
        sp("press"), sp("release", True), sp("press", True), sp("release", True), sp("press", True), sp("release", True), sp("press", True), sp("release"),
        {"eval": {"checked_after_kb_hold": "session.checkedImages.map(function (im) { return im.id })"}},
        # held on the picture, then the focus moves before the release: Before does not stay
        {"js": "workspace.canvas.forceActiveFocus()"}, sp("press"), {"sleep": 0.05},
        {"js": "workspace.fileTable.table.view.itemAtIndex(0).forceActiveFocus()"}, {"sleep": 0.1},
        {"eval": {"before_after_focus_moved": "workspace.canvas.spaceBefore"}},
    ]}
    f = ready([4])
    ret = lambda kind, rep=False: {"keyevent": kind, "key": "Return", "repeat": rep}
    cases["upscale_enter"] = {"fixture": f, "steps": [
        {"js": "window.openUpscale(null)"}, {"sleep": 0.4},
        {"focus": "text=Cancel"}, {"js": "Ae.noteKeyboard()"},
        ret("press"), ret("release", True), ret("press", True), ret("release", True), ret("press", True), {"sleep": 0.1},
        {"eval": {"started_while_held": "session.batchStarted > 0", "open_while_held": "upscaleDialog.open"}},
        ret("release"), {"sleep": 0.2},
        {"eval": {"started_after_cancel": "session.batchStarted > 0", "open_after_cancel": "upscaleDialog.open"}},
        # Ctrl+Enter opened it and Enter is still held once Ctrl is let go: its repeats reach the dialog, Start focused
        {"js": "window.openUpscale(null)"}, {"sleep": 0.4},
        {"eval": {"start_focused": "window.activeFocusItem && window.activeFocusItem.text === 'Start'"}},
        ret("press", True), ret("release", True), ret("press", True), {"sleep": 0.1},
        {"eval": {"started_by_repeats": "session.batchStarted > 0", "open_after_repeats": "upscaleDialog.open"}},
        ret("release"), {"sleep": 0.1},
        {"js": "upscaleDialog.open = false"},
    ]}
    f = ready([4, 5])
    cases["row_menu_key"] = {"fixture": f, "steps": [
        {"js": "workspace.fileTable.table.view.itemAtIndex(0).forceActiveFocus()"}, {"sleep": 0.1},
        {"key": "Menu"}, {"sleep": 0.3},
        {"eval": {"menu_key": "menus.open ? menus.items.filter(function (x) { return !x.separator && !x.heading }).map(function (x) { return x.text }) : []"}},
        {"key": "Escape"}, {"sleep": 0.3}, {"js": "menus.close()"}, {"sleep": 0.2},
        {"js": "workspace.fileTable.table.view.itemAtIndex(0).forceActiveFocus()"}, {"sleep": 0.1},
        {"key": "F10", "mods": ["shift"]}, {"sleep": 0.3},
        {"eval": {"shift_f10": "menus.open"}},
        {"js": "menus.close()"}, {"sleep": 0.2},
    ]}
    f = ready([4])
    has = "workspaceBridge.presets.some(function (p) { return p.name === 'Round two undo' })"
    cases["preset_undo"] = {"fixture": f, "steps": [
        {"js": f"session.view('{a}'); window.savePresetAs('Round two undo')"}, {"sleep": 0.2},
        {"eval": {"saved": has}},
        {"js": "window.removePreset(workspaceBridge.presets.filter(function (p) { return p.name === 'Round two undo' })[0])"}, {"sleep": 0.2},
        {"eval": {"removed": has}},
        {"js": "toastItem.shown = false; session.undo()"}, {"sleep": 0.2},       # Edit > Undo, after the toast has gone
        {"eval": {"back": has}},
        {"js": "workspaceBridge.deletePreset('Round two undo')"},
    ]}
    # twenty images: more than the Upscale dialog's queue shows
    f = E.machine_base("128gb", [(i, "Sample02_Batch_%02d.jpg" % i, 3000, 2000) for i in range(20)])
    f["scene"] = {"viewed": mid(0), "checked": [mid(i) for i in range(20)]}
    cases["scroll_keys"] = {"fixture": f, "steps": [
        {"js": "window.openPrefsPage('Shortcuts')"}, {"sleep": 0.5},
        {"key": "PageDown"}, {"sleep": 0.2},
        {"prop": {"prefs_scrolled": ["prefsPage", "contentY"]}},
        {"js": "prefsDialog.open = false"}, {"sleep": 0.3},
        {"js": "window.openUpscale(null)"}, {"sleep": 0.5},
        {"prop": {"queue_room": ["upscaleQueue", "contentHeight"], "queue_h": ["upscaleQueue", "height"]}},
        {"scene_y": {"queue_top0": "upscaleQueue"}},
        {"key": "PageDown"}, {"sleep": 0.2},
        {"prop": {"queue_scrolled": ["upscaleQueue", "contentY"]}},
        {"scene_y": {"queue_top1": "upscaleQueue"}},
        {"js": "upscaleDialog.open = false"}, {"sleep": 0.2},
    ]}
    # 078eb110 the window would close here)
    cases["zz_copies_close"] = {"fixture": None, "steps": [
        {"js": "window.copiesInFlight = 1; window.close()"}, {"sleep": 0.3},
        {"eval": {"asked": "confirm.open", "title": "confirm.title", "actions": "confirm.actions.map(function (a) { return a.text })"}},
        {"js": "confirm.open = false; window.copiesInFlight = 0"},
    ]}
    return cases


class _KeepV6Screens:
    """Puts back what the WP3 and WP5 builders patch in tools/v6_screens (as tests/test_early_fix_window.py does)."""
    NAMES = ("health", "media_record", "item", "states")

    def __enter__(self):
        import v6_screens as V
        self.V, self.saved = V, {k: getattr(V, k) for k in self.NAMES}
        return V

    def __exit__(self, *exc):
        for k, v in self.saved.items():
            setattr(self.V, k, v)
        return False


@pytest.fixture(scope="module")
def walks(tmp_path_factory):
    pytest.importorskip("PySide6")
    import early_wp5_screens as W
    tmp = tmp_path_factory.mktemp("hunt2probe")
    with _KeepV6Screens():
        cases = _cases(tmp / "files")
        first = tmp / "first.json"
        W.fixture_file("X-early-import-nofigure", first)
    (tmp / "cases.json").write_text(json.dumps([dict(c, name=k) for k, c in cases.items()]), encoding="utf-8")
    script = tmp / "probe.py"
    script.write_text(PROBE, encoding="utf-8")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic", PYTHONIOENCODING="utf-8")
    done = subprocess.run([sys.executable, "-B", str(script), str(ROOT), str(tmp / "cases.json"), str(tmp / "state"), str(first)],
                          cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=220)
    line = [x for x in done.stdout.splitlines() if x.startswith("CASES ")]
    assert line and done.returncode == 0, (done.stdout + done.stderr)[-4000:]
    got = json.loads(line[0][6:])
    got["_files"] = tmp / "files"
    return got


def ok(got, *keys):
    """The values a walk read; a step that raised is a failure of the walk, said with its error."""
    assert not got.get("__errors"), got.get("__errors")
    for k in keys:
        v = got.get(k)
        assert not (isinstance(v, dict) and "__probe_error" in v), (k, v)
    return got


def test_a_typed_description_survives_a_refresh_and_is_taken_when_the_focus_leaves(walks):
    got = ok(walks["fields"], "typed_after_refresh", "prompt_while_typing", "prompts")
    assert got["typed_after_refresh"] == "oak, brass"
    assert got["prompt_while_typing"] == ""          # nothing taken while it is typed ...
    assert got["prompts"] == ["oak, brass", "oak, brass"]   # ... and taken for both checked images when the focus leaves


def test_variation_holds_19_digits_and_ctrl_enter_takes_it_before_the_upscale_dialog(walks):
    got = ok(walks["fields"], "variation_shown", "seeds", "upscale_open")
    assert got["variation_shown"] == "9876543210987654321"
    # 19 digits above 2^63 - 1 are the largest seed the service takes, never a seed it refuses at Start
    assert got["seeds"] == [SEED_MAX, SEED_MAX]
    assert got["upscale_open"] is True


def test_typed_words_go_to_the_images_checked_when_the_typing_began(walks):
    got = ok(walks["fields"], "prompts_after_checks")
    assert got["prompts_after_checks"] == ["walnut", "walnut"]


def test_save_copies_takes_a_typed_long_edge_and_name_without_enter(walks):
    got = ok(walks["copies_fields"], "long_edge_after_tab", "suffix_after_save_path", "example")
    assert got["long_edge_after_tab"] == 3000
    assert got["suffix_after_save_path"] == "_forclient"
    assert got["example"].endswith("_forclient.jpg")


def test_the_seed_rule_keeps_digits_and_caps_at_the_services_largest(qapp):
    _engine, obj = make(qapp, LOGIC)
    assert js(obj, 'L.seedOf("12 34-5")') == "12345"
    assert js(obj, 'L.seedOf("99999999999999999999999")') == SEED_MAX
    assert js(obj, 'L.seedOf("9223372036854775806")') == "9223372036854775806"
    assert js(obj, "L.PROMPT_MAX") == 400


PANE = '''import QtQuick
Item {
    id: root
    width: __W__; height: __H__
    property var asked: []
    property var sizedAsked: []
    PictureView {
        id: pv
        objectName: "pv"
        anchors.fill: parent
        source: "__SRC__"
        vw: __VW__; vh: __VH__; zoom: __Z__
        regionSource: function (x, y, w, h) { root.asked = root.asked.concat([[x, y, w, h]]); return "" }
    }
    function setup(scale) {
        if (pv.hasOwnProperty("sizedSource")) pv.sizedSource = function (w, h) { root.sizedAsked = root.sizedAsked.concat([[w, h]]); return "file:///sized.png" }
        if (pv.hasOwnProperty("askScale")) pv.askScale = scale
    }
    function ask() { asked = []; sizedAsked = []; pv.askDetail(); return { region: asked, sized: sizedAsked } }
    function picture() { for (var i = 0; i < pv.children.length; ++i) { var c = pv.children[i]; for (var j = 0; j < c.children.length; ++j)
        if (c.children[j].objectName === "screenPicture") return c.children[j] } return null }
}'''


@pytest.fixture(scope="module")
def proxy_png(tmp_path_factory):
    from PIL import Image
    d = tmp_path_factory.mktemp("hunt2proxy")
    p = d / "proxy.png"
    Image.new("RGB", (2048, 1152), (90, 90, 90)).save(p)
    q = d / "other.png"
    Image.new("RGB", (64, 36), (20, 20, 20)).save(q)
    return p, q


def pane(qapp, src, w, h, vw, vh, zoom, scale=1):
    _e, root = make(qapp, PANE.replace("__W__", str(w)).replace("__H__", str(h)).replace("__SRC__", src.as_uri())
                    .replace("__VW__", str(vw)).replace("__VH__", str(vh)).replace("__Z__", str(zoom)))
    js(root, "setup(%s)" % scale)
    for _ in range(200):
        spin(qapp, 2)
        if js(root, "pv.copyW") > 0:
            break
    assert js(root, "pv.copyW") == 2048 and js(root, "pv.detailWanted") is (zoom > 0)
    return root


def test_at_50_percent_on_a_1440p_screen_full_detail_is_asked_as_the_service_serves_it(qapp, proxy_png):
    # a Redux 2x of a 3840 x 2160 render (7680 x 4320) in a 2264 px canvas at 50 %: the visible box is 4528 px wide
    root = pane(qapp, proxy_png[0], 2264, 1200, 7680, 4320, 0.5)
    got = js(root, "ask()")
    assert all(b[2] <= 4096 and b[3] <= 4096 for b in got["region"]), got
    # under 100 % the whole picture at its drawn size holds fewer pixels than the 1:1 box: the service's sized copy
    assert got["sized"] == [[3840, 2160]] and got["region"] == []


def test_a_box_wider_than_the_region_limit_is_asked_in_tiles_that_cover_it(qapp, proxy_png):
    # 100 % in a 5000 px pane (an 8K screen): one box would be refused; tiles of at most 4096 px cover the same box
    root = pane(qapp, proxy_png[0], 5000, 1200, 7680, 4320, 1)
    got = js(root, "ask()")["region"]
    assert len(got) == 2 and all(b[2] <= 4096 and b[3] <= 4096 for b in got), got
    assert sum(b[2] for b in got) == 5000 and {b[1] for b in got} == {got[0][1]}


def test_a_larger_picture_than_the_view_is_tiled_in_its_own_pixels(qapp, proxy_png):
    # an older 4x version beside a latest 2x one in Compare: two of its pixels per view px
    root = pane(qapp, proxy_png[0], 3000, 1200, 7000, 4376, 1, scale=2)
    got = js(root, "ask()")["region"]
    assert all(b[2] * 2 <= 4096 and b[3] * 2 <= 4096 for b in got), got
    assert sum(b[2] for b in got if b[1] == got[0][1]) == 3000


def test_the_live_preview_keeps_its_frame_while_the_next_one_loads(qapp, proxy_png):
    root = pane(qapp, proxy_png[0], 2264, 1200, 7680, 4320, 0)
    base = proxy_png[0].as_uri()
    js(root, "pv.source = %s" % json.dumps(base + "?seq=1"))
    for _ in range(100):
        spin(qapp, 2)
        if js(root, "picture().status === Image.Ready && String(picture().source).indexOf('seq=1') > 0"):
            break
    js(root, "pv.source = %s" % json.dumps(base + "?seq=2"))
    assert js(root, "picture().retainWhileLoading") is True
    # another picture (another image, the final result) is never drawn under the old one
    js(root, "pv.source = %s" % json.dumps(proxy_png[1].as_uri()))
    assert js(root, "picture().retainWhileLoading") is False


COMPARE = '''import QtQuick
Item {
    width: 2264; height: 860
    property var vs: __VS__
    property var im: ({ id: "m00000000000a", w: 3500, h: 2188, settings: { scale: 2, mode: "standard" }, run: null, versions: vs, proxyPath: "/p" })
    property var sess: QtObject {
        property var viewed: im
        property var service: QtObject { property bool fixtureMode: false; function mediaUrl(p) { return String(p) } }
        property var live: ({})
        property var masks: ({})
        property var chosenVersions: ({})
        function previewMask(id) {}
        function chooseVersion(a, b) {}
    }
    CanvasView { id: cv; objectName: "cv"; anchors.fill: parent; session: sess }
}'''


def version(job, scale, size):
    return {"jobId": job, "itemId": "i001", "mode": "standard", "scale": scale, "look": "Default", "outputSize": size,
            "output": "r%d.png" % scale, "effective": {}}


def compare(qapp, vs):
    _e, root = make(qapp, COMPARE.replace("__VS__", json.dumps(vs)))
    spin(qapp)
    return root


def box(url):
    q = dict(p.split("=") for p in url.split("?", 1)[1].split("&"))
    return [int(q[k]) for k in ("x", "y", "w", "h")], q.get("job")


def test_compare_asks_each_version_in_its_own_pixels(qapp):
    two, four = version("j1", 2, [7000, 4376]), version("j2", 4, [14000, 8752])
    root = compare(qapp, [two, four])
    assert js(root, "cv.vw") == 14000
    # the centre of the 4x view, asked of the 2x version: the same region in its half-size pixels
    got, job = box(js(root, "cv.regionUrl('result', vs[0], 6730, 3946, 540, 860)"))
    assert job == "j1" and got == [3365, 1973, 270, 430]
    # the latest version itself is asked as before
    got, job = box(js(root, "cv.regionUrl('result', vs[1], 6730, 3946, 540, 860)"))
    assert job == "j2" and got == [6730, 3946, 540, 860]
    # the other way round: an older 4x beside a latest 2x is asked at twice the view's pixels
    root = compare(qapp, [four, two])
    got, _job = box(js(root, "cv.regionUrl('result', vs[0], 1000, 500, 400, 300)"))
    assert got == [2000, 1000, 800, 600]


def test_compares_grid_pans_over_one_panes_height(qapp):
    vs = [version("j1", 2, [7000, 4376]), version("j2", 2, [7000, 4376]), version("j3", 2, [7000, 4376])]
    root = compare(qapp, vs)
    js(root, "cv.chooseView('compare')")
    spin(qapp)
    assert js(root, "cv.grid") is True and js(root, "cv.zoom") == 1
    pane_h = js(root, "cv.comparePaneH")
    assert abs(js(root, "cv.viewRect.height") - pane_h / 4376) < 1e-6
    # the top of the picture can be brought into the pane
    js(root, "cv.cy = 0; cv.clampCentre()")
    assert abs(js(root, "cv.cy") - pane_h / 4376 / 2) < 1e-6


def test_save_copies_makes_a_copy_of_a_result_past_pillows_bomb_guard(tmp_path):
    """A 213 MP result is the app's own (64 GB and 128 GB PCs): Pillow's default guard refuses it from about 179 MP. The
    guard is lowered here so a small picture stands in for a 192 MP one; Save copies lifts it as the service does."""
    from PIL import Image
    from host.workspace_qt import save_copy
    src = tmp_path / "result_cu4x.png"
    Image.new("RGB", (64, 40), (100, 110, 120)).save(src)
    out = tmp_path / "Copies"
    out.mkdir()
    keep = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = 1000              # 64 x 40 = 2560 px: more than twice the guard, as 192 MP is the default's
    try:
        target, _notes = save_copy(src, out, "result_cu4x_client", "jpeg", 90, 0)
    finally:
        Image.MAX_IMAGE_PIXELS = keep
    assert target.name == "result_cu4x_client.jpg" and Image.open(target).size == (64, 40)


def test_a_copy_is_written_under_a_working_name_and_named_only_when_whole(tmp_path, monkeypatch):
    from PIL import Image
    from host import workspace_qt
    src = tmp_path / "master.png"
    Image.new("RGB", (40, 20), (1, 2, 3)).save(src)
    out = tmp_path / "Copies"
    out.mkdir()
    seen = []
    real = Image.Image.save

    def cut_off(self, fp, *a, **k):        # the app ends while the copy is being written
        seen.append(Path(fp).name)
        Path(fp).write_bytes(b"\x89PNG half")
        raise KeyboardInterrupt
    monkeypatch.setattr(Image.Image, "save", cut_off)
    with pytest.raises(KeyboardInterrupt):
        workspace_qt.save_copy(src, out, "master_client", "png8", 92, 0)
    monkeypatch.setattr(Image.Image, "save", real)
    assert seen == ["master_client.png.part"]
    assert list(out.iterdir()) == []            # nothing under the client name, and no half-written file left
    target, _ = workspace_qt.save_copy(src, out, "master_client", "png8", 92, 0)
    assert target.name == "master_client.png" and [p.name for p in out.iterdir()] == ["master_client.png"]


def test_a_second_save_copies_waits_its_turn_and_says_its_own_end(tmp_path, qapp, monkeypatch):
    import threading
    import time
    from PIL import Image
    from host import workspace_qt
    src = tmp_path / "one_cu2x.png"
    Image.new("RGB", (32, 16), (9, 9, 9)).save(src)
    gate = threading.Event()
    real = workspace_qt.save_copy

    def slow(*a, **k):
        gate.wait(10)
        return real(*a, **k)
    monkeypatch.setattr(workspace_qt, "save_copy", slow)
    bridge = workspace_qt.WorkspaceBridge(tmp_path / "state", ROOT, demo=True)
    got = []
    bridge.copiesFinished.connect(got.append)
    ask = lambda stem: {"items": [{"path": str(src), "stem": stem}], "format": "jpeg", "quality": 90, "long_edge": 0,
                        "folder": str(tmp_path / "Copies")}
    bridge.saveCopies(ask("first"))
    bridge.saveCopies(ask("second"))           # asked while the first is being made
    left = getattr(bridge, "copiesLeft", None)
    gate.set()
    deadline = time.monotonic() + 30
    while len(got) < 2 and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.05)
    assert [Path(r["saved"][0]["path"]).name for r in got] == ["first.jpg", "second.jpg"], got
    assert left == 2 and bridge.copying is False and bridge.copiesLeft == 0


def test_a_version_rows_save_copies_copies_that_version(walks):
    got = ok(walks["copies_rows"], "versions", "row_copies")
    assert got["versions"] == ["jd1", "jd2"]
    assert got["row_copies"] == ["jd1"]          # the older version's row, while the latest is jd2


def test_save_copies_works_its_default_folder_out_again_for_each_opening(walks):
    got = ok(walks["copies_rows"], "first_folder", "second_folder", "second_versions")
    assert got["first_folder"].endswith("Sample02 Gallery\\Enhanced\\Copies")
    assert got["second_versions"] == ["jd3"] and got["second_folder"].endswith("Sample04 Street\\Enhanced\\Copies")


def test_closing_while_copies_are_written_asks_first(walks):
    got = ok(walks["zz_copies_close"], "asked", "title", "actions")
    assert got["asked"] is True and got["title"] == "Copies are still being saved"
    assert got["actions"] == ["Close anyway", "Keep open"]


# ====================================================================================== C2-1, C2-2: Save copies pressed
def test_a_version_rows_save_copies_button_copies_that_version(walks):
    """C2-1: the version of the row Save copies… was opened from is the one the host copies when Save copies is pressed.
    At 07a4a49 the dialog forgot the row's version as it closed, before Main read its results, so the latest was copied."""
    got = ok(walks["copies_press"], "versions", "row_open", "open_after_press", "copies_first")
    assert got["versions"] == ["jd1", "jd2"] and got["row_open"] == ["jd1"]
    assert got["open_after_press"] is False                     # the button was pressed and the dialog closed
    assert got["copies_first"] == ["Sample02_Gallery_Int_V03_cu2x_client.jpg"]    # jd1's 2x result, not jd2's 4x


def test_an_opening_that_is_not_from_a_row_copies_each_images_latest(walks):
    got = ok(walks["copies_press"], "row_again", "scene_versions", "second_versions", "second_beside", "copies_second")
    assert got["row_again"] == ["jd1"]
    assert got["scene_versions"] == ["jd2", "jd3"]               # after a row's opening closed directly
    assert got["second_versions"] == ["jd2", "jd3"] and got["second_beside"] is True
    assert got["copies_second"] == ["Sample02_Gallery_Int_V03_cu2x_client.jpg", "Sample02_Gallery_Int_V03_cu4x_client.jpg"]


def test_the_end_of_save_copies_says_what_was_saved_and_why_a_copy_was_not(walks):
    """C2-2: the host's answer reaches the window as an object, so the toast and the Activity entry say what was saved
    and why a copy was not. At 07a4a49 both read "Saved 0 copies." and the entry was kind done, whatever happened."""
    got = ok(walks["copies_press"], "toast_first", "activity_first", "toast_second", "activity_second")
    assert got["toast_first"] == "Saved 1 copy."
    assert got["activity_first"] == {"kind": "done", "text": "Saved 1 copy."}
    second = got["toast_second"]
    assert second.startswith("Saved 1. 1 copy was not saved: ") and "Sample04_Street_V02_cu2x.png" in second, second
    assert got["activity_second"] == {"kind": "warning", "text": second}


def test_the_hosts_answer_to_save_copies_reaches_qml_as_an_object(tmp_path, qapp):
    """C2-2 at the host: copiesFinished, emitted on the copying thread, arrives in QML with its lists and fields readable
    (declared Signal(object), a Python dict arrived as an opaque value: JSON.stringify gave '""', r.saved was undefined)."""
    import time
    from PIL import Image
    from PySide6 import QtQml
    from host import workspace_qt
    src = tmp_path / "one_cu2x.png"
    Image.new("RGB", (32, 16), (9, 9, 9)).save(src)
    bridge = workspace_qt.WorkspaceBridge(tmp_path / "state", ROOT, demo=True)
    engine = QtQml.QQmlEngine()
    engine.rootContext().setContextProperty("bridge", bridge)
    comp = QtQml.QQmlComponent(engine)
    comp.setData(b'import QtQuick\nItem {\n property string seen: ""\n Connections {\n  target: bridge\n'
                 b'  function onCopiesFinished(r) { seen = JSON.stringify({ saved: (r.saved || []).map(function (x) { return [x.path.replace(/^.*[\\\\/]/, ""), x.profile_unread] }),'
                 b' failed: (r.failed || []).map(function (x) { return x.reason }) }) }\n }\n}\n', "copies_answer.qml")
    obj = comp.create()
    assert obj is not None, [e.toString() for e in comp.errors()]
    python_side = []
    bridge.copiesFinished.connect(python_side.append)
    bridge.saveCopies({"items": [{"path": str(src), "stem": "one_cu2x_client"}, {"path": str(tmp_path / "gone_cu2x.png"), "stem": "gone"}],
                       "format": "jpeg", "quality": 90, "long_edge": 0, "folder": str(tmp_path / "Copies")})
    deadline = time.monotonic() + 30
    while not obj.property("seen") and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.05)
    seen = json.loads(obj.property("seen") or "{}")
    assert seen.get("saved") == [["one_cu2x_client.jpg", False]], seen
    assert len(seen.get("failed") or []) == 1 and "gone_cu2x.png" in seen["failed"][0], seen
    # a receiver in Python still reads it as a dict
    assert python_side and python_side[0]["saved"][0]["path"].endswith("one_cu2x_client.jpg")


def test_a_preset_sets_only_what_it_holds_and_keeps_variation_and_description(walks):
    got = ok(walks["presets"], "applied", "after_studio")
    assert got["after_studio"] == ["123", "oak", 2, "png16"]


def test_a_preset_keeps_protect_off_and_says_it(walks):
    got = ok(walks["presets"], "save_words", "saved", "applied_off", "other_protect")
    assert "Protect off" in got["save_words"] and "Protect on" not in got["save_words"]
    assert got["saved"] == [False]
    assert got["other_protect"] is False


def test_save_as_preset_keeps_a_finished_images_run_and_a_limited_images_chosen_mode(walks):
    got = ok(walks["preset_of_done"], "done_settings", "limited_mode")
    # after a restart a finished image holds New images' settings (2x); its preset is its run's (4x Strong)
    assert got["done_settings"] == [4, "Strong", 2]
    assert got["limited_mode"] == "fast"


def test_with_redux_and_bolt_checked_the_limits_are_not_the_first_images(walks):
    got = ok(walks["mixed_modes"], "modes", "bolt_top", "cells", "scales", "moved")
    assert got["modes"] == ["fast", "standard", True] and got["bolt_top"] == 2
    four = [c for c in got["cells"] if c["value"] == 4][0]
    assert four["reason"] == ""                   # 4x is the Redux image's to take, whatever image is first
    # the Bolt image takes what Bolt makes, and that is said, with Undo
    assert got["scales"] == [2, 4]
    assert got["moved"] == "Scale set to 2\u00d7 for Bolt."
    assert got["after_slider"] == ["Light", False, True, 70]


def test_shift_click_follows_the_tables_order(walks):
    got = ok(walks["table_order"], "shown", "range")
    shown = got["shown"]
    assert shown == sorted(shown)
    assert got["range"] == sorted(shown[1:4])


def test_check_all_covers_the_rows_shown_and_reads_image_rows_only(walks):
    from tests.test_early_fix import mid as m
    got = ok(walks["table_order"], "header_chosen", "header_mixed", "filtered_check")
    assert got["header_chosen"] is True and got["header_mixed"] is False
    assert got["filtered_check"] == [m(4)]


def test_upscale_again_from_compare_starts_from_the_version_the_record_shows(walks):
    got = ok(walks["record_again"], "record", "again")
    assert got["record"] == "Redux 2\u00d7, Strong"
    assert got["again"] == [2, "Strong"]


def _restart_with(qapp, state, scale_run, stored_scale, earlier=None):
    """A restart: the service's images and jobs, and the settings the window stored. earlier: the states of older jobs of
    the same image (a done version, a first failed try), merged first as the service lists them."""
    base = fx("64gb", [4])
    n, w, h = SV.IMAGES[4]
    jobs = []
    for k, st in enumerate(earlier or []):
        old = SV.item(4, n, w, h, st, scale=2, started="2026-11-27T20:00:00", finished="2026-11-27T20:20:00",
                      output=SV.DRIVE + "Out\\" + SV.out_name(n) if st == "done" else None)
        jobs.append(SV.job("je%d" % k, "2026-11-27T19:%02d:00" % (10 + k), [old], state="done"))
    it = SV.item(4, n, w, h, state, scale=scale_run, started="2026-11-27T22:00:00", finished="2026-11-27T22:05:00",
                 message="Out of memory" if state == "failed" else "")
    jobs.append(SV.job("jf", "2026-11-27T21:59:00", [it], state="done"))
    stored = {mid(4): {"mode": "standard", "scale": stored_scale, "look": "Default"}}
    root = stub_session(qapp, None, prefs={"itemSettings": stored})
    js(root, "svc.connected = false; svc.fixtureMode = false")
    answer(root, '''if (method === "GET" && path.indexOf("/api/inputs") === 0) return { err: null, data: { items: %s } }
    if (method === "GET" && path.indexOf("/api/jobs") === 0) return { err: null, data: { jobs: %s } }
    return null''' % (json.dumps(base["inputs"]["items"]), json.dumps(jobs)))
    js(root, "s.firstLoad()")
    spin(qapp, 12)
    return root


@pytest.mark.parametrize("state", ["failed", "cancelled"])
def test_an_edit_to_an_ended_image_is_kept_across_a_restart(qapp, state):
    root = _restart_with(qapp, state, 4, 2)
    im = js(root, f's.byId["{mid(4)}"]')
    assert im["run"]["state"] == state
    assert im["settings"]["scale"] == 2           # what the person chose after the run, not the run's 4x


@pytest.mark.parametrize("earlier", [["done"], ["failed"], ["done", "failed"]])
def test_an_edit_to_a_failed_image_with_earlier_jobs_is_kept_across_a_restart(qapp, earlier):
    """The failed run is the image's newest job, after a done version or a first failed try: the service lists them all,
    and the older ones are merged first."""
    root = _restart_with(qapp, "failed", 4, 2, earlier=earlier)
    im = js(root, f's.byId["{mid(4)}"]')
    assert im["run"]["jobId"] == "jf" and im["run"]["state"] == "failed"
    assert im["settings"]["scale"] == 2


def test_a_failure_seen_after_the_first_answer_still_shows_its_runs_settings(qapp):
    """Once the window has the service's jobs, a run that fails is shown with the settings it ran with, as before."""
    root = _restart_with(qapp, "queued", 4, 2)
    assert js(root, f's.byId["{mid(4)}"].settings.scale') == 4          # queued: the service holds it at 4x
    n, w, h = SV.IMAGES[4]
    it = SV.item(4, n, w, h, "failed", scale=4, started="2026-11-27T22:00:00", finished="2026-11-27T22:05:00", message="Out of memory")
    js(root, "s.mergeJob(%s)" % json.dumps(SV.job("jf", "2026-11-27T21:59:00", [it], state="done")))
    assert js(root, f's.byId["{mid(4)}"].settings.scale') == 4 and js(root, f's.byId["{mid(4)}"].run.state') == "failed"


def test_a_stopped_image_still_takes_its_runs_settings_at_a_restart(qapp):
    root = _restart_with(qapp, "stopped", 4, 2)
    assert js(root, f's.byId["{mid(4)}"].settings.scale') == 4      # the service holds it at these


def test_a_cancelled_images_edit_is_not_posted_to_the_service(qapp):
    root = _restart_with(qapp, "cancelled", 4, 4)
    js(root, "svc.sent = []; s.checkAll(true); s.setScale(2)")
    spin(qapp, 6)
    assert js(root, f's.byId["{mid(4)}"].settings.scale') == 2
    assert [r for r in js(root, "svc.sent") if r["path"] == "/api/items/settings"] == []


def test_hiding_the_panel_or_the_table_takes_the_focus_out_of_it(walks):
    got = ok(walks["hidden_focus"], "slider_focused", "panel_after_f11", "creativity", "creativity_after_keys", "row_focused",
             "table_after_collapse", "checks_after_space", "f6_hits_hidden")
    assert got["slider_focused"] is True and got["row_focused"] is True
    assert got["panel_after_f11"] is False and got["creativity_after_keys"] == got["creativity"]
    assert got["table_after_collapse"] is False and got["checks_after_space"] == 2
    assert got["f6_hits_hidden"] is False


def test_space_held_over_the_picture_shows_before_and_leaves_the_checks(walks):
    got = ok(walks["space_hold"], "checked_before", "before_while_held", "checked_while_held", "before_after_release",
             "checked_after_kb_hold", "before_after_focus_moved")
    assert got["before_while_held"] is True and got["before_after_release"] is False
    assert got["checked_while_held"] == got["checked_before"]
    # by keyboard a held Space flips the focused row's check once
    assert len(got["checked_after_kb_hold"]) == len(got["checked_before"]) + 1
    assert got["before_after_focus_moved"] is False


def test_a_held_enter_starts_no_batch_and_cancel_acts_when_it_is_let_go(walks):
    got = ok(walks["upscale_enter"], "started_while_held", "open_while_held", "started_after_cancel", "open_after_cancel",
             "start_focused", "started_by_repeats", "open_after_repeats")
    assert got["started_while_held"] is False and got["open_while_held"] is True
    assert got["started_after_cancel"] is False and got["open_after_cancel"] is False
    # the repeats of the Enter that opened the dialog never start it (it opens on Start, the review step)
    assert got["start_focused"] is True
    assert got["started_by_repeats"] is False and got["open_after_repeats"] is True


def test_the_row_menu_opens_from_the_menu_key_and_shift_f10(walks):
    got = ok(walks["row_menu_key"], "menu_key", "shift_f10")
    assert "Copy file name" in got["menu_key"] and "Remove" in got["menu_key"]
    assert got["shift_f10"] is True


def test_undo_brings_a_removed_preset_back_after_its_toast(walks):
    got = ok(walks["preset_undo"], "saved", "removed", "back")
    assert (got["saved"], got["removed"], got["back"]) == (True, False, True)


def test_the_shortcuts_page_and_the_upscale_queue_scroll_by_key(walks):
    got = ok(walks["scroll_keys"], "prefs_scrolled", "queue_room", "queue_h", "queue_scrolled", "queue_top0", "queue_top1")
    assert got["prefs_scrolled"] > 0
    # the twenty rows move by a page: inside the list, or (the stacked form) with the dialog's body that holds the list
    assert got["queue_scrolled"] > 0 or got["queue_top1"] < got["queue_top0"], got


@pytest.mark.parametrize("client,margins,work,want", [
    # 1280 x 800 at 100 %: the work area is 752 px tall, and the client area alone fills it
    ((0, 0, 1280, 752), (8, 31, 8, 8), (0, 0, 1280, 752), ("maximize",)),
    ((0, 0, 1280, 672), (8, 31, 8, 8), (0, 0, 1280, 672), ("maximize",)),
    # 1080p at 125 %
    ((0, 0, 1440, 816), (8, 31, 8, 8), (0, 0, 1536, 816), ("maximize",)),
    # 1080p at 100 %: it fits; placed with its foot under the taskbar, it is moved up into the work area
    ((100, 150, 1440, 900), (8, 31, 8, 8), (0, 0, 1920, 1032), ("move", 100, 124)),
    ((100, 60, 1440, 900), (8, 31, 8, 8), (0, 0, 1920, 1032), ("keep",)),
    # the frame not known yet (no margins at the first event turn): it is taken as Windows' own, never as none
    ((0, 0, 1280, 752), (0, 0, 0, 0), (0, 0, 1280, 752), ("maximize",)),
    # a second screen to the right: the window's own screen's work area counts
    ((1950, 40, 1440, 900), (8, 31, 8, 8), (1920, 0, 2560, 1400), ("keep",)),
])
def test_the_first_window_and_its_frame_fit_the_screens_work_area(client, margins, work, want):
    from host import window_fit
    assert window_fit.place(client, margins, work) == want


def test_the_host_fits_the_first_window_only_on_windows_own_screens():
    text = (ROOT / "host" / "app.py").read_text(encoding="utf-8")
    assert "window_fit.place(" in text and "showMaximized()" in text
    assert 'QGuiApplication.platformName() == "windows"' in text


def test_an_install_replaces_the_apps_code_folders_whole():
    iss = (ROOT / "installer" / "ArtegraEnhancer.iss").read_text(encoding="utf-8")
    section = iss.split("[InstallDelete]", 1)[1].split("\n[", 1)[0]
    for folder in ("node_pack", "engine", "service", "host", "ui"):
        assert f'Type: filesandordirs; Name: "{{app}}\\{folder}"' in section, folder
    # never what setup downloads or what the person keeps (models, the runtime, settings live elsewhere or are set up)
    for kept in ("desktop-runtime", "runtime", "models"):
        assert f'Name: "{{app}}\\{kept}"' not in section


def test_the_package_ships_the_tray_icon_and_the_window_uses_it():
    import importlib
    build = importlib.import_module("build_release")
    assert "installer/ArtegraEnhancer.ico" in build.PUBLIC_MATERIAL
    text = (ROOT / "host" / "app.py").read_text(encoding="utf-8")
    assert "setWindowIcon(" in text

