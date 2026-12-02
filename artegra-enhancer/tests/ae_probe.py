"""Offscreen probes for the v6 design-system tests (run as a script in its own process; prints one JSON object).

    python tests/ae_probe.py stems FONT_COPY_DIR
    python tests/ae_probe.py marks
    python tests/ae_probe.py components
    python tests/ae_probe.py keys
    python tests/ae_probe.py keys-nofilter
    python tests/ae_probe.py a11y
    python tests/ae_probe.py segmented-room

Each run uses the offscreen platform, the software backend and an empty font folder, so only the bundled Instrument
Sans files registered from their bytes can draw text. QT_SCALE_FACTOR may be set by the caller.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
EMPTY = tempfile.TemporaryDirectory(prefix="ae-probe-no-fonts-")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
os.environ["QSG_RENDER_LOOP"] = "basic"
os.environ["QT_QPA_FONTDIR"] = EMPTY.name
sys.path.insert(0, str(APP))

from PySide6.QtCore import QEventLoop, QTimer, QUrl, qInstallMessageHandler  # noqa: E402
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QImage, QPainter  # noqa: E402

MESSAGES = []
qInstallMessageHandler(lambda kind, context, message: MESSAGES.append((int(kind), message)))
APPLICATION = QGuiApplication([sys.argv[0]])


def settle(ms=400):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def warnings():
    return [m for k, m in MESSAGES if k in (1, 2, 3) and "Cannot find font directory" not in m]


def stem_width(image, row):
    """Ink summed across one scanline (white text on black): the stem's width in pixels, antialiasing included."""
    total = 0.0
    for x in range(image.width()):
        total += QColor(image.pixel(x, row)).red() / 255.0
    return total


def stems(font_copy_dir):
    from host import fonts
    faces = fonts.register(Path(font_copy_dir))
    out = {"families_visible": QFontDatabase.families(), "registered": faces, "large": {}, "roles": {}}
    # 1. Large: an "l" at 120 px per weight, drawn with the family and style its file loaded under.
    for weight in (400, 500, 600):
        face = faces[str(weight)]
        font = QFont(face["family"])
        font.setStyleName(face["style"])
        font.setWeight(QFont.Weight(weight))
        font.setPixelSize(120)
        img = QImage(160, 160, QImage.Format_RGB32)
        img.fill(QColor("black"))
        p = QPainter(img)
        p.setFont(font)
        p.setPen(QColor("white"))
        p.drawText(40, 130, "l")
        p.end()
        out["large"][str(weight)] = {"stem": round(stem_width(img, 80), 3), "resolved": font.family() + " / " + font.styleName()}
    # 2. The real roles in QML (AeText), at their own sizes: an "l" per role, ink summed across its stem.
    from PySide6.QtQuick import QQuickView
    view = QQuickView()
    view.rootContext().setContextProperty("aeFontFamilies", faces)
    ae = (APP / "ui" / "qml" / "ae").as_uri()
    qml = Path(EMPTY.name) / "roles.qml"
    roles = ["meta", "body", "bodyStrong", "title", "heading"]
    items = "\n".join(f'AeText {{ x: {20 + 60 * i}; y: 10; role: "{r}"; color: "white"; text: "l" }}' for i, r in enumerate(roles))
    qml.write_text(f'import QtQuick\nimport "{ae}"\nRectangle {{ width: 340; height: 50; color: "black"\n{items}\n}}\n', encoding="utf-8")
    view.setSource(QUrl.fromLocalFile(str(qml)))
    view.show()
    settle()
    img = view.grabWindow()
    scale = img.width() / 340.0
    for i, r in enumerate(roles):
        x0, x1 = int((20 + 60 * i) * scale), int((20 + 60 * i + 40) * scale)
        best = 0.0
        for row in range(int(14 * scale), int(30 * scale)):
            total = sum(QColor(img.pixel(x, row)).red() / 255.0 for x in range(x0, x1))
            best = max(best, total)
        out["roles"][r] = round(best / scale, 3)
    out["warnings"] = warnings()
    return out


