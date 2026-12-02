"""WP3 of the early interface lane: the session model and the service client.

Session.qml and Service.qml run in a QML engine with no window and no service, on demo fixtures built with the real
64 GB PC with a 12 GB card; tools/early_wp3_screens.py MACHINES):

- the model copies of section 2.5: each run's and each version's `plan` and `engine` as the service gives them (null
  when it does not), and `firstStart` from /health engine.start.first_start (absent means unknown);
- the estimate digest's `modes[m].measured`, `modes[m].warnings` and `estimate.warnings`, with the fields present, absent
  and mixed;
- Service.qml's fixture estimator: its minutes and refusals are runner.estimate's for the same images on each machine,
  and its `measured` and `warnings` follow the contract's rule (2.3);
- Halo Reduction (beta) reaches a request only while /api/controls lists it, and its echo lands in the version;
- no request the window sends carries a field the service does not take: each body against the service's own handlers
  (their key sets read from service/runner.py and service/api.py, settings through engine/controls.py resolve).
"""
from __future__ import annotations

import ast
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCREENS = ROOT / "ui" / "qml" / "screens"
for p in (str(ROOT), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

pytest.importorskip("PySide6")

import early_wp3_screens as E  # noqa: E402
import v6_screens as V  # noqa: E402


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
    comp.setData(QByteArray(source.encode()), QUrl.fromLocalFile(str(SCREENS / "probe_wp3.qml")))
    obj = comp.create()
    assert obj is not None, comp.errorString()
    QQmlEngine.setObjectOwnership(obj, QQmlEngine.ObjectOwnership.CppOwnership)
    _alive.append((engine, comp, obj))
    return engine, obj


def spin(qapp, n=6):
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
    from PySide6.QtQml import QQmlExpression, QQmlEngine
    expr = QQmlExpression(QQmlEngine.contextForObject(obj), obj, code)
    value = expr.evaluate()
    if isinstance(value, tuple):
        value = None if value[1] else value[0]
    assert not expr.hasError(), expr.error().toString()
    return plain(value)


def session(qapp, fixture):
    src = ('import QtQuick\nimport "logic.js" as L\nQtObject {\nproperty var svc: Service { fixture: __FIXTURE__ }\nproperty var s: Session { service: svc }\n'
           'function refuses(id, mode) { return L.refusesSize(s.byId[id], mode) }\n'
           'Component.onCompleted: s.loadFixture(__FIXTURE__)\n}').replace("__FIXTURE__", json.dumps(fixture))
    engine, obj = make(qapp, src)
    spin(qapp)
    return engine, obj, obj.property("s"), obj.property("svc")


def settle_estimate(qapp, root, want_modes=("standard",)):
    for _ in range(40):
        spin(qapp)
        if js(root, "s.estimate !== null && " + " && ".join(f"s.estimate.modes.{m} !== undefined" for m in want_modes)):
            return js(root, "s.estimate")
    raise AssertionError("the estimate never settled")


mid = V.mid

# ------------------------------------------------------------------ the four machines' fixtures (the real planner)
ROWS = {"128gb": [(i, *V.IMAGES[i]) for i in range(4)], "64gb": [(i, *V.IMAGES[i]) for i in range(4)],
        "32gb": [(i, *V.IMAGES[i]) for i in range(4)], "12gbcard": [tuple(r) for r in E.PAUSED_ROWS[:4]]}
MACHINES = list(ROWS)


def machine_fixture(machine, settings=None, checked=None):
    f = E.machine_base(machine, ROWS[machine])
    f["item_settings"] = settings or {}
    f["scene"] = {"checked": checked if checked is not None else [mid(r[0]) for r in ROWS[machine]]}
    return f


def plain_fixture():
    """Four images with no contract fields at all (a recording of today's service)."""
    f = V.base([(n, w, h) for n, w, h in V.IMAGES[:4]])
    for it in f["inputs"]["items"]:
        for sc in it["scales"].values():
            sc.pop("warnings", None)
            sc.pop("ram_limited", None)
    f["health"]["engine"].pop("start", None)
    for p in f["health"]["engine"]["memory"]["profiles"]:
        p.pop("measured", None)
    f["scene"] = {"checked": [mid(i) for i in range(4)]}
    return f


def union(lists):
    out, seen = [], set()
    for ws in lists:
        for w in ws or []:
            k = (w.get("code"), tuple(w.get("gpus") or []), w.get("message"))
            if k not in seen:
                seen.add(k)
                out.append(w)
    return out


def contract_modes(fx, body):
    """
    mode_facts states it): measured only when the mode is available with minutes, every card's profile is measured and
    the speed port is off; warnings, the union of the scales[s].warnings of the images the mode takes."""
    eng = fx["health"]["engine"]
    profiles = (eng.get("memory") or {}).get("profiles") or []
    cards_measured = bool(profiles) and all(p.get("measured") is True for p in profiles) and not (eng.get("speed_port") or {}).get("on")
    items = {it["id"]: it for it in fx["inputs"]["items"]}
    scale = str(body["settings"].get("scale", 2))
    warned = {"standard": [], "fast": []}
    for m in body["media_ids"]:
        sc = (items.get(m) or {}).get("scales", {}).get(scale)
        if not sc or not sc.get("ok"):
            continue
        warned["standard"].append(sc.get("warnings") or [])
        fin = sc.get("finish") or {}
        if fin.get("fast") and not fin.get("fast_refusal"):
            warned["fast"].append(sc.get("warnings") or [])
    out = {}
    for k in ("standard", "fast"):
        available = k == "standard" or bool((eng.get("fast") or {}).get("available"))
        out[k] = {"measured": bool(available and warned[k] and cards_measured), "warnings": union(warned[k])}
    out["turbo"] = {"measured": False, "warnings": []}
    return out


class _MachineRunner:
    """runner.estimate on a stub runner for a machine: the real planner at the machine's cap, its cards, its finish
    factors and its memory profiles (memory_info, for a service that reads them)."""
    def __init__(self, fx, machine):
        from service import engine_options
        self._eo, self.machine = engine_options, machine
        self.items = {it["id"]: it for it in fx["inputs"]["items"]}
        self.media = self
        self.settings = self

    def get(self, key=None):
        if key is None:
            return {"ram_cap_gb": E.MACHINES[self.machine]["cap"], "gpus": list(range(len(E.MACHINES[self.machine]["cards"])))}
        it = self.items[key]
        return {"width": it["width"], "height": it["height"]}

    def fast_info(self):
        return {"available": True, "reason": None, "message": None}

    def turbo_info(self):
        # Turbo is offered, so the estimate has its row too; the service's own answer, file read
        return self._eo.turbo_info(True)

    def finish_info(self, minutes, plan=None):
        return self._eo.finish_info(minutes, False, True, plan=plan, cards=E.machine_cards_split(self.machine))

    def memory_info(self):
        return {"requested": "auto", "profiles": E.machine_profiles(self.machine), "system": None}

    def estimate(self, body):
        from service.runner import Runner
        return Runner.estimate(self, json.loads(json.dumps(body)))


# ================================================================== 2.5: the model's copies
def test_run_and_version_keep_the_services_plan_and_engine_as_given(qapp):
    """im.run.plan and im.run.engine, and each version's plan and engine, are the service's own objects; null when the
    service does not send them (never a default engine)."""
    fx = machine_fixture("64gb")
    engine, root, s, svc = session(qapp, fx)
    plan = {"ok": True, "factor": 2, "output_size": [7680, 4800], "ram_limited": True,
            "stages": [{"index": 0, "factor": 2.0, "supersample": 1.5, "minutes": 14.2}], "minutes": 14.2}
    eng = {"id": "classic", "label": "Classic engine"}
    eff = json.dumps(V.effective())
    item = lambda iid, m, state, extra: json.dumps(dict({"id": iid, "media_id": m, "state": state, "progress": 1 if state == "done" else 0.3,
                                                         "effective": json.loads(eff), "run": {"mode": "standard", "cards": [0]},
                                                         "timings": {"started": "2026-11-20T21:00:00", "finished": "2026-11-20T21:20:00"} if state == "done" else {}}, **extra))
    js(root, 's.mergeJob({ id: "j1", created: "2026-11-20T21:00:00", items: [%s] })' % item("i001", mid(0), "running", {"plan": plan, "engine": eng}))
    assert js(root, f's.byId["{mid(0)}"].run.plan') == plan
    assert js(root, f's.byId["{mid(0)}"].run.engine') == eng
    js(root, 's.mergeJob({ id: "j1", created: "2026-11-20T21:00:00", items: [%s] })' % item("i001", mid(0), "done", {"plan": plan, "engine": eng}))
    v = js(root, f's.byId["{mid(0)}"].versions[s.byId["{mid(0)}"].versions.length - 1]')
    assert v["plan"] == plan and v["plan"]["ram_limited"] is True and v["engine"] == eng
    # a service that does not send them: null, never a stand-in
    js(root, 's.mergeJob({ id: "j2", created: "2026-11-20T21:30:00", items: [%s] })' % item("i001", mid(1), "done", {}))
    assert js(root, f's.byId["{mid(1)}"].run.plan') is None and js(root, f's.byId["{mid(1)}"].run.engine') is None
    v = js(root, f's.byId["{mid(1)}"].versions[0]')
    assert v["plan"] is None and v["engine"] is None
    # the outputSize and the parts' minutes still come from the same plan, as before
    assert js(root, f's.byId["{mid(0)}"].run.outputSize') == [7680, 4800]


@pytest.mark.parametrize("value,scene,want", [(True, None, True), (False, None, False), (None, None, False), (False, True, True)])
def test_first_start_comes_from_the_health_answer(qapp, value, scene, want):
    """
    flag still says it."""
    fx = machine_fixture("64gb")
    if value is None:
        fx["health"]["engine"].pop("start", None)
    else:
        fx["health"]["engine"]["start"]["first_start"] = value
    if scene:
        fx["scene"]["firstStart"] = True
    engine, root, s, svc = session(qapp, fx)
    assert js(root, "s.firstStart") is want


def test_first_start_follows_each_live_answer_and_an_answer_that_does_not_say_leaves_it(qapp):
    fx = machine_fixture("12gbcard")
    engine, root, s, svc = session(qapp, fx)
    assert js(root, "s.firstStart") is False

    def answer(first):
        f = json.loads(json.dumps(fx))
        if first is None:
            f["health"]["engine"].pop("start", None)
        else:
            f["health"]["engine"]["start"]["first_start"] = first
        js(root, "svc.fixture = %s" % json.dumps(f))
        js(root, "s.poll()")
        spin(qapp)
        return js(root, "s.firstStart")
    assert answer(True) is True                 # this state folder has no engine start recorded
    assert answer(None) is True                 # an answer that does not say: unknown, left as it was
    assert answer(False) is False               # the service recorded the first successful start


# ================================================================== 2.5: the estimate digest
@pytest.mark.parametrize("machine", MACHINES)
def test_the_digest_carries_each_modes_measured_and_warnings_on_each_machine(qapp, machine):
    """The batch as set and each mode's row carry the service's measured and warnings for the answers whose minutes they
    add (the estimate the cost band, the mode rows and the Upscale dialog read)."""
    fx = machine_fixture(machine)
    if machine == "64gb":
        # re-based (tests/integrate_premises.py): 2x on the 64 GB PC is lightened for a 4600 x 2875 image
        from tests import integrate_premises as P
        P.with_size(fx, "64gb", 0, P.LIGHT)
    engine, root, s, svc = session(qapp, fx)
    est = settle_estimate(qapp, root, ("standard", "fast"))
    body = {"media_ids": [mid(r[0]) for r in ROWS[machine]], "settings": {"scale": 2}}
    want = contract_modes(fx, body)
    if machine == "32gb":
        assert est["known"] is False and est["warnings"] == []
        assert "measured" not in est and "measured" not in est["modes"]["standard"]
        assert est["modes"]["standard"]["warnings"] == [] and est["modes"]["standard"]["counted"] == 0
        return
    assert est["known"] is True
    assert est["modes"]["standard"]["measured"] is want["standard"]["measured"]
    assert est["modes"]["standard"]["warnings"] == want["standard"]["warnings"]
    # Bolt's row: Bolt's answer for the images the window sends it, then Redux's for the ones the window keeps in
    # Redux as too large for Bolt (L.refusesSize: today a size refusal only; WP2 adds the memory one, 1.3 B), each
    # added only when it has minutes
    stays = [m for m in body["media_ids"] if js(root, f'refuses("{m}", "fast")')]
    takes = [m for m in body["media_ids"] if m not in stays]
    def minutes(ids, mode):
        return js(root, "svc.estimateAnswer(svc.fixture, %s).modes.%s.minutes" % (json.dumps(dict(body, media_ids=ids)), mode))
    folded = []
    if takes and minutes(takes, "fast") is not None:
        folded.append(contract_modes(fx, dict(body, media_ids=takes))["fast"])
    if stays and minutes(stays, "standard") is not None:
        folded.append(contract_modes(fx, dict(body, media_ids=stays))["standard"])
    assert est["modes"]["fast"]["warnings"] == union([f["warnings"] for f in folded]), machine
    if folded:
        assert est["modes"]["fast"]["measured"] is all(f["measured"] for f in folded), machine
    else:
        assert "measured" not in est["modes"]["fast"], machine     # no answer with minutes: nothing is said measured
    assert est["measured"] is want["standard"]["measured"]              # the batch as set: all four in Redux
    assert est["warnings"] == want["standard"]["warnings"]
    if machine == "12gbcard":
        small = [w for w in est["warnings"] if w["code"] == "small_card"]
        assert len(small) == 1 and small[0]["gpus"] == [0] and small[0]["message"].startswith("GPU 1 has 12 GB of graphics memory")
        assert est["measured"] is False
    if machine == "64gb":
        assert [w["code"] for w in est["warnings"]] == ["ram_limited"]   # 4600 x 2875 at 2x fits 59.0 GB only lighter
        assert est["warnings"][0]["message"] == "Uses a lighter setting to fit this computer's memory."
        assert est["measured"] is True
    if machine == "128gb":
        assert est["warnings"] == [] and est["measured"] is True


STRIP_SERVICE = """QtObject {
    property bool fixtureMode: true
    property bool connected: true
    property var fixture: __FIXTURE__
    property var stripIds: __STRIP__
    property var sent: []
    property var real: Service { fixture: __FIXTURE__ }
    function mediaUrl(p) { return "" }
    function get(path, cb, o) { var a = real.fixtureAnswer("GET", path, null); Qt.callLater(function () { if (cb) cb(a === null ? { code: "not_recorded" } : null, a, 200) }) }
    function del(path, cb, o) { }
    function post(path, body, cb, o) {
        sent = sent.concat([{ path: path, body: body }])
        var a = real.fixtureAnswer("POST", path, body)
        if (path === "/api/estimate" && body.media_ids.some(function (m) { return stripIds.indexOf(m) >= 0 }))
            for (var k in a.modes) { delete a.modes[k].measured; delete a.modes[k].warnings }
        Qt.callLater(function () { if (cb) cb(null, a, 200) })
    }
}
"""


def stripped_session(qapp, fixture, strip_ids):
    """A session on a stand-in client: Service.qml's own fixture answers, with measured and warnings taken out of every
    estimate that asks about one of strip_ids (a service that does not send them)."""
    stub = STRIP_SERVICE.replace("__FIXTURE__", json.dumps(fixture)).replace("__STRIP__", json.dumps(strip_ids))
    src = ('import QtQuick\nQtObject {\nproperty var svc: ' + stub +
           '\nproperty var s: Session { service: svc }\nComponent.onCompleted: s.loadFixture(svc.fixture)\n}')
    engine, obj = make(qapp, src)
    spin(qapp)
    return engine, obj


def test_absent_fields_leave_measured_out_and_warnings_empty(qapp):
    """Today's service sends neither: the digest says nothing measured (the key is left out) and no warnings."""
    fx = plain_fixture()
    engine, root = stripped_session(qapp, fx, [mid(i) for i in range(4)])
    est = settle_estimate(qapp, root, ("standard", "fast"))
    assert "measured" not in est and est["warnings"] == []
    for m in ("standard", "fast"):
        assert "measured" not in est["modes"][m] and est["modes"][m]["warnings"] == []
    assert est["known"] is True and est["minutes"] > 0                    # the minutes are as before


def test_a_row_that_adds_an_answer_without_the_field_is_not_said_measured(qapp):
    """Three images in Bolt and one too large for it (it runs in Redux): the Bolt row adds Bolt's answer (measured) and
    Redux's for the fourth; when that one does not say, the row is not measured; a row whose only answer does not say
    leaves the key out."""
    sizes = [(3840, 2400), (3840, 2399), (3000, 2000), (4000, 2500)]
    rows = [(i, V.IMAGES[i][0], w, h) for i, (w, h) in enumerate(sizes)]
    fx = E.machine_base("128gb", rows)
    fx["item_settings"] = {mid(i): {"mode": "fast"} for i in range(3)}
    fx["item_settings"][mid(3)] = {"mode": "standard", "limit": "Runs in Redux", "limitMode": "fast"}
    fx["scene"] = {"checked": [mid(i) for i in range(4)]}
    assert fx["inputs"]["items"][3]["scales"]["2"]["finish"].get("fast_refusal")      # the planner refuses it for Bolt
    engine, root = stripped_session(qapp, fx, [mid(3)])
    est = settle_estimate(qapp, root, ("standard", "fast"))
    assert est["modes"]["fast"]["measured"] is False                     # Bolt's answer true, the Redux stay's silent
    assert "measured" not in est["modes"]["standard"]                    # one answer, for all four, that does not say
    assert est["measured"] is False                                      # the batch: Bolt's three true, the fourth silent
    engine, root = stripped_session(qapp, fx, [])
    est = settle_estimate(qapp, root, ("standard", "fast"))
    assert est["modes"]["fast"]["measured"] is True and est["modes"]["standard"]["measured"] is True and est["measured"] is True


def test_warnings_are_each_said_once_in_the_order_first_seen(qapp):
    fx = machine_fixture("12gbcard")
    engine, root, s, svc = session(qapp, fx)
    merged = js(root, "s.addWarnings([{ code: 'a', gpus: [0], message: 'x' }], [{ code: 'a', gpus: [0], message: 'x' }, "
                      "{ code: 'a', gpus: [1], message: 'x' }, { code: 'b', gpus: [], message: 'y' }, { code: 'a', gpus: [0], message: 'x' }])")
    assert [(w["code"], w["gpus"]) for w in merged] == [("a", [0]), ("a", [1]), ("b", [])]


# ================================================================== the fixture estimator mirrors the service
CHOICES = {"128gb": ([0], [0, 1], [0, 1, 2, 3], [3]), "64gb": ([0], [0, 1, 2, 3], [3]), "32gb": ([0], [0, 1, 2, 3]),
           "12gbcard": ([0], [0, 1], [0, 1, 2, 3])}


@pytest.mark.parametrize("machine", MACHINES)
def test_the_fixture_estimator_is_the_services_own_on_each_machine(qapp, machine):
    """Service.qml answers /api/estimate from a recording by runner.estimate's rule on each machine (minutes, refusals),
    and its measured and warnings follow the contract's rule (2.3); where this tree's service sends them too (after the
    merge with WP1), the two are equal."""
    fx = machine_fixture(machine)
    engine, root, s, svc = session(qapp, fx)
    runner = _MachineRunner(fx, machine)
    for scale in (2, 4):
        for chosen in CHOICES[machine]:
            body = {"media_ids": [mid(ROWS[machine][i][0]) for i in chosen], "settings": {"scale": scale, "preset": "Default"}}
            got = js(root, "svc.estimateAnswer(svc.fixture, %s)" % json.dumps(body))
            want = runner.estimate(body)
            rule = contract_modes(fx, body)
            for mode in ("standard", "fast"):
                assert got["modes"][mode]["minutes"] == want["modes"][mode]["minutes"], (machine, chosen, scale, mode)
                assert [r["media_id"] for r in got["modes"][mode]["refused"]] == [r["media_id"] for r in want["modes"][mode]["refused"]]
            for mode in ("standard", "fast", "turbo"):
                assert got["modes"][mode]["measured"] is rule[mode]["measured"], (machine, chosen, scale, mode)
                assert got["modes"][mode]["warnings"] == rule[mode]["warnings"], (machine, chosen, scale, mode)
                if "measured" in want["modes"][mode]:          # the service's own fields, once WP1's are merged
                    assert got["modes"][mode]["measured"] == want["modes"][mode]["measured"], (machine, chosen, scale, mode)
                    assert got["modes"][mode]["warnings"] == want["modes"][mode]["warnings"], (machine, chosen, scale, mode)


def test_the_estimators_rule_matches_wp1s_mode_facts_where_it_exists(qapp):
    """service/ui_facts.py mode_facts (WP1) and the fixture estimator say the same measured and warnings for the same
    images (skipped on a tree without WP1's module)."""
    if importlib.util.find_spec("service.ui_facts") is None:
        pytest.skip("service/ui_facts.py is WP1's; this tree does not have it yet")
    from service import ui_facts
    if not hasattr(ui_facts, "mode_facts"):
        pytest.skip("service/ui_facts.py has no mode_facts")
    for machine in MACHINES:
        fx = machine_fixture(machine)
        engine, root, s, svc = session(qapp, fx)
        body = {"media_ids": [mid(r[0]) for r in ROWS[machine]], "settings": {"scale": 2}}
        got = js(root, "svc.estimateAnswer(svc.fixture, %s)" % json.dumps(body))
        items = {it["id"]: it for it in fx["inputs"]["items"]}
        lists = {"standard": [], "fast": []}
        for m in body["media_ids"]:
            sc = items[m]["scales"]["2"]
            if sc["ok"]:
                lists["standard"].append(sc["warnings"])
                if (sc.get("finish") or {}).get("fast") and not sc["finish"].get("fast_refusal"):
                    lists["fast"].append(sc["warnings"])
        for mode in ("standard", "fast"):
            facts = ui_facts.mode_facts(True, got["modes"][mode]["minutes"], lists[mode], E.machine_profiles(machine))
            assert got["modes"][mode]["measured"] == facts["measured"] and got["modes"][mode]["warnings"] == facts["warnings"], (machine, mode)


# ================================================================== the requests: Halo Reduction (beta) and listed fields
def handler_keys(path, func):
    """The body keys a service handler takes: the set literal it subtracts from the body's keys (`set(b) - {...}`)."""
    tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == func:
            for sub in ast.walk(node):
                if (isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.Sub) and isinstance(sub.right, ast.Set)
                        and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in sub.right.elts)):
                    return {e.value for e in sub.right.elts}
    raise AssertionError(f"{path} {func}: no set of body keys found")


