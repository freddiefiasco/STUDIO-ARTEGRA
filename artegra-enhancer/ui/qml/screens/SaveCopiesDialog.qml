import QtQuick
import "../ae"
import "logic.js" as L

// Save copies: client copies of the checked finished results, made from the finished
// files with no graphics-card work. Format and quality, Long edge (a copy can be smaller than its master, never
// larger), Colour, Save to, what is added to each name, and one example name with its size. No settings file is written
// beside a copy. Each image's copy is made from the version chosen in Compare, else its latest.
// the formats in the one order the app uses; Quality and Long edge as two equal halves of the
// column; plain words in the fields ("Same as the result", "Add to each name").
ScreenDialog {
    id: dlg
    property var session: null
    property var app: null
    property string format: "jpeg"
    property int quality: 92
    property int longEdge: 0
    property string suffix: "_client"
    property string folder: ""
    // a folder the person chose under Save to stays; one the dialog worked out is worked out again from the results each
    // time it opens (the first default stayed for the session, so a later project's copies went into an
    // earlier project's Copies folder)
    property bool folderChosen: false
    // one version to copy, from its own table row: { id, key } (the row's Save copies… copied the version
    // chosen in Compare, or the latest); null copies each image's chosen version, else its latest. Each opening sets it
    // (Main.openCopies), and it is kept through the close: ScreenDialog.close sets open false before it says chose, and
    // Main.saveCopies reads the results then (clearing it as the dialog closed copied the latest)
    property var onlyVersion: null
    // the images to copy when the dialog was opened for them, not for the checked ones (a row's own Save copies…, the
    // batch summary's); null copies the checked images. Each opening sets it (Main.openCopies)
    property var onlyIds: null
    readonly property real colW: panelWidth - 2 * Ae.sp24
    readonly property var formats: ["png8", "png16", "tiff16", "jpeg"]
    readonly property var results: {
        if (!session) return []
        var out = []
        var from = onlyIds ? session.images.filter(function (im) { return onlyIds.indexOf(im.id) >= 0 }) : session.checkedImages
        from.forEach(function (im) {
            var v = session.chosenVersion(im)
            if (onlyVersion && onlyVersion.id === im.id)
                v = (im.versions || []).filter(function (x) { return x.jobId + "/" + x.itemId === onlyVersion.key })[0] || null
            if (v && v.output) out.push({ im: im, v: v })
        })
        return out
    }
    readonly property var first: results.length ? results[0] : null
    readonly property var firstSize: first ? (first.v.outputSize || [first.im.w * first.v.scale, first.im.h * first.v.scale]) : [0, 0]
    readonly property var copySize: {
        var w = firstSize[0], h = firstSize[1], le = Math.max(w, h)
        if (longEdge > 0 && longEdge < le) return [Math.round(w * longEdge / le), Math.round(h * longEdge / le)]
        return [w, h]
    }
    readonly property string example: first ? first.v.output.replace(/^.*[\\/]/, "").replace(/\.[^.]+$/, "") + suffix + ({ jpeg: ".jpg", png8: ".png", png16: ".png", tiff16: ".tif" })[format] : ""
    // the folders the results are in: with results from several, each copy goes beside its own result by default, in a
    // folder named Copies, so one project's client copies never land in another's (v5 put Sample02's and
    // Sample04's copies in Sample01's folder); one chosen folder stays a choice under Save to
    readonly property var resultFolders: {
        var m = {}, out = []
        results.forEach(function (r) { var f = String(r.v.output || "").replace(/[\\/][^\\/]*$/, ""); if (f !== "" && !m[f.toLowerCase()]) { m[f.toLowerCase()] = true; out.push(f) } })
        return out
    }
    readonly property bool several: resultFolders.length > 1
    // colour and its name are the host's own facts (host/workspace_qt.py save_copy). With no figure the line is left out.
    readonly property var output: session && session.health && session.health.output ? session.health.output : null
    readonly property int processingBits: output && Number(output.processing_bits) > 0 ? Number(output.processing_bits) : 0
    readonly property string bitDepthLine: processingBits > 0 && processingBits < 16 ? "The results are " + processingBits + "-bit, so a 16-bit copy holds " + processingBits + "-bit detail." : ""
    property bool beside: false
    function copiesFolderOf(output) { return String(output).replace(/[\\/][^\\/]*$/, "") + "\\Copies" }
    readonly property string saveToLine: {
        if (beside) return "The results come from " + resultFolders.length + " folders. Each copy goes to a folder named Copies beside its result."
        if (folder === "") return "No folder is chosen yet."
        return (several ? "The results come from " + resultFolders.length + " folders, and every copy goes to " : "Copies go to ") + folder + "."
    }
    title: "Save copies of " + L.plural(results.length, "result", "results")
    dialogWidth: Ae.dialogForm
    footNote: "Copies are made from the finished files. Nothing is upscaled again."
    actions: [{ text: "Cancel", kind: "secondary", value: "cancel" },
              { text: "Save copies", kind: "primary", value: "save", disabled: results.length === 0 || (folder === "" && !beside),
                reason: results.length === 0 ? "Check finished results to save copies of them." : "Choose a folder for the copies." }]
    onOpenChanged: {
        if (!open) return
        beside = several
        if (!folderChosen && app) folder = results.length ? copiesFolderOf(results[0].v.output) : (app.outputFolder !== "" ? app.outputFolder.replace(/[\\/]+$/, "") + "\\Copies" : "")
    }
    onChose: (v) => { if (v === "save" && app) app.saveCopies(dlg) }

    Column {
        x: Ae.sp24
        width: dlg.colW
        spacing: Ae.sp12
        AeSegmented { id: formatCells; objectName: "copies_format"; controlled: true; width: parent.width; onFloat: true; label: "Format"; labelRow: true
                      cells: dlg.formats.map(function (f) { return { text: ({ png8: "PNG 8-bit", png16: "PNG 16-bit", tiff16: "TIFF 16-bit", jpeg: "JPEG" })[f], value: f } })
                      current: dlg.formats.indexOf(dlg.format)
                      onPicked: (i, v) => dlg.format = v
                      onOpenRequested: dlg.app.openCopyFormatMenu(formatCells, dlg) }
        AeText { visible: (dlg.format === "png16" || dlg.format === "tiff16") && text !== ""; width: parent.width; role: "meta"; wrapMode: Text.Wrap; elide: Text.ElideNone
                 objectName: "copies_bitDepth"; color: Ae.ink("text2", Ae.float)
                 text: dlg.bitDepthLine }
        Row {
            spacing: Ae.sp8
            // each field's typed value is taken on Enter, when the focus leaves it and before the copies are made, so what
            // the dialog shows is what is saved (a typed Long edge was ignored unless Enter was pressed)
            AeField { objectName: "copies_quality"; width: (dlg.colW - Ae.sp8) / 2; onFloat: true; label: "Quality"; numeric: true; unit: "of 100"; maxLength: 3
                      value: String(dlg.quality); disabled: dlg.format !== "jpeg"; disabledReason: "Quality applies to JPEG copies."
                      onCommitted: (t) => dlg.quality = Math.max(50, Math.min(100, parseInt(t) || 92)) }
            AeField { objectName: "copies_longEdge"; width: (dlg.colW - Ae.sp8) / 2; onFloat: true; label: "Long edge"; numeric: true; unit: dlg.longEdge > 0 ? "px" : ""
                      placeholder: "Same as the result"; maxLength: 6; value: dlg.longEdge > 0 ? String(dlg.longEdge) : ""
                      onCommitted: (t) => dlg.longEdge = Math.max(0, parseInt(t.replace(/[^0-9]/g, "")) || 0) }
        }
        AeText { role: "meta"; tabular: true; color: Ae.ink("text2", Ae.float)
                 text: Ae.nb(dlg.first ? "The first copy: " + L.sizeWords(dlg.copySize[0], dlg.copySize[1]) + " px, " + Ae.paperLine(dlg.copySize[0], dlg.copySize[1]) : "") }
        AeWell { fact: true; width: parent.width; onFloat: true; label: "Colour"; value: "sRGB" }
        AeText { width: parent.width; role: "meta"; wrapMode: Text.Wrap; elide: Text.ElideNone; color: Ae.ink("text2", Ae.float)
                 text: "Copies are saved in sRGB. A result with another profile is converted. The masters stay as they are." }
        // Save to as the Upscale dialog has it: beside each result, or one chosen folder, from its menu
        Column {
            width: parent.width
            spacing: Ae.sp4
            AeSelect {
                id: copiesTo
                objectName: "copies_saveTo"
                width: parent.width
                onFloat: true
                label: "Save to"
                valueText: dlg.beside ? "Copies beside each result" : (dlg.folder !== "" ? dlg.folder.replace(/[\\/]+$/, "").replace(/^.*[\\/]/, "") : "Choose a folder")
                onOpenRequested: dlg.app.openCopiesSaveToMenu(copiesTo, dlg)
            }
            AeLines { objectName: "copies_saveToLine"; width: parent.width; role: "meta"; running: true; color: Ae.ink("text2", Ae.float); words: Ae.nb(dlg.saveToLine) }
        }
        // a standard text box, its label above, as Save as preset has it
        Column {
            width: parent.width
            spacing: Ae.sp4
            AeText { text: "Add to each name"; color: Ae.ink("text2", Ae.float) }
            AeField { objectName: "copies_suffix"; width: parent.width; onFloat: true; a11yName: "Add to each name"; value: dlg.suffix; placeholder: "Nothing added"; onCommitted: (t) => dlg.suffix = t.replace(/[\\/:*?"<>|]/g, "") }
        }
        // the naming rule in the Upscale dialog's words (one sentence for one rule)
        Column {
            width: parent.width
            spacing: 2
            AeText { visible: dlg.example !== ""; role: "meta"; color: Ae.ink("text2", Ae.float); text: "Copies are named like this:" }
            AeText { visible: dlg.example !== ""; width: parent.width; role: "meta"; tabular: true; color: Ae.ink("text1", Ae.float); text: dlg.example; elide: Text.ElideMiddle }
        }
        AeText { width: parent.width; role: "meta"; wrapMode: Text.Wrap; elide: Text.ElideNone; color: Ae.ink("text2", Ae.float)
                 text: "A taken name gets the next free number. No settings file is written." }
        Item { width: 1; height: Ae.sp4 }
    }
}
