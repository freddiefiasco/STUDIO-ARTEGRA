"""Drive the real v6 window through one of WP5's walks and print what it found as JSON.

    python -B tests/qa/early_wp5_drive.py <scenario> <state_dir>       prints FOUND <json> and exits 0

Scenarios (the window: status row, cost band, guides, menus and Main's dialogs):
- launch_first: a new state folder. The import page's engine line before the service answers (no figure: none is kept
  yet), then the service's /health engine.start kept with the state folder's preferences once it answers.
- launch_restored: the same state folder again. The line before the answer names the kept figure; the workspace is
  restored ("Restored N images from the last session.").
- engine_restarts: the engine ends, and each of the window's three restarts ends again before it is ready: the status
  row says each attempt, then "The engine stopped." with Restart engine (clicked), and the band says what to do.
- one_card_failing: two fake cards, the first one to start fails (CU_FAKE_FAULT=nostart): that card's words, Try GPU N
  again clicked, the Upscale dialog's time said for the card that works.
- reconnect: the service is paused (its process suspended) for longer than /health's timeout: the status row reads
  Reconnecting with its seconds and no Restart engine, the band waits, then the answers come back with no restart.
- close_running: closing while a batch runs: the prompt's title, its three answers in order, its finish clock equal to
  the band's; Esc keeps it open; the prompt goes when the batch ends.
- update_check: Help > Check for updates… clicked, on a recorded GitHub answer (--update-fixture, never the network;
  V6_EARLY_UPDATE names the recording, default with-beta-2.json): the dialog's title, words and answers.
- small_card_batch: one fake 12 GB card (CU_FAKE_GPU_NAME, CU_FAKE_GPU_MEM_GB, CU_FAKE_VRAM_FREE) on a 64 GB PC
  (ENHANCER_TEST_RAM_GB): no low-memory warning, the band's tooltip says the service's small-card sentence before and
  during the batch, and the batch finishes.

graphics card. Dry run: with V6_EARLY_FIXTURE=<fixture.json> the host plays that recording (--state-fixture) and starts no
service and no engine (host/app.py); each scenario then records which of its findings need the live service
("needs_live") and which stand-ins it used ("stand_ins").
Shots: with V6_EARLY_SHOTS=<dir>, <scenario>-<shot>-<W>x<H>-<pct>.png and the window's zone report (.json) at 1920 x 1080
and 1280 x 800, at the process scale (QT_SCALE_FACTOR, which tests/test_early_wp5_live.py sets from V6_EARLY_SCALE).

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
UPDATE = os.environ.get("V6_EARLY_UPDATE", "with-beta-2.json")

from PySide6 import QtQml, QtWidgets                      # noqa: E402
from PySide6.QtCore import QPoint, Qt, QTimer             # noqa: E402
from PySide6.QtQml import QQmlExpression                  # noqa: E402
from PySide6.QtTest import QTest                          # noqa: E402

from host import app as host                              # noqa: E402

engines = []
found = {"scenario": SCENARIO, "mode": "dry run on a fixture (no service)" if DRY else "live (demo service, fake engine)",
         "needs_live": [], "stand_ins": [], "targets": {}}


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
    return json.loads(js("JSON.stringify(" + code + ")"))


def bridge():
    return engines[0].rootContext().contextProperty("hostBridge")


def key(k, mod=Qt.NoModifier):
    QTest.keyClick(window(), k, mod)


def picture(name, size=(320, 240)):
    """A synthetic picture (no private images)."""
    from PIL import Image
    path = STATE / name
    w, h = size
    img = Image.new("RGB", (w, h))
    img.putdata([((x * 7) % 256, (y * 5) % 256, ((x // 16 + y // 16) % 2) * 160 + 40) for y in range(h) for x in range(w)])
    img.save(path)
    return str(path)


def connected():
    return bool(js("window.tabConnected"))


def wait_images(n):
    return lambda: int(js("session.images.length")) >= n and bool(js("session.images.every(function (im) { return im.w > 0 })"))


def items_under(root):
    stack = list(root.childItems()) if root is not None else []
    while stack:
        item = stack.pop(0)
        stack.extend(item.childItems())
        yield item


def named(prop, value):
    """The first visible item whose property (objectName, a11yName, text) is this value."""
    for item in items_under(window().contentItem()):
        try:
            v = item.objectName() if prop == "objectName" else item.property(prop)
        except Exception:                                    # an item without the property
            continue
        if v == value and item.isVisible() and item.width() > 0 and item.height() > 0:
            return item
    return None


def at(name):
    """The middle of a named target (Main.targetRect, as the capture's real input finds it), in window coordinates."""
    r = js(f"JSON.stringify(window.targetRect('{name}'))")
    r = json.loads(r) if r and r != "null" else None
    return QPoint(int(r[0] + r[2] / 2), int(r[1] + r[3] / 2)) if r else None


def click_target(name, label=None):
    """Click a named target the way a person does; records whether it was found (the dry run's first proof)."""
    pt = at(name)
    found["targets"][label or name] = pt is not None
    if pt is None:
        raise RuntimeError(f"target not found: {name}")
    QTest.mouseMove(window(), pt)
    QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, pt)