def marks():
    """Render the Beta's CuModeMark and v6's AeModeMark for Redux and Bolt, at rest and mid-motion, side by side."""
    from PySide6.QtQuick import QQuickView
    creative = (APP / "ui" / "qml" / "creative").as_uri()
    ae = (APP / "ui" / "qml" / "ae").as_uri()
    states = [("standard", ""), ("fast", ""), ("standard", "s0: 2; s1: 1; s2: 0.5"), ("fast", "drawn: 0.5"),
              ("standard", "s0: 1; s1: 2; s2: 2"), ("fast", "drawn: 0.25")]
    rows = []
    for i, (mode, extra) in enumerate(states):
        # the motion values are set after creation: a mark resets its motion state when its mode is first set
        sets = "; ".join(f"{{id}}.{part.split(':')[0].strip()} = {part.split(':')[1].strip()}" for part in extra.split(";") if part.strip())
        for prefix, kind, y in (("b", "Beta.CuModeMark", 8), ("v", "V6.AeModeMark", 40)):
            rows.append(f'{kind} {{ id: {prefix}{i}; x: {8 + 24 * i}; y: {y}; mode: "{mode}"; color: "#ffffff"; restColor: "#ffffff"; '
                        f'Component.onCompleted: {{ {sets.format(id=prefix + str(i))} }} }}')
    qml = Path(EMPTY.name) / "marks.qml"
    qml.write_text(f'import QtQuick\nimport "{creative}" as Beta\nimport "{ae}" as V6\n'
                   f'Rectangle {{ width: {16 + 24 * len(states)}; height: 64; color: "#000000"\n' + "\n".join(rows) + "\n}\n", encoding="utf-8")
    view = QQuickView()
    view.setSource(QUrl.fromLocalFile(str(qml)))
    view.show()
    settle()
    img = view.grabWindow()
    scale = img.width() / float(16 + 24 * len(states))
    side = int(round(16 * scale))
    out = {"scale": scale, "cells": []}
    for i, (mode, extra) in enumerate(states):
        x0 = int(round((8 + 24 * i) * scale))
        a = [img.pixel(x0 + dx, int(round(8 * scale)) + dy) for dy in range(side) for dx in range(side)]
        b = [img.pixel(x0 + dx, int(round(40 * scale)) + dy) for dy in range(side) for dx in range(side)]
        ink = sum(1 for v in a if QColor(v).red() > 0)
        out["cells"].append({"mode": mode, "motion": extra or "rest", "ink_px": ink, "diff_px": sum(1 for u, v in zip(a, b) if u != v)})
    out["warnings"] = warnings()
    return out


def components():
    """Instantiate every type the ae module lists, at its defaults and with every state property set, and report any
    QML warning."""
    from PySide6.QtQuick import QQuickView
    ae = APP / "ui" / "qml" / "ae"
    names = [line.split()[0] for line in (ae / "qmldir").read_text(encoding="utf-8").splitlines()
             if line.strip() and not line.startswith("singleton")]
    blocks = []
    for n in names:
        blocks.append(f"{n} {{}}")
        if n not in ("AeIcon", "AeModeMark", "AeText", "AeFocusRing", "AeShadow", "AeFloat", "AeBrandmark", "AeTooltip", "AeScrim",
                     "AeStatusCell", "AeActivityRow", "AeHeader", "AeMenu", "AeMenuBar", "AeStatusRow", "AeInputWatcher",
                     "AeMessageLine", "AeTable", "AeHoverEdge", "AeLines"):
            for st in ("forceHover: true", "forcePressed: true; forceHover: true", "forceFocus: true", "disabled: true; disabledReason: \"Because.\"",
                       "chosen: true", "busy: true", "error: true; errorText: \"It failed.\""):
                blocks.append(f"{n} {{ {st} }}")
    qml = Path(EMPTY.name) / "components.qml"
    qml.write_text(f'import QtQuick\nimport "{ae.as_uri()}"\nItem {{ width: 800; height: 600\nAeInputWatcher {{ anchors.fill: parent }}\n'
                   + "\n".join(blocks) + "\n}\n", encoding="utf-8")
    view = QQuickView()
    view.rootContext().setContextProperty("aeFontFamilies", {})
    from host import fonts
    view.rootContext().setContextProperty("aeFontFamilies", fonts.register(APP / "ui" / "qml" / "creative" / "fonts"))
    view.setSource(QUrl.fromLocalFile(str(qml)))
    view.show()
    settle(600)
    root = view.rootObject()
    return {"types": len(names), "instances": len(blocks), "loaded": root is not None, "warnings": warnings()}


