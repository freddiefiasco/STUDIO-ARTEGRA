import QtQuick

// Switch row (hSettingRow 56): the setting in 13 px text1, under it a sentence that states what is true now
// (12 px, text3; text2 on a body), and the switch at the right. The whole row toggles. Disabled rows say why, in the
// sentence when it is the state and in the tooltip on hover and focus. Tones are Ae.ink on the row's real body (the
// sentence is text1 on the pressed float row; P4). Error: the switch takes a danger edge and the reason shows in a
// visible line under the sentence (AeMessageLine, the warning glyph), and in the accessible
// description; the row's sentence keeps saying what is true now, and the row grows by the line.
// Mixed (opt-in): the switch draws its mixed form and the row's check state is mixed; the sentence
// says how many have it.
AeControl {
    id: row
    property bool mixed: false
    // a disabled row whose sentence is its reason keeps the sentence readable (opt-in): text3 (text2 on a
    // float), never text4, so the reason measures 4.5:1 or more; the label still dims
    property bool reasonInSentence: false
    property string text: ""
    property string sentence: ""
    property string sentenceOff: ""
    readonly property bool body: (hovered && !blocked) || down
    readonly property color surface: down ? Ae.secondaryPressed(onFloat) : (body ? Ae.quietHover(onFloat) : restGround)
    readonly property string shownSentence: chosen || sentenceOff === "" ? sentence : sentenceOff
    readonly property bool showLine: error && errorText !== ""
    signal toggled(bool on)
    onActivated: { var v = !chosen; if (!controlled) chosen = v; toggled(v) }
    width: Ae.panelContent
    implicitHeight: Math.max(Ae.hSettingRow, (showLine ? message.y + message.height : said.y + said.height) + 10)
    height: implicitHeight
    Accessible.role: Accessible.CheckBox
    a11yName: text
    Accessible.checkable: true
    Accessible.checked: chosen && !mixed
    Accessible.checkStateMixed: mixed
    Accessible.description: showLine ? errorText : (tipText !== "" ? tipText : shownSentence)

    Rectangle {
        anchors.fill: parent
        radius: Ae.rControl
        antialiasing: true
        visible: row.body
        color: row.surface
    }
    AeLines {
        id: titleText
        x: Ae.sp8
        y: 9
        width: row.width - x - 32 - 2 * Ae.sp8
        wrapMode: Text.Wrap
        elide: Text.ElideNone
        words: row.text
        color: Ae.ink(row.disabled ? "text4" : "text1", row.surface)
    }
    AeLines {
        id: said
        x: Ae.sp8
        y: titleText.y + titleText.height + 2
        width: row.width - x - 32 - 2 * Ae.sp8
        role: "meta"
        words: Ae.nb(row.shownSentence)
        wrapMode: Text.Wrap
        elide: Text.ElideNone
        color: Ae.ink(row.disabled && !row.reasonInSentence ? "text4" : (row.onFloat ? "text2" : "text3"), row.surface)
    }
    AeMessageLine {
        id: message
        visible: row.showLine
        x: Ae.sp8
        y: said.y + said.height + Ae.sp4
        width: row.width - x - 32 - 2 * Ae.sp8
        ground: row.surface
        text: row.errorText
        kind: row.errorKind
    }
    AeSwitch {
        anchors.right: parent.right
        anchors.rightMargin: Ae.sp8
        y: (Ae.hSettingRow - height) / 2
        activeFocusOnTab: false
        chosen: row.chosen
        mixed: row.mixed
        disabled: row.disabled
        error: row.error
        wordlessStates: true      // the row says the error in its message line
        forceHover: row.hovered
        forcePressed: row.down
        onBody: row.body
        ground: row.surface
        enabled: false
        Accessible.ignored: true
    }
    AeHoverEdge { shown: row.hovered && !row.blocked && !row.down }
    AeFocusRing { shown: row.kbFocus; inset: true; ground: row.surface }
}
