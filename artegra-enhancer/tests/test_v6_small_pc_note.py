"""v6: on a computer whose memory cap is under the measured small-job peak (a 32 GB PC), a plan the planner admits may
still stop for memory, so each scale it accepts says so (warning code small_pc) until the 32 GB rows are measured
(engine_options.SMALL_PC_MEASURED and its gate). The window draws the service's sentence in the mode rows' tooltips, with
the small-card sentence. Nothing is refused for it, and the plan is 5.0.1's."""
import json
import os
import sys
from pathlib import Path
from unittest import mock

import pytest

from engine import planner, proof_gates
from service import engine_options, media, ui_facts
from service.settings import default_ram_cap_gb

ROOT = Path(__file__).resolve().parents[1]
NOTE = engine_options.SMALL_PC_NOTE
_alive = []


def codes(scales):
    return {s: [w['code'] for w in sc['warnings']] for s, sc in scales.items()}


def test_a_32_gb_pc_says_it_on_every_scale_it_accepts_and_nowhere_else():
    cap32 = default_ram_cap_gb(31.7)
    sc = media.scales_for(1200, 800, cap32)
    for s, x in sc.items():
        if x['ok']:
            assert {'code': 'small_pc', 'gpus': [], 'measured': False, 'message': NOTE} in x['warnings'], s
        else:
            assert x['warnings'] == [], s
    assert any(x['ok'] for x in sc.values())
    for ram in (47.1, 61.56, 127.37):
        assert all('small_pc' not in c for c in codes(media.scales_for(1200, 800, default_ram_cap_gb(ram))).values()), ram


def test_the_plans_are_5_0_1s_and_nothing_is_refused_for_it():
    cap32 = default_ram_cap_gb(31.7)
    for w, h in ((800, 600), (1200, 800), (1920, 1080), (960, 540)):
        for f in (2, 4, 6, 8):
            p = planner.plan(w, h, f, ram_cap_gb=cap32)
            q = planner.plan_502(w, h, f, ram_cap_gb=cap32)
            assert p.to_dict() == q.to_dict()


def test_the_rows_lift_it():
    from tests.proof_grant import grant as gate_grant
    grant = gate_grant('SMALL_PC_MEASURED')
    cap32 = default_ram_cap_gb(31.7)
    assert engine_options.small_pc_note(True, cap32) == NOTE
    assert engine_options.small_pc_note(False, cap32) is None
    with mock.patch.object(engine_options, 'SMALL_PC_MEASURED', True), mock.patch.dict(proof_gates.PASSED, grant):
        assert engine_options.small_pc_note(True, cap32) is None
    with mock.patch.object(engine_options, 'SMALL_PC_MEASURED', True):
        assert engine_options.small_pc_note(True, cap32) == NOTE          # the constant alone moves nothing
    assert engine_options.small_pc_note(True, default_ram_cap_gb(36.0)) == NOTE         # cap 33.5, under 34.1
    assert engine_options.small_pc_note(True, default_ram_cap_gb(40.0)) is None         # cap 37.5


def test_the_estimate_carries_it_for_each_mode():
    p = planner.plan(1200, 800, 2, ram_cap_gb=default_ram_cap_gb(31.7))
    assert [w['code'] for w in ui_facts.plan_warnings(p, default_ram_cap_gb(31.7))] == ['small_pc']
    assert ui_facts.plan_warnings(p, default_ram_cap_gb(61.56)) == []


@pytest.fixture(scope='module')
def logic():
    pytest.importorskip('PySide6')
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtCore import QByteArray, QUrl, Q_ARG, Q_RETURN_ARG, QMetaObject
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    app = QGuiApplication.instance() or QGuiApplication([sys.argv[0]])
    engine = QQmlEngine()
    comp = QQmlComponent(engine)
    src = 'import QtQuick\nimport "logic.js" as L\nQtObject { function call(name, args) { return L[name].apply(null, args) } }'
    comp.setData(QByteArray(src.encode()), QUrl.fromLocalFile(str(ROOT / 'ui' / 'qml' / 'screens' / 'small-pc-probe.qml')))
    obj = comp.create()
    assert obj is not None, comp.errorString()
    QQmlEngine.setObjectOwnership(obj, QQmlEngine.ObjectOwnership.CppOwnership)
    _alive.append((app, engine, comp, obj))

    def call(name, *args):
        v = QMetaObject.invokeMethod(obj, 'call', Q_RETURN_ARG('QVariant'), Q_ARG('QVariant', name),
                                     Q_ARG('QVariant', json.loads(json.dumps(list(args)))))
        return v.toVariant() if hasattr(v, 'toVariant') else v
    yield call


def test_the_window_draws_it_in_the_mode_rows_tips(logic):
    sc = media.scales_for(1200, 800, default_ram_cap_gb(31.7))
    im = {'settings': {'scale': 2}, 'scales': json.loads(json.dumps(sc))}
    assert logic('cardWarnings', [im, im]) == [NOTE]
    big = {'settings': {'scale': 2}, 'scales': json.loads(json.dumps(media.scales_for(1200, 800, default_ram_cap_gb(61.56))))}
    assert logic('cardWarnings', [big]) == []