def route_keys():
    from service.settings import API_KEYS
    return [(r"^/api/jobs$", handler_keys("service/runner.py", "create_job")),
            (r"^/api/estimate$", handler_keys("service/runner.py", "estimate")),
            (r"^/api/jobs/[^/]+/items/[^/]+/requeue$", handler_keys("service/api.py", "r_item_requeue")),
            (r"^/api/items/settings$", handler_keys("service/api.py", "r_items_settings")),
            (r"^/api/mask-preview$", handler_keys("service/api.py", "r_mask_preview")),
            (r"^/api/settings$", set(API_KEYS)),
            (r"^/api/inputs$", {"paths"}),                                       # r_inputs_post reads b['paths'] only
            # these handlers read no body: the window sends an empty one
            (r"^/api/(pause|resume)$", set()), (r"^/api/jobs/[^/]+/cancel$", set()), (r"^/api/jobs/[^/]+/items/[^/]+/stop$", set())]


def check_request(req, listed):
    """One request against the service's own rules: its route's keys, and its settings through controls.resolve; halo
    only while listed, and only as true."""
    import re
    from engine import controls
    rules = route_keys()
    keys = next((k for rx, k in rules if re.match(rx, req["path"].split("?")[0])), None)
    assert keys is not None, f"a request to a route this test does not know: {req['path']}"
    body = req["body"] or {}
    assert set(body) <= keys, (req["path"], sorted(set(body) - keys))
    st = body.get("settings")
    if isinstance(st, dict):
        st = dict(st)
        halo = st.pop("halo_reduction", None)
        assert halo in (None, True), req
        assert halo is None or listed, f"halo_reduction sent while the service does not list it: {req}"
        controls.resolve(st)                                  # raises on a setting the service does not know
    if "items" in body:
        assert all(set(i) == {"job_id", "item_id"} for i in body["items"]), body["items"]
    return st


