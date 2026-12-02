import QtQuick

// Text in one of the five roles: meta 12/16, body 13/18, bodyStrong 13/18 at 500, title 15/20 at 600,
// heading 18/24 at 600. The family and style come from the file that role's weight loaded from (Ae.familyFor), so a
// role never asks for "Instrument Sans" plus a weight. Figures that change or align take tabular figures.
Text {
    id: t
    property string role: "body"
    property bool tabular: false
    property bool mustShow: false       // errors and limits: never elided; the board census fails them if they are cut
    property bool fullTextElsewhere: false   // a cell that may elide because its owner puts the whole text in its tooltip
    property bool shortened: false      // the owner cut the words itself (a name cut at word boundaries); the census counts it as cut
    // a cut name's room and whole name, for the capture's name check: a cut fills its
    // room, and two files never draw the same cut words
    property real cutRoom: -1
    property string wholeText: ""
    property string cutRule: ""           // "tail": a list's names cut to one tail (the Upscale dialog's queue); "front": a
                                          // version row's whole tail from the word that tells its image apart
    readonly property var spec: Ae.roleOf(role)
    color: role === "meta" ? Ae.text3 : (role === "body" ? Ae.text2 : Ae.text1)
    font.family: Ae.familyFor(spec.weight)
    font.styleName: Ae.styleFor(spec.weight)
    font.pixelSize: spec.size
    font.weight: spec.weight
    font.letterSpacing: spec.track
    font.hintingPreference: Font.PreferVerticalHinting
    font.features: tabular ? { "tnum": 1 } : { "tnum": 0 }
    lineHeightMode: Text.FixedHeight
    lineHeight: spec.line
    verticalAlignment: Text.AlignTop
    textFormat: Text.PlainText
    renderType: Ae.renderType
    elide: mustShow ? Text.ElideNone : Text.ElideRight
    Accessible.ignored: true
}
