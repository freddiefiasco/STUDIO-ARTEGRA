"""The cost band never cuts its words (P2), and one batch has one finish (P3).

Version 2's band cut "Done around 12:12 am tomorrow if started no…" and "About 2 h 41 min left on GPU…": a fixed
sentence poured into a fixed box. Here every form the window's costState() makes is drawn in the band at the panel's
width with the longest values it can hold (12 h 35 min, 1,248 images, 12:59 am tomorrow, a weekday, the 24-hour clock),
beside Pause and the batch menu where a running band has them, at 100, 125 and 150 % (QT_SCALE_FACTOR, one process
each), and no line may be cut or wider than its room. The band draws each line's shorter form when the whole one does
not fit, so the test also says which variants needed it.

The one-finish part: the close prompt, the tray's tooltip and the band read Main.qml's one batchFinish binding; the
test reads the same three strings from a real window on a running fixture and requires the same clock in each.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("PySide6")

# The band's forms, with the words Main.qml's costState() builds from logic.js (L.durationWords, L.plural,
# L.clockWords), at their longest. Each is { props } for AeCostBand as Panel.qml sets it.
HARNESS = r'''
import json, os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QUrl, QByteArray, QEventLoop, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent
from PySide6.QtQuick import QQuickView
app = QGuiApplication([])
root = sys.argv[1]
qml = """
import QtQuick
import "ui/qml/ae"
import "ui/qml/screens/logic.js" as L
Column {
    id: col
    width: 295
    // 10:40 pm on a Friday; finishes at 12:59 am tomorrow, on Wednesday (the longest weekday), and on the 24-hour clock
    readonly property var now: new Date(2026, 10, 20, 22, 40)
    readonly property var late: new Date(2026, 10, 21, 0, 59)
    readonly property var far: new Date(2026, 10, 25, 12, 59)
    function clockOf(d, h24) { return L.clockWords(d, now, h24) }
    function cap(t) { return t.charAt(0).toUpperCase() + t.slice(1) }
    readonly property string longest: cap(L.durationWords(755))
    readonly property var variants: {
        var out = []
        ;[false, true].forEach(function (h24) { [late, far].forEach(function (d) {
            var c = clockOf(d, h24)
            out.push({ name: "idle " + c, line1: longest + " for " + L.plural(1248, "image", "images"), line1Short: longest,
                       line2: "Done around " + c, line2Short: "Done " + c })
            out.push({ name: "idle Bolt and Redux " + c, line1: longest + ": " + L.grouped(1247) + " in Bolt, 1 in Redux",
                       line1Short: longest + " for " + L.plural(1248, "image", "images"), line2: "Done around " + c, line2Short: "Done " + c })
            out.push({ name: "running " + c, line1: longest + " left", line2: "Done around " + c, line2Short: "Done " + c, busy: true })
        }) })
        out.push({ name: "one card off", line1: "GPU 1 is off for this batch", line2: longest + " left on GPU 2", line2Short: longest + " left", busy: true, error: true })
        out.push({ name: "engine away", line1: Ae.say.engineWaiting, line2: Ae.engineAwayLine(1248), error: true })
        out.push({ name: "engine gave up", line1: "The engine stopped", line2: "Restart it to carry on with " + L.plural(1248, "image", "images"), error: true })
        out.push({ name: "paused", batchState: "paused", waiting: 1248, busy: true })
        out.push({ name: "pausing", batchState: "pausing", busy: true })
        out.push({ name: "stopping", batchState: "stopping", busy: true })
        out.push({ name: "estimating while running", batchState: "estimating", busy: true })
        // v6b:qa-fix-1 (HUNT1-2): the service holds the queue for its processor check: the hold, no clock
        out.push({ name: "held for the processor check", line1: L.CHECK_PREFIX, line1Short: "Waiting for a check", line2: "Time known when it ends",
                   line2Short: "Time not known yet", busy: true })
        out.push({ name: "low graphics memory at 8x", batchState: "tightMemory", tightScale: "8\\u00d7", tightLine: "8\\u00d7 may fail on GPU 2", line2Short: Ae.mayFailLine("8\\u00d7") })
        out.push({ name: "nothing ready", line1: Ae.say.noneReady, line2: Ae.say.checkReady })
        // the reason follows the list; a batch started while the engine starts waits for it
        out.push({ name: "nothing ready, one failed", line1: "No image is ready to upscale", line2: "Check the failed image to try it again", line2Short: "Check a failed image" })
        out.push({ name: "nothing ready, failed images", line1: "No image is ready to upscale", line2: "Check a failed image to try it again", line2Short: "Check a failed image" })
        out.push({ name: "every image done", line1: "Every image is done", line2: "Add images to upscale more", line2Short: "Add images" })
        out.push({ name: "engine starting", line1: longest + " for " + L.plural(1248, "image", "images"), line1Short: longest, line2: "Waits for the engine" })
        out.push({ name: "running images keep theirs", line1: Ae.say.runningLocked, line2: Ae.say.checkReady })
        // every image left to start is one the planner refuses (a 32 GB PC today), in
        // the table's own word; the planner's sentence is in the tooltip
        out.push({ name: "every image too large", line1: "No image is ready to upscale", line2: "Every image is too large for 8×", line2Short: "Too large for 8×" })
        out.push({ name: "the others too large", line1: "No image is ready to upscale", line2: "The others are too large at their scales", line2Short: "Too large" })
        out.push({ name: "the images too large", line1: "No image is ready to upscale", line2: "The images are too large at their scales", line2Short: "Too large" })
        out.push({ name: "the other image too large", line1: "No image is ready to upscale", line2: "The other image is too large for 8×", line2Short: "Too large for 8×" })
        return out
    }
    Repeater {
        model: col.variants.length
        AeCostBand {
            required property int index
            readonly property var v: col.variants[index]
            width: 295
            line1: v.line1 || ""; line2: v.line2 || ""; line1Short: v.line1Short || ""; line2Short: v.line2Short || ""
            batchState: v.batchState || ""; waiting: v.waiting || 0; tightScale: v.tightScale || "4\\u00d7"; tightLine: v.tightLine || ""
            tightAction: "Use less memory"; tightTitle: "Low graphics memory"; busy: !!v.busy; error: !!v.error
        }
    }
    function report() {
        var out = []
        for (var i = 0; i < children.length; ++i) {
            var band = children[i]
            if (!band.fullLine1 && band.fullLine1 !== "") continue
            var texts = []
            ;(function walk(it) {
                if (!it || !it.visible) return
                if (it.truncated !== undefined && typeof it.text === "string" && it.text !== "")
                    texts.push({ text: it.text, truncated: it.truncated, over: it.implicitWidth > it.width + 0.5, implicitWidth: it.implicitWidth, width: it.width })
                for (var k = 0; k < it.children.length; ++k) walk(it.children[k])
            })(band)
            out.push({ name: col.variants[i] ? col.variants[i].name : "", shown: [band.shownLine1, band.shownLine2],
                       full: [band.fullLine1, band.fullLine2], texts: texts })
        }
        return JSON.stringify(out)
    }
}
"""
view = QQuickView()
view.engine().addImportPath(root)
comp = QQmlComponent(view.engine())
comp.setData(QByteArray(qml.encode()), QUrl.fromLocalFile(os.path.join(root, "band-probe.qml")))
obj = comp.create()
assert obj is not None, comp.errorString()
view.setContent(QUrl(), comp, obj)
view.resize(300, int(obj.property("height")) + 10)
view.show()
for _ in range(10):
    loop = QEventLoop(); QTimer.singleShot(40, loop.quit); loop.exec()
from PySide6.QtCore import QMetaObject, Q_RETURN_ARG
print("BAND " + QMetaObject.invokeMethod(obj, "report", Q_RETURN_ARG("QVariant")))
'''


@pytest.mark.parametrize("scale", ["1.0", "1.25", "1.5"])
def test_every_cost_band_form_fits_at_its_longest(tmp_path, scale):
    script = tmp_path / "band_probe.py"
    script.write_text(HARNESS, encoding="utf-8")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR=scale, QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic",
               PYTHONIOENCODING="utf-8")
    if os.name == "nt":
        env["QT_QPA_FONTDIR"] = str(tmp_path)            # no system font: only the bundled Instrument Sans draws (G7 proxy)
    done = subprocess.run([sys.executable, "-B", str(script), str(ROOT)], cwd=ROOT, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=180)
    line = [x for x in done.stdout.splitlines() if x.startswith("BAND ")]
    assert line, (done.stdout + done.stderr)[-3000:]
    bands = json.loads(line[0][5:])
    assert len(bands) >= 20, bands
    cut = [(b["name"], t) for b in bands for t in b["texts"] if t["truncated"] or t["over"]]
    assert cut == [], cut
    # the full forms are drawn wherever they fit; record which needed the short one
    shortened = [(b["name"], b["shown"]) for b in bands if b["shown"] != b["full"]]
    (tmp_path / "shortened.json").write_text(json.dumps(shortened, indent=1), encoding="utf-8")
    assert all("…" not in s for b in bands for s in b["shown"] if s and not s.endswith("…")), bands


def test_one_batch_says_one_finish_in_the_band_the_close_prompt_and_the_tray(tmp_path):
    """
    The demo engine runs three images slowly; the window is closed mid-batch; the band's line, the prompt's message and
    the tray's tooltip each hold the one finish clock."""
    from tests.test_host_states import drive
    found = drive("one_finish", tmp_path, CU_FAKE_STAGE_SECONDS="20")
    clock = found["finish"]
    assert found["prompt_open"] and clock, found
    assert clock in found["band"] and clock in found["prompt"] and clock in found["tray"], found