KEYS_QML = r'''
import QtQuick
import "%(ae)s"
Item {
    id: root
    width: 1200; height: 700
    focus: true
    function ownerOf(it) { while (it && it.kbFocus === undefined) it = it.parent; return it }
    function inside(it, top) { for (var a = it; a; a = a.parent) if (a === top) return true; return false }
    function info() {
        var it = root.Window.activeFocusItem, o = ownerOf(it)
        var dlg = dlgLoader.item
        return JSON.stringify({ item: it ? (it.objectName || String(it)) : "none", owner: o ? o.objectName : "none",
                                kb: o ? o.kbFocus : false, mode: Ae.keyboardMode,
                                inDialog: dlg ? inside(it, dlg) : (again.open ? inside(it, again) : false),
                                dialogOpen: dlg ? dlg.open : false, againOpen: again.open,
                                tip: Ae.shownTipOwner ? Ae.shownTipOwner.objectName : "" })
    }
    Row {
        x: 20; y: 20; spacing: 12
        AeButton { id: b1; objectName: "b1"; text: "One" }
        AeButton { id: b2; objectName: "b2"; text: "Two" }
        AeButton { objectName: "b3"; text: "Three"; disabled: true; disabledReason: "Nothing to do yet." }
        AeCheckBox { objectName: "c1"; text: "Check" }
        AeSegmented { objectName: "s1"; width: 200; cells: [{ text: "2×" }, { text: "4×" }]; current: 0 }
        AeSwitchRow { objectName: "sw1"; text: "Drafts"; sentence: "On." }
        AeField { objectName: "f1"; width: 200; label: "Name"; text: "Sample05" }
    }
    Loader {
        id: dlgLoader
        objectName: "dlgLoader"
        y: 200
        active: false
        sourceComponent: AeDialog {
            objectName: "dlg"
            title: "Stop the batch?"
            message: "Finished images stay."
            opener: b1
            actions: [{ text: "Keep working", kind: "secondary" }, { text: "Stop batch", kind: "danger", value: "stop" }]
            focusIndex: 0
            content: [
                AeButton { objectName: "dlgSave"; text: "Save copies…"; onFloat: true; disabled: true; disabledReason: "Check finished results first." },
                AeCheckBox { objectName: "dlgCheck"; y: 40; text: "Keep queued images" }
            ]
            onRejected: dlgLoader.active = false
            onChose: dlgLoader.active = false
        }
    }
    // declared open but hidden: it must never take Tab from the page
    AeDialog {
        objectName: "hiddenDialog"
        visible: false
        title: "Hidden"
        actions: [{ text: "OK", kind: "primary" }]
    }
    AeDialog {
        id: again
        objectName: "again"
        x: 600; y: 200
        open: false
        title: "Reopened"
        opener: b2
        actions: [{ text: "Cancel", kind: "secondary" }, { text: "Save", kind: "primary", value: 1 }]
        focusIndex: 1
    }
}
'''


def item_type():
    from PySide6.QtQuick import QQuickItem
    return QQuickItem