def click_item(item, label):
    found["targets"][label] = item is not None
    if item is None:
        raise RuntimeError(f"target not found: {label}")
    p = item.mapToScene(item.boundingRect().center())
    pt = QPoint(int(p.x()), int(p.y()))
    QTest.mouseMove(window(), pt)
    QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, pt)


def status_button(text):
    """The status row's action button that says this (its accessible name is the whole words)."""
    row = named("objectName", "statusRow")
    if row is None:
        return None
    for item in items_under(row):
        try:
            if item.property("a11yName") == text and item.isVisible() and item.width() > 0:
                return item
        except Exception:
            continue
    return None


def shot(label):
    """The window as it stands, at each size (only with V6_EARLY_SHOTS); back to 1920 x 1080 after."""
    if not SHOTS:
        return
    out = Path(SHOTS)
    out.mkdir(parents=True, exist_ok=True)
    pct = int(round(float(os.environ.get("QT_SCALE_FACTOR", "1") or 1) * 100))
    for w, h in SIZES:
        js(f"window.minimumWidth = 0; window.minimumHeight = 0; window.width = {w}; window.height = {h}")
        for _ in range(8):
            QtWidgets.QApplication.processEvents()
            time.sleep(0.04)
        name = f"{SCENARIO}-{label}-{w}x{h}-{pct}"
        window().grabWindow().save(str(out / (name + ".png")))
        js("window.sceneReportAsk = window.sceneReportAsk + 1")
        rep = json.loads(js("window.sceneReport") or "{}")
        rep.update(name=name, walk=SCENARIO, dry=DRY)
        (out / (name + ".json")).write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    js("window.width = 1920; window.height = 1080")
    # the window lays out again at 1920 x 1080 before the walk's next click (the merge's whole-suite run with shots on:
    # clicks right after the shots missed their targets, as before the 1.5 s warm-up the walks take after any resize)
    for _ in range(30):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.05)


def quick_shot(label):
    """The window at its current size only (1920 x 1080 in the walks), for a moment a resize would let pass."""
    if not SHOTS:
        return
    out = Path(SHOTS)
    out.mkdir(parents=True, exist_ok=True)
    pct = int(round(float(os.environ.get("QT_SCALE_FACTOR", "1") or 1) * 100))
    name = f"{SCENARIO}-{label}-1920x1080-{pct}"
    window().grabWindow().save(str(out / (name + ".png")))
    js("window.sceneReportAsk = window.sceneReportAsk + 1")
    rep = json.loads(js("window.sceneReport") or "{}")
    rep.update(name=name, walk=SCENARIO, dry=DRY)
    (out / (name + ".json")).write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")


def size_1080():
    js("window.minimumWidth = 0; window.minimumHeight = 0; window.width = 1920; window.height = 1080")


def need(what):
    found["needs_live"].append(what)


def stand_in(what):
    found["stand_ins"].append(what)


