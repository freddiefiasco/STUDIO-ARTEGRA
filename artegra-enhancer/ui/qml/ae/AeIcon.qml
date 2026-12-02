import QtQuick
import QtQuick.Window

// The Artegra glyph set: drawn for this app on a 16-unit grid, built from whole device pixels so every glyph
// stays crisp at 100, 125, 150 and 200 %. Strokes are one weight (Ae.strokePx). Straight runs are rectangles, 45°
// and 2:1 runs are pixel stairs, round parts are rings rasterised per device size (never scaled up from 16 px).
// Square caps and joins; outlined; filled only for a state mark (stop, the protected area's core) and the dots of more.
// Monochrome: the owner passes the tone. No glyph here was traced from another product (gate G18).
// Mirroring (m) fixes the skew that snapping gives a symmetric glyph, and is used only where every stroke end is placed
// by dev() so the axis is the drawn centre. A glyph built from 45° stairs whose length is stepped (the chevrons) is drawn
// whole, with no mirror: at 125 and 150 % the stepped apex sits one device pixel from dev(axis), and mirroring there
// doubled the arms into a filled wedge. The icon board checks each chevron against its rotated twin.
Item {
    id: root
    property string iconName: ""
    property int iconSize: Ae.icon
    property color color: Ae.text3
    property real drawn: 1                  // 0..1: how many strokes are drawn (the mode marks' draw-on motion)
    property var shiftUnits: []             // per-stroke x shift in grid units (Redux's settle motion)
    property bool spinning: true            // "working" turns in quarter steps while real work runs
    property int quarter: 0                 // which quarter the working arc starts in (0..3)
    property real dprOverride: 0            // boards only: draw as if at this scale
    property int strokeOverride: 0          // device px; a checkbox tick draws at the mixed bar's weight
    property bool mirrorOn: true            // boards only: false draws a mirrored glyph's data without its mirror
    readonly property bool known: Ae.isGlyph(resolvedName)
    property bool reduceMotion: Ae.reduceMotion   // boards may show the Reduce motion form beside the moving one
    readonly property string resolvedName: iconName === "working" && reduceMotion ? "clock" : iconName
    readonly property real dpr: dprOverride > 0 ? dprOverride : (Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1)
    // the stroke steps with the box: one weight at 16, then in proportion (24 and 32 px marks draw 2 device px at 100 %,
    // so they never look spindly beside 13 px text)
    readonly property int strokeDev: strokeOverride > 0 ? strokeOverride
                                     : (iconSize > Ae.icon ? Math.max(Ae.strokePx(dpr), Math.round(Ae.strokePx(dpr) * iconSize / Ae.icon)) : Ae.strokePx(dpr))
    readonly property int boxDev: Math.round(iconSize * dpr)
    readonly property int grid: 16

    implicitWidth: iconSize
    implicitHeight: iconSize
    width: iconSize
    height: iconSize
    Accessible.ignored: true

    // Glyph data in grid units. s: polylines (x, y pairs, "Z" closes), stroke centres on half units;
    // r: rings [cx, cy, radius, fromDeg, toDeg] (0° points right, 90° down); f: fills [x0, y0, x1, y1] on unit edges;
    // d: one-stroke dots [cx, cy]; m: mirror everything about this vertical axis (grid units).
    readonly property var glyphData: ({
        "add":         { s: [[7.5, 3.5, 7.5, 11.5], [3.5, 7.5, 11.5, 7.5]], m: 7.5 },
        "folder":      { s: [[2.5, 4.5, 6.5, 4.5, 7.5, 5.5, 13.5, 5.5, 13.5, 12.5, 2.5, 12.5, "Z"]] },
        "addFolder":   { s: [[2.5, 4.5, 6.5, 4.5, 7.5, 5.5, 13.5, 5.5, 13.5, 12.5, 2.5, 12.5, "Z"], [7.5, 6.5, 7.5, 10.5], [5.5, 8.5, 9.5, 8.5]] },
        "openFolder":  { s: [[2.5, 12.5, 2.5, 3.5, 6.5, 3.5, 7.5, 4.5, 12.5, 4.5, 12.5, 7.5],
                             [6.5, 8.5, 14.5, 8.5, 10.5, 12.5, 2.5, 12.5, "Z"]] },
        // the table: a frame with a header rule and one column rule (strata stay Redux's alone)
        "tableToggle": { s: [[1.5, 2.5, 14.5, 2.5, 14.5, 13.5, 1.5, 13.5, "Z"], [1.5, 5.5, 14.5, 5.5], [5.5, 5.5, 5.5, 13.5]] },
        "before":      { s: [[1.5, 7.5, 5.5, 3.5, 9.5, 3.5, 13.5, 7.5, 9.5, 11.5, 5.5, 11.5, "Z"]], r: [[7.5, 7.5, 2, 0, 360]], m: 7.5 },
        "single":      { s: [[2.5, 3.5, 13.5, 3.5, 13.5, 12.5, 2.5, 12.5, "Z"]], m: 8 },
        // the seam stops at the frame's inner edges and carries a grip at its centre, so the glyph never reads as the
        // character for "middle" (a frame with a stroke run through it)
        "split":       { s: [[1.5, 3.5, 13.5, 3.5, 13.5, 12.5, 1.5, 12.5, "Z"], [7.5, 3.5, 7.5, 12.5]], f: [[6, 6, 9, 10]], m: 7.5 },
        "sideBySide":  { s: [[1.5, 4.5, 6.5, 4.5, 6.5, 11.5, 1.5, 11.5, "Z"], [9.5, 4.5, 14.5, 4.5, 14.5, 11.5, 9.5, 11.5, "Z"]], m: 8 },
        "compare":     { s: [[2.5, 2.5, 6.5, 2.5, 6.5, 6.5, 2.5, 6.5, "Z"], [9.5, 2.5, 13.5, 2.5, 13.5, 6.5, 9.5, 6.5, "Z"],
                             [2.5, 9.5, 6.5, 9.5, 6.5, 13.5, 2.5, 13.5, "Z"], [9.5, 9.5, 13.5, 9.5, 13.5, 13.5, 9.5, 13.5, "Z"]], m: 8 },
        // a protected area: the region's dashed edge around a solid core (the area itself, not a shield)
        // drawn as its left half and the centre dashes, mirrored about the box centre, so it is symmetric at every scale
        "protect":     { s: [[2.5, 4.5, 2.5, 2.5, 4.5, 2.5], [7.5, 2.5, 8.5, 2.5], [8.5, 13.5, 7.5, 13.5],
                             [4.5, 13.5, 2.5, 13.5, 2.5, 11.5], [2.5, 8.5, 2.5, 7.5]], f: [[6, 6, 10, 10]], m: 8 },
        // the zoom menu (the narrow status row's zoom control as its glyph): the lens alone
        "zoom":        { s: [[9.5, 9.5, 13.5, 13.5]], r: [[6.5, 6.5, 4.5, 0, 360]] },
        "zoomOut":     { s: [[9.5, 9.5, 13.5, 13.5], [4.5, 6.5, 8.5, 6.5]], r: [[6.5, 6.5, 4.5, 0, 360]] },
        "zoomIn":      { s: [[9.5, 9.5, 13.5, 13.5], [4.5, 6.5, 8.5, 6.5], [6.5, 4.5, 6.5, 8.5]], r: [[6.5, 6.5, 4.5, 0, 360]] },
        "chevronRight":{ s: [[6.5, 4.5, 9.5, 7.5, 6.5, 10.5]] },
        "chevronLeft": { s: [[9.5, 4.5, 6.5, 7.5, 9.5, 10.5]] },
        "chevronDown": { s: [[4.5, 6.5, 7.5, 9.5, 10.5, 6.5]] },
        "chevronUp":   { s: [[4.5, 9.5, 7.5, 6.5, 10.5, 9.5]] },
        "back":        { s: [[13.5, 7.5, 2.5, 7.5], [6.5, 3.5, 2.5, 7.5, 6.5, 11.5]] },
        // three dots of one computed size, spaced from the centre outward: see dotRow
        "more":        { dots: [3, 8, 13] },
        "close":       { s: [[3.5, 3.5, 11.5, 11.5], [11.5, 3.5, 3.5, 11.5]], m: 7.5 },
        "help":        { s: [[5.5, 6.5, 5.5, 5.5, 6.5, 4.5, 8.5, 4.5, 9.5, 5.5, 9.5, 6.5, 7.5, 8.5, 7.5, 9.5]], d: [[7.5, 11.5]],
                         r: [[7.5, 7.5, 6.5, 0, 360]] },
        "update":      { s: [[7.5, 1.5, 7.5, 10.5], [3.5, 6.5, 7.5, 10.5, 11.5, 6.5], [1.5, 10.5, 1.5, 13.5, 13.5, 13.5, 13.5, 10.5]] },
        "check":       { s: [[2.5, 8.5, 5.5, 11.5, 12.5, 4.5]] },
        // ready: the empty ring, nothing done to the file yet; clock, help and failed are drawn on it
        "ready":       { r: [[7.5, 7.5, 6.5, 0, 360]] },
        "clock":       { s: [[7.5, 3.5, 7.5, 7.5, 10.5, 7.5]], r: [[7.5, 7.5, 6.5, 0, 360]] },
        "working":     { r: [[8, 8, 6, 0, 270]], spin: true },
        // The warning triangle is drawn as its right half from the apex and mirrored about the apex column, so both
        // sides are the same stairs at every scale (m: the axis in grid units).
        "warning":     { s: [[7.5, 1.5, 13.5, 13.5, 7.5, 13.5], [7.5, 6.5, 7.5, 9.5]], d: [[7.5, 11.5]], m: 7.5 },
        // failed: a ring around an X drawn from the ring's own centre (x: its half-length in units) one device px lighter
        // than the stroke from 125 %, so its arms stay two lines with clear space to the ring and never fill into a dot
        // (at 125 % the 2 px stairs of a 4-unit X filled to a 6 x 6 blob, a record button)
        "failed":      { r: [[7.5, 7.5, 6.5, 0, 360]], x: 2 },
        // stop is the one filled square: an act on a running state, never confused with Single's hollow frame
        "stop":        { f: [[4, 4, 12, 12]] },
        "pause":       { s: [[5.5, 3.5, 5.5, 11.5], [9.5, 3.5, 9.5, 11.5]], m: 7.5 },
        "play":        { s: [[5.5, 2.5, 10.5, 7.5, 5.5, 12.5, "Z"]] },
        "undo":        { s: [[6.5, 2.5, 2.5, 6.5, 6.5, 10.5], [2.5, 6.5, 10.5, 6.5, 12.5, 8.5, 12.5, 10.5, 10.5, 12.5, 6.5, 12.5]] },
        "redo":        { s: [[8.5, 2.5, 12.5, 6.5, 8.5, 10.5], [12.5, 6.5, 4.5, 6.5, 2.5, 8.5, 2.5, 10.5, 4.5, 12.5, 8.5, 12.5]] },
        "reset":       { s: [[2.5, 2.5, 2.5, 6.5, 6.5, 6.5]], r: [[8, 8, 5.5, 210, 520]] },
        // a brush: a diamond tip and a 45° handle, with a small + or − at the upper left (never a ring)
        "brushAdd":    { s: [[2.5, 13.5, 2.5, 10.5, 5.5, 7.5, 8.5, 10.5, 5.5, 13.5, "Z"], [7.5, 8.5, 13.5, 2.5],
                             [3.5, 1.5, 3.5, 5.5], [1.5, 3.5, 5.5, 3.5]] },
        "brushRemove": { s: [[2.5, 13.5, 2.5, 10.5, 5.5, 7.5, 8.5, 10.5, 5.5, 13.5, "Z"], [7.5, 8.5, 13.5, 2.5],
                             [1.5, 3.5, 5.5, 3.5]] },
        "remove":      { s: [[1.5, 3.5, 13.5, 3.5], [5.5, 3.5, 5.5, 1.5, 9.5, 1.5, 9.5, 3.5],
                             [3.5, 3.5, 3.5, 13.5, 11.5, 13.5, 11.5, 3.5], [6.5, 6.5, 6.5, 10.5], [8.5, 6.5, 8.5, 10.5]] },
        // the Activity window's own form: a time line down the left with three entries of different lengths
        // beside it, the window's timeline, never a stock pulse; its rows start clear of the line, so it never reads as
        // Redux's strata, which run edge to edge
        "activity":    { s: [[3.5, 1.5, 3.5, 14.5], [6.5, 3.5, 13.5, 3.5], [6.5, 7.5, 11.5, 7.5], [6.5, 11.5, 12.5, 11.5]] },
        // The mode marks. Redux and Bolt are the Beta's strokes, unchanged.
        "modeRedux":   { s: [[2.5, 3.5, 13.5, 3.5], [2.5, 7.5, 6.5, 7.5], [9.5, 7.5, 13.5, 7.5], [2.5, 11.5, 4.5, 11.5], [7.5, 11.5, 13.5, 11.5]] },
        "modeBolt":    { s: [[11.5, 1.5, 5.5, 7.5, 10.5, 7.5, 3.5, 14.5]] },
        // Turbo, sketch A: two of Bolt's strikes shortened to 4, 3 and 5 steps, staggered so they never touch.
        "modeTurbo":   { s: [[7.5, 1.5, 3.5, 5.5, 6.5, 5.5, 1.5, 10.5], [14.5, 4.5, 10.5, 8.5, 13.5, 8.5, 8.5, 13.5]] },
        // Turbo, sketch B: Bolt's strike shortened, landing on one Redux course.
        "modeTurboB":  { s: [[12.5, 1.5, 8.5, 5.5, 12.5, 5.5, 6.5, 11.5], [1.5, 13.5, 11.5, 13.5]] }
    })

    function dev(u) {
        var k = boxDev / grid
        var h = (strokeDev % 2) ? 0.5 : 0
        var v = Math.floor(u * k - h + 0.5 - 1e-6) + h
        return Math.max(strokeDev / 2, Math.min(boxDev - strokeDev / 2, v))
    }
    function edge(u) { return Math.round(u * boxDev / grid) }

    readonly property var deviceRects: {
        var out = []
        var g = glyphData[resolvedName]
        if (!g) return out
        var s = strokeDev, k = boxDev / grid
        var list = g.s || []
        var i, j
        for (i = 0; i < list.length; ++i) {
            var p = list[i]
            var closed = p[p.length - 1] === "Z"
            var units = []
            for (j = 0; j + 1 < p.length; j += 2) units.push([p[j], p[j + 1]])
            if (closed) units.push(units[0])
            var pts = [[dev(units[0][0]), dev(units[0][1])]]
            for (j = 1; j < units.length; ++j) {
                var du = units[j][0] - units[j - 1][0], dv = units[j][1] - units[j - 1][1]
                var prev = pts[j - 1]
                if (closed && j === units.length - 1) { pts.push(pts[0]); continue }
                if (du === 0 || dv === 0) {
                    pts.push([du === 0 ? prev[0] : dev(units[j][0]), dv === 0 ? prev[1] : dev(units[j][1])])
                } else if (Math.abs(du) === Math.abs(dv)) {
                    var n = Math.max(1, Math.round(Math.abs(du) * k))
                    pts.push([prev[0] + (du > 0 ? n : -n), prev[1] + (dv > 0 ? n : -n)])
                } else {
                    var nx = Math.max(1, Math.round(Math.abs(du) * k)), ny = Math.max(1, Math.round(Math.abs(dv) * k))
                    pts.push([prev[0] + (du > 0 ? nx : -nx), prev[1] + (dv > 0 ? ny : -ny)])
                }
            }
            for (j = 1; j < pts.length; ++j) {
                var a = pts[j - 1], b = pts[j]
                if (a[0] === b[0] || a[1] === b[1]) {
                    var x0 = Math.min(a[0], b[0]) - s / 2, y0 = Math.min(a[1], b[1]) - s / 2
                    out.push([x0, y0, Math.abs(b[0] - a[0]) + s, Math.abs(b[1] - a[1]) + s, i])
                } else if (Math.abs(b[0] - a[0]) === Math.abs(b[1] - a[1])) {
                    var steps = Math.abs(b[0] - a[0]), sx = b[0] > a[0] ? 1 : -1, sy = b[1] > a[1] ? 1 : -1
                    for (var t = 0; t <= steps; ++t) out.push([a[0] + t * sx - s / 2, a[1] + t * sy - s / 2, s, s, i])
                } else {
                    // Any other slope (the warning triangle's 2:1 sides): one square per step along the long axis,
                    // stepped from the upper end and rounded half away from zero, so a mirrored side is the same stairs.
                    var top = a[1] <= b[1] ? a : b, bot = a[1] <= b[1] ? b : a
                    var ddx = bot[0] - top[0], ddy = bot[1] - top[1], m = Math.max(Math.abs(ddx), Math.abs(ddy))
                    for (var q = 0; q <= m; ++q)
                        out.push([top[0] + root.away(ddx * q / m) - s / 2, top[1] + root.away(ddy * q / m) - s / 2, s, s, i])
                }
            }
        }
        if (g.dots) {
            // one dot size per scale (2, 3, 3, 4 device px at 100 to 200 %), the middle dot on the box centre (left of it
            // by half a pixel when the size is odd), the others at one computed pitch, so every dot and gap is equal
            var size = Math.max(2, Math.round(2 * k)), pitch = Math.round(5 * k)
            var c0 = Math.floor(boxDev / 2 - size / 2)
            for (i = 0; i < g.dots.length; ++i) {
                var off = Math.round((g.dots[i] - 8) / 5) * pitch
                out.push([c0 + off, c0, size, size, i])
            }
        }
        var dots = g.d || []
        for (i = 0; i < dots.length; ++i) out.push([dev(dots[i][0]) - s / 2, dev(dots[i][1]) - s / 2, s, s, list.length])
        // fills: each far edge is placed as the mirror of the near edge's rounding, so a fill centred on the box stays
        // centred at every scale (a 4-unit core is 4, 5 or 6 device px wide and high, never 4 by 5)
        var fills = g.f || []
        for (i = 0; i < fills.length; ++i) {
            var fx0 = edge(fills[i][0]), fy0 = edge(fills[i][1])
            var fx1 = boxDev - edge(grid - fills[i][2]), fy1 = boxDev - edge(grid - fills[i][3])
            out.push([fx0, fy0, Math.max(1, fx1 - fx0), Math.max(1, fy1 - fy0), list.length])
        }
        if (g.x !== undefined && g.r) {
            // an X centred on the first ring's centre, symmetric about it at every scale, 1 device px lighter than the
            // stroke when the stroke is 2 or more
            var xc = g.r[0][0] === 8 ? boxDev / 2 : dev(g.r[0][0]), sd = s > 1 ? s - 1 : s, L = Math.round(g.x * k)
            var aligned = Math.abs(((xc - sd / 2) % 1 + 1) % 1) < 1e-6
            var n0 = aligned ? 2 * L : 2 * L - 1, p0 = aligned ? xc - L : xc - L + 0.5
            for (var xt = 0; xt <= n0; ++xt) {
                out.push([p0 + xt - sd / 2, p0 + xt - sd / 2, sd, sd, list.length])
                out.push([p0 + n0 - xt - sd / 2, p0 + xt - sd / 2, sd, sd, list.length])
            }
        }
        var rings = g.r || []
        for (i = 0; i < rings.length; ++i) {
            var rg = rings[i]
            // A ring centred on a stroke line (x.5) uses the stroke grid; one centred on the box (8) uses the box centre.
            var cx = rg[0] === 8 ? boxDev / 2 : dev(rg[0]), cy = rg[1] === 8 ? boxDev / 2 : dev(rg[1])
            var R = rg[2] * k, lo = R - s / 2, hi = R + s / 2
            var from = rg[3] + (g.spin ? root.quarter * 90 : 0), to = rg[4] + (g.spin ? root.quarter * 90 : 0)
            for (var py = Math.floor(cy - hi - 1); py <= Math.ceil(cy + hi + 1); ++py) {
                var run = -1
                for (var px = Math.floor(cx - hi - 1); px <= Math.ceil(cx + hi + 2); ++px) {
                    var ex = px + 0.5 - cx, ey = py + 0.5 - cy
                    var dist = Math.sqrt(ex * ex + ey * ey)
                    var ang = Math.atan2(ey, ex) * 180 / Math.PI
                    if (ang < 0) ang += 360
                    var inArc = to - from >= 360 || (ang >= from && ang < to) || (ang + 360 >= from && ang + 360 < to)
                    var on = dist >= lo - 0.02 && dist < hi - 0.02 && inArc
                    if (on && run < 0) run = px
                    if (!on && run >= 0) { out.push([run, py, px - run, 1, list.length]); run = -1 }
                }
            }
        }
        if (g.m !== undefined && root.mirrorOn) {
            var axis = (g.m % 1 === 0) ? g.m * boxDev / grid : dev(g.m), half = out.length
            for (i = 0; i < half; ++i) {
                var o = out[i]
                out.push([2 * axis - o[0] - o[2], o[1], o[2], o[3], o[4]])
            }
        }
        return out
    }
    function away(v) { return v < 0 ? -Math.round(-v) : Math.round(v) }

    Item {
        id: inner
        scale: 1 / root.dpr
        transformOrigin: Item.TopLeft
        width: root.boxDev
        height: root.boxDev
        Item {
            id: spinner
            width: root.boxDev
            height: root.boxDev
            Repeater {
                model: root.deviceRects.length
                Rectangle {
                    required property int index
                    readonly property var r: root.deviceRects[index] || [0, 0, 0, 0, 0]
                    visible: root.drawn >= 1 || index < Math.ceil(root.drawn * root.deviceRects.length)
                    x: r[0] + Math.round((root.shiftUnits[r[4] || 0] || 0) * root.boxDev / root.grid)
                    y: r[1]
                    width: r[2]
                    height: r[3]
                    color: root.color
                    antialiasing: false
                }
            }
        }
    }
    // Quarter turns move the arc's start, so every pixel stays on the grid; under Reduce motion the glyph is the static
    // clock instead. It turns only while it is visible and real work runs (the owner sets spinning).
    Timer {
        running: root.resolvedName === "working" && root.spinning && root.visible && !root.reduceMotion
        interval: 240
        repeat: true
        onTriggered: root.quarter = (root.quarter + 1) % 4
    }

    Component.onCompleted: if (iconName !== "" && !known) console.warn("AeIcon: unknown glyph \"" + iconName + "\"")
}
