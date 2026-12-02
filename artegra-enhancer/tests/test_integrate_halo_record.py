"""v6b:integrate, attempt 2: the Made with record's Halo Reduction (beta)
row and the version's "Halo" word follow the plan the image ran with, not the setting alone.

v6b:memory-port ported the clamp to the Classic engine's last pass. Where the clamp does not fit this computer's memory
the image runs without it, its job's setting still reads on (effective.halo_reduction true), and the item's notes carry
runner.HALO_MEMORY_NOTE (plan.halo_withheld_gb). A record that said "On" there would say Halo Reduction ran on an image
that ran without it. A Classic plan 5.0.2 made never ran it either (HALO_CLASSIC_NOTE)."""
from __future__ import annotations

import json

import pytest

pytest.importorskip("PySide6")

from service import runner as R  # noqa: E402
from tests.test_early_fix import js, qapp, stub_session  # noqa: F401,E402

ON = {"halo_reduction": True, "scale": 2}
OFF = {"halo_reduction": False, "scale": 2}
WITHHELD = R.HALO_MEMORY_NOTE.format(gb=61.4)
CLASSIC_RAN = {"engine": "classic", "halo_fix": "edge3f", "halo_withheld_gb": None, "ram_limited": False}
CLASSIC_HELD = {"engine": "classic", "halo_fix": None, "halo_withheld_gb": 61.4, "ram_limited": False}
LARGE = {"engine": "banded", "ram_limited": False}
CLASSIC_502 = {"engine": "classic", "ram_limited": False}       # a record 5.0.2 wrote: no halo_fix key


@pytest.mark.parametrize("eff,plan,notes,want", [
    (ON, CLASSIC_RAN, [], {"label": "Halo Reduction (beta)", "value": "On"}),
    (ON, LARGE, [], {"label": "Halo Reduction (beta)", "value": "On"}),
    (OFF, CLASSIC_RAN, [], {"label": "Halo Reduction (beta)", "value": "Off"}),
    (ON, CLASSIC_HELD, [WITHHELD], {"label": "Halo Reduction (beta)", "value": "Not applied", "tip": WITHHELD,
                                    "reason": "its last pass did not fit this computer's memory"}),
    (ON, CLASSIC_HELD, [], {"label": "Halo Reduction (beta)", "value": "Not applied",
                            "tip": "Halo Reduction (beta) was not applied to this image.",
                            "reason": "its last pass did not fit this computer's memory"}),
    (ON, CLASSIC_502, [R.HALO_CLASSIC_NOTE], {"label": "Halo Reduction (beta)", "value": "Not applied",
                                              "tip": R.HALO_CLASSIC_NOTE,
                                              "reason": "the engine that ran this image did not apply it"}),
    (ON, None, [], {"label": "Halo Reduction (beta)", "value": "On"}),       # no plan recorded: the setting, as before
    ({"scale": 2}, CLASSIC_RAN, [], None),                                  # the setting was never listed: no row
])
def test_the_records_halo_row_follows_the_plan_it_ran_with(qapp, eff, plan, notes, want):
    root = stub_session(qapp)
    got = js(root, "L.haloRecordRow(%s, %s, %s)" % (json.dumps(eff), json.dumps(plan), json.dumps(notes)))
    assert got == want


@pytest.mark.parametrize("eff,plan,want", [
    (ON, CLASSIC_RAN, True), (ON, LARGE, True), (ON, CLASSIC_HELD, False), (ON, CLASSIC_502, False),
    (OFF, CLASSIC_RAN, False), (ON, None, True), (None, CLASSIC_RAN, False),
])
def test_an_image_ran_with_halo_reduction_only_where_its_plan_ran_the_clamp(qapp, eff, plan, want):
    root = stub_session(qapp)
    assert js(root, "L.haloRan(%s, %s)" % (json.dumps(eff), json.dumps(plan))) is want


def test_the_withheld_note_head_is_the_services():
    """The window finds the note by the service's own head, as service/runner.py says it."""
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "ui" / "qml" / "screens" / "logic.js").read_text(encoding="utf-8")
    assert 'var HALO_NOTE_HEAD = "%s"' % R.HALO_MEMORY_NOTE.split(":", 1)[0] in src
    assert R.HALO_CLASSIC_NOTE.startswith("Halo Reduction (beta)") and WITHHELD.startswith("Halo Reduction (beta)")


def test_the_panel_and_the_table_use_the_plan_rule():
    """Panel.qml's record and FileTable.qml's version word read L.haloRecordRow / L.haloRan, not the setting alone."""
    from pathlib import Path
    q = Path(__file__).resolve().parents[1] / "ui" / "qml" / "screens"
    panel = (q / "Panel.qml").read_text(encoding="utf-8")
    table = (q / "FileTable.qml").read_text(encoding="utf-8")
    assert "L.haloRecordRow(" in panel and 'value: e.halo_reduction ? "On" : "Off"' not in panel
    assert table.count("L.haloRan(") >= 2 and "v.effective.halo_reduction ?" not in table


def test_the_folded_record_says_why_in_a_short_reason(qapp):
    """On a short panel the row's words go in the fold's tooltip (L.recordRowWords), with a short reason, not the note."""
    root = stub_session(qapp)
    row = js(root, "L.haloRecordRow(%s, %s, %s)" % (json.dumps(ON), json.dumps(CLASSIC_HELD), json.dumps([WITHHELD])))
    words = js(root, "L.recordRowWords(%s)" % json.dumps(row))
    assert words == "Halo Reduction (beta): Not applied (its last pass did not fit this computer's memory)."