# ---------------------------------------------------------------------------------------------------------- scenarios
def launch_first():
    """A new state folder: no figure before the first answer; the answer's engine.start kept for the next launch."""
    found["line_before_answer"] = str(js("window.importEngineLine()"))
    found["kept_before"] = jsj("prefs.value('engineStart', null)")
    if DRY:
        # a recording is answered at once: the moment before the answer is stood in for by the session's own flag
        stand_in("line_before_answer: read with session.healthSeen set false (a recording answers before the first frame)")
        js("session.healthSeen = false")
        found["line_before_answer"] = str(js("window.importEngineLine()"))
        js("session.healthSeen = true")
    shot("before-answer")
    yield ("wait", connected, 90)
    yield ("wait", lambda: bool(js("session.health !== null")), 30)
    yield ("sleep", 0.6)
    found["engine_start"] = jsj("session.health && session.health.engine ? (session.health.engine.start || null) : null")
    found["kept_after"] = jsj("prefs.value('engineStart', null)")
    found["kept_equals_answer"] = bool(found["engine_start"]) and found["kept_after"] == {
        "first_start_s": found["engine_start"].get("first_start_s"), "measured": bool(found["engine_start"].get("measured"))}
    if not DRY:
        js(f"window.addPaths({json.dumps([picture('first-a.png'), picture('first-b.png')])})")
        yield ("wait", wait_images(2), 30)
        yield ("sleep", 0.6)
    else:
        need("images added and kept for launch_restored (a recording keeps no images)")
    found["images"] = int(js("session.images.length"))
    found["status"] = str(js("window.statusState().words || ''"))
    shot("answered")


def launch_restored():
    """The same state folder again: the kept figure before the answer; the workspace restored when it answers."""
    found["kept_before"] = jsj("prefs.value('engineStart', null)")
    if DRY:
        stand_in("line_before_answer: session.healthSeen set false for the read; the kept figure written first by "
                 "window.rememberEngineStart from the recording's answer")
        js("window.rememberEngineStart(session.health)")
        js("session.healthSeen = false")
    found["line_before_answer"] = str(js("window.importEngineLine()"))
    found["status_before_answer"] = str(js("window.statusState().words || ''"))
    if DRY:
        js("session.healthSeen = true")
    shot("before-answer")
    yield ("wait", connected, 90)
    yield ("wait", lambda: int(js("session.images.length")) > 0, 30)
    yield ("sleep", 1.0)
    found["images"] = int(js("session.images.length"))
    found["restored_count"] = int(js("session.restoredCount"))
    found["toast"] = str(js("toastItem.shown ? toastItem.text : ''"))
    found["viewed"] = str(js("session.viewedId"))
    found["cost"] = jsj("window.costState()")
    shot("restored")


def shown_tips():
    """The whole text of every tooltip that is up (Main.tipReport cuts each to 160 characters for the zone report)."""
    out = []
    for item in items_under(window().contentItem()):
        try:
            if item.property("tipShown") is True and item.property("tipText"):
                out.append(str(item.property("tipText")))
        except Exception:                                    # an item without the properties
            continue
    return out


