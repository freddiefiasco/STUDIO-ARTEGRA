import QtQuick

// Activity window shell (1.3 Help > Activity): the content of a non-modal window of its
// own (the host opens it in a Window, so the panel stays the panel). A title row ("Activity") with the window's tools
// at its right: Problems only, Show technical details, Copy. Under it, the plain timeline (AeActivityRow): what
// happened, in the person's words, newest last; with Show technical details on, the engine's own line sits under its
// message, never over it. Problems only keeps failures and warnings. The list scrolls with a visible track.
// States live on its parts (the two checkboxes, Copy, the rows). Busy: "Copying…" on Copy. Empty: one plain line says
// nothing has happened yet and where it will appear (Ae.say.noActivity).
AeControl {
    id: win
    stateWords: busy ? "Copying…" : ""
    property var entries: []          // [{ time, kind, text, technical }]
    property bool problemsOnly: false
    property bool showTechnical: false
    property bool showCopyReason: false     // boards only: show the empty log's Copy reason
    readonly property var shown: problemsOnly ? entries.filter(function (e) { return e.kind === "failed" || e.kind === "warning" }) : entries
    signal copyRequested()
    activeFocusOnTab: false
    keyActivates: false
    onFloat: true
    width: 680
    height: 420
    Accessible.role: Accessible.Window
    a11yName: "Activity"

    Rectangle { anchors.fill: parent; color: Ae.float }
    Item {
        id: head
        width: parent.width
        height: 56
        AeText { x: Ae.sp24; anchors.verticalCenter: parent.verticalCenter; role: "title"; text: "Activity"; color: Ae.ink("text1", Ae.float); elide: Text.ElideNone }
        Row {
            anchors.right: parent.right
            anchors.rightMargin: Ae.sp16
            anchors.verticalCenter: parent.verticalCenter
            spacing: Ae.sp16
            AeCheckBox { anchors.verticalCenter: parent.verticalCenter; onFloat: true; text: "Problems only"; chosen: win.problemsOnly; onToggled: (on) => win.problemsOnly = on }
            AeCheckBox { anchors.verticalCenter: parent.verticalCenter; onFloat: true; text: "Show technical details"; chosen: win.showTechnical; onToggled: (on) => win.showTechnical = on }
            // nothing to copy while the log is empty: unavailable, with the reason
            AeButton { onFloat: true; text: "Copy"; busy: win.busy; busyText: "Copying…"; onActivated: win.copyRequested()
                       disabled: win.entries.length === 0; disabledReason: Ae.say.nothingToCopy; showTip: win.showCopyReason && disabled }
        }
        Rectangle { y: parent.height - 1; width: parent.width; height: 1; color: Ae.floatEdge }
    }
    AeLines {
        visible: win.shown.length === 0
        x: Ae.sp24
        y: head.height + Ae.sp16
        width: win.width - 2 * Ae.sp24
        wrapMode: Text.Wrap
        elide: Text.ElideNone
        words: win.problemsOnly && win.entries.length > 0 ? "No problems in this session." : Ae.say.noActivity
        color: Ae.ink("text2", Ae.float)
    }
    ListView {
        id: list
        x: Ae.sp24
        y: head.height + Ae.sp8
        width: win.width - 2 * Ae.sp24 - 12
        height: win.height - y - Ae.sp8
        clip: true
        model: win.shown.length
        spacing: 0
        delegate: AeActivityRow {
            required property int index
            width: list.width
            ground: Ae.float
            time: win.shown[index].time
            kind: win.shown[index].kind
            text: win.shown[index].text
            technical: win.shown[index].technical || ""
            showTechnical: win.showTechnical
        }
    }
    AeScrollBar {
        x: win.width - 12 - Ae.sp8
        y: list.y
        height: list.height
        size: list.visibleArea.heightRatio
        position: list.visibleArea.yPosition
        onMoved: (p) => list.contentY = p * list.contentHeight
    }
}
