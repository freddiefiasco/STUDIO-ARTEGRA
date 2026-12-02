"""Render the v6 design-system boards offscreen and measure them.

Every board is the real QML of ui/qml/ae drawn by Qt Quick's software backend on the offscreen platform, at one scale
per process (QT_SCALE_FACTOR), with a font folder that holds no font at all, so only the bundled Instrument Sans files
(registered from their bytes by host/fonts.py) can draw text. That is the in-run proxy for a clean Windows account (G7).

    python tools/ae_boards.py OUT_DIR [--scale 1.0] [--boards a,b] [--fontdir DIR] [--reduce-motion] [--smoke]
                              [--images A.jpg,B.jpg] [--reference REF.png]

Writes OUT_DIR/<board>-<percent>.png, OUT_DIR/measure-<board>-<percent>.json (contrast samples measured from the PNG,
the never-draw search and the strings drawn) and OUT_DIR/fonts-<percent>.json (every family Qt could see).
--smoke loads every board and exits non-zero on any QML warning, without writing pictures.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
BOARD_DIR = APP / "tools" / "ae_boards"
BOARDS = ("buttons", "choices", "fields", "panel", "table", "status", "floats", "setup", "header-beta", "stress", "deck", "contrast-theme-light",
          "type", "colour", "icons", "detail", "contrast-theme", "montage-panel", "marks")


def engine_labels():
    """The engine's own words for the boards: protected areas in their order, the default set, the Looks' lines
    and the output formats, read from engine/controls.py so a board can never show categories the engine does not have."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("ae_controls", APP / "engine" / "controls.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    order = list(mod.PROTECT_ORDER)
    return {"protectAll": [mod.PROTECT_CATEGORIES[k]["label"] for k in order],
            "protectDefault": [mod.PROTECT_CATEGORIES[k]["label"] for k in order if mod.PROTECT_CATEGORIES[k]["default"]],
            "looks": list(mod.PRESET_ORDER), "lookText": dict(mod.PRESET_TEXT), "formats": list(mod.OUTPUT_FORMATS.values())}


def below_normal_priority():
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)


def luminance(rgb):
    def ch(v):
        v = v / 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def ratio(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def hex_rgb(value):
    value = value.lstrip("#")
    if len(value) == 8:
        value = value[2:]
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def measure_samples(img, samples, scale):
    """img: numpy array HxWx3. Each sample names an ink box and a ground point in logical px."""
    out = []
    h, w = img.shape[:2]
    for s in samples:
        gx, gy = int(round(s["gx"] * scale)), int(round(s["gy"] * scale))
        gx, gy = min(max(gx, 0), w - 1), min(max(gy, 0), h - 1)
        ground = tuple(int(v) for v in img[gy, gx])
        x0, y0 = int(s["x"] * scale), int(s["y"] * scale)
        x1, y1 = int((s["x"] + s["w"]) * scale + 0.999), int((s["y"] + s["h"]) * scale + 0.999)
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, w), min(y1, h)
        box = img[y0:y1, x0:x1].reshape(-1, 3)
        best, ink = 1.0, ground
        if box.size:
            # the most extreme ink pixel in the box: conservative for antialiased text
            for px in {tuple(int(v) for v in p) for p in box}:
                r = ratio(px, ground)
                if r > best:
                    best, ink = r, px
        token = ratio(hex_rgb(s["inkHex"]), hex_rgb(s["groundHex"])) if s.get("inkHex") and s.get("groundHex") else None
        out.append({"name": s["name"], "key": s.get("key", s["name"]), "kind": s["kind"], "need": s["need"], "ink": "#%02X%02X%02X" % ink,
                    "ground": "#%02X%02X%02X" % ground, "measured": round(best, 2),
                    "token": round(token, 2) if token else None, "pass": best + 1e-9 >= s["need"]})
    return out


def census_measure(img, census, scale):
    """Every AeText and AeIcon the board drew (Board.censusOf): the ground is the most frequent pixel in its painted box and
    the ink the pixel in that box with the most contrast against it. Text needs 4.5:1 and glyphs 3:1; disabled words
    and glyphs (text4, grayText in a contrast theme) are listed but exempt (WCAG 1.4.3). Words that must show in full
    (errors, limits, anything in the danger tone) fail when cut; words that run past their own box or the control
    that owns them fail as overflow."""
    import numpy as np
    out = []
    h, w = img.shape[:2]

    def followed(c):
        # a text of the same control drawn on the same line, starting within a word space of this one's end (5 px at
        # most: 13 px Instrument Sans has a space of about 3 px, and the word's box is rounded up to a whole pixel).
        # v6 set the measure 8 px after the comma, a field gap, which this fails
        end = c["x"] + c["w"]
        return any(d is not c and d["kind"] == "text" and d.get("owner") == c.get("owner") and abs(d["y"] - c["y"]) < 4
                   and end - 1 <= d["x"] <= end + 5 for d in census)
    # version 7: one control says a thing once; the same words drawn twice inside one control fail
    # (v6's Look select said Mixed on its label row and again as its value)
    seen, twice = {}, set()
    for c in census:
        if c["kind"] == "text" and c.get("owner") and c.get("w", 0) > 0:
            key = (c["owner"], _norm(c.get("text") or "").lower())
            if key in seen and len(key[1]) >= 3:
                twice.add(id(c))
                twice.add(id(seen[key]))
            seen.setdefault(key, c)
    for c in census:
        x0, y0 = int(np.floor(c["x"] * scale)), int(np.floor(c["y"] * scale))
        x1, y1 = int(np.ceil((c["x"] + c["w"]) * scale)), int(np.ceil((c["y"] + c["h"]) * scale))
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
        rec = {k: c.get(k) for k in ("kind", "where", "text", "declared", "exempt", "truncated", "mustShow", "fullTextElsewhere", "danger",
                                     "overflow", "outside", "outsideOf", "clippedByParent", "opacity", "owner", "order")}
        rec["box"] = [round(c["x"], 1), round(c["y"], 1), round(c["w"], 1), round(c["h"], 1)]
        # version 6: words given no room of their own are not drawn, so they fail, whatever else clips them
        # (v5 recorded the compact table's names at 760 px as drawn when no pixel of them showed)
        if c["kind"] == "text" and c.get("roomW") is not None and (c["roomW"] * scale < 1 or c.get("laidW", 1) * scale < 1):
            rec.update({"measured": None, "need": 4.5, "problems": ["no room: its words are not drawn"], "pass": False})
            out.append(rec)
            continue
        if c["w"] * scale < 1 or c["h"] * scale < 1 or x1 - x0 < 1 or y1 - y0 < 1:
            rec.update({"measured": None, "need": 0, "pass": True, "note": "clipped away"})
            out.append(rec)
            continue
        box = img[y0:y1, x0:x1].reshape(-1, 3)
        colours, counts = np.unique(box, axis=0, return_counts=True)
        ground = tuple(int(v) for v in colours[int(counts.argmax())])
        best, ink = 1.0, ground
        for px in colours:
            r = ratio(tuple(int(v) for v in px), ground)
            if r > best:
                best, ink = r, tuple(int(v) for v in px)
        need = 0.0 if c["exempt"] else (4.5 if c["kind"] == "text" else 3.0)
        token = ratio(hex_rgb(c["declared"]), ground)
        problems = []
        foreign = 0
        if c["kind"] == "text":
            # version 6: words are measured against their own declared ink, not the most extreme pixel in
            # their box (v5 read a progress bar drawn through 'Redux 4x, Strong' as the words' ink, 14.04 for 7.77:1).
            # Antialiasing only blends ink into ground, so a pixel further from the ground than the declared ink is
            # something else drawn over the words; two or more device px of it fail.
            declared = np.array(hex_rgb(c["declared"]))
            near = [tuple(int(v) for v in px) for px in colours if int(np.abs(px.astype(int) - declared).max()) <= 16]
            if near:
                best = max(ratio(p, ground) for p in near)
                ink = max(near, key=lambda p: ratio(p, ground))
            margin = max(0.35, 0.06 * token)
            for px, n in zip(colours, counts):
                if ratio(tuple(int(v) for v in px), ground) > token + margin:
                    foreign += int(n)
            if foreign >= 2:
                problems.append("ink not its own: %d px further from the ground than its declared tone" % foreign)
        if best + 1e-9 < need:
            problems.append("contrast")
        # version 4: a cut text fails unless its whole text is elsewhere (its tooltip and accessible
        # name); words that must show and danger words fail when cut even then; a must-show text clipped by a clipping
        # ancestor fails too
        if c["kind"] == "text" and c["truncated"] and (c["mustShow"] or c.get("danger") or not c.get("fullTextElsewhere")):
            problems.append("cut")
        if c["kind"] == "text" and c.get("clippedPart") and (c["mustShow"] or c.get("danger")):
            problems.append("clipped")
        # version 5: a word cut by a clipping parent that is not a scrolling list fails, whatever it says
        # (v4 passed a "64 %" cut mid-glyph because it was neither must-show nor danger)
        if c["kind"] == "text" and c.get("clippedByParent") and "clipped" not in problems:
            problems.append("clipped by a parent")
        if c["overflow"]:
            problems.append("overflow")
        # version 7: a word or glyph drawn below full opacity cannot be read as designed
        # (v6 left eight tooltips caught mid-fade out of the census and reported 0 failing)
        if c.get("opacity") is not None and c["opacity"] < 0.995 and not c.get("fadeOk"):
            problems.append("drawn below full opacity (%.2f)" % c["opacity"])
        if id(c) in twice:
            problems.append("the same words drawn twice in one control")
        # version 7: a word that ends in a comma with nothing drawn after it ("GPU 1,")
        if c["kind"] == "text" and _norm(c.get("text") or "").endswith(",") and not followed(c) and not _norm(c.get("text")).endswith("+,"):
            problems.append("a word ending in a comma with nothing after it")
        if c["outside"]:
            problems.append("outside " + (c.get("outsideOf") or "its control"))
        rec.update({"ground": "#%02X%02X%02X" % ground, "ink": "#%02X%02X%02X" % ink, "measured": round(best, 2),
                    "token": round(token, 2), "need": need, "problems": problems, "pass": not problems})
        if foreign:
            rec["foreign_px"] = foreign
        out.append(rec)
    # version 7: the phrase a control's texts read as together (a status cell's word and measure), for the index's
    # proof check and STRINGS.md
    groups = {}
    for r in out:
        if r["kind"] == "text" and r.get("owner"):
            groups.setdefault(r["owner"], []).append(r)
    for items in groups.values():
        if 2 <= len(items) <= 6:
            phrase = " ".join(" ".join((i.get("text") or "").replace(" ", " ").split()) for i in sorted(items, key=lambda i: i.get("order") or 0))
            for i in items:
                i["phrase"] = phrase
    return out