def engine_restarts():
    """Three restarts, each ended before it is ready; then the window stops, says so, and Restart engine starts it."""
    yield ("wait", connected, 90)
    size_1080()
    if DRY:
        yield ("sleep", 0.6)                                  # the status row lays out its actions after the resize
        found["status"] = str(js("window.statusState().words || ''"))
        found["status_actions"] = jsj("(window.statusState().actions || []).map(function (a) { return a.text })")
        found["band"] = jsj("[window.costState().line1 || '', window.costState().line2 || '']")
        shot("recorded")
        # found, never clicked: Restart engine calls hostBridge.start(), which would start the demo service
        for a in found["status_actions"]:
            found["targets"]["status action " + a] = status_button(a) is not None
        need("attempts_seen, the words at each attempt, gave_up, ready_after_restart: the engine is the live service's "
             "(the dry run finds Restart engine but does not press it: it starts the service)")
        return
    js(f"window.addPaths({json.dumps([picture('r1.png'), picture('r2.png')])})")
    yield ("wait", wait_images(2), 30)
    attempts, words = [], []
    bridge().service.close()
    for k in (1, 2, 3):
        yield ("wait", lambda: int(js("window.restartAttempt")) == k and bool(js("hostBridge.busy")), 90)
        attempts.append(int(js("window.restartAttempt")))
        if k == 2:
            # one grab at the window's own size, with no resize: the two-size shot held the walk long enough for the
            # fake engine's restart to finish (the merge's run with shots on), so the next attempt never came
            quick_shot("attempt-2")
        words.append(str(js("window.statusState().words || ''")))
        yield ("sleep", 0.3)
        bridge().service.close()
    yield ("wait", lambda: bool(js("window.engineGaveUp")) or bool(js("hostBridge.ready")), 90)
    yield ("sleep", 1.5)
    found["attempts_seen"] = attempts
    found["attempt_words"] = words
    found["gave_up"] = bool(js("window.engineGaveUp"))
    found["status"] = str(js("window.statusState().words || ''"))
    found["status_actions"] = jsj("(window.statusState().actions || []).map(function (a) { return a.text })")
    found["band"] = jsj("[window.costState().line1 || '', window.costState().line2 || '']")
    shot("gave-up")
    click_item(status_button("Restart engine"), "Restart engine")
    yield ("wait", lambda: bool(js("hostBridge.ready")), 120)
    yield ("wait", lambda: not bool(js("session.lostEngine")), 30)
    found["ready_after_restart"] = True
    found["gave_up_after_restart"] = bool(js("window.engineGaveUp"))


def one_card_failing():
    """CU_FAKE_GPUS=2, CU_FAKE_FAULT=nostart: one card fails to start, the other works."""
    yield ("wait", connected, 90)
    size_1080()
    if not DRY:
        # the service starts a card when work needs it (service/runner.py _sync_workers in the scheduler loop), so the
        # fault shows once an image is queued: one image starts the cards, the other is the one the dialog's time is for
        # (the merge's live run: the walk waited for a failure at launch that the live service never makes)
        # each card its own image: with Use both GPUs for one image on (two cards' default), one image starts both cards
        # as one engine, and the service's retry of that start hides which card failed
        js("service.post('/api/settings', { split: false }, null, { quiet: true })")
        yield ("sleep", 1.0)
        js(f"window.addPaths({json.dumps([picture('c1.png'), picture('c2.png')])})")
        yield ("wait", wait_images(2), 30)
        js("session.checkOnly(function (im) { return im.name === 'c1.png' }); window.startBatch()")
    def card_off():
        found["workers"] = jsj("session.workers.map(function (w) { return { gpu: w.gpu, state: w.state, starts: w.starts || 0 } })")
        return bool(js("session.failedCards.length > 0"))
    yield ("wait", card_off, 60)
    yield ("sleep", 0.5)
    found["workers"] = jsj("session.workers.map(function (w) { return { gpu: w.gpu, state: w.state, starts: w.starts || 0 } })")
    found["status"] = jsj("window.statusState()")
    shot("card-off")
    if not DRY:
        js("session.checkOnly(function (im) { return im.name === 'c2.png' })")
        yield ("wait", lambda: bool(js("session.estimate !== null && session.estimate.known")), 30)
    found["dialog_time"] = str(js("window.dialogTimeWords()"))
    found["cost"] = jsj("window.costState()")
    acts = found["status"].get("actions") or []
    sent_before = int(js("service.sent ? service.sent.length : 0")) if DRY else 0
    if acts:
        click_item(status_button(acts[0]["text"]), "status action " + acts[0]["text"])
        yield ("sleep", 0.6)
    if DRY:
        found["retry_request"] = jsj("(service.sent || []).slice(%d).map(function (r) { return r.method + ' ' + r.path })" % sent_before)
        need("card_back: whether the card starts again after Try GPU N again needs the live service")
        return
    yield ("wait", lambda: bool(js("session.failedCards.length === 0")) or bool(js("session.failedCards.length > 0 && (session.failedCards[0].starts || 0) >= 2")), 90)
    found["card_back"] = bool(js("session.failedCards.length === 0"))
    found["status_after"] = str(js("window.statusState().words || ''"))