def drive_every_request(qapp, root, fx_ids):
    """Every request the session makes, on a fixture: the estimate, a start, a queued image's change, the recoveries
    (less memory, one card, 2x), Queue again, Pause, Resume, Stop this image, Stop batch and the mask preview."""
    a, b, c = fx_ids[:3]
    js(root, "s.checkAll(true)")
    spin(qapp, 30)
    js(root, 's.startGroups("Projects\\\\Enhanced", true, true, false)')
    spin(qapp, 10)
    before_runs = int(js(root, "svc.sent.length"))          # the requests made with the images' own settings
    eff = json.dumps(V.effective())
    js(root, 's.mergeJob({ id: "jq1", created: "2026-11-20T22:00:00", items: [{ id: "i001", media_id: "%s", state: "queued", effective: %s, run: { mode: "standard", cards: [] } }] })' % (a, eff))
    js(root, 's.mergeJob({ id: "jf1", created: "2026-11-20T22:00:01", items: [{ id: "i001", media_id: "%s", state: "failed", effective: %s, run: { mode: "standard", cards: [1] }, '
             'error: { code: "out_of_memory", message: "GPU 2 ran out of graphics memory during the detail pass." } }] })' % (b, eff))
    js(root, 's.mergeJob({ id: "jr1", created: "2026-11-20T22:00:02", items: [{ id: "i001", media_id: "%s", state: "running", progress: 0.3, effective: %s, run: { mode: "standard", cards: [0] } }] })' % (c, eff))
    js(root, f's.checkOnly(function (im) {{ return im.id === "{a}" }}); s.setLook("Light")')
    spin(qapp, 10)
    for how in ("memory", "one", "two"):
        js(root, f's.retry("{b}", "{how}")')
        spin(qapp, 10)
    js(root, f's.queueAgain("{b}")')
    js(root, "s.pause()")
    spin(qapp, 6)
    js(root, "s.resume()")
    js(root, f's.stopImage("{c}")')
    js(root, "s.stopBatch()")
    js(root, f's.previewMask("{a}")')
    spin(qapp, 20)
    return js(root, "svc.sent"), before_runs


