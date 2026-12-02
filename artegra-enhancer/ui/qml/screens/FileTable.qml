import QtQuick
import "../ae"
import "logic.js" as L

// The file table under the canvas: a checkbox per row decides what the
// panel edits and what the commit counts; the viewed row is raised with NE1. Every row shows its own plan (input,
// scale, output, mode with its mark, Look) and its status as an icon, a word and one measure, whatever is selected.
// Versions stack under their source ("2 versions"). The Status header is a filter (All, Ready, Queued, Done, Failed,
// with counts), so the table never changes shape between states. Click a header to sort; the sort shows as a chevron.
Item {
    id: ft
    property var session: null
    property var app: null
    property string sortKey: "added"
    property bool ascending: true
    property string filter: "All"
    readonly property var s: session
    readonly property var entries: buildEntries()
    readonly property alias table: tbl
    clip: true

    function statusKind(im) {
        if (im.restoring) return "Ready"          // an Undo of Remove adding it back: it was Ready, and is again
        var st = L.statusOf(im, null).status
        if (st === "done") return "Done"
        if (st === "failed") return "Failed"
        if (["queued", "waiting", "starting", "working", "saving", "resume", "paused"].indexOf(st) >= 0) return "Queued"
        return "Ready"
    }
    function buildEntries() {
        if (!s) return []
        var list = s.images.slice()
        if (filter !== "All") list = list.filter(function (im) { return statusKind(im) === filter })
        var key = sortKey, dir = ascending ? 1 : -1
        if (key !== "added") list.sort(function (a, b) {
            var va, vb
            if (key === "image") { va = a.name.toLowerCase(); vb = b.name.toLowerCase() }
            else if (key === "input") { va = a.w * a.h; vb = b.w * b.h }
            else if (key === "scale") { va = a.settings.scale; vb = b.settings.scale }
            else if (key === "output") { va = a.w * a.h * a.settings.scale * a.settings.scale; vb = b.w * b.h * b.settings.scale * b.settings.scale }
            else if (key === "mode") { va = a.settings.mode; vb = b.settings.mode }
            else if (key === "look") { va = L.lookShown(a.settings); vb = L.lookShown(b.settings) }
            else { va = s.imageMinutes(a) || 0; vb = s.imageMinutes(b) || 0 }
            return va < vb ? -dir : (va > vb ? dir : 0)
        })
        var out = []
        for (var i = 0; i < list.length; ++i) {
            var im = list[i]
            out.push({ kind: "image", id: im.id, im: im })
            var vs = im.versions || []
            var stacked = vs.length >= 2 || (vs.length >= 1 && im.run && im.run.state !== "done")
            if (stacked) for (var v = vs.length - 1; v >= 0; --v) out.push({ kind: "version", id: im.id, im: im, version: vs[v] })
        }
        return out
    }
    function rowOf(e) {
        var im = e.im
        if (e.kind === "version") {
            var v = e.version
            var os = v.outputSize || [im.w * v.scale, im.h * v.scale]
            // the result's own file name; a record with none is named by the rule in the format its record says
            var fmt = v.effective && v.effective.output_format ? v.effective.output_format : "png8"   // the service's default (engine/controls.py)
            // its key: the version's own, so the table keeps its row across a change of how many rows there are
            return { key: "v:" + im.id + ":" + v.jobId + "/" + v.itemId,
                     name: v.output ? v.output.replace(/^.*[\\/]/, "") : L.resultName(im.name, v.scale, v.mode, fmt, null),
                     thumb: s.service.mediaUrl("/api/media/" + im.id + "/thumb"), version: true, input: "", scale: L.scaleWord(v.scale),
                     output: L.sizeWords(os[0], os[1]), mode: v.mode, look: v.look, status: "done",
                     // the version chosen in Compare says so on its row
                     note: (s.chosenVersions[im.id] === v.jobId + "/" + v.itemId ? "Chosen. " : "") + (v.mode !== "standard" ? Ae.say.draftNote : ""),
                     time: v.tookS > 0 ? L.tookWords(v.tookS) : "",
                     // a version made with Halo Reduction (beta), as its record says
                     // (v6b:integrate, by the plan it ran with, L.haloRan; not where the memory withheld the clamp)
                     halo: L.haloRan(v.effective, v.plan) ? "Halo" : "",
                     // a version row keeps the words that tell its image from the others, not only from its neighbours
                     alike: s.images.filter(function (x) { return x.id !== im.id }).map(function (x) { return x.name }),
                     checked: false, chosen: false }
        }
        var lv = im.run ? s.live[im.run.jobId + "/" + im.run.itemId] : null
        var st = L.statusOf(im, lv, s.now, s.clock24)
        var sc = im.settings.scale
        var vs = im.versions || []
        var stacked = vs.length >= 2 || (vs.length >= 1 && im.run && im.run.state !== "done")
        var note = ""
        if (stacked) note = L.plural(vs.length, "version", "versions")
        else if (vs.length === 1 && vs[0].output) note = "saved as " + L.suffixNote(vs[0].output)
        var time = "", timeShort = ""
        // while the engine is away no clock time is true: the waiting rows say none
        var away = s.lostEngine
        if (st.status === "ready" || st.status === "limit" || st.status === "notStarted") {
            var m = s.readyMinutes(im); time = m !== null ? L.durationWords(m) : ""
        } else if (st.status === "working" || st.status === "starting" || st.status === "saving") {
            // while running, times are clock times: when this image will be done
            // clock times take "around", durations "about"
            if (im.run && im.run.etaS > 0 && !away) { time = "around " + s.clockText(s.nowMs + im.run.etaS * 1000); timeShort = "around " + L.clockOnly(new Date(s.nowMs + im.run.etaS * 1000), s.clock24) }
        } else if (st.status === "queued" && !away) {
            var at = s.queuedFinish(im)
            if (at > 0) { time = "around " + s.clockText(at); timeShort = "around " + L.clockOnly(new Date(at), s.clock24) }
        } else if (st.status === "done" && vs.length) {
            time = L.tookWords(vs[vs.length - 1].tookS)
        } else if (st.status === "failed" && im.run && im.run.finished) {
            time = L.clockOnly(new Date(im.run.finished), s.clock24)      // the Status cell says Failed
        }
        var runMode = im.run && im.run.effective && !st.editable ? im.run.effective.mode || "standard" : im.settings.mode
        var runLook = im.run && im.run.effective && !st.editable ? im.run.effective.preset || "Default" : L.lookShown(im.settings)
        var runScale = im.run && im.run.effective && !st.editable ? Number(im.run.effective.scale) || sc : sc
        // Halo Reduction (beta) on the image's plan, under its mode: for an image that has not
        // started, by the session's one rule (Session.haloOn); for one running or done, as its run's record says
        // (v6b:integrate, a run by the plan it runs with, L.haloRan)
        var halo = st.editable ? s.haloOn(im) : L.haloRan(im.run ? im.run.effective : null, im.run ? im.run.plan : null)
        return { key: "i:" + im.id, name: im.name, thumb: s.service.mediaUrl(im.thumbPath), thumbState: "", note: note, halo: halo ? "Halo" : "",
                 input: L.sizeWords(im.w, im.h), scale: L.scaleWord(runScale), output: L.sizeWords(im.w * runScale, im.h * runScale),
                 mode: runMode, look: runLook, status: st.status, statusWord: (tbl.compact || tbl.list) && st.shortWord ? st.shortWord : (st.word || ""), measure: st.measure || "",
                 statusSentence: st.sentence || "", time: time, timeShort: timeShort !== time ? timeShort : "", checked: !!s.checked[im.id], chosen: s.viewedId === im.id,
                 busy: ["working", "starting", "saving"].indexOf(st.status) >= 0, error: st.status === "failed",
                 progress: st.progress || 0, passBoundary: st.passBoundary !== undefined ? st.passBoundary : -1 }
    }
    function shownIds() { return entries.filter(function (e) { return e.kind === "image" }).map(function (e) { return e.id }) }
    function checkShown(on) { if (s) s.checkIds(on ? shownIds() : []) }
    function counts() {
        var c = { All: 0, Ready: 0, Queued: 0, Done: 0, Failed: 0 }
        if (s) s.images.forEach(function (im) { c.All++; c[statusKind(im)]++ })
        return c
    }

    AeTable {
        id: tbl
        anchors.fill: parent
        rows: ft.entries.map(function (e) { return ft.rowOf(e) })
        sortKey: ft.sortKey === "added" ? "" : ft.sortKey
        ascending: ft.ascending
        statusFilter: ft.filter
        onSortRequested: (k) => { if (ft.sortKey === k) ft.ascending = !ft.ascending; else { ft.sortKey = k; ft.ascending = true } }
        onFilterRequested: (cell) => ft.app.openFilterMenu(ft, cell)
        // Check all checks the image rows shown (a filter hides the rest), and a Shift range runs between two rows as they
        // are shown
        onCheckAll: (on) => ft.checkShown(on)
        onRowClicked: (i, mods) => { var e = ft.entries[i]; if (e) ft.s.clickRow(e.id, mods, ft.shownIds()) }
        onRowCheckToggled: (i, on) => { var e = ft.entries[i]; if (e && e.kind === "image") ft.s.toggleCheck(e.id, on) }
        // the row menu opens on its trigger: under (or above) the row's "⋯", or at the pointer for a right-click
        onRowMenuFrom: (i, trig, x, y, pointer) => { var e = ft.entries[i]; if (e) ft.app.openRowMenuFrom(e, trig, x, y, pointer) }
        onRowOpenFolder: (i) => { var e = ft.entries[i]; if (e) ft.app.showFile(e) }
        onRowStep: (i, dir) => {
            var j = Math.max(0, Math.min(ft.entries.length - 1, i + dir))
            var e = ft.entries[j]
            if (!e) return
            ft.s.view(e.id)
            tbl.view.positionViewAtIndex(j, ListView.Contain)
            var item = tbl.view.itemAtIndex(j)
            if (item) item.forceActiveFocus(Qt.TabFocusReason)
        }
    }
}
