import QtQuick

// Section title row: the title in 15/600 text1 (Upscale, Mode, Made with, Protect), with an optional
// quiet note at the right (12 px text3: "Redux only", "Match earlier results on") or one icon button. Disabled: the
// section's controls cannot act in this mode; the title stays text1 and the note says why. It takes no focus itself.
AeControl {
    id: st
    stateWords: busy ? note : ""
    property string text: ""
    property string note: ""
    property bool backButton: false
    property string titleRole: "title"     // "bodyStrong": a group label inside a section (Fine-tuning)
    property alias trailing: trailingSlot.data
    activeFocusOnTab: false
    keyActivates: false
    width: Ae.panelContent
    implicitHeight: Ae.hControl
    height: implicitHeight
    Accessible.role: Accessible.Heading
    a11yName: text
    Accessible.focusable: false

    AeText {
        anchors.verticalCenter: parent.verticalCenter
        role: st.titleRole
        text: st.text
        width: st.width - noteText.implicitWidth - Ae.sp16
    }
    AeText {
        id: noteText
        visible: st.note !== ""
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        role: "meta"
        text: Ae.nb(st.note)
        color: Ae.ink("text3", st.restGround)
        elide: Text.ElideNone
    }
    Item {
        id: trailingSlot
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        width: childrenRect.width
        height: childrenRect.height
    }
}
