"""Drive the real v6 window through one of WP1's walks and print what it found as JSON.

    python -B tests/qa/early_wp1_drive.py <scenario> <state_dir>       prints FOUND <json> and exits 0

WP1 owns the service seams (sections 2.2-2.4), so its walks prove that the service's new facts reach the window over the
real channels the screens read (/health as session.health, /api/inputs scales[s] as im.scales[s], /api/controls as
session.controls), and that the service's own records say the same (read with the window's token).

Scenarios:
- contract: the machine the environment injects (ENHANCER_TEST_RAM_GB, CU_FAKE_GPUS, CU_FAKE_GPU_NAME,
  CU_FAKE_GPU_MEM_GB, CU_FAKE_VRAM_FREE). Four synthetic pictures are added (3840 x 2400: a lighter supersample on a 64 GB
  PC; 2048 x 2048 and 1200 x 800: what a small card or a 32 GB PC says; 640 x 480: the one started). It reports the
  health facts, each image's scales (ram_limited, warnings, the planner's reason), the estimate's measured and warnings,
  what the window says with them (cost band, commit), and, where the machine can plan it, starts the small picture from
  the commit as a person does: the job item's engine, /api/live pass_starts while it runs, and the first start's record.
- halo: Halo Reduction (beta) as the service lists it (CU_FAKE_HALO=1 on the fake engine, or not): what the window says,
  the switch clicked on, the request it sends, and the job record's echo (or nothing carried while it is not listed).

graphics card. Dry run: with V6_EARLY_FIXTURE=<fixture.json> the host plays that recording (--state-fixture) and starts
no service and no engine (host/app.py); the pictures are then the fixture's, and each scenario lists in "needs_live" the
findings only the live service can give. Shots: with V6_EARLY_SHOTS=<dir>, <scenario>-<shot>-<W>x<H>-<pct>.png and the
window's zone report (.json) at 1920 x 1080 and 1280 x 800, at the process scale (QT_SCALE_FACTOR, which
tests/test_early_wp1_live.py sets from V6_EARLY_SCALE).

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
# re-based (tests/integrate_premises.py): 2x of 4600 x 2875 is the merged planner's lighter plan on the 64 GB PC
PICTURES = [("wide.png", (4600, 2875)), ("square.png", (2048, 2048)), ("small.png", (1200, 800)), ("start.png", (640, 480))]

from PySide6 import QtQml, QtWidgets                      # noqa: E402
from PySide6.QtCore import QPoint, QPointF, Qt, QTimer    # noqa: E402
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
    return json.loads(v) if v not in (None, "", "undefined") else None


def bridge():
    return engines[0].rootContext().contextProperty("hostBridge")


def key(k, mod=Qt.NoModifier):
    QTest.keyClick(window(), k, mod)


def picture(name, size):
    """A synthetic picture (no private images)."""
    from PIL import Image
    path = STATE / name
    w, h = size
    Image.linear_gradient("L").resize((w, h)).convert("RGB").save(path)
    return str(path)


def connected():
    return bool(js("window.tabConnected"))


def at(name):
    """The middle of a named target (Main.targetRect, as the capture's real input finds it), in window coordinates."""
    r = jsj(f"window.targetRect('{name}')")
    return QPoint(int(r[0] + r[2] / 2), int(r[1] + r[3] / 2)) if r else None


def click_at(name):
    p = at(name)
    found["targets"][name] = p is not None
    if p is not None:
        QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, p)
    return p is not None


