"""

    python -B tests/qa/early_fix_drive.py <scenario> <state_dir>       prints FOUND <json> and exits 0

The real window and the demo service with the fake engine, offscreen; nothing uses a graphics card. Each scenario runs
on the machine the environment injects (ENHANCER_TEST_RAM_GB, CU_FAKE_GPUS, CU_FAKE_GPU_NAME, CU_FAKE_GPU_MEM_GB,
CU_FAKE_VRAM_FREE; tests/test_early_fix_live.py sets them) and a fault when it asks for one (CU_FAKE_FAULT):

- bolt_from_redux: a 4000 x 2500 render (Bolt refuses it for its size) and a 3000 x 2000 one, added in Redux, both
  checked, Bolt picked as a person picks it: the refused row's limit word, the band's split, the mode row.
- bolt_by_default: Preferences > New images in Bolt, the same two added and started through the commit's path
  (window.startBatch, what the Upscale dialog's Start calls): the rows, the toasts and the service's jobs.
- recover_one_card: a 64 GB PC with one card, an image that runs out of graphics memory once: the row menu
  and the status row; the first recovery pressed (Try again using less memory); the status row once it is done.
- recover_small_card: a 12 GB card that Auto already runs light: no less-memory offer; the status row's Try
  again pressed; the memory setting unchanged; the status row once it is done.
- recover_system_memory: the computer's memory runs out (CU_FAKE_FAULT ramoom) for a 4x image: the service's
  sentence and code, and the first recovery (the smaller upscale), pressed, runs it at 2x.
- refused_row_menu: the 32 GB PC, a row too large at 2x: Use 2x disabled with its reason.

Shots: with V6_EARLY_SHOTS=<dir>, <scenario>-<shot>-<W>x<H>-<pct>.png and the window's zone report (.json) at 1920 x 1080
and 1280 x 800, at the process scale (QT_SCALE_FACTOR). Harness copied from the check's walks (tests/qa/drive_v6.py's).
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
SHOTS = os.environ.get("V6_EARLY_SHOTS", "")
SIZES = [(1920, 1080), (1280, 800)]

from PySide6 import QtQml, QtWidgets                      # noqa: E402
from PySide6.QtCore import QTimer                         # noqa: E402
from PySide6.QtQml import QQmlExpression                  # noqa: E402

from host import app as host                              # noqa: E402

engines = []
found = {"scenario": SCENARIO, "mode": "live (demo service, fake engine)", "targets": {}}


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


def picture(name, size_px):
    """A synthetic picture at a render's size (no private images): its size is what the planner reads."""
    from PIL import Image
    path = STATE / name
    Image.linear_gradient("L").resize(size_px).convert("RGB").save(path)
    return str(path)


def _open(req, timeout):
    import urllib.request
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def service_get(path):
    """The demo service's own answer, read with the window's token: the proof is the service's record."""
    import urllib.request
    b = bridge()
    return _open(urllib.request.Request(b.property("endpoint") + path, headers={"Authorization": "Bearer " + b.property("token")}), 10)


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


ROWS = ("JSON.stringify(['standard', 'fast', 'turbo'].map(function (m) {"
        " var p = workspace.panel, r = null, q = [p]; while (q.length) { var it = q.shift(); if (it.objectName === 'modeRow_' + m) { r = it; break }"
        " for (var i = 0; i < it.children.length; ++i) q.push(it.children[i]) }"
        " return r ? { mode: m, visible: r.visible, line: r.shownLine, tip: r.tip, time: r.time, error: r.error } : { mode: m, visible: false } }))")


def images_ready(n):
    return lambda: int(js("session.images.length")) >= n and bool(js("session.images.every(function (im) { return im.w > 0 && im.scales && im.scales['2'] })"))


def add(sizes):
    paths = [picture(f"render-{w}x{h}-{k}.png", (w, h)) for k, (w, h) in enumerate(sizes)]
    js(f"window.addPaths({json.dumps(paths)})")
    yield ("wait", images_ready(len(paths)), 60)
    found["images"] = [list(s) for s in sizes]