@pytest.mark.parametrize("machine", MACHINES)
@pytest.mark.parametrize("listed", [False, True])
def test_no_request_carries_a_field_the_service_does_not_take(qapp, machine, listed):
    """Every body the window sends is one the service's handler takes (its keys read from the service's source) and
    every settings object passes engine/controls.py resolve; Halo Reduction (beta) only while /api/controls lists it."""
    fx = machine_fixture(machine, settings={mid(r[0]): {"haloReduction": True} for r in ROWS[machine][:2]})
    if listed:
        fx["controls"] = {"halo_reduction": {"key": "halo_reduction", "label": "Halo Reduction (beta)", "default": False, "caveat_from_factor": 4}}
    else:
        fx.pop("controls", None)
    engine, root, s, svc = session(qapp, fx)
    sent, before_runs = drive_every_request(qapp, root, [mid(r[0]) for r in ROWS[machine]])
    paths = {r["path"].split("?")[0] for r in sent}
    for want in ("/api/estimate", "/api/items/settings", "/api/settings", "/api/pause", "/api/resume", "/api/mask-preview"):
        assert want in paths, (machine, want, sorted(paths))
    assert any(p.endswith("/requeue") for p in paths) and any(p.endswith("/stop") for p in paths) and any(p.endswith("/cancel") for p in paths)
    for req in sent:
        check_request(req, listed)
    # a request about images (a start, an estimate) carries Halo Reduction (beta) exactly when it is listed and its
    # images have it on; a group never mixes images with it on and off (checked up to the recorded runs below, which
    # give the images their jobs' effective settings, as the service's records do)
    halo_ids = {mid(r[0]) for r in ROWS[machine][:2]}
    about = [r["body"] for r in sent[:before_runs] if isinstance((r["body"] or {}).get("media_ids"), list) and isinstance(r["body"].get("settings"), dict)]
    for body in about:
        carries = bool(body["settings"].get("halo_reduction"))
        assert carries is (listed and bool(set(body["media_ids"]) & halo_ids)), body
        assert not (carries and set(body["media_ids"]) - halo_ids), "a halo group holds an image with it off"
    jobs = [r["body"] for r in sent if r["path"] == "/api/jobs"]
    if machine == "32gb":
        assert jobs == []                                    # every image refused at this cap: nothing can start
    else:
        assert jobs, "the start posted no job"
        assert any(set(b["media_ids"]) & halo_ids for b in jobs) and any(set(b["media_ids"]) - halo_ids for b in jobs)


