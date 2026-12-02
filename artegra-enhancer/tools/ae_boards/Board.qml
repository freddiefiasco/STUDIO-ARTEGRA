import QtQuick
import QtQuick.Templates as T
import "../../ui/qml/ae"

// A board page (presentation: one plain face at a small size on a plain ground, one label column, fixed spacing).
// collect() gathers what the renderer measures: contrast samples (AeSample), every string drawn, and notes.
Rectangle {
    id: board
    property string title: ""
    property string note: ""
    property bool hueScan: true
    property int zoom: 0          // the renderer writes a nearest-neighbour enlargement of the whole board at this factor
    property string collected: "{}"
    default property alias content: body.data
    readonly property real scaleShown: typeof boardScale !== "undefined" ? boardScale : 1
    // the engine's own labels, read by the renderer from engine/controls.py
    readonly property var engine: typeof boardEngine !== "undefined" && boardEngine && boardEngine.protectAll ? boardEngine
        : ({ protectAll: [], protectDefault: [], looks: [], lookText: ({}), formats: [] })
    // joined into one value in sentence case: "People, furniture and objects, vehicles"
    function protectList(all) { return Ae.joinLabels(all ? engine.protectAll : engine.protectDefault) }
    color: Ae.canvas
    width: Math.ceil(Math.max(head.width, body.childrenRect.width) + 64 + 200)
    height: Math.ceil(body.y + body.childrenRect.height + 40)

    Column {
        id: head
        x: 32
        y: 28
        spacing: 4
        AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: board.title }
        AeText {
            objectName: "boardLabel"
            role: "meta"
            // the caption wraps to the board's content (at least 1200 px), so a long note never widens the board
            width: 1200      // captions wrap at 1,200 px
            wrapMode: Text.Wrap
            elide: Text.ElideNone
            text: "Rendered by the app's own QML at " + Math.round(board.scaleShown * 100) + " %, offscreen, software backend. Fonts: "
                  + (typeof boardFonts !== "undefined" ? boardFonts : "unknown") + ", plus the bundled Instrument Sans files." + (board.note !== "" ? " " + board.note : "")
        }
    }
    Item {
        id: body
        x: 32
        y: head.y + head.height + 28
        width: childrenRect.width
        height: childrenRect.height
    }

    function hexOf(c) {
        function h2(v) { var s = Math.round(v * 255).toString(16).toUpperCase(); return s.length < 2 ? "0" + s : s }
        return "#" + h2(c.r) + h2(c.g) + h2(c.b)
    }
    // The census: every visible AeText and AeIcon on the board (and in the window's overlay, where tooltips live), with
    // its painted box in board pixels (clipped by any clipping ancestor), its declared tone, and whether its words are cut
    // or run past their own box or ANY control that holds it (a chip's words past its viewer pane fail).
    // Beside it, version 4 collects what the version 3 judges found the census could not see (P1-P3):
    //   owners    every control (AeControl, or anything marked aeBounds) with its box, so the renderer fails a control
    //             that runs past the control or the board cell that holds it
    //   floats    every float surface (tooltips, menus, toasts, dialogs), so a float that covers another float's or a
    //             control's words fails, and every text box, board labels included, so two texts that overlap fail
    //   states    every control in a busy or error state with the words it says it draws (stateWords), so a busy row
    //             with a bare spinner or an error drawn nowhere fails
    //   parts     state cues that are not words (the focus ring, NE1, the hover edge, progress fill, track and tick, a
    //             checked box), so each is measured at 3:1 against the pixels around it
    function isText(item) { return item.role !== undefined && item.tabular !== undefined && item.lineCount !== undefined && item.truncated !== undefined }
    function isIcon(item) { return item.iconName !== undefined && item.deviceRects !== undefined }
    function isOwner(item) { return item.aeBounds === true }
    function intersect(r, c) {
        if (!c) return r
        var x0 = Math.max(r.x, c.x), y0 = Math.max(r.y, c.y), x1 = Math.min(r.x + r.width, c.x + c.width), y1 = Math.min(r.y + r.height, c.y + c.height)
        return Qt.rect(x0, y0, Math.max(0, x1 - x0), Math.max(0, y1 - y0))
    }
    function rectOf(item) { return item.mapToItem(board, 0, 0, item.width, item.height) }
    function outsideOf(r, br) {
        return r.x < br.x - 0.5 || r.y < br.y - 0.5 || r.x + r.width > br.x + br.width + 0.5 || r.y + r.height > br.y + br.height + 0.5
    }
    property int serial: 0
    function textBox(item) {
        var cw = item.contentWidth, ch = Math.min(item.contentHeight, Math.max(item.height, item.contentHeight))
        var px = 0
        if (item.horizontalAlignment === Text.AlignRight) px = item.width - cw
        else if (item.horizontalAlignment === Text.AlignHCenter) px = (item.width - cw) / 2
        return item.mapToItem(board, px, 0, cw, ch)
    }
    // Version 5: a clipping parent that is not a scrolling list (aeScrolls) clips by accident, so a
    // word cut by it fails whatever it says, and a control or a focusable item that runs past it fails as containment
    // (the 64 % and the Stop button v4's census passed). ctx.strict is the intersection of those clips.
    function strictlyClipped(r, strict) {
        if (!strict) return false
        var v = intersect(r, strict)
        return v.width < r.width - 0.5 || v.height < r.height - 0.5
    }
    function censusOf(item, here, clipRect, out, ctx, op) {
        var shownOp = Math.round((op === undefined ? 1 : op) * 1000) / 1000
        if (isText(item)) {
            if (item.text === "") return
            var r = textBox(item), vis = intersect(r, clipRect), id = ++serial
            if (vis.width >= 0.5 && vis.height >= 0.5)
                out.boxes.push({ id: id, text: item.text.length > 40 ? item.text.slice(0, 40) + "…" : item.text, where: here, float: ctx.float,
                                 x: vis.x, y: vis.y, w: vis.width, h: vis.height, label: item.objectName === "boardLabel" })
            if (item.objectName === "boardLabel") {
                // version 7: a caption's quoted words must be drawn on its board
                out.captions.push({ where: here, text: item.text })
                if (item.truncated) out.labelsCut.push({ where: here, text: item.text, why: "cut" })
                for (var q = 0; q < ctx.owners.length; ++q)
                    if (ctx.owners[q].name !== "cell" && outsideOf(r, ctx.owners[q].rect)) { out.labelsCut.push({ where: here, text: item.text, why: "outside its plate" }); break }
                return
            }
            var cw = item.contentWidth
            var own = item.wrapMode === Text.NoWrap && item.elide === Text.ElideNone && cw > item.width + 0.5
            var outside = false, outsideOfWhat = ""
            for (var k = 0; k < ctx.owners.length; ++k) {
                if (outsideOf(r, ctx.owners[k].rect)) { outside = true; outsideOfWhat = ctx.owners[k].name; break }
            }
            var danger = !Ae.contrastTheme && Qt.colorEqual(item.color, Ae.danger)
            for (var j = 0; j < ctx.states.length; ++j) ctx.states[j].drawn.push(item.text)
            if (danger) for (j = 0; j < ctx.states.length; ++j) ctx.states[j].dangerInk += 1
            // version 6: a word given no room of its own (its box narrower than a device pixel, or nothing laid
            // out) is not drawn, whatever a scrolling list does; roomW and laidW let the renderer fail it
            var rbox = item.mapToItem(board, 0, 0, Math.max(0, item.width), Math.max(0, item.height))
            out.census.push({ kind: "text", id: id, where: here, text: item.text.length > 80 ? item.text.slice(0, 80) + "…" : item.text, role: item.role,
                              roomW: rbox.width, laidW: r.width,
                              x: vis.x, y: vis.y, w: vis.width, h: vis.height, declared: hexOf(item.color),
                              exempt: Qt.colorEqual(item.color, Ae.text4) || Qt.colorEqual(item.color, Ae.text4Raised),
                              truncated: item.truncated || item.shortened === true, mustShow: item.mustShow === true, fullTextElsewhere: item.fullTextElsewhere === true,
                              danger: danger, overflow: own, outside: outside, outsideOf: outsideOfWhat, clipped: vis.width < r.width - 0.5,
                              clippedPart: (vis.width > 0.5 && vis.width < r.width - 0.5) || (vis.height > 0.5 && vis.height < r.height - 0.5),
                              clippedByParent: strictlyClipped(r, ctx.strict), opacity: shownOp, fadeOk: ctx.fadeOk === true,
                              owner: ctx.owners.length ? ctx.owners[0].sid : 0, order: id })
        } else if (isIcon(item) && item.iconName !== "") {
            var ir = intersect(rectOf(item), clipRect)
            var dangerGlyph = !Ae.contrastTheme && Qt.colorEqual(item.color, Ae.danger)
            for (var m = 0; m < ctx.states.length; ++m) {
                if (dangerGlyph || item.iconName === "warning" || item.iconName === "failed") ctx.states[m].dangerInk += 1
                if (item.iconName === "working" || item.iconName === "clock") ctx.states[m].busyGlyph += 1
            }
            out.census.push({ kind: "glyph", where: here, text: item.iconName, x: ir.x, y: ir.y, w: ir.width, h: ir.height,
                              // a mark's motion frame before any stroke is drawn has no ink to measure (drawn < 1 is a frame, not a state)
                              declared: hexOf(item.color), exempt: Qt.colorEqual(item.color, Ae.text4) || Qt.colorEqual(item.color, Ae.text4Raised) || item.drawn < 0.01, truncated: false, mustShow: false,
                              fullTextElsewhere: false, danger: dangerGlyph, overflow: false, outside: false, outsideOf: "", clipped: false, clippedPart: false,
                              opacity: shownOp, fadeOk: ctx.fadeOk === true })
        }
    }
    function ownerName(item) {
        var t = item.toString(), i = t.indexOf("_QML"), j = t.indexOf("(")
        var n = i > 0 ? t.slice(0, i) : (j > 0 ? t.slice(0, j) : t)
        return item.cellId !== undefined && item.cellId !== "" ? "cell" : n
    }
    // a context with some fields changed; every other field carries on (fadeOk travels down the tree)
    function sub(ctx, ch) { return Object.assign({}, ctx, ch) }
    function walk(item, cell, out, clipRect, opacity, ctx) {
        if (!item || !item.visible) return
        var op = (opacity === undefined ? 1 : opacity) * (item.opacity !== undefined ? item.opacity : 1)
        // version 7: only what is not drawn at all is left out. v6 skipped anything under
        // full opacity, so eight tooltips caught mid-fade on the 125 and 150 % boards were never counted; now a word
        // or glyph drawn below full opacity is censused and fails, unless it sits in a part that fades on purpose
        // (aeFadeOk: the marks board's Reduce motion frames)
        if (op < 0.005) return
        if (ctx === undefined) ctx = { owners: [], states: [], float: 0, strict: null, table: 0, fadeOk: false }
        if (item.aeFadeOk === true) ctx = sub(ctx, { fadeOk: true })
        var clipHere = clipRect === undefined ? null : clipRect
        var here = item.cellId !== undefined && item.cellId !== "" ? item.cellId : cell
        // a control, or anything the keyboard can reach, that a non-scrolling clipping parent cuts
        if (item !== board && ctx.strict && (isOwner(item) || item.activeFocusOnTab === true) && item.width > 0.5 && item.height > 0.5) {
            var cr = rectOf(item)
            if (strictlyClipped(cr, ctx.strict))
                out.containment.push({ where: here, what: ownerName(item) + (item.activeFocusOnTab === true ? " (reachable by Tab)" : ""),
                                       holder: "a clipping parent", box: [cr.x, cr.y, cr.width, cr.height],
                                       holderBox: [ctx.strict.x, ctx.strict.y, ctx.strict.width, ctx.strict.height] })
        }
        var next = ctx
        if (item.clip === true && item !== board) {
            clipHere = intersect(rectOf(item), clipHere)
            if (item.aeScrolls !== true)
                next = sub(next, { strict: intersect(rectOf(item), next.strict) })
        }
        if (item.readyCount !== undefined && item.rowH !== undefined)
            next = sub(next, { table: ++tableSerial })
        // the outermost controls, so a board label drawn over one fails (v5: a column of rows grown past its plate)
        if (item !== board && isOwner(item) && ownerName(item) !== "cell" && ctx.owners.filter(function (o) { return o.name !== "cell" }).length === 0 && ctx.float === 0) {
            var tr0 = intersect(rectOf(item), clipRect === undefined ? null : clipRect)     // as much of it as shows
            if (tr0.width > 0.5 && tr0.height > 0.5) out.controls.push({ where: here, what: ownerName(item), x: tr0.x, y: tr0.y, w: tr0.width, h: tr0.height })
        }
        // a control (or a board cell) that bounds what it holds; the innermost first
        if (item !== board && (isOwner(item) || (item.aeCell === true))) {
            var orect = rectOf(item)
            if (ctx.owners.length > 0 && item.aeCell !== true && orect.width > 0.5 && orect.height > 0.5 && item.aeEscapes !== true) {
                var holder = ctx.owners[0]
                if (outsideOf(orect, holder.rect))
                    out.containment.push({ where: here, what: ownerName(item), holder: holder.name, box: [orect.x, orect.y, orect.width, orect.height],
                                           holderBox: [holder.rect.x, holder.rect.y, holder.rect.width, holder.rect.height] })
            }
            next = sub(next, { owners: [{ rect: orect, name: ownerName(item), sid: ++ownerSerial }].concat(next.owners) })
        }
        // a busy or error control must draw the words it says (stateWords) and, in error, a danger word or glyph
        if (item.stateWords !== undefined && item.aeBounds === true && (item.busy === true || item.error === true) && item.wordlessStates !== true) {
            var st = { where: here, what: ownerName(item), kind: item.error === true ? "error" : "busy", words: item.stateWords, drawn: [], dangerInk: 0, busyGlyph: 0 }
            out.states.push(st)
            next = sub(next, { states: next.states.concat([st]) })
        }
        // version 5: the rules a component holds itself to (aeRules: the status row's last resort and one line, a bare
        // "Try again", a thumbnail error under Ready), and what it says with which glyph and tone (aeSaid)
        if (item.aeRules !== undefined && item.aeRules.length !== undefined)
            for (var ru = 0; ru < item.aeRules.length; ++ru) out.rules.push({ where: here, what: ownerName(item), rule: item.aeRules[ru] })
        if (item.aeSaid === true && item.saidText !== undefined && item.saidText !== "")
            out.said.push({ where: here, what: ownerName(item), text: item.saidText, glyph: item.saidGlyph || "", tone: item.saidTone || "plain" })
        // a table's right-aligned headings against their values
        if (next.table > 0 && typeof item.objectName === "string" && (item.objectName.indexOf("aeHead_") === 0 || item.objectName.indexOf("aeCell_") === 0)
                && isText(item) && item.text !== "") {
            var tb = textBox(item)
            out.columns.push({ table: next.table, where: here, key: item.objectName.slice(7), head: item.objectName.indexOf("aeHead_") === 0,
                               right: tb.x + tb.width, align: item.horizontalAlignment === Text.AlignRight || (item.parent && item.parent.layoutDirection === Qt.RightToLeft) })
        }
        if (item.isStateGrid === true) grids.push(item)
        // version 7: every state-grid cell, drawn or marked Not used, so the state matrix is generated from
        // the boards, wordless states included (a navigator at rest draws a picture and no word)
        if (item.aeCell === true && typeof item.cellId === "string" && item.cellId !== "")
            out.cells.push({ where: item.cellId, notUsed: item.notUsed !== undefined && item.notUsed !== "" })
        // a float surface (AeFloat) belongs to the item that holds it: that item's words are the float's own
        var kidsF = item.children
        for (var f = 0; f < kidsF.length; ++f) {
            var fk = kidsF[f]
            if (fk && fk.objectName === "aeFloat" && fk.visible && fk.width > 0 && fk.height > 0) {
                var fr = rectOf(fk), fid = out.floats.length + 1
                // v5: the reach of its shadow, out to one sigma of each layer, where it darkens what it
                // falls on by 6 % or more; none in a contrast theme, where floats draw no shadow
                var sSide = 0, sTop = 0, sBottom = 0
                if (!Ae.contrastTheme) for (var sl = 0; sl < Ae.shadowSpec.length; ++sl) {
                    var sg = Ae.shadowSpec[sl].blur / 2, sdy = Ae.shadowSpec[sl].dy
                    sSide = Math.max(sSide, sg); sTop = Math.max(sTop, sg - sdy); sBottom = Math.max(sBottom, sdy + sg)
                }
                out.floats.push({ id: fid, order: serial, where: here, x: fr.x, y: fr.y, w: fr.width, h: fr.height,
                                  sx: fr.x - sSide, sy: fr.y - Math.max(0, sTop), sw: fr.width + 2 * sSide, sh: fr.height + Math.max(0, sTop) + sBottom })
                next = sub(next, { float: fid })
                break
            }
        }
        censusOf(item, here, clipHere, out, next, op)
        if (isText(item)) lineRules(item, here, out)
        if (item.objectName === "aePart" && item.partName !== undefined && item.width > 0 && item.height > 0) {
            var whole = rectOf(item), pr0 = intersect(whole, clipHere)
            var isEdge = item.border !== undefined && item.border.width > 0 && Qt.colorEqual(item.color, "transparent")
            // version 6: where the part's pixels are, so a part drawn over words or a picture fails. An edge
            // is its four strokes (bw: the stroke in board px), a filled part its box. A part made to sit on a picture
            // (a ring with its halo, a pane's region outline) says so (partOverPicture); owner is the innermost control
            out.parts.push({ where: here, name: item.partName, x: pr0.x, y: pr0.y, w: pr0.width, h: pr0.height,
                             clipped: pr0.width < whole.width - 0.5 || pr0.height < whole.height - 0.5,
                             radius: item.radius !== undefined ? item.radius * (item.width > 0 ? whole.width / item.width : 1) : 0,
                             colour: hexOf(isEdge ? item.border.color : item.color), edge: isEdge,
                             bw: isEdge ? item.border.width * (item.width > 0 ? whole.width / item.width : 1) : 0,
                             openSides: item.openSides !== undefined ? item.openSides : "",
                             overPicture: item.partOverPicture === true, owner: next.owners.length ? next.owners[0].sid : 0,
                             against: item.partAgainst !== undefined ? item.partAgainst : "mode" })
        }
        if (item.objectName === "aeSample" && item.target) {
            var r = item.rw > 0 ? item.target.mapToItem(board, item.rx, item.ry, item.rw, item.rh)
                    : item.target.mapToItem(board, item.inset, item.inset, item.target.width - 2 * item.inset, item.target.height - 2 * item.inset)
            var g = (item.groundItem || item.target).mapToItem(board, item.gx, item.gy)
            out.samples.push({ name: (here !== "" ? here + ": " : "") + item.name, key: item.name, kind: item.kind, need: item.need,
                               x: r.x, y: r.y, w: r.width, h: r.height, gx: g.x, gy: g.y,
                               inkHex: item.inkHex, groundHex: item.groundHex })
        }
        if (item.objectName === "aeGlyphBox") {
            var gr = rectOf(item)
            out.glyphs.push({ name: item.glyph, where: here, ink: item.inkHex, ground: item.groundHex, symmetric: item.symmetric,
                              x: gr.x, y: gr.y, w: gr.width, h: gr.height })
        }
        if (item.objectName === "aeShadowProbe") {
            var sr = rectOf(item)
            out.shadow = { x: sr.x, y: sr.y, w: sr.width, h: sr.height, ground: item.groundHex, radius: item.radius }
        }
        if (item.objectName === "aePicture") {
            var pr = intersect(rectOf(item), clipHere)
            out.pictures.push({ x: pr.x, y: pr.y, w: pr.width, h: pr.height })
            out.pictureBoxes.push({ where: here, what: "picture", x: pr.x, y: pr.y, w: pr.width, h: pr.height, owner: next.owners.length ? next.owners[0].sid : 0 })
        }
        // version 6: a thumbnail's well is the picture's place while it loads or can't be read
        if (item.aeWell === true && item.width > 0 && item.height > 0) {
            var wr = intersect(rectOf(item), clipHere)
            out.pictureBoxes.push({ where: here, what: "thumbnail well", x: wr.x, y: wr.y, w: wr.width, h: wr.height, owner: next.owners.length ? next.owners[0].sid : 0 })
        }
        if (item.objectName !== "boardLabel" && item.objectName !== "aePicture" && item.text !== undefined && typeof item.text === "string" && item.text !== ""
                && item.font !== undefined && item.lineCount !== undefined)
            out.strings.push({ where: here, text: item.text, role: item.role !== undefined ? item.role : "" })
        if (item.showTip === true && item.tipText !== undefined && item.tipText !== "")
            out.strings.push({ where: here, text: item.tipText, role: "tooltip" })
        var kids = item.children
        for (var i = 0; i < kids.length; ++i) walk(kids[i], here, out, clipHere, op, next)
    }
    // Version 6: where wrapped words break, worked out as Text draws them (greedy at the text's
    // width, measured by its font and scaled to its drawn width). Three rules fail the board: a line that ends on an
    // article or a preposition; a sentence broken across lines although it fits on a line of its own; one word alone on
    // the last line when it is not a whole sentence. Board captions are not held to them.
    FontMetrics { id: lineMeter }
    function lineRules(item, here, out) {
        if (item.objectName === "boardLabel" || item.wrapMode === Text.NoWrap || item.lineCount < 2 || item.text === "") return
        lineMeter.font = item.font
        var paras = String(item.text).split("\n"), nat = 0, i, k
        for (i = 0; i < paras.length; ++i) nat = Math.max(nat, lineMeter.advanceWidth(paras[i]))
        var sc = nat > 0 && item.implicitWidth > 0 ? item.implicitWidth / nat : 1
        function wOf(s) { return lineMeter.advanceWidth(s) * sc }
        var room = item.width + 0.5, total = 0
        var what = String(item.text).replace(/\n/g, " / ")
        what = what.length > 70 ? what.slice(0, 70) + "…" : what
        // each paragraph (an explicit line) on its own: an item of a list is not a widow, and its break is not a break
        // inside a sentence
        for (i = 0; i < paras.length; ++i) {
            var words = paras[i].split(" "), lines = [], starts = [], line = [], n = 0
            for (k = 0; k < words.length; ++k) {
                if (line.length && wOf(line.concat([words[k]]).join(" ")) > room) { lines.push(line); starts.push(n - line.length); line = [] }
                line.push(words[k]); ++n
            }
            lines.push(line); starts.push(n - line.length)
            total += lines.length
            if (lines.length < 2) continue
            for (var j = 0; j < lines.length - 1; ++j) {
                var lastWord = String(lines[j][lines[j].length - 1] || "").split(" ").pop().toLowerCase()
                if (Ae.glueWords.indexOf(lastWord) >= 0) out.rules.push({ where: here, what: "words", rule: "a line ends on '" + lastWord + "': " + what })
            }
            var sents = Ae.sentencesOf(paras[i]), s0 = 0, lastSentWords = 1
            for (var q = 0; q < sents.length; ++q) {
                var cnt = sents[q].split(" ").length, s1 = s0 + cnt
                for (k = 1; k < starts.length; ++k)
                    if (starts[k] > s0 && starts[k] < s1 && wOf(sents[q]) <= item.width + 0.5) {
                        out.rules.push({ where: here, what: "words", rule: "a sentence broken although it fits on a line of its own: " + what }); break
                    }
                lastSentWords = cnt
                s0 = s1
            }
            if (lines[lines.length - 1].length === 1 && lastSentWords > 1 && n >= 3)
                out.rules.push({ where: here, what: "words", rule: "one word alone on the last line: " + what })
        }
    }
    // Version 7: what is still on its way when the renderer is about to capture: a
    // tooltip asked for but not yet fully open (its 500 ms delay or its 100 ms fade), or anything drawn between
    // transparent and opaque. The renderer waits until this is empty and fails the board if it never is.
    property string settledInfo: ""
    function checkSettled() {
        Ae.layoutTick++             // every ring and bar finds its device pixels again before the capture
        var pending = []
        function look(item, fade, where) {
            if (!item || !item.visible) return
            var f = fade || item.aeFadeOk === true
            var here = item.cellId !== undefined && item.cellId !== "" ? item.cellId : where
            if (!f && item.opacity !== undefined && item.opacity > 0.005 && item.opacity < 0.995)
                pending.push({ where: here, what: "drawn at opacity " + Math.round(item.opacity * 100) / 100 })
            if (item.tipShown === true && item.tipFloat && item.tipFloat.opened !== true)
                pending.push({ where: here, what: "a tooltip asked for and not yet open" })
            var kids = item.children
            for (var i = 0; i < kids.length; ++i) look(kids[i], f, here)
        }
        look(board, false, "")
        if (T.Overlay.overlay) look(T.Overlay.overlay, false, "overlay (tooltips)")
        settledInfo = JSON.stringify(pending)
    }
    property int tableSerial: 0
    property int ownerSerial: 0
    property var grids: []
    function collect() {
        var out = { samples: [], strings: [], pictures: [], pictureBoxes: [], glyphs: [], census: [], shadow: null, notes: board.note, hueScan: board.hueScan,
                    zoom: board.zoom, boxes: [], labelsCut: [], containment: [], floats: [], states: [], parts: [],
                    rules: [], said: [], columns: [], steps: [], controls: [], captions: [], cells: [] }
        serial = 0
        tableSerial = 0
        ownerSerial = 0
        grids = []
        walk(board, "", out)
        if (T.Overlay.overlay) {
            // each popup in the overlay (a tooltip) is one float of its own
            var pops = T.Overlay.overlay.children
            for (var i = 0; i < pops.length; ++i) walk(pops[i], "overlay (tooltips)", out, undefined, 1, { owners: [], states: [], float: 0, strict: null, table: 0, fadeOk: false })
        }
        // version 5: the steps a state grid asks for (hover against pressed, chosen against
        // focused), as two points in board pixels; the renderer reads their colours and needs 1.1:1 between them
        for (var g = 0; g < grids.length; ++g) out.steps = out.steps.concat(grids[g].stepPoints(board))
        if (board.twins !== undefined) out.twins = board.twins
        collected = JSON.stringify(out)
    }
}
