"""Drive the real v6 window through one of WP2's walks and print what it found as JSON.

    python -B tests/qa/early_wp2_drive.py <scenario> <state_dir>       prints FOUND <json> and exits 0

Scenarios (each on the machine the environment injects: ENHANCER_TEST_RAM_GB, CU_FAKE_GPUS, CU_FAKE_GPU_NAME,
CU_FAKE_GPU_MEM_GB, CU_FAKE_VRAM_FREE; tests/test_early_wp2_live.py sets them):
- mode_rows: images added and all checked; each mode row's job line, limits, tooltip and time, the scale line and the
  cost band, beside the service's own /health, /api/inputs and /api/estimate answers for the same images.
- bolt_memory (64 GB PC): a 3840 x 2400 picture, which the planner lightens for memory so Bolt refuses it for memory,
  and a 3000 x 2000 one Bolt makes; Bolt chosen for both: the row's line names no size figure, its tooltip carries the
  service's own sentence, the table's cell and the band's tooltip say what they say (the band is WP5's).
- ram_limited (64 GB PC): the 3840 x 2400 picture at 2x: the scale line says the service's note before the run; then it
  runs on the fake engine and the record after it says the lighter setting when the job item's plan says ram_limited
  (WP3 copies the plan onto the version).
- small_card (64 GB PC with a 12 GB card): the mode rows' tooltips carry the service's card message.
- modes_32gb (32 GB PC): every scale of every image refused by the planner, in its own words; nothing can start.

graphics card. Dry run: with V6_EARLY_FIXTURE=<fixture.json> (tools/early_wp2_screens.py --fixture STATE OUT) the host
plays that recording (--state-fixture) and starts no service and no engine; the scenario then reads the recording's
images instead of adding pictures, and lists in "needs_live" each finding that needs the live service.
Shots: with V6_EARLY_SHOTS=<dir>, <scenario>-<shot>-<W>x<H>-<pct>.png and the window's zone report (.json) at 1920 x 1080
and 1280 x 800, at the process scale (QT_SCALE_FACTOR, which tests/test_early_wp2_live.py sets from V6_EARLY_SCALE).

Harness copied from tests/qa/drive_v6.py (not imported, as the plan asks).
"""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

SCENARIO, STATE = sys.argv[1], Path(sys.argv[2])
STATE.mkdir(parents=True, exist_ok=True)
FIXTURE = os.environ.get("V6_EARLY_FIXTURE", "")
DRY = bool(FIXTURE)
SHOTS = os.environ.get("V6_EARLY_SHOTS", "")
SIZES = [(1920, 1080), (1280, 800)]

from PySide6 import QtQml, QtWidgets                      # noqa: E402
from PySide6.QtCore import QPoint, Qt, QTimer             # noqa: E402
from PySide6.QtQml import QQmlExpression                  # noqa: E402
from PySide6.QtTest import QTest                          # noqa: E402

from host import app as host                              # noqa: E402

engines = []
found = {"scenario": SCENARIO, "mode": "dry run on a fixture (no service)" if DRY else "live (demo service, fake engine)",
         "needs_live": [], "targets": {}}


class CapturedEngine(QtQml.QQmlApplicationEngine):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        engines.append(self)


def window():
    return engines[0].rootObjects()[0]


def js(code):
    expr = QQmlExpression(QtQml.QQmlEngine.contextForObject(window()), window(), code)
    value = expr.evaluate()
    if isinstance(value, tuple):
        value = None if value[1] else value[0]
    if hasattr(value, "toVariant"):
        value = value.toVariant()
    if expr.hasError():
        raise RuntimeError(f"{code[:70]}: {expr.error().toString()}")
    return value


def jsj(code):
    """A QML value as plain Python, through JSON (no item wrappers cross)."""
    v = js(f"JSON.stringify({code})")
    return json.loads(v) if v not in (None, "") else None


def bridge():
    return engines[0].rootContext().contextProperty("hostBridge")


def connected():
    return bool(js("window.tabConnected"))


def size(w, h):
    js(f"window.minimumWidth = 0; window.minimumHeight = 0; window.width = {w}; window.height = {h}")


def at(name):
    """The middle of a named target (Main.targetRect, as the capture's real input finds it), in window coordinates."""
    r = jsj(f"window.targetRect('{name}')")
    return QPoint(int(r[0] + r[2] / 2), int(r[1] + r[3] / 2)) if r else None


