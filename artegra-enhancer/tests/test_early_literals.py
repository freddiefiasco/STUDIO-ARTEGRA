"""

Each package scanned its own files (tests/test_early_wp2_panel.py, _wp4_results.py, _wp5_window.py,
_wp6_prefs_host.py). This file scans every file of ui/qml/screens and ui/qml/Main.qml with one rule, WP2's (the
strictest: a figure inside a person's words, a figure shown as a value, and the code forms that set a limit by hand),
so a figure a package's own list allowed in its file cannot hide in a file no package scanned. Every figure that stays
is listed below with its reason.

It also holds the lane's picture-address rule: a picture the engine serves needs the session token, which mediaUrl adds
and url() does not. 5.0.2-beta.2 fixed a zoomed viewer whose full-detail tiles were refused (401) because
ui/qml/creative/CuRegionImage.qml built them with url(); the rule covers every QML and JS file under ui/qml.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / "ui" / "qml"
SCREENS = QML / "screens"
X = "×"

# ------------------------------------------------------------------ the rule (WP2's, tests/test_early_wp2_panel.py)
FIGURE = re.compile(r"\d")
WORDY = re.compile(r"[A-Za-z" + X + "%]")
LITERAL = re.compile(r'"((?:[^"\\\n]|\\.)*)"')
CODE_FIGURES = [
    (re.compile(r'"Saved in sRGB"'), "the output colour as a constant"),
    (re.compile(r"\bCAP_MP\b"), "the output cap as a constant"),
    (re.compile(r"\bmaxScale:\s*[1-9]"), "a mode's largest scale as a constant"),
    (re.compile(r"\bmaxMp:\s*(?:[^,}]*\?\s*)?[1-9]"), "a mode's size figure as a constant"),
    (re.compile(r"\[\s*2\s*,\s*4\s*,\s*6\s*,\s*8\s*\]\s*\.(?:map|indexOf)"), "the scale cells written out"),
    (re.compile(r"\|\|\s*\[\s*\"Light\"\s*,\s*\"Default\"\s*\]"), "Bolt's Looks as a fallback"),
    (re.compile(r"\|\|\s*\"\d"), "a default figure for a word"),
    (re.compile(r"Number\([^()]*\)\s*\|\|\s*[1-9]"), "a figure's fallback"),
    (re.compile(r"\bTURBO_LIMITS\b"), "Turbo's limits as a constant"),
    (re.compile(r"about 3 min"), "the first start's time as a constant"),
]

# Figures in a person's words that stay, each with its reason. The packages' own lists first (their files), then the
# files no package's scan covered.
ALLOWED = {
    # WP2 (Panel.qml, logic.js)
    "Display P3": "a colour space's name",
    "PNG 8-bit": "a format's name", "PNG 16-bit": "a format's name", "TIFF 16-bit": "a format's name",
    "JPEG (quality 95)": "a format's name",
    "How much new detail is invented. Example: 50 adds new brick texture; 80 may add new joints.": "a slider's example",
    "How closely shapes, edges and layout follow your original. Example: 80 keeps every mullion where it is.": "a slider's example",
    "How strongly the tint covers the protected areas. Each area also keeps a 1 px edge.": "the window's own tint drawing",
    "Words added to what the engine is told about the image. Up to 400 characters.": "no /api/controls field for the prompt's length",
    "Each area's edge is softened by 4 px. The engine sets it.": "no /api/controls field for the protect feather",
    # PreferencesDialog.qml (WP6)
    "Results match the ones made before version 5 to the pixel. Upscaling takes longer.": "a product version, not a limit",
    "Turn it on to match results made before version 5 to the pixel. Upscaling then takes longer.": "a product version, not a limit",
    "+, −, 0, 1, B, S and Y act only while the picture has keyboard focus.": "keyboard keys",
    # SaveCopiesDialog.qml (WP4): the host's own copy facts (plan 1.1: Save copies is the host's code)
    "-bit, so a 16-bit copy holds ": "the host's Save copies depth",
    "of 100": "the JPEG quality scale's top",
    # UpscaleDialog.qml (WP4)
    "Adobe RGB and P3 sources are converted.": "colour space names",
    r"_\u200b": "a name's break point (an escape in the source), no figure",
    # Session.qml (WP3)
    "/api/jobs?limit=200": "a request path, not words",
    # Main.qml (WP5): keyboard shortcuts and zoom words
    "Ctrl+Alt+1": "a shortcut", "Ctrl+Alt+2": "a shortcut", "Ctrl+Alt+3": "a shortcut", "Ctrl+0": "a shortcut",
    "Ctrl+1": "a shortcut", "Shift+F6": "a shortcut",
    "Zoom to 100 %": "the zoom level's name", "Zoom in, out, Fit, 100 % (picture)": "the zoom levels' names",
    r". Choose another folder in Preferences\u00A0>\u00A0Output.": "no-break spaces (escapes in the source), no figure",
    # (the recoveries at the smallest scale are built from the service's scales
    # (Session.smallestScale), and a card's retries name no count the service does not send, so their figures left)
    # the host's restart patience (host/app.py: three restarts, then The engine stopped)
    " of 3)…": "the host's own restart count (seam MS-13)",
}
ALLOWED_VALUES = {("Panel.qml", "4"): "the Feathering well's value"}
CODE_REASONS = {"scale: Number(e.scale) || 2": "L.settingsOfEffective's setting for a record with no scale (never a limit)"}
CODE_ALLOWED = {"var SCALES = [2, 4, 6, 8]", "var LOOK_ORDER = [\"Light\", \"Default\", \"Strong\", \"Heavy\", \"Extreme\"]"}


def scan(paths):
    found = []
    for path in paths:
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("//")[0] if not line.lstrip().startswith("//") else ""
            if not code.strip():
                continue
            for m in LITERAL.finditer(code):
                s = m.group(1)
                if FIGURE.search(s) and WORDY.search(s) and s not in ALLOWED and not re.fullmatch(r"[\w./:-]*", s):
                    found.append(f"{path.name}:{n}: \"{s}\"")
                elif re.fullmatch(r"\d+(\.\d+)?", s) and re.search(r"\bvalue:\s*\"" + re.escape(s) + "\"", code) \
                        and (path.name, s) not in ALLOWED_VALUES:
                    found.append(f"{path.name}:{n}: a figure as a shown value: \"{s}\"")
            if any(code.strip().startswith(a) for a in CODE_ALLOWED):
                continue
            checked = code
            for frag in CODE_REASONS:
                checked = checked.replace(frag, "")
            for rx, why in CODE_FIGURES:
                if rx.search(checked):
                    found.append(f"{path.name}:{n}: {why}: {code.strip()[:90]}")
    return found


def lane_files():
    return sorted(SCREENS.glob("*.qml")) + sorted(SCREENS.glob("*.js")) + [QML / "Main.qml"]


def test_no_limit_or_fact_figure_is_written_into_the_window():
    files = lane_files()
    assert len(files) >= 20, [f.name for f in files]
    rows = scan(files)
    assert rows == [], "\n".join(rows)


def test_every_allowed_figure_is_still_in_the_window():
    """An exception that no file holds any more is stale and is removed, so the list stays a true record."""
    text = "\n".join(p.read_text(encoding="utf-8") for p in lane_files())
    stale = [s for s in ALLOWED if '"' + s + '"' not in text]
    assert stale == [], stale


def test_the_lane_scan_finds_what_it_is_for(tmp_path):
    """Not vacuous: the design of record's hand-written figures (6274f65c), one per kind, are all found."""
    lines = ["var CAP_MP = 150",
             "                                      maxScale: 8, maxMp: 0, reason: \"\" }",
             '             maxMp: mode === "fast" ? 9 : (Number(f.max_mp) || 0), reason: reason }',
             '        return scope.length === 1 ? "This image can go up to 8' + X + '." : "x"',
             '        tightScale: c.tightScale || "4' + X + '"',
             '    rows.push({ label: "Colour", value: "Saved in sRGB" })',
             '                    cells: [2, 4, 6, 8].map(function (sc) {',
             '        text: "The engine is starting. The first start takes about 3 min. You can add images now."',
             '        detail: "For 16 GB cards and very large images. Slower."']
    bad = tmp_path / "Bad.qml"
    bad.write_text("\n".join(lines), encoding="utf-8")
    found = scan([bad])
    assert len({r.split(":")[1] for r in found}) == len(lines), found


# ------------------------------------------------------------------ picture addresses carry the session token
URL_CALL = re.compile(r"\b(?:service|api)\.url\(")


def test_no_picture_address_is_built_without_the_session_token():
    """Every address the window builds for the engine's pictures goes through mediaUrl (Service.qml, CuApi.qml), which
    adds the token; url() alone is refused with 401 by the service's media routes."""
    rows = []
    for path in sorted(QML.rglob("*.qml")) + sorted(QML.rglob("*.js")):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("//")[0]
            if URL_CALL.search(code):
                rows.append("%s:%d %s" % (path.relative_to(QML).as_posix(), n, code.strip()[:120]))
    assert rows == [], "\n".join(rows)


def test_the_region_tiles_are_built_with_media_url():
    region = (QML / "creative" / "CuRegionImage.qml").read_text(encoding="utf-8")
    assert re.search(r"source\s*=\s*pane\.tab\.service\.mediaUrl\(", region)
