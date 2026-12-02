"""Bolt's 'memory_all' refusal reaches the window as a refusal (v6 merge seam). 5.0.1's service says 'memory_all' when neither
Bolt nor Redux fits an image at that scale on this computer (engine_options.fast_plan_reason). The window must count it as
an image Bolt refuses, name no size figure for it, carry the service's sentence in the row's tip, and never say the image
runs in Redux (5.0.1's words: "Too large for Bolt on this computer.")."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from engine import planner
from service import engine_options, settings

ROOT = Path(__file__).resolve().parents[1]
SCREENS = ROOT / "ui" / "qml" / "screens"

pytest.importorskip("PySide6")

ALL = engine_options.FAST_REFUSALS["memory_all"]
MEM = engine_options.FAST_REFUSALS["memory"]
SIZE = engine_options.FAST_REFUSALS["size"]
_alive = []


@pytest.fixture(scope="module")
def logic():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QByteArray, QUrl, Q_ARG, Q_RETURN_ARG, QMetaObject
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    app = QGuiApplication.instance() or QGuiApplication([sys.argv[0]])
    engine = QQmlEngine()
    comp = QQmlComponent(engine)
    src = 'import QtQuick\nimport "logic.js" as L\nQtObject { function call(name, args) { return L[name].apply(null, args) }\n' \
          ' function konst(name) { return L[name] } }'
    comp.setData(QByteArray(src.encode()), QUrl.fromLocalFile(str(SCREENS / "memory-all-probe.qml")))
    obj = comp.create()
    assert obj is not None, comp.errorString()
    QQmlEngine.setObjectOwnership(obj, QQmlEngine.ObjectOwnership.CppOwnership)
    _alive.append((app, engine, comp, obj))

    def plain(v):
        return v.toVariant() if hasattr(v, "toVariant") else v

    def call(name, *args):
        return plain(QMetaObject.invokeMethod(obj, "call", Q_RETURN_ARG("QVariant"), Q_ARG("QVariant", name),
                                              Q_ARG("QVariant", json.loads(json.dumps(list(args))))))

    call.konst = lambda name: plain(QMetaObject.invokeMethod(obj, "konst", Q_RETURN_ARG("QVariant"), Q_ARG("QVariant", name)))
    yield call


def image(reason, message, scale=2, too_large=""):
    fr = {"reason": reason, "message": message} if reason else None
    im = {"settings": {"scale": scale, "mode": "standard"},
          "scales": {"2": {"ok": reason != "memory_all", "finish": {"fast_refusal": fr}}}}
    if too_large:
        im["tooLarge"] = too_large
    return im


def test_the_service_says_memory_all_on_a_32gb_pc():
    cap = settings.default_ram_cap_gb(31.7)
    p = planner.plan(3500, 2188, 2, ram_cap_gb=cap)
    assert engine_options.fast_plan_reason(p) == "memory_all"
    assert engine_options.fast_refusal({"mode": "fast", "scale": 2}, {"available": True, "max_factor": 2, "looks": []}, p) \
        == ("memory_all", ALL)


def test_memory_all_is_a_refusal_with_the_services_sentence(logic):
    allm, mem, size, ok = image("memory_all", ALL), image("memory", MEM), image("size", SIZE), image(None, "")
    assert logic("refusalOf", allm, "fast") == {"reason": "memory_all", "message": ALL}
    assert logic("refusesSize", allm, "fast") is True and logic("refusesSize", ok, "fast") is False
    assert logic("refusalOf", allm, "standard") is None
    # a refusal for memory is not about megapixels: the row's line names no figure when one is among the images
    rules = {"maxMp": 9.4}
    assert logic("staysFigure", [allm, size], "fast", rules) == 0
    assert logic("staysFigure", [size, ok], "fast", rules) == 9.4
    assert logic("refusalMessages", [allm, mem, size, ok], "fast") == [ALL, MEM]


def test_the_status_never_says_a_memory_all_image_runs_in_redux(logic):
    held = dict(image("memory_all", ALL), limit="Too large for Bolt", limitMode="fast", limitReason="memory_all")
    st = logic("statusOf", held, None)
    assert (st["status"], st["word"], st["sentence"]) == ("limit", "Too large for Bolt", "Too large for Bolt on this computer.")
    assert "Redux" not in st["word"] + st["sentence"]
    # when the window has Redux's own answer for its scale, that is said (nothing runs it at this scale here)
    tl = dict(held, tooLarge="This image is too large for this computer at 2×.")
    st = logic("statusOf", tl, None)
    assert (st["status"], st["word"], st["sentence"]) == ("tooLarge", "Too large for 2×", tl["tooLarge"])
    # the memory case keeps 5.0.1's words
    mheld = dict(image("memory", MEM), limit="Runs in Redux", limitMode="fast", limitReason="memory")
    st = logic("statusOf", mheld, None)
    assert (st["word"], st["sentence"]) == ("Runs in Redux", "Too large for Bolt on this computer: runs in Redux.")
    assert logic.konst("MEMORY_ALL") == "Too large for Bolt on this computer."
