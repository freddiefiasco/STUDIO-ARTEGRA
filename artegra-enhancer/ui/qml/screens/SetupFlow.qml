import QtQuick
import "../ae"

// First-run setup: only on the first run, for Repair and for missing files, as a
// real modal state. The workspace is not built behind it; only Help and the window's own buttons act. The card's three
// numbered steps are real (NE2): Accept the licences, under which its controls sit; Download the models with the real
// fraction, bar and Pause; Check the files and start the engine. Their words and fraction come from the installer
// (host/installation.py) through installationBridge. The card is centred while it fits and scrolls with a visible track
// when the window is shorter than it (960 x 540), so Repair installation… is never pressed against the steps.
Item {
    id: flow
    property var app: null
    property var scene: null                 // a demo fixture's recorded setup state
    readonly property bool fixture: scene !== null && scene !== undefined
    readonly property string st: fixture ? (scene.stageName || "") : installationBridge.stage
    readonly property int stage: fixture ? (scene.stage !== undefined ? scene.stage : 1)
                                 : (st === "welcome" ? 0 : (st === "models" || st === "installing" || st === "paused" || st === "pausing" ? 1
                                    : (st === "checking" ? (installationBridge.fraction > 0.9 ? 2 : 1) : (st === "complete" || st === "ready" ? 3 : 1))))
    readonly property real progress: fixture ? (scene.progress || 0) : installationBridge.fraction
    // the installer's own words, joined with a comma (no middle dot in what people read); while the models download, and
    // while that download is paused, the download's own amount ("6.2 of 14.1 GB"), so a paused step reads "Paused at 6.2
    // of 14.1 GB" (S09) and never the pause's sentence after "Paused at"
    readonly property string words: (fixture ? (scene.fraction || "")
                                             : (installationBridge.amount !== "" ? installationBridge.amount : installationBridge.status)).replace(/\s*·\s*/g, ", ")
    property bool accepted: fixture ? !!scene.accepted : installationBridge.accepted
    // a Studio render for the card's right half: the fixture's; an installed copy bundles none yet (the build script's
    // item), so its card shows the steps alone
    readonly property string picture: fixture && scene.picture ? scene.picture : ""
    readonly property string beforePicture: fixture && scene.beforePicture ? scene.beforePicture : ""
    readonly property alias card: card
    readonly property int cardW: 1040             // the steps' 520 and the render's 520
    readonly property int cardH: 560
    Accessible.role: Accessible.Dialog
    Accessible.name: "Set up Artegra Enhancer"

    Rectangle { anchors.fill: parent; color: Ae.canvas }
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: (w) => w.accepted = true }
    Flickable {
        id: frame
        anchors.fill: parent
        contentWidth: width
        contentHeight: Math.max(height, card.height + 2 * Ae.sp32)
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        AeSetupCard {
            id: card
            objectName: "dialogFrame"        // the frame the capture's dialog-fit report measures
            readonly property string frameName: "First-run setup"
            x: Math.round((frame.width - width) / 2)
            y: Math.round(Math.max(Ae.sp32, (frame.height - height) / 2))
            width: flow.picture !== "" ? Math.min(flow.cardW, frame.width - 2 * Ae.sp32) : Math.min(stepsW, frame.width - 2 * Ae.sp32)
            height: Math.max(Math.min(flow.cardH, frame.height - 2 * Ae.sp32), contentH)
            stage: flow.stage
            progress: flow.progress
            fraction: flow.words
            accepted: flow.accepted
            paused: fixture ? !!flow.scene.paused : (installationBridge.stage === "paused" || installationBridge.stage === "pausing")
            error: fixture ? !!flow.scene.error : installationBridge.stage === "error"
            errorText: fixture ? (flow.scene.error || "") : installationBridge.status
            picture: flow.picture
            beforePicture: flow.beforePicture
            // the download step's one button reads Pause while it runs and Resume once paused, and sends this request
            // both times (AeSetupStep): a running setup pauses, a paused one starts again from its saved transfer
            onPauseRequested: if (!flow.fixture) { if (installationBridge.busy) installationBridge.pause(); else installationBridge.start() }
            onRetryRequested: if (!flow.fixture) installationBridge.start()
            onRepairRequested: if (!flow.fixture) installationBridge.start()
            onReadLicencesRequested: if (!flow.fixture) installationBridge.openTerms("application")
            onAcceptToggled: (on) => { if (flow.fixture) flow.accepted = on; else installationBridge.setAccepted(on) }
            onStartRequested: if (!flow.fixture) installationBridge.start()
        }
    }
    AeScrollBar {
        x: parent.width - Ae.sp8 - width
        y: 0
        width: Ae.scrollTrack
        height: parent.height
        visible: frame.contentHeight > frame.height + 0.5
        size: frame.visibleArea.heightRatio
        position: frame.visibleArea.yPosition
        onMoved: (p) => frame.contentY = p * frame.contentHeight
    }
}