def service_call(method, path, body=None):
    """The demo service's own answer, read with the window's token: the proof is the service's record."""
    import urllib.request
    b = bridge()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(b.property("endpoint") + path, data=data, method=method,
                                 headers={"Authorization": "Bearer " + b.property("token"), "Content-Type": "application/json"})
    with opener.open(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def size(w, h):
    js(f"window.minimumWidth = 0; window.minimumHeight = 0; window.width = {w}; window.height = {h}")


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


HEALTH_FACTS = ("(function (h) { var e = h.engine || {}, m = e.memory || {}; return { limits: h.limits || null, "
                "output: h.output || null, standard: e.standard || null, start: e.start || null, "
                "arrangement: e.arrangement || null, fast_max_mp: e.fast ? (e.fast.max_mp === undefined ? 'absent' : e.fast.max_mp) : null, "
                "turbo_max_mp: e.turbo ? (e.turbo.max_mp === undefined ? 'absent' : e.turbo.max_mp) : null, "
                "auto_balanced_max_gb: m.auto_balanced_max_gb === undefined ? null : m.auto_balanced_max_gb, "
                "profiles: (m.profiles || []).map(function (p) { return { gpu: p.gpu, gpu_name: p.gpu_name, name: p.name, "
                "total_vram_gb: p.total_vram_gb, "
                "changes_output: p.changes_output, time_factor: p.time_factor === undefined ? 'absent' : p.time_factor, "
                "measured: p.measured === undefined ? 'absent' : p.measured, message: p.message === undefined ? 'absent' : p.message } }) } })"
                "(session.health || {})")
IMAGE_FACTS = ("session.images.map(function (im) { var out = {}; for (var s in (im.scales || {})) { var x = im.scales[s]; "
               "out[s] = { ok: x.ok, ram_limited: x.ram_limited === undefined ? 'absent' : x.ram_limited, "
               "warnings: x.warnings === undefined ? 'absent' : x.warnings, reason: x.reason || '', "
               "notes: (x.text && x.text.notes) || [] } } return { id: im.id, name: im.name, w: im.w, h: im.h, scales: out } })")
HALO_REQ = ("session.images.map(function (im) { var r = session.requestOf ? session.requestOf(im) : null; "
            "return r ? !!r.halo_reduction : false })")
HALO_WORDS = ("({ advertised: !!session.haloAdvertised, sentence: String(workspace.panel.haloSentence || ''), "
              "switchOn: !!workspace.panel.haloSwitch && !!workspace.panel.haloSwitch.chosen, "
              "costTip: window.costState().tip || '' })")


def window_words():
    return jsj("({ cost: window.costState(), commitText: workspace.panel.commitBand.text || '', "
               "commitDisabled: !!workspace.panel.commitBand.disabled, "
               "commitReason: workspace.panel.commitBand.disabled ? String(workspace.panel.commitBand.disabledReason || '') : '' })")


def estimate_answer(ids):
    body = {"media_ids": ids, "settings": {"scale": 2}}
    if DRY:
        found["needs_live"].append("estimate: the fixture's estimator (Service.qml, WP3's) mirrors the new fields only after the merge")
        return jsj(f"service.estimateAnswer(service.fixture, {json.dumps(body)})")
    return service_call("POST", "/api/estimate", body)


def contract():
    """The machine's facts through the window and the service's own records (see the module docstring)."""
    yield ("wait", connected, 90)
    size(*SIZES[0])
    window().requestActivate()
    if not DRY:
        js(f"window.addPaths({json.dumps([picture(n, s) for n, s in PICTURES])})")
        yield ("wait", lambda: int(js("session.images.length")) >= len(PICTURES)
               and bool(js("session.images.every(function (im) { return im.w > 0 })")), 120)
    yield ("wait", lambda: int(js("session.images.length")) > 0, 30)
    js("session.checkAll(true); session.view(session.images[0].id)")
    yield ("sleep", 1.0)
    found["health"] = jsj(HEALTH_FACTS)
    found["images"] = jsj(IMAGE_FACTS)
    found["controls_keys"] = sorted(jsj("Object.keys(session.controls || {})") or [])
    found["halo_advertised"] = bool(js("session.haloAdvertised"))
    ids = [im["id"] for im in found["images"]]
    est = estimate_answer(ids) or {}
    found["estimate"] = {m: {k: (v.get(k, "absent") if isinstance(v, dict) else None)
                             for k in ("available", "minutes", "images", "measured", "warnings")}
                         for m, v in (est.get("modes") or {}).items()}
    for _ in range(40):                                   # the window's own estimate (Session.fetchEstimate) settles
        if js("session.estimate !== null"):
            break
        yield ("sleep", 0.25)
    found["window"] = window_words()
    yield from shoot("added")
    if DRY:
        # the target the live walk clicks is found here too; where the machine can plan an image, the click opens the
        # upscale dialog on the recording (no job starts), which is closed again
        if found["window"]["commitDisabled"]:
            found["targets"]["commit"] = at("commit") is not None
            found["commit_dialog"] = "not clicked: the commit is disabled on this machine"
        elif click_at("commit"):
            t0 = time.monotonic()
            yield ("wait", lambda: bool(js("upscaleDialog.open")) or time.monotonic() - t0 > 10, 15)
            found["commit_dialog"] = "opened" if js("upscaleDialog.open") else "did not open"
            js("upscaleDialog.open = false")
        found["needs_live"] += ["job: a fixture starts no job (the item's engine, /api/live pass_starts)",
                                "first_start: the record is written by the service when its engine is ready"]
        return
    start = next(im for im in found["images"] if (im["w"], im["h"]) == PICTURES[-1][1])
    if not (start["scales"].get("2") or {}).get("ok"):
        found["job"] = "not started: the service refuses the small picture at 2x on this machine"
        found["first_start_service"] = service_call("GET", "/health").get("engine", {}).get("start")
        return
    start_id = start["id"]
    js(f"session.checkOnly(function (im) {{ return im.id === '{start_id}' }})")
    yield ("sleep", 0.6)
    found["window_one_checked"] = window_words()
    if not click_at("commit"):
        raise RuntimeError("the commit was not found")
    yield ("wait", lambda: bool(js("upscaleDialog.open")), 15)
    js("upscaleDialog.open = false; window.startBatch()")
    jobs = []
    t0 = time.monotonic()

    def queued():
        jobs[:] = service_call("GET", "/api/jobs?limit=50").get("jobs", [])
        return bool(jobs) or time.monotonic() - t0 > 30
    yield ("wait", queued, 40)
    if not jobs:
        raise RuntimeError("no job reached the service")
    job = jobs[0]
    found["job_items"] = [{"engine": it.get("engine", "absent"), "ram_limited": (it.get("plan") or {}).get("ram_limited", False),
                           "stages": len((it.get("plan") or {}).get("stages") or [])} for it in job["items"]]
    passes = []

    def live_seen():
        items = service_call("GET", "/api/live").get("items", [])
        passes[:] = [it.get("pass_starts", "absent") for it in items if it.get("job_id") == job["id"]]
        st = service_call("GET", "/api/jobs/" + job["id"]).get("items", [{}])[0].get("state")
        return bool(passes) or st in ("done", "failed")
    yield ("wait", live_seen, 120)
    found["live_pass_starts"] = passes
    yield ("wait", lambda: service_call("GET", "/api/jobs/" + job["id"]).get("items", [{}])[0].get("state") in ("done", "failed"), 240)
    found["job_state"] = service_call("GET", "/api/jobs/" + job["id"])["items"][0]["state"]
    found["first_start_service"] = service_call("GET", "/health").get("engine", {}).get("start")
    found["first_start_window"] = jsj("(session.health && session.health.engine) ? session.health.engine.start : null")
    marker = STATE / "demo" / "workers" / "engine-started.json"
    found["first_start_record"] = json.loads(marker.read_text(encoding="utf-8")) if marker.is_file() else None
    yield from shoot("after")


def halo():
    """Halo Reduction (beta) as the service lists it: the window's words, the switch, the request and the record."""
    yield ("wait", connected, 90)
    size(*SIZES[0])
    window().requestActivate()
    if not DRY:
        js(f"window.addPaths({json.dumps([picture('halo.png', (640, 480))])})")
        yield ("wait", lambda: int(js("session.images.length")) >= 1 and bool(js("session.images[0].w > 0")), 60)
    yield ("wait", lambda: int(js("session.images.length")) > 0, 30)
    js("session.checkAll(true); session.view(session.images[0].id)")
    yield ("sleep", 0.8)
    found["controls_halo"] = jsj("(session.controls || {}).halo_reduction || null")
    found["before"] = jsj(HALO_WORDS)
    found["switch_found"] = click_at("panel_halo")
    yield ("sleep", 0.5)
    found["after_click"] = jsj(HALO_WORDS)
    found["requests"] = jsj(HALO_REQ)
    yield from shoot("switch")
    if DRY:
        found["needs_live"].append("record: a fixture starts no job, so the job store's echo needs the service")
        return
    js("window.startBatch()")
    jobs = []
    t0 = time.monotonic()

    def settled():
        jobs[:] = service_call("GET", "/api/jobs?limit=50").get("jobs", [])
        return bool(jobs) or "recognised" in str(js("toastItem.text")) or time.monotonic() - t0 > 20
    yield ("wait", settled, 30)
    found["toast"] = str(js("toastItem.text"))
    found["jobs"] = len(jobs)
    if jobs:
        jid = jobs[0]["id"]
        yield ("wait", lambda: service_call("GET", "/api/jobs/" + jid)["items"][0]["state"] in ("done", "failed"), 240)
        it = service_call("GET", "/api/jobs/" + jid)["items"][0]
        found["record"] = {"state": it["state"], "effective_halo": (it.get("effective") or {}).get("halo_reduction", "absent"),
                           "job_settings_halo": (jobs[0].get("settings") or {}).get("halo_reduction", "absent")}
        side = it.get("sidecar")
        found["sidecar_halo"] = (json.loads(Path(side).read_text(encoding="utf-8")).get("effective") or {}).get(
            "halo_reduction", "absent") if side and Path(side).is_file() else None


SCENARIOS = {"contract": contract, "halo": halo}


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