def keys(use_filter=True):
    """Drive the library with real key presses (QTest) on an active offscreen window: Tab and Shift+Tab, a pointer press,
    a dialog opened through a Loader, Esc order with a tooltip showing, and a dialog reopened by setting open. The
    host's key filter (host/keyboard.py) is installed exactly as the host installs it."""
    from PySide6.QtCore import QMetaObject, QPoint, Q_RETURN_ARG, Qt
    from PySide6.QtQuick import QQuickView
    from PySide6.QtTest import QTest
    from host import fonts, keyboard
    ae = (APP / "ui" / "qml" / "ae").as_uri()
    qml = Path(EMPTY.name) / "keys.qml"
    qml.write_text(KEYS_QML % {"ae": ae}, encoding="utf-8")
    view = QQuickView()
    view.rootContext().setContextProperty("aeFontFamilies", fonts.register(APP / "ui" / "qml" / "creative" / "fonts"))
    watcher = keyboard.install(APPLICATION, view.rootContext()) if use_filter else None
    view.setSource(QUrl.fromLocalFile(str(qml)))
    view.show()
    view.requestActivate()
    settle(300)
    root = view.rootObject()

    def info():
        return json.loads(QMetaObject.invokeMethod(root, "info", Q_RETURN_ARG("QVariant")))

    def key(k, mod=Qt.NoModifier, wait=40):
        QTest.keyClick(view, k, mod)
        QTest.qWait(wait)
        return info()

    out = {"active": view.isActive(), "filter": watcher is not None, "tab_walk": [], "pointer": None, "dialog": {}, "reopen": {}}
    out["start"] = info()
    for _ in range(7):
        out["tab_walk"].append(key(Qt.Key_Tab))
    b2 = root.findChild(item_type(), "b2")
    centre = b2.mapToScene(b2.boundingRect().center()).toPoint()
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(centre.x(), centre.y()))
    QTest.qWait(60)
    out["pointer"] = info()
    out["after_pointer_tab"] = key(Qt.Key_Tab)
    # a dialog through a Loader: focus goes in, Tab and Shift+Tab stay in, Esc closes it after a full cycle
    loader = root.findChild(item_type(), "dlgLoader")
    loader.setProperty("active", True)
    settle(250)
    d = out["dialog"]
    d["on_open"] = info()
    d["tabs"] = [key(Qt.Key_Tab) for _ in range(6)]
    d["backtabs"] = [key(Qt.Key_Backtab, Qt.ShiftModifier) for _ in range(3)]
    d["esc_after_cycle"] = key(Qt.Key_Escape, wait=250)
    # Esc order: a disabled control inside the dialog shows its reason on keyboard focus; the first Esc closes only that
    loader.setProperty("active", True)
    settle(250)
    for _ in range(8):
        now = key(Qt.Key_Tab)
        if now["owner"] == "dlgSave":
            break
    settle(150)
    d["tip_focus"] = info()
    d["esc_1"] = key(Qt.Key_Escape, wait=150)
    d["esc_2"] = key(Qt.Key_Escape, wait=250)
    # a dialog declared once and reopened by setting open
    again = root.findChild(item_type(), "again")
    again.setProperty("open", True)
    settle(250)
    out["reopen"]["on_open"] = info()
    out["reopen"]["tabs"] = [key(Qt.Key_Tab) for _ in range(3)]
    out["reopen"]["esc"] = key(Qt.Key_Escape, wait=250)
    out["warnings"] = warnings()
    return out


