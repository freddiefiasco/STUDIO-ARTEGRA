import QtQuick
import QtQuick.Window
import "../ae"
import "logic.js" as L

// The canvas: the viewed image on the darkest neutral.
// Single shows the result (or the live preview while it runs, or the source before a result); Split shows Before and
// the result in one pane with a full-height seam; Side by side shows them in two panes, zoom and position synced.
// The picture is one focus stop (F6 lands on it): arrows pan, Shift+arrows a screen, Home and End to the edges,
// + − 0 1 zoom (single keys only here, and only while Preferences > Shortcuts allows them), B, S and Y change the view,
// and Space held shows Before. The wheel zooms around the pointer; dragging pans once the picture is larger than the pane.
FocusScope {
    id: cv
    property var session: null
    property var app: null
    property string viewMode: "single"
    property bool beforeOn: false
    property bool spaceBefore: false
    property bool protectTint: false
    property real zoom: 0                   // 0 = Fit
    property real cx: 0.5
    property real cy: 0.5
    property real seam: 0.5
    property bool singleKeys: true
    property bool regionFailed: false        // the full-detail view did not load (the service's region answer failed)
    property real tintOpacity: 0.25          // the protect tint's strength, the Protect workspace's slider (the design's 25 %)
    // the chip's words when full detail could not be loaded: the short form on a narrow pane
    function fallbackWords(paneWidth) { return paneWidth < 420 ? "Preview only, full detail failed" : "Full detail did not load. Showing a preview." }
    // a box of the view (the viewed result's pixels) at full size from the service: the result's, or the source's for a
    // Before pane. Each picture is asked in its own pixels: the source's, and in Compare each version's own size, which
    // need not be the view's (a 2x version beside a 4x one was asked the 4x's coordinates, so its pane
    // showed its bottom-right corner, or nothing, under its name)
    function sizeOf(kind, version) {
        if (!im) return [1, 1]
        if (kind === "before") return [im.w, im.h]
        if (!version) return [vw, vh]
        return version.outputSize && version.outputSize.length === 2 ? version.outputSize : [im.w * version.scale, im.h * version.scale]
    }
    function askScaleOf(kind, version) {
        var sz = sizeOf(kind, version)
        return Math.max(sz[0] / Math.max(1, vw), sz[1] / Math.max(1, vh))
    }
    function regionUrl(kind, version, x, y, w, h) {
        if (!im || !session) return ""
        if (kind !== "before" && !version) return ""
        var sz = sizeOf(kind, version), fx = sz[0] / Math.max(1, vw), fy = sz[1] / Math.max(1, vh)
        var ax = Math.floor(x * fx), ay = Math.floor(y * fy)
        var aw = Math.max(1, Math.min(4096, Math.ceil((x + w) * fx) - ax)), ah = Math.max(1, Math.min(4096, Math.ceil((y + h) * fy) - ay))
        var what = kind === "before" ? "kind=source" : "kind=result&job=" + version.jobId + "&item=" + version.itemId
        return session.service.mediaUrl("/api/media/" + im.id + "/region?" + what + "&x=" + ax + "&y=" + ay + "&w=" + aw + "&h=" + ah)
    }
    // the whole picture at w x h device px (the service's sized copy; under 100 %)
    function sizedUrl(kind, version, w, h) {
        if (!im || !session) return ""
        if (kind !== "before" && !version) return ""
        var what = kind === "before" ? "" : "kind=result&job=" + version.jobId + "&item=" + version.itemId + "&"
        return session.service.mediaUrl("/api/media/" + im.id + "/proxy?" + what + "w=" + Math.round(w) + "&h=" + Math.round(h))
    }
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property var im: session ? session.viewed : null
    readonly property var run: im ? im.run : null
    readonly property var lastVersion: im && im.versions && im.versions.length ? im.versions[im.versions.length - 1] : null
    readonly property var liveItem: run && session ? session.live[run.jobId + "/" + run.itemId] || null : null
    readonly property bool isRunning: !!(run && (run.state === "running" || run.state === "preparing" || run.state === "finishing"))
    readonly property bool hasLive: isRunning && !!liveItem && !!liveItem.canvas_url
    readonly property bool hasResult: !!lastVersion || hasLive
    readonly property bool showBefore: beforeOn || spaceBefore || !hasResult
    readonly property var outSize: lastVersion && lastVersion.outputSize ? lastVersion.outputSize
                                  : (run && run.outputSize ? run.outputSize : (im ? [im.w * im.settings.scale, im.h * im.settings.scale] : [1, 1]))
    readonly property real vw: hasResult ? outSize[0] : (im ? im.w : 1)
    readonly property real vh: hasResult ? outSize[1] : (im ? im.h : 1)
    readonly property url beforeUrl: im && session ? session.service.mediaUrl(im.proxyPath) : ""
    readonly property url afterUrl: {
        if (!im || !session) return ""
        if (hasLive) return session.service.mediaUrl(liveItem.canvas_url + (session.service.fixtureMode ? "&media=" + im.id : ""))
        if (lastVersion) return session.service.mediaUrl("/api/media/" + im.id + "/proxy?kind=result&job=" + lastVersion.jobId + "&item=" + lastVersion.itemId)
        return ""
    }
    readonly property string resultName: lastVersion ? L.modeLabel(lastVersion.mode) + " " + L.scaleWord(lastVersion.scale) + ", " + lastVersion.look : ""
    readonly property string liveName: {
        if (!isRunning) return ""
        // an image made in parts names its part, one made in one part its pass (logic.passWords)
        var run = im && im.run
        if (run && run.stages > 1) return "Preview, part " + ((run.stage || 0) + 1) + " of " + run.stages + ", not final"
        if (!liveItem || !liveItem.pass) return "Preview, not final"
        return "Preview, pass " + (liveItem.pass_index || 1) + " of " + (liveItem.passes || 1) + ", not final"
    }
    readonly property string afterName: hasLive ? liveName : resultName
    readonly property rect liveRegion: {
        var r = liveItem && liveItem.rects && liveItem.rects.length ? liveItem.rects[liveItem.rects.length - 1] : null
        return r ? Qt.rect(r.x, r.y, r.w, r.h) : Qt.rect(0, 0, 0, 0)
    }
    readonly property real paneW: viewMode === "side" && hasResult ? (width - 1) / 2 : (viewMode === "compare" && im && im.versions && im.versions.length ? comparePaneW : width)
    // a pane's height: half the canvas in Compare's 2 x 2 grid (the pan limits used the whole height, so the
    // top and bottom quarter-pane of every version could never be brought into view)
    readonly property real paneH: viewMode === "compare" && im && im.versions && im.versions.length ? comparePaneH : height
    readonly property real fitZoom: Math.min((paneW - 2 * Ae.sp16) / Math.max(1, vw), (paneH - 2 * Ae.sp16) / Math.max(1, vh)) * dpr
    readonly property real shownZoom: zoom > 0 ? zoom : fitZoom
    readonly property rect viewRect: {
        var s = shownZoom / dpr
        var w = Math.min(1, paneW / Math.max(1, vw * s)), h = Math.min(1, paneH / Math.max(1, vh * s))
        return Qt.rect(Math.max(0, Math.min(1 - w, cx - w / 2)), Math.max(0, Math.min(1 - h, cy - h / 2)), w, h)
    }
    readonly property string zoomWords: zoom > 0 ? Math.round(zoom * 100) + " %" : "Fit"
    readonly property var zoomSteps: [0.125, 0.25, 0.5, 1, 2, 4, 8]
    signal announce(string text)
    // the engine's mask of the viewed image's protected areas, asked for when the tint is on
    readonly property url maskUrl: im && session && session.masks[im.id] ? session.masks[im.id].url : ""
    onProtectTintChanged: askMask()
    onImChanged: askMask()
    function askMask() { if (protectTint && im && session) session.previewMask(im.id) }
    readonly property string imageId: im ? im.id : ""
    // another image is viewed: Fit, centred. Only then (the reset ran on a change of the run, keyed on the image its last
    // run change had, so starting an image reached from a Ready one threw a zoomed view back to Fit)
    onImageIdChanged: { regionFailed = false; zoom = 0; cx = 0.5; cy = 0.5; wheelRest = 0 }

    function setZoom(z, ax, ay) {
        var nz = Math.max(0, Math.min(8, z))
        if (nz > 0 && Math.abs(nz - fitZoom) < 0.001) nz = 0
        zoom = nz
        clampCentre()
        announce("Zoom " + zoomWords)
    }
    function zoomIn() {
        var cur = shownZoom
        for (var i = 0; i < zoomSteps.length; ++i) if (zoomSteps[i] > cur * 1.01) { setZoom(zoomSteps[i]); return }
    }
    function zoomOut() {
        var cur = shownZoom
        for (var i = zoomSteps.length - 1; i >= 0; --i) if (zoomSteps[i] < cur * 0.99) { setZoom(zoomSteps[i] <= fitZoom ? 0 : zoomSteps[i]); return }
        setZoom(0)
    }
    // The wheel: one zoom step per notch, 120 eighths of a degree, added up over the events, so a precision touchpad
    // or a free-spinning wheel (many small events per notch) steps as a notch does, never from Fit to 800 % in one light
    // gesture; a turn the other way starts afresh. Each step keeps the picture's point under the pointer under it.
    property real wheelRest: 0
    function wheelZoom(delta, mx, my) {
        if (!delta) return
        if (wheelRest !== 0 && (delta > 0) !== (wheelRest > 0)) wheelRest = 0
        wheelRest += delta
        while (Math.abs(wheelRest) >= 120) {
            var dir = wheelRest > 0 ? 1 : -1
            wheelRest -= dir * 120
            zoomStepAt(dir, mx, my)
        }
    }
    // the top-left of the pane a point of the canvas is in (Side by side's right pane, Compare's panes)
    function paneOrigin(mx, my) {
        if (viewMode === "compare" && im && im.versions && im.versions.length) { var r = paneRect(paneAt(mx, my)); return Qt.point(r.x, r.y) }
        if (viewMode === "side" && hasResult && mx > paneW) return Qt.point(paneW + 1, 0)
        return Qt.point(0, 0)
    }
    function zoomStepAt(dir, mx, my) {
        var o = paneOrigin(mx, my), px = mx - o.x, py = my - o.y
        var s0 = shownZoom / dpr, w0 = vw * s0, h0 = vh * s0
        // the picture's point under the pointer, as PictureView places the picture (centred while it is smaller than the pane)
        var u = w0 <= paneW ? (px - (paneW - w0) / 2) / w0 : cx + (px - paneW / 2) / w0
        var v = h0 <= paneH ? (py - (paneH - h0) / 2) / h0 : cy + (py - paneH / 2) / h0
        if (dir > 0) zoomIn(); else zoomOut()
        var s1 = shownZoom / dpr
        if (Math.abs(s1 - s0) < 1e-9) return
        cx = u + (paneW / 2 - px) / (vw * s1)
        cy = v + (paneH / 2 - py) / (vh * s1)
        clampCentre()
    }
    function fit() { setZoom(0); cx = 0.5; cy = 0.5 }
    function actual() { setZoom(1) }
    function pan(dx, dy) { cx += dx; cy += dy; clampCentre() }
    function clampCentre() {
        var r = viewRect
        cx = Math.max(r.width / 2, Math.min(1 - r.width / 2, cx))
        cy = Math.max(r.height / 2, Math.min(1 - r.height / 2, cy))
    }
    function setView(rect) { cx = rect.x + rect.width / 2; cy = rect.y + rect.height / 2; clampCentre() }
    function chooseView(mode) {
        if (mode !== "single" && !hasResult) return
        // Compare opens at 100 % on the region last viewed, with the panes synced
        if (mode === "compare" && viewMode !== "compare") { zoom = 1; clampCentre() }
        // Compare opens on the chosen version's pane, or the latest's, and the record follows the active pane
        if (mode === "compare" && viewMode !== "compare") activePane = chosenPane()
        if (mode === "compare") activePane = Math.min(activePane, paneCount - 1)
        viewMode = mode
        announce(({ single: "Single", split: "Split", side: "Side by side", compare: "Compare versions" })[mode] || mode)
    }

    activeFocusOnTab: true
    Accessible.role: Accessible.Graphic
    Accessible.name: im ? im.name + ", " + (showBefore ? "before" : (hasLive ? "preview, not final" : resultName + " result")) + ", " + zoomWords
                          + (zoom > 0 ? ", " + (cx < 0.34 ? "left" : (cx > 0.66 ? "right" : "centre")) : "") : "No image"
    Keys.onPressed: (e) => {
        var step = (e.modifiers & Qt.ShiftModifier) ? 1 : 0.125
        var r = viewRect
        if (e.key === Qt.Key_Left) { pan(-r.width * step, 0); e.accepted = true }
        else if (e.key === Qt.Key_Right) { pan(r.width * step, 0); e.accepted = true }
        else if (e.key === Qt.Key_Up) { pan(0, -r.height * step); e.accepted = true }
        else if (e.key === Qt.Key_Down) { pan(0, r.height * step); e.accepted = true }
        else if (e.key === Qt.Key_Home) { cx = 0; cy = 0; clampCentre(); e.accepted = true }
        else if (e.key === Qt.Key_End) { cx = 1; cy = 1; clampCentre(); e.accepted = true }
        else if (e.key === Qt.Key_Space && !e.isAutoRepeat) { spaceBefore = true; e.accepted = true }
        else if (cv.singleKeys && (e.modifiers & ~(Qt.KeypadModifier | Qt.ShiftModifier)) === 0) {
            if (e.text === "+" || e.key === Qt.Key_Plus || e.key === Qt.Key_Equal) { zoomIn(); e.accepted = true }
            else if (e.text === "-" || e.key === Qt.Key_Minus) { zoomOut(); e.accepted = true }
            else if (e.key === Qt.Key_0) { fit(); e.accepted = true }
            else if (e.key === Qt.Key_1) { actual(); e.accepted = true }
            else if (e.key === Qt.Key_B) { beforeOn = !beforeOn; e.accepted = true }
            else if (e.key === Qt.Key_S) { chooseView("split"); e.accepted = true }
            else if (e.key === Qt.Key_Y) { chooseView("side"); e.accepted = true }
        }
    }
    Keys.onReleased: (e) => { if (e.key === Qt.Key_Space && !e.isAutoRepeat) { spaceBefore = false; e.accepted = true } }
    // a hold whose release went elsewhere (the focus moved, the window was left) ends with it, and the Before button and
    // View > Before end a hold first (Before stuck, and neither could clear it)
    onActiveFocusChanged: if (!activeFocus && !Ae.pictureHeld) spaceBefore = false
    function toggleBefore() { if (spaceBefore) { spaceBefore = false; Ae.pictureHeld = false } else beforeOn = !beforeOn }
    Connections {
        target: cv.Window.window
        function onActiveChanged() { if (cv.Window.window && !cv.Window.window.active) { cv.spaceBefore = false; Ae.pictureHeld = false } }
    }
    Component.onCompleted: Ae.pictureSpace = function (down) { if (cv.visible && cv.im) cv.spaceBefore = down; else cv.spaceBefore = false }
    onVisibleChanged: if (!visible) { Ae.pointerOnPicture = false; spaceBefore = false }

    Rectangle { anchors.fill: parent; color: Ae.canvas }
    // Single, or Split (one pane, Before left of the seam)
    PictureView {
        id: main
        visible: cv.im !== null && (cv.viewMode === "single" || cv.viewMode === "split" || !cv.hasResult) && !(cv.viewMode === "compare" && cv.versionsShown.length > 0)
        width: cv.width
        height: cv.height
        vw: cv.vw; vh: cv.vh; zoom: cv.zoom; cx: cv.cx; cy: cv.cy
        readonly property bool showsResult: cv.viewMode === "split" && cv.hasResult || !cv.showBefore
        // Before and the result share this pane: the full detail asked for one is the other's wrong picture, so a switch
        // asks again (regionSource reads showsResult only when it is called, so its binding does not change with it)
        onShowsResultChanged: retryDetail()
        source: cv.viewMode === "split" && cv.hasResult ? cv.afterUrl : (cv.showBefore ? cv.beforeUrl : cv.afterUrl)
        clipLeft: cv.viewMode === "split" && cv.hasResult ? cv.seam : 0
        chipText: chipError ? cv.fallbackWords(width) : (cv.viewMode === "split" && cv.hasResult ? cv.afterName : (cv.showBefore ? "Before" : cv.afterName))
        chipLeft: !(cv.viewMode === "split" && cv.hasResult)
        chipBusy: !cv.showBefore && cv.hasLive && !chipError
        chipError: showsResult && cv.regionFailed
        region: cv.liveRegion
        tint: cv.protectTint
        tintSource: cv.maskUrl
        tintOpacity: cv.tintOpacity
        showFocus: cv.activeFocus && Ae.keyboardMode && !(cv.viewMode === "split" && cv.hasResult)
        // full detail of what this pane shows (a live preview has none to ask for)
        regionSource: cv.hasLive && showsResult ? null : function (x, y, w, h) { return cv.regionUrl(showsResult ? "result" : "before", cv.lastVersion, x, y, w, h) }
        sizedSource: cv.hasLive && showsResult ? null : function (w, h) { return cv.sizedUrl(showsResult ? "result" : "before", cv.lastVersion, w, h) }
        askScale: cv.askScaleOf(showsResult ? "result" : "before", cv.lastVersion)
        onDetailFailed: if (showsResult) cv.regionFailed = true
        onDetailLoaded: if (showsResult) cv.regionFailed = false
        onRetry: { cv.regionFailed = false; retryDetail() }
    }
    PictureView {
        visible: cv.im !== null && cv.viewMode === "split" && cv.hasResult
        width: cv.width
        height: cv.height
        vw: cv.vw; vh: cv.vh; zoom: cv.zoom; cx: cv.cx; cy: cv.cy
        source: cv.beforeUrl
        clipRight: cv.seam
        chipText: "Before"
        showFocus: cv.activeFocus && Ae.keyboardMode
        regionSource: function (x, y, w, h) { return cv.regionUrl("before", null, x, y, w, h) }
        sizedSource: function (w, h) { return cv.sizedUrl("before", null, w, h) }
        askScale: cv.askScaleOf("before", null)
    }
    AeSeam {
        id: seamItem
        objectName: "splitSeam"
        visible: cv.im !== null && cv.viewMode === "split" && cv.hasResult
        x: Math.round(cv.seam * cv.width) - width / 2
        width: Ae.sp16            // the seam's grab area, wider than its 1 px line
        height: cv.height
        position: cv.seam
        onMoved: (p) => cv.seam = p
        // the seam hides when Split ends: it gives up the focus, and the picture takes it if the seam held it, so the
        // arrows pan again (v4's hidden seam kept the focus inside the canvas's scope and took Left and Right, while Up,
        // Down, Home and End reached the picture)
        onVisibleChanged: if (!visible) { var had = activeFocus; focus = false; if (had) cv.forceActiveFocus(Qt.OtherFocusReason) }
        Connections {
            target: seamItem.hoverArea
            function onPositionChanged(mouse) {
                if (seamItem.hoverArea.pressed) cv.seam = Math.max(0, Math.min(1, (seamItem.x + mouse.x) / Math.max(1, cv.width)))
            }
        }
    }
    // Compare: a judging view. Before and the image's latest three
    // versions, up to four panes that fill the canvas (columns for two or three, a 2 x 2 grid for four), opened at 100 %
    // on the region last viewed, zoom and position synced. The table is hidden while it is open, the active
    // pane carries the 2 px accent outline, and each version's chip offers Choose; the chosen version says so
    // on its chip and its table row, and Save copies takes it. The status row's Compare button shows it is on and
    // leaves it.
    readonly property var versionsShown: im && im.versions ? im.versions.slice(-3) : []
    readonly property int paneCount: versionsShown.length + 1
    readonly property bool grid: paneCount === 4
    readonly property real comparePaneW: grid ? (width - 1) / 2 : (width - (paneCount - 1)) / Math.max(1, paneCount)
    readonly property real comparePaneH: grid ? (height - 1) / 2 : height
    property int activePane: 0
    readonly property string chosenKey: im && session && session.chosenVersions ? (session.chosenVersions[im.id] || "") : ""
    function versionKey(v) { return v ? v.jobId + "/" + v.itemId : "" }
    function chosenPane() {
        for (var i = 0; i < versionsShown.length; ++i) if (versionKey(versionsShown[i]) === chosenKey) return i + 1
        return versionsShown.length
    }
    function paneRect(i) {
        if (grid) return Qt.rect((i % 2) * (comparePaneW + 1), Math.floor(i / 2) * (comparePaneH + 1), comparePaneW, comparePaneH)
        return Qt.rect(i * (comparePaneW + 1), 0, comparePaneW, comparePaneH)
    }
    function paneAt(x, y) {
        for (var i = 0; i < paneCount; ++i) { var r = paneRect(i); if (x >= r.x && x < r.x + r.width && y >= r.y && y < r.y + r.height) return i }
        return 0
    }
    function paneItem(i) { return comparePanes.itemAt(i) }
    Item {
        id: compareView
        visible: cv.im !== null && cv.viewMode === "compare" && cv.versionsShown.length > 0
        anchors.fill: parent
        Repeater {
            id: comparePanes
            model: cv.versionsShown.length > 0 ? cv.paneCount : 0
            PictureView {
                required property int index
                readonly property var v: index > 0 ? cv.versionsShown[index - 1] : null
                readonly property rect r: cv.paneRect(index)
                readonly property bool isChosen: !!v && cv.versionKey(v) === cv.chosenKey
                x: r.x; y: r.y; width: r.width; height: r.height
                vw: cv.vw; vh: cv.vh; zoom: cv.zoom; cx: cv.cx; cy: cv.cy
                source: v ? (cv.session ? cv.session.service.mediaUrl("/api/media/" + cv.im.id + "/proxy?kind=result&job=" + v.jobId + "&item=" + v.itemId) : "") : cv.beforeUrl
                property bool failed: false
                chipText: failed ? cv.fallbackWords(width) : (v ? L.modeLabel(v.mode) + " " + L.scaleWord(v.scale) + ", " + v.look + (isChosen ? ", chosen" : "") : "Before")
                chipChosen: isChosen
                chipError: failed
                chipAction: v && !isChosen ? "Choose" : ""
                onChipActed: if (v && cv.session) cv.session.chooseVersion(cv.im.id, cv.versionKey(v))
                regionSource: function (x, y, w, h) { return cv.regionUrl(v ? "result" : "before", v, x, y, w, h) }
                sizedSource: function (w, h) { return cv.sizedUrl(v ? "result" : "before", v, w, h) }
                askScale: cv.askScaleOf(v ? "result" : "before", v)
                onDetailFailed: failed = true
                onDetailLoaded: failed = false
                onRetry: { failed = false; retryDetail() }
                // a pane's chip reached by Tab makes it the active pane, as a click does
                onChipFocused: cv.activePane = index
                // the active pane: the 2 px accent outline inside its edge
                Rectangle {
                    visible: cv.activePane === index
                    anchors.fill: parent
                    color: "transparent"
                    border.width: Ae.devPx("bar", cv.dpr) / cv.dpr
                    border.color: Ae.accent
                }
            }
        }
    }
    // Side by side: Before on the left, the result on the right, synced
    Row {
        visible: cv.im !== null && cv.viewMode === "side" && cv.hasResult
        spacing: 1
        PictureView {
            width: cv.paneW; height: cv.height
            vw: cv.vw; vh: cv.vh; zoom: cv.zoom; cx: cv.cx; cy: cv.cy
            source: cv.beforeUrl
            chipText: "Before"
            showFocus: cv.activeFocus && Ae.keyboardMode
            regionSource: function (x, y, w, h) { return cv.regionUrl("before", null, x, y, w, h) }
            sizedSource: function (w, h) { return cv.sizedUrl("before", null, w, h) }
            askScale: cv.askScaleOf("before", null)
        }
        PictureView {
            width: cv.paneW; height: cv.height
            vw: cv.vw; vh: cv.vh; zoom: cv.zoom; cx: cv.cx; cy: cv.cy
            source: cv.afterUrl
            chipText: chipError ? cv.fallbackWords(width) : cv.afterName
            chipBusy: cv.hasLive && !chipError
            chipError: cv.regionFailed
            region: cv.liveRegion
            regionSource: cv.hasLive ? null : function (x, y, w, h) { return cv.regionUrl("result", cv.lastVersion, x, y, w, h) }
            sizedSource: cv.hasLive ? null : function (w, h) { return cv.sizedUrl("result", cv.lastVersion, w, h) }
            askScale: cv.askScaleOf("result", cv.lastVersion)
            onDetailFailed: cv.regionFailed = true
            onDetailLoaded: cv.regionFailed = false
            onRetry: { cv.regionFailed = false; retryDetail() }
        }
    }
    MouseArea {
        anchors.fill: parent
        z: -1
        enabled: cv.im !== null
        acceptedButtons: Qt.LeftButton
        hoverEnabled: true
        onContainsMouseChanged: Ae.pointerOnPicture = containsMouse
        property point last
        cursorShape: cv.zoom > 0 ? (pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor) : Qt.ArrowCursor
        onPressed: (m) => { last = Qt.point(m.x, m.y); if (cv.viewMode === "compare") cv.activePane = cv.paneAt(m.x, m.y); cv.forceActiveFocus(Qt.MouseFocusReason); Ae.notePointer() }
        onPositionChanged: (m) => {
            if (!pressed || cv.zoom <= 0) return
            var s = cv.shownZoom / cv.dpr
            cv.pan(-(m.x - last.x) / (cv.vw * s), -(m.y - last.y) / (cv.vh * s))
            last = Qt.point(m.x, m.y)
        }
        onWheel: (w) => cv.wheelZoom(w.angleDelta.y !== 0 ? w.angleDelta.y : w.pixelDelta.y, w.x, w.y)
    }
}
