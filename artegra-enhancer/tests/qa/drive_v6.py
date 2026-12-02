"""Drive the real v6 window (demo engine, offscreen) through one scenario and print its findings as JSON.

Used by tests/test_host_states.py, each scenario in its own process: python -B tests/qa/drive_v6.py <scenario> <state>.
The window, the screens and the service are the real ones; only the engine is the fake one and nothing is on screen.
Keys are sent to the window as key events, so they go through the same shortcuts as a person's key presses.
"""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

SCENARIO, STATE = sys.argv[1], Path(sys.argv[2])
START = time.perf_counter()                       # G17's proxy counts from here (the driver's own process start)
STATE.mkdir(parents=True, exist_ok=True)

from PySide6 import QtQml, QtWidgets                      # noqa: E402
from PySide6.QtCore import QObject, QPoint, QPointF, Qt, QTimer  # noqa: E402
from PySide6.QtQml import QQmlExpression                  # noqa: E402
from PySide6.QtTest import QTest                          # noqa: E402

from host import app as host                              # noqa: E402

engines = []
found = {}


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


def bridge():
    return engines[0].rootContext().contextProperty("hostBridge")


def key(k, mod=Qt.NoModifier):
    QTest.keyClick(window(), k, mod)


def picture(name, size=(320, 240)):
    """A synthetic picture (no private images), small unless a size is asked for."""
    from PIL import Image
    path = STATE / name
    w, h = size
    if (w, h) == (320, 240):
        img = Image.new("RGB", (w, h))
        img.putdata([((x * 7) % 256, (y * 5) % 256, ((x // 16 + y // 16) % 2) * 160 + 40) for y in range(h) for x in range(w)])
    else:
        img = Image.linear_gradient("L").resize((w, h)).convert("RGB")
    img.save(path)
    return str(path)


def connected():
    return bool(js("window.tabConnected"))


def items_under(root):
    stack = list(root.childItems()) if root is not None else []
    while stack:
        item = stack.pop(0)
        stack.extend(item.childItems())
        yield item


def shown(name):
    for item in items_under(window().contentItem()):
        if item.objectName() == name and item.isVisible() and item.width() > 0 and item.height() > 0:
            return item
    return None


def click(item, fx=0.5, fy=0.5):
    point = item.mapToScene(QPointF(item.width() * fx, item.height() * fy))
    QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, QPoint(int(point.x()), int(point.y())))


IN_WORKSPACE = "(function () { for (var p = window.activeFocusItem; p; p = p.parent) if (p.objectName === 'workspace') return true; return false })()"
FOCUS_PATH = "(function () { var out = []; for (var p = window.activeFocusItem; p; p = p.parent) if (p.objectName) out.push(p.objectName); return out.join('<') })()"
IN_DIALOG = "(function () { for (var p = window.activeFocusItem; p; p = p.parent) if (p.isAeDialog) return true; return false })()"


def focus():
    return {"path": str(js(FOCUS_PATH)), "in_workspace": bool(js(IN_WORKSPACE)), "in_dialog": bool(js(IN_DIALOG))}


def snapshot():
    """What a key behind a dialog could change: the images, their settings, the scope, the view, the open dialogs."""
    return json.loads(js("JSON.stringify({ images: session.images.length, settings: session.images.map(function (im) { return im.settings }),"
                         " checked: session.checkedCount, viewed: session.viewedId, view: workspace.canvas.viewMode, zoom: workspace.canvas.zoom,"
                         " table: workspace.tableShown, tableH: Math.round(workspace.tableH), panels: workspace.panelsHidden, upscale: upscaleDialog.open, jobs: session.activeImages.length })"))


def wait_images(n):
    return lambda: int(js("session.images.length")) >= n and bool(js("session.images.every(function (im) { return im.w > 0 })"))


BEHIND_KEYS = [(Qt.Key_Return, Qt.ControlModifier), (Qt.Key_Delete, Qt.NoModifier), (Qt.Key_A, Qt.ControlModifier),
               (Qt.Key_L, Qt.ControlModifier), (Qt.Key_1, Qt.ControlModifier | Qt.AltModifier), (Qt.Key_0, Qt.ControlModifier),
               (Qt.Key_F11, Qt.NoModifier), (Qt.Key_B, Qt.NoModifier), (Qt.Key_Right, Qt.NoModifier), (Qt.Key_End, Qt.NoModifier),
               (Qt.Key_0, Qt.NoModifier), (Qt.Key_Plus, Qt.NoModifier)]
# Space and Enter are left out on purpose: inside a dialog they press its focused button, as they should


# ---------------------------------------------------------------------------------------------------------- scenarios
def modal():
    """behind Preferences or About no key reaches the workspace, Tab stays inside, Esc closes and focus returns."""
    yield ("wait", connected, 60)
    js("window.minimumWidth = 0; window.minimumHeight = 0; window.width = 1280; window.height = 800")
    window().requestActivate()
    js(f"window.addPaths({json.dumps([picture('facade.png'), picture('court.png')])})")
    yield ("wait", wait_images(2), 30)
    yield ("sleep", 0.6)
    for name, opener in (("preferences", lambda: key(Qt.Key_Comma, Qt.ControlModifier)), ("about", lambda: js("aboutDialog.open = true"))):
        before = snapshot()
        opener()
        yield ("sleep", 0.6)
        found[name + "_open"] = bool(js("prefsDialog.open" if name == "preferences" else "aboutDialog.open"))
        found[name + "_workspace_disabled"] = not bool(js("workspace.enabled"))
        for k, m in BEHIND_KEYS:
            key(k, m)
        yield ("sleep", 0.3)
        found[name + "_changed"] = {k: v for k, v in snapshot().items() if before.get(k) != v}
        walk = []
        for _ in range(14):
            key(Qt.Key_Tab)
            walk.append(focus())
        found[name + "_tab_walk"] = [w["path"] for w in walk]
        found[name + "_tab_stayed_inside"] = all(w["in_dialog"] for w in walk)
        key(Qt.Key_Escape)
        yield ("sleep", 0.4)
        key(Qt.Key_Escape)
        yield ("sleep", 0.4)
        found[name + "_closed_by_escape"] = not bool(js("prefsDialog.open || aboutDialog.open"))
    key(Qt.Key_Return, Qt.ControlModifier)
    yield ("sleep", 0.5)
    found["ctrl_enter_after_close"] = bool(js("upscaleDialog.open"))


def clicked():
    """
    the keyboard, so Right, End, Space and Delete change nothing behind it; Esc closes it and the keys work again."""
    yield ("wait", connected, 60)
    js("window.minimumWidth = 0; window.minimumHeight = 0; window.width = 1280; window.height = 800")
    window().requestActivate()
    js(f"window.addPaths({json.dumps([picture('facade.png')])})")
    yield ("wait", wait_images(1), 30)
    yield ("sleep", 0.6)
    # the scale cells where the window draws them (Main.targetRect): a fixed height missed them once the panel took its
    # short form for Turbo's third mode row; inside the first cell, never on a border between two
    r = json.loads(js("JSON.stringify(window.targetRect('panel_scale'))"))
    QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, QPoint(int(r[0] + r[2] / 8), int(r[1] + r[3] / 2)))
    yield ("sleep", 0.3)
    found["focus_on_click"] = focus()
    before = snapshot()
    key(Qt.Key_Comma, Qt.ControlModifier)
    yield ("sleep", 0.6)
    found["focus_on_dialog"] = focus()
    for k in (Qt.Key_Right, Qt.Key_End, Qt.Key_Space, Qt.Key_Delete, Qt.Key_Down):
        key(k)
    yield ("sleep", 0.3)
    found["changed"] = {k: v for k, v in snapshot().items() if before.get(k) != v}
    key(Qt.Key_Escape)
    yield ("sleep", 0.3)
    key(Qt.Key_Escape)
    yield ("sleep", 0.4)
    found["closed"] = not bool(js("prefsDialog.open"))
    found["focus_after_close"] = focus()


def states():
    """launch shows the workspace at once (no setup steps) while the engine starts. When the engine
    stops, the workspace stays, the status row says so and restarts it, and unfinished images carry on."""
    seen = []
    found["setup_at_launch"] = bool(js("setup.visible"))
    found["workspace_at_launch"] = bool(js("workspace.visible"))
    found["import_page_at_launch"] = bool(js("workspace.importPage"))
    seen.append(str(js("window.importEngineLine()")))
    yield ("wait", connected, 60)
    found["engine_line_while_starting"] = seen[0]
    js(f"window.addPaths({json.dumps([picture('facade.png'), picture('court.png'), picture('lane.png')])})")
    yield ("wait", wait_images(3), 30)
    js("session.checkAll(true)")
    yield ("sleep", 0.5)
    js("window.startBatch()")
    yield ("wait", lambda: bool(js("session.running")), 30)
    yield ("sleep", 1.0)
    bridge().service.close()                                  # the engine stops under the window
    yield ("wait", lambda: bool(js("session.lostEngine || !hostBridge.ready")), 30)
    yield ("sleep", 0.3)
    found["workspace_after_stop"] = bool(js("workspace.visible && !workspace.importPage"))
    found["setup_after_stop"] = bool(js("setup.visible"))
    found["status_after_stop"] = str(js("window.statusState().words"))
    found["cost_after_stop"] = json.loads(js("JSON.stringify(window.costState())"))
    found["restart_attempt_after_stop"] = int(js("window.restartAttempt"))
    yield ("wait", lambda: bool(js("hostBridge.ready")), 90)
    yield ("wait", lambda: not bool(js("session.lostEngine")), 30)
    yield ("wait", lambda: bool(js("session.images.every(function (im) { return im.run && im.run.state === 'done' })")), 240)
    found["resumed_and_finished"] = True
    found["restart_attempts"] = int(js("window.restartAttempt"))


def gave_up():
    """
    before it is ready; then the window stops restarting, says so in the status row and the cost band, keeps every
    waiting row free of a clock time, and Restart engine starts it again."""
    yield ("wait", connected, 60)
    js(f"window.addPaths({json.dumps([picture('facade.png'), picture('court.png')])})")
    yield ("wait", wait_images(2), 30)
    attempts = []
    bridge().service.close()
    for k in (1, 2, 3):
        # the window's k-th restart has begun: its engine ends before it is ready
        yield ("wait", lambda: int(js("window.restartAttempt")) == k and bool(js("hostBridge.busy")), 60)
        attempts.append(int(js("window.restartAttempt")))
        yield ("sleep", 0.3)
        bridge().service.close()
    yield ("wait", lambda: bool(js("window.engineGaveUp")) or bool(js("hostBridge.ready")), 60)
    yield ("sleep", 1.5)
    found["attempts_seen"] = attempts
    found["gave_up"] = bool(js("window.engineGaveUp"))
    found["restarting_after"] = bool(js("hostBridge.busy"))
    found["status"] = str(js("window.statusState().words"))
    found["status_actions"] = json.loads(js("JSON.stringify((window.statusState().actions || []).map(function (a) { return a.text }))"))
    cost = json.loads(js("JSON.stringify(window.costState())"))
    found["band"] = [cost.get("line1", ""), cost.get("line2", "")]
    js("window.statusAction(0)")                                       # Restart engine
    yield ("wait", lambda: bool(js("hostBridge.ready")), 120)
    found["ready_after_restart"] = True
    found["gave_up_after_restart"] = bool(js("window.engineGaveUp"))


def oom():
    """an out-of-memory failure offers 'Try again using less memory' first; it turns on Save GPU memory and the
    image runs again and finishes."""
    yield ("wait", connected, 60)
    yield ("wait", lambda: bool(js("session.serviceSettings !== null")), 30)     # the settings answer arrives after health
    found["profile_before"] = str(js("session.serviceSettings ? session.serviceSettings.memory_profile : ''"))
    js(f"window.addPaths({json.dumps([picture('facade.png')])})")
    yield ("wait", wait_images(1), 30)
    js("window.startBatch()")
    yield ("wait", lambda: bool(js("session.images[0].run && session.images[0].run.state === 'failed'")), 120)
    yield ("sleep", 0.5)
    st = json.loads(js("JSON.stringify(window.statusState())"))
    found["status"] = st
    found["row_menu"] = json.loads(js("JSON.stringify(window.rowItems({ kind: 'image', id: session.images[0].id, im: session.images[0] }).map(function (i) { return i.text || '' }))"))
    os.environ.pop("CU_FAKE_FAULT", None)
    js("window.statusAction(0)")
    yield ("wait", lambda: bool(js("session.images[0].run && session.images[0].run.state === 'done'")), 180)
    found["profile_after"] = str(js("session.serviceSettings ? session.serviceSettings.memory_profile : ''"))
    found["second_run_done"] = True


def close():
    """closing while a batch runs asks; the prompt goes away when the batch ends; the window stays open."""
    yield ("wait", connected, 60)
    js(f"window.addPaths({json.dumps([picture('facade.png')])})")
    yield ("wait", wait_images(1), 30)
    js("window.startBatch()")
    yield ("wait", lambda: bool(js("session.running")), 30)
    window().close()
    yield ("sleep", 0.5)
    found["prompt_open"] = bool(js("confirm.open"))
    found["prompt_title"] = str(js("confirm.title"))
    found["prompt_actions"] = json.loads(js("JSON.stringify(confirm.actions.map(function (a) { return a.text }))"))
    yield ("wait", lambda: not bool(js("session.running")), 180)
    yield ("sleep", 0.8)
    found["prompt_open_after_end"] = bool(js("confirm.open"))
    found["window_still_open"] = bool(js("window.visible"))


def shortcuts():
    """the Shortcuts page is the window's own list of live bindings."""
    yield ("wait", connected, 60)
    key(Qt.Key_Slash, Qt.ControlModifier)
    yield ("sleep", 0.5)
    found["page"] = str(js("prefsDialog.open ? prefsDialog.page : ''"))
    found["listed"] = json.loads(js("JSON.stringify(window.shortcutList().map(function (k) { return k.keys.join('+') + ': ' + k.what }))"))
    found["bound"] = json.loads(js("JSON.stringify(window.keyMap.map(function (k) { return k.keys.join('+') + ': ' + k.what }))"))


def motion():
    """With Windows' Animation effects off, the interface takes its reduced-motion path."""
    yield ("wait", connected, 60)
    found["reduce_motion"] = bool(js("window.reduceMotionNow"))
    if SCENARIO == "motion_proof":
        # what the reduced path changes (P7: G15's reduce-motion part had no output): every timing the
        # interface animates with, read while Windows' Animation effects are off
        found["timings"] = json.loads(js("JSON.stringify({ dialogIn: Ae.durDialogIn, floatIn: Ae.durFloatIn, floatOut: Ae.durFloatOut, dialogRise: Ae.dialogRise })"))


def prefs():
    """remembered choices go to this state folder's preferences.ini; another state folder starts from defaults."""
    yield ("wait", connected, 60)
    js(f"window.addPaths({json.dumps([picture('facade.png')])})")
    yield ("wait", wait_images(1), 30)
    found["scale_at_start"] = int(js("session.images[0].settings.scale"))
    js("session.checkAll(true); session.setScale(4)")
    yield ("sleep", 1.0)
    ini = STATE / "demo" / "preferences.ini"
    found["ini_exists"] = ini.is_file()
    text = ini.read_text(encoding="utf-8", errors="replace") if ini.is_file() else ""
    found["ini_has_scale"] = "[v6]" in text and '\\"scale\\":4' in text


def prefs_seeded():
    """The v5 tab's remembered choices, moved once into the state folder, become the settings new images take."""
    yield ("wait", connected, 60)
    js(f"window.addPaths({json.dumps([picture('facade.png')])})")
    yield ("wait", wait_images(1), 30)
    found["scale"] = int(js("session.images[0].settings.scale"))
    found["protect"] = json.loads(js("JSON.stringify(session.images[0].settings.protect)"))


def mode_fit():
    """In Bolt, what Bolt cannot take is disabled and says why (4x and above, Strong to Extreme, Fine-tuning); choosing
    Bolt after 4x moves the scale to 2x and says so once, with Undo. Nothing silently sends another mode."""
    yield ("wait", connected, 60)
    js(f"window.addPaths({json.dumps([picture('facade.png')])})")
    yield ("wait", wait_images(1), 30)
    yield ("wait", lambda: bool(js("session.rulesFast.available")), 60)
    js("session.checkAll(true); session.setScale(4)")
    yield ("sleep", 0.3)
    js("session.setMode('fast')")
    yield ("sleep", 0.4)
    found["mode"] = str(js("session.images[0].settings.mode"))
    found["scale"] = int(js("session.images[0].settings.scale"))
    # said once at the scale control with its Undo, never in a toast over the picture
    found["note"] = str(js("workspace.panel.scaleLine.text + ' | ' + (workspace.panel.scaleLine.undoShown ? 'Undo' : '')"))
    found["toast"] = str(js("toastItem.shown ? toastItem.text : ''"))
    found["scale_reason"] = str(js("window.cellReason('scale', 4)"))
    found["look_reason"] = str(js("window.cellReason('look', 'Strong')"))
    js("workspace.panel.view = 'settings'")
    yield ("sleep", 0.4)
    found["fine_tuning_note"] = str(js("(function () { return workspace.panel.modeOpen !== 'standard' ? 'Redux only' : '' })()"))
    js("session.undo()")
    yield ("sleep", 0.3)
    found["after_undo"] = [str(js("session.images[0].settings.mode")), int(js("session.images[0].settings.scale"))]


def accessible_names():
    """G16: every visible control a person can reach with Tab has an accessible name (the workspace with images, then
    Preferences and the Upscale dialog)."""
    from PySide6.QtGui import QAccessible
    QAccessible.setActive(True)
    yield ("wait", connected, 60)
    js("window.minimumWidth = 0; window.minimumHeight = 0; window.width = 1920; window.height = 1080")
    js(f"window.addPaths({json.dumps([picture('facade.png'), picture('court.png')])})")
    yield ("wait", wait_images(2), 30)
    yield ("sleep", 0.8)

    def walk(label):
        unnamed, count = [], 0
        for item in items_under(window().contentItem()):
            if not (item.isVisible() and item.width() > 0 and item.height() > 0 and item.activeFocusOnTab() and item.isEnabled()):
                continue
            count += 1
            iface = QAccessible.queryAccessibleInterface(item)
            name = iface.text(QAccessible.Text.Name) if iface is not None else ""
            if not name.strip():
                unnamed.append(f"{item.metaObject().className()} {item.objectName()}")
        found[label] = {"focusable": count, "unnamed": unnamed}

    walk("workspace")
    key(Qt.Key_Comma, Qt.ControlModifier)
    yield ("sleep", 0.6)
    walk("preferences")
    key(Qt.Key_Escape)
    key(Qt.Key_Escape)
    yield ("sleep", 0.4)
    js("session.checkAll(true); window.openUpscale(null)")
    yield ("sleep", 0.6)
    walk("upscale_dialog")
    key(Qt.Key_Escape)
    yield ("sleep", 0.4)
    # the whole tree, not only the Tab stops (WCAG 1.3.1, 4.1.2): every visible item that
    # has an accessible role, with its role, name and value; the table's rows and column headers counted
    tree = []
    for item in items_under(window().contentItem()):
        if not (item.isVisible() and item.width() > 0 and item.height() > 0):
            continue
        iface = QAccessible.queryAccessibleInterface(item)
        if iface is None or iface.role() in (QAccessible.Role.NoRole, QAccessible.Role.Client):
            continue
        tree.append({"role": iface.role().name, "name": iface.text(QAccessible.Text.Name), "value": iface.text(QAccessible.Text.Value),
                     "object": item.objectName(), "focusable": bool(item.activeFocusOnTab())})
    found["tree"] = tree
    found["tree_roles"] = sorted({t["role"] for t in tree})
    found["table"] = {"rows": [t["name"] for t in tree if t["role"] == "Row"], "column_headers": [t["name"] for t in tree if t["role"] == "ColumnHeader"],
                      "filter_header": [t["name"] for t in tree if t["role"] == "ButtonMenu"],
                      "table": [t["name"] for t in tree if t["role"] == "Table"]}
    found["unnamed_with_role"] = [t for t in tree if not t["name"].strip() and t["role"] not in ("Graphic", "Pane", "Separator", "StaticText", "Grouping", "Row")]
    # 1.4.13: a tooltip stays while the pointer moves onto it, and Esc closes it without moving the pointer (the cost
    # band's, which every state with images checked has: "If the batch starts now.")
    js("session.checkAll(true)")
    yield ("sleep", 0.6)
    row = shown("costBand")
    tip = {}
    if row is not None:
        p = row.mapToScene(QPointF(row.width() * 0.5, row.height() * 0.5))
        QTest.mouseMove(window(), QPoint(int(p.x()), int(p.y())))
        yield ("sleep", 1.4)
        tip["shown_on_hover"] = bool(js("Ae.shownTipOwner !== null && String(Ae.shownTipOwner.objectName) === 'costBand'"))
        r = json.loads(js("(function () { var o = Ae.shownTipOwner; if (!o || !o.tipFloat) return 'null'; var c = o.tipFloat.contentItem, q = c.mapToItem(null, 0, 0);"
                          " return JSON.stringify([q.x, q.y, c.width, c.height]) })()") or "null")
        tip["tooltip_rect"] = r
        if r:
            QTest.mouseMove(window(), QPoint(int(r[0] + r[2] / 2), int(r[1] + r[3] / 2)))
            yield ("sleep", 1.0)
            tip["stays_with_pointer_on_it"] = bool(js("Ae.shownTipOwner !== null && String(Ae.shownTipOwner.objectName) === 'costBand'"))
            key(Qt.Key_Escape)
            yield ("sleep", 0.3)
            tip["esc_closes_it"] = not bool(js("Ae.shownTipOwner !== null && String(Ae.shownTipOwner.objectName) === 'costBand'"))
    QTest.mouseMove(window(), QPoint(6, 140))
    found["tooltip_hover"] = tip
    # 2.5.8: every row action and the table's checkboxes measured against the direction's 32 px (AA asks 24)
    targets = []
    for item in items_under(window().contentItem()):
        if item.isVisible() and item.objectName() in ("rowMore", "aeCheck", "rowCheck") or (item.isVisible() and item.metaObject().className().startswith("AeIconButton")):
            targets.append({"object": item.objectName() or item.metaObject().className(), "w": round(item.width(), 1), "h": round(item.height(), 1)})
    found["targets"] = targets
    found["targets_under_32"] = [t for t in targets if t["w"] < 32 - 0.01 or t["h"] < 32 - 0.01]
    # 2.4.11: with the panel's settings open at 1280 x 800, where its body scrolls, Tab through every control: none that
    # takes focus is hidden under the pinned cost and commit bands
    js("window.width = 1280; window.height = 800; session.checkAll(true); workspace.panel.view = 'settings'")
    yield ("sleep", 0.8)
    js("(function () { var f = window.findNamed(window.contentItem, 'panel_scale', 0); if (f) f.forceActiveFocus(Qt.TabFocusReason) })()")
    yield ("sleep", 0.2)
    hidden, seen = [], []
    for _ in range(40):
        key(Qt.Key_Tab)
        yield ("sleep", 0.12)
        r = json.loads(js("(function () { var f = window.activeFocusItem, p = workspace.panel; if (!f) return 'null'; var inPanel = false;"
                          " for (var a = f; a; a = a.parent) if (a === p) inPanel = true; if (!inPanel) return 'null';"
                          " var q = f.mapToItem(null, 0, 0), band = workspace.panel.costBand.mapToItem(null, 0, 0);"
                          " return JSON.stringify({ name: String(f.objectName || f.a11yName || ''), top: q.y, bottom: q.y + f.height, band: band.y }) })()") or "null")
        if r:
            seen.append(r["name"])
            if r["name"] not in ("costBand", "commitBand", "batchMenu", "pause") and r["bottom"] > r["band"] + 0.5:
                hidden.append(r)
    found["focus_not_obscured"] = {"focused_in_panel": seen, "under_the_band": hidden}
    js("workspace.panel.view = 'list'")
    # 4.1.3: what the window announced, with how urgently (assertive for a failure, polite for the rest): add (above),
    # start, finish, remove
    js("session.checkAll(true); window.startBatch()")
    yield ("wait", lambda: bool(js("session.running")), 30)
    yield ("wait", lambda: not bool(js("session.running")), 240)
    yield ("sleep", 0.6)
    js("session.checkAll(false); (function () { var id = session.images[session.images.length - 1].id; session.checkOnly(function (im) { return im.id === id }) })(); session.removeChecked()")
    yield ("sleep", 0.4)
    found["announced"] = json.loads(js("JSON.stringify(window.announced)"))


def accessible_failure():
    """4.1.3 for a failure: an image that fails is announced at once and assertively."""
    yield ("wait", connected, 60)
    js(f"window.addPaths({json.dumps([picture('facade.png')])})")
    yield ("wait", wait_images(1), 30)
    js("window.startBatch()")
    yield ("wait", lambda: bool(js("session.images[0].run && session.images[0].run.state === 'failed'")), 120)
    yield ("sleep", 0.8)
    found["announced"] = json.loads(js("JSON.stringify(window.announced)"))


def presets():
    """Save as preset and Presets (W7): the typed name is the one saved, with the viewed image's
    settings; a name that is one of the person's own says it replaces it and the button says Replace; a studio name
    can't be taken; Duplicate makes a copy; Remove then Undo brings the preset back."""
    yield ("wait", connected, 60)
    js(f"window.addPaths({json.dumps([picture('facade.png')])})")
    yield ("wait", wait_images(1), 30)
    js("session.checkAll(true); session.setScale(4); session.setLook('Light'); session.view(session.images[0].id)")
    yield ("sleep", 0.4)
    js("savePresetDialog.open = true")
    yield ("sleep", 0.6)
    found["suggested"] = str(js("savePresetDialog.typed"))
    field = shown("presetName")
    click(field)
    key(Qt.Key_A, Qt.ControlModifier)
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QGuiApplication, QKeyEvent
    for ch in "Exterior, soft":                    # typed as key events with their text, as a keyboard sends them
        for t in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            QGuiApplication.sendEvent(window(), QKeyEvent(t, ord(ch.upper()), Qt.NoModifier, ch))
    yield ("sleep", 0.3)
    found["typed"] = str(js("savePresetDialog.typed"))
    js("savePresetDialog.close('save')")              # Save preset, as its button sends it, without pressing Enter
    yield ("sleep", 0.6)
    found["saved"] = json.loads(js("JSON.stringify(workspaceBridge.presets.filter(function (p) { return !p.studio }))"))
    found["toast"] = str(js("toastItem.text"))
    js("savePresetDialog.open = true")
    yield ("sleep", 0.5)
    js("presetName.text = 'exterior, SOFT'")
    yield ("sleep", 0.3)
    found["same_name"] = {"replaces": bool(js("savePresetDialog.replaces")), "button": str(js("savePresetDialog.actions[1].text")),
                          "note": str(js("savePresetDialog.replaces ? 'Your preset ' + savePresetDialog.typed + ' has this name. Saving replaces it.' : ''"))}
    js("presetName.text = 'Interior'")
    yield ("sleep", 0.3)
    found["studio_name"] = {"disabled": bool(js("savePresetDialog.actions[1].disabled")), "reason": str(js("savePresetDialog.actions[1].reason"))}
    js("savePresetDialog.close()")
    js("managePresets.open = true")
    yield ("sleep", 0.5)
    js("window.duplicatePreset(workspaceBridge.presets.filter(function (p) { return p.name === 'Interior' })[0])")
    yield ("sleep", 0.4)
    found["after_duplicate"] = json.loads(js("JSON.stringify(workspaceBridge.presets.filter(function (p) { return !p.studio }).map(function (p) { return p.name }))"))
    js("window.removePreset(workspaceBridge.presets.filter(function (p) { return p.name === 'Exterior, soft' })[0])")
    yield ("sleep", 0.4)
    found["after_remove"] = json.loads(js("JSON.stringify(workspaceBridge.presets.filter(function (p) { return !p.studio }).map(function (p) { return p.name }))"))
    found["remove_toast"] = [str(js("toastItem.text")), str(js("toastItem.actionText"))]
    js("toastItem.actionTriggered()")
    yield ("sleep", 0.4)
    found["after_undo"] = json.loads(js("JSON.stringify(workspaceBridge.presets.filter(function (p) { return !p.studio }))"))
    js("managePresets.open = false")


def motion_strip():
    """G15's frames (P2-3: motion was unjudged from stills): a menu, a dialog and a mode's settings opened
    with Windows' Animation effects on, the window grabbed every few frames while each moves, each frame saved with the
    moment it was grabbed and the animated part's opacity and position."""
    yield ("wait", connected, 60)
    js("window.minimumWidth = 0; window.minimumHeight = 0; window.width = 1280; window.height = 800")
    js(f"window.addPaths({json.dumps([picture('facade.png'), picture('court.png')])})")
    yield ("wait", wait_images(2), 30)
    yield ("sleep", 0.8)
    found["reduce_motion"] = bool(js("window.reduceMotionNow"))
    found["timings"] = json.loads(js("JSON.stringify({ dialogIn: Ae.durDialogIn, floatIn: Ae.durFloatIn, floatOut: Ae.durFloatOut, dialogRise: Ae.dialogRise })"))
    # slowed ten times for the recording only (Ae.motionSlow): a grab takes about 85 ms, the motion 100 to 160 ms
    js("Ae.motionSlow = 10")
    found["slowed"] = 10
    # v5: each part's own animated values (a dialog's fade and rise, a menu's fade, the panel's
    # fade, move and the old view's fade), never the outer item's, and the dialog's exit
    acts = [("dialog", "prefsDialog.open = true", "prefsDialog", ""),
            ("dialog-out", "prefsDialog.open = false", "prefsDialog", "prefsDialog.open = true"),
            ("toast", "toastItem.shown = false; Qt.callLater(function () { window.toast('Preferences saved.', '', -1) })", "toastItem", ""),
            ("menu", "window.openBarMenu(1, false)", "menus", ""),
            ("settings", "workspace.panel.view = 'settings'", "workspace.panel", "session.checkAll(true)")]
    strips = {}
    for label, act, part, pre in acts:
        js(CLOSE_ALL + "; menus.close(); workspace.panel.view = 'list'; toastItem.shown = false")
        yield ("sleep", 1.2)
        if pre:
            js(pre)
            yield ("sleep", 1.6)
        t0 = time.perf_counter()
        js(act)
        frames = []
        for k in range(22):
            img = window().grabWindow()
            t = round((time.perf_counter() - t0) * 1000)
            path = STATE / f"strip-{label}-{k}.png"
            img.save(str(path))
            info = json.loads(js(f"(function () {{ var p = {part}; if (!p) return 'null'; var q = p.mapToItem(null, 0, 0);"
                                 " return JSON.stringify({ opacity: Math.round(p.opacity * 100) / 100, y: Math.round(q.y * 10) / 10, moving: !!window.sceneMoving,"
                                 " dialogMoving: !!prefsDialog.moving, motion: p.motion !== undefined ? p.motion : null }) })()") or "null")
            frames.append({"ms": t, "file": str(path), "part": info})
            yield ("sleep", 0.06)
        # and once more when everything has settled
        yield ("sleep", 0.9)
        img = window().grabWindow()
        path = STATE / f"strip-{label}-settled.png"
        img.save(str(path))
        info = json.loads(js(f"(function () {{ var p = {part}; if (!p) return 'null'; var q = p.mapToItem(null, 0, 0);"
                             " return JSON.stringify({ opacity: Math.round(p.opacity * 100) / 100, y: Math.round(q.y * 10) / 10, moving: !!window.sceneMoving,"
                             " dialogMoving: !!prefsDialog.moving, motion: p.motion !== undefined ? p.motion : null }) })()") or "null")
        frames.append({"ms": round((time.perf_counter() - t0) * 1000), "file": str(path), "part": info})
        strips[label] = frames
    js(CLOSE_ALL + "; menus.close(); Ae.motionSlow = 1")
    found["strips"] = strips


# ---------------------------------------------------------------------------------------------------------- gates (v2)
def service_get(path):
    """The demo service's own answer (the job store), read with the window's token: the proof is the service's record."""
    import urllib.request
    b = bridge()
    req = urllib.request.Request(b.property("endpoint") + path, headers={"Authorization": "Bearer " + b.property("token")})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def service_post(path, body):
    import urllib.request
    b = bridge()
    req = urllib.request.Request(b.property("endpoint") + path, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Authorization": "Bearer " + b.property("token"), "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def store_items():
    """media id -> what the job store holds for its newest item: state, preset, scale, protect, mode."""
    out = {}
    for job in sorted(service_get("/api/jobs").get("jobs", []), key=lambda j: str(j.get("created"))):
        full = service_get("/api/jobs/" + job["id"])
        for it in full.get("items", []):
            e = it.get("effective") or {}
            out[it["media_id"]] = {"job": job["id"], "item": it["id"], "state": it.get("state"), "preset": e.get("preset"),
                                   "scale": e.get("scale"), "protect": sorted(e.get("protect") or []), "mode": e.get("mode") or "standard"}
    return out


def gate_g4():
    """G4, the scripted scenario on the fake engine: add 9 (6 interiors, 3 exteriors); check the interiors, Light
    and Protect; check the exteriors, Strong at 4x; Upscale; then change 3 queued; Apply to all ready; Undo. The proof is
    the job store's item settings against each plan, before and after each step."""
    yield ("wait", connected, 60)
    names = [f"interior-{i}.png" for i in range(1, 7)] + [f"exterior-{i}.png" for i in range(1, 4)]
    js(f"window.addPaths({json.dumps([picture(n) for n in names])})")
    yield ("wait", wait_images(9), 60)
    ids = js("session.images.map(function (im) { return im.id })")
    by_name = {js(f"session.byId['{i}'].name"): i for i in ids}
    interiors = [by_name[n] for n in names[:6]]
    exteriors = [by_name[n] for n in names[6:]]
    js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(interiors))
    js("session.setLook('Light'); session.setProtectOn(true)")
    js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(exteriors))
    js("session.setLook('Strong'); session.setScale(4)")
    settings = json.loads(js("JSON.stringify(session.images.reduce(function (m, im) { m[im.id] = im.settings; return m }, {}))"))
    plan = {i: {"preset": "Custom" if s.get("custom") else s["look"], "scale": s["scale"], "protect": sorted(s["protect"]) if s.get("protectOn") else [],
                "mode": s.get("mode") or "standard"} for i, s in settings.items()}
    found["plan"] = plan
    service_post("/api/pause", {})                     # queued images stay queued, so they can be changed
    js("session.checkAll(true); window.startBatch()")
    yield ("wait", lambda: len(store_items()) >= 9, 60)
    yield ("sleep", 0.8)
    after_start = store_items()
    found["store_after_upscale"] = after_start
    found["store_equals_plan"] = all(after_start.get(i, {}).get(k) == plan[i][k] for i in plan for k in ("preset", "scale", "protect", "mode"))
    # change 3 queued: three interiors to Default
    three = interiors[:3]
    js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(three))
    js("session.setLook('Default')")
    yield ("sleep", 1.5)
    after_change = store_items()
    found["store_after_changing_three"] = after_change
    found["changed_ids"] = sorted(i for i in plan if after_change.get(i, {}).get("preset") != after_start.get(i, {}).get("preset"))
    found["only_the_three_changed"] = found["changed_ids"] == sorted(three)
    # Apply to all ready: two more images added (ready), the viewed image's settings applied with one Undo
    js(f"window.addPaths({json.dumps([picture('extra-1.png'), picture('extra-2.png')])})")
    yield ("wait", wait_images(11), 60)
    extra = [i for i in js("session.images.map(function (im) { return im.id })") if i not in ids]
    js(f"session.view('{exteriors[0]}')")
    before_apply = json.loads(js("JSON.stringify(%s.map(function (id) { return session.byId[id].settings }))" % json.dumps(extra)))
    depth = int(js("session.undoStack.length"))
    js("session.applyToAllReady()")
    applied = json.loads(js("JSON.stringify(%s.map(function (id) { return session.byId[id].settings }))" % json.dumps(extra)))
    found["apply_made_one_undo"] = int(js("session.undoStack.length")) == depth + 1
    found["apply_took_the_viewed_settings"] = all(a["look"] == "Strong" and a["scale"] == 4 for a in applied)
    js("session.undo()")
    restored = json.loads(js("JSON.stringify(%s.map(function (id) { return session.byId[id].settings }))" % json.dumps(extra)))
    found["undo_restored"] = restored == before_apply
    found["queued_untouched_by_apply"] = store_items() == after_change
    service_post("/api/resume", {})
    js("session.stopBatch()")
    yield ("wait", lambda: not bool(js("session.running")), 90)


DIALOGS = [("Upscale", "session.checkAll(true); window.openUpscale(null)", "upscaleDialog.open"),
           ("Preferences", "prefsDialog.open = true", "prefsDialog.open"),
           ("Check for updates", "updateDialog.open = true", "updateDialog.open"),
           ("About", "aboutDialog.open = true", "aboutDialog.open"),
           ("Save support details", "supportDialog.open = true", "supportDialog.open"),
           ("What's new", "whatsNew.open = true", "whatsNew.open"),
           ("Uninstall", "window.askUninstall()", "confirm.open"),
           ("Save as preset", "savePresetDialog.open = true", "savePresetDialog.open"),
           ("Presets", "managePresets.open = true", "managePresets.open"),
           ("Guide", "window.openGuide(window.guides()[0])", "guideDialog.open"),
           ("Repair", "window.repairShown = true", "window.repairShown"),
           ("First-run setup", "window.setupShown = true", "window.setupShown")]
G5_KEYS = [(Qt.Key_Delete, Qt.NoModifier), (Qt.Key_Return, Qt.ControlModifier), (Qt.Key_A, Qt.ControlModifier), (Qt.Key_B, Qt.NoModifier),
           (Qt.Key_M, Qt.NoModifier), (Qt.Key_0, Qt.NoModifier), (Qt.Key_1, Qt.NoModifier), (Qt.Key_L, Qt.ControlModifier),
           (Qt.Key_F11, Qt.NoModifier), (Qt.Key_Right, Qt.NoModifier)]
CLOSE_ALL = ("upscaleDialog.open = false; copiesDialog.open = false; prefsDialog.open = false; updateDialog.open = false; aboutDialog.open = false; "
             "savePresetDialog.open = false; managePresets.open = false; guideDialog.open = false; "
             "supportDialog.open = false; whatsNew.open = false; confirm.open = false; window.repairShown = false; window.setupShown = false")


def gate_g5():
    """G5: with each dialog, Repair and first-run setup open, the key log (Delete, Ctrl+Enter, Ctrl+A, B, M, 0, 1,
    Ctrl+L, F11, Right) changes nothing behind; 40 Tabs never leave the dialog; Esc closes it and focus returns. Then the
    engine is ended mid-batch: the workspace stays at 0.3 s and 6 s."""
    yield ("wait", connected, 60)
    js("window.minimumWidth = 0; window.minimumHeight = 0; window.width = 1280; window.height = 800")
    window().requestActivate()
    js(f"window.addPaths({json.dumps([picture('facade.png'), picture('court.png')])})")
    yield ("wait", wait_images(2), 30)
    yield ("sleep", 0.6)
    log = []

    def round_of(entries, select_first=True):
        for name, opener, is_open in entries:
            js(CLOSE_ALL)
            yield ("sleep", 0.3)
            if select_first:
                js("session.checkOnly(function (im) { return im.id === session.images[0].id })")
            click(shown("canvas"))
            yield ("sleep", 0.2)
            if name == "Repair":
                # a plain demo has no installation to repair (installationBridge.available is false), and the Repair card
                # closes itself when the host did not start its repair (RepairCard.settle, v6 early lane WP6); so the card
                # is held open as a recording holds it (its scene), to measure the same card's modal integrity
                for card in items_under(window().contentItem()):
                    if card.objectName() == "dialogFrame" and card.property("frameName") == "Repairing the installation":
                        card.setProperty("scene", {"progress": 0.4, "fraction": "Restoring 2 of 14 files"})
            js(opener)
            yield ("sleep", 0.6)
            before = snapshot()
            opened = bool(js(is_open))
            for k, m in G5_KEYS:
                key(k, m)
            yield ("sleep", 0.3)
            changed = {k: v for k, v in snapshot().items() if before.get(k) != v and k != "jobs"}
            walk = []
            for _ in range(40):
                key(Qt.Key_Tab)
                walk.append(focus())
            inside = all(not w["in_workspace"] for w in walk)
            key(Qt.Key_Escape)
            yield ("sleep", 0.4)
            if bool(js(is_open)):
                key(Qt.Key_Escape)
                yield ("sleep", 0.4)
            closed = not bool(js(is_open))
            returned = focus()["in_workspace"] if closed else False
            log.append({"dialog": name, "opened": opened, "keys": "Delete, Ctrl+Enter, Ctrl+A, B, M, 0, 1, Ctrl+L, F11, Right", "changed_behind": changed,
                        "tab_40_stayed_inside": inside, "tab_path_sample": [w["path"] for w in walk[:6]],
                        "esc_closed": closed, "focus_returned_to_workspace": returned, "batch_running": bool(js("session.running"))})
    yield from round_of(DIALOGS)
    # Save copies needs finished results: the two images run to the end on the fake engine first
    js(CLOSE_ALL)
    yield ("sleep", 0.4)
    js("session.checkAll(true); window.startBatch()")
    found["phase"] = "first batch"
    yield ("wait", lambda: bool(js("session.images.every(function (im) { return im.run && ['done', 'failed'].indexOf(im.run.state) >= 0 })")), 120)
    found["first_batch"] = js("session.images.map(function (im) { return im.run ? im.run.state : 'none' })")
    found["phase"] = "save copies"
    yield from round_of([("Save copies", "session.checkAll(true); window.openCopies()", "copiesDialog.open")], select_first=False)
    # Stop batch and the close prompt need a running batch (the keys must not stop it either)
    js(f"window.addPaths({json.dumps([picture('kill-1.png'), picture('kill-2.png')])})")
    yield ("wait", wait_images(4), 30)
    found["phase"] = "second batch"
    js("session.checkAll(true); window.startBatch()")
    yield ("wait", lambda: bool(js("session.running")), 30)
    found["phase"] = "confirmations"
    yield from round_of([("Stop batch", "window.askStopBatch()", "confirm.open"), ("Close prompt", "window.close()", "confirm.open")], select_first=False)
    found["running_after_the_confirmations"] = bool(js("session.running"))
    js(CLOSE_ALL)
    found["dialogs"] = log
    # the engine ended mid-batch: the workspace stays mounted
    yield ("wait", lambda: bool(js("session.running")), 30)
    yield ("sleep", 0.3)
    bridge().service.close()
    t0 = time.monotonic()
    yield ("sleep", 0.3)
    found["workspace_at_0_3_s"] = {"t": round(time.monotonic() - t0, 2), "mounted": bool(js("workspace.visible && !workspace.importPage && session.images.length === 4"))}
    yield ("sleep", 5.7)
    found["workspace_at_6_s"] = {"t": round(time.monotonic() - t0, 2), "mounted": bool(js("workspace.visible && !workspace.importPage && session.images.length === 4"))}
    found["setup_after_kill"] = bool(js("setup.visible"))


def one_finish():
    """One batch, one finish (P3): while a batch runs, the cost band, the close prompt and the
    tray's tooltip each say the batch's finish; all three read Main.qml's one batchFinish binding."""
    yield ("wait", connected, 60)
    js(f"window.addPaths({json.dumps([picture('one.png'), picture('two.png'), picture('three.png')])})")
    yield ("wait", wait_images(3), 30)
    js("session.checkAll(true); window.startBatch()")
    yield ("wait", lambda: bool(js("session.running && window.batchFinish.known")), 60)
    yield ("sleep", 1.2)
    js("window.close()")
    yield ("sleep", 0.6)
    found["finish"] = str(js("window.batchFinish.clock"))
    found["band"] = str(js("workspace.panel.costBand.shownLine2"))
    found["prompt"] = str(js("confirm.message"))
    found["tray"] = str(js("window.trayText()"))
    found["prompt_open"] = bool(js("confirm.open"))
    js("confirm.close(); session.stopBatch()")
    yield ("wait", lambda: not bool(js("session.running")), 90)


def panes_drawn():
    """Each visible picture pane's box (window.paneScan) and the share of its pixels that are the bare canvas tone."""
    img = window().grabWindow()
    dpr = img.width() / max(1, int(js("window.width")))
    out = []
    for p in json.loads(js("JSON.stringify(window.paneScan())")):
        x, y, w, h = p["box"]
        n = bare = 0
        for i in range(1, 40):
            for j in range(1, 40):
                px = img.pixelColor(int((x + w * i / 40) * dpr), int((y + h * j / 40) * dpr))
                n += 1
                bare += max(abs(px.red() - 0x16), abs(px.green() - 0x16), abs(px.blue() - 0x16)) <= 2
        out.append({"chip": p["chip"], "box": p["box"], "loaded": p["loaded"], "bare_share": round(bare / max(1, n), 3)})
    return out


def gate_g8():
    """G8: the automated key walk from the live bindings: each shortcut of window.keyMap pressed once on the
    workspace, what it did logged; single keys inert outside the picture and off when switched off; Esc never stops
    work; and a keyboard-only inspection of a large result: the picture focused by F6, 100 %, all four corners reached
    by Home, End and the arrows."""
    yield ("wait", connected, 60)
    js("window.minimumWidth = 0; window.minimumHeight = 0; window.width = 1280; window.height = 800")
    window().requestActivate()
    js(f"window.addPaths({json.dumps([picture('facade.png'), picture('court.png')])})")
    yield ("wait", wait_images(2), 30)
    yield ("sleep", 0.6)
    # viewed (Single, Split, Side by side and the zooms have a result to show), the second is checked with a change to
    # undo (v2 walked a workspace with no result and logged eight bindings as "no change on this state")
    first = str(js("session.images[0].id"))
    js(f"session.checkOnly(function (im) {{ return im.id === '{first}' }}); window.startBatch()")
    yield ("wait", lambda: bool(js(f"session.byId['{first}'].run && session.byId['{first}'].run.state === 'done'")), 240)
    js(f"session.view('{first}'); session.checkOnly(function (im) {{ return im.id !== '{first}' }}); session.setScale(4)")
    yield ("sleep", 0.6)
    found["walk_state"] = {"result": bool(js("workspace.canvas.hasResult")), "undo": int(js("session.undoStack.length"))}
    from PySide6.QtGui import QKeySequence
    walk = []
    for entry in json.loads(js("JSON.stringify(window.keyMap.map(function (k) { return { what: k.what, seq: k.seq } }))")):
        if entry["seq"] in ("Ctrl+O", "Ctrl+Shift+O"):
            # these open Windows' own file picker, which an offscreen run cannot answer: logged, not pressed
            walk.append({"what": entry["what"], "keys": entry["seq"], "did": {"opens": "the Windows file picker (not pressed offscreen)"}})
            continue
        js(CLOSE_ALL + "; menus.close()")
        # each binding pressed from a state it changes (P7): Single from Side by side, Zoom to fit from 100 %, Delete with
        # the table focused on a checked row that has not started
        pre = {"Single": "workspace.canvas.chooseView('side')", "Zoom to fit": "workspace.canvas.setZoom(1)",
               "Remove checked images": "(function () { var id = session.images[session.images.length - 1].id; session.checkOnly(function (im) { return im.id === id });"
                                        " var it = workspace.fileTable.table.view.itemAtIndex(0); if (it) it.forceActiveFocus() })()"}
        if entry["what"] in pre:
            js(pre[entry["what"]])
        yield ("sleep", 0.15)
        before = snapshot()
        before_ui = json.loads(js("JSON.stringify({ dialog: window.dialogOpen, menu: menus.open, focus: window.activeFocusItem ? String(window.activeFocusItem) : '' })"))
        seq = QKeySequence(entry["seq"])
        combo = seq[0]
        QTest.keyClick(window(), combo.key(), combo.keyboardModifiers())
        yield ("sleep", 0.35)
        after = snapshot()
        after_ui = json.loads(js("JSON.stringify({ dialog: window.dialogOpen, menu: menus.open, focus: window.activeFocusItem ? String(window.activeFocusItem) : '' })"))
        did = {k: [before.get(k), v] for k, v in after.items() if before.get(k) != v}
        if before_ui["dialog"] != after_ui["dialog"]:
            did["dialog"] = [before_ui["dialog"], after_ui["dialog"]]
        if before_ui["focus"] != after_ui["focus"]:
            did["focus"] = "moved"
        walk.append({"what": entry["what"], "keys": entry["seq"], "did": did})
        if after.get("panels"):
            js("workspace.panelsHidden = false")
    js(CLOSE_ALL)
    found["shortcuts"] = walk
    # Split from its key on the finished result: each pane draws its picture, read from the window's own pixels inside
    # the box where that pane's picture sits (v2's result side was the bare canvas)
    js("workspace.panelsHidden = false; workspace.canvas.chooseView('single'); workspace.canvas.fit()")
    yield ("sleep", 0.4)
    key(Qt.Key_2, Qt.ControlModifier | Qt.AltModifier)
    yield ("sleep", 1.5)
    found["split"] = {"view": str(js("workspace.canvas.viewMode")), "panes": panes_drawn()}
    # and S with the picture focused, the picture's own key (P1 asked for both)
    js("workspace.canvas.chooseView('single'); workspace.canvas.forceActiveFocus()")
    yield ("sleep", 0.3)
    key(Qt.Key_S)
    yield ("sleep", 1.0)
    found["split_by_s"] = {"view": str(js("workspace.canvas.viewMode")), "panes": panes_drawn()}
    js("workspace.canvas.chooseView('single')")
    # single keys outside the picture: focus the table, press B, 0, 1: nothing changes
    js("session.checkAll(true)")
    item = js("workspace.fileTable.table.view.itemAtIndex(0).forceActiveFocus(); true")
    before = snapshot()
    for k in (Qt.Key_B, Qt.Key_0, Qt.Key_1, Qt.Key_S, Qt.Key_Y):
        key(k)
    yield ("sleep", 0.3)
    found["single_keys_outside_picture_changed"] = {k: v for k, v in snapshot().items() if before.get(k) != v}
    # v3 recorded only S, and never turned the preference off)
    first_id = str(js("session.images[0].id"))
    js(f"session.view('{first_id}')")
    yield ("sleep", 0.6)

    def pic():
        return json.loads(js("JSON.stringify({ view: workspace.canvas.viewMode, zoom: Math.round(workspace.canvas.zoom * 1000) / 1000,"
                             " before: !!workspace.canvas.beforeOn })"))
    picture_keys = [("+", Qt.Key_Plus), ("−", Qt.Key_Minus), ("0", Qt.Key_0), ("1", Qt.Key_1), ("B", Qt.Key_B), ("S", Qt.Key_S), ("Y", Qt.Key_Y)]

    def press_all(label):
        out = []
        for name, k in picture_keys:
            # each from a state it changes: Single at 50 % with Before off, the picture focused
            js("workspace.canvas.chooseView('single'); workspace.canvas.beforeOn = false; workspace.canvas.setZoom(0.5); workspace.canvas.forceActiveFocus()")
            yield ("sleep", 0.3)
            b = pic()
            on_picture = bool(js("workspace.canvas.activeFocus"))
            key(k)
            yield ("sleep", 0.35)
            a = pic()
            out.append({"key": name, "picture_focused": on_picture, "before": b, "after": a, "changed": {x: [b[x], a[x]] for x in a if a[x] != b[x]}})
        found[label] = out
    yield from press_all("single_keys_in_picture")
    js("window.savePrefs(Object.assign(window.prefsValues(), { singleKeys: false }))")
    yield ("sleep", 0.6)
    found["single_keys_preference"] = bool(js("window.singleKeys"))
    yield from press_all("single_keys_switched_off")
    js("window.savePrefs(Object.assign(window.prefsValues(), { singleKeys: true }))")
    yield ("sleep", 0.6)
    # every drag has a keyboard way (WCAG 2.5.7): the Split seam, the navigator's view box, the table's divider
    js("workspace.canvas.chooseView('split'); workspace.canvas.setZoom(1)")
    yield ("sleep", 0.8)
    seam0 = float(js("workspace.canvas.seam"))
    js("(function () { var s = window.findNamed(window.contentItem, 'splitSeam', 0); if (s) s.forceActiveFocus() })()")
    seam_focused = bool(js("(function () { var s = window.findNamed(window.contentItem, 'splitSeam', 0); return !!s && s.activeFocus })()"))
    key(Qt.Key_Right)
    key(Qt.Key_Right, Qt.ShiftModifier)
    yield ("sleep", 0.3)
    seam1 = float(js("workspace.canvas.seam"))
    js("workspace.canvas.chooseView('single'); workspace.canvas.setZoom(4)")     # larger than the canvas, so the box can move
    yield ("sleep", 0.5)
    nav0 = json.loads(js("JSON.stringify([workspace.canvas.viewRect.x, workspace.canvas.viewRect.y])"))
    js("(function () { var n = window.findNamed(window.contentItem, 'panel_navigator', 0); if (n) n.forceActiveFocus() })()")
    nav_focused = bool(js("(function () { var n = window.findNamed(window.contentItem, 'panel_navigator', 0); return !!n && n.activeFocus })()"))
    key(Qt.Key_Right)
    key(Qt.Key_Down)
    yield ("sleep", 0.3)
    nav1 = json.loads(js("JSON.stringify([workspace.canvas.viewRect.x, workspace.canvas.viewRect.y])"))
    js("workspace.canvas.chooseView('single')")
    if not bool(js("workspace.tableShown")):
        js("window.toggleTable()")          # the walk's Ctrl+L left it collapsed
        yield ("sleep", 0.4)
    table0 = float(js("workspace.tableH"))
    key(Qt.Key_Up, Qt.ControlModifier | Qt.ShiftModifier)
    yield ("sleep", 0.3)
    table1 = float(js("workspace.tableH"))
    key(Qt.Key_Down, Qt.ControlModifier | Qt.ShiftModifier)
    key(Qt.Key_Down, Qt.ControlModifier | Qt.ShiftModifier)
    yield ("sleep", 0.3)
    table2 = float(js("workspace.tableH"))
    found["drag_alternatives"] = {"seam": {"focused": seam_focused, "keys": "Right, Shift+Right", "before": seam0, "after": seam1},
                                  "navigator": {"focused": nav_focused, "keys": "Right, Down", "before": nav0, "after": nav1},
                                  "table_divider": {"keys": "Ctrl+Shift+Up, then Ctrl+Shift+Down twice", "before": table0, "taller": table1, "shorter": table2}}
    # the picture: a 3,840 px image upscaled at 2x on the fake engine (a 7,680 px result), F6 to it, 1 for 100 %, then
    # the four corners
    n0 = int(js("session.images.length"))                    # the walk's Delete removed one image
    js(f"window.addPaths({json.dumps([picture('large.png', (3840, 2400))])})")
    yield ("wait", wait_images(n0 + 1), 60)
    big = str(js(f"session.images[{n0}].id"))
    js(f"session.checkOnly(function (im) {{ return im.id === '{big}' }}); window.startBatch()")
    yield ("wait", lambda: bool(js(f"session.byId['{big}'].run && session.byId['{big}'].run.state === 'done'")), 240)
    js(f"session.view('{big}')")
    yield ("sleep", 0.8)
    found["inspected_result_width"] = js("workspace.canvas.vw")
    js(CLOSE_ALL + "; menus.close(); workspace.panelsHidden = false")
    yield ("sleep", 0.3)
    # the picture itself, not a child of the canvas (the hidden Split seam kept the focus, so canvas.activeFocus
    # read true while the seam took the horizontal arrows)
    on_picture = "window.activeFocusItem === workspace.canvas"
    f6 = 0
    while not bool(js(on_picture)) and f6 < 8:
        key(Qt.Key_F6)
        f6 += 1
    found["f6_presses_to_the_picture"] = f6
    key(Qt.Key_1)
    # full detail at 100 % from the demo service (/api/media/<id>/region): loaded, and no warning chip
    yield ("sleep", 2.5)
    details = [it for it in items_under(window().contentItem()) if it.objectName() == "screenDetail" and it.isVisible()]
    # the detail image is visible only once its status is Ready (PictureView.qml), so a visible one has loaded
    found["full_detail"] = {"loaded_and_drawn": len(details), "status": [1 if float(d.property("implicitWidth")) > 0 else 0 for d in details],
                            "source": [str(d.property("source").toString())[:120].split("token=")[0] for d in details],
                            "chip_says_preview": bool(js("workspace.canvas.regionFailed"))}
    yield ("sleep", 0.3)
    # each arrow and Shift+arrow once from the centre: its own direction, the picture focused
    arrows = []
    for label, k, m in (("Left", Qt.Key_Left, Qt.NoModifier), ("Right", Qt.Key_Right, Qt.NoModifier), ("Up", Qt.Key_Up, Qt.NoModifier),
                        ("Down", Qt.Key_Down, Qt.NoModifier), ("Shift+Left", Qt.Key_Left, Qt.ShiftModifier), ("Shift+Right", Qt.Key_Right, Qt.ShiftModifier),
                        ("Shift+Up", Qt.Key_Up, Qt.ShiftModifier), ("Shift+Down", Qt.Key_Down, Qt.ShiftModifier)):
        js("workspace.canvas.cx = 0.5; workspace.canvas.cy = 0.5")
        yield ("sleep", 0.1)
        b = json.loads(js("JSON.stringify([workspace.canvas.cx, workspace.canvas.cy])"))
        key(k, m)
        yield ("sleep", 0.12)
        arrows.append({"key": label, "before": b, "after": json.loads(js("JSON.stringify([workspace.canvas.cx, workspace.canvas.cy])")),
                       "focus_is_picture": bool(js(on_picture))})
    found["arrows_from_centre"] = arrows
    corners = []
    for label, keys in (("top left", [(Qt.Key_Home, Qt.NoModifier)]), ("bottom right", [(Qt.Key_End, Qt.NoModifier)]),
                        ("bottom left", [(Qt.Key_Left, Qt.ShiftModifier)] * 30), ("top right", [(Qt.Key_Right, Qt.ShiftModifier)] * 30 + [(Qt.Key_Up, Qt.ShiftModifier)] * 30)):
        for k, m in keys:
            key(k, m)
        yield ("sleep", 0.1)
        corners.append({"corner": label, "zoom": float(js("workspace.canvas.zoom")),
                        "view": json.loads(js("JSON.stringify([workspace.canvas.viewRect.x, workspace.canvas.viewRect.y, workspace.canvas.viewRect.width, workspace.canvas.viewRect.height])")),
                        "focus_on_picture": bool(js("workspace.canvas.activeFocus")), "focus_is_picture": bool(js(on_picture))})
    found["corners"] = corners
    # Esc never stops work
    # every image has a result by now (the walk's Delete removed the one without): another version of the first
    js("session.upscaleAgain(session.images[0].id); window.startBatch()")
    yield ("wait", lambda: bool(js("session.running")), 30)
    for _ in range(3):
        key(Qt.Key_Escape)
    yield ("sleep", 0.5)
    found["running_after_escape"] = bool(js("session.running"))
    js("session.stopBatch()")
    yield ("wait", lambda: not bool(js("session.running")), 60)


def tray_finish():
    """Finish in the background: the engine ends with the host, so the window hides and the host stays
    open while the batch finishes; the tray (a stand-in, CU_TRAY_STUB) shows the progress; Open brings the window back;
    when the batch ends with the window hidden the app closes by itself. The last part ends this process, so its proof is
    the process ending with exit code 0 after the TRAY line, not a FOUND line."""
    yield ("wait", connected, 60)
    js(f"window.addPaths({json.dumps([picture('a.png'), picture('b.png'), picture('c.png')])})")
    yield ("wait", wait_images(3), 30)
    js("session.checkAll(true); window.startBatch()")
    yield ("wait", lambda: bool(js("session.running")), 30)
    window().close()
    yield ("sleep", 0.5)
    found["prompt"] = str(js("confirm.title"))
    js("confirm.chose('finish')")
    yield ("sleep", 2.0)
    found["hidden"] = not bool(js("window.visible"))
    found["host_alive_after_hide"] = True
    found["tray_shown"] = bool(js("trayBridge.shown"))
    found["tray_text"] = str(js("trayBridge.text"))
    found["engine_answers_after_hide"] = bool(service_get("/health").get("ok", True))
    found["batch_running_after_hide"] = bool(js("session.running"))
    yield ("sleep", 3.0)
    found["engine_answers_5_s_later"] = bool(service_get("/health").get("ok", True))
    js("trayBridge.openRequested()")
    yield ("sleep", 0.8)
    found["reopened_visible"] = bool(js("window.visible"))
    window().close()
    yield ("sleep", 0.5)
    js("confirm.chose('finish')")
    yield ("sleep", 1.0)
    found["hidden_again"] = not bool(js("window.visible"))
    print("TRAY " + json.dumps(found, default=str), flush=True)
    yield ("wait", lambda: False, 300)          # the app closes itself when the batch ends


def paused_finish_held():
    """Finish in the background on a paused batch whose every image Pause holds (one image at 4x on one card, or
    one on each of two cards with CU_FAKE_GPUS=2; nothing queued). The service carries the batch on before it answers the
    close, and the app must stay in the tray until the batch has ended there: it used to read the batch as ended in the
    moment /health said the pause was over and /api/jobs did not yet say the images were queued again, and quit, which
    ended the engine with it in the middle of the second pass. The proof is the state folder after this process ends
    (tests/test_integrate_fix2.py): every image done, each pass run once, and the service's log with the batch's end in
    the background and the cards freed, and no image interrupted."""
    yield ("wait", connected, 60)
    n = int(os.environ.get("CU_FAKE_GPUS", "1") or 1)
    js(f"window.addPaths({json.dumps([picture(f'held-{k}.png', (1200, 800)) for k in range(n)])})")
    yield ("wait", wait_images(n), 30)
    js("session.checkAll(true); session.setScale(4)")
    yield ("sleep", 1.0)
    js("window.startBatch()")
    yield ("wait", lambda: bool(js("session.activeImages.length === " + str(n) + " && session.activeImages.every(function (im) { return im.run.state === 'running' })")), 120)
    js("session.pause()")
    yield ("wait", lambda: bool(js("session.paused && session.activeImages.length === 0 && session.images.every(function (im) { return L.isPausedRun(im.run) })")), 240)
    yield ("sleep", 1.5)
    found["held"] = json.loads(js("JSON.stringify(session.images.map(function (im) { return im.run.message }))"))
    found["running_when_held"] = bool(js("session.running"))
    window().close()
    yield ("sleep", 0.6)
    found["prompt"] = str(js("confirm.title"))
    js("confirm.chose('finish')")
    yield ("sleep", 1.5)
    found["hidden"] = not bool(js("window.visible"))
    found["in_tray"] = bool(js("window.inTray"))
    found["running_after_finish"] = bool(js("session.running"))
    print("TRAY " + json.dumps(found, default=str), flush=True)
    yield ("wait", lambda: False, 300)          # the app closes itself when the batch ends


def paused_delete():
    """a paused image is held at every door. One image at 4x is held by Pause after its first pass; a second image
    was never started. With the paused image checked, the row menu's and Edit's Remove are disabled with the paused
    reason and the Delete key (a key event, the table focused) keeps it and says why; with both checked, Edit > Remove
    checked removes only the image that never started; the service itself refuses to delete the paused image; Resume
    then carries it on to the end with no warning."""
    import urllib.error
    import urllib.request
    yield ("wait", connected, 60)
    js(f"window.addPaths({json.dumps([picture('held.png', (1200, 800)), picture('other.png', (1000, 700))])})")
    yield ("wait", wait_images(2), 30)
    held = str(js("session.images[0].id"))
    other = str(js("session.images[1].id"))
    js(f"session.checkOnly(function (x) {{ return x.id === '{held}' }}); session.setScale(4)")
    yield ("sleep", 1.0)
    js("window.startBatch()")
    yield ("wait", lambda: bool(js(f"!!session.byId['{held}'].run && session.byId['{held}'].run.state === 'running'")), 120)
    js("session.pause()")
    yield ("wait", lambda: bool(js(f"session.paused && L.isPausedRun(session.byId['{held}'].run)")), 240)
    yield ("sleep", 1.5)
    js(f"session.checkOnly(function (x) {{ return x.id === '{held}' }})")
    yield ("sleep", 0.3)
    row = json.loads(js(f"JSON.stringify(window.rowItems({{ kind: 'image', im: session.byId['{held}'] }}).filter(function (x) {{ return x.text === 'Remove' }})[0])"))
    edit = json.loads(js("JSON.stringify(window.barItems(1).filter(function (x) { return x.text === 'Remove checked' })[0])"))
    found["row_remove"] = {"disabled": row.get("disabled"), "reason": row.get("reason")}
    found["edit_remove"] = {"disabled": edit.get("disabled"), "reason": edit.get("reason")}
    js("workspace.fileTable.table.view.itemAtIndex(0).forceActiveFocus()")
    yield ("sleep", 0.3)
    found["table_focused"] = bool(js("(function () { for (var p = window.activeFocusItem; p; p = p.parent) if (p === workspace.fileTable) return true; return false })()"))
    key(Qt.Key_Delete)
    yield ("sleep", 0.8)
    found["after_delete_key"] = {"in_list": bool(js(f"!!session.byId['{held}']")), "toast": str(js("toastItem.shown ? toastItem.text : ''"))}
    js(f"session.checkOnly(function (x) {{ return x.id === '{held}' || x.id === '{other}' }})")
    yield ("sleep", 0.3)
    edit2 = json.loads(js("JSON.stringify(window.barItems(1).filter(function (x) { return x.text === 'Remove checked' })[0])"))
    found["edit_remove_both_disabled"] = edit2.get("disabled")
    js("session.removeChecked()")
    yield ("sleep", 1.5)
    found["after_remove_both"] = {"held_in_list": bool(js(f"!!session.byId['{held}']")), "other_in_list": bool(js(f"!!session.byId['{other}']")),
                                  "toast": str(js("toastItem.shown ? toastItem.text : ''"))}
    b = bridge()
    req = urllib.request.Request(b.property("endpoint") + "/api/inputs/" + held, method="DELETE",
                                 headers={"Authorization": "Bearer " + b.property("token")})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            found["service_delete"] = {"status": r.status, "body": json.loads(r.read().decode("utf-8") or "{}")}
    except urllib.error.HTTPError as e:
        found["service_delete"] = {"status": e.code, "body": json.loads(e.read().decode("utf-8") or "{}")}
    found["paused_images"] = (service_get("/health").get("engine") or {}).get("paused")
    js("session.resume()")
    yield ("sleep", 1.0)
    found["toast_after_resume"] = str(js("toastItem.shown ? toastItem.text : ''"))
    yield ("wait", lambda: bool(js(f"!!session.byId['{held}'].run && session.byId['{held}'].run.state === 'done'")), 240)
    found["held_done"] = True
    found["inputs_after"] = [x.get("id") for x in service_get("/api/inputs").get("items", [])]


def show_moved():
    """(v6b:qa-fix-1): Show file on a result that was moved away says why. One image is upscaled; with its result in
    place Show file opens its folder (the service's dry run: CU_OPEN_DRYRUN=1, nothing opens on screen); moved, the
    service answers 404 not_found and the window says the service's sentence in a toast and in Activity."""
    yield ("wait", connected, 60)
    js(f"window.addPaths({json.dumps([picture('moved.png')])})")
    yield ("wait", wait_images(1), 30)
    js("session.checkAll(true); window.startBatch()")
    yield ("wait", lambda: bool(js("!!session.images[0].run && session.images[0].run.state === 'done' && session.images[0].versions.length > 0")), 180)
    out = str(js("session.images[0].versions[session.images[0].versions.length - 1].output"))
    found["output_exists"] = os.path.isfile(out)
    js("toastItem.shown = false; window.showFile({ kind: 'image', im: session.images[0] })")
    yield ("sleep", 1.5)
    found["in_place_toast"] = str(js("toastItem.shown ? toastItem.text : ''"))
    os.replace(out, out + ".moved")
    js("window.showFile({ kind: 'image', im: session.images[0] })")
    yield ("wait", lambda: bool(js("toastItem.shown && toastItem.text.indexOf('Could not open') === 0")), 15)
    found["moved_toast"] = str(js("toastItem.text"))
    found["activity"] = json.loads(js("JSON.stringify(session.activity.slice(-1))"))
    # HUNT1-1 against the service's own answer: the done item's run is frozen, and did not match earlier results
    found["run_match"] = json.loads(js("JSON.stringify([session.images[0].run.matchEarlier, session.images[0].versions[0].matchEarlier])"))
    found["record_match_row"] = "Match earlier" in str(js("JSON.stringify(workspace.panel.recordRows())"))


def engine_away():
    """H2-2 and H2-11 (v6b:qa-fix-1), live: the window's requests go to a port nothing listens on (as a service that hangs or
    restarts looks to the window) while the service runs on. A start made then waits for the engine, and a removal made
    then is kept; once the engine answers, the start goes once (one job on the service for that image) and the removal
    reaches the service, so the window and the service list the same images."""
    import socket
    yield ("wait", connected, 60)
    js(f"window.addPaths({json.dumps([picture('away-a.png'), picture('away-b.png'), picture('away-c.png')])})")
    yield ("wait", wait_images(3), 30)
    yield ("sleep", 0.8)
    ids = json.loads(js("JSON.stringify(session.images.map(function (im) { return im.id }))"))
    found["ids"] = ids
    real = str(js("service.endpoint"))
    port = None
    for cand in range(18969, 18949, -1):
        s = socket.socket()
        s.settimeout(0.3)
        try:
            if s.connect_ex(("127.0.0.1", cand)) != 0:
                port = cand
                break
        finally:
            s.close()
    js("service.endpoint = 'http://127.0.0.1:%d'" % port)
    yield ("wait", lambda: bool(js("session.lostEngine")), 30)
    js("session.checkOnly(function (im) { return im.id === '%s' }); window.startBatch()" % ids[0])
    yield ("wait", lambda: int(js("session.held.length")) == 1 and bool(js("toastItem.shown")), 20)
    rows = "session.images.map(function (im) { var st = L.statusOf(im, null); return [im.id, st.status, st.word || ''] })"
    found["while_away"] = {"rows": json.loads(js("JSON.stringify(" + rows + ")")), "toast": str(js("toastItem.shown ? toastItem.text : ''")),
                           "held": int(js("session.held.length")), "commit_tip": str(js("window.commitTip()"))}
    js("session.checkOnly(function (im) { return im.id === '%s' }); session.removeChecked()" % ids[1])
    yield ("wait", lambda: len(json.loads(js("JSON.stringify(Object.keys(session.unsentDeletes))"))) == 1, 20)
    found["after_remove"] = {"window": json.loads(js("JSON.stringify(session.images.map(function (im) { return im.id }))")),
                             "unsent": json.loads(js("JSON.stringify(Object.keys(session.unsentDeletes))"))}
    js("service.endpoint = '%s'" % real)
    yield ("wait", lambda: not bool(js("session.lostEngine")), 30)
    yield ("wait", lambda: bool(js("!!session.byId['%s'].run && session.byId['%s'].run.state === 'done'" % (ids[0], ids[0]))), 240)
    yield ("wait", lambda: not json.loads(js("JSON.stringify(Object.keys(session.unsentDeletes).concat(Object.keys(session.deleting)))")), 30)
    jobs = service_get("/api/jobs?limit=200").get("jobs", [])
    found["service_jobs_for_a"] = len([j for j in jobs if any(it.get("media_id") == ids[0] for it in j.get("items", []))])
    found["service_inputs"] = sorted(x.get("id") for x in service_get("/api/inputs").get("items", []))
    found["window_ids"] = sorted(json.loads(js("JSON.stringify(session.images.map(function (im) { return im.id }))")))
    found["unsent_after"] = json.loads(js("JSON.stringify(Object.keys(session.unsentDeletes))"))


def gate_g17():
    """
    the window's first frame and the workspace with images, a Look change across many checked images, the panel swap and
    Ctrl+Enter to the Upscale dialog's first frame."""
    marks = {}
    swaps = []
    window().frameSwapped.connect(lambda: swaps.append(time.perf_counter()))
    marks["first_frame_s"] = None
    yield ("wait", lambda: len(swaps) > 0, 30)
    marks["first_frame_s"] = round(swaps[0] - START, 3)
    yield ("wait", connected, 60)
    marks["engine_answered_s"] = round(time.perf_counter() - START, 3)
    pics = [picture(f"p{i}.png") for i in range(50)]
    t = time.perf_counter()
    js(f"window.addPaths({json.dumps(pics)})")
    yield ("wait", wait_images(50), 120)
    marks["add_50_images_to_rows_s"] = round(time.perf_counter() - t, 3)
    js("session.checkAll(true)")
    yield ("sleep", 0.5)

    def frame_after(action):
        n = len(swaps)
        t0 = time.perf_counter()
        js(action)
        return n, t0
    n, t0 = frame_after("session.setLook('Strong')")
    yield ("wait", lambda: len(swaps) > n, 10)
    marks["scope_edit_50_images_to_frame_ms"] = round((swaps[n] - t0) * 1000, 1)
    n, t0 = frame_after("workspace.panel.view = 'settings'")
    yield ("wait", lambda: len(swaps) > n, 10)
    marks["panel_swap_to_first_frame_ms"] = round((swaps[n] - t0) * 1000, 1)
    js("workspace.panel.view = 'list'")
    yield ("sleep", 0.4)
    n = len(swaps)
    t0 = time.perf_counter()
    key(Qt.Key_Return, Qt.ControlModifier)
    yield ("wait", lambda: len(swaps) > n and bool(js("upscaleDialog.open")), 10)
    marks["ctrl_enter_to_dialog_frame_ms"] = round((swaps[n] - t0) * 1000, 1)
    found["timings"] = marks
    found["label"] = "PROXY: offscreen, software rendering, CPU only, under other load; never the targets"


def batch_groups():
    """
    runs with its own image's settings, the files are named as the Upscale dialog said, a Bolt result lands in the
    Drafts folder, the estimate is known before Start, and Stop batch stops every job of the batch."""
    yield ("wait", connected, 60)
    yield ("wait", lambda: bool(js("session.rulesFast.available")), 90)
    js(f"window.addPaths({json.dumps([picture('a-redux.png'), picture('b-redux.png'), picture('c-bolt.png')])})")
    yield ("wait", wait_images(3), 30)
    ids = js("session.images.map(function (im) { return im.id })")
    js(f"session.checkOnly(function (im) {{ return im.id === '{ids[1]}' }}); session.setScale(4)")
    js(f"session.checkOnly(function (im) {{ return im.id === '{ids[2]}' }}); session.setMode('fast')")
    js("session.checkAll(true)")
    yield ("wait", lambda: bool(js("session.estimate !== null && session.estimate.known")), 30)
    found["estimate_minutes"] = float(js("session.estimate.minutes"))
    found["planned"] = js("session.images.map(function (im) { return { mode: im.settings.mode, scale: im.settings.scale, name: window.expectedResult(im.id) } })")
    js("window.startBatch()")
    yield ("wait", lambda: bool(js("session.images.every(function (im) { return im.run && im.run.state === 'done' })")), 300)
    found["ran"] = js("session.images.map(function (im) { return { mode: im.run.effective.mode || 'standard', scale: im.run.effective.scale, output: im.run.output, job: im.run.jobId } })")
    found["output_folder"] = str(js("window.outputFolder"))
    found["drafts_on"] = bool(js("window.draftsOn"))
    # Compare's panes move together (P7: v2's proof was a still picture): the first image's result in
    # Compare at 100 %, a drag in its Before pane, and every pane's drawn offset read after it. v4: with four
    # panes, Before and three versions (two more versions of the first image, Strong and Light, made first)
    for look in ("Strong", "Light"):
        n_before = int(js(f"(session.byId['{ids[0]}'].versions || []).length"))
        js(f"session.upscaleAgain('{ids[0]}', false); session.checkOnly(function (im) {{ return im.id === '{ids[0]}' }}); session.setLook('{look}'); window.startBatch()")
        yield ("wait", lambda: int(js(f"(session.byId['{ids[0]}'].versions || []).length")) > n_before and not bool(js("session.running")), 180)
    js(f"session.view('{ids[0]}'); workspace.panelsHidden = false; workspace.canvas.chooseView('compare')")
    yield ("sleep", 1.0)
    before = json.loads(js("JSON.stringify(window.paneScan())"))
    cv = json.loads(js("JSON.stringify(workspace.canvas.mapToItem(null, 0, 0))"))
    cw, ch = float(js("workspace.canvas.width")), float(js("workspace.canvas.height"))
    start = QPoint(int(cv["x"] + cw * 0.25), int(cv["y"] + ch * (0.25 if len(before) >= 3 else 0.5)))
    QTest.mousePress(window(), Qt.LeftButton, Qt.NoModifier, start)
    for k in range(1, 9):
        QTest.mouseMove(window(), QPoint(start.x() - 12 * k, start.y() - 8 * k))
        yield ("sleep", 0.03)
    QTest.mouseRelease(window(), Qt.LeftButton, Qt.NoModifier, QPoint(start.x() - 96, start.y() - 64))
    yield ("sleep", 0.6)
    after = json.loads(js("JSON.stringify(window.paneScan())"))
    found["compare_sync"] = {"panes": len(after), "before": [[p["picX"], p["picY"]] for p in before],
                             "after": [[p["picX"], p["picY"]] for p in after], "zoom": [p["zoom"] for p in after]}
    js("workspace.canvas.chooseView('single')")
    # a second batch of the same three, stopped while it runs: Stop batch reaches every job
    js("session.images.forEach(function (im) { session.upscaleAgain(im.id, false) }); session.checkAll(true)")
    js("window.startBatch()")
    yield ("wait", lambda: bool(js("session.images.some(function (im) { return im.run && im.run.state === 'running' })")), 60)
    found["jobs_in_second_batch"] = int(js("Object.keys(session.activeImages.reduce(function (m, im) { m[im.run.jobId] = 1; return m }, {})).length"))
    js("session.stopBatch()")
    yield ("wait", lambda: not bool(js("session.running")), 90)
    yield ("sleep", 1.0)
    found["after_stop"] = js("session.images.map(function (im) { return im.run ? im.run.state : 'none' })")
    # folder named Enhanced in each image's folder; Start makes one job per settings group and folder; Pause holds every
    # job and Resume carries them all on; the engine ends mid-batch and the window's restart carries every job on; each
    # result lands in its own folder's Enhanced, the draft in Enhanced\Drafts
    # projC holds an image named as one in projA, so the two results share a name in two folders
    for sub in ("projA", "projB", "projC"):
        (STATE / sub).mkdir(exist_ok=True)
    n0 = int(js("session.images.length"))
    js(f"window.addPaths({json.dumps([picture('projA/a1.png'), picture('projA/a2.png'), picture('projB/b1.png'), picture('projB/b2-bolt.png'), picture('projC/a1.png')])})")
    yield ("wait", wait_images(n0 + 5), 30)
    js("session.checkOnly(function (im) { return /b2-bolt/.test(im.path) }); session.setMode('fast')")
    js("session.checkOnly(function (im) { return /proj[ABC]/.test(im.path) })")
    yield ("wait", lambda: bool(js("session.estimate !== null && session.estimate.known")), 30)
    js("window.openUpscale(null)")
    yield ("sleep", 0.6)
    beside = {"folders": int(js("upscaleDialog.sourceFolders.length")), "opens_beside": bool(js("upscaleDialog.beside")),
              "start_enabled": not bool(js("upscaleDialog.actions[1].disabled")), "save_to": str(js("upscaleDialog.saveToLine")),
              # the names the Upscale dialog shows, row by row (the same file name in two folders)
              "planned": js("upscaleDialog.queue.map(function (im, i) { return { path: im.path, mode: im.settings.mode, name: upscaleDialog.names[i] } })")}
    found["beside"] = beside          # kept as it fills, so a step that times out is named in the report
    STATES = "session.images.filter(function (im) { return /proj[ABC]/.test(im.path) }).map(function (im) { return im.run ? im.run.state + (im.run.jobId ? '' : ' (no job)') : 'none' })"
    js("upscaleDialog.open = false; window.startBatch()")
    beside["step"] = "started"
    yield ("wait", lambda: (beside.__setitem__("states_waiting", js(STATES)) or True)
           and bool(js("session.images.some(function (im) { return /proj[ABC]/.test(im.path) && im.run && im.run.state === 'running' })")), 60)
    beside["step"] = "one running"
    # every group's job is in the service before Pause (the window posts them one after another)
    yield ("wait", lambda: bool(js("session.images.filter(function (im) { return /proj[ABC]/.test(im.path) }).every(function (im) { return !!im.run && !!im.run.jobId })")) or (beside.__setitem__("states_waiting", js(STATES)) and False), 60)
    beside["jobs"] = int(js("Object.keys(session.images.filter(function (im) { return /proj[ABC]/.test(im.path) && im.run }).reduce(function (m, im) { m[im.run.jobId] = 1; return m }, {})).length"))
    # Pause: the cards finish their pass and hold; nothing new starts in any job
    beside["states_at_pause"] = js(STATES)
    beside["step"] = "pausing"
    js("session.pause()")
    yield ("wait", lambda: bool(js("session.paused")) and not bool(js("session.images.some(function (im) { return im.run && ['preparing', 'running', 'finishing'].indexOf(im.run.state) >= 0 })")), 60)
    held = js("session.images.filter(function (im) { return /proj[ABC]/.test(im.path) }).map(function (im) { return im.run ? im.run.state : 'none' })")
    yield ("sleep", 2.0)
    beside["paused_states"] = held
    beside["paused_after_2s"] = js("session.images.filter(function (im) { return /proj[ABC]/.test(im.path) }).map(function (im) { return im.run ? im.run.state : 'none' })")
    beside["band_paused"] = str(js("JSON.stringify(window.costState())"))
    beside["step"] = "resuming"
    js("session.resume()")
    yield ("wait", lambda: bool(js("session.images.some(function (im) { return /proj[ABC]/.test(im.path) && im.run && im.run.state === 'running' })")) or bool(js("session.images.filter(function (im) { return /proj[ABC]/.test(im.path) }).every(function (im) { return !!im.run && im.run.state === 'done' })")), 60)
    # the engine ends mid-batch: the window restarts it and every job carries on (the service's restart recovery)
    pending = int(js("session.images.filter(function (im) { return /proj[ABC]/.test(im.path) && !(im.run && im.run.state === 'done') }).length"))
    beside["pending_at_engine_end"] = pending
    beside["step"] = "engine end"
    beside["states_at_engine_end"] = js(STATES)
    if pending:
        bridge().service.close()
        yield ("wait", lambda: bool(js("hostBridge.busy")) or not bool(js("hostBridge.ready")), 30)
        yield ("wait", lambda: bool(js("hostBridge.ready")), 120)
    yield ("wait", lambda: bool(js("session.images.filter(function (im) { return /proj[ABC]/.test(im.path) }).every(function (im) { return im.run && im.run.state === 'done' })")), 240)
    beside["step"] = "done"
    beside["ran"] = js("session.images.filter(function (im) { return /proj[ABC]/.test(im.path) }).map(function (im) { return { path: im.path, mode: im.run.effective.mode || 'standard', output: im.run.output, job: im.run.jobId } })")
    # Stop batch across the per-folder jobs: the same images again, saved beside, then stopped
    beside["step"] = "stop across the folders' jobs"
    js("session.images.filter(function (im) { return /proj[ABC]/.test(im.path) }).forEach(function (im) { session.upscaleAgain(im.id, false) })")
    js("session.checkOnly(function (im) { return /proj[ABC]/.test(im.path) })")
    js("window.openUpscale(null)")
    yield ("sleep", 0.4)
    beside["stop_opens_beside"] = bool(js("upscaleDialog.beside"))
    js("upscaleDialog.open = false; window.startBatch()")
    yield ("wait", lambda: bool(js("session.images.filter(function (im) { return /proj[ABC]/.test(im.path) }).every(function (im) { return !!im.run && !!im.run.jobId })")), 60)
    yield ("wait", lambda: bool(js("session.images.some(function (im) { return /proj[ABC]/.test(im.path) && im.run && im.run.state === 'running' })")), 60)
    beside["stop_jobs"] = int(js("Object.keys(session.activeImages.filter(function (im) { return /proj[ABC]/.test(im.path) }).reduce(function (m, im) { m[im.run.jobId] = 1; return m }, {})).length"))
    js("session.stopBatch()")
    yield ("wait", lambda: not bool(js("session.running")), 90)
    yield ("sleep", 1.0)
    beside["after_stop"] = js(STATES)


def at(name):
    """The middle of a named target (Main.targetRect, as the capture's real input finds it), in window coordinates."""
    r = js(f"JSON.stringify(window.targetRect('{name}'))")
    r = json.loads(r) if r and r != "null" else None
    return QPoint(int(r[0] + r[2] / 2), int(r[1] + r[3] / 2)) if r else None


def tip_closes():
    """A tooltip closes with what owns it (WCAG 1.4.13): Edit's Undo, unavailable, hovered shows its
    reason beside the menu, and Esc closes the menu and the reason together; a Look chosen by pointer (from its list, or
    its cell) leaves no tooltip up once the pointer has moved on."""
    yield ("wait", connected, 60)
    js("window.minimumWidth = 0; window.minimumHeight = 0; window.width = 1280; window.height = 800")
    js(f"window.addPaths({json.dumps([picture('t1.png'), picture('t2.png')])})")
    yield ("wait", wait_images(2), 30)
    yield ("sleep", 0.5)
    tips = "JSON.stringify(window.tipReport())"
    QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, at("menuTitle:1"))
    yield ("sleep", 0.4)
    QTest.mouseMove(window(), at("menuItem:0"))
    yield ("sleep", 1.2)
    found["menu_tip_while_open"] = json.loads(js(tips))
    # Esc closes the tooltip first, then the menu; pressed until the menu is closed, at most three times
    found["escapes"] = 0
    while bool(js("menus.open")) and found["escapes"] < 3:
        key(Qt.Key_Escape)
        found["escapes"] += 1
        yield ("sleep", 0.1)
    yield ("sleep", 0.1)
    found["menu_open_after_esc"] = bool(js("menus.open"))
    found["menu_tip_200ms_after_esc"] = json.loads(js(tips))
    yield ("sleep", 0.6)
    found["menu_tip_800ms_after_esc"] = json.loads(js(tips))
    # the Look: Redux's settings, the Look's third choice chosen by pointer, the pointer moved to the canvas
    QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, at("modeRow_standard"))
    yield ("sleep", 0.6)
    QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, at("look"))
    yield ("sleep", 0.4)
    found["look_is_a_list"] = bool(js("menus.open"))
    if found["look_is_a_list"]:
        QTest.mouseMove(window(), at("menuItem:0"))
        yield ("sleep", 1.0)
        found["look_hint_while_open"] = json.loads(js(tips))
        QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, at("menuItem:2"))
    else:
        QTest.mouseMove(window(), at("lookCell:0"))
        yield ("sleep", 1.0)
        found["look_hint_while_open"] = json.loads(js(tips))
        QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, at("lookCell:2"))
    yield ("sleep", 0.2)
    QTest.mouseMove(window(), at("canvas"))
    yield ("sleep", 0.2)
    found["look_tip_200ms_after"] = json.loads(js(tips))
    found["look_chosen"] = str(js("session.viewed ? session.viewed.settings.look : ''"))


