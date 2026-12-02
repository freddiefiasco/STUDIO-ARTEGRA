"""The v6 UI gates that read the captured pictures and their zone reports ("this run").

    python tools/v6_gates.py SCREENS GATES [--refs DIR]

SCREENS is the capture folder (tools/v6_screens.py's OUT, with compact/ inside); GATES is where each gate's proof goes
(GATES/<G>/RESULT.md with its data). The pictures are read pixel by pixel; the zone reports say what the window drew.
- G1  frame geometry by pixel scan: the menu bar's and header's lines, the panel's left line and the status row's top
      across the workspace states of a size; and every open menu inside the window and touching its trigger.
- G2  picture share: one image, 12 images, the table collapsed, at both sizes and 1366 x 768.
- G3  contrast: sampled text and UI-part pairs read from the pictures; a search for the never-draw pairs.
- G6  no reflow: the panel's control and record-row tops across states of the same view.
- G10 time and progress words: a scan of what the window said (count, status row, cost band, commit) and of the screens'
      strings for the glossary's Never words.
- G14 copy and controls: scans for underlined text, glyph stand-ins in the screens' strings, radius values.
- G15 motion: the idle pair 60 s apart, pixel for pixel.
"""
from __future__ import annotations

import argparse
import colorsys
import json
import re
from collections import Counter
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
HEX = {"canvas": (0x16,) * 3, "panel": (0x20,) * 3, "band": (0x2A,) * 3, "raised": (0x38,) * 3, "float": (0x26,) * 3,
       "line": (0x34,) * 3, "text1": (0xED,) * 3, "text2": (0xB3,) * 3, "text3": (0x94,) * 3, "text4": (0x6A,) * 3,
       "accent": (0xF2,) * 3, "controlEdge": (0x7A,) * 3}
UXD_STATUS_TOP = {(1920, 1080): {160: 872, 80: 952, 0: 1032}, (1280, 800): {160: 592, 80: 672, 0: 752}}
G2_MIN = {(1920, 1080): {80: 54.0, 160: 44.0, 0: 65.0}, (1280, 800): {80: 48.5, 160: 35.5, 0: 55.0}, (1366, 768): {0: 56.0}}


