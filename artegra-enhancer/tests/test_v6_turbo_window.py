"""v6 Turbo in the window's rules (ui/qml/screens/logic.js; turbo:impl, 30 Nov 2026). The row is absent while the service says
Turbo is not in this build ('not_proven'); once the service offers it, the row stays when its file cannot be read, as Bolt's
does, and says why; the words for an image Turbo refuses for this computer's memory name Turbo, never Bolt; the service's
refusal of a Turbo image is read from finish.turbo_refusal. Every figure is the service's own (engine_options.turbo_info,
turbo_max_mp)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCREENS = ROOT / "ui" / "qml" / "screens"

pytest.importorskip("PySide6")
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
    src = 'import QtQuick\nimport "logic.js" as L\nQtObject { function call(name, args) { return L[name].apply(null, args) } }'
    comp.setData(QByteArray(src.encode()), QUrl.fromLocalFile(str(SCREENS / "turbo-window-probe.qml")))
    obj = comp.create()
    assert obj is not None, comp.errorString()
    QQmlEngine.setObjectOwnership(obj, QQmlEngine.ObjectOwnership.CppOwnership)
    _alive.append((app, engine, comp, obj))

    def plain(v):
        return v.toVariant() if hasattr(v, "toVariant") else v

    def call(name, *args):
        return plain(QMetaObject.invokeMethod(obj, "call", Q_RETURN_ARG("QVariant"), Q_ARG("QVariant", name),
                                              Q_ARG("QVariant", json.loads(json.dumps(list(args))))))
    yield call


def health(turbo):
    return {"engine": {"standard": {"available": True, "looks": ["Light", "Default", "Strong", "Heavy", "Extreme"],
                                    "max_factor": 8, "scales": [2, 4, 6, 8]},
                       "fast": {"available": True, "reason": None, "looks": ["Light", "Default"], "max_factor": 2, "max_mp": 9.4},
                       "turbo": turbo},
            "limits": {"max_output_mp": 150, "max_side_px": 16384}}


def service_turbo(**kw):
    """/health engine.turbo as the service sends it (engine_options.turbo_info with ui_facts' max_mp)."""
    from service import engine_options as E
    from service import build_channel
    from unittest import mock
    with mock.patch.dict(os.environ, {"CU_TURBO": "1"}), mock.patch.object(build_channel, "CHANNEL", "dev"):
        t = E.turbo_info(**kw)
        t["max_mp"] = E.turbo_max_mp()
    return t


def test_the_row_is_absent_while_turbo_is_not_in_this_build(logic):
    from service import engine_options as E
    t = dict(E.turbo_info(proven=False), max_mp=None)
    r = logic("modeRules", "turbo", health(t))
    assert (r["shown"], r["available"], r["reason"]) == (False, False, "not_proven")


def test_on_the_row_takes_the_services_figures(logic):
    r = logic("modeRules", "turbo", health(service_turbo()))
    assert (r["shown"], r["available"], r["maxScale"], r["looks"], r["maxMp"]) == (True, True, 2, ["Default"], 9.8)
    assert logic("limitsLine", "turbo", r, [2, 4, 6, 8], ["Light", "Default", "Strong", "Heavy", "Extreme"]) == \
        "2× only. Default Look."


def test_on_a_file_that_cannot_be_read_keeps_the_row_and_says_why(logic):
    r = logic("modeRules", "turbo", health(service_turbo(files_ok=False)))
    assert (r["shown"], r["available"], r["unusable"], r["reason"]) == (True, False, True, "files_missing")
    c = logic("modeRules", "turbo", health(service_turbo(files_ok=None)))
    assert (c["shown"], c["checking"], c["unusable"]) == (True, True, False)


def test_turbos_memory_words_name_turbo(logic):
    assert logic("memoryStays", "turbo") == "Too large for Turbo on this computer: runs in Redux."
    assert logic("memoryAll", "turbo") == "Too large for Turbo on this computer."
    assert logic("memoryAllShort", "turbo") == "Too large for Turbo"
    assert logic("memoryStays", "fast") == "Too large for Bolt on this computer: runs in Redux."      # Bolt's stay 5.0.1's
    assert logic("memoryAll", "fast") == "Too large for Bolt on this computer."
    img = {"settings": {"scale": 2, "mode": "standard"}, "limit": "Runs in Redux", "limitMode": "turbo", "limitReason": "memory",
           "scales": {"2": {"ok": True, "finish": {"turbo_refusal": {"reason": "memory", "message": "x"}}}}}
    st = logic("statusOf", img, None, 0, False)
    assert st["sentence"] == "Too large for Turbo on this computer: runs in Redux."


def test_the_services_turbo_refusal_is_read_for_turbo(logic):
    from service import engine_options as E
    msg = E.TURBO_REFUSALS["size"]
    im = {"settings": {"scale": 2, "mode": "standard"},
          "scales": {"2": {"ok": True, "finish": {"fast_refusal": None, "turbo_refusal": {"reason": "size", "message": msg}}}}}
    assert logic("refusalOf", im, "turbo") == {"reason": "size", "message": msg}
    assert logic("refusalOf", im, "fast") is None


def test_a_turbo_image_without_halo_reduction_says_why_in_its_record(logic):
    """A Turbo image withheld from Halo Reduction (beta) (runner.HALO_TURBO_NOTE, until Turbo's own row PT3-H passes): the
    Made with record says Not applied, with the service's note and Turbo's reason, never the memory reason."""
    from service import runner as R
    eff = {"halo_reduction": True, "mode": "turbo"}
    plan = {"engine": "classic", "halo_fix": None, "halo_withheld_gb": None}
    assert logic("haloRan", eff, plan) is False
    row = logic("haloRecordRow", eff, plan, [R.HALO_TURBO_NOTE])
    assert (row["value"], row["tip"], row["reason"]) == ("Not applied", R.HALO_TURBO_NOTE, "it has not been tested with Turbo yet")
    mem = logic("haloRecordRow", eff, {"engine": "classic", "halo_fix": None, "halo_withheld_gb": 61.4},
                [R.HALO_MEMORY_NOTE.format(gb=61.4)])
    assert mem["reason"] == "its last pass did not fit this computer's memory"           # the memory case as before
