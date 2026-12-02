import QtQuick

// Well: a read-only value in a 32 px canvas well, its label inside at the left where the value is read
// ("Output" and "7,680 × 4,800 px"), the figure right-aligned in tabular figures, its unit in text3. Busy: the value is
// not known yet ("Estimating…"). Error: the value breaks a limit; it turns danger with the warning glyph, and the
// reason shows in a visible 12 px line under the well (AeMessageLine), since a well takes no focus and a tooltip
// would reach the pointer only. A well has no hover, press or chosen state.
AeControl {
    id: well
    stateWords: busy ? busyText : (error ? errorText : "")
    property string label: ""
    property string value: ""
    property string unit: ""
    property string busyText: "Estimating…"
    property bool reserveLine: false
    // a fixed fact (the engine's feathering, the colour every result is saved in): a label and value row with no well,
    // so it never looks like a control a person can open; the well is for read-outs that follow
    // a choice (Output)
    property bool fact: false
    readonly property bool showLine: error && errorText !== ""
    readonly property color wellBody: fact ? restGround : Ae.canvas
    activeFocusOnTab: false
    keyActivates: false
    errorInTip: false
    width: Ae.panelContent
    implicitHeight: Ae.hControl + (showLine || reserveLine ? Ae.sp4 + (reserveLine ? Math.max(2 * Ae.lineOf("meta"), showLine ? message.height : 0) : message.height) : 0)
    height: implicitHeight
    Accessible.role: Accessible.StaticText
    a11yName: label + ", " + (busy ? busyText : value + (unit !== "" ? " " + unit : ""))

    Rectangle { visible: !well.fact; width: parent.width; height: Ae.hControl; radius: Ae.rControl; antialiasing: true; color: well.wellBody }
    AeText {
        id: lab
        x: well.fact ? 0 : Ae.sp8
        y: (Ae.hControl - lineHeight) / 2
        text: well.label
        color: Ae.ink(well.disabled ? "text4" : "text2", well.wellBody)
        elide: Text.ElideNone
    }
    Row {
        anchors.right: parent.right
        anchors.rightMargin: well.fact ? 0 : Ae.sp8
        y: (Ae.hControl - 18) / 2
        spacing: Ae.sp4
        AeIcon { visible: well.error; iconName: "warning"; color: Ae.ink("danger", well.wellBody); anchors.verticalCenter: parent.verticalCenter }
        AeText {
            tabular: true
            text: Ae.nb(well.busy ? well.busyText : well.value)
            color: Ae.ink(well.disabled ? "text4" : (well.error ? "danger" : (well.busy ? "text2" : "text1")), well.wellBody)
            fullTextElsewhere: true
            width: Math.min(implicitWidth, well.width - lab.implicitWidth - 3 * Ae.sp8 - (well.unit !== "" ? unitWord.implicitWidth + Ae.sp4 : 0) - (well.error ? Ae.icon + Ae.sp4 : 0))
        }
        AeText {
            id: unitWord
            visible: well.unit !== "" && !well.busy
            text: well.unit
            color: Ae.ink(well.disabled ? "text4" : "text3", well.wellBody)
            elide: Text.ElideNone
        }
    }
    AeMessageLine {
        id: message
        visible: well.showLine
        y: Ae.hControl + Ae.sp4
        width: well.width
        ground: well.restGround
        text: well.errorText
        kind: well.errorKind
    }
}
