import QtQuick

// Setup card: first run, Repair and missing files only, as a real modal flow
// on the canvas. Two parts. Left, on the float: the brandmark, the title "Set up Artegra Enhancer" (18/600), what it
// will do in one plain line, the three numbered steps (AeSetupStep, NE2: Accept the licences; Download the models with
// the real fraction, bar and Pause; Check the files and start the engine), and a foot with Repair installation….
// Right: a Studio Artegra render split into Before and Result, so the person sees what the download is for; with no
// render to show (an installed copy with none bundled) the right part is not drawn and the steps stand alone.
// stage: 0 licence, 1 download, 2 check and start, 3 ready. paused and error act on the current step.
// Each step draws only its own parts: the licence step holds Read the licences, the
// acceptance checkbox and Start setup under its own title, with no track and no Pause; the bar, the fraction and
// Pause belong to the download; the check has its bar and words but nothing to pause. Repair installation… is pinned
// to the card's foot with 24 px of air above it, so nothing touches it whatever the step.
AeControl {
    id: card
    property int stage: 1
    property real progress: 0.44
    property string fraction: "6.2 of 14.1 GB, about 9 min left"
    property bool paused: false
    property bool accepted: false
    property url picture: ""
    property url beforePicture: ""
    readonly property var stepTexts: ["Accept the licences", "Download the models", "Check the files and start the engine"]
    // one figure for the first engine start everywhere (the deck, "Models load once, about 3 min"; S01 says the
    // same); the download's size is said once, in its own step
    readonly property var stepDetails: ["The app's and the models' licences, in plain words.", "About 14 GB, downloaded once.",
                                        "Models load once, about 3 min."]
    readonly property real stepsW: 520
    // the card is at least as tall as its steps, the foot's air and Repair (the flow scrolls it when the window is short)
    readonly property real contentH: col.y + col.height + Ae.sp24 + Ae.hControl + Ae.sp24
    signal pauseRequested()
    signal retryRequested()
    signal repairRequested()
    signal readLicencesRequested()
    signal acceptToggled(bool on)
    signal startRequested()
    activeFocusOnTab: false
    keyActivates: false
    onFloat: true
    width: 1040
    height: 560
    Accessible.role: Accessible.Pane
    a11yName: "Set up Artegra Enhancer"

    Rectangle { anchors.fill: parent; color: Ae.canvas }
    Item {
        id: left
        width: card.picture.toString() !== "" ? card.stepsW : card.width
        height: parent.height
        AeFloat { anchors.fill: parent; shadow: false; radius: 0 }
        Column {
            id: col
            x: Ae.sp32
            y: Ae.sp32
            width: Math.min(card.stepsW, left.width) - 2 * Ae.sp32
            spacing: Ae.sp16
            AeBrandmark { unit: 6; color: Ae.ink("text1", Ae.float) }
            AeText { role: "heading"; text: "Set up Artegra Enhancer"; color: Ae.ink("text1", Ae.float); elide: Text.ElideNone }
            AeLines {
                width: parent.width
                words: "Upscales your renders on this computer's graphics cards. Your images never leave it."
                color: Ae.ink("text2", Ae.float)
                wrapMode: Text.Wrap
                elide: Text.ElideNone
            }
            Item { width: 1; height: Ae.sp8 }
            AeSetupStep {
                width: col.width
                onFloat: true
                number: 1
                text: card.stepTexts[0]
                detail: card.stage === 0 ? card.stepDetails[0] : ""
                stage: card.stage > 0 ? "done" : "current"
                showProgress: false
                pausable: false
                error: card.error && card.stage === 0
                errorText: card.errorText
                AeButton {
                    kind: "secondary"
                    onFloat: true
                    text: "Read the licences"
                    onActivated: card.readLicencesRequested()
                }
                AeCheckBox {
                    controlled: true
                    onFloat: true
                    width: col.width - 20 - Ae.sp12
                    text: "I accept the licences of the app and its models"
                    chosen: card.accepted
                    onToggled: (on) => card.acceptToggled(on)
                }
                AeButton {
                    kind: "primary"
                    onFloat: true
                    text: "Start setup"
                    disabled: !card.accepted
                    disabledReason: "Accept the licences to start."
                    onActivated: card.startRequested()
                }
            }
            AeSetupStep {
                width: col.width
                onFloat: true
                number: 2
                text: card.stepTexts[1]
                detail: card.stage === 1 ? "" : card.stepDetails[1]
                stage: card.stage > 1 ? "done" : (card.stage === 1 ? "current" : "waiting")
                progress: card.progress
                fraction: card.fraction
                paused: card.paused
                error: card.error && card.stage === 1
                errorText: card.errorText
                forceHover: card.forceHover && card.stage === 1
                forcePressed: card.forcePressed && card.stage === 1
                forceFocus: card.forceFocus && card.stage === 1
                onPauseRequested: card.pauseRequested()
                onRetryRequested: card.retryRequested()
            }
            AeSetupStep {
                width: col.width
                onFloat: true
                number: 3
                text: card.stepTexts[2]
                detail: card.stage === 2 ? "" : card.stepDetails[2]
                stage: card.stage > 2 ? "done" : (card.stage === 2 ? "current" : "waiting")
                progress: card.progress
                fraction: card.fraction
                pausable: false
                error: card.error && card.stage === 2
                errorText: card.errorText
                onRetryRequested: card.retryRequested()
            }
        }
        AeButton {
            // a quiet button's word lines up with the column above it; its hover body bleeds into the margin
            x: Ae.sp32 - Ae.sp12
            anchors.bottom: parent.bottom
            anchors.bottomMargin: Ae.sp24
            kind: "quiet"
            onFloat: true
            text: "Repair installation…"
            onActivated: card.repairRequested()
        }
    }
    Item {
        x: left.width
        width: card.width - left.width
        height: card.height
        visible: width > 0 && card.picture.toString() !== ""
        clip: true
        Image {
            objectName: "aePicture"
            anchors.fill: parent
            source: card.picture
            fillMode: Image.PreserveAspectCrop
            smooth: true
            mipmap: true
        }
        // the Before half shows the render as it went in (beforePicture), so the split is a real before and after
        Item {
            visible: card.beforePicture.toString() !== ""
            width: parent.width / 2
            height: parent.height
            clip: true
            Image {
                objectName: "aePicture"
                width: parent.parent.width
                height: parent.height
                source: card.beforePicture
                fillMode: Image.PreserveAspectCrop
                smooth: true
                mipmap: true
            }
        }
        AeSeam { x: (parent.width - width) / 2; height: parent.height; activeFocusOnTab: false }
        AeChip { x: Ae.sp8; anchors.bottom: parent.bottom; anchors.bottomMargin: Ae.sp8; text: "Before"; activeFocusOnTab: false }
        AeChip { x: parent.width / 2 + Ae.sp16; anchors.bottom: parent.bottom; anchors.bottomMargin: Ae.sp8; text: "Redux 2×, Default"; activeFocusOnTab: false }
    }
}