HALO_REQ = ("JSON.stringify(session.images.map(function (im) { var r = session.requestOf ? session.requestOf(im) : null; "
            "return r ? !!r.halo_reduction : (!!im.settings.haloReduction && !!session.haloAdvertised) }))")
HALO_LISTED = ("session.controls = Object.assign({}, session.controls || {}, { halo_reduction: { key: 'halo_reduction', "
               "label: 'Halo Reduction (beta)', default: false } })")
HALO_UNLISTED = "(function () { var c = Object.assign({}, session.controls || {}); delete c.halo_reduction; session.controls = c })()"
HALO_WORDS = ("JSON.stringify({ stored: session.images.map(function (im) { return !!im.settings.haloReduction }), "
              "switchOn: !!workspace.panel.haloSwitch && workspace.panel.haloSwitch.chosen, "
              "costTip: window.costState().tip || '', "
              "dialogHalo: upscaleDialog.haloCount, "
              "dialogLine: (function () { var w = window.findNamed(window.contentItem, 'upscale_halo', 0); return w ? String(w.value) : '' })() })")


def halo_switch():
    """Halo Reduction (beta) operated as a person operates it: three images checked; the service
    listing it (as the build script's will); the switch clicked on (every request carries it), clicked off at once and
    one Undo (back on: two toggles are two steps), Redo (off); on again and saved as a preset (the preset keeps it),
    off, the preset applied (on again); the listing taken away (no request carries it, and no surface says On); a batch
    started there (the job store's settings hold no halo_reduction) and, listed again, a second start (the request
    carries it, and today's demo service refuses a setting it does not know, by name). The images' settings are kept for
    halo_restart, which starts the window again on the same state folder."""
    yield ("wait", connected, 60)
    js("window.minimumWidth = 0; window.minimumHeight = 0; window.width = 1920; window.height = 1080")
    js(f"window.addPaths({json.dumps([picture('h1.png'), picture('h2.png'), picture('h3.png')])})")
    yield ("wait", wait_images(3), 30)
    js("session.checkAll(true); session.view(session.images[0].id)")
    yield ("sleep", 0.5)
    found["unlisted_at_start"] = {"requests": json.loads(js(HALO_REQ)), "advertised": bool(js("session.haloAdvertised"))}
    js(HALO_LISTED)
    yield ("sleep", 0.3)
    found["advertised"] = bool(js("session.haloAdvertised"))
    QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, at("panel_halo"))
    yield ("sleep", 0.3)
    found["after_on"] = json.loads(js(HALO_REQ))
    QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, at("panel_halo"))     # off again, within 1.5 s
    yield ("sleep", 0.3)
    found["after_off"] = json.loads(js(HALO_REQ))
    key(Qt.Key_Z, Qt.ControlModifier)
    yield ("sleep", 0.3)
    found["after_undo"] = json.loads(js(HALO_REQ))
    key(Qt.Key_Y, Qt.ControlModifier)
    yield ("sleep", 0.3)
    found["after_redo"] = json.loads(js(HALO_REQ))
    QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, at("panel_halo"))
    yield ("sleep", 0.3)
    found["before_preset"] = json.loads(js(HALO_REQ))
    js("window.savePresetAs('Halo test')")
    yield ("sleep", 0.4)
    found["preset_saved"] = json.loads(js("JSON.stringify(workspaceBridge.presets.filter(function (p) { return p.name === 'Halo test' }).map(function (p) { return p.settings }))"))
    QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, at("panel_halo"))
    yield ("sleep", 1.7)
    found["before_apply"] = json.loads(js(HALO_REQ))
    # the preset applied from Edit > Presets, as its menu item acts
    js("(function () { var it = window.presetItems().filter(function (i) { return i.text === 'Halo test' })[0]; it.act() })()")
    yield ("sleep", 0.4)
    found["after_apply"] = json.loads(js(HALO_REQ))
    # on for all three by the window's own call (whatever the preset did), then the service stops listing it: the
    # settings keep it, nothing says On, no request carries it
    js("session.setHalo(true)")
    yield ("sleep", 0.3)
    found["stored_before_unlisting"] = json.loads(js("JSON.stringify(session.images.map(function (im) { return !!im.settings.haloReduction }))"))
    js(HALO_UNLISTED)
    yield ("sleep", 0.4)
    found["unlisted_requests"] = json.loads(js(HALO_REQ))
    js("window.openUpscale(null)")
    yield ("sleep", 0.6)
    found["unlisted_words"] = json.loads(js(HALO_WORDS))
    js("upscaleDialog.open = false")
    yield ("sleep", 0.3)
    # one of the three started there (the other two stay ready for the restart's dialog)
    js("session.checkOnly(function (im) { return im.id === session.images[0].id })")
    js("window.startBatch()")
    yield ("wait", lambda: bool(js("!!session.images[0].run && session.images[0].run.state === 'done'")), 240)
    found["store_unlisted"] = [it.get("effective") or {} for j in service_get("/api/jobs?limit=50").get("jobs", [])
                               for it in service_get("/api/jobs/" + j["id"]).get("items", [])]
    # listed again: the next request carries it (the demo service, which does not know it, refuses it by name)
    js("session.upscaleAgain(session.images[0].id, false)")
    js("session.checkAll(true)")
    js(HALO_LISTED)
    yield ("sleep", 0.3)
    js("session.setHalo(true)")
    yield ("sleep", 0.4)
    found["listed_requests"] = json.loads(js(HALO_REQ))
    found["listed_words"] = json.loads(js(HALO_WORDS))
    n_jobs = len(service_get("/api/jobs?limit=50").get("jobs", []))
    js("toastItem.text = ''")
    js("window.startBatch()")
    t0 = time.monotonic()
    yield ("wait", lambda: "recognised" in str(js("toastItem.text")) or time.monotonic() - t0 > 15, 30)
    found["listed_toast"] = str(js("toastItem.text"))
    found["listed_new_jobs"] = len(service_get("/api/jobs?limit=50").get("jobs", [])) - n_jobs
    js(HALO_UNLISTED)
    yield ("sleep", 0.3)
    found["stored_at_exit"] = json.loads(js("JSON.stringify(session.images.map(function (im) { return !!im.settings.haloReduction }))"))