def part_over_checks(parts, boxes, pictures, scale):
    """A state cue drawn over words or over a picture: every part's pixels (an edge's four
    strokes, a filled part's box) against every text box and every picture box (a thumbnail, its well, a pane's
    picture). A part made to sit on a picture (a ring with its halo, a pane's region outline: partOverPicture) passes
    over pictures and still fails over words. Touching along an edge passes; an overlap must exceed one device pixel
    each way. v5 drew the busy row's bar through 'Redux 4x, Strong' and across thumbnails, and nothing failed."""
    tol = 1.0 / max(scale, 1e-6)
    out = []

    def strokes(p):
        if not p.get("edge") or p.get("bw", 0) <= 0:
            return [(p["x"], p["y"], p["w"], p["h"])]
        b, x, y, w, h = p["bw"], p["x"], p["y"], p["w"], p["h"]
        sides = {"top": (x, y, w, b), "bottom": (x, y + h - b, w, b), "left": (x, y, b, h), "right": (x + w - b, y, b, h)}
        return [r for k, r in sides.items() if k not in (p.get("openSides") or "")]

    def hit(r, q):
        # one whole device pixel of overlap each way fails, so a 1 device px tick or ring side over a picture is seen
        w = min(r[0] + r[2], q["x"] + q["w"]) - max(r[0], q["x"])
        h = min(r[1] + r[3], q["y"] + q["h"]) - max(r[1], q["y"])
        return (w >= tol - 1e-6 and h >= tol - 1e-6), [round(max(r[0], q["x"]), 1), round(max(r[1], q["y"]), 1), round(w, 1), round(h, 1)]

    for p in parts:
        if p["w"] * scale < 1 or p["h"] * scale < 1:
            continue
        for r in strokes(p):
            for b in boxes:
                ok, box = hit(r, b)
                if ok:
                    out.append({"check": "a part drawn over words", "part": p["name"], "over": b["text"], "where": p["where"], "box": box})
            if p.get("overPicture"):
                continue
            for q in pictures:
                if q["w"] * scale < 1 or q["h"] * scale < 1:
                    continue
                ok, box = hit(r, q)
                if ok:
                    out.append({"check": "a part drawn over a picture", "part": p["name"], "over": q.get("what", "picture"), "where": p["where"], "box": box})
    # v6: a board's own label drawn over a picture cannot be read (v5 left one at about 1.1:1)
    for b in boxes:
        if not b.get("label"):
            continue
        r = (b["x"], b["y"], b["w"], b["h"])
        for q in pictures:
            if q["w"] * scale < 1 or q["h"] * scale < 1:
                continue
            ok, box = hit(r, q)
            if ok:
                out.append({"check": "a board label drawn over a picture", "part": "board label", "over": b["text"], "where": b["where"], "box": box})
    # one entry per part and what it covers
    seen, uniq = set(), []
    for o in out:
        k = (o["check"], o["part"], o["over"], o["where"])
        if k not in seen:
            seen.add(k)
            uniq.append(o)
    return uniq


QUOTE = re.compile('"([^"\n]{2,}?)"|\u201c([^\u201d\n]{2,}?)\u201d')


def _plain(t):
    return " ".join((t or "").replace("\u00a0", " ").replace("\n", " ").split()).lower()


def caption_quote_checks(captions, census, strings):
    """Version 7: the words a board caption quotes ("GPU 1, detail 64 %") must be drawn on
    that board: in one text, in one control's texts read in order, or in a tooltip. v6's status-cell caption quoted
    words its cells did not draw, and its document cited boards for states no board staged."""
    pool = [_plain(s.get("text")) for s in strings]
    groups = {}
    for c in census:
        if c.get("kind") == "text" and c.get("owner"):
            groups.setdefault(c["owner"], []).append((c.get("order", 0), c.get("text") or ""))
    for items in groups.values():
        pool.append(_plain(" ".join(t for _, t in sorted(items))))
    out = []
    for cap in captions:
        for m in QUOTE.finditer(cap.get("text") or ""):
            q = _plain(m.group(1) or m.group(2)).rstrip(".")
            if len(q) < 2:
                continue
            drawn = any(q in p for p in pool)
            out.append({"where": cap.get("where"), "quote": q, "pass": drawn})
    return out


def ring_px(scale):
    """Ae.devPx("ring", dpr): 2, 3, 3, 3, 4 device px at 100 to 200 %."""
    col = 4 if scale >= 1.999 else (3 if scale >= 1.749 else (2 if scale >= 1.499 else (1 if scale >= 1.249 else 0)))
    return [2, 3, 3, 3, 4][col]