def _suspend(pid, on):
    """Pause or resume the demo service's process (its own child, in the host's Windows Job), as a hung service is."""
    import ctypes
    h = ctypes.windll.kernel32.OpenProcess(0x0800, False, int(pid))          # PROCESS_SUSPEND_RESUME
    if not h:
        raise RuntimeError("could not open the service process")
    try:
        fn = ctypes.windll.ntdll.NtSuspendProcess if on else ctypes.windll.ntdll.NtResumeProcess
        if fn(h) != 0:
            raise RuntimeError("could not pause or resume the service process")
    finally:
        ctypes.windll.kernel32.CloseHandle(h)


def reconnect():
    """The service stops answering while it still runs; the window reconnects with no restart."""
    yield ("wait", connected, 90)
    size_1080()
    if DRY:
        found["status"] = jsj("window.statusState()")
        found["band"] = jsj("[window.costState().line1 || '', window.costState().line2 || '']")
        stand_in("the live rule: window.engineHeld set true and the session's answers marked lost 9 s ago")
        js("session.lostEngine = true; session.lostSince = session.nowMs - 9000; window.engineHeld = true")
        yield ("sleep", 0.2)
        found["status_live_rule"] = jsj("window.statusState()")
        shot("reconnecting")
        need("the service paused under the window, its answers lost after /health's 6 s timeout, then back with no restart")
        return
    js(f"window.addPaths({json.dumps([picture('n1.png')])})")
    yield ("wait", wait_images(1), 30)
    pid = bridge().service.pid
    _suspend(pid, True)
    try:
        yield ("wait", lambda: bool(js("session.lostEngine")), 40)
        yield ("sleep", 2.2)
        found["status"] = jsj("window.statusState()")
        found["band"] = jsj("[window.costState().line1 || '', window.costState().line2 || '']")
        found["host_ready_while_paused"] = bool(js("hostBridge.ready"))
        shot("reconnecting")
    finally:
        _suspend(pid, False)
    yield ("wait", lambda: not bool(js("session.lostEngine")), 60)
    yield ("sleep", 0.5)
    found["back"] = True
    found["restart_attempts"] = int(js("window.restartAttempt"))
    found["status_after"] = str(js("window.statusState().words || ''"))


def close_running():
    """The close prompt while a batch runs: its words, Esc keeps the window, and it goes when the batch ends."""
    yield ("wait", connected, 90)
    size_1080()
    if not DRY:
        js(f"window.addPaths({json.dumps([picture('k1.png'), picture('k2.png')])})")
        yield ("wait", wait_images(2), 30)
        js("session.checkAll(true); window.startBatch()")
        yield ("wait", lambda: bool(js("session.running && window.batchFinish.known")), 60)
        yield ("sleep", 1.0)
    found["running"] = bool(js("session.running"))
    window().close()
    yield ("sleep", 0.6)
    found["prompt_open"] = bool(js("confirm.open"))
    found["prompt_title"] = str(js("confirm.title"))
    found["prompt_actions"] = jsj("confirm.actions.map(function (a) { return a.text })")
    found["prompt_message"] = str(js("confirm.message"))
    found["finish"] = str(js("window.batchFinish.clock"))
    found["band_line2"] = str(js("workspace.panel.costBand.shownLine2"))
    found["focused_answer"] = str(js("confirm.actions[confirm.focusIndex] ? confirm.actions[confirm.focusIndex].text : ''"))
    found["targets"]["dialogAction0 (Keep open)"] = named("objectName", "dialogAction0") is not None
    shot("prompt")
    key(Qt.Key_Escape)
    yield ("sleep", 0.5)
    found["open_after_escape"] = bool(js("confirm.open"))
    found["window_after_escape"] = bool(js("window.visible"))
    found["running_after_escape"] = bool(js("session.running"))
    if DRY:
        need("prompt_open_after_end: the batch ending needs the live service (a recording's batch never ends)")
        return
    window().close()
    yield ("sleep", 0.5)
    found["prompt_again"] = bool(js("confirm.open"))
    yield ("wait", lambda: not bool(js("session.running")), 240)
    yield ("sleep", 0.8)
    found["prompt_open_after_end"] = bool(js("confirm.open"))
    found["window_still_open"] = bool(js("window.visible"))


