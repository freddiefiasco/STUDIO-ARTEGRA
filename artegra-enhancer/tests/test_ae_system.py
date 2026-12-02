"""The v6 design system (ui/qml/ae): type, glyphs, marks, contrast and a load of every component and state.

Every check that draws runs in its own offscreen process with an empty font folder (tests/ae_probe.py and
tools/ae_boards.py), so only the bundled fonts can draw, no window opens and nothing touches the GPU.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1]
AE = APP / "ui" / "qml" / "ae"
PROBE = APP / "tests" / "ae_probe.py"
BOARDS = APP / "tools" / "ae_boards.py"
FONTS = APP / "ui" / "qml" / "creative" / "fonts"

pytest.importorskip("PySide6")


def run(args, scale=None, timeout=240):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8")
    if scale:
        env["QT_SCALE_FACTOR"] = str(scale)
    done = subprocess.run([sys.executable, *args], cwd=APP, env=env, capture_output=True, text=True, timeout=timeout)
    assert done.returncode == 0, done.stderr[-3000:]
    return done


def probe(*args, scale=None):
    out = run([str(PROBE), *args], scale=scale).stdout.strip().splitlines()[-1]
    return json.loads(out)


def test_semibold_is_bundled_and_pinned():
    pins = json.loads((APP / "asset-hashes.json").read_text())
    assert pins["ui/qml/creative/fonts/InstrumentSans-SemiBold.ttf"] == "cb2231708f82dfef7c92c9749cd76e456033b710c677841b01e3e200348394f2"
    assert (FONTS / "OFL-InstrumentSans.txt").exists()


def test_stem_widths_from_an_empty_font_folder_and_a_unicode_path(tmp_path):
    # weight must draw its own file: SemiBold at least 1.45 times Regular's stem, Medium at least 1.2 times.
    unicode_dir = tmp_path / "Bäckerei Ürsprung 文字"
    unicode_dir.mkdir()
    for name in ("InstrumentSans-Regular.ttf", "InstrumentSans-Medium.ttf", "InstrumentSans-SemiBold.ttf"):
        shutil.copyfile(FONTS / name, unicode_dir / name)
    result = probe("stems", str(unicode_dir))
    assert result["warnings"] == []
    assert set(result["families_visible"]) <= {"Instrument Sans", "Instrument Sans Medium", "Instrument Sans SemiBold"}
    large = result["large"]
    assert large["600"]["stem"] >= 1.45 * large["400"]["stem"], large
    assert large["500"]["stem"] >= 1.2 * large["400"]["stem"], large
    roles = result["roles"]
    # names (13/500) against labels (13/400); titles (15/600) against labels
    assert roles["bodyStrong"] >= 1.2 * roles["body"], roles
    assert roles["title"] >= 1.45 * roles["body"], roles


@pytest.mark.parametrize("scale", [1.0, 1.25, 1.5])
def test_glyphs_are_whole_device_pixels_and_symmetric_ones_mirror(tmp_path, scale):
    run([str(BOARDS), str(tmp_path), "--scale", str(scale), "--boards", "icons"], timeout=300)
    pct = int(round(scale * 100))
    report = json.loads((tmp_path / f"measure-icons-{pct}.json").read_text(encoding="utf-8"))
    glyphs = report["glyphs"]
    assert len(glyphs) >= 36 * 5
    bad = [g for g in glyphs if not g["pass"]]
    assert bad == [], bad[:5]
    assert any(g["glyph"] == "warning" and g["mirror_diff_px"] == 0 for g in glyphs)
    # forms that can fail: each chevron equals its rotated twin, so none fills into a wedge at any scale;
    # undo mirrors redo; the three dots of more are equal in size and spacing
    twins = report["twins"]
    assert {t["pair"] for t in twins} >= {"chevronDown = transpose(chevronRight)", "chevronUp = transpose(chevronLeft)",
                                          "chevronLeft = mirror(chevronRight)", "more: three equal dots, equal gaps"}
    assert [t for t in twins if not t["pass"]] == []


@pytest.mark.parametrize("scale", [1.0, 1.25, 1.5])
def test_redux_and_bolt_marks_match_the_beta_pixel_for_pixel(scale):
    result = probe("marks", scale=scale)
    assert result["warnings"] == []
    for cell in result["cells"]:
        assert cell["ink_px"] > 0, cell
        assert cell["diff_px"] == 0, cell


def test_colour_sheet_contrast_measured_from_the_render(tmp_path):
    run([str(BOARDS), str(tmp_path), "--scale", "1.0", "--boards", "colour"], timeout=300)
    report = json.loads((tmp_path / "measure-colour-100.json").read_text(encoding="utf-8"))
    samples = report["samples"]
    assert len(samples) >= 30
    failing = [s for s in samples if not s["pass"]]
    assert failing == [], failing
    assert report["never_draw"] == []
    assert report["hue"]["outside_allowed"] == 0


def test_every_component_and_state_loads_without_a_warning():
    result = probe("components")
    assert result["loaded"]
    assert result["types"] >= 30
    assert result["warnings"] == []


def test_every_board_loads_without_a_warning():
    done = run([str(BOARDS), "unused", "--smoke"], timeout=400)
    assert "warnings" in done.stdout
    assert all(line.endswith("0 warnings") for line in done.stdout.strip().splitlines())


def test_tokens_meet_the_contrast_table():
    text = (AE / "Ae.qml").read_text(encoding="utf-8")
    designed = dict(re.findall(r'(\w+): "(#[0-9A-F]{6})"', text.split("readonly property var designed")[1].split("})")[0]))

    def lum(h):
        def ch(v):
            v /= 255
            return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
        return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)

    def ratio(a, b):
        la, lb = lum(designed[a]), lum(designed[b])
        return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)

    for ground in ("canvas", "panel", "band", "float", "raised"):
        assert ratio("text1", ground) >= 4.5 and ratio("text2", ground) >= 4.5 and ratio("danger", ground) >= 4.5
    for ground in ("canvas", "panel", "band", "float"):
        assert ratio("text3", ground) >= 4.5
        assert ratio("trackRest", ground) >= 3
    assert ratio("controlEdge", "panel") >= 3 and ratio("chosenEdge", "canvas") >= 3
    assert ratio("trackRaised", "raised") >= 3 and ratio("accent", "trackRaised") >= 3 and ratio("accent", "trackRest") >= 3
    assert ratio("text3", "raised") < 4.5      # the never-draw pair: true by value, so components must step up
    assert designed["trackRaised"] == "#868686"  # brief W1
    # v5: every press is a step past its hover, 1.1:1 or more; a danger press goes darker and keeps 4.5:1
    assert ratio("bandHover", "bandPressed") >= 1.1 and ratio("raisedHover", "raisedPressed") >= 1.1
    assert ratio("bandHover", "dangerPressed") >= 1.1 and ratio("danger", "dangerPressed") >= 4.5
    assert ratio("danger", "bandPressed") < 4.5   # so danger is never put on it (Ae.dangerBody)


def test_ae_sources_keep_the_standing_rules():
    sources = {p.name: p.read_text(encoding="utf-8") for p in AE.glob("*.qml")}
    joined = "\n".join(sources.values())
    for banned in ("#4098FE", "font.underline", "·", "Turbo mode", "Text.StyledText", "italic: true", "Gradient", "MultiEffect"):
        assert banned.lower() not in joined.lower(), banned
    # radii only 0, 2, 3, 4, 8 and fully round: every literal radius is one of these or a half-size expression
    for name, src in sources.items():
        for value in re.findall(r"\bradius:\s*([0-9.]+)\b", src):
            assert float(value) in (0, 2, 3, 4, 5, 6, 7, 8, 9, 12), (name, value)
    # strings people read: no capitals-only words of three letters or more (keys like "F11" excepted)
    for name, src in sources.items():
        code = "\n".join(line.split("//")[0] for line in src.splitlines())
        for literal in re.findall(r'"([^"\\\n]{3,})"', code):
            if literal.startswith("#"):
                continue
            for word in re.findall(r"\b[A-Z]{3,}\b", literal):
                assert word in ("NE1", "OFL", "SIL", "GPU", "TIFF", "JPEG", "PNG", "BMP", "PDF", "WCAG", "CUDA", "W3", "W8", "W9"), (name, literal)


def test_reduce_motion_reads_windows_and_takes_injection_only_when_allowed():
    sys.path.insert(0, str(APP))
    from host import platform_settings
    assert platform_settings.reduce_motion(allow_injection=True, environ={"AE_REDUCE_MOTION": "1"}) is True
    assert platform_settings.reduce_motion(allow_injection=True, environ={"AE_REDUCE_MOTION": "0"}) is False
    animation = platform_settings.client_area_animation()
    expected = animation is False
    assert platform_settings.reduce_motion(allow_injection=False, environ={"AE_REDUCE_MOTION": "1" if not expected else "0"}) is expected
    if os.name == "nt":
        assert animation in (True, False)


@pytest.mark.parametrize("mode", ["keys", "keys-nofilter"])
def test_keyboard_focus_ring_dialog_trap_and_esc_order_with_real_keys(mode):
    # real key presses (QTest) on an active offscreen window, with the host's key filter and
    # without it (the library's own Tab handling, for QML-only harnesses). A dialog declared open but hidden is in the
    # scene and must not take Tab.
    result = probe(mode)
    assert result["active"] and result["filter"] == (mode == "keys")
    assert result["start"]["inDialog"] is False
    assert result["warnings"] == []
    walk = result["tab_walk"]
    assert [s["owner"] for s in walk] == ["b1", "b2", "b3", "c1", "s1", "sw1", "f1"], walk
    # the ring shows at every Tab stop. Without the host's filter the first Tab, pressed while the window root (not a
    # control) has focus, is seen by no control, so the ring starts at the second stop: the app always installs the filter.
    shown = walk if mode == "keys" else walk[1:]
    assert all(s["kb"] and s["mode"] for s in shown), walk
    assert result["pointer"]["owner"] == "b2" and not result["pointer"]["kb"]   # a pointer press hides it
    assert result["after_pointer_tab"]["kb"]
    d = result["dialog"]
    assert d["on_open"]["owner"] == "dialogAction0" and d["on_open"]["inDialog"]    # the safe choice has focus
    assert all(s["inDialog"] for s in d["tabs"] + d["backtabs"]), d               # Tab and Shift+Tab wrap inside
    assert {s["owner"] for s in d["tabs"]} == {"dialogAction0", "dialogAction1", "dlgSave", "dlgCheck"}
    assert not d["esc_after_cycle"]["dialogOpen"] and d["esc_after_cycle"]["owner"] == "b1"   # Esc still closes; focus returns
    assert d["tip_focus"]["tip"] == "dlgSave"
    assert d["esc_1"]["dialogOpen"] and d["esc_1"]["tip"] == ""                  # the first Esc closes only the tooltip
    assert not d["esc_2"]["dialogOpen"] and d["esc_2"]["owner"] == "b1"          # the second closes the dialog
    r = result["reopen"]
    assert r["on_open"]["owner"] == "dialogAction1" and r["on_open"]["inDialog"]  # open = true focuses the default action
    assert all(s["inDialog"] for s in r["tabs"])
    assert not r["esc"]["againOpen"] and r["esc"]["owner"] == "b2"


def test_accessible_names_and_states():
    # a disabled control stays focusable (D7), so its name says it is unavailable; every focusable node is named.
    # checked; a chosen table row is selected), a segmented control's name says its value, the viewer pane is named,
    # and of two mode rows only the chosen one is a Tab stop.
    result = probe("a11y")
    assert result["warnings"] == []
    assert result["focusable"] >= 60
    assert result["unnamed_focusable"] == []
    assert result["disabled_not_said"] == []
    assert result["busy_not_said"] == []
    assert result["chosen_not_checked"] == []
    assert result["chosen_row_not_selected"] == []
    assert result["segmented_name"] == "Scale, 2\u00d7"
    assert result["viewer_pane_name"].startswith("Redux 2\u00d7, Default")
    assert result["mode_group_tab_stops"] == {"redux": True, "bolt": False}
    # version 6: Mixed is said in each control's name; the composites are walked to their Tab stops, each named
    assert result["mixed_names"] == {"segmented": "Scale, Mixed", "segmentedSelect": "Look, Mixed", "slider": "Creativity, Mixed",
                                     "select": "Format, Mixed"}, result["mixed_names"]
    assert {"AeStatusRow", "AeTable", "AeHeader"} <= set(result["composites"]["walked"])
    assert result["composites"]["tab_stops_inside"] >= 10


UNIT_SPLIT = re.compile(r"\d (px|MP|ppi|GB|MB|KB|GiB|min|ms|bit|h|s)(?![A-Za-z])|\d %|\d ×|× \d")


@pytest.mark.parametrize("board,scale", [(b, 1.0) for b in ("buttons", "choices", "fields", "floats", "panel", "table", "status", "setup",
                                                            "header-beta", "stress", "deck", "colour", "detail", "contrast-theme",
                                                            "contrast-theme-light", "type", "montage-panel")]
                         + [("deck", 1.25), ("deck", 1.5), ("stress", 1.25), ("status", 1.25), ("table", 1.25), ("table", 1.5), ("buttons", 1.25),
                            ("panel", 1.25), ("choices", 1.25), ("contrast-theme", 1.25)])
def test_every_board_passes_every_check_from_its_picture(tmp_path, board, scale):
    # P7, P10): a text that is cut fails unless its whole text is
    # elsewhere, and a danger or must-show text fails when cut even then; a word or a control past ANY control or board
    # cell that holds it fails; two texts that overlap, or a float over words drawn before it, fail; a busy or error
    # state that does not draw its words (or an error with no danger mark) fails; every cue that is not a word (focus
    # ring, NE1, hover edge, progress parts, a checked box) is measured at 3:1 against its surround; a board label that
    # is cut or outside its plate fails; and no string drawn splits a figure from its unit.
    pct = int(round(scale * 100))
    run([str(BOARDS), str(tmp_path), "--scale", str(scale), "--boards", board], timeout=600)
    report = json.loads((tmp_path / f"measure-{board}-{pct}.json").read_text(encoding="utf-8"))
    census = report["census"]
    # the census is never empty (the montage board holds one panel, 19 words)
    assert len([c for c in census if c["kind"] == "text"]) >= (15 if board == "montage-panel" else 20)
    assert report["census_failing"] == [], report["census_failing"][:6]
    assert report["overlaps"] == [], report["overlaps"][:6]
    assert report["containment"] == [], report["containment"][:6]
    assert report["states_failing"] == [], report["states_failing"][:6]
    assert report["parts_failing"] == [], report["parts_failing"][:6]
    assert report["labels_cut"] == [], report["labels_cut"][:6]
    # status row's last resort and one line, a bare "Try again", a thumbnail error under Ready); one sentence, one glyph
    # and one tone, and never the check on a count of failures; every paper size against its pixels; right-aligned
    # headings against their values; hover against pressed and chosen against focused at 1.1:1; and (in containment)
    # every word, control or Tab stop cut by a clipping parent
    assert report["rules"] == [], report["rules"][:6]
    assert report["said_failing"] == [], report["said_failing"][:6]
    assert report["paper_failing"] == [], report["paper_failing"][:6]
    assert report["columns_failing"] == [], report["columns_failing"][:6]
    assert report["steps_failing"] == [], report["steps_failing"][:6]
    # version 6: no part (focus ring, NE1, progress fill, track or tick) drawn over words or a
    # picture it is not made for, and every word measured against its declared ink (the census fails ink not its own)
    assert report["parts_over"] == [], report["parts_over"][:6]
    # version 7: every word a caption quotes is drawn on its board;
    # every focus ring's sides (and an open ring's bar) are one stroke; nothing was mid-fade or pending at the capture
    assert report["caption_quotes_failing"] == [], report["caption_quotes_failing"][:6]
    assert report["rings_failing"] == [], report["rings_failing"][:6]
    assert report["unsettled_at_capture"] == [], report["unsettled_at_capture"][:6]
    # version 6: mode and Look names keep their capitals wherever labels are joined
    names_lowered = [x["text"] for x in report["strings"] if re.search(r"\b(redux|bolt|turbo)\b|, (light|default|strong|heavy|extreme)\b", x["text"])]
    assert names_lowered == [], names_lowered[:6]
    assert not [c for c in census if c.get("clippedByParent")], [c for c in census if c.get("clippedByParent")][:6]
    assert report["checks_failing"] == 0
    if board == "buttons":
        assert len(report["steps"]) >= 12          # every button kind's hover against its press
    if board == "deck":
        # the status row at the narrowest width of each form, with counts up to five digits
        drawn = {x["text"].replace("\u00a0", " ") for x in report["strings"]}
        assert {"2 of 1,248 done", "1,248 of 12,480 done"} <= drawn
        assert len(report["paper"]) >= 1
    if board == "status":
        assert any(x["part"].startswith("region outline") for x in report["parts"])     # the Preview chip's region (P3)
        assert report["steps"] and all(x["pass"] for x in report["steps"])
    if board == "table":
        # checkbox); the word tells Ready from Queued, and the ring is drawn nowhere
        assert any(c["kind"] == "glyph" and c["text"] == "clock" for c in census)
        assert not any(c["kind"] == "glyph" and c["text"] == "ready" for c in census)
        # version 6: every form drawn at its narrowest, a running row with keyboard focus in each
        cells = {c["where"] for c in census}
        for form in ("The full set at its narrowest", "The compact set at its narrowest", "The two-line list at its widest",
                     "The two-line list at its narrowest"):
            assert any(form in w for w in cells), form
        assert any(p["part"].startswith("inset focus ring, top (open at the foot)") for p in report["parts"])
        # version 7: every status cell draws its measure, joined by a word space, in a cell with a
        drawn = [c for c in census if c["kind"] == "text" and "Status cell, every status" in (c["where"] or "")]
        texts = {c["text"].replace("\u00a0", " ") for c in drawn}
        assert {"GPU 1,", "adding detail 64 %", "Stopped", "at detail 64 %", "Will resume", "at detail 31 %", "Queued,", "3rd",
                "Starting", "Saving", "48 MB", "Can't use", "Too large for 4×", "Waiting for memory"} <= texts, sorted(texts)
        nowidth = [c for c in drawn if "no width set" in c["where"]]
        assert [c["text"].replace("\u00a0", " ") for c in nowidth] == ["GPU 1,", "adding detail 64 %"], nowidth
        assert len(rings := report["rings"]) >= 10 and all(r["pass"] for r in rings)
    if board == "stress":
        # labels joined into one value keep sentence case, read as one line whatever lines they are set on
        drawn = {x["text"].replace("\u00a0", " ").replace("\n", " ") for x in report["strings"]}
        assert any(t.startswith("People, furniture and objects, vehicles, windows and glass") for t in drawn), sorted(drawn)[:8]
        # version 6: the names keep their capitals; only the engine's areas are lower-cased
        assert any(t.startswith("Result, Redux 4×, Default, protecting people, furniture and objects") for t in drawn), sorted(drawn)[:8]
    split = [x["text"] for x in report["strings"] if x.get("role") != "tooltip" and UNIT_SPLIT.search(x["text"])]
    assert split == [], split[:6]
    if board.startswith("contrast-theme"):
        # the highlight bodies are present and measured: chosen and selected rows, the highlighted menu item; chosen
        # against hovered is sampled at 3:1
        assert any(c["ground"] == ("#D6B4FD" if board == "contrast-theme" else "#903909") and c["kind"] == "text" for c in census)
        hover = [x for x in report["samples"] if "hovered" in x["name"]]
        assert len(hover) >= 3 and all(x["pass"] for x in hover), hover
        assert {x["part"] for x in report["parts"]} >= {"progress fill", "pass tick", "NE1 bar", "checked box", "hover edge (contrast theme)"}


def test_the_census_fails_a_bar_through_words_and_over_a_thumbnail():
    # v6: the red run, kept. The census must fail a progress bar drawn through a row's words
    # (read against the words' declared ink, not the brightest pixel in their box) and over a thumbnail, a 1 device px
    # tick over a picture too, and must pass a ring with its halo, which is made to sit on a picture.
    import importlib.util
    import numpy as np
    spec = importlib.util.spec_from_file_location("ae_boards_census", APP / "tools" / "ae_boards.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    img = np.full((60, 200, 3), 0x20, np.uint8)
    img[24:36:3, 40:140] = 0xB3                       # the words' strokes, text2 on the panel
    clean = img.copy()
    img[33:35, 0:200] = 0xF2                          # the bar through them
    word = {"kind": "text", "where": "staged", "text": "Redux 4×, Strong", "declared": "#B3B3B3", "exempt": False, "truncated": False,
            "mustShow": False, "fullTextElsewhere": False, "danger": False, "overflow": False, "outside": False, "outsideOf": "",
            "clippedByParent": False, "roomW": 100, "laidW": 100, "x": 40, "y": 20, "w": 100, "h": 18}
    crossed = mod.census_measure(img, [word], 1.0)[0]
    assert any("ink not its own" in p for p in crossed["problems"]), crossed
    assert crossed["measured"] < 8, crossed           # read at its own ink (7.7:1), never the bar's 14:1
    assert mod.census_measure(clean, [word], 1.0)[0]["pass"]
    assert not mod.census_measure(clean, [dict(word, roomW=0, laidW=0)], 1.0)[0]["pass"]      # no room: not drawn
    parts = [{"where": "staged", "name": "progress fill", "x": 0, "y": 33, "w": 200, "h": 2, "edge": False, "bw": 0, "overPicture": False},
             {"where": "staged", "name": "pass tick", "x": 10, "y": 31, "w": 1, "h": 6, "edge": False, "bw": 0, "overPicture": False}]
    boxes = [{"id": 1, "text": "Redux 4×, Strong", "where": "staged", "x": 40, "y": 20, "w": 100, "h": 18}]
    pictures = [{"where": "staged", "what": "picture", "x": 4, "y": 4, "w": 32, "h": 32}]
    found = {(o["part"], o["check"]) for o in mod.part_over_checks(parts, boxes, pictures, 1.0)}
    assert {("progress fill", "a part drawn over words"), ("progress fill", "a part drawn over a picture"),
            ("pass tick", "a part drawn over a picture")} <= found, found
    halo = [{"where": "staged", "name": "focus ring", "x": 6, "y": 6, "w": 28, "h": 28, "edge": True, "bw": 2, "overPicture": True}]
    assert mod.part_over_checks(halo, boxes, pictures, 1.0) == []
    assert mod.part_over_checks([dict(halo[0], overPicture=False)], boxes, pictures, 1.0)


def test_the_v7_census_fails_what_v6_passed():
    # below full opacity (a tooltip caught mid-fade) fails, unless its part fades on purpose; a word ending in a comma
    # with nothing after it fails, and passes when its measure follows; a caption quote drawn nowhere fails; a ring
    # whose sides differ fails, and so does an open ring whose bar is lighter than its sides
    import numpy as np
    sys.path.insert(0, str(APP / "tools"))
    import ae_boards
    img = np.full((80, 240, 3), 0x20, np.uint8)
    img[24:36:3, 40:140] = 0xED
    word = {"kind": "text", "where": "staged", "text": "Draft. Saved in Drafts.", "declared": "#EDEDED", "exempt": False, "truncated": False,
            "mustShow": False, "fullTextElsewhere": False, "danger": False, "overflow": False, "outside": False, "outsideOf": "",
            "clippedByParent": False, "roomW": 100, "laidW": 100, "x": 40, "y": 20, "w": 100, "h": 18, "owner": 1, "order": 1}
    assert ae_boards.census_measure(img, [word], 1.0)[0]["pass"]
    faded = ae_boards.census_measure(img, [dict(word, opacity=0.08)], 1.0)[0]
    assert not faded["pass"] and any("opacity" in p for p in faded["problems"]), faded
    assert ae_boards.census_measure(img, [dict(word, opacity=0.6, fadeOk=True)], 1.0)[0]["pass"]
    gpu = dict(word, text="GPU\u00a01,", w=40)
    alone = ae_boards.census_measure(img, [gpu], 1.0)[0]
    assert any("comma" in p for p in alone["problems"]), alone
    measure = dict(word, text="adding detail 64\u00a0%", x=83.3, w=57, order=2)
    assert all(r["pass"] for r in ae_boards.census_measure(img, [gpu, measure], 1.0)), "a comma with its measure after it passes"
    quotes = ae_boards.caption_quote_checks([{"where": "staged", "text": 'joined: "GPU 1, detail 64 %", and "Stopped at detail 64 %"'}],
                                            [gpu, dict(measure, text="detail 64\u00a0%")], [])
    assert [q["pass"] for q in quotes] == [True, False], quotes
    twice = [dict(word, text="Mixed", owner=7, order=1), dict(word, text="Mixed", owner=7, order=2, y=40)]
    assert all(any("twice" in p for p in r["problems"]) for r in ae_boards.census_measure(img, twice, 1.0)), "Mixed said twice in one control"
    ring = np.full((60, 120, 3), 0x20, np.uint8)
    ring[10:13, 10:110] = 0xF2                        # top: 3 px
    ring[47:51, 10:110] = 0xF2                        # bottom: 4 px (v6's 125 % ring)
    ring[10:51, 10:13] = 0xF2
    ring[10:51, 107:110] = 0xF2
    part = {"where": "staged", "name": "focus ring", "edge": True, "x": 10 / 1.25, "y": 10 / 1.25, "w": 100 / 1.25, "h": 41 / 1.25,
            "colour": "#F2F2F2", "bw": 3 / 1.25, "radius": 0}
    out = ae_boards.ring_side_checks(ring, [part], 1.25)
    assert out and not out[0]["pass"] and out[0]["sides_px"]["bottom"] == 4, out
    ring[47:51, 10:110] = 0x20
    ring[47:50, 10:110] = 0xF2
    assert ae_boards.ring_side_checks(ring, [part], 1.25)[0]["pass"]


@pytest.mark.parametrize("board,scales", [("status", (1.0, 1.25)), ("table", (1.0, 1.5))])
def test_census_counts_agree_across_scales(tmp_path, board, scales):
    # a board holds the same words and glyphs at every scale. v6's table at 150 % counted
    # 490 words against 495 and its status board at 125 % 138 against 141, because tooltips caught mid-fade were left
    # out; now the renderer waits for them and the counts must be equal, overlay (tooltip) entries included
    counts = []
    for scale in scales:
        run([str(BOARDS), str(tmp_path), "--scale", str(scale), "--boards", board], timeout=600)
        report = json.loads((tmp_path / f"measure-{board}-{int(round(scale * 100))}.json").read_text(encoding="utf-8"))
        assert report["unsettled_at_capture"] == []
        counts.append(report["census_counts"])
    assert counts[0] == counts[1], counts


def test_table_rows_say_their_name_check_status_and_busy():
    # the probe walks the table and asserts each row's own accessible name: a running, chosen, checked row
    # in the full set says its name, checked, its whole status and busy, and is selected; a failed row in the list
    # says its cause after "Failed"
    out = probe("a11y")
    full = out["row_names"]["AeTable"]
    running = [r for r in full if r["name"].startswith("Sample05_Exterior-Dusk.jpg")]
    assert running and running[0]["name"] == "Sample05_Exterior-Dusk.jpg, checked, GPU 1, detail 64 %, busy", running
    assert running[0]["selected"] and running[0]["checked"], running
    ready = [r for r in full if r["name"].startswith("Sample05_Exterior-Day.jpg")]
    assert ready and ready[0]["name"] == "Sample05_Exterior-Day.jpg, Ready", ready
    listed = out["row_names"]["AeTable|list"]
    failed = [r for r in listed if r["name"].startswith("Sample05_Exterior-Dusk.jpg")]
    assert failed and failed[0]["name"] == "Sample05_Exterior-Dusk.jpg, Failed, Drive full", failed


def test_the_segmented_control_measures_its_words_as_drawn():
    # at an inner width between the words' raw font-metric need (about 265 px for the five Looks) and
    # their drawn need (about 288 px) the control must take its select form; v6 kept the cells there and cut the words'
    # padding. At 13/500 the five Looks need about 290 px drawn, so a 300 px track (288 inside) still takes the select
    # form and a 316 px one (304 inside) takes the cells, each word with 8 px or more each side.
    out = probe("segmented-room")
    assert out["selectAt"] == [True, True, True, False], out
    assert out["leastRoom"] >= 8, out
    # no component measures words with raw font metrics: every advanceWidth is scaled to the drawn width (D15)
    for name in AE.glob("*.qml"):
        for line in name.read_text(encoding="utf-8").splitlines():
            if "advanceWidth(" in line and not re.search(r"[Ss]cale|implicitWidth /", line):
                raise AssertionError((name.name, line.strip()))


def test_one_sentence_one_glyph_and_tone_across_boards(tmp_path):
    # v5 (P11): a sentence said on more than one board (the deck, the status row, the
    # panel's mode rows, the choices board's message lines, Activity) is drawn with one glyph and one tone everywhere
    run([str(BOARDS), str(tmp_path), "--scale", "1.0", "--boards", "deck,status,panel,choices,setup,table"], timeout=900)
    said = []
    for f in tmp_path.glob("measure-*-100.json"):
        report = json.loads(f.read_text(encoding="utf-8"))
        for s in report["said"]:
            said += [{"text": s["text"], "glyph": g, "tone": t, "where": f.name} for g in s["glyphs"] for t in s["tones"]]
    sys.path.insert(0, str(APP / "tools"))
    import ae_boards
    merged = ae_boards.said_checks(said)
    assert len(merged) >= 20
    assert [m for m in merged if not m["pass"]] == []


def test_a_floats_shadow_over_words_not_its_own_fails():
    # a tooltip's shadow that dims the next item's words is staged wrong; the overlap check now reads the shadow's
    sys.path.insert(0, str(APP / "tools"))
    import ae_boards
    float_ = {"id": 1, "order": 10, "where": "Tooltip", "x": 100, "y": 100, "w": 120, "h": 28,
              "sx": 84, "sy": 96, "sw": 152, "sh": 60}
    under = {"id": 5, "text": "Ctrl+O", "where": "menu item", "float": 0, "x": 150, "y": 140, "w": 40, "h": 16}
    clear = {"id": 6, "text": "Add images…", "where": "menu item", "float": 0, "x": 150, "y": 170, "w": 60, "h": 16}
    own = {"id": 11, "text": "Split", "where": "Tooltip", "float": 1, "x": 108, "y": 106, "w": 30, "h": 16}
    out = ae_boards.overlap_checks([under, clear, own], [float_], 1.0)
    assert [o["b"] for o in out] == ["Ctrl+O"] and out[0]["check"].startswith("a float's shadow")


def test_mode_rows_keep_uxd_pitch_and_the_briefs_words():
    # every board), and the brief's job lines
    ae = (AE / "Ae.qml").read_text(encoding="utf-8")
    assert "readonly property int hModeRow: 64" in ae
    row = (AE / "AeModeRow.qml").read_text(encoding="utf-8")
    assert "lineShort" in row and "a mode row's line on two lines" in row


def test_paper_line_matches_the_pixels():
    sys.path.insert(0, str(APP / "tools"))
    import ae_boards
    assert ae_boards.paper_line(15360, 9600) == (147, "A0", 328)
    assert ae_boards.paper_line(7680, 4800) == (37, "A1", 232)
    text = (AE / "Ae.qml").read_text(encoding="utf-8")
    assert "function paperLine(w, h)" in text and '["A0", 1189]' in text


def test_figures_keep_their_units():
    # Ae.nb joins a figure to its unit with a no-break space (the bundled face maps U+00A0)
    text = (AE / "Ae.qml").read_text(encoding="utf-8")
    assert "function nb(s)" in text and "\\u00A0" in text
    from PIL import ImageFont
    face = ImageFont.truetype(str(FONTS / "InstrumentSans-Regular.ttf"), 13)
    assert face.getlength("\u00a0") == face.getlength(" ")


def test_one_wording_for_one_condition_and_no_machine_shapes():
    # in what people read, no zero-padded minutes.
    texts = "\n".join(p.read_text(encoding="utf-8") for p in list(AE.glob("*.qml")) + list((APP / "tools" / "ae_boards").glob("*.qml")))
    for variant in ("No ready images checked", "No ready images are checked", "Nothing checked is ready", "No images are ready",
                    "Upscale 0 ", "current pipeline", "Chose Original settings", " 05 min",
                    # v4: one wording for the preview fallback, no colon explanations, a file named
                    "100 % view could not load", "Full detail did not load.\"", "can't be used: ", "Failed: ", "saved as _cu2x", "Saved as _cu2x",
                    "The preview could not be loaded", "For proofs",
                    # v5 (P1, P9): a recovery's short label keeps its cause; no placeholders on a
                    # board; no file name the service never writes; one GPU notation; no colon explanation
                    'shortText: "Try again"', "[estimate]", "[the consequence", "[limits from", "_redux.png", "GPU 1+2",
                    "stroke stays one device-pixel", "The download stopped: ",
                    # v5: the brief's job lines; labels joined mid-sentence keep sentence case
                    "For finals.", "For drafts.", "For large batches.", "Protect on, \" + b.protectList",
                    # v6: the app's own dialog is Preferences; one engine-away wording;
                    # no ruled-out Turbo size limit; no stale captions
                    "Repair installation in Settings", "8 images carry on", "Ready has no glyph",
                    "1 of 12 is over 9 MP",
                    # what Ready means, never "Check" as verify; Resume is a button
                    # that says its word; the band's lines take no closing full stop
                    "Check images that are ready", "Resume to carry on", "Little graphics memory is free"):
        assert variant not in texts, variant
    # v6: no paper size typed by hand on a board or in a component; every "A1 at 232 ppi" comes from
    # Ae.paperLine, so the census can recompute it from its pixels
    for name in list(AE.glob("*.qml")) + list((APP / "tools" / "ae_boards").glob("*.qml")):
        for literal in re.findall(r'"([^"\n]*)"', name.read_text(encoding="utf-8")):
            assert not re.search(r"\bA\d at \d+\s*ppi", literal), (name.name, literal)
    # v6: "Settings" in what people read names only Windows' own
    for name in AE.glob("*.qml"):
        for literal in re.findall(r'"([^"\n]*)"', name.read_text(encoding="utf-8")):
            assert not re.search(r"(?<!Windows )\bSettings\b", literal), (name.name, literal)
    # the strings the components own (board captions are presentation, not the app's words)
    for name in AE.glob("*.qml"):
        code ="\n".join(line.split("//")[0] for line in name.read_text(encoding="utf-8").splitlines())
        for literal in re.findall(r'(?:text|reason|errorText|line1|line2|detail|sentence|sentenceOff|busyText|disabledReason|disabledLine|jobLine|statusText): *"([^"]+)"', code):
            assert "; " not in literal, (name.name, literal)


WINDOW_QML = [AE, APP / "ui" / "qml" / "screens", APP / "ui" / "qml" / "Main.qml"]


def qml_files(roots):
    out = []
    for r in roots:
        out += sorted(r.glob("*.qml")) if r.is_dir() else [r]
    return out


def cuplate_faults(roots):
    """
    default property alias, or an Item's `data` member read before the object completes. Three rules over the window's
    QML (the library, the screens, Main.qml):
    1. an alias into an Item's `data` or `children` targets an id declared in the same file and outside any Loader,
       Repeater, Component, Instantiator or delegate (where the target may not exist when the content is assigned);
    2. no type that declares a default property alias is loaded asynchronously (an async incubation can assign the
       content before its target completes: v5's CuMenu built its CuPlate that way);
    3. no binding or handler reads an Item's `data` member outside Component.onCompleted (a canvas's pixel data,
       `getImageData(...).data`, is not an Item's).
    Returns the faults as (file, line, rule, text)."""
    faults = []
    files = qml_files(roots)
    default_types = set()
    for f in files:
        src = f.read_text(encoding="utf-8")
        lines = src.splitlines()
        code = [ln.split("//")[0] for ln in lines]
        ids = {}
        stack = []
        for i, ln in enumerate(code, 1):
            m = re.match(r"\s*(?:\w+\s*\{\s*)?id:\s*(\w+)", ln)
            for t in re.findall(r"\b([A-Z]\w*)\s*\{", ln):
                stack.append(t)
            m = re.search(r"\bid:\s*(\w+)", ln)
            if m:
                ids[m.group(1)] = (i, set(stack) & {"Loader", "Repeater", "Component", "Instantiator"} or ("delegate" in " ".join(code[max(0, i - 40):i]) and "Repeater" in " ".join(stack)))
            for _ in range(ln.count("}")):
                if stack:
                    stack.pop()
        for i, ln in enumerate(code, 1):
            m = re.search(r"(default\s+)?property\s+alias\s+\w+\s*:\s*(\w+)\.(data|children)\b", ln)
            if m:
                if m.group(1):
                    default_types.add(f.stem)
                target = m.group(2)
                if target not in ids:
                    faults.append((f.name, i, 1, "alias to %s.%s: no such id in this file" % (target, m.group(3))))
                elif ids[target][1]:
                    faults.append((f.name, i, 1, "alias to %s.%s: the id is declared inside a %s" % (target, m.group(3), ids[target][1])))
        in_completed = 0
        for i, ln in enumerate(code, 1):
            if "Component.onCompleted" in ln:
                in_completed = 1 if "{" in ln and ln.count("{") > ln.count("}") else (0 if "{" not in ln else 0)
                if "{" not in ln:
                    continue
            elif in_completed:
                in_completed += ln.count("{") - ln.count("}")
                if in_completed <= 0:
                    in_completed = 0
                continue
            if "property alias" in ln:
                continue
            for m in re.finditer(r"\b(\w+)\.data\b", ln):
                # an object of this file (an id), not a script value (a canvas's pixel data, a service answer's field)
                if m.group(1) in ids:
                    faults.append((f.name, i, 3, ln.strip()[:100]))
    for f in files:
        code = "\n".join(ln.split("//")[0] for ln in f.read_text(encoding="utf-8").splitlines())
        for m in re.finditer(r"\bLoader\s*\{", code):
            depth, j = 0, m.end() - 1
            while j < len(code):
                depth += {"{": 1, "}": -1}.get(code[j], 0)
                if depth == 0:
                    break
                j += 1
            block = code[m.start():j + 1]
            used = set(re.findall(r"\b([A-Z]\w*)\b", block)) & default_types
            if re.search(r"asynchronous:\s*true", block) and used:
                faults.append((f.name, code[:m.start()].count("\n") + 1, 2, "loads %s asynchronously" % sorted(used)))
    return faults, len(files)


def test_jf2_static_rule_catches_the_cuplate_class(tmp_path):
    """
    """
    plant = tmp_path / "plant"
    plant.mkdir()
    (plant / "BadPlate.qml").write_text(
        "import QtQuick\nItem {\n    id: plate\n    default property alias content: inner.data\n"
        "    Loader { sourceComponent: Component { Item { id: inner } } }\n"
        "    readonly property int kids: inner.data.length\n}\n", encoding="utf-8")
    (plant / "BadMenu.qml").write_text(
        "import QtQuick\nItem {\n    Loader { asynchronous: true; sourceComponent: BadPlate {} }\n}\n", encoding="utf-8")
    planted, _ = cuplate_faults([plant])
    rules = sorted({r for _f, _l, r, _t in planted})
    assert rules == [1, 2, 3], planted
    faults, n = cuplate_faults(WINDOW_QML)
    print("static rule: %d QML files checked, %d faults; planted case: %d faults found (rules %s)" % (n, len(faults), len(planted), rules))
    assert n > 60 and not faults, faults


def test_every_motion_token_has_a_reader():
    """
    documented while nothing ran it)."""
    ae = (AE / "Ae.qml").read_text(encoding="utf-8")
    tokens = re.findall(r"readonly property int (dur\w+):", ae)
    assert len(tokens) >= 10, tokens
    rest = "\n".join(f.read_text(encoding="utf-8") for f in qml_files(WINDOW_QML) if f.name != "Ae.qml")
    rest += "\n".join(ln for ln in ae.splitlines() if not re.match(r"\s*readonly property int dur\w+:", ln))
    unread = [t for t in tokens if not re.search(r"\bAe\.%s\b|\b%s\b" % (t, t), rest)]
    assert not unread, unread
