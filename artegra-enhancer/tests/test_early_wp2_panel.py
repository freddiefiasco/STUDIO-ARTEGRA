"""WP2 of the v6 early interface lane: the panel and the mode rules take every limit and
fact from the service.

- logic.js and Panel.qml run in a QML engine with no window, on the recorded answers tools/v6_screens.py builds for the
  16 GB card and the 64 GB PC with a 12 GB card. Every image is planned by the real planner at that machine's memory cap.
- Each rule is checked with the service's field present (the figure is the service's) and absent (the figure is left
  out of the words, never a constant: plan 2.1 rule 3).
- A literal scan of Panel.qml and logic.js: no limit or time figure in a person's words unless it is built from a
  service field; each figure that stays is named below with its reason and its seam.
No service and no engine start here.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCREENS = ROOT / "ui" / "qml" / "screens"
sys.path.insert(0, str(ROOT / "tools"))

pytest.importorskip("PySide6")

import v6_screens  # noqa: E402

MACHINES = ("128gb", "64gb", "32gb", "12gbcard")
X = "×"
LIGHTER = "Uses a lighter setting to fit this computer's memory."
CARD_12 = ("GPU 1 has 12 GB of graphics memory, so it works in smaller pieces. Results can differ slightly and take longer. "
           "The time is not measured on such cards yet.")
BOLT_MEMORY = "Bolt needs more memory for this image than this computer has. Choose Redux, which uses a lighter setting to fit."


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication.instance() or QGuiApplication([sys.argv[0]])
    yield app


_alive = []


def make(qapp, source, name="wp2-probe.qml"):
    from PySide6.QtCore import QByteArray, QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6 import QtQuick  # noqa: F401  (items come back as QQuickItem)
    engine = QQmlEngine()
    warnings = []
    engine.warnings.connect(lambda items: warnings.extend(i.toString() for i in items))
    comp = QQmlComponent(engine)
    comp.setData(QByteArray(source.encode()), QUrl.fromLocalFile(str(SCREENS / name)))
    obj = comp.create()
    assert obj is not None, comp.errorString()
    QQmlEngine.setObjectOwnership(obj, QQmlEngine.ObjectOwnership.CppOwnership)
    _alive.append((engine, comp, obj))
    return engine, obj, warnings


def spin(qapp, n=8):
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
    engine, obj, _w = make(qapp, 'import QtQuick\nimport "logic.js" as L\nQtObject { function call(name, args) { return L[name].apply(null, args) } }')

    def call(name, *args):
        return plain(QMetaObject.invokeMethod(obj, "call", Q_RETURN_ARG("QVariant"), Q_ARG("QVariant", name),
                                              Q_ARG("QVariant", json.loads(json.dumps(list(args))))))
    yield call


def health(machine="128gb", **kw):
    return v6_screens.health(machine=machine, **kw)


def fixture(machine="128gb", **kw):
    return v6_screens.base(machine=machine, **kw)


def image(fx, i):
    """An /api/inputs item as the session holds it for the rules (its size and its per-scale plans)."""
    rec = fx["inputs"]["items"][i]
    return {"id": rec["id"], "w": rec["width"], "h": rec["height"], "scales": rec["scales"],
            "settings": {"scale": 2, "mode": "standard"}}


# ------------------------------------------------------------------ the recorded answers carry the contract (2.2-2.3)
@pytest.mark.parametrize("machine", MACHINES)
def test_the_builders_carry_every_contract_field_with_the_machines_own_figures(machine):
    fx = fixture(machine)
    h, e = fx["health"], fx["health"]["engine"]
    want = v6_screens.MACHINES[machine]
    from service import ui_facts
    # the service's own answer (L1, v6b:integrate): the class's Large-image figure on 48, 64 and 128 GB PCs
    assert h["limits"] == ui_facts.limits(want["ram_gb"], want["ram_cap_gb"])
    assert {k: h["limits"][k] for k in ("ram_gb", "ram_cap_gb", "ram_class_gb", "measured", "note")} == {
        "ram_gb": want["ram_gb"], "ram_cap_gb": want["ram_cap_gb"], "ram_class_gb": want["ram_class_gb"], "measured": False,
        "note": "Planner estimates; limits on 32 GB PCs are not measured yet."}
    # (v6b:integrate-fix): the largest output the planner accepts with no finish table, as the fixtures plan
    assert h["limits"]["max_output_mp"] == {"128gb": 175.0, "64gb": 70.0, "32gb": 11.0, "12gbcard": 70.0}[machine]
    assert e["standard"] == {"available": True, "reason": None, "looks": ["Light", "Default", "Strong", "Heavy", "Extreme"],
                             "max_factor": 8, "scales": [2, 4, 6, 8]}
    assert e["fast"]["max_mp"] == 9.4 and e["turbo"]["max_mp"] is None
    assert e["start"] == {"first_start": False, "first_start_s": 180, "measured": False,
                          "note": "The Beta's stated first start; not measured on this build."}
    assert e["memory"]["auto_balanced_max_gb"] == 24
    assert [w["name"] for w in e["workers"]] == [c[0] for c in want["cards"]]
    assert [p["gpu"] for p in e["memory"]["profiles"]] == list(range(len(want["cards"])))
    for p in e["memory"]["profiles"]:
        # measured only on the cards the time factors were measured on, with the original settings (WP1's rule)
        measured = p["name"] == "reference" and p["gpu_name"] == "NVIDIA GeForce RTX 5090"
        assert p["measured"] is measured and p["time_factor"] == (1.0 if measured else None)
        # the key always, as WP1 sends it; a sentence only when the profile changes the output
        assert "message" in p and bool(p["message"]) is p["changes_output"]
    assert e["arrangement"] == {"kind": "two", "default_engine": "classic", "engines": [{"id": "classic", "label": "Classic engine"}, {"id": "large-image", "label": "Large-image engine"}],
                                "measured": False}
    assert h["output"]["colour"] == "srgb" and h["output"]["processing_bits"] == 8 and h["output"]["sidecar"] is True
    assert h["output"]["name"] == {"stem_suffix": "_cu{F}x", "mode_suffix": {"standard": "", "fast": "_bolt", "turbo": "_turbo"}, "taken": "_{n}"}
    assert fx["controls"]["halo_reduction"] == {"key": "halo_reduction", "label": "Halo Reduction (beta)", "default": False,
                                                "caveat_from_factor": 4}
    assert [g["name"] for g in fx["settings"]["available_gpus"]] == [c[0] for c in want["cards"]]
    for rec in fx["inputs"]["items"]:
        for s, sc in rec["scales"].items():
            assert isinstance(sc["ram_limited"], bool) and isinstance(sc["warnings"], list)
            codes = [w["code"] for w in sc["warnings"]]
            # the flag is true only for a plan that runs (WP1's rule), and the warning duplicates it
            assert ("ram_limited" in codes) is sc["ram_limited"]
            assert not (sc["ram_limited"] and not sc["ok"])
            if sc["ram_limited"]:
                assert sc["text"]["notes"][0] == LIGHTER
            small = [w for w in sc["warnings"] if w["code"] == "small_card"]
            assert bool(small) is (sc["ok"] and any(p["changes_output"] for p in e["memory"]["profiles"]))
            for w in sc["warnings"]:
                assert w["measured"] is False and isinstance(w["gpus"], list) and w["message"]


def test_job_items_and_live_items_carry_the_contracts_fields():
    """Plan 2.3: each job item names its engine; each /api/live item says where its passes start (WP1's rule), in every
    state that has them."""
    every = v6_screens.states()
    items = [it for name, (fx, _s, _n) in every.items() if not name.startswith("X-record-") for j in fx["jobs"]["jobs"] for it in j["items"]]
    assert items and all(it["engine"] == {"id": "classic", "label": "Classic engine"} for it in items)
    # the record states (v6b:integrate-fix) draw the engines the service names: the Large-image engine, or the
    # Classic engine taking a plan instead under REPLACE with the service's reason (engine/executor.py FALLBACKS)
    from engine import executor
    named = [it["engine"] for name, (fx, _s, _n) in every.items() if name.startswith("X-record-") for j in fx["jobs"]["jobs"] for it in j["items"]]
    assert named and all(e["id"] in ("classic", "large-image") and e["label"] in ("Classic engine", "Large-image engine")
                         and (e.get("fallback") is None or e["fallback"]["text"] == executor.FALLBACKS[e["fallback"]["code"]]) for e in named)
    live = [(fx, li) for fx, _s, _n in every.values() for li in fx["live"]["items"]]
    assert live
    for fx, li in live:
        plan = next(it["plan"] for j in fx["jobs"]["jobs"] if j["id"] == li["job_id"] for it in j["items"] if it["id"] == li["item_id"])
        mins = [st["minutes"] for st in plan["stages"]]
        assert len(li["pass_starts"]) == len(mins) and li["pass_starts"][0] == 0.0
        assert li["pass_starts"] == [round(sum(mins[:k]) / sum(mins) * 0.99, 4) for k in range(len(mins))]
    assert v6_screens.pass_starts(None) == [] and v6_screens.pass_starts({"stages": [{"minutes": 3}, {"minutes": 1}]}) == [0.0, 0.7425]


def test_the_machines_plan_by_their_own_memory_cap():
    """The real planner at each machine's cap (plan 1.3 C), as merged (tests/integrate_premises.py): a 32 GB PC refuses
    every scale of every fixture image (Bolt: 'memory_all') but plans 2x of a 2048 x 1280 image with a lighter setting,
    where Bolt refuses it for memory; the 64 GB PC plans 2x of every fixture image at its full setting and lightens 2x of
    """
    from tests import integrate_premises as P
    pc128, pc64, pc32 = fixture("128gb"), fixture("64gb"), fixture("32gb")
    for rec in pc32["inputs"]["items"]:
        assert all(sc["ok"] is False for sc in rec["scales"].values()), rec["name"]
        assert rec["scales"]["2"]["finish"]["fast_refusal"]["reason"] in ("memory_all", "size"), rec["name"]
    small = P.record("32gb", *P.SMALL_32)["scales"]["2"]
    assert small["ok"] is True and small["ram_limited"] is True and small["finish"]["fast_refusal"]["reason"] == "memory"
    assert all(rec["scales"]["2"]["ok"] and not rec["scales"]["2"]["ram_limited"] for rec in pc64["inputs"]["items"])
    big = P.record("64gb", *P.LIGHT)["scales"]["2"]
    assert big["ok"] is True and big["ram_limited"] is True and big["finish"]["fast_refusal"]["reason"] == "size"
    assert pc128["inputs"]["items"][0]["scales"]["2"]["ram_limited"] is False
    assert all(not sc["ram_limited"] for rec in pc128["inputs"]["items"] for sc in rec["scales"].values() if sc["ok"])
    card = fixture("12gbcard")["inputs"]["items"][4]["scales"]["2"]
    assert [w for w in card["warnings"] if w["code"] == "small_card"] == [{"code": "small_card", "gpus": [0], "measured": False, "message": CARD_12}]


# ------------------------------------------------------------------ L.modeRules: every figure from /health
@pytest.mark.parametrize("machine", MACHINES)
def test_mode_rules_take_every_figure_from_health(logic, machine):
    h = health(machine)
    redux, bolt, turbo = (logic("modeRules", m, h) for m in ("standard", "fast", "turbo"))
    assert redux["looks"] == ["Light", "Default", "Strong", "Heavy", "Extreme"] and redux["maxScale"] == 8
    cap = h["limits"]["max_output_mp"]                                # the service's (L1)
    assert redux["scales"] == [2, 4, 6, 8] and redux["maxOutputMp"] == cap and redux["maxMp"] == 0
    assert bolt["looks"] == ["Light", "Default"] and bolt["maxScale"] == 2 and bolt["maxMp"] == 9.4 and bolt["maxOutputMp"] == cap
    assert bolt["scales"] == [2]
    assert turbo["shown"] is False                                    # dormant: no row
    # a later engine's figures reach the rules unchanged: the screens follow the numbers
    h2 = json.loads(json.dumps(h))
    h2["engine"]["standard"].update(max_factor=6, scales=[2, 4, 6])
    h2["engine"]["fast"].update(max_factor=4, max_mp=12.6, looks=["Light", "Default", "Strong"])
    h2["limits"]["max_output_mp"] = 240.0
    r2, b2 = logic("modeRules", "standard", h2), logic("modeRules", "fast", h2)
    assert r2["maxScale"] == 6 and r2["scales"] == [2, 4, 6] and r2["maxOutputMp"] == 240
    assert b2["maxScale"] == 4 and b2["maxMp"] == 12.6 and b2["looks"] == ["Light", "Default", "Strong"] and b2["scales"] == [2, 4]


def test_mode_rules_with_the_fields_absent_say_no_figure(logic):
    """Absent means unknown (plan 2.1 rule 3): no limit falls back to a constant. With no /health at all (the live
    window before the host hands it the endpoint) Bolt and Turbo have no row."""
    h = health("128gb")
    for k in ("standard",):
        h["engine"].pop(k)
    h.pop("limits")
    for k in ("max_mp", "max_factor", "looks"):
        h["engine"]["fast"].pop(k)
    redux, bolt = logic("modeRules", "standard", h), logic("modeRules", "fast", h)
    assert redux["shown"] is True and redux["available"] is True
    assert redux["looks"] == [] and redux["maxScale"] == 0 and redux["scales"] == [] and redux["maxOutputMp"] == 0
    assert bolt["shown"] is True and bolt["maxMp"] == 0 and bolt["maxScale"] == 0 and bolt["looks"] == [] and bolt["scales"] == []
    for hh in (None, {}, {"engine": {}}):
        for m in ("fast", "turbo"):
            r = logic("modeRules", m, hh)
            assert r["shown"] is False and r["maxMp"] == 0 and r["maxScale"] == 0 and r["looks"] == []
    # the unknown figures move nothing and refuse nothing (fitToMode, scaleReason, lookReason)
    s = logic("defaultSettings", {"scale": 4, "look": "Strong"})
    img = {"w": 3000, "h": 2000, "scales": {"2": {"ok": True, "finish": {"fast_refusal": None}}}}
    out = logic("fitToMode", s, "fast", img, bolt)
    assert out["settings"]["scale"] == 4 and out["settings"]["look"] == "Strong" and out["moved"] == []
    assert logic("scaleReason", 8, "fast", bolt, []) == "" and logic("lookReason", "Heavy", "fast", bolt) == ""
    assert logic("staysWords", 1, 4, "fast", bolt["maxMp"]) == "1 of 4 too large for Bolt stays in Redux."


# ------------------------------------------------------------------ the words built from the figures
def test_job_lines_and_limit_tips_are_built_from_the_services_figures(logic):
    h, ctl = health("128gb"), fixture("128gb")["controls"]
    choices = logic("scaleChoices", h, ctl, [])
    looks = logic("lookChoices", h, ctl)
    r, b = logic("modeRules", "standard", h), logic("modeRules", "fast", h)
    assert logic("jobLine", "standard", r, choices, looks) == "Finals. Every Look, 2" + X + " to 8" + X + "."
    assert logic("limitsLine", "standard", r, choices, looks) == "Redux makes every Look, 2" + X + " to 8" + X + "."
    assert logic("jobLine", "fast", b, choices, looks) == "Drafts. Light and Default, 2" + X + " only."
    assert logic("limitsLine", "fast", b, choices, looks) == "Bolt makes Light and Default at 2" + X + " only."
    t = logic("modeRules", "turbo", health("128gb", turbo=True))
    assert logic("limitsLine", "turbo", t, choices, looks) == "2" + X + " only. Default Look."
    # other figures, other words
    h2 = json.loads(json.dumps(h))
    h2["engine"]["standard"].update(max_factor=6, scales=[2, 4, 6])
    h2["engine"]["fast"].update(max_factor=4)
    c2 = logic("scaleChoices", h2, ctl, [])
    assert c2 == [2, 4, 6]
    assert logic("jobLine", "standard", logic("modeRules", "standard", h2), c2, looks) == "Finals. Every Look, 2" + X + " to 6" + X + "."
    assert logic("jobLine", "fast", logic("modeRules", "fast", h2), c2, looks) == "Drafts. Light and Default, 2" + X + " to 4" + X + "."
    # nothing known: the purpose alone, and no limits tooltip
    none = logic("modeRules", "standard", None)
    assert logic("jobLine", "standard", none, [], []) == "Finals."
    assert logic("limitsLine", "standard", none, [], []) == ""
    nb = logic("modeRules", "fast", {"engine": {"fast": {"available": True, "reason": None}}})
    assert logic("jobLine", "fast", nb, [], []) == "Drafts."
    assert logic("limitsLine", "fast", nb, [], []) == ""


def test_the_scale_and_look_choices_are_the_services(logic):
    h, ctl = health("128gb"), fixture("128gb")["controls"]
    assert logic("scaleChoices", h, ctl, []) == [2, 4, 6, 8]
    assert logic("lookChoices", h, ctl) == ["Light", "Default", "Strong", "Heavy", "Extreme"]
    # before /health: /api/controls, then the images' own per-scale plans (/api/inputs)
    assert logic("scaleChoices", None, {"scales": [2, 4]}, []) == [2, 4]
    assert logic("scaleChoices", None, None, [{"scales": {"2": {}, "6": {}, "4": {}}}]) == [2, 4, 6]
    assert logic("lookChoices", None, {"presets": [{"name": "Light"}, {"name": "Default"}]}) == ["Light", "Default"]
    # nothing has answered: the design's cells to draw (L.SCALES, L.LOOK_ORDER), and no limit is said from them: every
    # word reads what the service has said, which is then nothing
    assert logic("scaleChoices", None, None, []) == [2, 4, 6, 8]
    assert logic("lookChoices", None, None) == ["Light", "Default", "Strong", "Heavy", "Extreme"]
    assert logic("scalesSaid", None, None, []) == [] and logic("looksSaid", None, None) == []
    assert logic("scalesSaid", h, ctl, []) == [2, 4, 6, 8] and logic("looksSaid", h, ctl) == ["Light", "Default", "Strong", "Heavy", "Extreme"]
    assert logic("canGoUpTo", 1, logic("modeRules", "standard", None)["maxScale"]) == ""
    none = logic("modeRules", "standard", None)
    assert logic("canGoUpTo", 1, logic("reduxTop", none, [])) == ""
    assert logic("jobLine", "standard", none, [], []) == "Finals." and logic("limitsLine", "standard", none, [], []) == ""


def test_the_scale_lines_fact_comes_from_the_services_figures(logic):
    r = logic("modeRules", "standard", health("128gb"))
    assert logic("canGoUpTo", 1, r["maxScale"]) == "This image can go up to 8" + X + "."
    assert logic("canGoUpTo", 12, r["maxScale"]) == "All 12 can go up to 8" + X + "."
    assert logic("canGoUpTo", 3, 6) == "All 3 can go up to 6" + X + "."
    assert logic("canGoUpTo", 3, 0) == ""                                     # no figure, no claim
    b = logic("modeRules", "fast", health("128gb"))
    assert logic("reduxOnlyLine", "fast", b, [2, 4, 6, 8]) == "4" + X + " and above are Redux only."
    assert logic("reduxOnlyLine", "fast", dict(b, maxScale=4), [2, 4, 6, 8]) == "6" + X + " and above are Redux only."
    assert logic("reduxOnlyLine", "fast", dict(b, maxScale=0), [2, 4, 6, 8]) == ""
    assert logic("reduxOnlyLine", "standard", b, [2, 4, 6, 8]) == ""


# ------------------------------------------------------------------ 1.3 B: Bolt's memory refusal is a refusal
def test_a_bolt_refusal_for_memory_is_treated_like_size(logic):
    # re-based (tests/integrate_premises.py): Bolt's memory refusal is the 32 GB PC's, for 2x of a 2048 x 1280 image
    from tests import integrate_premises as P
    fx = fixture("64gb")
    mem = image(P.with_size(fixture("32gb"), "32gb", 0, P.SMALL_32), 0)
    ok, size = image(fx, 4), image(fx, 9)
    assert mem["scales"]["2"]["finish"]["fast_refusal"]["reason"] == "memory"
    assert size["scales"]["2"]["finish"]["fast_refusal"]["reason"] == "size"
    assert logic("refusesSize", mem, "fast") is True and logic("refusesSize", size, "fast") is True
    assert logic("refusesSize", ok, "fast") is False and logic("refusesSize", mem, "standard") is False
    assert logic("refusalOf", mem, "fast") == {"reason": "memory", "message": BOLT_MEMORY}
    rules = logic("modeRules", "fast", fx["health"])
    out = logic("fitToMode", logic("defaultSettings", None), "fast", mem, rules)
    assert out["staysRedux"] is True and out["settings"]["mode"] == "standard"
    # the row's line names the figure only when every refusal is for size (a memory refusal is not about megapixels)
    assert logic("staysFigure", [mem, ok, size], "fast", rules) == 0
    assert logic("staysFigure", [ok, size], "fast", rules) == 9.4
    assert logic("staysWords", 2, 4, "fast", 0) == "2 of 4 too large for Bolt stay in Redux."
    assert logic("staysWords", 1, 4, "fast", 9.4) == "1 of 4 over 9.4 MP stays in Redux."
    # the table's cell and the status row: the memory case in its own words, whatever word the session stored
    held = dict(mem, settings=logic("defaultSettings", None), limit="Over 9.4 MP: runs in Redux", limitMode="fast",
                limitSentence="Too large for Bolt, so it runs in Redux.")
    st = logic("statusOf", held, None)
    assert st["status"] == "limit" and st["word"] == "Runs in Redux"
    assert st["sentence"] == "Too large for Bolt on this computer: runs in Redux."
    by_size = dict(size, settings=logic("defaultSettings", None), limit="Over 9.4 MP: runs in Redux", limitMode="fast",
                   limitSentence="Too large for Bolt, so it runs in Redux.")
    st = logic("statusOf", by_size, None)
    assert st["word"] == "Over 9.4 MP: runs in Redux" and st["sentence"] == "Too large for Bolt, so it runs in Redux."
    assert logic("refusalMessages", [mem, ok, size], "fast") == [BOLT_MEMORY]


# ------------------------------------------------------------------ 1.3 A: the lighter supersample is said before the run
def test_a_ram_limited_plan_is_said_in_the_scale_line(logic):
    # re-based (tests/integrate_premises.py): on the 64 GB PC 2x is lightened for a 4600 x 2875 image
    from tests import integrate_premises as P
    fx = fixture("64gb")
    for i in (0, 1, 2):
        P.with_size(fx, "64gb", i, P.LIGHT)
    a, b, c = image(fx, 0), image(fx, 4), image(fx, 5)
    assert logic("lighterLine", [a]) == LIGHTER
    assert logic("lighterLine", [a, b, c]) == "1 of 3 uses a lighter setting to fit this computer's memory."
    assert logic("lighterLine", [a, dict(image(fx, 1))]) == "Both use a lighter setting to fit this computer's memory."
    assert logic("lighterLine", [a, image(fx, 1), image(fx, 2)]) == "All 3 use a lighter setting to fit this computer's memory."
    assert logic("lighterLine", [b, c]) == ""
    pc128 = fixture("128gb")
    assert logic("lighterLine", [image(pc128, i) for i in range(12)]) == ""
    # the flag is the service's: an older answer without it says nothing
    old = json.loads(json.dumps(a))
    for sc in old["scales"].values():
        sc.pop("ram_limited", None)
        sc["warnings"] = []
    assert logic("lighterLine", [old]) == ""


def test_the_record_says_a_lighter_setting_and_the_services_colour(logic):
    assert logic("lighterRecordRow", {"ram_limited": True}) == {"label": "Lighter setting", "value": "To fit this computer's memory"}
    assert logic("lighterRecordRow", {"ram_limited": False}) is None
    assert logic("lighterRecordRow", None) is None
    assert logic("savedColour", health("128gb")) == "Saved in sRGB"
    h = health("128gb")
    h["output"]["colour"] = "adobe"
    assert logic("savedColour", h) == "Saved in Adobe RGB"
    h.pop("output")
    assert logic("savedColour", h) == "" and logic("savedColour", None) == ""
    assert logic("colourName", "srgb") == "sRGB" and logic("colourName", "display-p3") == "Display P3"


# ------------------------------------------------------------------ Halo Reduction (beta)'s caveat from /api/controls
def test_the_halo_caveat_comes_from_the_controls_listing(logic):
    ctl = fixture("128gb")["controls"]
    assert logic("haloCaveatFrom", ctl) == 4
    assert logic("haloCaveatFrom", {"halo_reduction": {"key": "halo_reduction"}}) == 0
    assert logic("haloCaveatFrom", None) == 0
    assert logic("haloSentence", True, 0, 3, 2, 4) == "Softens light and dark outlines at edges."
    assert logic("haloSentence", True, 0, 3, 4, 4) == "May lighten thin dark lines from 4" + X + "."
    assert logic("haloSentence", True, 0, 3, 4, 6) == "Softens light and dark outlines at edges."
    assert logic("haloSentence", True, 0, 3, 8, 6) == "May lighten thin dark lines from 6" + X + "."
    assert logic("haloSentence", True, 0, 3, 8, 0) == "Softens light and dark outlines at edges."
    assert logic("haloSentence", True, 1, 3, 2, 4) == "On for 1 of the 3 checked images."
    assert logic("haloSentence", False, 0, 3, 4, 4) == "This engine can't reduce halos yet."
    assert logic("haloTip", 4, False, 3) == "Softens bright and dark outlines along edges. May lighten the sides of thin dark lines at 4" + X + "."
    assert logic("haloTip", 0, False, 3) == "Softens bright and dark outlines along edges."
    assert logic("haloTip", 4, True, 3).endswith(" A click turns it on for all 3.")


# ------------------------------------------------------------------ small cards: the service's message in the row's tooltip
def test_small_card_warnings_are_the_services_message(logic):
    fx = fixture("12gbcard")
    imgs = [image(fx, i) for i in (4, 5)]
    assert logic("cardWarnings", imgs) == [CARD_12]
    assert logic("cardWarnings", [image(fixture("64gb"), 4)]) == []
    assert logic("cardWarnings", [image(fixture("128gb"), 4)]) == []


# ------------------------------------------------------------------ the panel itself, on each machine
PANEL = '''
import QtQuick
import "logic.js" as L
Item {
    id: root
    width: 296; height: H
    property var svc: Service { fixture: FIX }
    property var s: Session { service: root.svc }
    property alias panel: p
    Panel { id: p; session: root.s; height: root.height }
    function statusWords(im) { var r = L.statusOf(im, null); return [im.id, r.word, r.sentence] }
    Component.onCompleted: s.loadFixture(FIX)
}
'''


def panel(qapp, fx, height=1000):
    fx = json.loads(json.dumps(fx))
    fx["media"] = {}
    engine, root, warnings = make(qapp, PANEL.replace("FIX", json.dumps(fx)).replace("H", str(height)), "wp2-panel-probe.qml")
    spin(qapp, 16)
    return root, warnings


def items(root):
    stack = list(root.childItems())
    while stack:
        it = stack.pop(0)
        stack.extend(it.childItems())
        yield it


def named(root, name):
    for it in items(root):
        if it.objectName() == name:
            return it
    return None


def row(root, mode):
    it = named(root, "modeRow_" + mode)
    return {"visible": it.isVisible(), "line": it.property("shownLine"), "jobLine": it.property("jobLine"),
            "limitsTip": it.property("limitsTip"), "jobTip": it.property("jobTip"), "tip": it.property("tip"),
            "time": it.property("time"), "error": it.property("error"), "dimmed": it.property("dimmed")}


def scale_line(root):
    slot = named(root, "panel_scaleLine")
    texts = [it for it in items(slot) if it.inherits("QQuickText") and it.isVisible()]
    return slot.property("text"), max(int(t.property("lineCount") or 0) for t in texts)


def check(root, ids):
    js(root, "s.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(ids))


def mid(i):
    return v6_screens.mid(i)


@pytest.mark.parametrize("machine", MACHINES)
def test_the_panels_figures_come_from_the_service_on_every_machine(qapp, machine):
    fx = fixture(machine)
    root, warnings = panel(qapp, fx)
    check(root, [mid(i) for i in range(12)])
    spin(qapp)
    redux, bolt = row(root, "standard"), row(root, "fast")
    assert redux["jobLine"] == "Finals. Every Look, 2" + X + " to 8" + X + "."
    assert redux["limitsTip"].startswith("Redux makes every Look, 2" + X + " to 8" + X + ".")
    assert bolt["jobLine"] == "Drafts. Light and Default, 2" + X + " only."
    text, lines = scale_line(root)
    assert lines <= 2, text
    if machine == "32gb":
        # every scale refused, in the planner's own count; no claim of what fits
        assert text == "2" + X + ", 4" + X + ", 6" + X + " and 8" + X + " would be too large for all 12."
        assert bolt["dimmed"] is True
    if machine == "12gbcard":
        assert CARD_12 in redux["tip"] and CARD_12 in bolt["tip"]
    else:
        assert "graphics memory, so it works in smaller pieces" not in (redux["tip"] or "") + (bolt["tip"] or "")
    assert not [w for w in warnings if "Panel.qml" in w or "logic.js" in w], warnings


def test_the_panel_says_the_lighter_setting_and_bolts_memory_refusal(qapp):
    # re-based (tests/integrate_premises.py): the lighter 2x on the 64 GB PC is a 4600 x 2875 image; Bolt's memory
    # refusal is the 32 GB PC's (2x of 2048 x 1280 and 1920 x 1080 there; 1200 x 750 runs in Bolt)
    from tests import integrate_premises as P
    fx = P.with_size(fixture("64gb"), "64gb", 0, P.LIGHT)
    root, warnings = panel(qapp, fx)
    check(root, [mid(0)])
    spin(qapp)
    text, lines = scale_line(root)
    assert text.startswith(LIGHTER) and lines <= 2, text
    check(root, [mid(i) for i in (0, 4, 5, 9)])
    spin(qapp)
    text, lines = scale_line(root)
    assert text.startswith("1 of 4 uses a lighter setting") and lines <= 2, text
    # Bolt chosen for the four: the two it refuses stay in Redux with the limit the session stores for them (as S13's
    # recording holds it: Session.edit skips an image whose settings do not change, so a refused image already in Redux
    # gets no limit word from setMode; reported to WP3)
    assert not [w for w in warnings if "Panel.qml" in w or "logic.js" in w], warnings
    fx = fixture("32gb")
    for i, size in ((0, P.SMALL_32), (9, (1920, 1080)), (4, P.BOLT_OK_32), (5, P.BOLT_OK_32)):
        P.with_size(fx, "32gb", i, size)
    fx["item_settings"] = {mid(i): {"mode": "fast", "scale": 2, "look": "Default"} for i in (4, 5)}
    fx["item_settings"].update({mid(i): {"mode": "standard", "scale": 2, "look": "Default", "limitMode": "fast",
                                         "limit": "Over 9.4 MP: runs in Redux", "limitSentence": "Too large for Bolt, so it runs in Redux."}
                                for i in (0, 9)})
    fx["scene"] = {"checked": [mid(i) for i in (0, 4, 5, 9)], "viewed": mid(0)}
    root, warnings = panel(qapp, fx)
    spin(qapp)
    bolt = row(root, "fast")
    assert bolt["line"] == "2 of 4 too large for Bolt stay in Redux.", bolt
    assert BOLT_MEMORY in bolt["tip"], bolt
    held = json.loads(js(root, "JSON.stringify(s.images.map(function (im) { return statusWords(im) }))"))
    held = {k: (w, t) for k, w, t in held}
    assert held[mid(0)] == ("Runs in Redux", "Too large for Bolt on this computer: runs in Redux.")
    assert held[mid(9)] == ("Runs in Redux", "Too large for Bolt on this computer: runs in Redux.")
    assert not [w for w in warnings if "Panel.qml" in w or "logic.js" in w], warnings


def test_the_panel_with_no_health_draws_no_figure(qapp):
    """The live window before the host hands it the endpoint has no /health: the panel's words name no limit."""
    fx = fixture("128gb")
    fx.pop("health")
    fx.pop("controls")
    root, warnings = panel(qapp, fx)
    check(root, [mid(0)])
    spin(qapp)
    redux = row(root, "standard")
    # the images' own per-scale plans (/api/inputs) still give the scales, so Redux's range is the service's; no answer
    # has said the Looks, so the line names none
    assert redux["jobLine"] == "Finals. 2" + X + " to 8" + X + "."
    assert row(root, "fast")["visible"] is False
    text, _ = scale_line(root)
    assert text == "6" + X + " and 8" + X + " would be too large for this image."     # the service's plans for it
    # an image the service plans at every scale: the largest it planned, never a constant
    fx2 = json.loads(json.dumps(fx))
    for sc in fx2["inputs"]["items"][0]["scales"].values():
        sc["ok"] = True
    root2, _w2 = panel(qapp, fx2)
    check(root2, [mid(0)])
    spin(qapp)
    assert scale_line(root2)[0] == "This image can go up to 8" + X + "."
    assert not [w for w in warnings if "Panel.qml" in w or "logic.js" in w], warnings
    # nothing has answered at all (no /health, no /api/controls, no plan for any image): the controls draw the design's
    # cells, and no word says a scale or a Look from them
    fx3 = json.loads(json.dumps(fx))
    for rec in fx3["inputs"]["items"]:
        rec["scales"] = {}
    root3, w3 = panel(qapp, fx3)
    check(root3, [mid(0)])
    spin(qapp)
    r3 = row(root3, "standard")
    assert r3["jobLine"] == "Finals." and r3["limitsTip"] == "", r3
    text3, _ = scale_line(root3)
    assert X not in text3, text3
    assert js(root3, "panel.scaleControl.cells.length") == 4                  # the design's cells, drawn
    assert not [w for w in w3 if "Panel.qml" in w or "logic.js" in w], w3


def test_the_panels_halo_caveat_and_record_colour_follow_the_service(qapp):
    fx = v6_screens.versions_fixture(2)
    fx["controls"]["halo_reduction"]["caveat_from_factor"] = 6
    fx["item_settings"] = {mid(0): {"scale": 4}}
    root, _w = panel(qapp, fx)
    js(root, "s.checkOnly(function (im) { return false })")
    js(root, 's.view("%s")' % mid(0))
    spin(qapp)
    rows = js(root, "JSON.stringify(panel.recordRows())")
    rows = json.loads(rows)
    assert {"label": "Colour", "value": "Saved in sRGB"} in rows
    assert not any(r["label"] == "Lighter setting" for r in rows)
    # the version's plan says it was lightened (WP3 copies it from the job item; read tolerantly). After the merge WP3 also
    # copies the item's plan onto the finished run (run.plan), which the record prefers while the run is shown, so both
    # carry the job item's plan as the service sends it.
    js(root, "s.images = s.images.map(function (im) { if (im.id !== '%s') return im; var o = Object.assign({}, im);"
             " o.versions = im.versions.map(function (v) { return Object.assign({}, v, { plan: { ram_limited: true } }) });"
             " if (im.run) o.run = Object.assign({}, im.run, { plan: { ram_limited: true } }); return o })" % mid(0))
    spin(qapp)
    rows = json.loads(js(root, "JSON.stringify(panel.recordRows())"))
    assert {"label": "Lighter setting", "value": "To fit this computer's memory"} in rows
    fx2 = v6_screens.versions_fixture(2)
    fx2["health"].pop("output")
    root2, _w2 = panel(qapp, fx2)
    js(root2, "s.checkOnly(function (im) { return false })")
    js(root2, 's.view("%s")' % mid(0))
    spin(qapp)
    rows = json.loads(js(root2, "JSON.stringify(panel.recordRows())"))
    assert not any(r["label"] == "Colour" for r in rows)
    # the halo caveat at the controls' own factor
    fh = fixture("128gb")
    fh["controls"]["halo_reduction"]["caveat_from_factor"] = 6
    fh["item_settings"] = {mid(i): {"scale": 4} for i in (4, 5)}
    root3, _w3 = panel(qapp, fh)
    check(root3, [mid(4), mid(5)])
    spin(qapp)
    assert js(root3, "panel.haloSentence") == "Softens light and dark outlines at edges."
    assert js(root3, "panel.haloTip").endswith("at 6" + X + ".")
    js(root3, "s.setScale(6)")
    spin(qapp)
    assert js(root3, "panel.haloSentence") == "May lighten thin dark lines from 6" + X + "."


# ------------------------------------------------------------------ the literal scan
# Figures in a person's words that stay in the two files, each with its reason; everything else with a figure fails.
ALLOWED = {
    # a colour space's name (the service's key "p3" or "display-p3" in the words people read)
    "Display P3": "a colour space's name",
    # the format names a person picks; /api/controls output_formats carries the same labels (WP4's dialog reads them)
    "PNG 8-bit": "a format's name", "PNG 16-bit": "a format's name", "TIFF 16-bit": "a format's name",
    "JPEG (quality 95)": "a format's name",
    # the sliders' worked examples: values a person can set, not limits
    "How much new detail is invented. Example: 50 adds new brick texture; 80 may add new joints.": "a slider's example",
    "How closely shapes, edges and layout follow your original. Example: 80 keeps every mullion where it is.": "a slider's example",
    # the window's own drawing: the canvas's tint keeps a 1 px edge (CanvasView/MaskTint draw it; no engine fact)
    "How strongly the tint covers the protected areas. Each area also keeps a 1 px edge.": "the window's own tint drawing",
    # the engine's fixed facts that no service field carries yet
    "Words added to what the engine is told about the image. Up to 400 characters.": "no /api/controls field for the prompt's length",
    "Each area's edge is softened by 4 px. The engine sets it.": "no /api/controls field for the protect feather",
}
# a figure a well or a record shows as its value ("value: \"4\""), by its file and figure
ALLOWED_VALUES = {("Panel.qml", "4"): "the Feathering well's value (engine/controls.py PROTECT_SAM feather)"}
FIGURE = re.compile(r"\d")
WORDY = re.compile(r"[A-Za-z×%]")
LITERAL = re.compile(r'"((?:[^"\\\n]|\\.)*)"')
# figures in code that feed a person's words: a limit set by hand, the scale cells written out, a default figure
CODE_FIGURES = [
    (re.compile(r'"Saved in sRGB"'), "the output colour as a constant"),
    (re.compile(r"\bCAP_MP\b"), "the output cap as a constant"),
    (re.compile(r"\bmaxScale:\s*[1-9]"), "a mode's largest scale as a constant"),
    (re.compile(r"\bmaxMp:\s*(?:[^,}]*\?\s*)?[1-9]"), "a mode's size figure as a constant"),
    (re.compile(r"\[\s*2\s*,\s*4\s*,\s*6\s*,\s*8\s*\]\s*\.(?:map|indexOf)"), "the scale cells written out"),
    (re.compile(r"\|\|\s*\[\s*\"Light\"\s*,\s*\"Default\"\s*\]"), "Bolt's Looks as a fallback"),
    (re.compile(r"\|\|\s*\"\d"), "a default figure for a word"),
    (re.compile(r"Number\([^()]*\)\s*\|\|\s*[1-9]"), "a figure's fallback"),
    (re.compile(r"\bTURBO_LIMITS\b"), "Turbo's limits as a constant"),
]
# figures in code that stay, by the code they are in, with their reason
CODE_REASONS = {"scale: Number(e.scale) || 2": "L.settingsOfEffective: the settings Use these settings gives when a record "
                                                "has no scale (a setting, never said as a limit)"}
# the two constants that remain on purpose: the design's cells before any answer, never said as a limit
CODE_ALLOWED = {"var SCALES = [2, 4, 6, 8]", "var LOOK_ORDER = [\"Light\", \"Default\", \"Strong\", \"Heavy\", \"Extreme\"]"}


def scan(paths):
    found = []
    for path in paths:
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("//")[0] if not line.lstrip().startswith("//") else ""
            if not code.strip():
                continue
            for m in LITERAL.finditer(code):
                s = m.group(1)
                if FIGURE.search(s) and WORDY.search(s) and s not in ALLOWED and not re.fullmatch(r"[\w./:-]*", s):
                    found.append(f"{path.name}:{n}: \"{s}\"")
                elif re.fullmatch(r"\d+(\.\d+)?", s) and re.search(r"\bvalue:\s*\"" + re.escape(s) + "\"", code) \
                        and (path.name, s) not in ALLOWED_VALUES:
                    found.append(f"{path.name}:{n}: a figure as a shown value: \"{s}\"")
            if any(code.strip().startswith(a) for a in CODE_ALLOWED):
                continue
            checked = code
            for frag in CODE_REASONS:
                checked = checked.replace(frag, "")
            for rx, why in CODE_FIGURES:
                if rx.search(checked):
                    found.append(f"{path.name}:{n}: {why}: {code.strip()[:90]}")
    return found


def test_no_limit_or_fact_figure_is_written_into_the_panel_or_the_rules():
    rows = scan([SCREENS / "Panel.qml", SCREENS / "logic.js"])
    assert rows == [], "\n".join(rows)


def test_the_literal_scan_finds_the_figures_v7_wrote_by_hand(tmp_path):
    """The scan is not vacuous: on the design of record's lines (6274f65c) it finds every row of plan 1.1 that is WP2's."""
    ref_lines = ["var CAP_MP = 150",
          '    if (mode === "standard") return { mode: mode, shown: true, looks: LOOK_ORDER.slice(),',
          "                                      maxScale: 8, maxMp: 0, reason: \"\" }",
          '             maxMp: mode === "fast" ? 9 : (Number(f.max_mp) || 0), reason: reason }',
          'var TURBO_LIMITS = "2× only. Default Look."',
          '        jobLine: modelData === "standard" ? "Finals. Every Look, 2× to 8×." : "Drafts. Light and Default, 2× only."',
          '        limitsTip: modelData === "standard" ? "Redux makes every Look, 2× to 8×." : "x"',
          '        return scope.length === 1 ? "This image can go up to 8×." : "x"',
          '        tightScale: c.tightScale || "4×"',
          '        : (haloAt4 ? "May lighten thin dark lines from 4×." : "x"))',
          '    rows.push({ label: "Colour", value: "Saved in sRGB" })',
          '                    cells: [2, 4, 6, 8].map(function (sc) {']
    p = tmp_path / "ref-lines.qml"
    p.write_text("\n".join(ref_lines), encoding="utf-8")
    rows = scan([p])
    assert len(rows) >= len(ref_lines) - 1, rows
    for frag in ("CAP_MP", "largest scale", "size figure", "Finals", "Redux makes", "go up to", "default figure", "from 4",
                 "scale cells", "Turbo's limits"):
        assert any(frag in r for r in rows), frag
    # "Saved in sRGB" carries no digit: its own test is the record's Colour row above
