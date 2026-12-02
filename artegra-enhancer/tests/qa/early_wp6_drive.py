"""Drive the real v6 window through one of WP6's walks and print what it found as JSON.

    python -B tests/qa/early_wp6_drive.py <scenario> <state_dir>       prints FOUND <json> and exits 0

Scenarios:
- setup_first_run: first-run setup on the demo state (host.app --demo --setup-walk: the demo installation of
  host/demo_setup.py, the real steps and the real fraction): the licence step, Accept, Start setup, Pause, Resume, the
  check, the receipt, then the engine starting.
- repair: the demo installation complete, one of its files removed, then Repair from Preferences > Maintenance: the
  confirm, the Repair card with the bridge's fraction, never first-run setup over it, the file restored, the card closed.
- prefs_change: Preferences > Graphics (Use less memory, Use both GPUs for one image) and General (Tell me when a batch
  finishes) changed and saved: the request, the service's own settings after it, and the dialog opened again.
- graphics_machine: Preferences > Graphics on the machine the environment injects (ENHANCER_TEST_RAM_GB, CU_FAKE_GPUS,
  CU_FAKE_GPU_NAME, CU_FAKE_GPU_MEM_GB, CU_FAKE_VRAM_FREE): what the page says beside what the service answers.

graphics card. Dry run: with V6_EARLY_FIXTURE=<fixture.json> the host plays that recording (--state-fixture) and starts
no service and no engine (host/app.py); each scenario then says which of its findings need the live service.
Shots: with V6_EARLY_SHOTS=<dir>, <scenario>-<shot>-<W>x<H>-<pct>.png and the window's zone report (.json) at 1920 x 1080
and 1280 x 800, at the process scale (QT_SCALE_FACTOR, which tests/test_early_wp6_live.py sets from V6_EARLY_SCALE).

Stopgaps ("stopgaps" in every FOUND): none since the merge. Main.qml gates first-run setup and Repair on
installationBridge.available (a demo's setup walk is available, a plain demo is not), so the window offers both on the
setup walk by its own rules. A walk that finds Repair not offered records it there and asks no handler behind it.

Harness copied from tests/qa/drive_v6.py (not imported, as the plan asks).
"""
import hashlib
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
from PySide6.QtCore import QPoint, QPointF, Qt, QTimer    # noqa: E402
from PySide6.QtQml import QQmlExpression                  # noqa: E402
from PySide6.QtTest import QTest                          # noqa: E402

from host import app as host                              # noqa: E402

engines = []
found = {"scenario": SCENARIO, "mode": "dry run on a fixture (no service)" if DRY else "live (demo service, fake engine)",
         "stopgaps": [], "needs_live": []}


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


def key(k, mod=Qt.NoModifier):
    QTest.keyClick(window(), k, mod)


def items_under(root):
    stack = list(root.childItems()) if root is not None else []
    while stack:
        item = stack.pop(0)
        stack.extend(item.childItems())
        yield item


def shown(name, root=None):
    for item in items_under(root or window().contentItem()):
        if item.objectName() == name and item.isVisible() and item.width() > 0 and item.height() > 0:
            return item
    return None


def control(text, root=None):
    """The visible control whose own text is this (a button, a checkbox, a radio row, a switch row), not its label."""
    for item in items_under(root or window().contentItem()):
        if item.isVisible() and item.width() > 0 and not item.inherits("QQuickText") and item.property("text") == text:
            return item
    return None


def click(item, fx=0.5, fy=0.5):
    point = item.mapToScene(QPointF(item.width() * fx, item.height() * fy))
    QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, QPoint(int(point.x()), int(point.y())))


def at(name):
    """The middle of a named target (Main.targetRect, as the capture's real input finds it), in window coordinates."""
    r = js(f"JSON.stringify(window.targetRect('{name}'))")
    r = json.loads(r) if r and r != "null" else None
    return QPoint(int(r[0] + r[2] / 2), int(r[1] + r[3] / 2)) if r else None


def click_at(name):
    p = at(name)
    found.setdefault("targets", {})[name] = p is not None
    if p is not None:
        QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, p)
    return p is not None