def a11y():
    """The accessibility tree of every component in every state: each focusable control has a name, and a disabled or
    busy control says so in its name (Qt reports a control as available unless it is disabled outright, and a disabled
    control here stays focusable so its reason can be reached). Version 4 (P5) also reads the states: a
    chosen toggle, checkbox, switch, radio or mode row is checked, a chosen table row is selected, a segmented control's
    name says its value, the viewer pane is named, and of two mode rows only the chosen one is a Tab stop."""
    from PySide6.QtGui import QAccessible
    from PySide6.QtQuick import QQuickItem, QQuickView
    from host import fonts
    ae = APP / "ui" / "qml" / "ae"
    names = [line.split()[0] for line in (ae / "qmldir").read_text(encoding="utf-8").splitlines()
             if line.strip() and not line.startswith("singleton")]
    skip = {"AeIcon", "AeModeMark", "AeText", "AeFocusRing", "AeShadow", "AeFloat", "AeBrandmark", "AeTooltip", "AeScrim",
            "AeInputWatcher", "AeMenu", "AeMenuBar", "AeHeader", "AeStatusRow", "AeStatusCell", "AeActivityRow", "AeTable", "AeMessageLine",
            "AeSetupCard", "AeActivityWindow", "AeControl", "AeHoverEdge", "AeLines"}
    # version 6: the composites, each walked to its child items, so the controls inside them (the status row's
    # menus and recoveries, the table's header cells and rows, the header's buttons, the menu bar's menus, a mode
    # list's rows) are held to the same rules: every Tab stop named, every unavailable one said so
    composites = {
        "AeStatusRow": 'width: 1400; count: "12 images"; middle: "failure"; words: "GPU 2 ran out of graphics memory during the detail pass."; '
                       'shortWords: "Out of memory"; actions: [{ text: "Try again using less memory", shortText: "Try with less memory" }]',
        "AeStatusRow|narrow": 'width: 664; count: "12 images"; middle: "failure"; words: "GPU 2 ran out of graphics memory during the detail pass."; '
                              'shortWords: "Out of memory"; actions: [{ text: "Try again using less memory", shortText: "Try with less memory" }]',
        "AeTable": 'width: 1120; height: 200; focusRow: 1; rows: [{ name: "Sample05_Exterior-Day.jpg", status: "ready" }, '
                   '{ name: "Sample05_Exterior-Dusk.jpg", busy: true, chosen: true, checked: true, statusWord: "GPU 1", measure: "detail 64 %", progress: 0.64 }]',
        "AeTable|list": 'width: 664; height: 200; rows: [{ name: "Sample05_Exterior-Day.jpg", status: "ready" }, { name: "Sample05_Exterior-Dusk.jpg", error: true, statusWord: "Drive full" }]',
        "AeHeader": 'version: "6.0.0-beta.1"; output: "7,680 × 4,800"; input: "3,840 × 2,400"; betaChip: true; updateAvailable: true',
        "AeMenuBar": "",
    }
    composite_blocks = []
    for key, props in composites.items():
        n = key.split("|")[0]
        composite_blocks.append(f'{n} {{ objectName: "{key}|composite"; {props} }}'.replace("; }", " }"))
    # each type with the words a screen gives it, so an empty name means the component lost them
    words = {"AeButton": 'text: "Save copies…"', "AeCheckBox": 'text: "Check all"', "AeChip": 'text: "Preview"; interactive: true',
             "AeCommitBand": 'text: "Upscale 4 images"', "AeDisclosureRow": 'label: "Protect"; value: "People"',
             "AeField": 'label: "Long edge"', "AeIconButton": 'label: "Split"; iconName: "split"', "AeKeycap": 'key: "Ctrl+O"',
             "AeMenuItem": 'text: "Add images…"', "AeRadioRow": 'text: "Use less memory"',
             "AeSegmented": 'label: "Scale"; cells: [{ text: "2×" }, { text: "4×" }]; current: 0', "AeViewerPane": 'name: "Redux 2×, Default"',
             "AeSelect": 'label: "Format"', "AeSlider": 'label: "Creativity"', "AeSplitButton": 'text: "Add images"',
             "AeSwitch": 'accessibleName: "Drafts"', "AeSwitchRow": 'text: "Drafts subfolder"', "AeTableHeaderCell": 'label: "Status"',
             "AeTableRow": 'name: "Sample05.jpg"', "AeModeRow": 'mode: "fast"', "AeWell": 'label: "Output"; value: "7,680"',
             "AeSectionTitle": 'text: "Upscale"', "AeToast": 'text: "Removed 3 images."', "AeSetupStep": 'text: "Install the engine"',
             "AeDialog": 'title: "Stop the batch?"', "AeRecord": "", "AeCostBand": 'line1: "About 2 h"', "AeDropTarget": "",
             "AeNavigator": "", "AeProgressBar": "", "AeScrollBar": "", "AeSeam": "", "AeZoomControl": ""}
    blocks = []
    for n in names:
        if n in skip:
            continue
        for label, st in (("rest", ""), ("disabled", 'disabled: true; disabledReason: "Because."'), ("busy", "busy: true"),
                          ("chosen", "chosen: true")):
            blocks.append(f'{n} {{ objectName: "{n}|{label}"; {words.get(n, "")}; {st} }}'.replace("; ;", ";"))
    # a toggle button that is on, and two mode rows as one radio group
    blocks.append('AeButton { objectName: "AeButton|toggle"; text: "Before"; toggle: true; chosen: true }')
    blocks.append('Column { AeModeRow { objectName: "group|redux"; mode: "standard"; chosen: true } AeModeRow { objectName: "group|bolt"; mode: "fast" } }')
    blocks.extend(composite_blocks)
    # version 6: Mixed says so in the name of each control that can take it
    blocks.append('AeSegmented { objectName: "mixed|segmented"; label: "Scale"; cells: [{ text: "2×" }, { text: "4×" }]; current: 0; mixed: true; labelRow: true }')
    blocks.append('AeSegmented { objectName: "mixed|segmentedSelect"; label: "Look"; cells: [{ text: "Light" }, { text: "Default" }, { text: "Strong" }, { text: "Heavy" }, { text: "Extreme" }]; current: 1; mixed: true }')
    blocks.append('AeSlider { objectName: "mixed|slider"; label: "Creativity"; mixed: true }')
    blocks.append('AeSelect { objectName: "mixed|select"; label: "Format"; valueText: "PNG 16-bit"; mixed: true }')
    qml = Path(EMPTY.name) / "a11y.qml"
    qml.write_text(f'import QtQuick\nimport "{ae.as_uri()}"\nItem {{ width: 800; height: 600\n' + "\n".join(blocks) + "\n}\n",
                   encoding="utf-8")
    view = QQuickView()
    view.rootContext().setContextProperty("aeFontFamilies", fonts.register(APP / "ui" / "qml" / "creative" / "fonts"))
    view.setSource(QUrl.fromLocalFile(str(qml)))
    view.show()
    settle(400)
    rows = []
    for item in view.rootObject().findChildren(QQuickItem):
        name = item.objectName()
        if "|" not in name:
            continue
        iface = QAccessible.queryAccessibleInterface(item)
        text = iface.text(QAccessible.Name) if iface else ""
        focusable = bool(iface.state().focusable) if iface else False
        st = iface.state() if iface else None
        rows.append({"item": name, "name": text, "focusable": focusable, "role": int(iface.role().value) if iface else -1,
                     "checkable": bool(st.checkable) if st else False, "checked": bool(st.checked) if st else False,
                     "selected": bool(st.selected) if st else False, "tabStop": bool(item.activeFocusOnTab())})
        if name.endswith("|composite"):
            for child in item.findChildren(QQuickItem):
                if not child.activeFocusOnTab() or not child.isVisible():
                    continue
                ci = QAccessible.queryAccessibleInterface(child)
                cname = ci.text(QAccessible.Name) if ci else ""
                cs = ci.state() if ci else None
                rows.append({"item": name + ">" + type(child).__name__ + ":" + (child.objectName() or ""), "name": cname,
                             "focusable": bool(cs.focusable) if cs else False, "role": int(ci.role().value) if ci else -1,
                             "checkable": bool(cs.checkable) if cs else False, "checked": bool(cs.checked) if cs else False,
                             "selected": bool(cs.selected) if cs else False, "tabStop": True, "inside": name.split("|")[0]})
    # every table row's own accessible name, full and list, read from the composites
    row_names = {}
    for item in view.rootObject().findChildren(QQuickItem):
        key = item.objectName()
        if not key.startswith("AeTable") or not key.endswith("|composite"):
            continue
        def visual(it):
            for ch in it.childItems():
                yield ch
                yield from visual(ch)
        for child in visual(item):
            if "AeTableRow" in child.metaObject().className() and child.isVisible():
                ci = QAccessible.queryAccessibleInterface(child)
                cs = ci.state() if ci else None
                row_names.setdefault(key.split("|composite")[0], []).append(
                    {"name": ci.text(QAccessible.Name) if ci else "", "selected": bool(cs.selected) if cs else False,
                     "checked": bool(cs.checked) if cs else False})
    unnamed = [r for r in rows if r["focusable"] and not r["name"].strip()]
    disabled_unsaid = [r for r in rows if r["item"].endswith("|disabled") and r["focusable"] and "unavailable" not in r["name"]]
    busy_unsaid = [r for r in rows if r["item"].endswith("|busy") and r["focusable"] and "busy" not in r["name"]]
    by = {r["item"]: r for r in rows}
    checked_types = ("AeCheckBox", "AeSwitch", "AeSwitchRow", "AeRadioRow", "AeModeRow", "AeIconButton")
    not_checked = [r for r in rows if r["item"].endswith("|chosen") and r["item"].split("|")[0] in checked_types and not r["checked"]]
    if not (by.get("AeButton|toggle", {}).get("checkable") and by.get("AeButton|toggle", {}).get("checked")):
        not_checked.append(by.get("AeButton|toggle", {"item": "AeButton|toggle", "missing": True}))
    not_selected = [r for r in rows if r["item"] == "AeTableRow|chosen" and not r["selected"]]
    seg = by.get("AeSegmented|rest", {})
    pane = by.get("AeViewerPane|rest", {})
    group = {"redux": by.get("group|redux", {}).get("tabStop"), "bolt": by.get("group|bolt", {}).get("tabStop")}
    inside = [r for r in rows if r.get("inside")]
    mixed = {r["item"].split("|")[1]: r["name"] for r in rows if r["item"].startswith("mixed|")}
    return {"nodes": len(rows), "focusable": sum(1 for r in rows if r["focusable"]), "unnamed_focusable": unnamed,
            "mixed_names": mixed, "row_names": row_names,
            "composites": {"walked": sorted({r["inside"] for r in inside}), "tab_stops_inside": len(inside),
                           "names_inside": sorted({r["name"] for r in inside})[:40]},
            "disabled_not_said": disabled_unsaid, "busy_not_said": busy_unsaid, "chosen_not_checked": not_checked,
            "chosen_row_not_selected": not_selected, "segmented_name": seg.get("name", ""), "viewer_pane_name": pane.get("name", ""),
            "mode_group_tab_stops": group, "sample": rows[:8], "warnings": warnings()}


