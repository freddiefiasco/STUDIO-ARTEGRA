import QtQuick

// Record, "Made with": what produced a result, read from the service's effective record, as
// read-only label and value rows (13 px, label text2, value text1, figures tabular), with its actions at its foot
// (actions: [{ text, kind }]).
// It is never a live form. rows: [{ label, value, list, mark, file }] where mark is a mode id. A file name is cut between
// words (Ae.elideName, as the table cuts it; v5) on one line, with the whole name in the row's tooltip and accessible
// name. Every other value wraps at its words with no line cap and the row grows, and a list (Protect's five areas)
// puts one item on each line, so it reads in full and no item is split (the record is the result's provenance and
// must never drop an area). Values are mustShow, so the census fails any that is cut, and
// figures keep their units (Ae.nb). Busy: the image is still running and the record shows what it is running
// with. Error: the run failed; the first line says "Failed." and the cause follows, all in the danger tone, the failed
// glyph beside the first line (v6 centred it on the block and the stress record left "Failed." out).
AeControl {
    id: rec
    stateWords: busy || error ? statusText : ""
    property var rows: []
    property string statusText: ""
    property var actions: []      // [{ text, kind }]: Upscale again…, Use these settings, Upscale again in Redux
    // the label column: wide enough for "Protected areas", the name a person reads everywhere for Protect
    property int labelW: 100
    // a list (rows[i].list) puts one item on each line, so no item is split across two
    function valueOf(r) { return r.list ? r.list.join("\n") : r.value }
    FontMetrics { id: fileMeter; font: Ae.font("body", true) }
    readonly property bool aeSaid: visible && (busy || error) && statusText !== ""
    readonly property string shownStatus: error && statusText !== "" && statusText.indexOf(Ae.failedWord) !== 0 ? Ae.failedWord + " " + statusText : statusText
    readonly property string saidText: shownStatus
    readonly property string saidGlyph: error ? Ae.kindGlyph("failed") : "working"
    readonly property string saidTone: error ? "danger" : "plain"
    signal action(int index)
    activeFocusOnTab: false
    keyActivates: false
    width: Ae.panelContent
    implicitHeight: col.height
    height: implicitHeight
    Accessible.role: Accessible.List
    a11yName: "Made with"

    Column {
        id: col
        width: rec.width
        spacing: 0
        Item {
            visible: (rec.busy || rec.error) && rec.statusText !== ""
            width: rec.width
            height: Math.max(28, statusWords.height + 10)
            // the glyph sits beside the first line, as in a message line, whatever the lines below it
            AeIcon { y: 5 + (Ae.lineOf("body") - Ae.icon) / 2; iconName: rec.error ? "failed" : "working"; color: Ae.ink(rec.error ? "danger" : "text2", rec.restGround) }
            AeLines {
                id: statusWords
                x: Ae.icon + Ae.sp8
                y: 5
                words: Ae.nb(rec.shownStatus)
                mustShow: rec.error
                wrapMode: Text.Wrap
                color: Ae.ink(rec.error ? "danger" : "text1", rec.restGround)
                width: rec.width - Ae.icon - Ae.sp8
            }
        }
        Repeater {
            model: rec.rows.length
            Item {
                id: rowItem
                objectName: "recordRow"
                required property int index
                readonly property string label: r.label
                readonly property var r: rec.rows[index]
                width: rec.width
                height: Math.max(28, valueText.height + 10)
                Accessible.role: Accessible.StaticText
                Accessible.name: r.label + ", " + (r.mark ? Ae.modeLabel(r.mark) + (r.value ? ", " + r.value : "") : (r.list ? r.list.join(", ") : r.value)) + (r.tip ? ", " + r.tip : "")
                // a cut file name, or a value that stands for more (a count of areas), has the whole in
                // its tooltip
                AeControl {
                    visible: (!!rowItem.r.file && (valueText.truncated || valueText.shortened)) || !!rowItem.r.tip
                    anchors.fill: valueText
                    activeFocusOnTab: false
                    keyActivates: false
                    tip: rowItem.r.tip || rowItem.r.value || ""
                    Accessible.ignored: true
                }
                // a file name is cut between words, as the table cuts it (Ae.elideName), never inside a word
                // a file's value takes the row's width past its own label, not past the label column,
                // so a draft's name keeps one cut from the word that tells it apart
                AeText { id: labelProbe; visible: false; text: rowItem.r.label; elide: Text.ElideNone }
                readonly property real room: (r.file ? rec.width - Math.max(Math.ceil(labelProbe.implicitWidth), 0) - Ae.sp16
                                                     : rec.width - rec.labelW - Ae.sp8) - (r.mark ? Ae.icon + Ae.sp8 : 0)
                AeText { id: fileProbe; visible: false; text: rowItem.r.file ? (rowItem.r.value || "") : ""; tabular: true; elide: Text.ElideNone }
                readonly property real drawScale: r.file && r.value && fileMeter.advanceWidth(r.value) > 0 ? fileProbe.implicitWidth / fileMeter.advanceWidth(r.value) : 1
                // the record names its image in its title and the picture: the cut may drop the shared front and keeps
                // the words that tell this file from the list's others (r.neighbours)
                readonly property string fileShown: r.file ? Ae.elideName(r.value || "", room, function (s) { return fileMeter.advanceWidth(s) * rowItem.drawScale + 2 }, r.neighbours || [], { front: true }) : ""
                // a label longer than the column ("Halo Reduction (beta)") takes the room its short value leaves
                AeText { y: 5; text: rowItem.r.label; width: Math.max(rec.labelW, Math.min(Math.ceil(labelProbe.implicitWidth), rec.width - valueText.width - Ae.sp8)); mustShow: true; color: Ae.ink("text2", rec.restGround) }
                AeModeMark {
                    id: markIcon
                    visible: !!rowItem.r.mark
                    x: rec.width - valueText.width - (visible ? Ae.icon + Ae.sp8 : 0)
                    y: 6
                    mode: rowItem.r.mark || "standard"
                    color: Ae.ink("text2", rec.restGround)
                }
                AeText {
                    id: valueText
                    x: rec.width - width
                    y: 5
                    text: rowItem.r.file ? rowItem.fileShown : Ae.nb(rowItem.r.mark ? Ae.modeLabel(rowItem.r.mark) + (rowItem.r.value ? ", " + rowItem.r.value : "") : rec.valueOf(rowItem.r))
                    shortened: !!rowItem.r.file && rowItem.fileShown !== rowItem.r.value
                    cutRoom: rowItem.r.file ? rowItem.room : -1
                    wholeText: rowItem.r.file ? (rowItem.r.value || "") : ""
                    // the record cuts its file as the version rows do, from the word that tells its image apart
                    cutRule: !!rowItem.r.file && rowItem.fileShown.charAt(0) === "…" && String(rowItem.r.value || "").slice(-(rowItem.fileShown.length - 1)) === rowItem.fileShown.slice(1) ? "front" : ""
                    color: Ae.ink("text1", rec.restGround)
                    tabular: true
                    horizontalAlignment: Text.AlignRight
                    elide: rowItem.r.file ? Text.ElideRight : Text.ElideNone
                    fullTextElsewhere: !!rowItem.r.file
                    mustShow: !rowItem.r.file
                    wrapMode: rowItem.r.file ? Text.NoWrap : Text.Wrap
                    width: Math.min(Math.ceil(implicitWidth), rowItem.room)
                }
            }
        }
        Item { width: 1; height: Ae.sp12 }
        Flow {
            width: rec.width
            spacing: Ae.sp8
            Repeater {
                model: rec.actions.length
                AeButton {
                    required property int index
                    kind: rec.actions[index].kind || "secondary"
                    text: rec.actions[index].text
                    onActivated: rec.action(index)
                }
            }
        }
    }
}
