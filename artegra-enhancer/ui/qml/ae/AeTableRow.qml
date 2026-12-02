import QtQuick
import QtQuick.Window

// File table row: on the panel tone with one hairline under it. Three forms, which the
// table picks by its own width (Ae.tableFullFrom, Ae.tableListBelow; v5, V11):
//   full     40 tall: check 40, Image (32 px square thumbnail, the name, a quiet note), Input 112, Scale 52, Output
//            128, Mode 92, Look 76, Status 196, Time 144, end 72
//   compact  40 tall: check 40, Image, Output 132, Mode and Look 128, Status 200, Time 144, end 72
//   list     56 tall, under the supported floor: the name and its time over the plan (mark, mode,
//            scale and Look) and the status, the check, thumbnail and end column as in the other forms
// Figures right-aligned and tabular. (The design drew the end column 40 and Time 104/96; two 32 px targets, and "about
// 12 h 30 min left" need 72 and 144. The Image column gives the difference.)
//   chosen   the highlighted row the canvas shows: raised body and the 2 px accent bar (NE1)
//   busy     the image is working: its card, stage and percentage, and a 2 px bar at the row's foot
//   error    the image failed: the status cell says how, cause first, with the failed glyph in the danger tone
//   version  a result row stacked under its source: its name indented 24 px, no checkbox, no thumbnail and no mark
//            before the name; its mode's mark appears once, in the Mode column
// Rows are never disabled; a running row can be checked for Save copies, Compare and Remove.
// Column widths live in Ae.tableFull and Ae.tableCompact; boards print them from there, so a caption cannot drift.
// The status cell keeps to its column; it is given a short cell form, cause first ("Drive full"; statusSentence is the
// whole sentence for the tooltip, the accessible name and the Made with record), and a danger word in it is never cut.
// The name is the row's identity and wins its room first: it keeps at least 60 % of the Image column
// (and at least 180 px) before the quiet note gets any; the note elides next, and hides below 96 px, into the tooltip.
// A name that does not fit is cut between words (Ae.elideName): the project prefix stays, so does
// the first word that differs from the rows beside it (neighbours), then as much of the tail as fits; no fragment such
// as "…sk_" is left. Whatever is cut is in the row's tooltip and accessible name.
// The thumbnail: loading is the empty canvas well (no glyph, which would claim a meaning),
// with "Loading the picture…" in the tooltip; a file that can't be read shows the warning glyph in the well, and the
// row says so in its own status cell ("Can't read", never Ready), with no input size. The census fails a thumbnail
// error under a Ready status (aeRules).
// Keyboard focus: the inset ring, its gap capped so it ends where the thumbnail starts at every scale; on a running row
// it is open at the foot and the progress bar, which never moves, is its fourth side;
// NE1 sits just inside the ring. Accessible: the row is selected when chosen and its name
// says ", checked". Every tone is Ae.ink on the row's real body; the NE1 bar is highlightText on a contrast
// theme's highlight, inside the body, and hover is the highlight outline in a contrast theme.
AeControl {
    id: tr
    stateWords: busy || error ? statusCell.fullText : ""
    property bool compact: false
    property bool list: false
    property bool version: false
    property bool checked: false
    property url thumb: ""
    property string name: ""
    property var neighbours: []               // the names of the rows above and below, for the name's elision
    property string note: ""
    property string input: ""
    property string scale: ""
    property string output: ""
    property string mode: "standard"
    property string look: ""
    // the image's Halo Reduction (beta) word ("Halo"), drawn as a quiet second line under the mode (full) or the mode and
    // Look (compact), as the Time cell draws its day, and after the plan in the list form
    property string halo: ""
    property string status: "ready"
    property string statusWord: ""
    property string measure: ""
    property string statusSentence: ""        // the whole status, when the cell shows a short form
    property string thumbState: ""            // "", "loading" or "unreadable"; "" follows the picture's own status
    property string time: ""
    // the Time cell's shorter form, drawn when the whole one does not fit its column (with one card off a queued image's
    // "around 12:03 am tomorrow" is 164 px in a 132 px cell); the whole is in the row's tooltip
    property string timeShort: ""
    property real progress: 0
    property real passBoundary: -1
    property bool showOpenFolder: status === "done"
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real hair: Ae.devPx("line", dpr) / dpr
    readonly property bool body: chosen || down || (hovered && !blocked)
    readonly property color surface: chosen || down ? Ae.raised : (hovered && !blocked ? Ae.hoverOver(Ae.panel) : Ae.panel)
    readonly property var cols: compact || list ? Ae.tableCompact : Ae.tableFull
    readonly property real fixedW: { var t = 0; for (var i = 0; i < cols.length; ++i) if (cols[i][1] > 0) t += cols[i][1]; return t }
    function colX(key) { var x = 0; for (var i = 0; i < cols.length; ++i) { if (cols[i][0] === key) return x; x += cols[i][1] > 0 ? cols[i][1] : width - fixedW } return 0 }
    function colW(key) { for (var i = 0; i < cols.length; ++i) if (cols[i][0] === key) return cols[i][1] > 0 ? cols[i][1] : width - fixedW; return 0 }
    signal checkToggled(bool on)
    signal menuRequested()
    readonly property Item moreButton: moreBtn       // the row menu's trigger
    signal openFolder()
    // the ring's gap, capped so the ring ends where the 32 px thumbnail starts at every scale (v6: at 125 % the 3 device
    // px gap put the ring on the thumbnail's top pixel)
    // and 1 device px of the row's body between the ring and the picture, so a bright thumbnail
    // never fuses with the ring (v6 met the thumbnail's top and bottom edge with no clear space)
    readonly property int ringGapMax: Math.floor((Ae.hRow - Ae.thumb) * dpr / 2) - Ae.devPx("ring", dpr) - 1
    readonly property int ringGap: Math.min(ringGapMax, Math.max(1, Math.round(2 * dpr)))
    readonly property real ringOut: kbFocus ? (ringGap + Ae.devPx("ring", dpr)) / dpr : 0
    // a running row with keyboard focus: the bar closes the open ring at its foot with the ring's own stroke
    readonly property real openBarH: Ae.devPx("ring", dpr) / dpr
    readonly property string shownThumbState: thumbState !== "" ? thumbState
        : (tr.thumb.toString() === "" || thumbImage.status === Image.Loading ? "loading" : (thumbImage.status === Image.Error ? "unreadable" : "ready"))
    readonly property bool unreadable: !version && shownThumbState === "unreadable"
    // one status per condition: a file that can't be read is never Ready or Not started
    // a running row works, starts or saves (Starting and Saving are busy too)
    readonly property string shownStatus: error ? "failed" : (busy ? (status === "starting" || status === "saving" ? status : "working")
                                          : (unreadable ? "unreadable" : status))
    readonly property string statusFull: statusSentence !== "" ? statusSentence : (unreadable ? Ae.say.fileUnreadable : statusCell.fullText)
    readonly property var tipParts: {
        var out = []
        if (nameText.cut) out.push(name)
        if (note !== "" && (!noteText.visible || noteText.truncated)) out.push(note)
        if (modeText.cut) out.push(Ae.modeLabel(mode) + (look !== "" ? ", " + look : ""))
        if (timeCell.shortShown) out.push(time.charAt(0).toUpperCase() + time.slice(1))
        if (statusCell.cut || statusFull !== statusCell.fullText) out.push(statusFull)
        if (!version && shownThumbState === "loading" && thumb.toString() !== "") out.push(Ae.say.fileLoading)
        return out
    }
    readonly property var aeRules: {
        var out = []
        if (unreadable && statusCell.status === "ready") out.push("a thumbnail that can't be read under a Ready status")
        // v6: a name given less than Ae.nameRoomMin, or cut so that it lost the word that tells it from
        // the rows beside it (or cut by the text's own elision past that word), fails the board
        if (name !== "" && nameBox.nameRoom < Ae.nameRoomMin) out.push("a name with " + Math.round(nameBox.nameRoom) + " px of room, under " + Ae.nameRoomMin)
        if (name !== "" && (Ae.lostDifference(name, nameBox.shownName, neighbours) || (nameText.truncated && Ae.lostDifference(name, "", neighbours))))
            out.push("a cut name that lost the word that tells it from its neighbours")
        // a column with a heading has a value in every row that can have one (a file that can't be
        // read has no input size, and a version row's input is its source's, on the row above)
        if (!compact && !list && !version && !unreadable && input === "") out.push("an empty Input cell under its heading")
        if (!list && !unreadable && status !== "cantUse" && output === "") out.push("an empty Output cell under its heading")
        return out
    }
    keyActivates: false
    width: 1624
    implicitHeight: list ? Ae.hListRow : Ae.hRow
    height: implicitHeight
    Accessible.role: Accessible.Row
    a11yName: name + (checked && !version ? ", checked" : "") + ", " + statusFull + (halo !== "" ? ", Halo Reduction (beta) on" : "")
    tip: tipParts.join("\n")
    // the tooltip opens under the name it completes, left-aligned with it, never at the row's far end over the next
    // row's time
    tipX: tr.list ? 0 : tr.imageX + Ae.thumb + Ae.sp12
    Accessible.selected: chosen
    Accessible.checkable: !version
    Accessible.checked: checked
    // one press of Space flips the check once, however long it is held; a pointer-led hold shows Before instead
    Keys.onSpacePressed: (e) => {
        if (Ae.spaceToPicture(e, true)) return
        if (e.isAutoRepeat) return
        var v = !checked; if (!controlled) checked = v; checkToggled(v)
    }
    // the row's menu from the keyboard: the Menu key or Shift+F10, as Windows opens a context menu (the menu,
    // and the actions only it holds, could be reached only with the pointer)
    Keys.onMenuPressed: (e) => { e.accepted = true; Ae.noteKeyboard(); menuRequested() }
    Keys.onPressed: (e) => { if (e.key === Qt.Key_F10 && (e.modifiers & Qt.ShiftModifier)) { e.accepted = true; Ae.noteKeyboard(); menuRequested() } }

    Rectangle {
        anchors.fill: parent
        color: tr.surface
    }
    Rectangle {
        objectName: "aePart"
        property string partName: "NE1 bar"
        property string partAgainst: "both sides"
        visible: tr.chosen
        // with keyboard focus NE1 sits just inside the inset ring, so the two never leave stubs; on a running
        // row it runs down to the bar, the open ring's fourth side, so no notch is left at the ring's corner
        x: tr.kbFocus ? tr.ringOut : Ae.cueInset(tr.dpr)
        y: tr.kbFocus ? tr.ringOut : Ae.cueInset(tr.dpr)
        width: Ae.devPx("bar", tr.dpr) / tr.dpr
        height: tr.kbFocus && tr.busy ? parent.height - y - tr.openBarH : parent.height - 2 * y
        color: Ae.ink("accent", tr.surface)
    }
    AeHoverEdge { shown: tr.hovered && !tr.blocked && !tr.chosen && !tr.down; radius: 0 }
    // the row's rule. A running row with keyboard focus draws none: the ring's sides run to the foot and the bar closes
    // it, so the rule would only show as a stub in the device pixel between the ring and the row's edge (v6 showed
    // 2 px of it beside each side)
    Rectangle {
        y: parent.height - tr.hair
        width: parent.width
        height: tr.hair
        color: Ae.line
        visible: !tr.chosen && !(tr.kbFocus && tr.busy)
    }

    AeCheckBox {
        visible: !tr.version
        x: (40 - Ae.check) / 2
        anchors.verticalCenter: parent.verticalCenter
        chosen: tr.checked
        ground: tr.surface
        accessibleName: "Check " + tr.name
        activeFocusOnTab: false
        controlled: tr.controlled
        onToggled: (on) => { if (!tr.controlled) tr.checked = on; tr.checkToggled(on) }
    }
    // the Image column: the thumbnail, then the name (and the note); in the list form the plan and status under it
    readonly property real imageX: (tr.list ? 40 : tr.colX("image")) + (tr.version ? 24 : 0)
    readonly property real endX: tr.colX("end")
    // the list form's first line: the name, then the time at the right
    readonly property real listTimeW: tr.list && tr.time !== "" ? Math.ceil(listTime.implicitWidth) : 0
    readonly property real imageW: tr.list ? tr.endX - tr.imageX - Ae.sp12 - (tr.listTimeW > 0 ? tr.listTimeW + Ae.sp12 : 0)
                                           : tr.colW("image") - (tr.version ? 24 : 0) - Ae.sp12
    Item {
        x: tr.imageX
        width: tr.imageW
        height: parent.height
        Rectangle {
            id: thumbBox
            readonly property bool aeWell: true       // the picture's place: the census fails a part drawn over it
            visible: !tr.version
            width: Ae.thumb
            height: Ae.thumb
            anchors.verticalCenter: parent.verticalCenter
            color: Ae.canvas
            Image {
                id: thumbImage
                objectName: "aePicture"
                anchors.fill: parent
                source: tr.thumb
                fillMode: Image.PreserveAspectCrop
                smooth: true
                mipmap: true
                visible: tr.shownThumbState === "ready"
            }
            AeIcon {
                visible: tr.shownThumbState === "unreadable"
                anchors.centerIn: parent
                iconName: "warning"
                color: Ae.ink("text2", Ae.canvas)
            }
        }
        Item {
            id: nameBox
            x: Ae.thumb + Ae.sp12            // a version row: 24 px further in, under its source's name
            y: tr.list ? 9 : 0
            width: parent.width - x
            height: tr.list ? 18 : parent.height
            // the name's room first: at least 60 % of the column and 180 px, then the note, which hides under 96 px
            readonly property real nameFull: Math.ceil(nameProbe.implicitWidth)
            readonly property real noteFull: tr.note !== "" ? Math.ceil(noteProbe.implicitWidth) : 0
            AeText { id: nameProbe; visible: false; text: tr.name; elide: Text.ElideNone }
            AeText { id: noteProbe; visible: false; role: "meta"; text: Ae.nb(tr.note); elide: Text.ElideNone }
            readonly property real nameMin: Math.min(nameFull, Math.max(180, 0.6 * width))
            readonly property real noteRoom: tr.note === "" || tr.list ? 0 : Math.max(0, width - Math.max(nameMin, Math.min(nameFull, width - noteFull - Ae.sp8)) - Ae.sp8)
            // the note shows whole or not at all, into the row's tooltip (a cut version note was the one cut word a capture
            // found once the cost band's were gone; only a file name is ever cut)
            readonly property bool noteShown: tr.note !== "" && !tr.list && noteRoom >= Math.max(96, noteFull)
            readonly property real nameRoom: noteShown ? width - Math.min(noteFull, noteRoom) - Ae.sp8 : width
            readonly property bool fits: nameFull <= nameRoom + 0.5
            // cut between words, measured as drawn: font metrics scaled by the ratio the whole name shows (D15)
            FontMetrics { id: nameMeter; font: Ae.font("body") }
            readonly property real drawScale: tr.name !== "" && nameMeter.advanceWidth(tr.name) > 0 ? nameProbe.implicitWidth / nameMeter.advanceWidth(tr.name) : 1
            // a version row sits under its image's row, so its cut may drop the shared front and keep the tail that says
            // which version it is ("…View-01_cu2x_bolt.png")
            readonly property string shownName: fits ? tr.name : Ae.elideName(tr.name, nameRoom, function (s) { return nameMeter.advanceWidth(s) * nameBox.drawScale + 2 }, tr.neighbours, { front: tr.version })
            AeText {
                id: nameText
                readonly property bool cut: nameBox.shownName !== tr.name || truncated
                anchors.verticalCenter: parent.verticalCenter
                text: nameBox.shownName
                shortened: nameBox.shownName !== tr.name
                cutRoom: nameBox.nameRoom
                wholeText: tr.name
                // a version row's front cut keeps a whole tail from the word that tells its image apart
                cutRule: tr.version && nameBox.shownName.charAt(0) === "…" && tr.name.slice(-(nameBox.shownName.length - 1)) === nameBox.shownName.slice(1) ? "front" : ""
                fullTextElsewhere: true
                color: Ae.ink(tr.version ? "text2" : "text1", tr.surface)
                width: Math.min(Math.ceil(implicitWidth), nameBox.nameRoom)
            }
            AeText {
                id: noteText
                visible: nameBox.noteShown
                x: nameText.width + Ae.sp8
                role: "meta"
                text: Ae.nb(tr.note)
                fullTextElsewhere: true
                color: Ae.ink("text3", tr.surface)
                width: Math.min(nameBox.noteFull, nameBox.width - x)
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }
    AeText {
        id: listTime
        visible: tr.list
        x: tr.endX - Ae.sp12 - width
        y: 9
        width: Math.ceil(implicitWidth)
        tabular: true
        color: Ae.ink("text2", tr.surface)
        text: Ae.nb(tr.time)
        elide: Text.ElideNone
    }
    AeText {
        objectName: "aeCell_input"
        visible: !tr.compact && !tr.list
        x: tr.colX("input")
        width: tr.colW("input") - Ae.sp12
        anchors.verticalCenter: parent.verticalCenter
        horizontalAlignment: Text.AlignRight
        tabular: true
        color: Ae.ink("text1", tr.surface)
        text: tr.unreadable ? "" : Ae.nb(tr.input)
    }
    AeText {
        objectName: "aeCell_scale"
        visible: !tr.compact && !tr.list
        x: tr.colX("scale")
        width: tr.colW("scale") - Ae.sp12
        anchors.verticalCenter: parent.verticalCenter
        horizontalAlignment: Text.AlignRight
        tabular: true
        color: Ae.ink("text1", tr.surface)
        text: Ae.nb(tr.scale)
    }
    AeText {
        objectName: "aeCell_output"
        visible: !tr.list
        x: tr.colX("output")
        width: tr.colW("output") - Ae.sp12
        anchors.verticalCenter: parent.verticalCenter
        horizontalAlignment: Text.AlignRight
        tabular: true
        color: Ae.ink("text1", tr.surface)
        text: Ae.nb(tr.compact && tr.scale !== "" ? tr.scale + "  " + tr.output : tr.output)
    }
    // Mode (full), Mode and Look (compact), or the plan on the list form's second line: the mark, then the words. When
    // "Redux, Extreme" does not fit the compact column the Look stands alone beside the mark, whole.
    AeText { id: planProbe; visible: false; text: tr.planWords; elide: Text.ElideNone }
    readonly property string planWords: tr.list ? Ae.nb(Ae.modeLabel(tr.mode) + (tr.scale !== "" ? " " + tr.scale : "") + (tr.look !== "" ? ", " + tr.look : "") + (tr.halo !== "" ? ", " + tr.halo : ""))
                                                : Ae.modeLabel(tr.mode) + (tr.compact && tr.look !== "" ? ", " + tr.look : "")
    readonly property real modeX: tr.list ? tr.imageX + Ae.thumb + Ae.sp12 : tr.colX(tr.compact ? "modeLook" : "mode") + Ae.sp8
    readonly property real modeW: tr.list ? 172 : tr.colW(tr.compact ? "modeLook" : "mode") - Ae.sp12
    readonly property bool haloLine: !tr.list && tr.halo !== ""
    Row {
        id: modeRowCell
        x: tr.modeX
        y: tr.list ? 31 : (tr.haloLine ? (tr.height - Ae.lineOf("body") - Ae.lineOf("meta")) / 2 : (tr.height - height) / 2)
        width: tr.modeW
        spacing: Ae.sp8
        // the compact "Mode and Look" cell and the two-line list say the mode in its word alone: there the mark was a
        // bullet before a comma list; the full set's Mode column keeps it beside the word
        AeModeMark { visible: !tr.list && !tr.compact; mode: tr.mode; color: Ae.ink("text2", tr.surface); anchors.verticalCenter: parent.verticalCenter }
        AeText {
            id: modeText
            readonly property real room: tr.modeW - (!tr.list && !tr.compact ? Ae.icon + Ae.sp8 : 0)
            readonly property bool lookAlone: !tr.list && tr.compact && tr.look !== "" && planProbe.implicitWidth > room + 0.5
            readonly property bool cut: lookAlone || truncated
            fullTextElsewhere: true
            text: lookAlone ? tr.look : tr.planWords
            color: Ae.ink(tr.list ? "text2" : "text1", tr.surface)
            width: Math.min(Math.ceil(implicitWidth), room)
            anchors.verticalCenter: parent.verticalCenter
        }
    }
    AeText {
        objectName: "aeCell_halo"
        visible: tr.haloLine
        x: tr.modeX + (!tr.compact ? Ae.icon + Ae.sp8 : 0)
        y: modeRowCell.y + Ae.lineOf("body")
        role: "meta"
        text: tr.halo
        elide: Text.ElideNone
        color: Ae.ink("text2", tr.surface)
    }
    AeText { objectName: "aeCell_look"; visible: !tr.compact && !tr.list; x: tr.colX("look") + Ae.sp8; width: tr.colW("look") - Ae.sp12; anchors.verticalCenter: parent.verticalCenter; text: tr.look; color: Ae.ink("text1", tr.surface) }
    AeStatusCell {
        id: statusCell
        ground: tr.surface
        x: tr.list ? tr.modeX + tr.modeW + Ae.sp12 : tr.colX("status") + Ae.sp8
        y: tr.list ? 31 + (Ae.lineOf("body") - height) / 2 : (tr.height - height) / 2
        width: tr.list ? Math.max(0, tr.endX - Ae.sp12 - x) : tr.colW("status") - Ae.sp12
        status: tr.shownStatus
        word: tr.unreadable && !tr.error && !tr.busy ? "" : tr.statusWord
        measure: tr.unreadable && !tr.error && !tr.busy ? "" : tr.measure
    }
    // a clock past midnight that does not fit the compact cell keeps its day on a second, quieter line ("around 12:59 am"
    // over "tomorrow"; v4 dropped the day from the cell)
    readonly property string timeDay: timeShort !== "" && time.indexOf(timeShort) === 0 ? time.slice(timeShort.length).trim() : ""
    readonly property bool dayLine: !tr.list && timeCell.shortShown && timeDay !== ""
    // what the row draws as its time, for the capture's clock gate (the report held the whole)
    readonly property string drawnTime: tr.list ? listTime.text : (dayLine ? timeCell.text + " " + timeDay : timeCell.text)
    AeText { id: timeProbe; visible: false; tabular: true; text: Ae.nb(tr.time); elide: Text.ElideNone }
    AeText {
        id: timeCell
        objectName: "aeCell_time"
        readonly property bool shortShown: tr.timeShort !== "" && timeProbe.implicitWidth > width + 0.5
        visible: !tr.list
        x: tr.colX("time")
        width: tr.colW("time") - Ae.sp12
        y: tr.dayLine ? (tr.height - height - dayText.height) / 2 : (tr.height - height) / 2
        horizontalAlignment: Text.AlignRight
        tabular: true
        color: Ae.ink("text2", tr.surface)
        text: Ae.nb(shortShown ? tr.timeShort : tr.time)
    }
    AeText {
        id: dayText
        objectName: "aeCell_timeDay"
        visible: tr.dayLine
        x: timeCell.x
        y: timeCell.y + timeCell.height
        width: timeCell.width
        role: "meta"
        horizontalAlignment: Text.AlignRight
        color: Ae.ink("text3", tr.surface)
        text: tr.timeDay
    }
    Row {
        x: tr.endX + 4 + (tr.showOpenFolder ? 0 : 32)
        anchors.verticalCenter: parent.verticalCenter
        AeIconButton { visible: tr.showOpenFolder; iconName: "openFolder"; label: "Show file"; ground: tr.surface; onActivated: tr.openFolder(); activeFocusOnTab: false }
        AeIconButton { id: moreBtn; objectName: "rowMore"; iconName: "more"; label: "More for " + tr.name; ground: tr.surface; onActivated: tr.menuRequested(); activeFocusOnTab: false }
    }
    // The bar stays at the row's foot in every state. v5 raised it inside the focus ring, 5 px
    // clear of it, which ran it through the list row's second line and across the 40 px rows' thumbnails.
    // Now a running row with keyboard focus draws the ring open at its foot, its sides running down to the bar, and the
    // bar between them is the ring's fourth side: one line at the foot, never two, and nothing over words or
    // the picture (the census fails a part over either). In a contrast theme a chosen row's bar sits one bar's height
    // inside the highlight body, like NE1, still clear of the thumbnail.
    AeProgressBar {
        visible: tr.busy
        x: tr.ringOut
        y: parent.height - height - (tr.chosen && Ae.contrastTheme ? Ae.cueInset(tr.dpr) : 0)
        width: parent.width - 2 * tr.ringOut
        value: tr.progress
        passBoundary: tr.passBoundary
        tickBelow: false
        barDev: tr.kbFocus ? Ae.devPx("ring", tr.dpr) : -1
        onRaised: tr.chosen
        ground: tr.surface
    }
    AeFocusRing { shown: tr.kbFocus; inset: true; targetRadius: 0; ground: tr.surface; z: 60; maxGapDev: tr.ringGapMax; openBottom: tr.busy }
}
