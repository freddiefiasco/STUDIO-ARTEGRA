import QtQuick
import "../ae"
import "logic.js" as L

// The Upscale dialog, before every batch. Left: the queue with each result's exact
// name (the service's own naming rule: <name>_cu<scale>x plus the mode's suffix, then the next free number),
// its size, mode and time. Right: Save to, Name, Format, Colour and Settings file, each with a one-line consequence.
// Foot: the total time with its clock, Cancel, Start (white). Ctrl+Enter opens it with Start focused; Enter starts.
// Honest fallbacks: Save to is the one output folder until per-image destinations land; the
// name pattern is the service's fixed one; colour is sRGB until profiles are kept; the settings file is
// always written beside each result until the service can leave it out. Each says so in its line.
// (/health output), and the halo caveat's factor is its controls answer's; a field the service does not send, or a
// value the design has no words for, leaves its line out, never a constant in its place.
ScreenDialog {
    id: dlg
    property var session: null
    property var app: null
    property string format: "png8"
    readonly property var queue: session ? session.readyChecked : []
    readonly property string folder: app ? app.outputFolder : ""
    readonly property bool hasDrafts: queue.some(function (im) { return im.settings.mode !== "standard" })
    // Halo Reduction (beta) by the session's one rule: the images that will run with it, and those whose
    // settings carry it on a service that can't take it yet (said as Not available, never as On)
    readonly property int haloCount: queue.filter(function (im) { return !!session && session.haloOn(im) }).length
    readonly property int haloStored: queue.filter(function (im) { return !!im.settings.haloReduction }).length
    readonly property bool haloShown: haloCount > 0 || haloStored > 0
    readonly property string haloValue: haloCount === 0 ? "Not available" : (haloCount === queue.length ? "On" : "On for " + L.grouped(haloCount) + " of " + L.grouped(queue.length))
    // the factor from which it may lighten thin dark lines, as the service lists it (/api/controls halo_reduction
    readonly property var haloControl: session && session.controls && session.controls.halo_reduction ? session.controls.halo_reduction : null
    readonly property int haloCaveatFrom: haloControl && Number(haloControl.caveat_from_factor) > 0 ? Number(haloControl.caveat_from_factor) : 0
    // its consequence, as every Output field has one: what it does, its caveat when an image with it is at
    // the listed factor or more, where the mixed batch's images are marked, or why it can't run. While the service lists it,
    // an image with it on that still runs without it is a Turbo image, which it has not been tested with
    // (the dialog said the engine could not reduce halos)
    readonly property string haloLine: haloCount === 0 ? (session && session.haloAdvertised ? "Not tested with Turbo yet, so these images run without it."
                                                          : "This engine can't reduce halos yet, so these images run without it.")
        : (haloCount < queue.length ? "The queue marks the " + (haloCount === 1 ? "image that has it." : L.grouped(haloCount) + " that have it.")
        : (haloCaveatFrom > 0 && queue.some(function (im) { return im.settings.scale >= haloCaveatFrom })
           ? "May lighten thin dark lines from " + L.scaleWord(haloCaveatFrom) + "." : "Softens light and dark outlines at edges."))
    // ------------------------------------------------ the service's output facts (/health output)
    readonly property var output: session && session.health && session.health.output ? session.health.output : null
    // Colour in the design's words for the one value it names; any other value is left out (no words are coined for it)
    readonly property string colourValue: output && output.colour === "srgb" ? "sRGB" : ""
    readonly property bool colourShown: colourValue !== ""
    readonly property string colourLine: colourValue !== "" && output.converts_profiles === true ? "Adobe RGB and P3 sources are converted." : ""
    // the depth the engine works in, and the chosen format's own depth (the format list is the window's: L.FORMAT_LABELS)
    readonly property int processingBits: output && Number(output.processing_bits) > 0 ? Number(output.processing_bits) : 0
    readonly property int formatBits: format === "png16" || format === "tiff16" ? 16 : 8
    // a consequence only where there is one ("8-bit file" restated "PNG 8-bit"): a file deeper than the engine
    // works in, or JPEG's lost transparency (a format's own fact)
    readonly property string formatLine: processingBits > 0 && formatBits > processingBits ? formatBits + "-bit file, processed in " + processingBits + "-bit."
        : (format === "jpeg" ? "Transparency is filled in a JPEG." : "")
    // the settings file beside each result, said only while the service writes one (output.sidecar)
    readonly property bool sidecarShown: !!output && output.sidecar === true
    readonly property string sidecarValue: sidecarShown ? "Beside each result" : ""
    // ------------------------------------------------ a lighter setting to fit memory (1.3 A)
    // The rule (1.3 A): a supersample lightened to fit memory always comes with a note that says so. The service marks such a plan (/api/inputs
    // merge must confirm); this dialog has no slot for it in the design of record, so it is wired here
    // for the walks' reports and drawn nowhere yet. An answer with no flag says nothing.
    function lighterNote(im) {
        var sc = im && im.scales ? im.scales[String(im.settings.scale)] : null
        if (!sc || sc.ram_limited !== true) return ""
        var notes = sc.text && sc.text.notes ? sc.text.notes : []
        return notes.length ? String(notes[0]) : ""
    }
    readonly property var lighterRows: queue.map(function (im) { return lighterNote(im) })
    readonly property int lighterCount: queue.filter(function (im) { var sc = im.scales ? im.scales[String(im.settings.scale)] : null; return !!sc && sc.ram_limited === true }).length
    // the word a queue row carries under its mode when the image runs with it
    function haloWord(im) { return session && session.haloOn(im) ? "Halo" : "" }
    // the folder that tells two rows apart when their result names are the same: the image's own
    // folder's name, under the result name, on those rows only
    function fromWord(i) {
        var n = String(names[i] || "").toLowerCase()
        if (n === "" || names.filter(function (x) { return String(x).toLowerCase() === n }).length < 2) return ""
        var f = String(queue[i].path || "").replace(/[\\/][^\\/]*$/, "").replace(/^.*[\\/]/, "")
        return f !== "" ? "from " + f : ""
    }
    readonly property bool draftsOn: app ? app.draftsOn : true
    // the folders the images come from: one Save to for all of them is said, never implied
    readonly property var sourceFolders: {
        var m = {}
        queue.forEach(function (im) { var p = String(im.path || ""); if (p !== "") m[p.replace(/[\\/][^\\/]*$/, "").toLowerCase()] = true })
        return Object.keys(m)
    }
    // the name's fixed part for the queue (said in words, not as a pattern), read from the
    // names the queue is given, so the one rule (L.resultName) says it: each name less its stem, its extension and a
    // taken name's number
    readonly property string nameSuffix: {
        var seen = []
        for (var i = 0; i < names.length && i < queue.length; ++i) {
            var s = String(names[i]).slice(serviceStem(queue[i].name).length).replace(/\.[^.]+$/, "").replace(/_\d+$/, "")
            if (seen.indexOf(s) < 0) seen.push(s)
        }
        return seen.join(", ")
    }
    // the queue's and the output column's measures (named)
    readonly property int outputW: 320
    readonly property int sizeW: 120
    readonly property int modeW: 92
    readonly property int timeW: 104
    readonly property int rowH: 40                // room for a quiet second line: Halo, or the folder
    readonly property int headH: 53               // the queue's title line, its column heads and their rule
    readonly property int visibleRows: Math.max(4, Math.min(11, queue.length))
    readonly property int headsY: 28
    readonly property int headsH: 24
    readonly property int thumb: 24               // the row's thumbnail, centred in the 40 px row
    readonly property int nameX: 32               // the thumbnail and its 8 px gap
    title: "Upscale " + L.plural(queue.length, "image", "images")
    // wider where the window has room, so a studio's long result names stand whole in the queue (at 1920 x 1080 the
    // 1,040 px dialog cut a 48-character name it drew whole at 960 x 540)
    readonly property int wideFrom: 1600          // a window this wide or wider takes the wider dialog
    readonly property int wideExtra: 160          // the queue's name column's extra room there
    dialogWidth: width >= wideFrom ? Ae.dialogUpscale + wideExtra : Ae.dialogUpscale
    footNote: app ? app.dialogTimeWords() : ""
    actions: [{ text: "Cancel", kind: "secondary", value: "cancel" },
              { text: "Start", kind: "primary", value: "start", disabled: queue.length === 0 || (folder === "" && !besideAll), reason: folder === "" && !besideAll ? "Choose where the results are saved." : Ae.say.noneReady }]
    onOpenChanged: if (open) format = queue.length ? (L.shared(queue, "outputFormat") || queue[0].settings.outputFormat || "png8") : "png8"
    // Enter starts; Ctrl+Enter, the key that opened the dialog, never starts it as well (G5: a second
    // Ctrl+Enter started the batch and the keys after it reached the workspace)
    // A held Enter starts nothing (its repeats reached here from Cancel, and from Ctrl+Enter once Ctrl was
    // let go), and Enter starts only what Start would (it started with no folder chosen while Start was disabled)
    readonly property bool canStart: actions.length > 1 && !actions[1].disabled
    Keys.onReturnPressed: (e) => { if (canStart && !e.isAutoRepeat && !(e.modifiers & (Qt.ControlModifier | Qt.AltModifier))) close("start"); e.accepted = true }
    Keys.onEnterPressed: (e) => { if (canStart && !e.isAutoRepeat && !(e.modifiers & (Qt.ControlModifier | Qt.AltModifier))) close("start"); e.accepted = true }
    // a queue longer than its list scrolls by page from the keyboard; stacked, the dialog's body holds it whole and
    // scrolls (ScreenDialog; the later rows' names, sizes and times needed a mouse)
    function pageScroll(dir) {
        if (stacked) return scrollBody(dir)
        var room = Math.max(0, q.contentHeight - q.height)
        if (room <= 0) return false
        q.contentY = Math.max(0, Math.min(room, q.contentY + dir * Math.max(rowH, q.height - rowH)))
        return true
    }

    // a queue row's time, as its Time column draws it (the capture reports it beside the footer's)
    function rowTime(im) {
        var m = session ? session.readyMinutes(im) : null
        return m !== null ? L.durationWords(m) : "Estimating…"
    }
    // the results this session knows, by the folder each is in: a name is taken only in its own folder (one flat map
    // promised '_cu2x_2.png' to an image whose result goes to another folder, where no name is taken)
    function takenMap() {
        var m = {}
        if (!session) return m
        session.images.forEach(function (im) { (im.versions || []).forEach(function (v) {
            if (v.output) take(m, v.output.replace(/[\\/][^\\/]*$/, ""), v.output.replace(/^.*[\\/]/, ""))
        }) })
        return m
    }
    // The service skips a name whose result or settings file (<name>.json, written beside every result) is already in
    // the folder (service/images.py output_candidates), so a result takes its name in every format: after a PNG result
    readonly property var formatExts: {
        var seen = []
        for (var k in L.FORMAT_EXT) if (seen.indexOf(L.FORMAT_EXT[k]) < 0) seen.push(L.FORMAT_EXT[k])
        return seen
    }
    function take(m, folderPath, fileName) {
        var f = folderKey(folderPath)
        if (!m[f]) m[f] = {}
        var file = String(fileName).toLowerCase(), base = file.replace(/\.[^.]+$/, "")
        m[f][file] = true
        formatExts.forEach(function (e) { m[f][base + e] = true })
    }
    function folderKey(f) { return String(f || "").replace(/[\\/]+$/, "").toLowerCase() }
    // where each queued image's result goes: the session's one rule (Session.destinationOf), which the job uses too
    function destOf(im) { return session ? session.destinationOf(im, folder, draftsOn, beside) : folder }
    // The stem the service names a result from (service/images.py safe_stem): the file name less its extension, with
    // surrounding spaces and trailing dots and spaces trimmed, characters Windows refuses replaced, and cut at its
    // length; a name that is only a leading dot keeps it. L.resultName is the rule's other half: it is given this
    // stem with a stand-in extension, which it takes off (tests/test_early_wp4_results.py holds the two to the service).
    readonly property int stemMax: 150
    function serviceStem(name) {
        var base = String(name).replace(/\\/g, "/").replace(/^.*\//, "")
        var stem = base.slice(1).indexOf(".") >= 0 ? base.slice(0, base.lastIndexOf(".")) : base
        stem = stem.trim() || "image"
        stem = stem.replace(/[<>:\x22\/\\|?*\x00-\x1f]/g, "_").replace(/[. ]+$/, "")
        return (stem || "image").slice(0, stemMax)
    }
    function nameOf(im, taken) { return L.resultName(serviceStem(im.name) + ".x", im.settings.scale, im.settings.mode, format, taken) }
    // the first queued name that took the next free number (empty when no name in this batch is taken)
    function bareName(i) { return nameOf(queue[i], null) }
    readonly property string numbered: { for (var i = 0; i < names.length; ++i) if (names[i] !== bareName(i)) return names[i]; return "" }
    // the example of the naming itself: the first name with no number, so the two examples show two things
    readonly property string plainExample: { for (var i = 0; i < names.length; ++i) if (names[i] === bareName(i)) return names[i]; return names.length ? names[0] : "" }
    FontMetrics { id: nameMeter; font: Ae.font("body") }
    // a name that may break after its underscores (a zero-width space after each), so a long example wraps whole
    function wrapName(n) { return String(n || "").replace(/_/g, "_\u200b") }
    // a queue name cut the one way: "Sample01_…View-01_cu2x.png", the prefix kept, then whole words from the end
    FontMetrics { id: exampleMeter; font: Ae.font("meta", true) }
    // whether an example broken after its underscores stands whole on two lines of this room (greedy, as Text wraps)
    function exampleFits(n, room) {
        var segs = String(n || "").replace(/_/g, "_").split(""), lines = 1, cur = 0
        for (var i = 0; i < segs.length; ++i) {
            var w = exampleMeter.advanceWidth(segs[i])
            if (cur > 0 && cur + w > room) { lines += 1; cur = 0 }
            if (w > room) { lines += Math.ceil(w / room) - 1; cur = w - (Math.ceil(w / room) - 1) * room } else cur += w
        }
        return lines <= 2
    }
    // an example: whole on two lines broken after an underscore, or, when even two lines can't hold it (the
    // stress names), cut on one line between words, its prefix and its tail kept, as version 6 cut every example
    function exampleText(n, room) {
        if (n === "") return ""
        return exampleFits(n, room - 2) ? wrapName(n) : Ae.elideName(n, room - 4, function (t) { return exampleMeter.advanceWidth(t) }, [])
    }
    // the queue's names cut one way for every row: the project prefix, an ellipsis, and the same number of
    // whole words from the end on every cut row, the fewest any cut row can hold, so the cut names line up
    function nameParts(name) {
        var head = (name.match(/^[^_\-. ]+[_\-. ]/) || [""])[0]
        return { head: head, toks: name.slice(head.length).match(/[^_\-. ]+|[_\-. ]/g) || [] }
    }
    function tailOf(toks, words) {
        var n = 0
        for (var k = toks.length - 1; k >= 0; --k) {
            if (/^[_\-. ]$/.test(toks[k])) continue
            var free = /^\d+$/.test(toks[k]) && toks[k - 1] === "_" && toks[k + 1] === "."
            if (!free && ++n === words) return toks.slice(k).join("")
        }
        return toks.join("")
    }
    function fittingWords(name, room, w) {
        var p = nameParts(name), best = 0
        for (var words = 1; words <= p.toks.length; ++words) { if (w(p.head + "…" + tailOf(p.toks, words)) <= room) best = words; else break }
        return best
    }
    // Where every result goes, one sentence built from the batch (W6; P2-1: v3 joined the generic line to a drafts clause
    // and said all three Bolt drafts went to the finals' folder, "in its Drafts folder"):
    // the finals' folder and the drafts' folder each named with their counts, then the images' own folders when there
    // are several, with what to do to keep each project's results beside it
    readonly property string draftsFolder: folder === "" ? "" : folder.replace(/[\\/]+$/, "") + "\\Drafts"
    readonly property var draftModes: {
        var m = []
        queue.forEach(function (im) { var k = im.settings.mode; if (k !== "standard" && m.indexOf(k) < 0) m.push(k) })
        return m.sort().map(function (k) { return Ae.modeLabel(k) })
    }
    // v5: with images from several folders the dialog opens on Enhanced in each image's folder (one job per
    // folder, Session.startGroups); the one output folder stays a choice under Save to
    readonly property bool beside: !!app && app.saveBeside && sourceFolders.length > 1
    // every image has a folder of its own to save beside; one without a path would fall back to the one output folder
    readonly property bool besideAll: beside && queue.every(function (im) { return String(im.path || "") !== "" })
    readonly property string saveToLine: {
        if (folder === "" && !beside) return "No folder is chosen yet."
        var n = queue.length
        var drafts = draftsOn ? queue.filter(function (im) { return im.settings.mode !== "standard" }).length : 0
        var finals = n - drafts
        var kind = draftModes.join(" and ") + (drafts === 1 ? " draft" : " drafts")
        var where
        if (beside) {
            if (drafts === 0) where = "Each result goes to a folder named Enhanced inside its image's folder."
            else if (finals === 0) where = "All " + L.grouped(n) + " are " + kind + " and go to Enhanced\\Drafts inside each image's folder."
            else where = L.plural(finals, "final goes", "finals go") + " to a folder named Enhanced inside each image's folder, " + L.grouped(drafts) + " " + kind + " to Enhanced\\Drafts."
            // a result upscaled again stays in its own Enhanced folder, never Enhanced\Enhanced
            var again = queue.filter(function (im) { return /(^|[\\/])Enhanced$/i.test(String(im.path || "").replace(/[\\/][^\\/]*$/, "")) }).length
            // and named with a second suffix, said rather than left to read as a fault (the name rule is the
            // service's)
            if (again > 0) where += " " + (again === 1 ? "An image already in an Enhanced folder is saved in that folder, its name taking a second suffix." : L.grouped(again) + " images already in Enhanced folders are saved in those folders, their names taking a second suffix.")
            return where + " The images come from " + sourceFolders.length + " folders."
        }
        if (drafts === 0) where = (n === 1 ? "The result goes to " : "All " + L.grouped(n) + " results go to ") + folder + "."
        else if (finals === 0) where = (n === 1 ? "The result is a " + kind + " and goes to " : "All " + L.grouped(n) + " are " + kind + " and go to ") + draftsFolder + "."
        else where = L.plural(finals, "final goes", "finals go") + " to " + folder + ". " + L.grouped(drafts) + " " + kind + (drafts === 1 ? " goes" : " go") + " to " + draftsFolder + "."
        if (sourceFolders.length > 1) where += " The images come from " + sourceFolders.length + " folders, and every result goes to this one."
        return where
    }
    readonly property real queueRoom: q.width - nameX - sizeW - modeW - timeW - Ae.sp8 - 2
    // Every cut row drops the same leading words after the project prefix, so the tails start at the same word and line
    // up ("Sample01_…VIS_View-01_REV-D_cu2x_bolt.png" over "Sample01_…VIS_Aerial-01_REV-D_cu2x.png"; v3 kept the same number of
    // words from the end, so a draft's extra word moved its cut one word along). The
    // cut is the fewest words that lets every cut row fit; a name that fits stays whole.
    function wordStarts(name) {
        var p = nameParts(name), at = [], n = 0
        for (var k = 0; k < p.toks.length; ++k) if (!/^[_\-. ]$/.test(p.toks[k]) && (k === 0 || /^[_ ]$/.test(p.toks[k - 1]))) at.push(k)
        return { p: p, at: at }
    }
    function cutFrom(name, j) {
        var ws = wordStarts(name)
        return j >= ws.at.length ? name : ws.p.head + "…" + ws.p.toks.slice(ws.at[j]).join("")
    }
    readonly property int queueDrop: {
        var w = function (t) { return nameMeter.advanceWidth(t) }, need = 0
        for (var i = 0; i < names.length; ++i) {
            if (w(names[i]) <= queueRoom) continue
            var n = wordStarts(names[i]).at.length, j = 1
            while (j < n - 1 && w(cutFrom(names[i], j)) > queueRoom) ++j
            need = Math.max(need, j)
        }
        return need
    }
    // The aligned tails stand only while every cut row still differs from the others and fills 90 % of its room;
    // otherwise each row takes the table's cut, keeping the word that tells it from its neighbours (two 110-character
    // names that differ in the middle, REV-D and REV-E, both drew "Sample01_…v2_cu2x.png" in 126 of 257 px)
    readonly property bool queueAligned: {
        if (queueDrop <= 0) return false
        var w = function (t) { return nameMeter.advanceWidth(t) }, seen = {}
        for (var i = 0; i < names.length; ++i) {
            if (w(names[i]) <= queueRoom) continue
            var c = cutFrom(names[i], queueDrop)
            if (w(c) > queueRoom || w(c) < 0.9 * queueRoom) return false
            if (seen[c] !== undefined && seen[c] !== names[i]) return false
            seen[c] = names[i]
        }
        return true
    }
    // Without aligned tails, each cut row keeps the project prefix and the longest whole tail that fits, so the rows
    // share one shape and differ only where their names do (the table's cut gave one row a different head where a glyph's
    // width decided, "Sample01_2026_…View-01_…" over "Sample01_…VIS_View-02_…"). A row whose tail form fills
    // under 90 % of its room, or draws the same words as another row, takes the table's cut against its neighbours.
    function rowTail(name, room, w) {
        var ws = wordStarts(name)
        // a tail starts at a word, never at a dash or a bracket ("Café …– façade" read as a typo)
        for (var j = 1; j < ws.at.length; ++j) {
            var c = cutFrom(name, j), tail = c.slice(c.indexOf("…") + 1)
            if (c !== name && w(c) <= room && !/^[\s–—\-_.,;:()\[\]]/.test(tail)) return c
        }
        return ""
    }
    readonly property var queueTails: {
        var w = function (t) { return nameMeter.advanceWidth(t) }, out = [], count = {}
        for (var i = 0; i < names.length; ++i) {
            var t = w(names[i]) <= queueRoom ? "" : rowTail(names[i], queueRoom, w)
            if (t !== "" && w(t) < 0.9 * queueRoom) t = ""
            out.push(t)
            if (t !== "") count[t] = (count[t] || 0) + 1
        }
        return out.map(function (t) { return t !== "" && count[t] === 1 ? t : "" })
    }
    function queueName(name, room, meta, index) {
        var w = function (t) { return (meta ? exampleMeter : nameMeter).advanceWidth(t) }
        if (name === "" || w(name) <= room) return name
        var cut = queueAligned ? cutFrom(name, queueDrop) : ""
        if (cut !== "" && cut !== name && w(cut) <= room) return cut
        var tail = !meta && index !== undefined && !queueAligned ? (queueTails[index] || "") : ""
        if (tail !== "" && w(tail) <= room) return tail
        var near = index === undefined ? [] : [index > 0 ? names[index - 1] : "", index + 1 < names.length ? names[index + 1] : ""]
        return Ae.elideName(name, room, w, near)
    }
    readonly property var names: {
        var taken = takenMap(), out = []
        for (var i = 0; i < queue.length; ++i) {
            var dest = destOf(queue[i]), k = folderKey(dest)
            if (!taken[k]) taken[k] = {}
            var n = nameOf(queue[i], taken[k])
            take(taken, dest, n)
            out.push(n)
        }
        return out
    }

    // Under 1000 px (the window below 1032 px wide: 1080p at 200 %, the compact state) the queue stands over the
    // output, each at the dialog's whole width, and the body scrolls (at 960 x 540 the Output column ran past the
    // window's edge, "Enhanced in eac")
    readonly property bool stacked: panelWidth < 1000
    readonly property real contentW: panelWidth - 2 * Ae.sp24
    // stacked, the queue takes its full height inside the dialog's one scrolling body, so no list scrolls inside it
    // (two scroll tracks side by side at 960 x 540)
    readonly property int stackedRows: Math.max(1, queue.length)
    Item {
        x: Ae.sp24
        width: dlg.contentW
        height: dlg.stacked ? queueBox.height + Ae.sp32 + 1 + outputColumn.height + Ae.sp8
                            : Math.max(dlg.headH + dlg.visibleRows * dlg.rowH, outputColumn.height)
        // ------------------------------------------------ the queue
        Item {
            id: queueBox
            width: dlg.stacked ? parent.width : parent.width - dlg.outputW - 2 * Ae.sp24 - 1
            height: dlg.stacked ? dlg.headH + dlg.stackedRows * dlg.rowH : parent.height
            AeText { role: "bodyStrong"; text: "Queue (" + L.grouped(dlg.queue.length) + ")"; color: Ae.ink("text1", Ae.float) }
            // the heads over the list's own width, so Time's head and its values end on one edge, clear of the
            // scroll track
            Row {
                y: dlg.headsY
                width: parent.width - Ae.sp8
                height: dlg.headsH
                AeText { width: parent.width - dlg.sizeW - dlg.modeW - dlg.timeW; leftPadding: dlg.nameX; role: "meta"; text: "Result name"; color: Ae.ink("text3", Ae.float) }
                AeText { width: dlg.sizeW; role: "meta"; text: "Size"; horizontalAlignment: Text.AlignRight; rightPadding: Ae.sp12; color: Ae.ink("text3", Ae.float) }
                AeText { width: dlg.modeW; role: "meta"; text: "Mode"; color: Ae.ink("text3", Ae.float) }
                AeText { width: dlg.timeW; role: "meta"; text: "Time"; horizontalAlignment: Text.AlignRight; rightPadding: Ae.sp4; color: Ae.ink("text3", Ae.float) }
            }
            Rectangle { y: dlg.headH - 1; width: parent.width; height: 1; color: Ae.floatEdge }
            ListView {
                id: q
                objectName: "upscaleQueue"
                y: dlg.headH
                width: parent.width - Ae.sp8
                height: parent.height - dlg.headH
                clip: true
                model: dlg.queue.length
                interactive: !dlg.stacked
                boundsBehavior: Flickable.StopAtBounds
                delegate: Item {
                    required property int index
                    readonly property var im: dlg.queue[index]
                    width: q.width
                    height: dlg.rowH
                    Rectangle { y: parent.height - 1; width: parent.width; height: 1; color: Ae.floatEdge; opacity: 1 }
                    Image {
                        x: 0; y: (dlg.rowH - dlg.thumb) / 2; width: dlg.thumb; height: dlg.thumb
                        source: dlg.session ? dlg.session.service.mediaUrl(im.thumbPath) : ""
                        fillMode: Image.PreserveAspectCrop
                        sourceSize.width: 2 * dlg.thumb
                        smooth: true
                    }
                    readonly property string from: dlg.fromWord(index)
                    readonly property string halo: dlg.haloWord(im)
                    AeText {
                        id: resultName
                        x: dlg.nameX
                        width: parent.width - dlg.nameX - dlg.sizeW - dlg.modeW - dlg.timeW - Ae.sp8
                        y: parent.from !== "" ? (dlg.rowH - Ae.lineOf("body") - Ae.lineOf("meta")) / 2 : (dlg.rowH - height) / 2
                        // one form for every row: the project prefix, an ellipsis, then the longest run
                        // of whole words from the end that fits, so the queue's names line up and keep their changing tail
                        // (v2 cut each name by its neighbours and left "Sample01_…House_VIS_View-01…" beside "Sample01_…VIS_View-02…")
                        text: dlg.queueName(dlg.names[index] || "", width - 2, false, index)
                        shortened: text !== (dlg.names[index] || "")
                        cutRoom: width - 2
                        wholeText: dlg.names[index] || ""
                        cutRule: dlg.queueAligned ? "tail" : ""
                        elide: Text.ElideNone
                        color: Ae.ink("text1", Ae.float)
                        fullTextElsewhere: true
                    }
                    AeText {
                        objectName: "upscale_rowFrom"
                        visible: parent.from !== ""
                        x: dlg.nameX
                        y: resultName.y + Ae.lineOf("body")
                        width: resultName.width
                        role: "meta"
                        text: parent.from
                        color: Ae.ink("text2", Ae.float)
                    }
                    AeText {
                        x: parent.width - dlg.sizeW - dlg.modeW - dlg.timeW
                        width: dlg.sizeW
                        anchors.verticalCenter: parent.verticalCenter
                        tabular: true
                        horizontalAlignment: Text.AlignRight
                        rightPadding: Ae.sp12
                        text: Ae.nb(L.sizeWords(im.w * im.settings.scale, im.h * im.settings.scale))
                        color: Ae.ink("text1", Ae.float)
                    }
                    Row {
                        id: modeCell
                        x: parent.width - dlg.modeW - dlg.timeW
                        width: dlg.modeW
                        y: parent.halo !== "" ? (dlg.rowH - Ae.lineOf("body") - Ae.lineOf("meta")) / 2 : (dlg.rowH - height) / 2
                        spacing: Ae.sp8
                        AeModeMark { mode: im.settings.mode; color: Ae.ink("text2", Ae.float); anchors.verticalCenter: parent.verticalCenter }
                        AeText { text: Ae.modeLabel(im.settings.mode); color: Ae.ink("text1", Ae.float) }
                    }
                    // Halo Reduction (beta) under the mode it runs with, so a mixed batch is traced row by row
                    AeText {
                        objectName: "upscale_rowHalo"
                        visible: parent.halo !== ""
                        x: modeCell.x + Ae.icon + Ae.sp8
                        y: modeCell.y + Ae.lineOf("body")
                        role: "meta"
                        text: parent.halo
                        color: Ae.ink("text2", Ae.float)
                    }
                    AeText {
                        x: parent.width - dlg.timeW
                        width: dlg.timeW
                        anchors.verticalCenter: parent.verticalCenter
                        horizontalAlignment: Text.AlignRight
                        rightPadding: Ae.sp4
                        tabular: true
                        text: Ae.nb(dlg.rowTime(im))
                        color: Ae.ink("text2", Ae.float)
                    }
                }
            }
            AeScrollBar {
                x: parent.width - Ae.scrollTrack
                y: q.y
                width: Ae.scrollTrack
                height: q.height
                visible: q.contentHeight > q.height + 0.5
                size: q.visibleArea.heightRatio
                position: q.visibleArea.yPosition
                onMoved: (p) => q.contentY = p * q.contentHeight
            }
        }
        Rectangle { x: dlg.stacked ? 0 : queueBox.width + Ae.sp24; y: dlg.stacked ? queueBox.height + Ae.sp16 : 0
                    width: dlg.stacked ? parent.width : 1; height: dlg.stacked ? 1 : parent.height; color: Ae.floatEdge }
        // ------------------------------------------------ the output
        Column {
            id: outputColumn
            x: dlg.stacked ? 0 : queueBox.width + 2 * Ae.sp24 + 1
            y: dlg.stacked ? queueBox.height + Ae.sp32 + 1 : 0
            width: dlg.stacked ? parent.width : dlg.outputW
            spacing: Ae.sp4
            AeText { role: "bodyStrong"; text: "Output"; color: Ae.ink("text1", Ae.float) }
            Item { width: 1; height: Ae.sp8 }
            AeSelect {
                id: saveTo
                objectName: "upscale_saveTo"
                width: parent.width
                onFloat: true
                label: "Save to"
                valueText: dlg.beside ? "Enhanced in each image's folder" : (dlg.folder !== "" ? dlg.folder.replace(/[\\/]+$/, "").replace(/^.*[\\/]/, "") : "Choose a folder")
                onOpenRequested: dlg.app.openSaveToMenu(saveTo)
            }
            // where every result goes, said plainly when the images come from more than one folder,
            // and where drafts go
            AeText {
                width: parent.width
                role: "meta"
                wrapMode: Text.Wrap
                elide: Text.ElideNone
                text: Ae.nb(dlg.saveToLine)
                color: Ae.ink("text2", Ae.float)
            }
            // Halo Reduction (beta), said once for the batch directly under Save to, and on each queued row it applies to
            // (version 6 set it last, after Settings file, where it read as an output setting and was the first thing
            // below the fold at 960 x 540); with its consequence
            Item { visible: dlg.haloShown; width: 1; height: Ae.sp12 }
            AeWell { objectName: "upscale_halo"; visible: dlg.haloShown; fact: true; width: parent.width; onFloat: true; label: "Halo Reduction (beta)"; value: dlg.haloValue }
            AeText {
                objectName: "upscale_haloLine"
                visible: dlg.haloShown
                width: parent.width
                role: "meta"
                wrapMode: Text.Wrap
                elide: Text.ElideNone
                text: Ae.nb(dlg.haloLine)
                color: Ae.ink("text2", Ae.float)
            }
            Item { width: 1; height: Ae.sp12 }
            AeWell {
                fact: true
                width: parent.width
                onFloat: true
                label: "Name"
                value: "Image name + " + dlg.nameSuffix
            }
            // the name rule said plainly, each example showing what its line says (v5's "A taken name gets the next free
            // number. For example:" stood over a name with no number): the first
            // result's name as named, then the rule, with this batch's own numbered name only when it has one
            AeLines {
                width: parent.width
                role: "meta"
                running: true
                words: "Results are named like this:"
                color: Ae.ink("text2", Ae.float)
            }
            AeText {
                objectName: "upscale_nameExample"
                width: parent.width
                role: "meta"
                tabular: true
                // whole, on two lines broken after an underscore when it is longer than its line (the cut example
                // lost its tail, '...REV-D_...2.png', where it had room to wrap)
                elide: Text.ElideNone
                wrapMode: Text.Wrap
                maximumLineCount: 2
                text: dlg.exampleText(dlg.plainExample, width)
                shortened: text !== "" && text !== dlg.wrapName(dlg.plainExample)
                cutRoom: shortened ? width - 4 : -1
                wholeText: dlg.plainExample
                color: Ae.ink("text1", Ae.float)
            }
            AeLines {
                width: parent.width
                role: "meta"
                running: true
                words: dlg.numbered !== "" ? "A taken name gets the next free number, as here:" : "A taken name gets the next free number."
                color: Ae.ink("text2", Ae.float)
            }
            AeText {
                objectName: "upscale_numberedExample"
                visible: dlg.numbered !== ""
                width: parent.width
                role: "meta"
                tabular: true
                elide: Text.ElideNone
                wrapMode: Text.Wrap
                maximumLineCount: 2
                text: dlg.exampleText(dlg.numbered, width)
                shortened: text !== "" && text !== dlg.wrapName(dlg.numbered)
                cutRoom: shortened ? width - 4 : -1
                wholeText: dlg.numbered
                color: Ae.ink("text1", Ae.float)
            }
            Item { width: 1; height: Ae.sp12 }
            AeSelect {
                id: fmt
                objectName: "upscale_format"
                width: parent.width
                onFloat: true
                label: "Format"
                valueText: L.FORMAT_LABELS[dlg.format] || dlg.format
                onOpenRequested: dlg.app.openFormatMenu(fmt, dlg)
            }
            // a consequence only where there is one ("8-bit file" restated "PNG 8-bit"): the depth the service
            // works in (/health output.processing_bits), or JPEG's lost transparency
            AeText {
                objectName: "upscale_formatLine"
                visible: text !== ""
                width: parent.width
                role: "meta"
                text: dlg.formatLine
                color: Ae.ink("text2", Ae.float)
            }
            // Colour and Settings file are the service's facts (/health output): each is said while the service says it
            Item { visible: dlg.colourShown; width: 1; height: Ae.sp12 }
            AeWell { objectName: "upscale_colour"; visible: dlg.colourShown; fact: true; width: parent.width; onFloat: true; label: "Colour"; value: dlg.colourValue }
            AeText {
                objectName: "upscale_colourLine"
                visible: text !== ""
                width: parent.width
                role: "meta"
                wrapMode: Text.Wrap
                elide: Text.ElideNone
                text: dlg.colourLine
                color: Ae.ink("text2", Ae.float)
            }
            Item { visible: dlg.sidecarShown; width: 1; height: Ae.sp12 }
            AeWell { objectName: "upscale_settingsFile"; visible: dlg.sidecarShown; fact: true; width: parent.width; onFloat: true; label: "Settings file"; value: dlg.sidecarValue }
            // the host's fact (Save copies writes none), said beside the service's line
            AeLines {
                visible: dlg.sidecarShown
                width: parent.width
                role: "meta"
                running: true
                words: dlg.sidecarShown ? "Copies made with Save copies have none." : ""
                color: Ae.ink("text2", Ae.float)
            }
        }
    }
}
