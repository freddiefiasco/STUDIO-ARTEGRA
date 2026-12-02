import QtQuick

// Zoom control: zoom out, a 96 px zoom slider, zoom in, and a percentage menu (Fit, 50, 100, 200,
// 400 %). Disabled until an image is shown. Three forms, which the status row picks by its own width:
//   full     minus, the slider, plus and the percentage menu
//   compact  the slider hides; minus, plus and the menu stay
//   menu     one menu button with the lens glyph, its name and tooltip saying the zoom ("Zoom, 100 %"); the menu holds
//            Zoom in, Zoom out and the percentages, each with its key
AeControl {
    id: zc
    property bool compact: false
    property string form: compact ? "compact" : "full"
    property real zoom: 1.0            // 1 = 100 %
    property bool fit: false
    readonly property string percent: fit ? "Fit" : Math.round(zoom * 100) + " %"
    signal zoomOut()
    signal zoomIn()
    signal menuRequested()
    activeFocusOnTab: false
    keyActivates: false
    implicitWidth: row.width
    implicitHeight: Ae.hControl
    width: implicitWidth
    height: implicitHeight
    Accessible.role: Accessible.Grouping
    a11yName: "Zoom, " + percent
    Row {
        id: row
        spacing: Ae.sp4
        AeIconButton { visible: zc.form !== "menu"; iconName: "zoomOut"; label: "Zoom out"; shortcut: "Ctrl+−"; disabled: zc.disabled; disabledReason: zc.disabledReason; onActivated: zc.zoomOut() }
        Item {
            visible: zc.form === "full"
            width: 96
            height: Ae.hControl
            Rectangle { y: 14; width: parent.width; height: Ae.sliderTrack; radius: 2; color: Ae.trackRest }
            Rectangle {
                y: 14
                width: Math.round(parent.width * Math.min(1, Math.log(Math.max(0.05, zc.zoom) / 0.05) / Math.log(4 / 0.05)))
                height: Ae.sliderTrack
                radius: 2
                color: zc.disabled ? Ae.text4 : Ae.accent
            }
            Rectangle {
                x: Math.round(parent.width * Math.min(1, Math.log(Math.max(0.05, zc.zoom) / 0.05) / Math.log(4 / 0.05))) - 6
                y: 10
                width: 12
                height: 12
                radius: 6
                antialiasing: true
                color: zc.disabled ? Ae.text4 : Ae.accent
                border.width: 2
                border.color: Ae.panel
            }
        }
        AeIconButton { visible: zc.form !== "menu"; iconName: "zoomIn"; label: "Zoom in"; shortcut: "Ctrl++"; disabled: zc.disabled; disabledReason: zc.disabledReason; onActivated: zc.zoomIn() }
        AeSelect {
            visible: zc.form !== "menu"
            width: 72
            valueText: zc.percent
            tabularValue: true
            label: ""
            disabled: zc.disabled
            disabledReason: zc.disabledReason
            a11yName: "Zoom percentage"
            onOpenRequested: zc.menuRequested()
        }
        AeIconButton {
            visible: zc.form === "menu"
            opensMenu: true
            iconName: "zoom"
            label: "Zoom"
            valueText: zc.percent
            disabled: zc.disabled
            disabledReason: zc.disabledReason
            onMenuRequested: zc.menuRequested()
        }
    }
}