def segmented_room():
    """the segmented control chooses its form by its words' drawn widths. The five Looks in tracks whose
    inner width lies between the raw font-metric need and the drawn need must take the select form; in a track wide
    enough for the drawn words, every cell keeps 8 px or more each side of its word as drawn at 500."""
    from PySide6.QtCore import QMetaObject, Q_RETURN_ARG
    from PySide6.QtQuick import QQuickView
    from host import fonts
    ae = APP / "ui" / "qml" / "ae"
    widths = [282, 297, 300, 316]
    looks = '[{ text: "Light" }, { text: "Default" }, { text: "Strong" }, { text: "Heavy" }, { text: "Extreme" }]'
    segs = "\n".join(f'AeSegmented {{ y: {i * 40}; width: {w}; cells: {looks}; current: 1 }}' for i, w in enumerate(widths))
    qml = Path(EMPTY.name) / "segmented.qml"
    qml.write_text(f'''import QtQuick
import "{ae.as_uri()}"
Item {{
    id: root
    width: 400; height: 200
    {segs}
    Repeater {{ id: probes; model: ["Light", "Default", "Strong", "Heavy", "Extreme"]
        AeText {{ required property string modelData; visible: false; role: "bodyStrong"; tabular: true; text: modelData; elide: Text.ElideNone }} }}
    function report() {{
        var segsAll = [], least = 1e9
        for (var i = 0; i < root.children.length; ++i) if (root.children[i].selectForm !== undefined) segsAll.push(root.children[i])
        function walk(it) {{
            for (var k = 0; k < it.children.length; ++k) {{
                var c = it.children[k]
                if (c.role !== undefined && c.tabular !== undefined && c.visible && c.parent && c.parent.width > 0 && c.parent.width < 200) {{
                    for (var p = 0; p < probes.count; ++p) if (probes.itemAt(p).text === c.text)
                        least = Math.min(least, (c.parent.width - probes.itemAt(p).implicitWidth) / 2)
                }}
                walk(c)
            }}
        }}
        walk(segsAll[segsAll.length - 1])
        return JSON.stringify({{ selectAt: segsAll.map(function (s) {{ return s.selectForm }}), inner: segsAll.map(function (s) {{ return s.inner }}),
                                 wordsW: segsAll[0].wordsW, leastRoom: least }})
    }}
}}
''', encoding="utf-8")
    view = QQuickView()
    view.rootContext().setContextProperty("aeFontFamilies", fonts.register(APP / "ui" / "qml" / "creative" / "fonts"))
    view.setSource(QUrl.fromLocalFile(str(qml)))
    view.show()
    settle(400)
    out = json.loads(QMetaObject.invokeMethod(view.rootObject(), "report", Q_RETURN_ARG("QVariant")))
    out["warnings"] = warnings()
    return out


if __name__ == "__main__":
    mode = sys.argv[1]
    result = {"stems": lambda: stems(sys.argv[2]), "marks": marks, "components": components, "keys": keys,
              "keys-nofilter": lambda: keys(use_filter=False), "a11y": a11y, "segmented-room": segmented_room}[mode]()
    print(json.dumps(result, ensure_ascii=True))
    EMPTY.cleanup()