def trace():
    """What a person reads after an action: the toast, the activity log, the table, the band and the status row."""
    rep = jsj("zoneReport()") or {}
    return {"toast": str(js("toastItem.shown ? toastItem.text : ''")), "activity": jsj("session.activity.slice(-6)"),
            "table": [{k: t.get(k) for k in ("name", "status", "statusWord", "statusSentence")} for t in rep.get("tableRows") or []],
            "modes": jsj("session.images.map(function (im) { return { name: im.name, w: im.w, mode: im.settings.mode, scale: im.settings.scale,"
                         " limit: im.limit || '', limitMode: im.limitMode || '', run: im.run ? im.run.state : '' } })"),
            "cost": rep.get("cost"), "costTip": rep.get("costTip"), "commit": rep.get("commitText"),
            "status": jsj("window.statusState()")}


def watch(seconds, key):
    """Sample the toast for a while (a toast lasts seconds): every distinct text, in order."""
    seen = found.setdefault(key, [])
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        t = str(js("toastItem.shown ? toastItem.text : ''"))
        if t and (not seen or seen[-1] != t):
            seen.append(t)
        yield ("sleep", 0.1)


def refusals():
    return jsj("session.images.map(function (im) { var s = im.scales && im.scales['2'] && im.scales['2'].finish;"
               " return { name: im.name, w: im.w, fast_refusal: s ? s.fast_refusal : null } })")


def menu_of(i=0):
    return jsj(f"window.rowItems({{ kind: 'image', id: session.images[{i}].id, im: session.images[{i}] }})"
               ".filter(function (x) { return !x.separator }).map(function (x) { return { text: x.text, disabled: !!x.disabled, reason: x.reason || '' } })")


def state_of(i=0):
    return str(js(f"session.images.length > {i} && session.images[{i}].run ? session.images[{i}].run.state : ''"))


def jobs():
    return [{"id": j.get("id"), "items": [{"name": i.get("name"), "state": i.get("state"), "mode": (i.get("effective") or {}).get("mode"),
                                           "scale": (i.get("effective") or {}).get("scale"), "error": i.get("error")} for i in j.get("items", [])]}
            for j in service_get("/api/jobs?limit=20").get("jobs", [])]


# ---------------------------------------------------------------------------------------------- the scenarios
def bolt_from_redux():
    size(*SIZES[0])
    yield ("wait", connected, 60)
    yield from add([(4000, 2500), (3000, 2000)])
    js("session.checkAll(true)")
    yield ("sleep", 0.8)
    found["refusals"] = refusals()
    js("session.setMode('fast')")
    yield ("sleep", 1.5)
    found["after_bolt"] = trace()
    found["rows"] = json.loads(js(ROWS))
    found["undo"] = int(js("session.undoStack.length"))
    yield from shoot("after-bolt")
    js("session.undo()")
    yield ("sleep", 0.8)
    found["after_undo"] = trace()
    js("session.redo()")
    yield ("sleep", 0.8)
    found["after_redo"] = trace()


def bolt_by_default():
    size(*SIZES[0])
    yield ("wait", connected, 60)
    js("prefs.setValue('newImages', { mode: 'fast', look: 'Default', scale: 2, outputFormat: 'png8' })")
    yield from add([(4000, 2500), (3000, 2000)])
    js("session.checkAll(true)")
    yield ("sleep", 1.5)
    found["refusals"] = refusals()
    found["added"] = trace()
    found["rows"] = json.loads(js(ROWS))
    yield from shoot("added")
    js("window.startBatch()")
    yield from watch(4, "toasts_after_start")
    # once a run holds the refused render, its row reads the run, not the limit (v6b:integrate)
    yield ("wait", lambda: bool(js("session.images.some(function (im) { return im.w === 4000 && im.run && !!im.run.jobId })")), 60)
    found["while_held"] = trace()
    found["while_held"]["editable"] = jsj("session.images.map(function (im) { return { w: im.w, editable: session.isEditable(im) } })")
    yield ("wait", lambda: all(state_of(i) == "done" for i in range(2)), 120)
    found["after_done"] = trace()
    found["after_done"]["editable"] = jsj("session.images.map(function (im) { return { w: im.w, editable: session.isEditable(im) } })")
    found["service_jobs"] = jobs()
    yield from shoot("after-done")