def hover(name):
    p = at(name)
    found["targets"][name] = p is not None
    if p is not None:
        QTest.mouseMove(window(), p)
    return p is not None


def click_at(name):
    p = at(name)
    found["targets"][name] = p is not None
    if p is not None:
        QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, p)
    return p is not None


def picture(name, size_px):
    """A synthetic picture at a render's size (no private images): its size is what the planner reads."""
    from PIL import Image
    path = STATE / name
    Image.linear_gradient("L").resize(size_px).convert("RGB").save(path)
    return str(path)


def service_get(path):
    """The demo service's own answer, read with the window's token: the proof is the service's record."""
    import urllib.request
    b = bridge()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(b.property("endpoint") + path, headers={"Authorization": "Bearer " + b.property("token")})
    with opener.open(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def service_post(path, body):
    import urllib.request
    b = bridge()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(b.property("endpoint") + path, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Authorization": "Bearer " + b.property("token"), "Content-Type": "application/json"})
    with opener.open(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def shoot(name):
    """The window as it stands, at each size (only with V6_EARLY_SHOTS); back to 1920 x 1080 after."""
    if not SHOTS:
        return
    out = Path(SHOTS)
    out.mkdir(parents=True, exist_ok=True)
    pct = int(round(float(os.environ.get("QT_SCALE_FACTOR", "1") or 1) * 100))
    for (w, h) in SIZES:
        size(w, h)
        yield ("sleep", 0.6)
        stem = out / f"{SCENARIO}-{name}-{w}x{h}-{pct}"
        window().grabWindow().save(str(stem) + ".png")
        stem.with_suffix(".json").write_text(js("JSON.stringify(zoneReport())") or "{}", encoding="utf-8")
        found.setdefault("shots", []).append(stem.name)
    size(*SIZES[0])
    yield ("sleep", 0.4)


# ---------------------------------------------------------------------------------------------- what the window says
ROWS = ("JSON.stringify(['standard', 'fast', 'turbo'].map(function (m) {"
        " var p = workspace.panel, r = null, q = [p]; while (q.length) { var it = q.shift(); if (it.objectName === 'modeRow_' + m) { r = it; break }"
        " for (var i = 0; i < it.children.length; ++i) q.push(it.children[i]) }"
        " return r ? { mode: m, visible: r.visible, line: r.shownLine, jobLine: r.jobLine, limitsTip: r.limitsTip, jobTip: r.jobTip,"
        " tip: r.tip, time: r.time, error: r.error, dimmed: r.dimmed, disabled: r.disabled } : { mode: m, visible: false } }))")


def panel_words():
    rows = json.loads(js(ROWS))
    rep = jsj("zoneReport()") or {}
    return {"rows": {r["mode"]: r for r in rows}, "scale_line": str(js("workspace.panel.scaleLine.text")),
            "scale_line_lines": int(js("(function () { var s = workspace.panel.scaleLine, n = 0; for (var i = 0; i < s.children.length; ++i)"
                                       " if (s.children[i].visible && s.children[i].lineCount !== undefined) n = Math.max(n, s.children[i].lineCount); return n })()")),
            "cost": rep.get("cost"), "cost_tip": rep.get("costTip"), "commit": rep.get("commitText"), "commit_tip": rep.get("commitTip"),
            "table": [{k: t.get(k) for k in ("id", "name", "status", "statusWord", "statusSentence", "time")} for t in rep.get("tableRows") or []],
            "estimate": rep.get("estimate"), "health": jsj("session.health"),
            "rules": {m: jsj(f"session.rulesOf('{m}')") for m in ("standard", "fast", "turbo")}}


def images_ready(n):
    return lambda: int(js("session.images.length")) >= n and bool(js("session.images.every(function (im) { return im.w > 0 && im.scales && im.scales['2'] })"))


def add(sizes):
    """Live: synthetic pictures at the renders' sizes, added as a person adds them; dry: the recording's own images."""
    if DRY:
        found["images"] = "the recording's images (dry run)"
        yield ("wait", images_ready(1), 30)
        return
    paths = [picture(f"render-{w}x{h}-{k}.png", (w, h)) for k, (w, h) in enumerate(sizes)]
    js(f"window.addPaths({json.dumps(paths)})")
    yield ("wait", images_ready(len(paths)), 60)
    found["images"] = [list(s) for s in sizes]


def check_all():
    """Live: every image checked, as Ctrl+A does; dry: the recording's own scene keeps what it checked."""
    if DRY:
        found["checked"] = "the recording's scene (dry run)"
    else:
        js("session.checkAll(true)")
    found["checked_ids"] = jsj("session.checkedImages.map(function (im) { return im.id })")


def service_facts(ids, scale=2):
    """The service's own answers for these images: /health, their /api/inputs plans, /api/estimate per mode."""
    if DRY:
        found["needs_live"].append("service_facts: /health, /api/inputs and /api/estimate read from the live service")
        return {"health": jsj("session.health"), "inputs": jsj("session.images.map(function (im) { return { id: im.id, scales: im.scales } })"),
                "estimate": None}
    inputs = service_get("/api/inputs")
    items = [i for i in inputs.get("items", []) if i.get("id") in ids]
    try:
        est = service_post("/api/estimate", {"media_ids": ids, "settings": {"scale": scale, "preset": "Default"}})
    except Exception as exc:                       # reported, never hidden
        est = {"error": repr(exc)}
    return {"health": service_get("/health"), "inputs": [{"id": i["id"], "scales": i.get("scales")} for i in items], "estimate": est}


# ---------------------------------------------------------------------------------------------- scenarios
def mode_rows():
    """Mode rows, limits and times on the injected machine, beside the service's own answers."""
    size(*SIZES[0])
    yield ("wait", connected, 60)
    yield from add([(3840, 2400), (3000, 2000), (4000, 2500)])
    check_all()
    yield ("sleep", 1.2)
    yield ("wait", lambda: bool(js("session.estimate !== null && session.estimate.modes !== undefined")), 30)
    found["panel"] = panel_words()
    ids = jsj("session.images.map(function (im) { return im.id })")
    found["service"] = service_facts(ids)
    yield from shoot("rows")


def bolt_memory():
    """1.3 B on the 32 GB PC (re-based, tests/integrate_premises.py: the merged planner gives Bolt's memory reason there,
    for 2x of 2048 x 1280; 1200 x 750 runs in Bolt): Bolt's refusal for memory is a refusal, said with no size figure and
    the service's sentence."""
    size(*SIZES[0])
    yield ("wait", connected, 60)
    yield from add([(2048, 1280), (1200, 750)])
    check_all()
    yield ("sleep", 0.6)
    if not DRY:
        js("session.setMode('fast')")
        yield ("sleep", 0.6)
        js("workspace.panel.view = 'list'")
        yield ("sleep", 0.8)
    else:
        found["needs_live"].append("setMode: the recording's item settings already hold Bolt and the stored limits")
    found["panel"] = panel_words()
    found["refusals"] = jsj("session.images.map(function (im) { var s = im.scales && im.scales['2'] && im.scales['2'].finish;"
                            " return { id: im.id, w: im.w, h: im.h, limit: im.limit || '', fast_refusal: s ? s.fast_refusal : null } })")
    found["service"] = service_facts(jsj("session.images.map(function (im) { return im.id })"))
    found["hovered"] = hover("modeRow_fast")
    yield ("sleep", 1.2)
    found["tips_shown"] = (jsj("zoneReport()") or {}).get("tipsShown")
    found["tip_report"] = jsj("window.tipReport()")
    yield from shoot("list")


def ram_limited():
    """1.3 A on the 64 GB PC: the lighter setting said before the run, then in the record after it (re-based,
    tests/integrate_premises.py: 2x of 4600 x 2875 is the merged planner's lighter plan there)."""
    size(*SIZES[0])
    yield ("wait", connected, 60)
    yield from add([(4600, 2875)])
    js("session.checkOnly(function (im) { return im === session.images[0] })")
    yield ("sleep", 0.8)
    found["before"] = {"scale_line": str(js("workspace.panel.scaleLine.text")),
                       "plan": jsj("(function () { var s = session.images[0].scales['2']; return { ok: s.ok, ram_limited: s.ram_limited,"
                                   " notes: s.text ? s.text.notes : null, warnings: s.warnings || null } })()")}
    yield from shoot("before")
    if DRY:
        found["needs_live"].append("the run on the fake engine and the record after it")
        return
    n = js("session.startGroups(window.outputFolder, false, false, false)")
    found["started"] = n
    yield ("wait", lambda: bool(js("session.images[0].run && session.images[0].run.state === 'done'")), 120)
    js("session.checkOnly(function (im) { return false }); session.view(session.images[0].id)")
    yield ("sleep", 0.8)
    found["after"] = {"record_rows": jsj("workspace.panel.recordRows()"),
                      "version_plan": jsj("(function () { var v = session.images[0].versions; return v && v.length ? (v[v.length - 1].plan || null) : null })()"),
                      "job_items": [{"plan": it.get("plan"), "effective": it.get("effective")} for j in service_get("/api/jobs").get("jobs", [])
                                    for it in j.get("items", [])]}
    yield from shoot("record")


def small_card():
    """Small cards: the mode rows keep their times and carry the service's card message in their tooltips."""
    size(*SIZES[0])
    yield ("wait", connected, 60)
    yield from add([(3000, 2000), (2400, 3000)])
    check_all()
    yield ("sleep", 1.2)
    found["panel"] = panel_words()
    found["service"] = service_facts(jsj("session.images.map(function (im) { return im.id })"))
    found["hovered"] = hover("modeRow_standard")
    yield ("sleep", 1.2)
    found["tips_shown"] = (jsj("zoneReport()") or {}).get("tipsShown")
    found["tip_report"] = jsj("window.tipReport()")
    yield from shoot("tip")


def modes_32gb():
    """1.3 C on the 32 GB PC, re-based (tests/integrate_premises.py): the planner refuses the 3840 x 2400 picture at every
    scale in its own words and plans 2x of the 1200 x 800 one, which can start."""
    size(*SIZES[0])
    yield ("wait", connected, 60)
    yield from add([(1200, 800), (3840, 2400)])
    check_all()
    yield ("sleep", 1.0)
    found["panel"] = panel_words()
    found["cells"] = jsj("workspace.panel.scaleControl.cells.map(function (c) { return { text: c.text, reason: c.reason } })")
    found["service"] = service_facts(jsj("session.images.map(function (im) { return im.id })"))
    found["commit_disabled"] = bool(js("workspace.panel.commitBand.disabled"))
    found["commit_reason"] = str(js("window.commitReason()"))
    yield from shoot("all")


SCENARIOS = {"mode_rows": mode_rows, "bolt_memory": bolt_memory, "ram_limited": ram_limited, "small_card": small_card,
             "modes_32gb": modes_32gb}


def run(gen):
    state = {"until": 0.0, "pred": None, "deadline": 0.0}

    def tick():
        try:
            now = time.monotonic()
            if now < state["until"]:
                QTimer.singleShot(30, tick)
                return
            if state["pred"] is not None:
                if not state["pred"]():
                    if now > state["deadline"]:
                        raise TimeoutError("timed out waiting")
                    QTimer.singleShot(50, tick)
                    return
                state["pred"] = None
            step = next(gen)
            if step[0] == "sleep":
                state["until"] = now + step[1]
            elif step[0] == "wait":
                state["pred"], state["deadline"] = step[1], now + step[2]
            QTimer.singleShot(10, tick)
        except StopIteration:
            print("FOUND " + json.dumps(found, default=str), flush=True)
            js("window.closingAccepted = true")
            QtWidgets.QApplication.instance().exit(0)
        except Exception as exc:                                  # report, then let the host close normally
            import traceback
            traceback.print_exc()
            print("FOUND " + json.dumps(found, default=str), flush=True)
            print("FAILED " + repr(exc), flush=True)
            QtWidgets.QApplication.instance().exit(2)

    QTimer.singleShot(200, tick)


class DrivenApplication(QtWidgets.QApplication):
    def exec(self):
        run(SCENARIOS[SCENARIO]())
        return super().exec()


args = ["--demo", "--state", str(STATE)]
if FIXTURE:
    args += ["--state-fixture", FIXTURE]
QtQml.QQmlApplicationEngine = CapturedEngine
QtWidgets.QApplication = DrivenApplication
code = host.main(args)
print("EXIT", code, flush=True)
raise SystemExit(code)
