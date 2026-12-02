import QtQuick
import "../../ui/qml/ae"

Board {
    title: "Setup card and steps, drop target and import page, the Activity window"
    readonly property var imgs: typeof boardImages !== "undefined" ? boardImages : []
    Column {
        spacing: 40
        StateGrid {
            title: "Setup step (numbered: a real sequence, NE2)"
            note: "First run, Repair and missing files only. The figure sits in a 20 px square well with 4 px corners, like the keycap. Waiting: a canvas well with a 1 px edge. Current: the accent well with an onAccent figure, the real bar, the fraction in the trade's units and Pause. Done: the check in the same square."
            component: Component { AeSetupStep {} }
            states: ["rest", "chosen", "busy", "error"]
            cellW: 472
            cellH: 156
            ground: Ae.float
            variants: [
                { label: "2 Download the models", props: { number: 2, text: "Download the models", detail: "About 14 GB, downloaded once. Your images stay on this computer.", stage: "waiting", width: 440 },
                  perState: { chosen: { stage: "done" }, busy: { stage: "current", progress: 0.44, fraction: "6.2 of 14.1 GB, about 9 min left" } },
                  errorText: "The download stopped. The connection dropped at 6.2 GB. Try again to resume from there." },
                { label: "Paused", props: { number: 2, text: "Download the models", stage: "current", progress: 0.44, fraction: "6.2 of 14.1 GB", paused: true, width: 440 },
                  notUsed: { chosen: "see above.", busy: "see above.", error: "see above." } }
            ]
        }
        Column {
            spacing: 12
            property string cellId: "Setup card"
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "Setup card (S09): two parts, the steps on the float and a Studio Artegra render split into Before and Result" }
            AeText { objectName: "boardLabel"; role: "meta"; width: 1040; wrapMode: Text.Wrap; elide: Text.ElideNone
                     text: "A real modal state of the window, not an overlay on a live workspace. Step 2 is current with its real fraction; the second card shows the same step stopped, with what happened and Try again." }
            Row {
                spacing: 32
                AeSetupCard { picture: imgs.length ? imgs[0] : "" }
                AeSetupCard { picture: imgs.length ? imgs[0] : ""; width: 520; error: true; errorText: "The download stopped. The connection dropped at 6.2 GB. Try again to resume from there." }
            }
        }
        StateGrid {
            title: "Drop target (import page)"
            note: "The size of a 16:10 picture at Fit, 1 px controlEdge outline; while a drag is over the window, a 2 px accent outline and what will happen. No illustration, no headline. Shown at 1280 x 800's target size, 896 x 560."
            component: Component { AeDropTarget {} }
            states: ["rest", "hover", "busy", "error"]
            labelW: 120
            cellW: 928
            cellH: 592
            ground: Ae.canvas
            variants: [
                { label: "Import page", props: { engineLine: "The engine is starting. The first start takes about 3 min. You can add images now." },
                  perState: { hover: { dragCount: 12 } },
                  errorText: "2 files can't be added. They are PDF. Add PNG, JPEG, TIFF, WebP or BMP." },
                { label: "Narrowest real size (the compact canvas, 480 x 300)", cellH: 332, props: { width: 480, height: 300, engineLine: "The first start takes about 3 min." },
                  perState: { hover: { dragCount: 12 } },
                  errorText: "2 files can't be added. They are PDF. Add PNG, JPEG, TIFF, WebP or BMP." }
            ]
        }
        Column {
            spacing: 12
            property string cellId: "Activity window"
            AeText { objectName: "boardLabel"; role: "body"; color: Ae.text1; text: "The Activity window (its own window; this is its content): the plain timeline, Problems only, Show technical details, Copy" }
            AeText { objectName: "boardLabel"; role: "meta"; width: 1400; wrapMode: Text.Wrap; elide: Text.ElideNone
                     text: "Left: as it opens. Middle: Show technical details on, so the engine's own line sits under its message, never over it. Right: before anything has happened (Copy is unavailable, with its reason). Each past event wears the glyph of what happened (added, started, done, failed, a warning, also for a batch that finished with failures); none wears the working spinner." }
            Row {
                spacing: 32
                Repeater {
                    model: [false, true]
                    AeActivityWindow {
                        required property var modelData
                        showTechnical: modelData
                        entries: [
                            { time: "7:40 pm", kind: "added", text: "Added 12 images from Sample05 House." },
                            { time: "7:41 pm", kind: "started", text: "Started 12 images in Redux at 2×, on GPU 1 and GPU 2." },
                            { time: "8:05 pm", kind: "done", text: "Sample05_House_Exterior-Dusk_View-01_REV-D.jpg is done. Saved as Sample05_House_Exterior-Dusk_View-01_REV-D_cu2x.png beside it." },
                            { time: "9:30 pm", kind: "failed", text: "GPU 2 ran out of graphics memory during the detail pass. Try again using less memory.", technical: "CUDA out of memory while allocating 2.25 GiB on device 1 (stage detail, tile 14 of 24)." },
                            { time: "9:31 pm", kind: "warning", text: "GPU 2 is off for this batch. GPU 1 carries on.", technical: "Worker 1 exited with code 3. Restart 2 of 3 was skipped for this batch." },
                            { time: "11:12 pm", kind: "warning", text: "The batch finished. 11 done, 1 failed. It took 3 h 31 min." }
                        ]
                    }
                }
                AeActivityWindow { width: 600; entries: []; showCopyReason: true }
            }
        }
    }
}
