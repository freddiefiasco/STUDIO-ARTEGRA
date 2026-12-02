import QtQuick
import "../../ui/qml/ae"

// One component's state matrix: a row per variant on the component's real ground, a column per state.
// Each cell is the real component with the state set by its properties. A state the component does not take is
// written in the cell as "Not used" with the reason, never left blank.
// Cells size to what they hold (P10): every column is as wide as the widest component or forced
// tooltip in the grid, and every row as tall as its tallest component with its tooltip under it, so a tooltip never
// lies over the next cell and a component never hangs out of its cell; the census fails either if it happens.
// A combination state takes its base state's per-state values first (busyFocus takes busy's busyText; P8).
Column {
    id: grid
    property string title: ""
    property string note: ""
    property Component component
    property var variants: []
    property var states: Ae.stateNames
    property int labelW: 176
    property int cellW: 184
    property int cellH: 72
    property int padX: 16
    property int padY: 12
    property color ground: Ae.panel
    spacing: 0

    readonly property var baseOf: ({ disabledFocus: "disabled", chosenFocus: "chosen", chosenHover: "chosen", busyFocus: "busy" })
    // Version 5: a variant may ask for steps between two of its states, steps: [[a, b, x, y]]
    // (a point in the component's own coordinates; the default for a grid is stepsAll). The renderer reads the two
    // pixels and needs 1.1:1 between them, so a press that looks like its hover, or a chosen pane that looks like a
    // focused one, fails the board.
    readonly property bool isStateGrid: true
    property var stepsAll: []
    function stepPoints(target) {
        var out = []
        for (var i = 0; i < strips.count; ++i) {
            var st = strips.itemAt(i)
            if (!st) continue
            var list = st.v.steps !== undefined ? st.v.steps : stepsAll
            for (var j = 0; j < list.length; ++j) {
                var s = list[j], ia = grid.states.indexOf(s[0]), ib = grid.states.indexOf(s[1])
                var ca = ia >= 0 ? st.cellItem(ia) : null, cb = ib >= 0 ? st.cellItem(ib) : null
                if (!ca || !cb) continue
                // a negative x or y counts from the component's right or bottom edge; "mid" is the middle
                var px = s[2] === "mid" ? ca.width / 2 : (s[2] < 0 ? ca.width + s[2] : s[2])
                var py = s[3] === "mid" ? ca.height / 2 : (s[3] < 0 ? ca.height + s[3] : s[3])
                var pa = ca.mapToItem(target, px, py), pb = cb.mapToItem(target, px, py)
                out.push({ name: grid.title + " / " + st.v.label + ": " + Ae.stateLabels[s[0]] + " against " + Ae.stateLabels[s[1]],
                           ax: pa.x, ay: pa.y, bx: pb.x, by: pb.y, need: s[4] || 1.1 })
            }
        }
        return out
    }
    // the widest cell any row needs, and so the one column width of this grid
    readonly property real colW: {
        var m = cellW
        for (var i = 0; i < strips.count; ++i) { var st = strips.itemAt(i); if (st) m = Math.max(m, st.needW) }
        return Math.ceil(m)
    }
    function apply(item, s, v) {
        var k
        if (v.props) for (k in v.props) item[k] = v.props[k]
        if (s === "hover") item.forceHover = true
        else if (s === "pressed") { item.forceHover = true; item.forcePressed = true }
        else if (s === "focus") item.forceFocus = true
        else if (s === "disabled") { item.disabled = true; item.disabledReason = v.reason || ""; item.showTip = v.reason !== undefined }
        else if (s === "chosen") item.chosen = true
        else if (s === "busy") item.busy = true
        else if (s === "error") { item.error = true; item.errorText = v.errorText || ""; item.showTip = v.errorTip === true }
        else if (s === "disabledFocus") { item.disabled = true; item.disabledReason = v.reason || ""; item.forceFocus = true; item.showTip = v.reason !== undefined }
        else if (s === "chosenFocus") { item.chosen = true; item.forceFocus = true }
        else if (s === "chosenHover") { item.chosen = true; item.forceHover = true }
        else if (s === "busyFocus") { item.busy = true; item.forceFocus = true }
        var b = baseOf[s]
        if (b && v.perState && v.perState[b]) for (k in v.perState[b]) item[k] = v.perState[b][k]
        if (v.perState && v.perState[s]) for (k in v.perState[s]) item[k] = v.perState[s][k]
    }

    AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: grid.title }
    AeText {
        objectName: "boardLabel"
        visible: grid.note !== ""
        role: "meta"
        text: grid.note
        width: Math.min(1200, grid.labelW + grid.colW * grid.states.length)      // wrapped at 1,200 px
        wrapMode: Text.Wrap
        elide: Text.ElideNone
    }
    Item { width: 1; height: 12 }
    Row {
        Item { width: grid.labelW; height: 24 }
        Repeater {
            model: grid.states.length
            Item { width: grid.colW; height: 32; required property int index
                   AeText { objectName: "boardLabel"; role: "meta"; width: grid.colW - 8; wrapMode: Text.Wrap; elide: Text.ElideNone
                            text: Ae.stateLabels[grid.states[parent.index]] } }
        }
    }
    Column {
        spacing: 8
        Repeater {
            id: strips
            model: grid.variants.length
            Row {
                id: strip
                required property int index
                readonly property var v: grid.variants[index]
                readonly property real needW: { var m = 0; for (var i = 0; i < cells.count; ++i) { var c = cells.itemAt(i); if (c) m = Math.max(m, c.needW) } return m }
                readonly property real needH: { var m = 0; for (var i = 0; i < cells.count; ++i) { var c = cells.itemAt(i); if (c) m = Math.max(m, c.needH) } return m }
                readonly property int h: Math.ceil(Math.max(v.cellH || grid.cellH, needH, stripLabel.height + grid.padY + 8 + 8))
                function cellItem(k) { var c = cells.itemAt(k); return c ? c.it : null }
                Item {
                    width: grid.labelW
                    height: strip.h
                    AeText {
                        id: stripLabel
                        objectName: "boardLabel"
                        role: "meta"
                        color: Ae.text2
                        y: grid.padY + 8
                        width: grid.labelW - 16
                        text: strip.v.label
                        wrapMode: Text.Wrap
                        elide: Text.ElideNone
                    }
                }
                Rectangle {
                    width: grid.colW * grid.states.length
                    height: strip.h
                    color: strip.v.ground || grid.ground
                    Row {
                        Repeater {
                            id: cells
                            model: grid.states.length
                            Item {
                                id: cell
                                required property int index
                                readonly property string s: grid.states[index]
                                readonly property string notUsed: strip.v.notUsed && strip.v.notUsed[s] ? strip.v.notUsed[s] : ""
                                property string cellId: grid.title + " / " + strip.v.label + " / " + Ae.stateLabels[s]
                                readonly property bool aeCell: true
                                readonly property var it: loader.item
                                readonly property bool tipOn: !!it && it.tipShown === true && !!it.tipFloat
                                readonly property real tipW: tipOn ? it.tipFloat.implicitWidth : 0
                                readonly property real tipH: tipOn ? it.tipFloat.implicitHeight : 0
                                readonly property bool tipSide: !!it && it.tipBeside === true
                                readonly property real needW: !it ? 0 : (tipSide ? it.width + Ae.sp8 + tipW : Math.max(it.width, tipW)) + 2 * grid.padX
                                readonly property real needH: !it ? 0 : (tipSide ? Math.max(it.height, tipH) : it.height + (tipOn ? Ae.sp8 + tipH : 0)) + 2 * grid.padY
                                width: grid.colW
                                height: strip.h
                                // the picture a component sits on, under the cells that hold one; a "Not used" note keeps
                                // the plain ground, so no board words lie on a picture. Inset to the cells'
                                // padding when asked, so a component drawn its full height spans it
                                Image {
                                    objectName: "aePicture"
                                    visible: !!strip.v.groundImage && cell.notUsed === ""
                                    anchors.fill: parent
                                    anchors.topMargin: strip.v.groundInsetY || 0
                                    anchors.bottomMargin: strip.v.groundInsetY || 0
                                    source: strip.v.groundImage || ""
                                    fillMode: Image.PreserveAspectCrop
                                    verticalAlignment: Image.AlignVCenter
                                    smooth: true
                                }
                                Loader {
                                    id: loader
                                    x: grid.padX
                                    y: grid.padY
                                    active: cell.notUsed === ""
                                    sourceComponent: grid.component
                                    onLoaded: grid.apply(item, cell.s, strip.v)
                                }
                                AeText {
                                    objectName: "boardLabel"
                                    visible: cell.notUsed !== ""
                                    x: grid.padX
                                    y: grid.padY + 2
                                    width: grid.colW - 2 * grid.padX
                                    role: "meta"
                                    color: Ae.helperOn((strip.v.ground || grid.ground) === Ae.raised)
                                    text: "Not used: " + cell.notUsed
                                    wrapMode: Text.Wrap
                                    elide: Text.ElideNone
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