def update_check():
    """Help > Check for updates… on a recorded GitHub answer (--update-fixture): the dialog, its words, its answers."""
    yield ("wait", connected, 90)
    size_1080()
    found["update_recording"] = UPDATE
    found["state_before"] = str(js("updateBridge.state"))
    click_target("menuTitle:3", "Help menu")
    yield ("sleep", 0.4)
    found["help_items"] = jsj("menus.items.map(function (i) { return i.separator ? '-' : i.text })")
    k = found["help_items"].index("Check for updates…")
    click_target(f"menuItem:{k}", "Check for updates…")
    yield ("wait", lambda: str(js("updateBridge.state")) not in ("idle", "checking"), 30)
    yield ("sleep", 0.6)
    found["state"] = str(js("updateBridge.state"))
    found["dialog_open"] = bool(js("updateDialog.open"))
    found["dialog_title"] = str(js("updateDialog.title"))
    found["dialog_message"] = str(js("updateBridge.message"))
    found["dialog_actions"] = jsj("updateDialog.actions.map(function (a) { return a.text })")
    found["header_update"] = bool(js("updateBridge.state === 'available'"))
    shot("dialog")
    key(Qt.Key_Escape)
    yield ("sleep", 0.4)
    found["closed_by_escape"] = not bool(js("updateDialog.open"))


def small_card_batch():
    """One 12 GB card: no low-memory warning; the service's small-card sentence in the band's tooltip; the batch runs."""
    yield ("wait", connected, 90)
    size_1080()
    yield ("wait", lambda: bool(js("session.health !== null")), 30)
    found["profiles"] = jsj("session.health.engine && session.health.engine.memory ? session.health.engine.memory.profiles : []")
    if not DRY:
        js(f"window.addPaths({json.dumps([picture('s1.png', (1600, 1000)), picture('s2.png', (1600, 1000))])})")
        yield ("wait", wait_images(2), 30)
        js("session.checkAll(true)")
    yield ("wait", lambda: bool(js("session.estimate !== null && session.estimate.known")), 30)
    yield ("sleep", 0.4)
    found["tight"] = bool(js("window.tightMemory() !== null"))
    found["cost_before"] = jsj("window.costState()")
    found["notes_before"] = jsj("window.smallCardNotes(session.readyChecked)")
    QTest.mouseMove(window(), at("costBand"))
    found["targets"]["costBand (hover)"] = at("costBand") is not None
    yield ("sleep", 1.4)
    found["band_tip_shown"] = shown_tips()
    shot("band-tip")
    if DRY:
        need("cost_running, notes_running and done: the batch runs only on the live service (a recording's jobs never start)")
        return
    js("window.startBatch()")
    yield ("wait", lambda: bool(js("session.running")), 30)
    yield ("sleep", 1.0)
    found["cost_running"] = jsj("window.costState()")
    found["notes_running"] = jsj("window.smallCardNotes(session.activeImages)")
    yield ("wait", lambda: bool(js("session.images.every(function (im) { return im.run && im.run.state === 'done' })")), 240)
    found["done"] = True


SCENARIOS = {"launch_first": launch_first, "launch_restored": launch_restored, "engine_restarts": engine_restarts,
             "one_card_failing": one_card_failing, "reconnect": reconnect, "close_running": close_running,
             "update_check": update_check, "small_card_batch": small_card_batch}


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
            js("window.closingAccepted = true")
            QtWidgets.QApplication.instance().exit(2)

    QTimer.singleShot(200, tick)


class DrivenApplication(QtWidgets.QApplication):
    def exec(self):
        run(SCENARIOS[SCENARIO]())
        return super().exec()


QtQml.QQmlApplicationEngine = CapturedEngine
QtWidgets.QApplication = DrivenApplication
args = ["--demo", "--state", str(STATE), "--update-fixture", str(ROOT / "tests" / "fixtures" / "github-releases" / UPDATE)]
if FIXTURE:
    args += ["--state-fixture", FIXTURE]
code = host.main(args)
print("EXIT", code, flush=True)
raise SystemExit(code)