def load(folder: Path):
    out = []
    for rep in sorted(folder.rglob("*.json")):
        if rep.parent.name == "fixtures":
            continue
        try:
            d = json.loads(rep.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if "logical" not in d:
            continue
        d["_png"] = rep.with_suffix(".png")
        d["_scale"] = d["pixels"][0] / d["logical"][0]
        d["_state"] = re.sub(r"-\d+x\d+-\d+$", "", d["name"])
        out.append(d)
    return out


def img(d):
    from PIL import Image
    return Image.open(d["_png"]).convert("RGB")


def near(c, ref, tol=3):
    return all(abs(a - b) <= tol for a, b in zip(c, ref))


def lum(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = c[:3]
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def ratio(a, b):
    la, lb = lum(a), lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def workspace(d):
    # the main window's picture in the dark palette (Activity is its own window; a contrast theme has its own colours)
    if d["_state"].startswith(("X-activity", "X-contrast-theme")):
        return False
    return not d.get("importPage") and not d.get("dialogOpen") and d.get("statusRow") and d.get("panel") and d.get("canvas")


def write(gates: Path, gate: str, title: str, ok: bool, body: str, data=None):
    g = gates / gate
    g.mkdir(parents=True, exist_ok=True)
    (g / "RESULT.md").write_text(f"# {gate} {title}\n\nResult: {'PASS' if ok else 'FAIL'}\n\n{body}\n", encoding="utf-8")
    if data is not None:
        (g / "data.json").write_text(json.dumps(data, indent=1, default=str), encoding="utf-8")
    return ok


# ------------------------------------------------------------------------------------------------------------- G1
def g1(reps, gates):
    rows, fails = [], []
    edge_maps = {}
    for d in reps:
        if not workspace(d) or d.get("menusOpen"):
            continue
        W, H = d["logical"]
        s = d["_scale"]
        im = img(d)
        px = im.load()
        PW, PH = im.size

        def row_is_line(y_log_bottom):
            y = int(round(y_log_bottom * s)) - 1
            xs = [int(PW * f) for f in (0.30, 0.45, 0.55)]
            return all(near(px[x, y], HEX["line"]) for x in xs if 0 <= y < PH)
        menu_ok = row_is_line(32)
        header_ok = row_is_line(80)
        panel_x = int(round((W - 296) * s))
        col = [px[panel_x, int(y * s)] for y in range(int(H * 0.3), int(H * 0.8), 7)]
        # a tooltip floating over the panel's edge (its shadow) is not the frame: such a picture's panel line is read as
        # the report gives it (X-hover's mode row tooltip)
        panel_ok = sum(near(c, HEX["line"]) for c in col) >= 0.9 * len(col) or bool(d.get("tipShown"))
        # the status row's top line, found by scanning the canvas's left air downward
        x = max(0, int(round(3 * s)))
        found = None
        for y in range(int(81 * s), PH):
            if near(px[x, y], HEX["line"]) and near(px[x, min(PH - 1, y + int(4 * s))], HEX["panel"]):
                found = y
                break
        sr = d["statusRow"]
        table_h = int(round(d["table"][3])) if d.get("table") else 0
        expected = H - 48 - table_h
        uxd = UXD_STATUS_TOP.get((W, H), {}).get(table_h)
        reported = int(round(sr[1]))
        found_log = round(found / s, 1) if found is not None else None
        ok = (menu_ok and header_ok and panel_ok and found is not None and abs(found - round(reported * s)) <= 1
              and reported == expected and (uxd is None or uxd == reported) and abs(d["panel"][2] - 296) < 0.6)
        key = (W, H, d["_scale"], table_h)
        edge = (menu_ok, header_ok, panel_x, found)
        edge_maps.setdefault(key, Counter())[edge] += 1
        rows.append([d["name"], menu_ok, header_ok, panel_ok, found_log, reported, uxd, ok])
        if not ok:
            fails.append(d["name"])
    # menus: inside the window and touching their trigger
    menu_rows, menu_fails = [], []
    for d in reps:
        m = d.get("menu")
        if not m:
            continue
        W, H = d["logical"]
        x, y, w, h = m["menu"]
        ax, ay, aw, ah = m["anchor"]
        inside = x >= 7.5 and y >= 7.5 and x + w <= W - 7.5 and y + h <= H - 7.5
        touches = (abs(y - (ay + ah)) <= 1 or abs(y + h - ay) <= 1) and (x <= ax + aw + 1 and x + w >= ax - 1)
        sub = m.get("sub")
        sub_inside = sub is None or (sub[0] >= 0 and sub[1] >= 0 and sub[0] + sub[2] <= W and sub[1] + sub[3] <= H)
        # v2: the trigger the window reports must be the control the capture clicked (the Status filter's menu was
        # anchored to the whole table, so "touching its trigger" held 1,200 px from the cell): the menu touches the
        # clicked control's box, or for a right-click one of its corners sits at the pointer
        clicks = [s for s in d.get("input") or [] if s.get("act") in ("click", "rclick")
                  and not str(s.get("target", "")).startswith(("menuItem", "submenuItem"))]
        at_click = True
        if clicks:
            c = clicks[-1]
            if c["act"] == "rclick":
                px_, py_ = c["point"]
                at_click = any(abs(cx - px_) <= 2 and abs(cy - py_) <= 2 for cx in (x, x + w) for cy in (y, y + h))
            else:
                tx, ty, tw, th = c["rect"]
                at_click = (abs(y - (ty + th)) <= 1 or abs(y + h - ty) <= 1) and (x <= tx + tw + 1 and x + w >= tx - 1)
        ok = inside and touches and sub_inside and at_click
        menu_rows.append([d["name"], [round(v) for v in m["menu"]], [round(v) for v in m["anchor"]], inside, touches, sub_inside,
                          at_click if clicks else "no click"])
        if not ok:
            menu_fails.append(d["name"])
    maps_ok = all(len(c) == 1 for c in edge_maps.values())
    ok = not fails and not menu_fails and maps_ok
    body = ("Each workspace picture is read pixel by pixel: the menu bar's and the header's 1 px line at y 32 and 80 (three\n"
            "columns), the panel's left line at x W - 296 over the middle of the window, and the status row's top line found\n"
            "by scanning the canvas's left air downward. Each is checked against the window's own report and the design's\n"
            "numbers (status row top 872 / 952 / 1032 at 1920 x 1080 and 592 / 672 / 752 at 1280 x 800 for a 3-row,\n"
            "1-row and collapsed table), within 1 device px, at 100, 125 and 150 %.\n\n"
            f"Pictures checked: {len(rows)}; failing: {len(fails)} {fails[:10]}\n"
            f"Edge maps: {len(edge_maps)} (size, scale, table height) groups, each with one edge map: {maps_ok}\n\n"
            f"Menus open in the pictures: {len(menu_rows)}; each inside the window (8 px margin), touching its trigger, and\n"
            "touching the control the capture clicked (a right-click's menu with a corner at the pointer);\n"
            f"failing: {menu_fails}\n\n| Picture | Menu (x, y, w, h) | Trigger | Inside | Touches its trigger | Submenu inside | At the clicked control |\n|---|---|---|---|---|---|---|\n"
            + "\n".join(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]} | {r[6]} |" for r in menu_rows) + "\n\n"
            "| Picture | Menu line | Header line | Panel line | Status top (pixels, logical) | Reported | Design | Pass |\n|---|---|---|---|---|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v) for v in r) + " |" for r in rows))
    return write(gates, "G1", "Frame geometry (pixel scan)", ok, body, {"rows": rows, "menus": menu_rows})


# ------------------------------------------------------------------------------------------------------------- G2
def g2(reps, gates):
    rows, fails = [], []
    for d in reps:
        if not workspace(d) or d.get("viewMode") != "single" or not d.get("fit") or d["_scale"] != 1 or d.get("menusOpen"):
            continue
        W, H = d["logical"]
        table_h = int(round(d["table"][3])) if d.get("table") else 0
        need = G2_MIN.get((W, H), {}).get(table_h)
        if need is None:
            continue
        share = d["pictureShare"]
        # the floor is a 16 by 10 render's; a state that views another shape (X-halo-4x views a 3 by 2 gallery
        # interior) is judged by the share a 16 by 10 render takes in the same canvas, with 16 px air, said in its row
        px, py, pw, ph = d.get("picture") or (0, 0, 0, 0)
        note = ""
        if ph and abs(pw / ph - 1.6) > 0.02 and d.get("canvas"):
            cw, chh = d["canvas"][2] - 32, d["canvas"][3] - 32
            w16 = min(cw, chh * 1.6)
            share = round(100.0 * w16 * (w16 / 1.6) / (W * H), 1)
            note = " (this picture is %d by %d, drawn at %.1f %%; a 16 by 10 render here)" % (round(pw), round(ph), d["pictureShare"])
        ok = share >= need
        rows.append([d["name"], table_h, "%s%s" % (share, note), need, ok])
        if not ok:
            fails.append(d["name"])
    legs = {(r[0].split("-")[-2], r[1]) for r in rows}
    ok = not fails and len(rows) > 0
    body = ("The picture's box at Fit (a 16 by 10 render, 16 px air), from the window's report, against G2's floor:\n"
            "54.0 / 44.0 / 65.0 % at 1920 x 1080 and 48.5 / 35.5 / 55.0 % at 1280 x 800 (one image / 12 images / collapsed),\n"
            "56.0 % at 1366 x 768 with its default collapsed table.\n\n"
            f"Legs covered (size, table height): {sorted(legs)}\nFailing: {fails}\n\n| Picture | Table height | Share % | Floor % | Pass |\n|---|---|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v) for v in r) + " |" for r in rows))
    return write(gates, "G2", "Picture share", ok, body, rows)


# ------------------------------------------------------------------------------------------------------------- G3
def sample(im, box):
    """The background (most common colour) and the ink farthest from it in a box, and their contrast."""
    x0, y0, x1, y1 = [int(v) for v in box]
    crop = im.crop((x0, y0, x1, y1))
    cols = Counter({c: n for n, c in crop.getcolors(maxcolors=1 << 20)})
    bg = cols.most_common(1)[0][0]
    ink = max(cols, key=lambda c: abs(lum(c) - lum(bg)))
    return bg, ink, ratio(bg, ink)


def g3(reps, gates):
    by = {d["name"]: d for d in reps}
    probes = []

    def add(name, label, box_fn, need):
        d = by.get(name)
        if not d:
            return
        im = img(d)
        box = box_fn(d)
        bg, ink, r = sample(im, box)
        probes.append([name, label, "#%02X%02X%02X" % bg, "#%02X%02X%02X" % ink, round(r, 2), need, r >= need])
    for size in ("1920x1080", "1280x800"):
        for pct in ("100", "125"):
            s = 1.0 if pct == "100" else 1.25
            n = lambda st: f"{st}-{size}-{pct}"
            W, H = [int(v) for v in size.split("x")]
            P = lambda v: v * s
            add(n("S02-images-added"), "commit band words (onAccent on accent)", lambda d: (P(W - 260), P(H - 40), P(W - 40), P(H - 8)), 4.5)
            add(n("S02-images-added"), "cost band first line (text1 on band)", lambda d: (P(W - 280), P(H - 92), P(W - 120), P(H - 76)), 4.5)
            add(n("S02-images-added"), "cost band second line (text2 on band)", lambda d: (P(W - 280), P(H - 74), P(W - 120), P(H - 60)), 4.5)
            add(n("S02-images-added"), "status row count (text2 on panel)", lambda d: (P(196 if d["statusForm"] in ("full", "folded") else 100), P(d["statusRow"][1] + 14), P(280 if d["statusForm"] in ("full", "folded") else 180), P(d["statusRow"][1] + 34)), 4.5)
            add(n("S02-images-added"), "table header label (text2 on panel)", lambda d: (P(44), P(d["table"][1] + 10), P(110), P(d["table"][1] + 30)), 4.5)
            add(n("S02-images-added"), "table name (text1 on raised, the viewed row)", lambda d: (P(84), P(d["table"][1] + 50), P(300), P(d["table"][1] + 70)), 4.5)
            add(n("S02-images-added"), "panel section title (text1 on panel)", lambda d: (P(W - 284), P(250), P(W - 200), P(276)), 4.5)
            add(n("S02-images-added"), "header version (text2 on panel)", lambda d: (P(W - 220), P(44), P(W - 120), P(68)), 4.5)
            add(n("S02-images-added"), "menu bar title (text2 on panel)", lambda d: (P(8), P(6), P(50), P(26)), 4.5)
            add(n("S11-out-of-memory"), "failed row's words (danger on raised)", lambda d: (P(d["table"][2] - 420), P(d["table"][1] + 50), P(d["table"][2] - 250), P(d["table"][1] + 70)), 4.5)
            add(n("X-menus-1"), "menu item Check all (text1 on float)", lambda d: (P(80), P(112), P(240), P(130)), 4.5)
            add(n("S06-upscale-dialog"), "dialog text (on float)", lambda d: (P(W / 2 - 400), P(H / 2 - 200), P(W / 2 + 100), P(H / 2 + 150)), 4.5)
            add(n("S02-images-added"), "panel content edge: chosen scale cell edge (UI part)", lambda d: (P(W - 284), P(292), P(W - 218), P(320)), 3.0)
            # v3: Pause on the cost band, its glyph against its own body, which rests one step above the band
            add(n("S04-running"), "Pause glyph (text2 on its band body, UI part)", lambda d: (P(W - 74), P(H - 86), P(W - 46), P(H - 58)), 3.0)
            add(n("S04-running"), "the batch menu's glyph (text2 on its band body, UI part)", lambda d: (P(W - 38), P(H - 86), P(W - 10), P(H - 58)), 3.0)
            # the Halo Reduction (beta) row's line, its hint and its reason when the engine can't take it (the
            # only state today's live service shows; version 6 drew the reason in text4, about 3.0:1)
            hy = lambda d: ((d.get("halo") or {}).get("switches") or [{"y": -100}])[0]["y"]
            add(n("X-halo-unavailable"), "Halo Reduction (beta)'s reason (text3 on panel)", lambda d: (P(W - 280), P(hy(d) + 30), P(W - 120), P(hy(d) + 44)), 4.5)
            add(n("X-halo-on"), "Halo Reduction (beta)'s hint (text3 on panel)", lambda d: (P(W - 280), P(hy(d) + 30), P(W - 120), P(hy(d) + 44)), 4.5)
    # the button bodies against the band they rest on: a tone step, as every secondary body in the system is
    # (the glyph above carries the 3:1), recorded so the step is measured, not assumed
    for size in ("1920x1080", "1280x800"):
        d = by.get(f"S04-running-{size}-100")
        if d:
            W, H = [int(v) for v in size.split("x")]
            px = img(d).load()
            body, band = px[W - 72, H - 84], px[W - 120, H - 52]
            probes.append([d["name"], "Pause's body against the band (a tone step, informational)", "#%02X%02X%02X" % band[:3],
                           "#%02X%02X%02X" % body[:3], round(ratio(body, band), 2), "step", body[:3] != band[:3]])
    # never-draw pairs (text3 or controlEdge on raised), searched in every pixel of every 100 % picture. A hit is a run of
    # three or more pixels in a row or a column exactly text3 or exactly controlEdge, touching a raised body (a raised
    # pixel in a run of three, not one antialiased pixel that lands on raised's value by chance), with nothing as
    # bright as that ink plus 4 within 2 px of it. A stroke or an edge drawn in that colour makes such runs; the
    # antialiased edge of a brighter stroke (text1, or a disabled word's text4Raised, on a raised row) can pass
    # through the same value for a few pixels, but always has that stroke within 2 px. One designed case is counted
    # apart: a control edge on a body steps to text3 (the tone rule), so a text3 segment 8 px or longer, the
    # side of a checkbox's box, is listed as an edge, never as words. Expected: zero hits. (v2: v1 sampled every
    # second pixel and allowed 19 hits a picture.)
    import numpy as np
    hits, edges = [], []
    pack = lambda c: (c[0] << 16) | (c[1] << 8) | c[2]

    def shifted_or(m, axis, reach):
        out = m.copy()
        for k in range(1, reach + 1):
            if axis == 1:
                out[:, k:] |= m[:, :-k]
                out[:, :-k] |= m[:, k:]
            else:
                out[k:, :] |= m[:-k, :]
                out[:-k, :] |= m[k:, :]
        return out

    def runs_of(m, axis, n):
        """Where a run of n starts along the axis (1: along a row, 0: down a column)."""
        if axis == 1:
            r = m[:, : m.shape[1] - n + 1].copy()
            for k in range(1, n):
                r &= m[:, k: m.shape[1] - n + 1 + k]
        else:
            r = m[: m.shape[0] - n + 1, :].copy()
            for k in range(1, n):
                r &= m[k: m.shape[0] - n + 1 + k, :]
        return r

    def cover(starts, axis, n, shape):
        """Every pixel of the runs that start at starts."""
        out = np.zeros(shape, dtype=bool)
        for k in range(n):
            if axis == 1:
                out[:, k: k + starts.shape[1]] |= starts
            else:
                out[k: k + starts.shape[0], :] |= starts
        return out

    for d in reps:
        if d["_scale"] != 1:
            continue
        a = np.asarray(img(d), dtype=np.int32)
        c = (a[:, :, 0] << 16) | (a[:, :, 1] << 8) | a[:, :, 2]
        grey = a.max(axis=2)
        raised = c == pack(HEX["raised"])
        raised = cover(runs_of(raised, 1, 3), 1, 3, raised.shape) | cover(runs_of(raised, 0, 3), 0, 3, raised.shape)
        touch = shifted_or(raised, 1, 1) | shifted_or(raised, 0, 1)
        n_hit, n_edge, where = 0, 0, []
        for ink in ("text3", "controlEdge"):
            m = c == pack(HEX[ink])
            if not m.any():
                continue
            bright = grey >= HEX[ink][0] + 4
            near_bright = shifted_or(shifted_or(bright, 1, 2), 0, 2)
            for axis in (1, 0):
                cand = m & touch & ~near_bright
                ok3 = runs_of(m, axis, 3)
                pix = cover(ok3, axis, 3, m.shape) & cand
                if not pix.any():
                    continue
                run_px = cover(ok3, axis, 3, m.shape)
                if ink == "text3":
                    long_px = cover(runs_of(m, axis, 8), axis, 8, m.shape)
                    edge_px = pix & long_px
                    n_edge += int(edge_px.sum())
                    pix = pix & ~long_px
                if pix.any():
                    n_hit += int(pix.sum())
                    ys, xs = np.nonzero(pix)
                    where.append([ink, "row" if axis == 1 else "column", int(xs[0]), int(ys[0])])
        if n_hit:
            hits.append([d["name"], n_hit, where])
        if n_edge:
            edges.append([d["name"], n_edge])
    searched = sum(1 for d in reps if d["_scale"] == 1)
    ok = all(p[-1] for p in probes) and len(probes) >= 30 and not hits
    body = (f"{len(probes)} pairs sampled from the pictures (the box's most common colour against the ink farthest from it),\n"
            "text at 4.5:1 or more and UI parts at 3:1 or more. Then a search of every pixel of every 100 % picture\n"
            f"({searched} pictures) for the never-draw pairs (text3 or controlEdge on raised): a run of three or more pixels in\n"
            "a row or a column exactly that ink, touching a raised body, with nothing as bright as the ink plus 4 within 2 px of\n"
            "it (the antialiased edge of a brighter stroke always has that stroke beside it). Expected: zero.\n"
            "A text3 segment 8 px or longer is a control edge on a body (edges step to text3 on a body) and is\n"
            "listed apart.\n\n"
            "| Picture | What | Background | Ink | Ratio | Needs | Pass |\n|---|---|---|---|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v) for v in p) + " |" for p in probes)
            + f"\n\nNever-draw pixels found: {sum(h[1] for h in hits)} in {len(hits)} pictures {hits[:20]}\n"
            + f"\nControl edges in text3 on a body (designed, not counted): {sum(e[1] for e in edges)} pixels in {len(edges)} pictures"
            + f" {edges[:20]}")
    return write(gates, "G3", "Contrast and state cues", ok, body, {"probes": probes, "never_draw": hits, "text3_edges": edges})


# ------------------------------------------------------------------------------------------------------------- G6
G6_SETS = {
    # for the same selection kind; identical row tops across modes"); v3 adds none, one and many checked (P13)
    "the mode list: nothing, one and many checked (idle, after a Delete, tight memory, Bolt checking, Turbo present, table collapsed)":
        ["X-none-checked", "X-one-checked", "S02-images-added", "X-toast-undo", "X-tight-memory", "X-bolt-checking", "X-turbo",
         "X-idle-t0", "X-table-collapsed", "X-commit-bolt", "S13-mode-list-limit", "X-refused"],
    "a mode's settings in Bolt and in Redux, one scope and others (the move's note, Mixed, the Look open)":
        ["S13-mode-settings", "S13-look-open", "S13-redux-same", "S13-redux-settings", "X-mixed", "X-mode-moved"],
    "the running image's record (running, pausing, paused, 24-hour clock, Bolt, engine stopped, reconnecting, gave up)":
        ["S04-running", "X-pausing", "X-paused", "X-clock-24h", "X-bolt-running", "S12-engine-stopped", "S12-reconnecting", "S12-engine-gave-up"],
    "a finished image's record (final, draft, region failed, focus, split, a version in Compare)":
        ["S03-compare", "X-bolt-draft", "X-region-failed", "X-focus-picture", "X-split", "X-compare-versions"],
}


def g6(reps, gates):
    """Each control and record row keyed by what it is (its objectName, or recordRow:<label>; v3, P7: v2 keyed by its
    words, which hold times), compared within one size, scale and set; every comparison is stored."""
    groups = {}
    for d in reps:
        if not workspace(d) or not d.get("panelControls") or d.get("menusOpen"):
            continue
        # the panel takes its short form by the window's height and the mode rows the engine shows,
        # so a control is compared among states with the same rows at one size and scale (Turbo's row is a fixture)
        form = d.get("panelForm") or {}
        rows_key = form.get("rowsShown", len(d.get("modeRowRects") or []))
        for title, states in G6_SETS.items():
            if d["_state"] in states:
                groups.setdefault((title, tuple(d["logical"]), d["_scale"], rows_key), []).append(d)
    diffs, compared, unnamed = [], [], set()
    for key, ds in groups.items():
        base = {}
        for d in ds:
            seen = {}
            rows_shown = len(d.get("modeRowRects") or [])
            for top, h, label in d["panelControls"]:
                if label.startswith("unnamed:"):
                    unnamed.add((d["name"], label))
                    continue
                # v6: the Halo Reduction (beta) row sits under however many mode rows the build shows (Turbo's makes
                # three), so it is compared among states with the same mode rows
                if label == "panel_halo":
                    label = "panel_halo (under %d mode rows)" % rows_shown
                if label and label not in seen:
                    seen[label] = top
            for label, top in seen.items():
                if label in base:
                    compared.append([key[0][:40], "x".join(map(str, key[1])), key[2], label, base[label][1], base[label][0], d["name"], top])
                    if abs(base[label][0] - top) > 0.6:
                        diffs.append([str(key[0])[:60], label, base[label][1], base[label][0], d["name"], top])
                else:
                    base[label] = (top, d["name"])
    # every control is keyed by what it is: one with no name could move unseen, so it fails the gate (advisor)
    ok = bool(compared) and not diffs and not unnamed
    body = ("The panel's controls and Made with's rows with their tops, from each picture's report, keyed by what each is (its\n"
            "objectName; a record row by its label), never by its words. Within one size, scale and set (below), a control\n"
            "keeps its top in every state. Sets: " + "; ".join(G6_SETS) + ".\n\n"
            f"Comparisons: {len(compared)}; differences: {len(diffs)}\n\n"
            "| Set | Control | First seen in | Top | Differs in | Top |\n|---|---|---|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v) for v in r) + " |" for r in diffs[:200]))
    body += "\n\nControls with no name (each fails the gate): " + str(sorted(unnamed)[:40])
    return write(gates, "G6", "No reflow (panel control tops)", ok, body, {"differences": diffs, "comparisons": compared, "unnamed": sorted(unnamed)})


# ------------------------------------------------------------------------------------------------------------ G10
NEVER = ["Complete", "Error:", "Process ", "Processing", "Render ", "Export", "Retry", "Re-run", "Cancel batch", "Abort", "resolution",
         "TAESD", "Last frame", "seed", "prompt", "SAM", "Settings…", "stage"]


def g10(reps, gates):
    said = []
    for d in reps:
        cost = d.get("costShown") or ""
        words = [d.get("count") or "", d.get("status") or "", cost, d.get("commitText") or "", d.get("scopeNote") or ""] + d.get("menuItems", [])
        said.append((d["name"], " | ".join(w for w in words if w)))
    hits = [(n, w) for n, s in said for w in NEVER if w in s]
    durations = [(n, s) for n, s in said if re.search(r"\b\d+ (?:h|min|s)\b", s)]
    no_about = [(n, s) for n, s in durations if not re.search(r"[Aa]bout \d|[Tt]ook \d|\d+ (?:h|min|s) left", s)]
    tomorrow = any("tomorrow" in s for n, s in said if n.startswith("S04-running-"))
    h24 = any(re.search(r"\b[01][0-9][:][0-9]{2}\b", s) for n, s in said if n.startswith("X-clock-24h"))
    src = []
    for p in sorted((APP / "ui" / "qml" / "screens").glob("*.qml")) + [APP / "ui" / "qml" / "Main.qml", APP / "ui" / "qml" / "screens" / "logic.js"]:
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            for s in re.findall(r"\"([^\"]{3,})\"", line.split("//")[0]):
                for w in ("Complete", "Retry", "Re-run", "Export", "Abort", "TAESD", "Last frame"):
                    if re.search(r"\b" + re.escape(w) + r"\b", s):
                        src.append([p.name, i, w, s[:80]])
    clocks, dayless, no_finish = drawn_clocks(reps)
    ok = not hits and not no_about and tomorrow and h24 and not src and clocks > 0 and not dayless and not no_finish
    body = ("What the window said in every picture (the count, the status row, the cost band, the commit, the panel's\n"
            "scope note and any open menu) and the screens' own strings, scanned for the glossary's Never words;\n"
            "every duration carries about, Took or left; a batch crossing midnight says tomorrow; the 24-hour clock shows.\n"
            "Every finish clock drawn (the band's lines, every row's drawn Time cell, the status row, the\n"
            "Upscale dialog's time) that is past midnight says its day ('tomorrow', or the weekday beyond), and a\n"
            "running band at rest draws its finish clock.\n\n"
            f"Never words in what was said: {hits}\nDurations without about: {no_about}\nS04 says tomorrow: {tomorrow}\n"
            f"24-hour clock in X-clock-24h: {h24}\nNever words in the screens' strings: {src}\n"
            f"Finish clocks drawn: {clocks}. Past midnight without the day: {len(dayless)}\n"
            + "".join(f"- {n}: {w}: \"{t}\"\n" for n, w, t in dayless[:200])
            + f"Running bands with no finish clock drawn: {len(no_finish)}\n" + "".join(f"- {n}: \"{t}\"\n" for n, t in no_finish[:100]))
    return write(gates, "G10", "Time and progress words", ok, body, said)


DAYS = ("tomorrow", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def drawn_clocks(reps):
    """Every drawn finish clock ('around 12:03 am', 'Done 00:39'), and whether one past midnight says its day."""
    import datetime as dt
    n, dayless, no_finish = 0, [], []
    rx = re.compile(r"(?:around|Done)\s(\d{1,2})[:.](\d{2})(?:\s?([ap]m))?(.{0,12})")
    for d in reps:
        if not d.get("clockMs"):
            continue
        now = dt.datetime.fromtimestamp(d["clockMs"] / 1000)
        now_m = now.hour * 60 + now.minute
        texts = [("band", t) for t in (d.get("costShown") or "").split(" / ") if t]
        texts += [("row " + str(r.get("name", ""))[-28:], r.get("timeDrawn")) for r in d.get("tableRows") or [] if r.get("timeDrawn")]
        texts += [("status", d.get("status") or ""), ("dialog", d.get("dialogTime") or "")]
        for where, t in texts:
            t = (t or "").replace(" ", " ").replace(" ", " ")
            for m in rx.finditer(t):
                h, mi, ap, after = int(m.group(1)), int(m.group(2)), m.group(3), m.group(4)
                if ap:
                    h = h % 12 + (12 if ap == "pm" else 0)
                n += 1
                if h * 60 + mi < now_m - 1 and not after.strip().startswith(DAYS):
                    dayless.append((d["name"], where, t))
        cost = d.get("costShown") or ""
        working = any(r.get("status") in ("working", "saving", "starting") for r in d.get("tableRows") or [])
        if workspace(d) and working and re.search(r"\bleft\b", cost) and not re.search(r"Done|around", cost):
            no_finish.append((d["name"], cost))
    return n, dayless, no_finish


# ------------------------------------------------------------------------------------------------------------ G13
UXD_MENUS = {
    "File": ["Add images…", "Add a folder…", "Recent folders", "Save copies…", "Preferences…", "Exit"],
    "Edit": ["Undo", "Redo", "Check all", "Check none", "Apply these settings to all ready images", "Presets", "Remove checked", "Clear finished"],
    "View": ["Before", "Single", "Split", "Side by side", "Compare versions…", "Protected areas", "Zoom to fit", "Zoom to 100 %", "Zoom in",
             "Zoom out", "Show table", "Hide panels"],
    "Help": ["Quick guide", "Keyboard shortcuts", "Activity", "Save support details…", "Open logs", "Check for updates…", "Licences",
             "About Artegra Enhancer"]}
UXD_KEYS = {"Add images…": "Ctrl+O", "Add a folder…": "Ctrl+Shift+O", "Save copies…": "Ctrl+Shift+S", "Preferences…": "Ctrl+,",
            "Undo": "Ctrl+Z", "Redo": "Ctrl+Y", "Check all": "Ctrl+A", "Check none": "Ctrl+Shift+A", "Remove checked": "Delete",
            "Single": "Ctrl+Alt+1", "Split": "Ctrl+Alt+2", "Side by side": "Ctrl+Alt+3", "Zoom to fit": "Ctrl+0", "Zoom to 100 %": "Ctrl+1",
            "Show table": "Ctrl+L", "Hide panels": "F11", "Keyboard shortcuts": "Ctrl+/"}


def g13(reps, gates):
    menus = {}
    for d in reps:
        m = re.match(r"X-menus-(\d)-1920x1080-100", d["name"])
        if m:
            menus[["File", "Edit", "View", "Help"][int(m.group(1))]] = d.get("menuItems", [])
    missing, no_key = [], []
    for title, items in UXD_MENUS.items():
        got = menus.get(title, [])
        for it in items:
            line = next((g for g in got if g.startswith(it)), None)
            if line is None:
                missing.append(f"{title} > {it}")
            elif it in UXD_KEYS and "[" + UXD_KEYS[it] not in line.replace("Ctrl+−", "Ctrl+-"):
                no_key.append(f"{title} > {it}: {line}")
    names = {d["name"] for d in reps}
    pages = [p for p in ("graphics", "general", "new-images", "output", "upscaling", "shortcuts", "maintenance", "about")
             if f"S08-preferences-{p}-1920x1080-100" in names]
    furniture = {k: f"{k}-1920x1080-100" in names for k in ("X-about", "X-close-prompt", "X-support", "X-uninstall", "S10-update", "X-help-header")}
    ok = not missing and not no_key and len(pages) == 8 and all(furniture.values())
    body = ("The menu bar's four menus as the pictures show them (each opened by its title), against the design's list and\n"
            "keys; the eight Preferences pages, About, the close prompt, Save support details, Uninstall, Update and the\n"
            "header's Help captured. Demo runs keep their own preferences (tests/test_host_states.py, preferences stay with\n"
            "their state folder).\n\n"
            f"Missing menu items: {missing}\nItems without their key: {no_key}\nPreferences pages captured: {pages}\n"
            f"Furniture captured: {furniture}\n\n" + "\n".join(f"- {t}: {', '.join(i)}" for t, i in menus.items()))
    return write(gates, "G13", "Frame furniture", ok, body, menus)


# ------------------------------------------------------------------------------------------------------------ G14
def g14(gates):
    files = sorted((APP / "ui" / "qml").rglob("*.qml")) + [APP / "ui" / "qml" / "screens" / "logic.js"]
    files = [f for f in files if "creative" not in f.parts and "CreativeUpscalerView" not in f.name and "SetupView" not in f.name
             and "Gallery" not in f.name]
    under, glyphs, radii = [], [], []
    allowed = set("×−…⋯–—’‘“”°")
    for f in files:
        lines = f.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines, 1):
            code = line.split("//")[0]
            if re.search(r"underline\s*:\s*true", code):
                under.append([f.name, i])
            for s in re.findall(r"\"([^\"]*)\"", code):
                for ch in s:
                    if ord(ch) > 0x2000 and ch not in allowed and ch != "\u00a0":
                        glyphs.append([f.name, i, ch, s[:60]])
            m = re.search(r"\bradius\s*:\s*([^;}\n]+)", code)
            if m:
                for n in re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])", m.group(1)):
                    near_sizes = " ".join(lines[max(0, i - 5):i])
                    round_dot = re.search(r"width[:][ ]*%d\b" % int(float(n) * 2), near_sizes) is not None
                    if float(n) not in (0, 2, 3, 4, 8) and not round_dot:
                        radii.append([f.name, i, m.group(1).strip()[:60]])
    ok = not under and not glyphs and not radii
    body = (f"Scanned {len(files)} QML and JS files of the v6 interface (ui/qml/ae, ui/qml/screens, Main.qml; the retired v5\n"
            "tab's files are left out).\n\n"
            f"Underlined text: {under}\nUnicode glyph stand-ins in strings: {glyphs}\nRadius figures other than 0, 2, 3, 4, 8 and\n"
            f"round: {radii}\n\nThe copy deck's judging (design-critic-loop Part B, J1-J3) is the anti-slop judge's, not this scan's.")
    return write(gates, "G14", "Copy and controls (scans)", ok, body)


# ------------------------------------------------------------------------------------------------------------ G15
def g15(reps, gates):
    from PIL import ImageChops
    pairs = {}
    for d in reps:
        if d["_state"].startswith("X-idle-t0") or d["_state"].startswith("X-idle-t60"):
            key = d["name"].replace("-t0-", "-").replace("-t60-", "-")
            pairs.setdefault(key, {})["t0" if "-t0-" in d["name"] else "t60"] = d
    import numpy as np
    rows = []
    for key, p in sorted(pairs.items()):
        if "t0" in p and "t60" in p:
            a, b = img(p["t0"]), img(p["t60"])
            # v6: a change of one or two levels in one channel is the photo's resampling, not motion (one pixel of the
            # canvas picture differed by 1 level in one pair); anything more counts
            dd = np.asarray(ImageChops.difference(a, b)).max(axis=2)
            diff = dd > 2
            noise = int(((dd > 0) & (dd <= 2)).sum())
            s = p["t0"]["_scale"]
            W, H = p["t0"]["logical"]
            band = (int((W - 296) * s), int((H - 96) * s), int(W * s), int((H - 48) * s))   # the cost band
            inside = diff[band[1]:band[3], band[0]:band[2]].sum()
            rows.append([key, int(diff.sum()), int(diff.sum() - inside), str(ImageChops.difference(a, b).getbbox()), noise])
    ok = bool(rows) and all(r[2] == 0 for r in rows)
    # the band's second line as the picture drew it (v4 quoted a longer line than was drawn)
    drawn = next((str(p["t0"].get("costShown") or "").split(" / ")[-1] for _k, p in sorted(pairs.items()) if "t0" in p), "")
    body = ("The same window captured twice, 60 s apart, with nothing running (X-idle): differing pixels. The cost band's\n"
            f"second line is a clock (\"{drawn}\", as drawn; the band's tooltip says \"If the batch starts now.\"), which follows the\n"
            "time by design, so its change is counted apart; nothing else may move.\n"
            "Reduce motion follows Windows (injected for tests, W9; tests/test_host_states.py, reduced motion probe); a person\n"
            "toggles Windows' Animation effects (P). A pixel differs when a channel moves by more than 2 levels; smaller\n"
            "changes (the photo's resampling) are counted in the last column and not failed.\n\n"
            "| Pair | Differing pixels | Outside the cost band's clock | Box of the change | Pixels within 2 levels |\n|---|---|---|---|---|\n"
            + "\n".join(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} |" for r in rows))
    return write(gates, "G15", "Motion (idle diff)", ok, body, rows)


# ------------------------------------------------------------------------------------------------------------ G18
TOPAZ = ["Topaz", "Gigapixel", "Photo AI", "Sharpen AI", "Denoise AI", "Video AI", "Bloom", "Recover", "Redefine", "Wonder", "Iris", "Proteus"]


def g18(reps, gates):
    hits = []
    for f in sorted((APP / "ui" / "qml").rglob("*.qml")) + sorted((APP / "ui" / "qml").rglob("*.js")) + sorted((APP / "host").glob("*.py")):
        if "creative" in f.parts:
            continue
        for i, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for s in re.findall(r"\"([^\"]*)\"", line.split("//")[0].split("#")[0]):
                for w in TOPAZ:
                    if re.search(r"\b" + re.escape(w) + r"\b", s):
                        hits.append([f.name, i, w])
    hue = []
    for d in reps:
        if d["_scale"] != 1 or not workspace(d) or d.get("menusOpen"):
            continue
        im = img(d)
        px = im.load()
        W, H = im.size
        regions = [(0, 0, W, 80)]                                              # menu bar and header
        p = d["panel"]
        regions.append((int(p[0]) + 1, 230, W, H))                             # the panel under the navigator
        sr = d["statusRow"]
        regions.append((0, int(sr[1]), int(sr[2]), int(sr[1] + sr[3])))        # the status row
        n = 0
        for (x0, y0, x1, y1) in regions:
            for y in range(y0, min(y1, H), 2):
                for x in range(x0, min(x1, W), 2):
                    r, g, b = px[x, y]
                    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
                    deg = h * 360
                    if s > 0.3 and v > 0.2 and (190 <= deg <= 250 or 70 <= deg <= 110):
                        n += 1
        if n:
            hue.append([d["name"], n])
    ok = not hits and not hue
    body = ("Topaz's product, model and feature names searched in the interface's strings (ui/qml, the host); blue (hue\n"
            "190-250) and lime (hue 70-110) pixels, saturation above 0.3, searched in the menu bar, header, panel under the\n"
            "navigator and status row of every 100 % workspace picture (every second pixel; the pictures themselves, the\n"
            "navigator and the table's thumbnails are the renders, left out). The icon set is the system role's own; no glyph\n"
            f"was traced.\n\nName hits: {hits}\nHue hits: {hue}\n")
    return write(gates, "G18", "The Topaz line", ok, body)


# ------------------------------------------------------------------------------------------------------------ G19
def g19(reps, gates, refs: Path | None):
    from PIL import Image
    by = {d["name"]: d for d in reps}
    geo = []
    for name in ("S02-images-added-1920x1080-100", "S03-compare-1920x1080-100"):
        d = by.get(name)
        if d:
            geo.append([name, d["panel"][2], d["header"][3], d["statusRow"][3], 40])
    ok = all(abs(g[1] - 296) <= 8 and g[2] == 48 and g[3] == 48 for g in geo) and len(geo) == 2
    montage = None
    if refs and refs.is_dir():
        pairs = [(by.get("S02-images-added-1920x1080-100"), refs / "reference-02-window.png"),
                 (by.get("S03-compare-1920x1080-100"), refs / "reference-03-panel.png")]
        tiles = []
        for d, ref in pairs:
            if d is None or not ref.exists():
                continue
            a = img(d)
            b = Image.open(ref).convert("RGB")
            h = 760
            a = a.resize((int(a.width * h / a.height), h))
            b = b.resize((int(b.width * h / b.height), h))
            row = Image.new("RGB", (a.width + b.width + 24, h), (40, 40, 40))
            row.paste(a, (0, 0))
            row.paste(b, (a.width + 24, 0))
            tiles.append(row)
        if tiles:
            W = max(t.width for t in tiles)
            sheet = Image.new("RGB", (W, sum(t.height for t in tiles) + 24 * (len(tiles) - 1)), (40, 40, 40))
            y = 0
            for t in tiles:
                sheet.paste(t, (0, y))
                y += t.height + 24
            (gates / "G19").mkdir(parents=True, exist_ok=True)
            montage = gates / "G19" / "montage-S02-S03-beside-reference.png"
            sheet.save(montage)
    body = ("Geometry from the window's reports at 1920 x 1080: panel 296 +/- 8, header 48, status row 48, rows 40 (the\n"
            "table's rows are 40 by the system's token).\n\n| Picture | Panel | Header | Status row | Rows |\n|---|---|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v) for v in g) + " |" for g in geo)
            + f"\n\nMontage: {montage.name if montage else 'not made (references not found)'}: S02 and S03 beside the two\n"
            "reference screenshots (reference-02 and reference-03 in --refs), each at 760 px high.")
    return write(gates, "G19", "Reference geometry", ok and montage is not None, body)


# ------------------------------------------------------------------------------- drawn output
def text_fit(reps, gates):
    """No text item in any state is cut or drawn past its box, except a file name cut between words with the whole name
    in its tooltip. Read from every picture's report of the drawn text items (Text.truncated, an owner's cut,
    a single line wider than its box, wrapped lines taller than their box): what was drawn, not what the window meant
    to say (v2's G10 read the words and passed three cut cost band lines)."""
    rows, names, states_seen = [], 0, 0
    for d in reps:
        if "cut" not in d:
            continue
        states_seen += 1
        for c in d["cut"]:
            if c["kind"] == "name":
                names += 1
                continue
            rows.append([d["name"], c["kind"], c["text"], c["box"], c.get("implicitWidth"), c.get("contentHeight")])
    ok = states_seen > 0 and not rows
    body = (f"Pictures with a text report: {states_seen}. File names cut between words (allowed, whole name in the tooltip): {names}.\n"
            f"Other text cut or past its box: {len(rows)}\n\n| Picture | Kind | Text | Box (logical px) | Drawn width | Drawn height |\n|---|---|---|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v).replace("|", "/") for v in r) + " |" for r in rows[:400]))
    return write(gates, "DRAWN-text-fit", "No cut words (drawn text items)", ok, body, rows)


CANVAS = (0x16, 0x16, 0x16)


def panes(reps, gates):
    """Every picture pane draws its picture: inside the box where the pane's picture sits (Split's half, a Compare cell),
    at most 5 % of the pixels may be the bare canvas tone, read from the picture itself. Fit's letterbox is outside the
    box and is not counted. Version 2's Split drew Before only: its result side was 100 % canvas."""
    import numpy as np
    rows, checked = [], 0
    for d in reps:
        ps = d.get("panes")
        if ps is None and d.get("viewMode") == "split" and d.get("picture"):
            # a version 2 report (no pane list): the two halves of the drawn picture at the seam (0.5 of the canvas)
            x, y, w, h = d["picture"]
            cw = d["canvas"][2] if d.get("canvas") else w
            seam = cw / 2
            ps = [{"box": [x, y, max(0, seam - x), h], "chip": "Before", "loaded": True},
                  {"box": [seam, y, max(0, x + w - seam), h], "chip": "(result)", "loaded": True}]
        if not ps or not workspace(d):
            continue
        im = None
        for p in ps:
            bx, by, bw, bh = p["box"]
            if bw < 8 or bh < 8:
                continue
            if im is None:
                im = np.asarray(img(d)).astype(int)
            s = d["_scale"]
            y0, y1, x0, x1 = int(by * s) + 2, int((by + bh) * s) - 2, int(bx * s) + 2, int((bx + bw) * s) - 2
            crop = im[y0:y1, x0:x1]
            if crop.size == 0:
                continue
            bare_px = np.abs(crop - np.array(CANVAS)).max(axis=2) <= 2
            keep = np.ones(bare_px.shape, bool)
            if p.get("chipBox"):
                # the pane's chip sits on the picture on its own dark body: it is not bare canvas
                cx, cy, cw, chh = p["chipBox"]
                keep[max(0, int(cy * s) - y0):max(0, int((cy + chh) * s) - y0), max(0, int(cx * s) - x0):max(0, int((cx + cw) * s) - x0)] = False
            bare = bare_px[keep].mean() if keep.any() else 0.0
            checked += 1
            if bare > 0.05 or not p.get("chip"):
                rows.append([d["name"], d.get("viewMode"), p.get("chip"), p["box"], round(float(bare) * 100, 1), p.get("loaded")])
    ok = checked > 0 and not rows
    body = (f"Panes checked: {checked} (every picture pane of every workspace picture, Single, Split, Side by side and Compare).\n"
            f"Panes whose picture box is more than 5 % bare canvas, or that carry no chip: {len(rows)}\n\n"
            "| Picture | View | Chip | Box (logical px) | Bare canvas % | Loaded |\n|---|---|---|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v) for v in r) + " |" for r in rows[:300]))
    return write(gates, "DRAWN-panes", "Every pane draws its picture", ok, body, rows)


def mixed(reps, gates):
    """A slider shows Mixed, with no thumb, exactly when the images it edits differ in that setting's effective value
    (each image's Look's value unless it is Custom), and otherwise the one value they share. Version 2
    showed Default's 50 / 60 / 35 for Default, Light and Strong."""
    rows, checked = [], 0
    for d in reps:
        pv = d.get("panelValues")
        if not pv or pv.get("view") != "settings" or not pv.get("effective"):
            continue
        for sl in pv.get("sliders", []):
            vals = sorted({e.get(sl["key"]) for e in pv["effective"]})
            checked += 1
            want_mixed = len(vals) > 1
            if sl["mixed"] != want_mixed or (not want_mixed and round(sl["value"]) != round(vals[0])):
                rows.append([d["name"], sl["key"], "Mixed" if sl["mixed"] else sl["value"], vals, [e.get("look") for e in pv["effective"]]])
    ok = checked > 0 and not rows
    body = (f"Sliders checked: {checked} (every settings view in every picture).\nShown against the images' values, wrong: {len(rows)}\n\n"
            "| Picture | Slider | Shown | The images' values | Their Looks |\n|---|---|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v) for v in r) + " |" for r in rows[:300]))
    return write(gates, "DRAWN-mixed", "Mixed sliders say Mixed", ok, body, rows)


def panel_facts(reps, gates):
    """Nothing in the panel is a blank slot (P5): with images checked, every visible
    mode row that can be chosen says a time (the service's estimate, "Estimating…", "None fit" or "Time not known"),
    and the scale line under the scales says a fact in every list and settings state while there are images."""
    rows, checked = [], 0
    for d in reps:
        if not workspace(d) or d.get("panelView") not in ("list", "settings", "record"):
            continue
        checked += 1
        if d.get("panelView") != "record" and d.get("hasImages") and not (d.get("scaleLine") or "").strip():
            rows.append([d["name"], "scale line", "(blank)"])
        if d.get("panelView") == "list" and (d.get("scope") or 0) > 0:
            for r in d.get("modeRows") or []:
                if not r["disabled"] and not r["busy"] and not (r.get("time") or "").strip():
                    rows.append([d["name"], "mode row " + r["mode"], "(no time)"])
                # a recording always answers, and every pictured image fits some scale: these words are a fault here
                elif (r.get("time") or "") in ("Time not known", "None fit"):
                    rows.append([d["name"], "mode row " + r["mode"], r["time"]])
        # the record's lead action is whole above the cost band at the two main sizes (P4)
        if tuple(d["logical"]) in ((1920, 1080), (1280, 800)) and d.get("panel"):
            band_top = d["panel"][1] + d["panel"][3] - 96
            for top, h, key in d.get("panelControls") or []:
                if key == "panel_recordLead" and top + h > band_top + 0.5:
                    rows.append([d["name"], "record's lead action", "ends %s, under the cost band at %s" % (top + h, band_top)])
    ok = checked > 0 and not rows
    body = (f"Panel pictures checked (list and settings views): {checked}. Blank slots: {len(rows)}\n\n"
            "| Picture | Where | What |\n|---|---|---|\n" + "\n".join("| " + " | ".join(str(v) for v in r) + " |" for r in rows[:300]))
    return write(gates, "DRAWN-panel-facts", "No blank slot in the panel", ok, body, rows)


# ------------------------------------------------------------------- time arithmetic (P1-1)
OFF = ("failed",)              # a stopped card is idle and starts again for the next image (service/runner.py _dispatch)


def fixture_of(d):
    """The recorded service answers a picture was made from (OUT/fixtures/<state>.json), read as the service gave them."""
    folder = d["_png"].parent / "fixtures"
    parts = d["_state"].split("-")
    for k in range(len(parts), 0, -1):
        p = folder / ("-".join(parts[:k]) + ".json")
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except ValueError:
                return None
    return None


def words_minutes(t):
    """'About 2 h 41 min left' / 'about 32 min' -> minutes (None when no duration is said)."""
    found = re.search(r"\d+ (?:h|min)\b", t or "")
    if not found:
        return None
    m = re.match(r"(?:(\d+) h)?\s*(?:(\d+) min)?", t[found.start():])
    return int(m.group(1) or 0) * 60 + int(m.group(2) or 0)


def clock_minutes(t, now):
    """'around 11:12 pm' / 'Done around 1:21 am tomorrow.' / '23:40' -> minutes after now (the next such time)."""
    from datetime import timedelta
    m = re.search(r"\b(\d{1,2}):(\d{2})(?:\s*(am|pm))?", t or "")
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    if m.group(3):
        h = h % 12 + (12 if m.group(3) == "pm" else 0)
    at = now.replace(hour=h, minute=mi, second=0, microsecond=0)
    while at < now - timedelta(minutes=1):
        at += timedelta(days=1)
    return (at - now).total_seconds() / 60


def plan_minutes(media, mid_, scale, mode, single=False):
    rec = media.get(mid_)
    sc = (rec or {}).get("scales", {}).get(str(scale)) or {}
    fin = sc.get("finish") or {}
    if single:
        s = (fin.get("single") or {}).get("fast" if mode == "fast" else "standard")
        return (s["minutes"], int(s.get("cards") or 1)) if s else (None, 1)
    f = fin.get("fast" if mode == "fast" else "standard")
    return f["minutes"] if f else None


def expected_run(fx):
    """The honest schedule, from the recorded answers alone: the cards that can take work (/health), the running
    images' own eta on their cards, then each queued image, in order, on the card that frees first, for its own
    one-card minutes. Returns (minutes to the batch's end, {media id: minutes to its end}, working cards)."""
    eng = (fx.get("health") or {}).get("engine") or {}
    workers = eng.get("workers") or []
    working = [w["gpu"] for w in workers if w.get("state") not in OFF] or [0]
    media = {m["id"]: m for m in (fx.get("inputs") or {}).get("items", [])}
    jobs = sorted((fx.get("jobs") or {}).get("jobs", []), key=lambda j: str(j.get("created")))
    if not jobs:
        return None
    lanes = {g: 0.0 for g in working}
    ends, queued = {}, []
    for j in jobs:
        for idx, it in enumerate(j.get("items", [])):
            it = dict(it, _created=str(j.get("created")), _job=j["id"], _idx=idx)
            st = it.get("state")
            if st in ("running", "preparing", "finishing") and (it.get("eta_s") or 0) > 0:
                end = it["eta_s"] / 60
                ends[it["media_id"]] = end
                cards = [c for c in ((it.get("run") or {}).get("cards") or []) if c in lanes] or [min(lanes, key=lambda g: (lanes[g], g))]
                for c in cards:
                    lanes[c] = max(lanes[c], end)
            elif st == "queued":
                queued.append(it)
    if not ends and not queued:
        return None
    # the service's one queue (service/store.py queue_order): queued again at the front first, newest first; then FIFO
    # across jobs by creation; items in order
    queued.sort(key=lambda it: (-(it.get("queue_front") or 0), it["_created"], it["_job"], it["_idx"]))
    for it in queued:
        eff = it.get("effective") or {}
        m = plan_minutes(media, it["media_id"], eff.get("scale", 2), eff.get("mode", "standard")) or 0
        g = min(lanes, key=lambda x: (lanes[x], x))
        lanes[g] += m
        ends[it["media_id"]] = lanes[g]
    return max(list(lanes.values()) + list(ends.values())), ends, working


def expected_before(fx, checked, settings_of, mode_for=None):
    """Before a run: the service's rule for exactly these images, on the cards that can take work. One settings group of
    one image takes its single time (on no more cards than work); a group of several spreads the one-card minutes over
    the working cards. mode_for(mid, settings) gives the mode the image runs in (Redux for one a mode refuses), or None
    for an image the planner refuses at its scale (it is left out, as the band leaves it out)."""
    eng = (fx.get("health") or {}).get("engine") or {}
    working = len([w for w in eng.get("workers") or [] if w.get("state") not in OFF]) or 1
    media = {m["id"]: m for m in (fx.get("inputs") or {}).get("items", [])}
    groups = {}
    for mid_ in checked:
        s = settings_of(mid_)
        mode = mode_for(mid_, s) if mode_for else s["mode"]
        if mode is None:
            continue
        groups.setdefault((s["scale"], s["look"], s["mode"], mode), []).append(mid_)
    total = 0.0
    for (scale, _look, _asked, mode), ids in groups.items():
        if len(ids) == 1:
            single, cards = plan_minutes(media, ids[0], scale, mode, single=True)
            if single is None:
                return None
            total += single if cards <= working else plan_minutes(media, ids[0], scale, mode)
        else:
            vals = [plan_minutes(media, i, scale, mode) for i in ids]
            if any(v is None for v in vals):
                return None
            # by the service's own rule (service/runner.py memory_spread) on each image's planned peak (scales[s]
            # peak_ram_gb) and the cap in force (/api/settings ram_cap_gb); a recording without them spreads as before
            peaks = [((media.get(i) or {}).get("scales", {}).get(str(scale)) or {}).get("peak_ram_gb") for i in ids]
            cap = float((fx.get("settings") or {}).get("ram_cap_gb") or ((fx.get("health") or {}).get("limits") or {}).get("ram_cap_gb") or 0)
            if cap > 0 and all(peaks):
                from service.runner import memory_spread
                total += memory_spread(list(zip(vals, [float(p) for p in peaks])), working, cap)[0]
            else:
                total += sum(vals) / working
    return total


def time_gate(reps, gates):
    """Every time on screen against the recorded answers, recomputed here (P1-1): while a batch
    runs, the cost band's time left, its finish and every queued row's clock from the running images' eta and the
    queued images' one-card minutes on the cards that can take work; before a run, the band's time (and the Upscale
    dialog's) for the checked images by the service's rule on the working cards. Two cards, one card off and one image
    alone on two cards are all covered. A difference over 5 % (or 2 min) fails. Version 3 divided a one-card batch by
    two cards and passed G12."""
    from datetime import datetime
    rows, checked, cases = [], 0, Counter()
    for d in reps:
        if not workspace(d) and not d.get("dialogTime"):
            continue
        if d.get("menusOpen"):
            continue
        fx = fixture_of(d)
        if not fx or (fx.get("scene") or {}).get("lostEngine"):
            continue
        eng = (fx.get("health") or {}).get("engine") or {}
        if (eng.get("paused") or {}).get("paused"):
            continue
        now = datetime.fromisoformat(fx["clock"])
        working = [w for w in eng.get("workers") or [] if w.get("state") not in OFF]
        kind = "one card off" if len(working) < len(eng.get("workers") or []) else "two cards"

        def tol(e):
            return max(2.0, 0.05 * e)

        run = expected_run(fx)
        cost = d.get("costShown") or ""
        parts = cost.split(" / ")
        if run:
            end, ends, _w = run
            left = [s for s in parts if " left" in s]
            if left:
                checked += 1
                cases[kind + ", running"] += 1
                said = words_minutes(left[0])
                if said is None or abs(said - end) > tol(end):
                    rows.append([d["name"], kind, "band time left", left[0], round(end, 1)])
            for s in [p for p in parts + [d.get("costTip") or ""] if "Done" in p]:
                checked += 1
                at = clock_minutes(s, now)
                if at is None or abs(at - end) > tol(end):
                    rows.append([d["name"], kind, "finish", s, round(end, 1)])
            for r in d.get("tableRows") or []:
                if r.get("kind") != "image" or "around" not in (r.get("time") or ""):
                    continue
                e = ends.get(r["id"])
                if e is None:
                    continue
                checked += 1
                cases[kind + ", row clocks"] += 1
                at = clock_minutes(r["time"], now)
                if at is None or abs(at - e) > tol(e):
                    rows.append([d["name"], kind, "row " + r["name"][:40], r["time"], round(e, 1)])
            continue
        # before a run: the band's time for the checked images (not after clicks changed what is checked or set)
        if d.get("input") and not d.get("dialogTime"):
            continue
        if " for " not in parts[0] and not d.get("dialogTime"):
            continue
        if not (fx.get("inputs") or {}).get("items"):
            continue
        sc = fx.get("scene") or {}
        chk = sc.get("checked", [m["id"] for m in fx["inputs"]["items"]])
        stored = fx.get("item_settings") or {}
        media = {m["id"]: m for m in fx["inputs"]["items"]}

        def settings_of(mid_):
            s = stored.get(mid_) or {}
            return {"scale": s.get("scale", 2), "look": s.get("look", "Default"), "mode": s.get("mode", "standard")}

        def mode_for(mid_, s):
            sc_ = (media[mid_].get("scales") or {}).get(str(s["scale"])) or {}
            if not sc_.get("ok"):
                return None
            if s["mode"] == "fast":
                fin = sc_.get("finish") or {}
                if not fin.get("fast") or fin.get("fast_refusal"):
                    return "standard"
            return s["mode"]

        exp = expected_before(fx, chk, settings_of, mode_for)
        if exp is None:
            continue
        single = len(chk) == 1
        if " for " in parts[0]:
            said = words_minutes(parts[0])
            checked += 1
            cases[kind + (", one image" if single else ", before a run")] += 1
            if said is None or abs(said - exp) > tol(exp):
                rows.append([d["name"], kind, "band before a run", parts[0], round(exp, 1)])
        # one image alone has one time: its row says the band's figure (X-one-image's row said 'about 32 min', its
        # one-card time, beside the band's and the mode row's 'About 24 min for 1 image')
        if single:
            for r in d.get("tableRows") or []:
                rm = words_minutes(r.get("time") or "") if r.get("kind") == "image" and r.get("id") in chk else None
                if rm is None:
                    continue
                checked += 1
                cases[kind + ", one image's row"] += 1
                if abs(rm - exp) > tol(exp):
                    rows.append([d["name"], kind, "one image: its row", r["time"], round(exp, 1)])
        qr = d.get("queueRows") or []
        if d.get("dialogTime") and len(qr) == 1:
            qm = words_minutes(qr[0].get("time") or "")
            checked += 1
            cases[kind + ", one image's queue row"] += 1
            if qm is None or abs(qm - exp) > tol(exp):
                rows.append([d["name"], kind, "one image: its queue row", qr[0].get("time"), round(exp, 1)])
        # each mode row's time when every checked image shares its settings (P1-1: the rows were two-card figures too):
        # that mode for every checked image, the ones it can't take in Redux
        if not stored and not d.get("input") and d.get("panelView") == "list":
            for r in d.get("modeRows") or []:
                if r["mode"] not in ("standard", "fast") or words_minutes(r.get("time") or "") is None:
                    continue
                exp_m = expected_before(fx, chk, lambda m_: dict(settings_of(m_), mode=r["mode"]), mode_for)
                if exp_m is None:
                    continue
                checked += 1
                cases[kind + ", mode rows"] += 1
                said_m = words_minutes(r["time"])
                if abs(said_m - exp_m) > tol(exp_m):
                    rows.append([d["name"], kind, "mode row " + r["mode"], r["time"], round(exp_m, 1)])
        if d.get("dialogTime"):
            dm = words_minutes(d["dialogTime"])
            checked += 1
            cases[kind + ", Upscale dialog"] += 1
            if dm is None or abs(dm - exp) > tol(exp) or (len(working) < 2 and "both GPUs" in d["dialogTime"]):
                rows.append([d["name"], kind, "Upscale dialog", d["dialogTime"], round(exp, 1)])
    need = {"two cards, running", "one card off, running", "two cards, row clocks", "one card off, row clocks",
            "two cards, before a run", "two cards, one image", "one card off, before a run", "two cards, mode rows",
            "one card off, mode rows", "one card off, Upscale dialog", "two cards, one image's row", "two cards, one image's queue row"}
    missing = sorted(need - set(cases))
    ok = checked > 0 and not rows and not missing
    body = ("Every time on screen recomputed from the recorded service answers alone (the clock, /health's cards, the running\n"
            "images' eta and cards, each image's one-card and single minutes from its plan), never from the window's own figure.\n"
            "Running: the cards that can take work finish what runs, then the queue in order on the card that frees first.\n"
            "Before a run: one settings group of one image takes its single time (on no more cards than work), a group of\n"
            "several spreads the one-card minutes over the working cards as far as the memory cap lets them run together\n"
            "(the service's memory_spread, CL-3). Tolerance: 5 % or 2 min.\n\n"
            f"Times checked: {checked}. Cases: {dict(cases)}. Cases missing: {missing}. Wrong: {len(rows)}\n\n"
            "| Picture | Cards | What | Said | Recomputed (min) |\n|---|---|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v) for v in r) + " |" for r in rows[:300]))
    return write(gates, "DRAWN-time", "Every time against the working cards", ok, body, {"rows": rows, "cases": dict(cases)})


# ----------------------------------------------------------- names cut to their room
def tail_words(t, whole=""):
    """How many of the whole name's words come before a cut name's tail: a list cut to one boundary drops the same
    leading words from every cut row."""
    tail = t.split("…")[-1]
    words = lambda s: len(re.findall(r"[^_ ]+", s))
    return words(whole) - words(tail) if whole else -words(tail)


_FONT = {}


def text_width(t):
    """The width of t in the bundled Instrument Sans at 13 px (PIL); the caller scales it to what Qt drew."""
    from PIL import ImageFont
    if "f" not in _FONT:
        _FONT["f"] = ImageFont.truetype(str(APP / "ui" / "qml" / "creative" / "fonts" / "InstrumentSans-Regular.ttf"), 13)
    return _FONT["f"].getlength(t)


def one_more_word(cut, whole):
    """Every form that keeps one more of the words a cut left out, beside one of its ellipses: a gap's first word added
    to the part before it, or its last word added to the part after it (a word ends at an underscore or a space; a
    hyphen starts one only before a word of four letters or more, as the window cuts)."""
    segs = cut.split("…")
    spans, pos = [], 0
    for k, s in enumerate(segs):
        if s == "":
            continue
        at = (len(whole) - len(s) if whole.endswith(s) else -1) if k == len(segs) - 1 else whole.find(s, pos)
        if at < 0 or (k == 0 and at != 0):
            return []
        spans.append([at, at + len(s)])
        pos = at + len(s)
    gaps = ([[0, spans[0][0]]] if spans and spans[0][0] > 0 else []) + [[spans[i][1], spans[i + 1][0]] for i in range(len(spans) - 1)]

    def text(sp):
        sp = sorted(sp)
        merged = [list(sp[0])]
        for a, b in sp[1:]:
            if a <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        out = ("…" if merged[0][0] > 0 else "") + "…".join(whole[a:b] for a, b in merged)
        return out + ("…" if merged[-1][1] < len(whole) else "")
    out = []
    for g0, g1 in gaps:
        gap = whole[g0:g1]
        m = re.match(r"[^_ ]*[_ ]", gap)
        first_end = g0 + (len(m.group(0)) if m else len(gap))
        starts = [g0 + x.start() for x in re.finditer(r"(?<=[_ ])[^_ ]|(?<=-)(?=[A-Za-z]{4})", gap)]
        last_start = starts[-1] if starts else g0
        for extra in ([g0, first_end], [last_start, g1]):
            out.append(text([s[:] for s in spans] + [extra]))
    return [t for t in out if t != cut]


def name_cuts(reps, gates):
    """A cut file name fills its room (at least 90 %) and keeps what tells it from the others: no two different files in
    one picture draw the same cut words (v3 drew 'Sample01_…REV-D.jpg' for three renders and 'Sample01_…bolt.png' in 103 px
    of a 190 px column). A list cut to one tail (the Upscale dialog's queue) keeps the same number of tail words on
    every cut row instead: the same leading words dropped, so the tails start at the same word."""
    rows, checked = [], 0
    for d in reps:
        cuts = [c for c in d.get("cut") or [] if c.get("kind") == "name" and c.get("room") is not None]
        seen = {}
        tails = {c["text"]: tail_words(c["text"], c.get("whole") or "") for c in cuts if c.get("rule") == "tail" and "…" in c["text"]}
        if len(set(tails.values())) > 1:
            rows.append([d["name"], " / ".join(tails), "a list's cut rows keep different tails: %s" % sorted(set(tails.values()))])
        for c in cuts:
            checked += 1
            fill = (c.get("implicitWidth") or 0) / max(1.0, c["room"])
            # v5: a list's aligned rows fill their room too (v4 let the queue's tails run at any fill); a version
            # row's front cut is a whole tail of its name from a word start, aligned with its siblings, not a fill
            w0 = c.get("whole") or ""
            front_ok = c.get("rule") == "front" and c["text"].startswith("…") and w0.endswith(c["text"][1:]) and (len(w0) == len(c["text"]) - 1 or w0[-len(c["text"]):-len(c["text"]) + 1] in "_- ")
            # v6: a name set on up to three lines broken after an underscore, the last whole or cut once from a
            # word start; anything else on several lines fails
            lines = c["text"].split("\n")
            if len(lines) > 1:
                head, l2 = "".join(lines[:-1]), lines[-1]
                wrap_ok = (c.get("rule") == "wrap" and len(lines) <= 3 and w0.startswith(head) and all(x.endswith("_") for x in lines[:-1])
                           and (l2 == w0[len(head):] or (l2.startswith("…") and w0.endswith(l2[1:]) and w0[-len(l2)] == "_"
                                                        and len(w0) - len(l2) + 1 > len(head))))
                if not wrap_ok:
                    rows.append([d["name"], c["text"].replace("\n", " / "), "two lines that are not one name broken after an underscore"])
                w = c.get("whole") or ""
                if c["text"] in seen and seen[c["text"]] != w:
                    rows.append([d["name"], c["text"], "drawn for two files: %s and %s" % (seen[c["text"]][-36:], w[-36:])])
                seen.setdefault(c["text"], w)
                continue
            if fill < 0.9 and not front_ok:
                # under 90 %, the cut must still be the fullest at word boundaries: no word it left out fits beside an
                # ellipsis (measured in the bundled font, scaled to what the window drew, with the window's 2 px margin)
                k = (c.get("implicitWidth") or 1) / max(1.0, text_width(c["text"]))
                fits = [t for t in one_more_word(c["text"], c.get("whole") or "") if text_width(t) * k + 2 <= c["room"]]
                if fits or not c.get("whole"):
                    rows.append([d["name"], c["text"], "fills %d %% of %s px; one more word would fit: %s" % (round(fill * 100), c["room"], fits[:2])])
            w = c.get("whole") or ""
            if c["text"] in seen and seen[c["text"]] != w:
                rows.append([d["name"], c["text"], "drawn for two files: %s and %s" % (seen[c["text"]][-36:], w[-36:])])
            seen.setdefault(c["text"], w)
    ok = checked > 0 and not rows
    body = (f"Cut names checked: {checked}. Failing: {len(rows)}\n\n| Picture | Drawn | Why |\n|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v).replace("|", "/") for v in r) + " |" for r in rows[:300]))
    return write(gates, "DRAWN-names", "Cut names fill their room and stay apart", ok, body, rows)


# --------------------------------------------- what the panel tells a person to do (P3-1)
def instructions(reps, gates):
    """Words that tell a person what to do name a thing that is there: an instruction naming Ready only when an image is
    Ready (P3-1); at every size both mode names clear the cost band by 8 px at rest (the supported floor
    1280 x 672 included); the Upscale dialog's Save to line names the folder each result really goes to (
    P2-1)."""
    rows, checked = [], 0
    for d in reps:
        counts = d.get("statusCounts") or {}
        said = " ".join([d.get("costShown") or "", d.get("costTip") or "", d.get("commitTip") or ""])
        if workspace(d) and counts:
            checked += 1
            if re.search(r"\bReady\b", said) and counts.get("Ready", 0) == 0:
                rows.append([d["name"], "names Ready with none Ready", said.strip()[:120]])
        # the supported floor is 1280 x 672; the compact state under it scrolls its panel by design
        if workspace(d) and d.get("panelView") == "list" and d.get("costBandTop") and d["logical"][0] >= 1280 and d["logical"][1] >= 672:
            for r in d.get("modeRowRects") or []:
                checked += 1
                if r["nameBottom"] > d["costBandTop"] - 8 + 0.5:
                    rows.append([d["name"], "mode %s's name under the band" % r["mode"], "ends %s, band at %s" % (r["nameBottom"], d["costBandTop"])])
        line = d.get("saveToLine") or ""
        if line:
            checked += 1
            fx = fixture_of(d) or {}
            sc = fx.get("scene") or {}
            stored = fx.get("item_settings") or {}
            chk = sc.get("checked") or [m["id"] for m in (fx.get("inputs") or {}).get("items", [])]
            drafts = sum(1 for m in chk if (stored.get(m) or {}).get("mode", "standard") != "standard")
            finals = len(chk) - drafts
            # v5: the finals' folder may be "a folder named Enhanced inside each image's folder"
            if drafts and not re.search(r"[\\/]Drafts\b", line):
                rows.append([d["name"], "Save to: drafts queued, the Drafts folder's path not named", line])
            if drafts and not finals and re.search(r"All \d+ results? go(?:es)? to [^.]*Enhanced\.", line):
                rows.append([d["name"], "Save to: says all go to the final folder when all are drafts", line])
            if finals and drafts and not re.search(r"Enhanced\.|folder named Enhanced", line.replace("Enhanced\\Drafts", "")):
                rows.append([d["name"], "Save to: mixed queue, the finals' folder not named", line])
            srcs = {str(m.get("path", "")).rsplit("\\", 1)[0].lower() for m in (fx.get("inputs") or {}).get("items", []) if m["id"] in chk}
            if len(srcs) > 1 and not re.search(r"come from %d folders" % len(srcs), line):
                rows.append([d["name"], "Save to: images from %d folders, not said" % len(srcs), line])
    ok = checked > 0 and not rows
    body = (f"Checks: {checked}. Failing: {len(rows)}\n\n| Picture | What | Said |\n|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v).replace("|", "/") for v in r) + " |" for r in rows[:300]))
    return write(gates, "DRAWN-instructions", "What a person is told to do is there", ok, body, rows)


def safe_default(reps, gates):
    """A confirmation that can lose work opens with its safe choice focused and shows it at rest: the focus ring is
    drawn on that button, read in the pixels (just outside its top edge, the accent tone) as well as in the report (v6
    """
    import numpy as np
    rows, checked = [], 0
    for d in reps:
        if not d["_state"].startswith(("X-stop-confirm", "X-uninstall", "X-close-prompt")):
            continue
        dd = d.get("dialogDefault")
        checked += 1
        if not dd or not dd.get("rect"):
            rows.append([d["name"], "no focused control reported", ""])
            continue
        x, y, w, h = dd["rect"]
        s = d["_scale"]
        im = np.asarray(img(d)).astype(int)
        # the ring: 2 px outside the button and 2 px or more thick: at three places above the top edge, the accent tone in
        # some device row from 5 px to 1 px above it (v6: at 125 % the ring's rows fall a device row either way from one
        # run to the next, so two fixed rows missed a drawn ring by one row)
        ys = list(range(int((y - 5) * s), int(round((y - 1) * s)) + 1))
        xs = [int(round((x + w * f) * s)) for f in (0.25, 0.5, 0.75)]
        bright = sum(1 for xx in xs if any(0 <= yy < im.shape[0] and 0 <= xx < im.shape[1] and min(im[yy, xx]) >= 0xD0 for yy in ys))
        if not dd.get("ringShown") or bright < 3:
            rows.append([d["name"], dd.get("name"), "ring shown %s, accent above it at %d of %d places" % (dd.get("ringShown"), bright, len(xs))])
    ok = checked > 0 and not rows
    body = (f"Confirmation pictures checked: {checked}. Without a drawn resting cue on the safe choice: {len(rows)}\n\n"
            "| Picture | Focused | Why |\n|---|---|---|\n" + "\n".join("| " + " | ".join(str(v) for v in r) + " |" for r in rows))
    return write(gates, "DRAWN-safe-default", "The safe choice shows at rest", ok, body, rows)


# --------------------------------------------- what the window says is true of the list
IN_BATCH = {"queued", "waiting", "starting", "working", "saving", "paused", "resume"}
STARTABLE = {"ready", "limit", "failed", "stopped", "notStarted"}


def checked_ids(d, rows):
    """The checked images: the row's own report (v5), else the fixture's scene when no input could have changed them."""
    if rows and "checked" in rows[0]:
        return {r["id"] for r in rows if r.get("checked")}
    steps = d.get("input") or []
    if any(s.get("key") in ("A", "Space") or str(s.get("target", "")).startswith(("row:", "check")) for s in steps):
        return None
    fx = fixture_of(d) or {}
    sc = fx.get("scene") or {}
    if "checked" not in sc:          # the window checks every image a fixture adds unless its scene says otherwise
        return {m["id"] for m in (fx.get("inputs") or {}).get("items", [])}
    return set(sc.get("checked") or [])


def num(t):
    return int(str(t).replace(",", ""))


def truth(reps, gates):
    """Every sentence the band, the commit and the status row say about the list is true of its rows, whether it is
    drawn or only in a tooltip (v4's commit said 'Every image is done' while 10 images were queued or running, and no
    gate read that branch). Rules: 'Every image is done' only when every row is
    done; 'already in this batch' only with the count of checked rows in the batch and none of them ready; the done and
    in-batch counts of a checked set; 'No image is ready' / 'No checked image is ready' / 'Check the failed image' /
    'images waiting' against the rows; a running image's record never 'Not yet'; the status row's stage word is the
    viewed row's; 'GPU N is off' only for a failed card."""
    rows, checked = [], 0
    for d in reps:
        trs = [r for r in d.get("tableRows") or [] if r.get("kind") == "image"]
        if not workspace(d) or "statusCounts" not in d:
            continue
        counts = d["statusCounts"]
        st = [r.get("status") for r in trs]
        # the checked-set rules need the rows (a compact picture with the table folded has none)
        chk = checked_ids(d, trs) if trs else None
        crow = [r for r in trs if chk is not None and r["id"] in chk]
        said = {"commitTip": d.get("commitTip") or "", "costShown": d.get("costShown") or "", "costTip": d.get("costTip") or "",
                "status": d.get("status") or ""}

        def bad(where, why):
            rows.append([d["name"], where, why, said[where][:140] if where in said else ""])

        for where, t in said.items():
            if not t:
                continue
            checked += 1
            if re.search(r"[Ee]very image is done", t) and (not trs or any(s != "done" for s in st)):
                bad(where, "says every image is done; rows: %s" % {s: st.count(s) for s in set(st)})
            if re.search(r"No images yet", t) and trs:
                bad(where, "says no images with %d rows" % len(trs))
            if re.search(r"No image is ready", t) and counts.get("Ready", 0) > 0:
                bad(where, "says no image is ready with %d Ready" % counts["Ready"])
            if re.search(r"No checked image is ready|No ready images checked", t) and any(r.get("status") in ("ready", "limit") for r in crow):
                bad(where, "says no checked image is ready with a checked row Ready")
            if re.search(r"[Cc]heck (?:the|a) failed image", t) and counts.get("Failed", 0) == 0:
                bad(where, "names a failed image with none Failed")
            if re.search(r"[Cc]heck the failed image", t) and counts.get("Failed", 0) > 1:
                bad(where, "says 'the failed image' with %d Failed" % counts["Failed"])
            if re.search(r"\bReady\b", t) and re.search(r"[Cc]heck an image marked Ready", t) and counts.get("Ready", 0) == 0:
                bad(where, "names Ready with none Ready")
            m = re.search(r"(?:The (\d[\d,]*) checked images are|The checked image is) already in this batch", t)
            if m and chk is not None:
                n = num(m.group(1)) if m.group(1) else 1
                inb = [r for r in crow if r.get("status") in IN_BATCH]
                ready = [r for r in crow if r.get("status") in STARTABLE]
                if n != len(inb) or n != len(crow) or ready:
                    bad(where, "says %d checked in this batch; checked %d, in batch %d, startable %d" % (n, len(crow), len(inb), len(ready)))
            m = re.search(r"(\d[\d,]*) of the (\d[\d,]*) checked images (?:is|are) done", t)
            if m and chk is not None:
                done = [r for r in crow if r.get("status") == "done"]
                if num(m.group(1)) != len(done) or num(m.group(2)) != len(crow):
                    bad(where, "says %s of %s checked done; rows %d of %d" % (m.group(1), m.group(2), len(done), len(crow)))
            m = re.search(r"The other (?:(\d[\d,]*) are|is) in this batch", t)
            if m and chk is not None:
                inb = [r for r in crow if r.get("status") in IN_BATCH]
                if (num(m.group(1)) if m.group(1) else 1) != len(inb) or any(r.get("status") in STARTABLE for r in crow):
                    bad(where, "says the other %s are in this batch; checked rows in it %d" % (m.group(1) or 1, len(inb)))
            if re.search(r"The rest are in this batch", t) and any(s not in IN_BATCH and s != "done" for s in st):
                bad(where, "says the rest are in the batch; rows %s" % {s: st.count(s) for s in set(st)})
            m = re.search(r"(\d[\d,]*) images? (?:waiting|will carry on)", t)
            if m:
                wait = [s for s in st if s in ("queued", "waiting", "paused", "resume", "starting", "working", "saving")]
                held = [s for s in st if s in ("queued", "waiting", "paused", "resume")]
                if num(m.group(1)) not in (len(wait), len(held)):
                    bad(where, "says %s waiting; rows waiting %d (held %d)" % (m.group(1), len(wait), len(held)))
            for g in re.findall(r"GPU (\d) is off", t):
                w = [x for x in d.get("workers") or [] if x.get("gpu") == int(g) - 1]
                if w and w[0].get("state") not in OFF:
                    bad(where, "says GPU %s is off while it is %s" % (g, w[0].get("state")))
        # the record of a running image never says it has not started
        viewed = [r for r in trs if r["id"] == d.get("viewedId")]
        rec = {r.get("label"): r.get("value") for r in d.get("recordRows") or []}
        if viewed and rec:
            checked += 1
            if viewed[0].get("status") in ("working", "saving") and rec.get("Started") == "Not yet":
                rows.append([d["name"], "record", "a running image's record says Started: Not yet", viewed[0].get("statusSentence", "")])
        # the status row names the viewed image's stage in the row's own words
        # (when the status row speaks of the image: a card off or the engine away takes its place, by design; v6)
        if viewed and viewed[0].get("status") == "working" and said["status"] and ("statusBar" not in d or d["statusBar"]):
            checked += 1
            stage = re.search(r"(adding detail|building structure)", (viewed[0].get("statusSentence") or "").lower())
            if stage and stage.group(1) not in said["status"].lower():
                rows.append([d["name"], "status", "the row says %s, the status row does not" % stage.group(1), said["status"]])
    ok = checked > 0 and not rows
    body = (f"Sentences checked: {checked}. Untrue: {len(rows)}\n\n| Picture | Where | Why | Said |\n|---|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v).replace("|", "/") for v in r) + " |" for r in rows[:400]))
    return write(gates, "DRAWN-truth", "What the band, the commit and the status row say is true of the list", ok, body, rows)


# --------------------------------------------- nothing a person just opened is under a pinned zone
SWAPPERS = ("modeRow_", "editAreas", "settingsBack", "panel_protectBack")
DISCLOSERS = {"panel_variationRow": ["panel_variation", "panel_description"]}
BAND_PARTS = ("panel_navigator", "commitBand", "batchMenuButton")


def panel_change(d):
    """What last changed the panel's body: the window's report (v5), else the last click's target (v4 pictures)."""
    ch = d.get("panelChange")
    if ch is not None:
        return ch
    clicks = [s for s in d.get("input") or [] if s.get("act") == "click" and s.get("found")]
    if not clicks:
        return {"kind": ""}
    t = str(clicks[-1].get("target"))
    if t.startswith(SWAPPERS):
        return {"kind": "swap", "revealed": []}
    if t in DISCLOSERS:
        return {"kind": "disclose", "revealed": DISCLOSERS[t]}
    return {"kind": ""}


def panel_clip(reps, gates):
    """Right after a view swap (the mode list, a mode's settings, Protect, Made with) the panel opens at its top: no
    control lies above the body's top edge, under the navigator (v4's Protect opened with its title, back arrow and
    Undo cut in half). Right after a disclosure opens, what it revealed lies wholly in the body, 8 px clear of the
    cost band (v4's Variation and description fields opened under the bands)."""
    rows, checked = [], 0
    for d in reps:
        pc = d.get("panelControls") or []
        if not workspace(d) or not pc or not d.get("costBandTop"):
            continue
        ch = panel_change(d)
        if ch.get("kind") not in ("swap", "disclose"):
            continue
        body = d.get("panelBody")
        nav = [c for c in pc if c[2] == "panel_navigator"]
        top = body["top"] if body else (nav[0][0] + nav[0][1] + 1 if nav else None)
        if top is None:
            continue
        band = d["costBandTop"]
        ctl = [c for c in pc if c[2] not in BAND_PARTS and not c[2].startswith("band_")]
        checked += 1
        if ch["kind"] == "swap":
            # v6: below the floor a mode's settings open with their header at the top, the Upscale section a
            # scroll away above it; what may never happen is the top edge cutting through a control (v4's Protect title)
            # in a window taller than 700 px every swap still opens at the top: no control above the edge at all (at
            # the 1280 x 672 floor and under it, a mode's settings may open with their header at the top)
            floor = d["logical"][1] > 700
            cut = [c for c in ctl if (c[0] < top - 0.5 if floor else c[0] < top - 0.5 < c[0] + c[1] - 1)]
            if cut:
                rows.append([d["name"], "swap to %s" % (ch.get("view") or d.get("panelView")),
                             "above the body's top %s: %s" % (top, ", ".join("%s at %s" % (c[2], c[0]) for c in cut[:6]))])
        else:
            # v6: after a disclosure the body's top edge falls between two controls, never through one
            part = [c for c in ctl if c[0] < top - 0.5 < c[0] + c[1] - 1]
            if part:
                rows.append([d["name"], "disclosure", "the body's top %s cuts %s" % (top, ", ".join("%s (%s to %s)" % (c[2], c[0], round(c[0] + c[1], 1)) for c in part[:4]))])
            for n in ch.get("revealed") or []:
                c = [x for x in ctl if x[2] == n]
                if not c:
                    rows.append([d["name"], "disclosure", "%s not drawn" % n])
                elif c[0][0] < top - 0.5 or c[0][0] + c[0][1] > band - 8 + 0.5:
                    rows.append([d["name"], "disclosure", "%s at %s to %s; body %s to the band at %s less 8" % (n, c[0][0], c[0][0] + c[0][1], top, band)])
    ok = checked > 0 and not rows
    body = (f"Panel pictures right after a swap or a disclosure: {checked}. Failing: {len(rows)}\n\n| Picture | Change | Why |\n|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v).replace("|", "/") for v in r) + " |" for r in rows[:300]))
    return write(gates, "DRAWN-panel-clip", "What a swap or a disclosure opens is not under a pinned zone", ok, body, rows)


# --------------------------------------------- every dialog fits the window
def dialog_fit(reps, gates):
    """Every open dialog, confirmation and card holds each of its controls and texts inside its own frame and inside
    the window, and no box cuts one except a scrolling area's edge (at 960 x 540 the Upscale dialog's Output column
    ran past the window's edge mid-word, Preferences' last row and both its buttons lay below its frame and Save
    copies' buttons on its edge; the compact set held no dialog, so no gate saw it). The set must
    hold dialogs at 960 x 540 and 1280 x 672."""
    rows, frames, sizes, items = [], 0, Counter(), 0
    for d in reps:
        fits = d.get("dialogFit")
        if not fits:
            continue
        W, H = d["logical"]
        for fr in fits:
            frames += 1
            sizes["%dx%d" % (W, H)] += 1
            fx, fy, fw, fh = fr["frame"]
            for it in fr.get("items") or []:
                items += 1
                x, y, w, h = it["rect"]
                why = []
                if it.get("cut") == "clip":
                    why.append("cut by a box that does not scroll (drawn %s of %s)" % (it["rect"], it["whole"]))
                if x < fx - 1 or y < fy - 1 or x + w > fx + fw + 1 or y + h > fy + fh + 1:
                    why.append("outside its frame %s" % fr["frame"])
                if x < -0.5 or y < -0.5 or x + w > W + 0.5 or y + h > H + 0.5:
                    why.append("outside the %d x %d window" % (W, H))
                if why:
                    rows.append([d["name"], fr.get("name") or "", it["name"][:60], it["rect"], "; ".join(why)])
    missing = sorted({"960x540", "1280x672"} - set(sizes))
    ok = frames > 0 and not rows and not missing
    body = ("Every open dialog, confirmation and card (the window's report: each visible control and text in the frame, the\n"
            "part a person can see and what cut it). A control or text fails when any part of it lies outside its frame or\n"
            "the window, or when a box that does not scroll cuts it; a scrolling area's edge may (its track shows).\n\n"
            f"Frames: {frames} ({dict(sizes)}); controls and texts: {items}; sizes missing: {missing}. Failing: {len(rows)}\n\n"
            "| Picture | Dialog | Control or text | Drawn | Why |\n|---|---|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v).replace("|", "/") for v in r) + " |" for r in rows[:400]))
    return write(gates, "DRAWN-dialog-fit", "Every dialog fits the window", ok, body, rows)


# --------------------------------------------- the navigator's box has its four lines
def nav_box(reps, gates):
    """The navigator's view box is drawn with all four lines at every scale, read in the pixels: each side's device
    had no bottom line in all 24 pictures with a navigator)."""
    import numpy as np
    rows, checked, scales = [], 0, Counter()
    for d in reps:
        b = d.get("navBox")
        # (an open menu may lie over the navigator: the Help menu opens under the header's Help)
        if not b or not workspace(d) or d.get("menusOpen"):
            continue
        s = d["_scale"]
        a = np.asarray(img(d)).astype(int)
        x0, y0 = int(round(b[0] * s)), int(round(b[1] * s))
        x1, y1 = int(round((b[0] + b[2]) * s)) - 1, int(round((b[1] + b[3]) * s)) - 1
        if x1 - x0 < 8 or y1 - y0 < 8 or y1 >= a.shape[0] or x1 >= a.shape[1]:
            continue
        checked += 1
        scales[int(round(s * 100))] += 1

        def share(line):
            return float(np.mean(np.min(line, axis=-1) >= 0xD0))
        # each side's line within a device pixel of where the report puts it (the box is snapped to whole device pixels)
        def best(fn, base):
            return max(share(fn(base + o)) for o in (-1, 0, 1))
        sides = {"top": best(lambda y: a[y, x0 + 2:x1 - 1], y0), "bottom": best(lambda y: a[y, x0 + 2:x1 - 1], y1),
                 "left": best(lambda x: a[y0 + 2:y1 - 1, x], x0), "right": best(lambda x: a[y0 + 2:y1 - 1, x], x1)}
        bad = [k for k, v in sides.items() if v < 0.8]
        if bad:
            rows.append([d["name"], b, ", ".join("%s %.0f %%" % (k, sides[k] * 100) for k in bad)])
    ok = checked > 0 and not rows and 150 in scales
    body = (f"Navigator boxes read: {checked} ({dict(scales)} by scale; 150 % is needed). Missing a line: {len(rows)}\n\n"
            "| Picture | Box (logical) | Sides under 80 % accent |\n|---|---|---|\n" + "\n".join("| " + " | ".join(str(v) for v in r) + " |" for r in rows[:300]))
    return write(gates, "DRAWN-nav-box", "The navigator's box has its four lines", ok, body, rows)


# --------------------------------------------- a tooltip is drawn only with its control
def tip_owner(reps, gates):
    """Every tooltip that is up belongs to a control that is drawn, and a menu item's only while its menu is open (v6
    status row, beside nothing). Reads every control whose tooltip is up, not only the last one."""
    rows, checked, cases = [], 0, set()
    for d in reps:
        if d["_state"] in ("X-menu-closed-tip", "X-look-chosen"):
            cases.add(d["_state"])
        for t in d.get("tipsShown") or []:
            checked += 1
            if not t.get("visible"):
                rows.append([d["name"], t.get("name"), t.get("tip"), "its control is not drawn"])
            elif t.get("inMenu") and not t.get("menuOpen"):
                rows.append([d["name"], t.get("name"), t.get("tip"), "a menu item's tooltip with no menu open"])
    missing = sorted({"X-menu-closed-tip", "X-look-chosen"} - cases)
    ok = checked > 0 and not rows and not missing
    body = (f"Tooltips up: {checked}; states missing: {missing}. Without a drawn control: {len(rows)}\n\n"
            "| Picture | Control | Tooltip | Why |\n|---|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v).replace("|", "/") for v in r) + " |" for r in rows[:300]))
    return write(gates, "DRAWN-tip-owner", "A tooltip is drawn only with its control", ok, body, rows)


# --------------------------------------------- where results go, said the same everywhere
EXT = {".png", ".tif", ".jpg"}


def folder_of_path(p):
    return p.rsplit("\\", 1)[0] if "\\" in p else ""


def destination(path, beside, out_dir, mode, drafts_on):
    """The folder a result goes to, by the rule the window states: beside each image's folder (in a folder named
    Enhanced, or that folder itself when the image already is in one), else the one output folder; a draft in
    its Drafts folder when drafts are on."""
    folder = folder_of_path(path)
    if beside and folder:
        base = folder if folder.rsplit("\\", 1)[-1].lower() == "enhanced" else folder + "\\Enhanced"
    else:
        base = (out_dir or "").rstrip("\\")
    if drafts_on and mode and mode != "standard":
        base += "\\Drafts"
    return base


def destinations(reps, gates):
    """Every surface that says where results go says what the batch would do: the Upscale dialog's
    queue names each result as the service names it in its own destination folder, the next free number counted in
    that folder only (an image whose result goes to Renders\\Archive\\Enhanced was promised '_cu2x_2.png' because a
    same-named image went to Renders\\Enhanced); a result upscaled again never goes to Enhanced\\Enhanced;
    Preferences never says every result goes to one folder while several folders' images are saved beside each one
    Save copies of results from several folders does not default to one project's folder and says the results
    come from several."""
    rows, checked, cases = [], 0, Counter()
    for d in reps:
        fx = fixture_of(d) or {}
        q = d.get("queueRows") or []
        if q and d.get("saveToValue"):
            beside = d["saveToValue"] == "beside"
            out_dir = "" if beside else d["saveToValue"]
            drafts_on = d.get("draftsOn", True)
            taken = {}
            for j in (fx.get("jobs") or {}).get("jobs", []):
                for it in j.get("items", []):
                    o = it.get("output") or ""
                    if o:
                        taken.setdefault(folder_of_path(o).lower(), set()).add(o.rsplit("\\", 1)[-1].lower())
            for r in q:
                res = r.get("result") or ""
                ext = res[res.rfind("."):] if "." in res else ".png"
                dest = destination(r.get("path") or "", beside, out_dir, r.get("mode"), drafts_on)
                name = (r.get("path") or "").rsplit("\\", 1)[-1]
                stem = name[:name.rfind(".")] if "." in name else name
                base = stem + "_cu%sx" % r.get("scale", 2) + {"standard": "", "fast": "_bolt", "turbo": "_turbo"}.get(r.get("mode"), "")
                got = taken.setdefault(dest.lower(), set())
                want, k = base + ext, 2
                while want.lower() in got:
                    want, k = base + "_%d" % k + ext, k + 1
                got.add(want.lower())
                checked += 1
                cases["queue names"] += 1
                if res != want:
                    rows.append([d["name"], "queue", name, res, "%s in %s" % (want, dest)])
                # where the window will send it (its job's output folder, the capture's report)
                if r.get("dest") is not None and r["dest"].rstrip("\\").lower() != dest.lower():
                    rows.append([d["name"], "queue", name, "the job goes to " + r["dest"], dest])
                if dest.lower().endswith("\\enhanced\\enhanced") or "\\enhanced\\enhanced\\" in dest.lower():
                    rows.append([d["name"], "queue", name, dest, "a result upscaled again goes to Enhanced\\Enhanced"])
        rule = d.get("besideDefault", True)
        for fr in d.get("dialogFit") or []:
            words = " ".join(i["name"] for i in fr.get("items") or [] if i.get("text"))
            if fr.get("name") == "Preferences" and re.search(r"\bSave to\b", words) and re.search(r"Presets folder", words):
                checked += 1
                cases["Preferences > Output"] += 1
                if rule and re.search(r"Every result goes to this folder|All results go to this folder", words):
                    rows.append([d["name"], "Preferences", "Save to", "says every result goes to this folder",
                                 "images from several folders are saved beside each one"])
                if rule and re.search(r"Drafts go to the Drafts folder inside the folder above", words):
                    rows.append([d["name"], "Preferences", "Drafts", "says drafts go inside the folder above",
                                 "drafts of images from several folders go to Enhanced\\Drafts beside each one"])
            if fr.get("name", "").startswith("Save copies") and d.get("copies"):
                c = d["copies"]
                folders = {folder_of_path(r).lower() for r in c.get("results") or [] if r}
                checked += 1
                cases["Save copies"] += 1
                if len(folders) > 1:
                    if not c.get("beside") and not re.search(r"come from %d folders" % len(folders), words):
                        rows.append([d["name"], "Save copies", c.get("folder"), "results from %d folders, not said" % len(folders), ""])
                    # S07 is the dialog as it opens: its folder is the default
                    if not c.get("beside") and d["_state"].startswith("S07-save-copies"):
                        rows.append([d["name"], "Save copies", c.get("folder"), "results from %d folders all copied into one folder by default" % len(folders), ""])
    need = {"queue names", "Preferences > Output", "Save copies"}
    missing = sorted(need - set(cases))
    ok = checked > 0 and not rows and not missing
    body = ("Recomputed from the recorded answers alone: each queued image's destination (beside its own folder in a folder\n"
            "named Enhanced, that folder itself for an image already in one, else the one output folder; Drafts for a draft),\n"
            "and its name as the service gives it there (<name>_cu<scale>x plus the mode's suffix, then the next free number\n"
            "among the results already in that folder and the rows before it). Preferences' and Save copies' sentences against\n"
            "the window's rule (with images from several folders, results go beside each one).\n\n"
            f"Checks: {checked}; cases {dict(cases)}; missing {missing}. Failing: {len(rows)}\n\n"
            "| Picture | Where | Image | Said | Should be |\n|---|---|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v).replace("|", "/") for v in r) + " |" for r in rows[:300]))
    return write(gates, "DRAWN-destination", "Where results go, said the same everywhere", ok, body, rows)


# --------------------------------------------- a stage word on its side of the bar's tick
def stage_truth(reps, gates):
    """
    S04's 'GPU 2, adding detail 31 %' stopped short of a tick drawn at 50 % on a one-part image; the service's live
    answer gives no split between its two passes, and an image's progress is its parts' planned minutes). Rules: a
    tick is drawn only for an image made in more than one part, where its plan's minutes put the end of a part; the
    words of a part or a pass lie on their side of it; 'pass' names the engine's passes only, so a pause, which the
    service makes between parts, is never 'after pass k of n', and a paused image's part count is its plan's."""
    rows, checked, ticks = [], 0, [0]
    for d in reps:
        fx = fixture_of(d)
        if not fx or not workspace(d):
            continue
        items = {}
        for j in (fx.get("jobs") or {}).get("jobs", []):
            for it in j.get("items", []):
                items[it["media_id"]] = it

        def parts(it):
            st = ((it or {}).get("plan") or {}).get("stages")
            return [s.get("minutes") or 0 for s in st] if isinstance(st, list) else None

        def check(where, words, prog, tick, it):
            nonlocal checked
            checked += 1
            low = (words or "").lower()
            mins = parts(it)
            n = len(mins) if mins else int((it or {}).get("stages") or 1)
            if tick is not None and tick > 0:
                ticks[0] += 1
                if n <= 1:
                    rows.append([d["name"], where, words, "a tick at %s on a one-part image: the service gives no pass split" % tick])
                    return
                k = int((it or {}).get("stage") or 0)
                if mins and sum(mins) > 0:
                    ends = [sum(mins[:i + 1]) / sum(mins) * 0.99 for i in range(n - 1)]
                    if not any(abs(tick - e) < 0.01 for e in ends):
                        rows.append([d["name"], where, words, "tick %s at no part's end %s" % (tick, [round(e, 3) for e in ends])])
                else:
                    rows.append([d["name"], where, words, "a tick with no part minutes in the plan"])
                m = re.search(r"part (\d+) of (\d+)", low)
                if m and ((int(m.group(1)) == 1 and prog >= tick) or (int(m.group(1)) > 1 and prog < tick)):
                    rows.append([d["name"], where, words, "the words' part on the other side of the tick (%s, tick %s)" % (prog, tick)])
                # a tick marks the end of a part, so the words beside it name the part
                if not m:
                    rows.append([d["name"], where, words, "a tick at %s with no part named in the words" % tick])

        sb = d.get("statusBar")
        viewed = d.get("viewedId")
        if sb:
            check("status row", sb.get("words"), sb.get("progress") or 0, sb.get("tick"), items.get(viewed))
        for r in d.get("tableRows") or []:
            if r.get("kind") != "image":
                continue
            if r.get("status") == "working":
                check("row", r.get("statusSentence"), r.get("progress") or 0, r.get("tick"), items.get(r["id"]))
            words = " ".join([r.get("statusSentence") or "", r.get("measure") or ""])
            if r.get("status") == "paused":
                checked += 1
                if re.search(r"after pass \d+ of \d+", words):
                    rows.append([d["name"], "paused row", words, "'pass' names the engine's passes; the service pauses between parts"])
                m = re.search(r"after part (\d+) of (\d+)", words)
                it = items.get(r["id"])
                n = len(parts(it) or []) or int((it or {}).get("stages") or 1)
                if m and (int(m.group(2)) != n or int(m.group(1)) >= n):
                    rows.append([d["name"], "paused row", words, "its plan has %d parts" % n])
        for t in (d.get("costShown") or "", d.get("costTip") or "", d.get("status") or ""):
            if re.search(r"[Pp]aus\w* after (?:the current )?pass", t):
                checked += 1
                rows.append([d["name"], "band or status", t, "'pass' names the engine's passes; the service pauses between parts"])
    ok = checked > 0 and not rows and ticks[0] > 0
    body = (f"Running words, bars and pauses checked: {checked}; ticks drawn: {ticks[0]} (a picture of an image made in parts is needed). "
            f"Failing: {len(rows)}\n\n| Picture | Where | Said | Why |\n|---|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v).replace("|", "/") for v in r) + " |" for r in rows[:300]))
    return write(gates, "DRAWN-stage", "A running image's words on their side of the bar's tick", ok, body, rows)


# --------------------------------------------- Halo Reduction (beta): every word against the request
HALO_LABEL = "Halo Reduction (beta)"
EDITABLE_ROW = {"ready", "limit", "failed", "stopped", "notStarted", "queued", "waiting", "tooLarge"}


def halo_truth(reps, gates):
    """
    IM6-1): version 6 counted the stored setting in the Upscale dialog, the band's tooltip and the preset sentence while
    the request sent it only when the service listed it, so settings carrying it on a service that does not said 'On'
    for a job that runs without it. Rules: the dialog's line says 'On' only when every queued image's request carries it,
    'On for k of n' with k the requests that carry it, and 'Not available' when settings carry it and none can; each
    queue row and each table row of an image that has not started says its halo word exactly when its request carries
    it; the band's tooltip counts the ready checked images whose request carries it; the Save as preset sentence says it
    on exactly when the viewed image's request carries it; a record names the setting 'Halo Reduction (beta)'; the
    switch is chosen only when every image it edits carries it, mixed when some do, and unavailable when the service
    does not list it."""
    rows, checked = [], 0
    for d in reps:
        h = d.get("halo")
        if not h:
            continue
        req = {r["id"]: r for r in h.get("requests") or []}

        def bad(where, why, said=""):
            rows.append([d["name"], where, why, str(said)[:140]])

        # the Upscale dialog: its line and each queue row
        q = [r for r in h.get("queue") or [] if r["id"] in req]
        if q:
            checked += 1
            n, k = len(q), sum(1 for r in q if req[r["id"]]["halo"])
            stored = sum(1 for r in q if req[r["id"]]["stored"])
            line = h.get("dialogLine") or ""
            if k == 0 and re.search(r"\bOn\b", line):
                bad("dialog", "says On while no image's request carries it (%d stored on)" % stored, line)
            if k > 0:
                want = "On" if k == n else "On for %d of %d" % (k, n)
                if line != want:
                    bad("dialog", "says %r; %d of %d requests carry it" % (line, k, n), line)
            if stored > 0 and k == 0 and "Not available" not in line:
                bad("dialog", "settings carry it on a service that can't take it, and the line does not say so", line)
            for r in q:
                checked += 1
                if bool(r.get("halo")) != req[r["id"]]["halo"]:
                    bad("queue row", "%s: halo word %r, request %s" % (r["id"], r.get("halo"), req[r["id"]]["halo"]))
        # the band's tooltip, before a run
        tip = d.get("costTip") or ""
        ready = [i for i in h.get("ready") or [] if i in req]
        if tip and ready and not d.get("dialogOpen"):
            checked += 1
            k, n = sum(1 for i in ready if req[i]["halo"]), len(ready)
            m = re.search(r"Halo Reduction \(beta\) is on for (it|all ([\d,]+)|([\d,]+) of them)", tip)
            said = 0 if not m else (1 if m.group(1) == "it" else num(m.group(2) or m.group(3)))
            if m and m.group(2) and said != n:
                bad("band tip", "says all %d with %d ready" % (said, n), tip)
            elif said != k:
                bad("band tip", "says %d on; %d of %d ready requests carry it" % (said, k, n), tip)
        # Save as preset
        pw = h.get("presetWords") or ""
        if pw and h.get("viewed") in req:
            checked += 1
            if (HALO_LABEL + " on" in pw) != req[h["viewed"]]["halo"]:
                bad("preset", "the sentence and the viewed image's request differ (request %s)" % req[h["viewed"]]["halo"], pw)
        # the record names the setting as the switch does
        for r in d.get("recordRows") or []:
            if str(r.get("label", "")).startswith("Halo"):
                checked += 1
                if r["label"] != HALO_LABEL:
                    bad("record", "names it %r" % r["label"])
        # the table: an image that has not started says its halo word when its request carries it
        for r in h.get("rows") or []:
            if r.get("kind") != "image" or r["id"] not in req or r.get("status") not in EDITABLE_ROW:
                continue
            checked += 1
            if bool(r.get("halo")) != req[r["id"]]["halo"]:
                bad("table row", "%s (%s): halo word %r, request %s" % (r["id"], r.get("status"), r.get("halo"), req[r["id"]]["halo"]))
        # the switches
        scope = [i for i in h.get("scope") or [] if i in req]
        for s in h.get("switches") or []:
            checked += 1
            k, n = sum(1 for i in scope if req[i]["halo"]), len(scope)
            if not h.get("advertised"):
                if not s.get("disabled") or s.get("chosen"):
                    bad(s["name"], "the service does not list it; the switch is not shown unavailable and off", s.get("sentence"))
                continue
            if s.get("chosen") != (n > 0 and k == n):
                bad(s["name"], "chosen %s with %d of %d on" % (s.get("chosen"), k, n), s.get("sentence"))
            if s.get("mixed") != (0 < k < n):
                bad(s["name"], "mixed %s with %d of %d on" % (s.get("mixed"), k, n), s.get("sentence"))
    ok = checked > 0 and not rows
    body = (f"Halo words checked against the requests: {checked}. Untrue: {len(rows)}\n\n| Picture | Where | Why | Said |\n|---|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v).replace("|", "/") for v in r) + " |" for r in rows[:400]))
    return write(gates, "DRAWN-halo", "Every Halo Reduction (beta) word is true of the request each image sends", ok, body, rows)


FLOOR = (1280, 672)


def halo_row(reps, gates):
    """The Halo Reduction (beta) switch is where a person works: in the mode list and
    in every mode's settings, and whole above the cost band at rest at the supported floor (1280 x 672) with the two mode
    rows of this build, and from 1280 x 800 up with Turbo's row shown too. Elsewhere (below the floor, or the floor with
    Turbo's fixture row), when it is out of view at rest and an image it edits has it on, the panel says so where it is
    seen (the Mode title's note, or the settings header's; C6-01's second way). Version 6 had it under the band at the
    floor and at 1280 x 800, and absent from every mode's settings."""
    rows, checked = [], 0
    for d in reps:
        h = d.get("halo")
        if not h or not workspace(d) or d.get("panelView") not in ("list", "settings") or not d.get("hasImages"):
            continue
        body = d.get("panelBody") or {}
        if not body:
            continue
        checked += 1
        names = {"list": "panel_halo", "settings": "panel_haloSettings"}
        want = names[d["panelView"]]
        ctl = [c for c in d.get("panelControls") or [] if c[2] == want]
        if not ctl:
            rows.append([d["name"], d["panelView"], "no Halo Reduction (beta) switch in this view", ""])
            continue
        y, hgt = ctl[0][0], ctl[0][1]
        whole = y >= body["top"] - 0.5 and y + hgt <= body["bottom"] + 0.5
        at_rest = (body.get("contentY") or 0) < 0.5
        w, wh = d["window"]
        rows_shown = (d.get("panelForm") or {}).get("rowsShown", len(d.get("modeRowRects") or []))
        needs_whole = w >= FLOOR[0] and (wh >= 800 or (wh >= FLOOR[1] and rows_shown <= 2))
        if at_rest and needs_whole and not whole:
            rows.append([d["name"], d["panelView"], "the switch at y %s-%s is not whole between the body's %s and %s at rest"
                         % (y, round(y + hgt, 1), body["top"], body["bottom"]), ""])
        req = {r["id"]: r for r in h.get("requests") or []}
        on = sum(1 for i in h.get("scope") or [] if i in req and req[i]["halo"])
        if at_rest and not whole and on > 0:
            note = h.get("modeNote") if d["panelView"] == "list" else h.get("settingsNote")
            if HALO_LABEL not in (note or ""):
                rows.append([d["name"], d["panelView"], "out of view with %d on, and nothing in view says so" % on, note or ""])
    ok = checked > 0 and not rows
    body = (f"Panel pictures checked: {checked}. Failing: {len(rows)}\n\n| Picture | View | Why | Note |\n|---|---|---|---|\n"
            + "\n".join("| " + " | ".join(str(v).replace("|", "/") for v in r) + " |" for r in rows[:400]))
    return write(gates, "DRAWN-halo-row", "The Halo Reduction (beta) switch is in every mode view and in view at rest from the floor up", ok, body, rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("screens", type=Path)
    ap.add_argument("gates", type=Path)
    ap.add_argument("--refs", type=Path)
    ap.add_argument("--only", default="", help="comma-separated gate names to run (default: all)")
    args = ap.parse_args(argv)
    reps = load(args.screens)
    gates = {"G1": lambda: g1(reps, args.gates), "G2": lambda: g2(reps, args.gates), "G3": lambda: g3(reps, args.gates),
             "G6": lambda: g6(reps, args.gates), "G10": lambda: g10(reps, args.gates), "G13": lambda: g13(reps, args.gates),
             "G14": lambda: g14(args.gates), "G15": lambda: g15(reps, args.gates), "G18": lambda: g18(reps, args.gates),
             "G19": lambda: g19(reps, args.gates, args.refs),
             "DRAWN-text-fit": lambda: text_fit(reps, args.gates), "DRAWN-panes": lambda: panes(reps, args.gates),
             "DRAWN-mixed": lambda: mixed(reps, args.gates), "DRAWN-panel-facts": lambda: panel_facts(reps, args.gates),
             "DRAWN-time": lambda: time_gate(reps, args.gates), "DRAWN-names": lambda: name_cuts(reps, args.gates),
             "DRAWN-instructions": lambda: instructions(reps, args.gates), "DRAWN-safe-default": lambda: safe_default(reps, args.gates),
             "DRAWN-truth": lambda: truth(reps, args.gates), "DRAWN-panel-clip": lambda: panel_clip(reps, args.gates),
             # v6
             "DRAWN-dialog-fit": lambda: dialog_fit(reps, args.gates), "DRAWN-tip-owner": lambda: tip_owner(reps, args.gates),
             "DRAWN-destination": lambda: destinations(reps, args.gates), "DRAWN-stage": lambda: stage_truth(reps, args.gates),
             "DRAWN-nav-box": lambda: nav_box(reps, args.gates),
             "DRAWN-halo": lambda: halo_truth(reps, args.gates), "DRAWN-halo-row": lambda: halo_row(reps, args.gates)}
    only = [g for g in args.only.split(",") if g]
    failed = 0
    for k, run in gates.items():
        if only and k not in only:
            continue
        ok = run()
        failed += 0 if ok else 1
        print(k, "PASS" if ok else "FAIL")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