def halo_restart():
    """The window started again on halo_switch's state folder: each image's Halo Reduction (beta) setting is
    restored as it was kept, and on a service that does not list it no request carries it and no surface says On."""
    yield ("wait", connected, 60)
    js("window.minimumWidth = 0; window.minimumHeight = 0; window.width = 1920; window.height = 1080")
    yield ("wait", lambda: int(js("session.images.length")) >= 3, 30)
    yield ("sleep", 1.0)
    js("session.checkAll(true); session.view(session.images[0].id)")
    yield ("sleep", 0.5)
    found["restored_stored"] = json.loads(js("JSON.stringify(session.images.map(function (im) { return !!im.settings.haloReduction }))"))
    found["restored_requests"] = json.loads(js(HALO_REQ))
    found["restored_ready"] = int(js("session.readyChecked.length"))
    js("window.openUpscale(null)")
    yield ("sleep", 0.6)
    found["restored_words"] = json.loads(js(HALO_WORDS))
    js("upscaleDialog.open = false")
    js(HALO_LISTED)
    yield ("sleep", 0.4)
    found["restored_listed_requests"] = json.loads(js(HALO_REQ))


SCENARIOS = {"tip_closes": tip_closes, "halo_switch": halo_switch, "halo_restart": halo_restart, "tray_finish": tray_finish, "paused_finish_held": paused_finish_held, "paused_delete": paused_delete, "gate_g4": gate_g4, "gate_g5": gate_g5, "gate_g8": gate_g8, "gate_g17": gate_g17, "batch_groups": batch_groups, "a11y": accessible_names, "a11y_failed": accessible_failure, "motion_strip": motion_strip, "presets": presets, "modal": modal, "clicked": clicked, "states": states, "oom": oom, "close": close, "shortcuts": shortcuts,
             "motion": motion, "motion_proof": motion, "prefs": prefs, "prefs_seeded": prefs_seeded, "mode_fit": mode_fit, "one_finish": one_finish, "gave_up": gave_up, "show_moved": show_moved, "engine_away": engine_away}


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


