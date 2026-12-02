"""v6 Turbo's QA findings on the window and the service flow (
Turbo goes into v6). Written before the fixes, red at 9cbaf46b5. In a QML engine with no window and on the in-process
answers only: no service, no port, no engine start.

- T-UI-1: Halo Reduction (beta) on a Turbo image runs only once the service says it runs on Turbo (/health engine.turbo.halo,
  engine_options.turbo_halo_on: its own row PT3-H). Until then every surface says Off for that image and the request does not
  carry it, as the service withholds it (runner.HALO_TURBO_NOTE): one rule, L.haloRuns, with the run's mode.
- T-UI-2: a Turbo cell's reason says what Turbo makes ("Turbo works at Default only.", "Turbo upscales 2x only."), never
  "Redux only" for what Bolt makes; Bolt and Turbo images checked together take the union of their modes' limits, whatever
  image comes first.
- T-UI-4: Preferences > New images offers Turbo once the engine reports it, with Turbo's own Look and Scale reasons.
- T-UI-5: a preset, Use these settings and Apply these settings to all ready images put an image into a mode the service says
  cannot be used here (its file unreadable) in Redux with that mode's limit, as choosing it on add does; a stored or
  recorded Turbo setting in a build without Turbo ('not_proven') goes on in Redux, never on 'absent' before /health answers.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCREENS = ROOT / "ui" / "qml" / "screens"
sys.path.insert(0, str(ROOT / "tools"))

pytest.importorskip("PySide6")
import v6_screens  # noqa: E402

X = "×"
_alive = []


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication.instance() or QGuiApplication([sys.argv[0]])
    yield app


def make(qapp, source, name="turbo-qa-fix-probe.qml"):
    from PySide6.QtCore import QByteArray, QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6 import QtQuick  # noqa: F401
    engine = QQmlEngine()
    comp = QQmlComponent(engine)
    comp.setData(QByteArray(source.encode()), QUrl.fromLocalFile(str(SCREENS / name)))
    obj = comp.create()
    assert obj is not None, comp.errorString()
    QQmlEngine.setObjectOwnership(obj, QQmlEngine.ObjectOwnership.CppOwnership)
    _alive.append((engine, comp, obj))
    return engine, obj


def spin(qapp, n=12):
    from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
    for _ in range(n):
        loop = QEventLoop()
        QTimer.singleShot(5, loop.quit)
        loop.exec()
        QCoreApplication.processEvents()


def plain(value):
    if hasattr(value, "toVariant"):
        value = value.toVariant()
    return value


def js(obj, code):
    from PySide6.QtQml import QQmlEngine, QQmlExpression
    expr = QQmlExpression(QQmlEngine.contextForObject(obj), obj, code)
    value = expr.evaluate()
    if isinstance(value, tuple):
        value = None if value[1] else value[0]
    assert not expr.hasError(), expr.error().toString()
    return plain(value)


@pytest.fixture(scope="module")
def logic(qapp):
    from PySide6.QtCore import Q_ARG, Q_RETURN_ARG, QMetaObject
    engine, obj = make(qapp, 'import QtQuick\nimport "logic.js" as L\nQtObject { function call(name, args) { return L[name].apply(null, args) } }')

    def call(name, *args):
        return plain(QMetaObject.invokeMethod(obj, "call", Q_RETURN_ARG("QVariant"), Q_ARG("QVariant", name),
                                              Q_ARG("QVariant", json.loads(json.dumps(list(args))))))
    yield call


def mid(i):
    return v6_screens.mid(i)


def service_turbo(halo=None, **kw):
    """/health engine.turbo as the service sends it while Turbo is on (engine_options.turbo_info with ui_facts' max_mp). This
    build's service sends no `halo` fact (service/engine_options.py stays as the proof rows ran it, 9cbaf46, QC-4;
    Halo Reduction (beta) stays withheld from Turbo's images, TURBO_HALO_PROVEN, its row PT3-H failed), and the window reads
    the fact's absence as off. halo=True/False adds the fact as a service that ran it on Turbo would send it, so the window's
    own rule stays tested."""
    from service import build_channel, engine_options as E
    with mock.patch.dict(os.environ, {"CU_TURBO": "1"}), mock.patch.object(build_channel, "CHANNEL", "dev"):
        os.environ.pop("CU_HALO_REDUCTION", None)
        t = E.turbo_info(**kw)
        t["max_mp"] = E.turbo_max_mp()
    if halo is not None:
        t["halo"] = bool(halo)
    return t


def turbo_fixture(turbo, settings=None, checked=None):
    """The 128gb machine's recorded answers with this /health engine.turbo, the images' stored settings and the checked ones."""
    fx = v6_screens.base(turbo=True)
    fx["health"]["engine"]["turbo"] = turbo
    fx["item_settings"] = settings or {}
    if checked is not None:
        fx["scene"] = {"checked": checked, "viewed": checked[0] if checked else None}
    return fx


PANEL = '''
import QtQuick
import "logic.js" as L
Item {
    id: root
    width: 296; height: 1000
    property var svc: Service { fixture: FIX }
    property var s: Session { service: root.svc }
    property alias panel: p
    Panel { id: p; session: root.s; height: root.height }
    Component.onCompleted: s.loadFixture(FIX)
}
'''


def panel(qapp, fx):
    fx = json.loads(json.dumps(fx))
    fx["media"] = {}
    engine, root = make(qapp, PANEL.replace("FIX", json.dumps(fx)), "turbo-qa-fix-panel.qml")
    spin(qapp, 16)
    return root


def check(root, ids):
    js(root, "s.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(ids))


def modes(root):
    return js(root, "JSON.stringify(s.images.map(function (im) { return [im.id, im.settings.mode, im.limitMode || '', im.limit || ''] }))")


# ------------------------------------------------------------------ T-UI-1: the service's fact
def test_the_service_sends_no_turbo_halo_fact_and_runs_turbo_without_it():
    """
    reads the absent fact as off, and the service runs a Turbo image without the option (TURBO_HALO_PROVEN off)."""
    from service import build_channel, engine_options as E
    assert "halo" not in E.turbo_info(proven=False) and "halo" not in E.turbo_info(proven=True)
    assert "halo" not in service_turbo() and "halo" not in service_turbo(files_ok=False)
    for env in ("0", "1"):
        with mock.patch.object(build_channel, "CHANNEL", "release"), mock.patch.dict(os.environ, {"CU_HALO_REDUCTION": env}):
            assert E.turbo_halo_on() is False


def test_halo_runs_on_a_turbo_image_only_when_the_service_says_so(logic):
    turbo = logic("defaultSettings", {"mode": "turbo", "haloReduction": True})
    redux = logic("defaultSettings", {"mode": "standard", "haloReduction": True})
    assert logic("haloRuns", turbo, True, False) is False
    assert logic("haloRuns", turbo, True) is False                        # no fact: it does not run
    assert logic("haloRuns", turbo, True, True) is True
    assert logic("haloRuns", redux, True, False) is True                  # Redux and Bolt as before
    assert logic("haloRuns", dict(redux, mode="fast"), True, False) is True
    assert "halo_reduction" not in logic("requestOf", turbo, True, False)
    assert logic("requestOf", turbo, True, True)["halo_reduction"] is True
    assert logic("requestOf", redux, True, False)["halo_reduction"] is True
    rules = logic("modeRules", "turbo", {"engine": {"turbo": service_turbo()}})
    assert rules["halo"] is False
    assert logic("modeRules", "turbo", {"engine": {"turbo": service_turbo(halo=True)}})["halo"] is True
    assert logic("modeRules", "turbo", None)["halo"] is False


def test_every_halo_word_says_off_for_a_turbo_image_the_service_runs_without_it(qapp):
    ids = [mid(0), mid(1), mid(2)]
    fx = turbo_fixture(service_turbo(), {i: {"mode": "turbo", "haloReduction": True} for i in ids}, ids)
    assert fx["controls"].get("halo_reduction")                          # the service lists the option
    root = panel(qapp, fx)
    check(root, ids)
    spin(qapp)
    assert [m[1] for m in json.loads(modes(root))[:3]] == ["turbo"] * 3
    assert js(root, "s.images.filter(function (im) { return s.haloOn(im) }).length") == 0
    assert js(root, "panel.haloAll") is False and js(root, "panel.haloMixed") is False
    assert js(root, "panel.haloDisabled") is True
    assert js(root, "panel.haloSentence") == "Not tested with Turbo yet."
    assert js(root, "panel.haloReason") == "Not tested with Turbo yet."
    assert js(root, "panel.haloNote") == ""
    req = js(root, "JSON.stringify(s.requestOf(s.byId['%s']))" % mid(0))
    assert "halo_reduction" not in json.loads(req) and json.loads(req)["mode"] == "turbo"
    # the stored choice is kept, so it comes back once the service runs it on Turbo
    assert js(root, "s.byId['%s'].settings.haloReduction" % mid(0)) is True


def test_with_redux_and_turbo_images_checked_the_switch_counts_only_the_images_it_can_run_on(qapp):
    ids = [mid(0), mid(1), mid(2)]
    fx = turbo_fixture(service_turbo(), {mid(0): {"mode": "standard", "haloReduction": True},
                                         mid(1): {"mode": "standard", "haloReduction": True},
                                         mid(2): {"mode": "turbo", "haloReduction": False}}, ids)
    root = panel(qapp, fx)
    check(root, ids)
    spin(qapp)
    assert js(root, "panel.haloAll") is True and js(root, "panel.haloMixed") is False
    assert js(root, "panel.haloSentence") == "Off for 1 Turbo image: not tested."
    assert js(root, "panel.haloTip").endswith("Turbo images run without it. Use Redux or Bolt for it.")
    # turning it off and on edits the Redux images; the Turbo image keeps its own setting
    js(root, "s.setHalo(false)")
    spin(qapp)
    assert js(root, "s.byId['%s'].settings.haloReduction" % mid(0)) is False
    js(root, "s.setHalo(true)")
    spin(qapp)
    assert js(root, "s.byId['%s'].settings.haloReduction" % mid(0)) is True
    assert js(root, "s.byId['%s'].settings.haloReduction" % mid(2)) is False


def test_while_the_service_does_not_list_it_the_switch_still_says_why(qapp):
    """Today's default (HALO_REDUCTION_PORTED off: /api/controls has no halo_reduction): the disabled switch's line is its
    reason, with Redux and Turbo images checked alike (a regression of the first T-UI-1 commit, which counted no image)."""
    for modes in (("standard", "standard"), ("turbo", "standard"), ("turbo", "turbo")):
        ids = [mid(0), mid(1)]
        fx = turbo_fixture(service_turbo(), {mid(0): {"mode": modes[0]}, mid(1): {"mode": modes[1]}}, ids)
        fx["controls"].pop("halo_reduction", None)
        root = panel(qapp, fx)
        check(root, ids)
        spin(qapp)
        assert js(root, "s.haloAdvertised") is False
        assert js(root, "panel.haloDisabled") is True
        assert js(root, "panel.haloSentence") == "This engine can't reduce halos yet.", modes
        assert js(root, "panel.haloReason") == "This engine can't reduce halos yet."


def test_while_the_service_does_not_list_it_the_switch_stores_the_choice_on_redux_and_bolt_images_only(qapp):
    """
    the option, setHalo still stores the person's choice on a Redux or Bolt image, as before Turbo, so it comes back once the
    service lists it, and leaves a Turbo image's own setting as it was. The request carries it for none of them."""
    ids = [mid(0), mid(1), mid(2)]
    fx = turbo_fixture(service_turbo(), {mid(0): {"mode": "standard", "haloReduction": False},
                                         mid(1): {"mode": "fast", "haloReduction": False},
                                         mid(2): {"mode": "turbo", "haloReduction": False}}, ids)
    fx["controls"].pop("halo_reduction", None)
    root = panel(qapp, fx)
    check(root, ids)
    spin(qapp)
    assert js(root, "s.haloAdvertised") is False
    js(root, "s.setHalo(true)")
    spin(qapp)
    stored = [js(root, "s.byId['%s'].settings.haloReduction" % i) for i in ids]
    assert stored == [True, True, False]
    for i in ids:
        assert "halo_reduction" not in json.loads(js(root, "JSON.stringify(s.requestOf(s.byId['%s']))" % i))
    js(root, "s.setHalo(false)")
    spin(qapp)
    assert [js(root, "s.byId['%s'].settings.haloReduction" % i) for i in ids] == [False, False, False]
    # a Turbo image's stored On is kept while unlisted too
    fx = turbo_fixture(service_turbo(), {mid(0): {"mode": "turbo", "haloReduction": True}}, [mid(0)])
    fx["controls"].pop("halo_reduction", None)
    root = panel(qapp, fx)
    check(root, [mid(0)])
    spin(qapp)
    js(root, "s.setHalo(false)")
    spin(qapp)
    assert js(root, "s.byId['%s'].settings.haloReduction" % mid(0)) is True


def test_once_the_service_runs_it_on_turbo_a_turbo_image_says_on(qapp):
    ids = [mid(0), mid(1)]
    fx = turbo_fixture(service_turbo(halo=True), {i: {"mode": "turbo", "haloReduction": True} for i in ids}, ids)
    root = panel(qapp, fx)
    check(root, ids)
    spin(qapp)
    assert js(root, "s.images.filter(function (im) { return s.haloOn(im) }).length") == 2
    assert js(root, "panel.haloAll") is True and js(root, "panel.haloDisabled") is False
    assert json.loads(js(root, "JSON.stringify(s.requestOf(s.byId['%s']))" % mid(0)))["halo_reduction"] is True


# ------------------------------------------------------------------ T-UI-2: Turbo's own limit words
def test_turbos_disabled_cells_say_what_turbo_makes(logic):
    turbo = logic("modeRules", "turbo", {"engine": {"standard": {"scales": [2, 4, 6, 8], "max_factor": 8},
                                                    "turbo": service_turbo()}})
    assert logic("lookReason", "Light", "turbo", turbo) == "Turbo works at Default only."
    assert logic("lookReason", "Strong", "turbo", turbo) == "Turbo works at Default only."
    assert logic("lookReason", "Default", "turbo", turbo) == ""
    assert logic("scaleReason", 4, "turbo", turbo, []) == "Turbo upscales 2" + X + " only."
    assert logic("reduxOnlyLine", "turbo", turbo, [2, 4, 6, 8]) == "Turbo upscales 2" + X + " only."
    # Bolt's own words stay as they were (tests/test_v6_screens.py pins them)
    bolt = {"looks": ["Light", "Default"], "maxScale": 2, "maxMp": 0, "scales": [2]}
    assert logic("lookReason", "Heavy", "fast", bolt) == "Strong, Heavy and Extreme are Redux only."
    assert logic("scaleReason", 4, "fast", bolt, []) == "4" + X + " and above are Redux only."
    assert logic("reduxOnlyLine", "fast", bolt, [2, 4, 6, 8]) == "4" + X + " and above are Redux only."
    bolt4 = dict(bolt, maxScale=4, scales=[2, 4])
    assert logic("reduxOnlyLine", "fast", bolt4, [2, 4, 6, 8]) == "6" + X + " and above are Redux only."
    assert logic("scaleReason", 4, "turbo", turbo, []) == "Turbo upscales 2" + X + " only."


def test_bolt_and_turbo_checked_together_take_the_union_of_their_limits(qapp):
    rules = {"fast": {"looks": ["Light", "Default"], "maxScale": 4, "maxMp": 0, "scales": [2, 4], "maxOutputMp": 150, "halo": True},
             "turbo": {"looks": ["Default"], "maxScale": 2, "maxMp": 0, "scales": [2], "maxOutputMp": 150, "halo": False},
             "standard": {"looks": [], "maxScale": 8, "scales": [2, 4, 6, 8]}}
    engine, obj = make(qapp, 'import QtQuick\nimport "logic.js" as L\nQtObject {\nproperty var rr: %s\n'
                       'function lim(modes) { return JSON.stringify(L.limitsOf(modes, function (m) { return rr[m] })) } }'
                       % json.dumps(rules), "turbo-qa-fix-limits.qml")
    a, b = json.loads(js(obj, 'lim(["turbo", "fast"])')), json.loads(js(obj, 'lim(["fast", "turbo"])'))
    assert a == b and a["mode"] == "mixed"
    assert (a["rules"]["looks"], a["rules"]["maxScale"], a["rules"]["scales"]) == (["Light", "Default"], 4, [2, 4])
    assert json.loads(js(obj, 'lim(["turbo", "turbo"])'))["mode"] == "turbo"
    assert json.loads(js(obj, 'lim(["turbo", "standard"])'))["mode"] == "standard"
    assert json.loads(js(obj, 'lim([])'))["mode"] == "standard"
    # a mode whose Looks the service has not said limits nothing
    rules["turbo"]["looks"] = []
    engine2, obj2 = make(qapp, 'import QtQuick\nimport "logic.js" as L\nQtObject {\nproperty var rr: %s\n'
                         'function lim(modes) { return JSON.stringify(L.limitsOf(modes, function (m) { return rr[m] })) } }'
                         % json.dumps(rules), "turbo-qa-fix-limits2.qml")
    assert json.loads(js(obj2, 'lim(["turbo", "fast"])'))["rules"]["looks"] == []


def test_the_panels_limits_do_not_depend_on_which_image_comes_first(qapp):
    ids = [mid(0), mid(1)]
    for order in (("turbo", "fast"), ("fast", "turbo")):
        fx = turbo_fixture(service_turbo(), {mid(0): {"mode": order[0]}, mid(1): {"mode": order[1]}}, ids)
        root = panel(qapp, fx)
        check(root, ids)
        spin(qapp)
        assert [m[1] for m in json.loads(modes(root))[:2]] == list(order)
        assert js(root, "panel.limitsMode") == "mixed"
        assert js(root, "panel.rules.looks") == ["Light", "Default"]
        assert js(root, "L.lookReason('Light', panel.limitsMode, panel.rules)") == ""          # Bolt makes Light
        assert js(root, "L.lookReason('Strong', panel.limitsMode, panel.rules)") == "Strong, Heavy and Extreme are Redux only."
        assert js(root, "L.scaleReason(4, panel.limitsMode, panel.rules, [])") == "4" + X + " and above are Redux only."
        # choosing Light: the Bolt image takes it, the Turbo image keeps Default and says so with Undo
        js(root, 's.setLook("Light")')
        spin(qapp)
        looks = {i: js(root, "s.byId['%s'].settings.look" % i) for i in ids}
        assert looks[mid(order.index("fast"))] == "Light" and looks[mid(order.index("turbo"))] == "Default"
        # one Turbo image alone: Turbo's own words
        check(root, [mid(order.index("turbo"))])
        spin(qapp)
        assert js(root, "panel.limitsMode") == "turbo"
        assert js(root, "L.lookReason('Light', panel.limitsMode, panel.rules)") == "Turbo works at Default only."


# ------------------------------------------------------------------ T-UI-5: whole-settings changes into a mode
def unusable_fixture(ids):
    return turbo_fixture(service_turbo(files_ok=False), {}, ids)


@pytest.mark.parametrize("route", ["preset", "use", "apply"])
def test_a_whole_settings_change_into_an_unusable_turbo_runs_in_redux_with_its_limit(qapp, route):
    ids = [mid(0), mid(1)]
    root = panel(qapp, unusable_fixture(ids))
    assert js(root, "s.rulesTurbo.unusable") is True and js(root, "s.rulesTurbo.shown") is True
    if route == "preset":
        check(root, ids)
        js(root, 's.applyPreset({ mode: "turbo", scale: 2, look: "Default", custom: false })')
    elif route == "use":
        check(root, ids)
        js(root, 's.useSettingsOf(L.defaultSettings({ mode: "turbo", scale: 2, look: "Default" }))')
    else:
        # the viewed image chosen in Turbo (it runs in Redux with Turbo's limit), applied to every other ready image
        # (it gets there by the image's own route: chosen in Turbo on add, Session.fitChosen)
        js(root, 'var l = s.images.slice(); var o = Object.assign({}, l[0]); o.settings = L.copySettings(o.settings);'
               ' s.fitChosen(o, "turbo"); l[0] = o; s.images = l')
        assert js(root, "L.chosenMode(s.byId['%s'])" % mid(0)) == "turbo"
        js(root, 's.view("%s")' % mid(0))
        js(root, "s.applyToAllReady()")
    spin(qapp)
    got = {m[0]: m for m in json.loads(modes(root))}
    target = ids if route != "apply" else [mid(1)]
    for i in target:
        assert got[i][1] == "standard" and got[i][2] == "turbo" and got[i][3] == "Runs in Redux", got[i]
        assert js(root, "s.byId['%s'].limitSentence" % i) == "Turbo can't be used, so it runs in Redux."
        assert json.loads(js(root, "JSON.stringify(s.requestOf(s.byId['%s']))" % i)).get("mode") is None   # Redux


def test_a_stored_turbo_setting_goes_on_in_redux_when_the_build_has_no_turbo_but_not_before_health(qapp):
    from service import engine_options as E
    off = dict(E.turbo_info(proven=False), max_mp=None)
    ids = [mid(0)]
    fx = turbo_fixture(off, {mid(0): {"mode": "turbo"}}, ids)
    root = panel(qapp, fx)
    spin(qapp)
    assert js(root, "s.rulesTurbo.reason") == "not_proven" and js(root, "s.rulesTurbo.shown") is False
    got = json.loads(modes(root))[0]
    assert got[1] == "standard" and got[2] == "" and got[3] == "", got
    # Use these settings of an older Turbo record, in this build: Redux
    check(root, [mid(1)])
    js(root, 's.useSettingsOf(L.settingsOfEffective({ mode: "turbo", preset: "Default", scale: 2 }))')
    spin(qapp)
    assert js(root, "s.byId['%s'].settings.mode" % mid(1)) == "standard"
    # before /health answers ('absent') nothing is moved: the chosen Turbo stays for the service's answer
    engine, obj = make(qapp, 'import QtQuick\nimport "logic.js" as L\nItem { property var svc: Service { }\n'
                       'property var s: Session { service: svc } }', "turbo-qa-fix-absent.qml")
    assert js(obj, "s.rulesTurbo.reason") == "absent"
    assert js(obj, "s.modeGone('turbo')") is False
    js(obj, 'var im = { id: "x", settings: L.defaultSettings({ mode: "turbo" }), scales: {} }; s.fitChosen(im, "turbo"); s.images = [im]')
    assert js(obj, "s.images[0].settings.mode") == "turbo"


# ------------------------------------------------------------------ T-UI-4: Preferences > New images
PREFS = '''
import QtQuick
import "logic.js" as L
Item {
    id: root
    width: 1280; height: 800
    property var svc: Service { fixture: FIX }
    property var s: Session { service: root.svc }
    property alias prefs: d
    PreferencesDialog { id: d; session: root.s; page: "New images"; draft: DRAFT; saved: DRAFT }
    Component.onCompleted: s.loadFixture(FIX)
}
'''


def prefs(qapp, fx, draft):
    fx = json.loads(json.dumps(fx))
    fx["media"] = {}
    d = dict({"notify": True, "holdSleep": True, "reduceMotion": "windows", "nMode": "standard", "nLook": "Default", "nScale": 2,
              "nFormat": "png8", "drafts": True, "matchEarlier": False, "memoryProfile": "auto", "split": True, "singleKeys": True},
             **draft)
    engine, root = make(qapp, PREFS.replace("FIX", json.dumps(fx)).replace("DRAFT", json.dumps(d)), "turbo-qa-fix-prefs.qml")
    spin(qapp, 16)
    return root


def test_new_images_offer_turbo_with_turbos_own_limits_once_the_engine_reports_it(qapp):
    root = prefs(qapp, turbo_fixture(service_turbo()), {"nMode": "turbo"})
    cells = js(root, "JSON.stringify(prefs.modeCells)")
    assert [c["value"] for c in json.loads(cells)] == ["standard", "fast", "turbo"]
    assert js(root, "prefs.modeIndex") == 2
    assert js(root, "prefs.newLookReason('Light')") == "Turbo works at Default only."
    assert js(root, "prefs.newLookReason('Default')") == ""
    assert js(root, "prefs.newScaleReason(4)") == "Turbo upscales 2" + X + " only."
    bolt = prefs(qapp, turbo_fixture(service_turbo()), {"nMode": "fast"})
    assert js(bolt, "prefs.newLookReason('Light')") == "" and js(bolt, "prefs.newLookReason('Strong')") == "Strong, Heavy and Extreme are Redux only."


def test_new_images_offer_no_turbo_in_a_build_without_it(qapp):
    from service import engine_options as E
    root = prefs(qapp, turbo_fixture(dict(E.turbo_info(proven=False), max_mp=None)), {"nMode": "turbo"})
    assert [c["value"] for c in json.loads(js(root, "JSON.stringify(prefs.modeCells)"))] == ["standard", "fast"]
    assert js(root, "prefs.modeIndex") == 0                                  # read as Redux, as an image added in it runs
    assert js(root, "prefs.newLookReason('Light')") == ""
    unusable = prefs(qapp, turbo_fixture(service_turbo(files_ok=False)), {"nMode": "standard"})
    cells = json.loads(js(unusable, "JSON.stringify(prefs.modeCells)"))
    assert cells[2]["value"] == "turbo" and cells[2]["reason"] == "Turbo is not ready on this computer."
