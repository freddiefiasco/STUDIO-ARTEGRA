"""Demo-only screen captures of the real window (the real host program, offscreen, on the demo engine).

``host.app --demo --state-fixture F --capture PLAN`` loads the window as a person would get it, then, for each shot in
PLAN (JSON: ``{"out": folder, "shots": [{"name", "width", "height", "scene": {...}, "settle": s}]}``), sizes the window's
client area in logical pixels, asks the window to show the shot's scene (a dialog, a menu, a panel view, a hovered
control), waits for it to settle, and saves the picture Qt drew at the process's scale (QT_SCALE_FACTOR) as
``<out>/<name>.png``, with ``<name>.json`` beside it: the window's own report of its zones in logical pixels (the
proof for the frame gates G1, G2 and G6) and the words it drew. Refused outside ``--demo`` and ``--smoke``.

The window is driven only through two properties it declares for this (``sceneRequest`` in, ``sceneMoving`` and
``sceneReport`` out), so nothing here reaches into its parts.
"""
from __future__ import annotations

import json
import time
from pathlib import Path


def run(app, window, plan_path: Path, warnings: list) -> int:
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtQuick import QQuickWindow

    def grab():
        return window.grabWindow() if isinstance(window, QQuickWindow) else QQuickWindow.grabWindow(window)

    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    out = Path(plan["out"])
    out.mkdir(parents=True, exist_ok=True)
    failures = 0
    counter = [0]

    def settle(seconds):
        loop = QEventLoop()
        QTimer.singleShot(int(seconds * 1000), loop.quit)
        loop.exec()

    def scene(value):
        counter[0] += 1
        value = dict(value, serial=counter[0])
        window.setProperty("sceneRequest", json.dumps(value))

    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest

    # platform notes the offscreen plugin prints on every resize; they are not the window's warnings. A recording of the
    # service failing a full-detail region (X-region-failed) makes Qt print its own load message for that one address
    # (named region-not-recorded): that is the recorded failure the state shows, not a fault of the window.
    def own(messages):
        return [m for m in messages if "propagateSizeHints" not in m and "region-not-recorded" not in m]

    from PySide6.QtCore import Qt

    asked = [0]

    def target(name):
        """The middle of a named control, in logical px (the window answers through targetAsk / targetAnswer)."""
        asked[0] += 1
        window.setProperty("targetAsk", f"{name}#{asked[0]}")
        settle(0.05)
        try:
            r = json.loads(window.property("targetAnswer") or "null")
        except ValueError:
            r = None
        return r

    keys = {"Tab": Qt.Key_Tab, "Down": Qt.Key_Down, "Up": Qt.Key_Up, "Left": Qt.Key_Left, "Right": Qt.Key_Right,
            "Return": Qt.Key_Return, "Escape": Qt.Key_Escape, "Space": Qt.Key_Space, "F6": Qt.Key_F6, "Delete": Qt.Key_Delete,
            "A": Qt.Key_A, "Comma": Qt.Key_Comma, "Z": Qt.Key_Z}
    mods = {"": Qt.NoModifier, "Ctrl": Qt.ControlModifier, "Shift": Qt.ShiftModifier, "Alt": Qt.AltModifier}

    def run_input(steps, log):
        """Real input, the way a person reaches a state: a click or right-click on a named control (its middle, or the
        fraction "at" of its box), a hover, keys. Each step is logged with where it landed."""
        for step in steps or []:
            if "wait" in step:
                settle(float(step["wait"]))
                continue
            if "rest" in step:
                # the pointer moved off the control it clicked, back to the canvas's left air, so what the click
                # opened under it shows no hover tip
                QTest.mouseMove(window, QPoint(6, 140))
                settle(float(step.get("settle", 0.3)))
                log.append({"rest": True})
                continue
            if "key" in step:
                mod = Qt.NoModifier
                for m in step.get("mods", []):
                    mod |= mods[m]
                for _ in range(int(step.get("times", 1))):
                    QTest.keyClick(window, keys[step["key"]], mod)
                    settle(0.08)
                log.append({"key": step["key"], "mods": step.get("mods", []), "times": step.get("times", 1)})
                continue
            name = step.get("click") or step.get("rclick") or step.get("hover")
            r = target(name)
            if not r:
                log.append({"target": name, "found": False})
                continue
            fx, fy = step.get("at", [0.5, 0.5])
            pt = QPoint(int(round(r[0] + r[2] * fx)), int(round(r[1] + r[3] * fy)))
            QTest.mouseMove(window, pt)
            settle(0.1)
            mod = Qt.NoModifier
            for m in step.get("mods", []):
                mod |= mods[m]
            if "click" in step:
                # a Ctrl+click checks a row beside the checked ones, as a person builds a mixed selection
                QTest.mouseClick(window, Qt.LeftButton, mod, pt)
            elif "rclick" in step:
                QTest.mouseClick(window, Qt.RightButton, Qt.NoModifier, pt)
            settle(float(step.get("settle", 0.3)))
            log.append({"target": name, "found": True, "rect": r, "point": [pt.x(), pt.y()], "mods": step.get("mods", []),
                        "act": "click" if "click" in step else ("rclick" if "rclick" in step else "hover")})

    settle(float(plan.get("warmup", 1.5)))
    first = True
    for shot in plan["shots"]:
        # the first shot also owns every warning printed while the window loaded and settled (v2: a load-time fault
        # was invisible to v1's per-shot count)
        start = 0 if first else len(warnings)
        first = False
        w, h = int(shot["width"]), int(shot["height"])
        window.setMinimumWidth(1)
        window.setMinimumHeight(1)
        window.resize(w, h)
        settle(0.3)
        # the pointer rests on the canvas's left air, where nothing has a hover look (offscreen it starts at 0, 0, on File)
        QTest.mouseMove(window, QPoint(6, 140))
        scene(shot.get("scene", {}))
        settle(float(shot.get("settle", 1.0)))
        input_log = []
        run_input(shot.get("input"), input_log)
        waited = 0.0
        while waited < 4.0 and bool(window.property("sceneMoving")):
            settle(0.1)
            waited += 0.1
        settle(0.25)
        image = grab()
        if shot.get("grab") == "activity":
            # Help > Activity is its own window: the picture is that window, not the main one
            from PySide6.QtGui import QWindow
            other = window.findChild(QWindow, "activityWindow")
            if other is not None and other.isVisible():
                image = QQuickWindow.grabWindow(other) if not isinstance(other, QQuickWindow) else other.grabWindow()
        png = out / (shot["name"] + ".png")
        image.save(str(png))
        window.setProperty("sceneReportAsk", counter[0])
        settle(0.05)
        try:
            data = json.loads(window.property("sceneReport") or "{}")
        except ValueError:
            data = {}
        data.update(name=shot["name"], logical=[w, h], pixels=[image.width(), image.height()],
                    scene=shot.get("scene", {}), input=input_log, qml_warnings=own(warnings[start:]), waited_s=round(waited, 1),
                    captured=time.strftime("%Y-%m-%d %H:%M:%S"), commit=plan.get("commit", ""))
        (out / (shot["name"] + ".json")).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        if own(warnings[start:]):
            failures += 1
        scene({"reset": True})
        settle(0.3)
    return 1 if failures else 0
