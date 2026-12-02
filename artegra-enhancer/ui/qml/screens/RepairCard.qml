import QtQuick
import "../ae"

// Repair: a progress card over the canvas while the installation is checked and what is missing is restored.
// The workspace is read-only meanwhile. Its words and fraction come from the installer (installationBridge), or from
// a demo fixture's recording.
// starts again), when it is paused, when the host did not start it (a copy run from its folder, or a run already
// going), and when files are missing at its end, where first-run setup takes over (Main.qml setupShown). A repair that
// stops with an error while the installation is still usable stays, saying why, until Cancel.
Item {
    id: rc
    objectName: "dialogFrame"                // the frame the capture's dialog-fit report measures
    readonly property string frameName: "Repairing the installation"
    property var app: null
    property var scene: null
    readonly property bool fixture: scene !== null && scene !== undefined
    readonly property real fraction: fixture ? (scene.progress || 0) : installationBridge.fraction
    readonly property string words: (fixture ? (scene.fraction || "") : installationBridge.status).replace(/\s*·\s*/g, ", ")
    property bool started: false             // the repair this card was shown for has begun on the host
    width: Ae.dialogMessage
    height: col.height + 2 * Ae.sp24
    Accessible.role: Accessible.Dialog
    Accessible.name: "Repairing the installation"
    function close() { if (rc.app) rc.app.repairShown = false }
    function cancel() { if (!rc.fixture) installationBridge.pause(); close() }
    function settle() {
        if (rc.fixture || !rc.visible || !rc.app) return
        if (installationBridge.busy) { rc.started = true; return }
        var st = installationBridge.stage
        if (!rc.started || st === "ready" || st === "paused" || !installationBridge.complete) close()
    }
    // the card is shown first and the host asked second (Main.askRepair), so the check waits for the turn to end
    onVisibleChanged: { rc.started = false; if (rc.visible) Qt.callLater(rc.settle) }
    Connections { target: rc.fixture ? null : installationBridge; function onChanged() { rc.settle() } }
    AeFloat { anchors.fill: parent }
    Column {
        id: col
        x: Ae.sp24
        y: Ae.sp24
        width: rc.width - 2 * Ae.sp24
        spacing: Ae.sp12
        AeText { role: "heading"; text: "Repairing the installation"; color: Ae.ink("text1", Ae.float) }
        AeLines { width: parent.width; wrapMode: Text.Wrap; elide: Text.ElideNone; color: Ae.ink("text2", Ae.float)
                  words: "Checks every file the app needs and restores what is missing. Your images, results and settings stay." }
        AeProgressBar { width: parent.width; value: rc.fraction; ground: Ae.float }
        AeText { tabular: true; role: "meta"; text: Ae.nb(rc.words); color: Ae.ink("text2", Ae.float); width: parent.width; wrapMode: Text.Wrap; elide: Text.ElideNone }
        Item { width: 1; height: Ae.sp4 }
        AeButton {
            anchors.right: parent.right
            kind: "secondary"
            onFloat: true
            text: "Cancel"
            onActivated: rc.cancel()
        }
    }
}