if SCENARIO == "prefs_seeded":
    # The state's preferences.ini as the one-time move from the registry writes it, from a stand-in source.
    from PySide6.QtCore import QSettings
    from host.app import migrate_tab_preferences
    source = QSettings(str(STATE / "registry-stand-in.ini"), QSettings.Format.IniFormat)
    source.setValue("CreativeUpscalerTab/settings", json.dumps({"preset": "Default", "custom": False, "creativity": 50,
                    "resemblance": 60, "restoration": 35, "scale": 4, "protect": ["people", "vehicles"], "quickProtect": "",
                    "outputFormat": "png8"}, separators=(",", ":")))
    source.setValue("CreativeUpscalerTab/schema", "1")
    source.sync()
    (STATE / "demo").mkdir(parents=True, exist_ok=True)
    assert migrate_tab_preferences(STATE / "demo" / "preferences.ini", source) == 2
if SCENARIO in ("motion", "motion_proof"):
    from host import platform_settings
    platform_settings.client_area_animation = lambda: False   # as Windows reports with Animation effects turned off
    os.environ.pop("AE_REDUCE_MOTION", None)
if SCENARIO == "motion_strip":
    # G15 records the motion with Animation effects on, whatever the machine has: where Windows reports them off,
    # the window rightly takes its reduced path (no rise, no travel)
    from host import platform_settings
    platform_settings.client_area_animation = lambda: True    # as Windows reports with Animation effects turned on
    os.environ.pop("AE_REDUCE_MOTION", None)
QtQml.QQmlApplicationEngine = CapturedEngine
QtWidgets.QApplication = DrivenApplication
code = host.main(["--demo", "--state", str(STATE)])
print("EXIT", code, flush=True)
raise SystemExit(code)