def test_the_halo_echo_lands_in_the_version_and_its_settings(qapp):
    """A run made with Halo Reduction (beta): the service echoes effective.halo_reduction, the version keeps it, and Use
    these settings reads it back; a run without it has no key and reads off."""
    fx = machine_fixture("64gb")
    fx["controls"] = {"halo_reduction": {"key": "halo_reduction", "label": "Halo Reduction (beta)", "default": False}}
    engine, root, s, svc = session(qapp, fx)
    on = dict(V.effective(), halo_reduction=True)
    off = V.effective()
    for m, eff in ((mid(0), on), (mid(1), off)):
        js(root, 's.mergeJob({ id: "jh%s", created: "2026-11-20T21:00:00", items: [{ id: "i001", media_id: "%s", state: "done", progress: 1, '
                 'effective: %s, run: { mode: "standard", cards: [0] }, timings: { started: "2026-11-20T21:00:00", finished: "2026-11-20T21:20:00" } }] })'
           % (m[-2:], m, json.dumps(eff)))
    assert js(root, f's.byId["{mid(0)}"].versions[0].effective.halo_reduction') is True
    assert js(root, f'"halo_reduction" in s.byId["{mid(1)}"].versions[0].effective') is False
    assert js(root, f's.byId["{mid(0)}"].run.effective.halo_reduction') is True


def test_requests_are_kept_from_the_live_service_only_when_a_walk_asks(qapp):
    """Service.keepSent (the live walks' record of requests): off, a request to the live service is not kept; on, it is,
    as asked. No endpoint is given, so nothing reaches the network (each request ends as not connected)."""
    engine, obj = make(qapp, 'import QtQuick\nQtObject {\nproperty var svc: Service { }\n}')
    assert js(obj, "svc.fixtureMode") is False and js(obj, "svc.keepSent") is False
    js(obj, 'svc.post("/api/pause", {}, null, { quiet: true })')
    assert js(obj, "svc.sent.length") == 0
    js(obj, "svc.keepSent = true")
    js(obj, 'svc.post("/api/estimate", { media_ids: ["m1"], settings: { scale: 2 } }, null, { quiet: true })')
    js(obj, 'svc.get("/health", null, { quiet: true })')                    # a GET is never kept
    assert js(obj, "svc.sent") == [{"method": "POST", "path": "/api/estimate", "body": {"media_ids": ["m1"], "settings": {"scale": 2}}}]