def ring_side_checks(img, parts, scale):
    """Version 7: a focus ring's four sides are drawn with one stroke, the device-pixel table's ring
    width, read from the picture at the middle of each side. An open ring (a running table row with keyboard focus) is
    its three parts and the progress bar at its foot, which must take the ring's stroke. v6 drew 4, 3 and 2 device px
    on one ring at 125 % and nothing failed."""
    import numpy as np
    h, w = img.shape[:2]
    want = ring_px(scale)

    def box(p):
        return (int(round(p["x"] * scale)), int(round(p["y"] * scale)), int(round((p["x"] + p["w"]) * scale)), int(round((p["y"] + p["h"]) * scale)))

    # other parts drawn in the stroke's colour (NE1 just inside a chosen row's ring) are not the ring's stroke
    others = [(box(q), q) for q in parts if "focus ring" not in q.get("name", "") and not q.get("edge")]

    def run(line, colour, coords, keep=None):
        # the longest run of pixels within 24 levels of the stroke's colour along a scan line, outside other parts (a
        # pixel the stroke covers only in part is further off; a float's shadow dims a ring by under 24 levels)
        best = cur = 0
        for px, (x, y) in zip(line, coords):
            inside = keep != "all" and any(b[0] <= x < b[2] and b[1] <= y < b[3] for b, q in others if q is not keep)
            if not inside and int(np.abs(px.astype(int) - colour).max()) <= 24:
                cur += 1
                best = max(best, cur)
            else:
                cur = 0
        return best

    def vline(x, ya, yb, colour, keep=None):
        ya, yb = max(0, ya), min(h, yb)
        return run(img[ya:yb, x], colour, [(x, y) for y in range(ya, yb)], keep)

    def hline(y, xa, xb, colour, keep=None):
        xa, xb = max(0, xa), min(w, xb)
        return run(img[y, xa:xb], colour, [(x, y) for x in range(xa, xb)], keep)

    out = []
    rings = [p for p in parts if p.get("edge") and "focus ring" in p.get("name", "") and not p.get("clipped")]
    for p in rings:
        x0, y0, x1, y1 = box(p)
        if x1 - x0 < 8 or y1 - y0 < 8 or x0 < 3 or y0 < 3 or x1 > w - 3 or y1 > h - 3:
            continue
        col = np.array(hex_rgb(p["colour"]))
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        r = (p.get("radius") or 0) * scale
        sides = {}
        # a side that is (nearly) all corner, under 6 device px or 40 % of it straight (a round thumb's ring, a pill's ends), is not measured
        if (x1 - x0) - 2 * r >= max(6, 0.4 * (x1 - x0)):
            sides.update({"top": vline(cx, y0 - 3, y0 + want + 3, col), "bottom": vline(cx, y1 - want - 3, y1 + 3, col)})
        if (y1 - y0) - 2 * r >= max(6, 0.4 * (y1 - y0)):
            sides.update({"left": hline(cy, x0 - 3, x0 + want + 3, col), "right": hline(cy, x1 - want - 3, x1 + 3, col)})
        if not sides:
            continue
        ok = len(set(sides.values())) == 1 and list(sides.values())[0] == want
        out.append({"where": p["where"], "ring": p["name"], "sides_px": sides, "want_px": want, "box": [x0, y0, x1, y1], "pass": ok})
    # open rings: their three parts by owner, and the bar under them
    groups = {}
    for p in parts:
        if "(open at the foot)" in p.get("name", "") and not p.get("clipped"):
            side = p["name"].split(", ")[1].split(" ")[0]
            groups.setdefault((p.get("owner"), p["where"]), {})[side] = p
    fills = [p for p in parts if p.get("name") == "progress fill" and p["w"] * scale >= 4]
    for (owner, where), g in groups.items():
        if not {"top", "left", "right"} <= set(g):
            continue
        col = np.array(hex_rgb(g["top"]["colour"]))
        tx0, ty0, tx1, ty1 = box(g["top"])
        lx0, ly0, lx1, ly1 = box(g["left"])
        rx0, ry0, rx1, ry1 = box(g["right"])
        sides = {"top": vline((tx0 + tx1) // 2, ty0 - 3, ty1 + 3, col, g["top"]),
                 "left": hline((ly0 + ly1) // 2, lx0 - 3, lx1 + 3, col, g["left"]),
                 "right": hline((ry0 + ry1) // 2, rx0 - 3, rx1 + 3, col, g["right"])}
        # the bar: a progress fill whose foot is the open ring's foot and which lies between its sides
        bar = None
        for f in fills:
            fx0, fy0, fx1, fy1 = box(f)
            if abs(fy1 - ly1) <= 2 and lx0 - 2 <= fx0 <= rx1:
                bar = f
                break
        if bar is not None:
            fx0, fy0, fx1, fy1 = box(bar)
            sides["bar (foot)"] = vline(fx0 + max(1, (fx1 - fx0) // 4), fy0 - 3, fy1 + 3, np.array(hex_rgb(bar["colour"])), "all")
        ok = len(set(sides.values())) == 1 and sides["top"] == want and bar is not None
        out.append({"where": where, "ring": "open ring and its bar", "sides_px": sides, "want_px": want, "box": [lx0, ty0, rx1, ly1], "pass": ok})
    return out


def overlap_checks(boxes, floats, scale, controls=None):
    """Two drawn texts whose boxes overlap, and a float (tooltip, menu, toast, dialog) lying over words drawn before it
    that are not its own (P10): a tooltip over its own dialog's padding passes, a tooltip over the
    next menu's words fails. Boxes touching along an edge pass; an overlap must exceed one device pixel each way."""
    tol = 1.0 / max(scale, 1e-6)
    out = []
    items = sorted(boxes, key=lambda b: b["x"])
    for i, a in enumerate(items):
        ax1, ay1 = a["x"] + a["w"], a["y"] + a["h"]
        for b in items[i + 1:]:
            if b["x"] >= ax1 - tol:
                break
            if b["id"] == a["id"]:
                continue
            w = min(ax1, b["x"] + b["w"]) - max(a["x"], b["x"])
            h = min(ay1, b["y"] + b["h"]) - max(a["y"], b["y"])
            if w > tol and h > tol:
                out.append({"check": "texts overlap", "a": a["text"], "b": b["text"], "where": a["where"] or b["where"],
                            "box": [round(max(a["x"], b["x"]), 1), round(max(a["y"], b["y"]), 1), round(w, 1), round(h, 1)]})
    # v5: a board label over a control (a column of rows grown past the plate its label sits under)
    for c in controls or []:
        for b in boxes:
            if not b.get("label"):
                continue
            w = min(c["x"] + c["w"], b["x"] + b["w"]) - max(c["x"], b["x"])
            h = min(c["y"] + c["h"], b["y"] + b["h"]) - max(c["y"], b["y"])
            if w > tol and h > tol:
                out.append({"check": "a board label lies over a control", "a": c["what"], "b": b["text"], "where": c["where"] or b["where"],
                            "box": [round(c["x"], 1), round(c["y"], 1), round(c["w"], 1), round(c["h"], 1)]})
    for f in floats:
        fx1, fy1 = f["x"] + f["w"], f["y"] + f["h"]
        for b in boxes:
            if b.get("float") == f["id"] or b["id"] > f.get("order", 10 ** 9):
                continue
            w = min(fx1, b["x"] + b["w"]) - max(f["x"], b["x"])
            h = min(fy1, b["y"] + b["h"]) - max(f["y"], b["y"])
            if w > tol and h > tol:
                out.append({"check": "a float lies over words that are not its own", "a": "float at " + (f["where"] or "the board"),
                            "b": b["text"], "where": b["where"], "box": [round(f["x"], 1), round(f["y"], 1), round(f["w"], 1), round(f["h"], 1)]})
                continue
            # v5: its shadow over words that are not its own, which dims them below what they read in use
            if "sx" in f:
                w = min(f["sx"] + f["sw"], b["x"] + b["w"]) - max(f["sx"], b["x"])
                h = min(f["sy"] + f["sh"], b["y"] + b["h"]) - max(f["sy"], b["y"])
                if w > tol and h > tol:
                    out.append({"check": "a float's shadow falls on words that are not its own", "a": "float at " + (f["where"] or "the board"),
                                "b": b["text"], "where": b["where"],
                                "box": [round(f["sx"], 1), round(f["sy"], 1), round(f["sw"], 1), round(f["sh"], 1)]})
    return out


def state_checks(states):
    """A busy or error control must draw the words it says it draws (stateWords), and an error must draw a danger word, a
    danger glyph, or the warning or failed glyph (P4, P8)."""
    def norm(t):
        return " ".join((t or "").replace("\u00a0", " ").replace("\u2026", "").split()).lower()
    out = []
    for st in states:
        words, drawn = norm(st.get("words")), [norm(d) for d in st.get("drawn", [])]
        problems = []
        if not words:
            problems.append("says nothing")
        else:
            head = words[:16]
            if not any(head in d or (len(d) >= 4 and d[:16] in words) for d in drawn):
                problems.append("its words are not drawn")
        if st["kind"] == "error" and st.get("dangerInk", 0) == 0:
            problems.append("error drawn without a danger word or glyph")
        out.append({"where": st["where"], "what": st["what"], "kind": st["kind"], "words": st.get("words", ""), "problems": problems,
                    "pass": not problems})
    return out


def part_checks(img, parts, scale):
    """Every state cue that is not a word, measured at 3:1 against the pixels around it (P1-P3): the part's
    own colour against the most common colour in a two-device-pixel ring outside its box (other than the part's own
    colour); 'both sides' parts (NE1) take the lower of the two most common colours beside them along their length;
    'above and below' parts (the pass tick, which crosses the bar) are measured against the body above and below them."""
    import numpy as np
    out = []
    h, w = img.shape[:2]
    for pt in parts:
        # a part drawn on whole device pixels lands on them; floor and ceil allow for floating-point error, so a box
        # at 103.99999 device px starts at 104, not 103 (a ring's halo read one pixel out, on the line beyond it)
        x0, y0 = int(np.floor(pt["x"] * scale + 0.01)), int(np.floor(pt["y"] * scale + 0.01))
        x1, y1 = int(np.ceil((pt["x"] + pt["w"]) * scale - 0.01)), int(np.ceil((pt["y"] + pt["h"]) * scale - 0.01))
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
        if x1 - x0 < 1 or y1 - y0 < 1:
            continue
        colour = np.array(hex_rgb(pt["colour"]))
        box = img[y0:y1, x0:x1].reshape(-1, 3).astype(int)
        drawn = int((np.abs(box - colour).max(axis=1) <= 2).sum())
        r = 1 if pt.get("against") == "halo" else 2      # a ring with its halo: the one canvas line beside it
        X0, Y0, X1, Y1 = max(0, x0 - r), max(0, y0 - r), min(w, x1 + r), min(h, y1 + r)
        ring = img[Y0:Y1, X0:X1].astype(int).copy()
        mask = np.ones(ring.shape[:2], bool)
        mask[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] = False
        if pt.get("against") == "both sides":
            # a bar at a body's edge (NE1): its neighbours left and right along its length, not a rounded corner's pixels
            mask[:y0 - Y0, :] = False
            mask[y1 - Y0:, :] = False
        if pt.get("against") == "inside" and pt.get("edge"):
            # an outline drawn inside a control's edge (the contrast theme's hover edge): the two device px just inside
            # its stroke, the face it outlines
            b = max(1, int(round(pt.get("bw", 0) * scale)))
            X0, Y0, X1, Y1 = x0 + b, y0 + b, x1 - b, y1 - b
            ring = img[Y0:Y1, X0:X1].astype(int).copy()
            mask = np.zeros(ring.shape[:2], bool)
            mask[:2, :] = True
            mask[-2:, :] = True
            mask[:, :2] = True
            mask[:, -2:] = True
        if pt.get("against") == "above and below":
            # a tick crosses the bar: what it must stand out from is the body it reaches into above and below the bar
            mask[:, :x0 - X0] = False
            mask[:, x1 - X0:] = False
        px = ring[mask]
        px = px[np.abs(px - colour).max(axis=1) > 12]      # the part's own colour, antialiasing included, is not its ground
        if not len(px):
            out.append({"where": pt["where"], "part": pt["name"], "colour": pt["colour"], "pass": True, "note": "no ground around it"})
            continue
        if pt.get("against") == "both sides":
            # v5: the most common colour on the left and, separately, on the right of the bar along its length (v4 took
            # the two most common colours of both strips together, so a rounded corner's antialiasing could stand in for
            # a side when the bar grew taller)
            grounds = []
            for sub, side in ((ring[:, :x0 - X0], mask[:, :x0 - X0]), (ring[:, x1 - X0:], mask[:, x1 - X0:])):
                spx = sub[side]
                spx = spx[np.abs(spx - colour).max(axis=1) > 12]
                if len(spx):
                    sc, sn = np.unique(spx, axis=0, return_counts=True)
                    grounds.append(tuple(int(v) for v in sc[int(sn.argmax())]))
            if not grounds:
                out.append({"where": pt["where"], "part": pt["name"], "colour": pt["colour"], "pass": True, "note": "no ground around it"})
                continue
            ratios = [ratio(tuple(int(v) for v in colour), g) for g in grounds]
            worst = min(ratios)
            out.append({"where": pt["where"], "part": pt["name"], "colour": pt["colour"],
                        "grounds": ["#%02X%02X%02X" % g for g in grounds], "measured": round(worst, 2), "need": 3.0,
                        "drawn_px": drawn, "pass": worst + 1e-9 >= 3.0 and drawn > 0})
            continue
        cols, counts = np.unique(px, axis=0, return_counts=True)
        order = np.argsort(-counts)
        grounds = [tuple(int(v) for v in cols[i]) for i in order[:1]]
        ratios = [ratio(tuple(int(v) for v in colour), g) for g in grounds]
        worst = min(ratios)
        out.append({"where": pt["where"], "part": pt["name"], "colour": pt["colour"],
                    "grounds": ["#%02X%02X%02X" % g for g in grounds], "measured": round(worst, 2), "need": 3.0,
                    "drawn_px": drawn, "box": [x0, y0, x1, y1], "pass": worst + 1e-9 >= 3.0 and drawn > 0})
    return out


def _norm(t):
    return " ".join((t or "").replace(" ", " ").split())


FAILED_COUNT = re.compile(r"\b[1-9][\d,]* failed\b")
FAILURE_WORDS = re.compile(r"\b(could not|did not|stopped)\b", re.I)


def said_checks(said):
    """One condition, one glyph and one tone (v5; P11): every sentence a component says
    with a glyph (a status row's middle, a message line, a mode row's limit, a status cell, an Activity entry, the cost
    band, a chip, the record) is grouped by its words; a sentence drawn with two glyphs or two tones fails, and so does
    a count of failures ("1 failed") drawn with the check."""
    out, groups = [], {}
    for s in said:
        groups.setdefault(_norm(s["text"]), []).append(s)
    for text, items in groups.items():
        glyphs = sorted({i["glyph"] for i in items})
        tones = sorted({i["tone"] for i in items})
        problems = []
        if len(glyphs) > 1:
            problems.append("one sentence, two glyphs: " + ", ".join(g or "none" for g in glyphs))
        if len(tones) > 1:
            problems.append("one sentence, two tones: " + ", ".join(tones))
        if FAILED_COUNT.search(text) and "check" in glyphs:
            problems.append("a count of failures drawn with the check")
        # v6: a sentence that says something did not happen is the failed kind (the X), never the
        # refusal's triangle in danger
        if "danger" in tones and "warning" in glyphs and FAILURE_WORDS.search(text):
            problems.append("a failure drawn with the refusal glyph")
        out.append({"text": text, "glyphs": glyphs, "tones": tones, "where": sorted({i["where"] for i in items})[:4],
                    "count": len(items), "problems": problems, "pass": not problems})
    return out


A_LONG_MM = {"A0": 1189, "A1": 841, "A2": 594, "A3": 420}
PAPER = re.compile(r"([\d,]+)\s*×\s*([\d,]+)\s*px,\s*(\d+)\s*MP,\s*(A\d) at (\d+)\s*ppi")


def paper_line(w, h):
    """The paper line as Ae.paperLine works it out (v5's rule: the largest A size at 200 ppi or more)."""
    long_px = max(w, h)
    a, ppi = "A3", round(long_px / (420 / 25.4))
    for name in ("A0", "A1", "A2", "A3"):
        v = long_px / (A_LONG_MM[name] / 25.4)
        if v >= 200:
            a, ppi = name, round(v)
            break
    return max(1, round(w * h / 1e6)), a, ppi


def ppi_checks(strings):
    """Every "W × H px, N MP, Ax at P ppi" a board draws must match its pixel size (v5; P5)."""
    out = []
    for s in strings:
        for m in PAPER.finditer(_norm(s["text"])):
            w, h = int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))
            want = paper_line(w, h)
            got = (int(m.group(3)), m.group(4), int(m.group(5)))
            out.append({"where": s["where"], "text": m.group(0), "expected": "%d MP, %s at %d ppi" % want, "pass": got == want})
    return out


def column_checks(columns):
    """A table's right-aligned heading ends where its values end: within one pixel of every value drawn
    in its column."""
    out, by = [], {}
    for c in columns:
        by.setdefault((c["table"], c["key"]), []).append(c)
    for (table, key), items in by.items():
        heads = [c for c in items if c["head"] and c["align"]]
        cells = [c for c in items if not c["head"] and c["align"]]
        for hd in heads:
            worst = max([abs(hd["right"] - c["right"]) for c in cells] or [0])
            out.append({"table": table, "key": key, "where": hd["where"], "cells": len(cells), "worst_px": round(worst, 1), "pass": worst <= 1.0})
    return out


def step_checks(img, steps, scale):
    """
    The active pane's chip against a focused one's), at 1.1:1 or more."""
    out = []
    h, w = img.shape[:2]
    for s in steps:
        ax, ay = min(max(int(s["ax"] * scale + 0.5 * scale), 0), w - 1), min(max(int(s["ay"] * scale + 0.5 * scale), 0), h - 1)
        bx, by = min(max(int(s["bx"] * scale + 0.5 * scale), 0), w - 1), min(max(int(s["by"] * scale + 0.5 * scale), 0), h - 1)
        a, b = tuple(int(v) for v in img[ay, ax]), tuple(int(v) for v in img[by, bx])
        r = ratio(a, b)
        out.append({"name": s["name"], "a": "#%02X%02X%02X" % a, "b": "#%02X%02X%02X" % b, "measured": round(r, 3), "need": s["need"],
                    "pass": r + 1e-9 >= s["need"]})
    return out


NEVER = (("text3 on raised", (0x94, 0x94, 0x94), 2), ("controlEdge on raised", (0x7A, 0x7A, 0x7A), 0),
         ("trackRest on raised", (0x76, 0x76, 0x76), 0))
RAISED = (0x38, 0x38, 0x38)


def never_draw(img, scale=1.0):
    """Never-draw inks touching a solid raised body. A body pixel counts when at least 7 of its 8 neighbours
    are raised too, so antialiased text that passes through #383838 on another ground is not mistaken for a body.
    Parts (controlEdge, trackRest) match exactly and must lie on a straight run of 6 px or more; text3 glyph cores match
    within 2 levels, off any straight run, with no brighter ink within 8 px times the scale (which would make them part of a text2 or
    text1 word)."""
    import numpy as np
    from numpy.lib.stride_tricks import sliding_window_view
    hits = []
    r, g, b = img[..., 0].astype(int), img[..., 1].astype(int), img[..., 2].astype(int)
    grey = (abs(r - g) <= 1) & (abs(g - b) <= 1)
    raised = (r == RAISED[0]) & (g == RAISED[1]) & (b == RAISED[2])
    count = sliding_window_view(np.pad(raised, 1), (3, 3)).sum(axis=(2, 3))
    solid = raised & (count >= 8)
    near_solid = sliding_window_view(np.pad(solid, 2), (5, 5)).any(axis=(2, 3))
    reach = max(6, int(round(8 * scale)))
    bright_near = sliding_window_view(np.pad(r > 0x9A, reach), (2 * reach + 1, 2 * reach + 1)).any(axis=(2, 3))

    def straight(mask, n=6):
        h = sliding_window_view(np.pad(mask, ((0, 0), (0, n - 1))), (1, n)).all(axis=(2, 3))
        v = sliding_window_view(np.pad(mask, ((0, n - 1), (0, 0))), (n, 1)).all(axis=(2, 3))
        hh = sliding_window_view(np.pad(h, ((0, 0), (n - 1, 0))), (1, n)).any(axis=(2, 3))
        vv = sliding_window_view(np.pad(v, ((n - 1, 0), (0, 0))), (n, 1)).any(axis=(2, 3))
        return hh | vv

    for name, (cr, cg, cb), tol in NEVER:
        same = grey & (abs(r - cr) <= tol)
        m = same & near_solid
        if name.startswith("text3"):
            # text: glyph cores with no brighter ink within 6 px and not part of a straight 1 px edge (a text3 control
            # edge on a body is the prescribed part, 3.87:1 against 3:1)
            m &= ~bright_near & ~straight(same)
        else:
            # parts are drawn as straight runs with nothing brighter beside them; an antialiased text stem that
            # passes through the same value has its brighter core next to it
            brighter = sliding_window_view(np.pad(r > cr + 6, 1), (3, 3)).any(axis=(2, 3))
            m &= straight(same) & ~brighter
        ys, xs = np.nonzero(m)
        if len(xs):
            hits.append({"pair": name, "count": int(len(xs)), "first": [int(xs[0]), int(ys[0])]})
    return hits


def hue_scan(img, pictures=(), scale=1.0):
    """Pixels that are neither neutral nor on the danger / protect-tint hue line, outside the real renders the board
    shows as content (their colour is the picture's, not the interface's). Returns counts by hue band."""
    import numpy as np
    a = img.astype(int).copy()
    for p in pictures:
        x0, y0 = max(0, int(p["x"] * scale) - 1), max(0, int(p["y"] * scale) - 1)
        x1, y1 = int((p["x"] + p["w"]) * scale) + 2, int((p["y"] + p["h"]) * scale) + 2
        a[y0:y1, x0:x1] = 0
    mx, mn = a.max(axis=2), a.min(axis=2)
    chroma = mx - mn
    coloured = chroma > 6
    if not coloured.any():
        return {"coloured": 0, "outside_allowed": 0}
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    hue = np.zeros(chroma.shape)
    c = np.where(chroma == 0, 1, chroma)
    hr = ((g - b) / c) % 6
    hg = (b - r) / c + 2
    hb = (r - g) / c + 4
    hue = np.where(mx == r, hr, np.where(mx == g, hg, hb)) * 60
    # danger #F08C72 is 12.7 degrees, the protect tint #E0694E 10.5 degrees; antialiasing keeps the hue
    allowed = coloured & (((hue >= 0) & (hue <= 22)) | (hue >= 352))
    bad = coloured & ~allowed
    blue = bad & (hue >= 190) & (hue <= 250)
    lime = bad & (hue >= 65) & (hue <= 110)
    return {"coloured": int(coloured.sum()), "outside_allowed": int(bad.sum()), "blue": int(blue.sum()),
            "lime": int(lime.sum())}


def glyph_checks(img, glyphs, scale):
    """Each glyph box must hold only its ground and its ink (no in-between values, so every stroke sits on whole device
    pixels); a glyph marked symmetric must equal its mirror within its own ink bounds."""
    import numpy as np
    out = []
    for gl in glyphs:
        x0, y0 = int(round(gl["x"] * scale)), int(round(gl["y"] * scale))
        x1, y1 = int(round((gl["x"] + gl["w"]) * scale)), int(round((gl["y"] + gl["h"]) * scale))
        box = img[y0:y1, x0:x1].astype(int)
        ground, ink = np.array(hex_rgb(gl["ground"])), np.array(hex_rgb(gl["ink"]))
        is_ground = (np.abs(box - ground).max(axis=2) == 0)
        is_ink = (np.abs(box - ink).max(axis=2) == 0)
        other = int((~(is_ground | is_ink)).sum())
        mirrored = None
        if gl.get("symmetric"):
            ys, xs = np.nonzero(is_ink)
            if len(xs):
                m = is_ink[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
                flip = m[:, ::-1] if gl["symmetric"] == "h" else m[::-1, :]
                mirrored = int((m != flip).sum())
        out.append({"glyph": gl["name"], "where": gl["where"], "ink": gl["ink"], "ground": gl["ground"],
                    "box_px": [x1 - x0, y1 - y0], "ink_px": int(is_ink.sum()), "other_px": other,
                    "symmetric": gl.get("symmetric") or "", "mirror_diff_px": mirrored,
                    "pass": other == 0 and (mirrored in (None, 0)) and int(is_ink.sum()) > 0})
    return out


def glyph_mask(img, gl, scale):
    import numpy as np
    x0, y0 = int(round(gl["x"] * scale)), int(round(gl["y"] * scale))
    x1, y1 = int(round((gl["x"] + gl["w"]) * scale)), int(round((gl["y"] + gl["h"]) * scale))
    box = img[y0:y1, x0:x1].astype(int)
    m = np.abs(box - np.array(hex_rgb(gl["ink"]))).max(axis=2) == 0
    ys, xs = np.nonzero(m)
    return m[ys.min():ys.max() + 1, xs.min():xs.max() + 1] if len(xs) else m


def twin_checks(img, glyphs, twins, scale):
    """Form checks that can fail: a chevron must equal its rotated twin pixel for pixel (a wedge has
    twice the ink of the stroke it should be), mirrored pairs must be mirrors, and the dots of more must be equal in
    size and spacing."""
    import numpy as np
    base = {g["name"]: g for g in glyphs if g["ink"] == "#EDEDED" and g["ground"] == "#202020"}
    out = []
    for a, b, how in twins:
        if a not in base or b not in base:
            continue
        ma, mb = glyph_mask(img, base[a], scale), glyph_mask(img, base[b], scale)
        mb2 = mb.T if how == "transpose" else mb[:, ::-1]
        same = ma.shape == mb2.shape and bool((ma == mb2).all())
        out.append({"pair": f"{a} = {how}({b})", "ink": [int(ma.sum()), int(mb.sum())], "shape": [list(ma.shape), list(mb2.shape)], "pass": same})
    if "more" in base:
        m = glyph_mask(img, base["more"], scale)
        cols = m.any(axis=0)
        runs, gaps, x, n = [], [], 0, len(cols)
        while x < n:
            start = x
            while x < n and cols[x] == cols[start]:
                x += 1
            (runs if cols[start] else gaps).append(x - start)
        rows = int(m.any(axis=1).sum())
        out.append({"pair": "more: three equal dots, equal gaps", "runs": runs, "gaps": gaps, "rows": rows,
                    "pass": len(runs) == 3 and len(set(runs)) == 1 and len(set(gaps)) == 1 and rows == runs[0]})
    return out


def zoom_sheet(img, glyphs, scale, path, factor=8, per_row=8):
    """The text1-on-panel glyphs enlarged 8x, nearest neighbour, with the device-pixel grid drawn between pixels."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    chosen = [g for g in glyphs if g["ink"] == "#EDEDED" and g["ground"] == "#202020"]
    if not chosen:
        return None
    font = ImageFont.truetype(str(APP / "ui" / "qml" / "creative" / "fonts" / "InstrumentSans-Regular.ttf"), 13)
    side = int(round(chosen[0]["w"] * scale)) * factor
    cell_w, cell_h = side + 24, side + 40
    rows = (len(chosen) + per_row - 1) // per_row
    sheet = Image.new("RGB", (per_row * cell_w + 24, rows * cell_h + 56), (0x16, 0x16, 0x16))
    d = ImageDraw.Draw(sheet)
    d.text((24, 16), f"Glyphs at {int(round(scale * 100))} %, one device pixel per square (enlarged {factor}x, nearest neighbour)",
           fill=(0xB3, 0xB3, 0xB3), font=font)
    for i, gl in enumerate(chosen):
        x0, y0 = int(round(gl["x"] * scale)), int(round(gl["y"] * scale))
        n = int(round(gl["w"] * scale))
        crop = Image.fromarray(np.ascontiguousarray(img[y0:y0 + n, x0:x0 + n])).resize((n * factor, n * factor), Image.NEAREST)
        cx, cy = 24 + (i % per_row) * cell_w, 48 + (i // per_row) * cell_h
        sheet.paste(crop, (cx, cy))
        for k in range(n + 1):
            d.line([(cx + k * factor, cy), (cx + k * factor, cy + n * factor)], fill=(0x30, 0x30, 0x30))
            d.line([(cx, cy + k * factor), (cx + n * factor, cy + k * factor)], fill=(0x30, 0x30, 0x30))
        d.text((cx, cy + n * factor + 6), gl["name"], fill=(0x94, 0x94, 0x94), font=font)
    sheet.save(path)
    return path


SHADOW_SPEC = ((2, 4, 0.30), (12, 32, 0.40))   # Y offset, blur, alpha (CSS terms; sigma = blur / 2)


def shadow_report(img, probe, scale, out_dir, pct):
    """
    computed exactly (two Gaussian edge profiles), and write a side-by-side picture with a reference drawn in Pillow."""
    import math
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    def phi(z):
        return 0.5 * (1 + math.erf(z / math.sqrt(2)))

    ground = np.array(hex_rgb(probe["ground"]), dtype=float)
    x, y, w, h = (probe[k] * scale for k in ("x", "y", "w", "h"))

    def reference(t_logical, dy_sign):
        keep = 1.0
        for dy, blur, alpha in SHADOW_SPEC:
            sigma = blur / 2
            d = t_logical - (dy if dy_sign else 0)
            keep *= 1 - alpha * phi(-d / sigma)
        return ground * keep

    below, right = [], []
    cx, cy = int(x + w / 2), int(y + h / 2)
    for k in range(1, int(56 * scale)):   # from the first device pixel clear of the float's antialiased edge
        t = (k + 0.5) / scale
        py = int(y + h) + k
        px = int(x + w) + k
        if py < img.shape[0]:
            below.append({"t": round(t, 2), "measured": int(img[py, cx][0]), "reference": round(float(reference(t, True)[0]), 1)})
        if px < img.shape[1]:
            right.append({"t": round(t, 2), "measured": int(img[cy, px][0]), "reference": round(float(reference(t, False)[0]), 1)})
    worst = max([abs(p["measured"] - p["reference"]) for p in below + right] or [0])

    pad = int(64 * scale)
    crop = img[max(0, int(y) - pad):int(y + h) + pad, max(0, int(x) - pad):int(x + w) + pad]
    ch, cw = crop.shape[:2]
    yy, xx = np.mgrid[0:ch, 0:cw].astype(float)
    bx0, by0 = (x - max(0, int(x) - pad)), (y - max(0, int(y) - pad))
    keep = np.ones((ch, cw))
    for dy, blur, alpha in SHADOW_SPEC:
        sd = (blur / 2) * scale
        erf = np.vectorize(math.erf)
        fx = 0.5 * (erf((xx + 0.5 - bx0) / (sd * math.sqrt(2))) - erf((xx + 0.5 - bx0 - w) / (sd * math.sqrt(2))))
        fy = 0.5 * (erf((yy + 0.5 - by0 - dy * scale) / (sd * math.sqrt(2))) - erf((yy + 0.5 - by0 - dy * scale - h) / (sd * math.sqrt(2))))
        keep *= 1 - alpha * fx * fy
    ref = (ground[None, None, :] * keep[..., None]).clip(0, 255).astype("uint8")
    ref_img = Image.fromarray(ref)
    dr = ImageDraw.Draw(ref_img)
    dr.rounded_rectangle([bx0, by0, bx0 + w - 1, by0 + h - 1], radius=int(round(probe.get("radius", 8) * scale)),
                         fill=(0x26, 0x26, 0x26), outline=(0x3C, 0x3C, 0x3C), width=max(1, int(scale)))
    font = ImageFont.truetype(str(APP / "ui" / "qml" / "creative" / "fonts" / "InstrumentSans-Regular.ttf"), 13)
    sheet = Image.new("RGB", (cw * 2 + 72, ch + 64), tuple(int(v) for v in ground))
    sd = ImageDraw.Draw(sheet)
    sheet.paste(Image.fromarray(np.ascontiguousarray(crop)), (24, 48))
    sheet.paste(ref_img, (48 + cw, 48))
    sd.text((24, 16), "The app's float (AeShadow)", fill=(0xB3, 0xB3, 0xB3), font=font)
    sd.text((48 + cw, 16), "Reference: drawn exactly (Pillow, erf)", fill=(0xB3, 0xB3, 0xB3), font=font)
    name = f"shadow-reference-{pct}.png"
    sheet.save(out_dir / name)
    return {"spec": "0 2 4 at 30 %, 0 12 32 at 40 %", "ground": probe["ground"], "worst_level_diff": round(worst, 1),
            "below": below[::max(1, len(below) // 28)], "right": right[::max(1, len(right) // 28)], "png": name}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--boards", default="")
    parser.add_argument("--fontdir", type=Path)
    parser.add_argument("--reduce-motion", action="store_true")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--settle", type=float, default=0.6)
    parser.add_argument("--images", default="", help="comma-separated renders the boards show as real content")
    parser.add_argument("--reference", default="", help="a reference screenshot for the montage board (kept out of SRC)")
    args = parser.parse_args(argv)

    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["QT_QUICK_BACKEND"] = "software"
    os.environ["QSG_RENDER_LOOP"] = "basic"
    os.environ["QT_SCALE_FACTOR"] = repr(args.scale)
    os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
    empty = None
    if args.fontdir:
        os.environ["QT_QPA_FONTDIR"] = str(args.fontdir)
    else:
        empty = tempfile.TemporaryDirectory(prefix="ae-no-fonts-")
        os.environ["QT_QPA_FONTDIR"] = empty.name
    os.environ["AE_REDUCE_MOTION"] = "1" if args.reduce_motion else "0"
    below_normal_priority()
    sys.path.insert(0, str(APP))

    from PySide6.QtCore import QEventLoop, QMetaObject, QTimer, QUrl, qInstallMessageHandler
    from PySide6.QtGui import QFontDatabase, QGuiApplication
    from PySide6.QtQuick import QQuickView

    from host import fonts

    messages = []
    qInstallMessageHandler(lambda kind, context, message: messages.append((int(kind), message)))
    app = QGuiApplication([sys.argv[0]])
    families = fonts.register(APP / "ui" / "qml" / "creative" / "fonts")
    names = [b for b in (args.boards.split(",") if args.boards else BOARDS) if b]
    pct = int(round(args.scale * 100))
    if not args.smoke:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / f"fonts-{pct}.json").write_text(json.dumps({
            "scale": args.scale, "font_folder_empty": empty is not None,
            "families_visible_to_qt": QFontDatabase.families(), "registered": families}, indent=2), encoding="utf-8")

    def settle(seconds):
        loop = QEventLoop()
        QTimer.singleShot(int(seconds * 1000), loop.quit)
        loop.exec()

    failures = 0
    for name in names:
        source = BOARD_DIR / f"{name}.qml"
        if not source.exists():
            print(f"{name}: no board file", file=sys.stderr)
            failures += 1
            continue
        start = len(messages)
        view = QQuickView()
        view.setColor("#161616")
        view.setResizeMode(QQuickView.SizeViewToRootObject)
        ctx = view.rootContext()
        ctx.setContextProperty("aeFontFamilies", families)
        ctx.setContextProperty("aeReduceMotion", args.reduce_motion)
        ctx.setContextProperty("boardScale", args.scale)
        ctx.setContextProperty("boardImages", [QUrl.fromLocalFile(p).toString() for p in args.images.split(",") if p])
        ctx.setContextProperty("boardReference", QUrl.fromLocalFile(args.reference).toString() if args.reference else "")
        ctx.setContextProperty("boardMeasured", {})
        # the engine's own labels: every protect list and Look line on the boards comes from engine/controls.py
        ctx.setContextProperty("boardEngine", engine_labels())
        ctx.setContextProperty("boardFonts", "none: an empty font folder" if empty else "the folder " + Path(args.fontdir).name)
        view.setSource(QUrl.fromLocalFile(str(source)))
        root = view.rootObject()
        if root is None:
            print(f"{name}: did not load: " + " | ".join(m for _, m in messages[start:]), file=sys.stderr)
            failures += 1
            continue
        view.show()
        settle(args.settle)
        view.resize(int(root.width()), int(root.height()))
        settle(0.25)
        warnings = [m for k, m in messages[start:] if k in (1, 2, 3)]
        if warnings:
            print(f"{name}: QML warnings:\n  " + "\n  ".join(warnings), file=sys.stderr)
            failures += 1
        if args.smoke:
            print(f"{name}: loaded, {len(warnings)} warnings")
            view.close()
            view.deleteLater()
            continue
        # version 7: wait until no tooltip is pending or mid-fade and nothing is drawn between
        # transparent and opaque; a board that never settles fails (v6 captured hover tooltips at a fixed 0.85 s,
        # some of them mid-fade). Every check reads the picture that is saved: a board that prints its measured
        # ratios is drawn again, settled again and collected again before its checks run (v6 checked its first picture
        # and saved its second)
        import numpy as np
        from PIL import Image
        png = args.out / f"{name}-{pct}.png"

        def capture():
            pending, waited_s = [], 0.0
            if root.metaObject().indexOfMethod("checkSettled()") >= 0:
                while True:
                    QMetaObject.invokeMethod(root, "checkSettled")
                    try:
                        pending = json.loads(root.property("settledInfo") or "[]")
                    except ValueError:
                        pending = []
                    if not pending or waited_s >= 8.0:
                        break
                    settle(0.1)
                    waited_s += 0.1
                settle(0.15)
                # once more after the scene has drawn: anything the last frames moved finds its device pixels again
                QMetaObject.invokeMethod(root, "checkSettled")
                settle(0.15)
            shot = view.grabWindow()
            shot.save(str(png))
            got = {}
            if root.metaObject().indexOfMethod("collect()") >= 0:
                QMetaObject.invokeMethod(root, "collect")
                try:
                    got = json.loads(root.property("collected") or "{}")
                except ValueError:
                    got = {}
            return shot, got, np.asarray(Image.open(png).convert("RGB")), pending, waited_s

        image, collected, arr, unsettled, waited = capture()
        # the device-pixel scale is the one Qt draws with (QT_SCALE_FACTOR). v6 divided the picture's width by the
        # board's, which a rounded picture width pulls under 1.25 by about 0.02 %, a third of a pixel on the right of a
        # wide board, so a box read from the census could miss its own pixels by one
        dsc = args.scale
        measured = measure_samples(arr, collected.get("samples", []), dsc)
        if measured:
            # second pass: the board prints the ratios measured from its own first picture, and that picture is the one
            # saved and checked
            ctx.setContextProperty("boardMeasured", {m["key"]: "%.2f" % m["measured"] for m in measured})
            settle(0.3)
            image, collected, arr, unsettled, waited2 = capture()
            waited += waited2
            measured = measure_samples(arr, collected.get("samples", []), dsc)
        sc = dsc
        census = census_measure(arr, collected.get("census", []), sc)
        overlaps = overlap_checks(collected.get("boxes", []), collected.get("floats", []), sc, collected.get("controls", []))
        states = state_checks(collected.get("states", []))
        parts = part_checks(arr, collected.get("parts", []), sc)
        containment = collected.get("containment", [])
        labels_cut = collected.get("labelsCut", [])
        rules = collected.get("rules", [])
        said = said_checks(collected.get("said", []))
        papers = ppi_checks([s for s in collected.get("strings", [])])
        columns = column_checks(collected.get("columns", []))
        steps = step_checks(arr, collected.get("steps", []), sc)
        parts_over = part_over_checks(collected.get("parts", []), collected.get("boxes", []), collected.get("pictureBoxes", []), sc)
        quotes = caption_quote_checks(collected.get("captions", []), collected.get("census", []), collected.get("strings", []))
        rings = ring_side_checks(arr, collected.get("parts", []), sc)
        v5_failing = (len(rules) + len([x for x in said if not x["pass"]]) + len([x for x in papers if not x["pass"]])
                      + len([x for x in columns if not x["pass"]]) + len([x for x in steps if not x["pass"]]) + len(parts_over))
        v7_failing = len([x for x in quotes if not x["pass"]]) + len([x for x in rings if not x["pass"]]) + len(unsettled)
        report = {"board": name, "scale": args.scale, "png": png.name, "size": [image.width(), image.height()],
                  "census": census, "census_failing": [c for c in census if not c["pass"]],
                  "census_truncated": [c for c in census if c.get("truncated")],
                  "overlaps": overlaps, "containment": containment, "states": states,
                  "states_failing": [x for x in states if not x["pass"]], "parts": parts,
                  "parts_failing": [x for x in parts if not x["pass"]], "labels_cut": labels_cut,
                  "rules": rules, "said": said, "said_failing": [x for x in said if not x["pass"]], "paper": papers,
                  "paper_failing": [x for x in papers if not x["pass"]], "columns": columns,
                  "columns_failing": [x for x in columns if not x["pass"]], "steps": steps,
                  "steps_failing": [x for x in steps if not x["pass"]], "parts_over": parts_over,
                  "caption_quotes": quotes, "caption_quotes_failing": [x for x in quotes if not x["pass"]],
                  "rings": rings, "rings_failing": [x for x in rings if not x["pass"]],
                  "unsettled_at_capture": unsettled, "settle_wait_s": round(waited, 1),
                  "captions": collected.get("captions", []),
                  "cells": collected.get("cells", []),
                  "census_counts": {"words": sum(1 for c in census if c["kind"] == "text"), "glyphs": sum(1 for c in census if c["kind"] == "glyph"),
                                    "overlay": sum(1 for c in census if (c.get("where") or "").startswith("overlay"))},
                  "checks_failing": len([c for c in census if not c["pass"]]) + len(overlaps) + len(containment)
                                    + len([x for x in states if not x["pass"]]) + len([x for x in parts if not x["pass"]]) + len(labels_cut)
                                    + v5_failing + v7_failing,
                  "logical": [root.width(), root.height()], "samples": measured,
                  "never_draw": never_draw(arr, dsc), "hue": hue_scan(arr, collected.get("pictures", []), dsc)
                  if collected.get("hueScan", True) else "excluded", "pictures_excluded": len(collected.get("pictures", [])),
                  "strings": collected.get("strings", []), "notes": collected.get("notes", "")}
        if collected.get("glyphs"):
            report["glyphs"] = glyph_checks(arr, collected["glyphs"], dsc)
            report["twins"] = twin_checks(arr, collected["glyphs"], collected.get("twins", []), dsc)
            zoomed = zoom_sheet(arr, collected["glyphs"], dsc, args.out / f"{name}-zoom-{pct}.png")
            report["zoom_png"] = Path(zoomed).name if zoomed else None
        if collected.get("zoom"):
            from PIL import Image as PILImage
            big = PILImage.open(png)
            big = big.resize((big.width * collected["zoom"], big.height * collected["zoom"]), PILImage.NEAREST)
            big.save(args.out / f"{name}-zoom-{pct}.png")
            report["zoom_png"] = f"{name}-zoom-{pct}.png"
        if collected.get("shadow"):
            report["shadow"] = shadow_report(arr, collected["shadow"], dsc, args.out, pct)
        (args.out / f"measure-{name}-{pct}.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
        bad = [s for s in measured if not s["pass"]]
        print(f"{name}: census {len(census)} ({sum(1 for c in census if c['kind'] == 'text')} words, "
              f"{sum(1 for c in census if c['kind'] == 'glyph')} glyphs), {len(report['census_failing'])} failing, "
              f"{len(report['census_truncated'])} cut")
        for c in report["census_failing"][:12]:
            print(f"  FAIL {c['problems']} {c['where']} | {c['text']!r} {c['declared']} on {c.get('ground')} = {c.get('measured')}")
        print(f"{name}: overlaps {len(overlaps)}, containment {len(containment)}, states {len(states)} "
              f"({len(report['states_failing'])} failing), parts {len(parts)} ({len(report['parts_failing'])} failing), "
              f"labels cut {len(labels_cut)}; checks failing {report['checks_failing']}")
        for o in overlaps[:8]:
            print(f"  OVERLAP {o['where']} | {o['a']!r} / {o['b']!r} at {o['box']}")
        for o in containment[:8]:
            print(f"  OUTSIDE {o['where']} | {o['what']} outside {o['holder']} {o['box']} in {o['holderBox']}")
        for o in report["states_failing"][:8]:
            print(f"  STATE {o['problems']} {o['where']} | {o['what']} {o['kind']} {o['words']!r}")
        for o in report["parts_failing"][:8]:
            print(f"  PART {o['where']} | {o['part']} {o['colour']} on {o.get('grounds')} = {o.get('measured')} drawn {o.get('drawn_px')}")
        for o in labels_cut[:4]:
            print(f"  LABEL CUT {o['where']} | {o['text']!r}")
        print(f"{name}: rules {len(rules)}, said {len(said)} ({len(report['said_failing'])} failing), paper {len(papers)} "
              f"({len(report['paper_failing'])} failing), columns {len(columns)} ({len(report['columns_failing'])} failing), "
              f"steps {len(steps)} ({len(report['steps_failing'])} failing)")
        for o in rules[:8]:
            print(f"  RULE {o['where']} | {o['what']}: {o['rule']}")
        for o in report["said_failing"][:8]:
            print(f"  SAID {o['problems']} {o['text']!r} at {o['where']}")
        for o in report["paper_failing"][:4]:
            print(f"  PAPER {o['where']} | {o['text']!r} expected {o['expected']}")
        for o in report["columns_failing"][:4]:
            print(f"  COLUMN {o['where']} | {o['key']} off by {o['worst_px']} px")
        for o in report["steps_failing"][:8]:
            print(f"  STEP {o['name']} | {o['a']} against {o['b']} = {o['measured']}")
        print(f"{name}: caption quotes {len(quotes)} ({len(report['caption_quotes_failing'])} drawn nowhere), rings {len(rings)} "
              f"({len(report['rings_failing'])} uneven), unsettled at capture {len(unsettled)} (waited {waited:.1f} s)")
        for o in report["caption_quotes_failing"][:12]:
            print(f"  QUOTE NOT DRAWN {o['where']} | {o['quote']!r}")
        for o in report["rings_failing"][:12]:
            print(f"  RING {o['where']} | {o['ring']} {o['sides_px']} want {o['want_px']}")
        for o in unsettled[:8]:
            print(f"  UNSETTLED {o['where']} | {o['what']}")
        print(f"{name}: parts over words or pictures {len(parts_over)}")
        for o in parts_over[:12]:
            print(f"  PART OVER {o['where']} | {o['part']} over {o['over']!r} at {o['box']}")
        print(f"{name}: {png.name} {image.width()}x{image.height()}, {len(measured)} samples, {len(bad)} below need, "
              f"never-draw {sum(h['count'] for h in report['never_draw'])}, hue {report['hue']}")
        view.close()
        view.deleteLater()
    if empty:
        empty.cleanup()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