def bolt_split_at_start():
    """
    answer or an older recording leaves it), then Upscale: the service refuses the job (400 fast_unavailable with
    refused_ids), the window moves that image to Redux and starts both, one job each."""
    size(*SIZES[0])
    yield ("wait", connected, 60)
    js("prefs.setValue('newImages', { mode: 'fast', look: 'Default', scale: 2, outputFormat: 'png8' })")
    yield from add([(4000, 2500), (3000, 2000)])
    js("session.checkAll(true)")
    yield ("sleep", 1.0)
    js("(function () { var l = session.images.slice(); for (var i = 0; i < l.length; ++i) { var im = Object.assign({}, l[i]);"
       " im.settings = L.copySettings(im.settings); im.settings.mode = 'fast'; im.limit = ''; im.limitMode = ''; im.limitReason = '';"
       " im.limitSentence = ''; l[i] = im } session.images = l })()")
    yield ("sleep", 0.5)
    found["forced"] = trace()
    js("window.startBatch()")
    yield from watch(4, "toasts_after_start")
    yield ("wait", lambda: all(state_of(i) == "done" for i in range(2)), 120)
    found["after_done"] = trace()
    found["service_jobs"] = jobs()
    yield from shoot("after-done")


def _fail_once(picture_size, scale=2):
    size(*SIZES[0])
    yield ("wait", connected, 60)
    yield ("wait", lambda: bool(js("session.serviceSettings !== null")), 30)
    found["settings_before"] = {k: (service_get("/api/settings") or {}).get(k) for k in ("memory_profile", "split")}
    found["health_memory_before"] = ((service_get("/health").get("engine") or {}).get("memory") or {}).get("profiles")
    yield from add([picture_size])
    js("session.checkAll(true)")
    if scale != 2:
        js(f"session.setScale({scale})")
    yield ("sleep", 0.8)
    js("window.startBatch()")
    yield ("wait", lambda: state_of() == "failed", 120)
    yield ("sleep", 1.0)
    found["failed"] = trace()
    found["row_menu"] = menu_of()
    found["service_error"] = jobs()[0]["items"][0]["error"]


def _after_recovery(key):
    yield ("wait", lambda: state_of() == "done", 180)
    yield ("sleep", 1.5)
    found[key] = trace()
    found["settings_after"] = {k: (service_get("/api/settings") or {}).get(k) for k in ("memory_profile", "split")}
    found["service_jobs"] = jobs()


def recover_one_card():
    yield from _fail_once((320, 240))
    yield from shoot("failed")
    js("window.statusAction(0)")                     # the status row's first action, as a person presses it
    yield from watch(3, "toasts_after_recovery")
    yield from _after_recovery("after_done")
    yield from shoot("after-done")


def recover_small_card():
    yield from _fail_once((320, 240))
    js("window.statusAction(0)")
    yield from watch(3, "toasts_after_recovery")
    yield from _after_recovery("after_done")


def recover_system_memory():
    yield from _fail_once((320, 240), scale=4)
    yield from shoot("failed")
    js("window.statusAction(0)")
    yield from watch(3, "toasts_after_recovery")
    yield from _after_recovery("after_done")


def refused_row_menu():
    size(*SIZES[0])
    yield ("wait", connected, 60)
    # re-based (tests/integrate_premises.py): the merged planner plans 2x of 1200 x 800 on the 32 GB PC; 3000 x 2000 is
    # refused there at 2x
    yield from add([(3000, 2000)])
    js("session.checkAll(true)")
    yield ("sleep", 1.0)
    found["table"] = trace()
    found["row_menu"] = menu_of()


SCENARIOS = {"bolt_from_redux": bolt_from_redux, "bolt_by_default": bolt_by_default, "bolt_split_at_start": bolt_split_at_start,
             "recover_one_card": recover_one_card,
             "recover_small_card": recover_small_card, "recover_system_memory": recover_system_memory,
             "refused_row_menu": refused_row_menu}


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


QtQml.QQmlApplicationEngine = CapturedEngine
QtWidgets.QApplication = DrivenApplication
code = host.main(["--demo", "--state", str(STATE)])
print("EXIT", code, flush=True)
raise SystemExit(code)