def press(text, root=None):
    """Click a control by its words; record whether it was there and whether it could act."""
    c = control(text, root)
    rec = found.setdefault("targets", {})
    rec[text] = c is not None
    if c is None:
        return False
    if c.property("disabled") is True:
        rec[text] = "disabled: " + str(c.property("disabledReason") or "")
        return False
    click(c)
    return True


def words_under(item):
    out = []
    for it in items_under(item):
        if it.isVisible() and it.inherits("QQuickText"):
            t = " ".join(str(it.property("text") or "").replace(" ", " ").split())
            if t:
                out.append(t)
    return out


def service_get(path):
    """The demo service's own answer, read with the window's token: the proof is the service's record."""
    import urllib.request
    b = bridge()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(b.property("endpoint") + path, headers={"Authorization": "Bearer " + b.property("token")})
    with opener.open(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def connected():
    return bool(js("window.tabConnected"))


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


def models_dir():
    return STATE / "demo" / "setup-walk" / "models" / "demo"


def model_files():
    """Each demo model file: whether it is there and matches the served file's SHA-256."""
    from host.demo_setup import DEMO_MODELS, demo_bytes_sha256
    out = {}
    for ident, _name, n in DEMO_MODELS:
        p = models_dir() / (ident + ".bin")
        out[ident] = p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == demo_bytes_sha256(ident, n)
    return out


def sample(samples):
    s = jsj("({ setup: setup.visible, stage: setup.stage, progress: setup.progress, words: setup.words, paused: setup.card.paused,"
            " bridgeStage: installationBridge.stage, fraction: installationBridge.fraction, busy: installationBridge.busy,"
            " complete: installationBridge.complete, repairing: installationBridge.repairing, repairShown: window.repairShown,"
            " workspace: workspace.enabled, t: Date.now() })")
    samples.append(s)
    return s


BEHIND = [(Qt.Key_A, Qt.ControlModifier), (Qt.Key_Delete, Qt.NoModifier), (Qt.Key_Return, Qt.ControlModifier),
          (Qt.Key_L, Qt.ControlModifier), (Qt.Key_0, Qt.ControlModifier)]


# ---------------------------------------------------------------------------------------------------------- scenarios
def setup_first_run():
    size(*SIZES[0])
    yield ("wait", lambda: bool(js("setup.visible")), 30)
    yield ("sleep", 0.6)
    samples = []
    first = sample(samples)
    start = control("Start setup")
    found["licence_step"] = {"stage": first["stage"], "workspace_enabled": first["workspace"], "dialog_open": bool(js("window.dialogOpen")),
                             "start_disabled": bool(start is not None and start.property("disabled")),
                             "start_reason": str(start.property("disabledReason")) if start is not None else None,
                             "engine_started": bool(bridge().property("engineStarted"))}
    yield from shoot("licence")
    before = jsj("({ images: session.images.length, checked: session.checkedCount, table: workspace.tableShown })")
    for k, m in BEHIND:
        key(k, m)
        yield ("sleep", 0.1)
    found["keys_behind_changed_nothing"] = before == jsj("({ images: session.images.length, checked: session.checkedCount, table: workspace.tableShown })")
    press("I accept the licences of the app and its models")
    yield ("sleep", 0.3)
    found["accepted"] = bool(js("installationBridge.accepted"))
    press("Start setup")
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and not (sample(samples)["stage"] == 1 and samples[-1]["fraction"] > 0.55):
        yield ("sleep", 0.1)
    yield from shoot("downloading")
    found["pause_pressed"] = press("Pause")
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and sample(samples)["bridgeStage"] != "paused":
        yield ("sleep", 0.1)
    p = sample(samples)
    found["paused"] = {"stage": p["bridgeStage"], "card_paused": p["paused"], "fraction": p["fraction"],
                       "words": " ".join(str(w) for w in words_under(shown("dialogFrame")) if "Paused" in w),
                       "parts_kept": len(list(models_dir().parent.rglob("*.part"))) if models_dir().parent.exists() else 0}
    yield from shoot("paused")
    found["resume_pressed"] = press("Resume")
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and not sample(samples)["complete"]:
        yield ("sleep", 0.1)
    yield ("sleep", 0.6)
    fr = [s["fraction"] for s in samples if s["busy"]]
    found["fractions_never_go_back"] = all(b >= a for a, b in zip(fr, fr[1:]))
    found["fraction_values"] = len({round(x, 3) for x in fr})
    found["stages_seen"] = sorted({s["stage"] for s in samples})
    found["words_seen"] = sorted({s["words"] for s in samples if s["words"]})[:12]
    found["workspace_disabled_throughout"] = all(not s["workspace"] for s in samples if s["setup"])
    found["complete"] = bool(js("installationBridge.complete"))
    found["setup_hidden_after"] = not bool(js("setup.visible"))
    found["model_files"] = model_files()
    found["written_under_state"] = all(Path(v).resolve().is_relative_to(STATE.resolve())
                                       for v in json.loads((STATE / "demo" / "folders.json").read_text(encoding="utf-8")).values() if v)
    if DRY:
        found["engine_ready_after"] = bool(bridge().property("ready"))
        found["needs_live"].append("engine_ready_after: the engine starts after setup only with the service (a fixture starts none)")
    else:
        # the host hands the window its endpoint only once the engine is ready (host/app.py finish_health); the window is
        # connected when its own first /health answer lands (Main.qml tabConnected), a moment later, so the walk waits
        # for both, as host.app --smoke does; how long the window took after ready is kept
        deadline, ready_at = time.monotonic() + 90, None
        while time.monotonic() < deadline and not (bridge().property("ready") and connected()):
            if ready_at is None and bridge().property("ready"):
                ready_at = time.monotonic()
            yield ("sleep", 0.25)
        found["engine_ready_after"] = bool(bridge().property("ready"))
        found["connected_after"] = connected()
        found["connected_s_after_ready"] = round(time.monotonic() - ready_at, 2) if ready_at is not None else 0.0


def repair():
    """Repair is a progress card over the workspace, never first-run setup; it restores what is missing."""
    size(*SIZES[0])
    yield ("wait", connected, 60)
    if not DRY:
        yield ("wait", lambda: bool(bridge().property("ready")), 90)
    yield ("sleep", 0.6)
    found["complete_at_start"] = bool(js("installationBridge.complete"))
    found["setup_shown_at_start"] = bool(js("setup.visible"))
    gone = models_dir() / "demo-image-model.bin"
    gone.unlink()
    found["removed"] = gone.name
    key(Qt.Key_Comma, Qt.ControlModifier)
    yield ("sleep", 0.6)
    click_at("pageRow:6")
    yield ("sleep", 0.5)
    btn = control("Repair installation…")
    found["maintenance_repair"] = {"found": btn is not None, "disabled": bool(btn is not None and btn.property("disabled")),
                                   "reason": str(btn.property("disabledReason") or "") if btn is not None else ""}
    yield from shoot("maintenance")
    if btn is not None and not btn.property("disabled"):
        click(btn)
    else:
        # the merged Main offers Repair wherever installationBridge.available (a setup walk is): a disabled button here
        # is a failure, recorded, and the walk asks no handler behind it
        found["stopgaps"].append("Repair installation… was not offered on the setup walk's demo; Repair was not asked")
    yield ("sleep", 0.6)
    found["confirm"] = jsj("({ open: confirm.open, title: confirm.title, message: confirm.message })")
    found["confirm_pressed"] = press("Repair", shown("confirmDialog"))
    samples = []
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and not sample(samples)["busy"]:
        yield ("sleep", 0.05)
    shot = False
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and sample(samples)["busy"]:
        if not shot and samples[-1]["fraction"] > 0.45:
            shot = True
            found["card_words_midway"] = words_under(shown("dialogFrame"))
            yield from shoot("repairing")
        yield ("sleep", 0.1)
    yield ("sleep", 0.6)
    sample(samples)
    run = [s for s in samples if s["busy"]]
    found["repair_ran"] = bool(run)
    found["card_shown_while_running"] = all(s["repairShown"] for s in run) if run else False
    found["setup_never_shown"] = not any(s["setup"] for s in samples)
    found["complete_throughout"] = all(s["complete"] for s in run) if run else False
    found["repairing_flag"] = all(s["repairing"] for s in run) if run else False
    found["fractions_never_go_back"] = all(b["fraction"] >= a["fraction"] for a, b in zip(run, run[1:]))
    found["workspace_disabled_while_running"] = all(not s["workspace"] for s in run) if run else False
    found["card_closed_after"] = not bool(js("window.repairShown"))
    found["end_stage"] = samples[-1]["bridgeStage"]
    found["model_files"] = model_files()
    if DRY:
        found["engine_ready_after"] = bool(bridge().property("ready"))
        found["needs_live"].append("engine_ready_after: the engine stopped for the repair starts again only with the service")
    else:
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline and not bridge().property("ready"):
            yield ("sleep", 0.25)
        found["engine_ready_after"] = bool(bridge().property("ready"))


def prefs_change():
    """A Preferences change reaches the service (/api/settings) and comes back (the dialog opened again)."""
    size(*SIZES[0])
    yield ("wait", connected, 60)
    yield ("sleep", 0.6)
    keys = ("memory_profile", "split", "notify")
    found["before"] = {k: (service_get("/api/settings") if not DRY else jsj("session.serviceSettings")).get(k) for k in keys}
    key(Qt.Key_Comma, Qt.ControlModifier)
    yield ("sleep", 0.6)
    click_at("pageRow:4")
    yield ("sleep", 0.5)
    # within the dialog only: the cost band behind it can show a "Use less memory" button of its own (small cards)
    press("Use less memory", shown("prefsPage"))
    press("Use both GPUs for one image", shown("prefsPage"))
    yield ("sleep", 0.3)
    yield from shoot("graphics-changed")
    click_at("pageRow:0")
    yield ("sleep", 0.4)
    press("Tell me when a batch finishes", shown("prefsPage"))
    yield ("sleep", 0.3)
    found["draft"] = jsj("({ memory_profile: prefsDialog.draft.memoryProfile, split: prefsDialog.draft.split, notify: prefsDialog.draft.notify })")
    press("Save", shown("dialogFrame"))
    yield ("sleep", 1.2)
    found["dialog_closed_on_save"] = not bool(js("prefsDialog.open"))
    if DRY:
        sent = jsj("service.sent.filter(function (r) { return r.path === '/api/settings' })") or []
        found["request"] = sent[-1]["body"] if sent else None
        found["needs_live"].append("service_after and came_back: a recording answers a settings POST with {ok: true}, so the "
                                   "service's own settings after it need the live service")
    else:
        after = service_get("/api/settings")
        found["service_after"] = {k: after.get(k) for k in keys}
    key(Qt.Key_Comma, Qt.ControlModifier)
    yield ("sleep", 0.6)
    click_at("pageRow:4")
    yield ("sleep", 0.5)
    found["came_back"] = jsj("({ memory_profile: prefsDialog.draft.memoryProfile, split: prefsDialog.draft.split, notify: prefsDialog.draft.notify })")
    radios = {}
    for t in ("Auto", "Original settings", "Use less memory"):
        c = control(t, shown("prefsPage"))
        radios[t] = bool(c is not None and c.property("chosen"))
    found["radio_chosen"] = [t for t, v in radios.items() if v]
    yield from shoot("graphics-reopened")
    js("prefsDialog.close()")


def graphics_machine():
    """Preferences > Graphics on the injected machine: each figure on the page beside the service's own answer."""
    size(*SIZES[0])
    yield ("wait", connected, 60)
    yield ("sleep", 0.6)
    key(Qt.Key_Comma, Qt.ControlModifier)
    yield ("sleep", 0.6)
    found["page_row"] = click_at("pageRow:4")
    yield ("sleep", 0.6)
    found["page"] = js("prefsDialog.page")
    words = words_under(shown("prefsPage"))
    found["words"] = words
    found["card_rows"] = [w for w in words if w.startswith("GPU ") or w.startswith("NVIDIA ")]
    found["dialog_machine"] = jsj("prefsDialog.machine")
    split = control("Use both GPUs for one image", shown("prefsPage"))
    found["split"] = {"disabled": bool(split is not None and split.property("disabled")),
                      "chosen": bool(split is not None and split.property("chosen")),
                      "reason": str(split.property("disabledReason") or "") if split is not None else "",
                      "sentence": " ".join(str(split.property("shownSentence") or "").replace(" ", " ").split()) if split is not None else ""}
    if DRY:
        health, settings = jsj("session.health"), jsj("session.serviceSettings")
    else:
        health, settings = service_get("/health"), service_get("/api/settings")
    mem = (health.get("engine") or {}).get("memory") or {}
    found["service"] = {"cards": [{"name": c.get("name"), "mem_total_gb": c.get("mem_total_gb")} for c in settings.get("available_gpus") or []],
                        "profiles": [p.get("name") for p in mem.get("profiles") or []],
                        "auto_balanced_max_gb": mem.get("auto_balanced_max_gb"), "limits": health.get("limits"),
                        "ram_cap_gb": settings.get("ram_cap_gb")}
    yield from shoot("graphics")
    js("prefsDialog.close()")


def whats_new():
    """One What's new card once after an update (host/whats_new.py; Main.qml whatsNewWanted, the merge's lines).
    The state folder kept an older version, so the card is due: it opens by itself, and Close marks it seen."""
    size(*SIZES[0])
    yield ("sleep", 1.0)
    found["at_start"] = jsj("({ due: !!hostBridge.whatsNewDue, wanted: !!window.whatsNewWanted, setup: !!window.setupShown,"
                            " fixture: !!service.fixtureMode, open: !!whatsNew.open })")
    yield ("wait", lambda: bool(js("whatsNew.open")), 30)
    yield ("sleep", 0.6)
    found["opened_by_itself"] = bool(js("whatsNew.open"))
    found["due_while_open"] = bool(js("hostBridge.whatsNewDue"))
    found["title"] = str(js("whatsNew.title"))
    yield from shoot("whats-new")
    found["close_pressed"] = press("Close", shown("dialogFrame"))
    yield ("sleep", 0.6)
    found["closed"] = not bool(js("whatsNew.open"))
    found["due_after"] = bool(js("hostBridge.whatsNewDue"))
    from host import host_prefs
    found["kept_version"] = host_prefs.read(host.state_folder(STATE, demo=True), "lastVersion")
    found["version"] = str(js("hostBridge.versionText"))


SCENARIOS = {"setup_first_run": setup_first_run, "repair": repair, "prefs_change": prefs_change, "graphics_machine": graphics_machine,
             "whats_new": whats_new}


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
if SCENARIO in ("setup_first_run", "repair"):
    args.append("--setup-walk")
if SCENARIO == "repair":
    # the demo installation complete before the window opens, as a first run leaves it (the same files, in this process)
    from host.demo_setup import DemoInstallation
    saved = os.environ.get("CU_DEMO_SETUP_BYTES_PER_S")
    os.environ["CU_DEMO_SETUP_BYTES_PER_S"] = "0"
    DemoInstallation(ROOT, host.state_folder(STATE, demo=True)).run(accept_terms=True)
    if saved is None:
        os.environ.pop("CU_DEMO_SETUP_BYTES_PER_S")
    else:
        os.environ["CU_DEMO_SETUP_BYTES_PER_S"] = saved
if SCENARIO == "whats_new":
    # an update: the state folder kept an older version (host/whats_new.py), so the card is due once
    from host import host_prefs
    _st = host.state_folder(STATE, demo=True)
    _st.mkdir(parents=True, exist_ok=True)
    host_prefs.write(_st, "lastVersion", "4.9.0")      # older than any release of this app
if FIXTURE:
    args += ["--state-fixture", FIXTURE]
QtQml.QQmlApplicationEngine = CapturedEngine
QtWidgets.QApplication = DrivenApplication
code = host.main(args)
print("EXIT", code, flush=True)
raise SystemExit(code)
