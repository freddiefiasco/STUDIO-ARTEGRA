import QtQuick
import QtQuick.Window
import "../ae"

// One pane of the picture . The picture sits on the canvas at
// Fit with 16 px of air, or at a zoom, at the shared view centre (every pane of the canvas moves together). Its name
// is on an opaque chip 8 px in from its bottom-left; nothing else is drawn on the picture, except the region being
// worked on while the Preview chip is hovered or focused (three 1 px lines) and, on request, the protect tint.
// The view lives in the result's pixel space (vw x vh): a pane that shows the source draws it scaled to that space, so
// Before and the result show the same region at the same size.
Item {
    id: pv
    property url source: ""
    property real vw: 1                      // the view space: the result's pixels (or the source's when there is none)
    property real vh: 1
    property real zoom: 0                    // 0 = Fit; else device px per view px (1 = 100 %)
    property real cx: 0.5                    // the view centre, 0..1 of the view space
    property real cy: 0.5
    property real clipLeft: 0                // Split: the part of the pane this picture covers, 0..1 of the pane width
    property real clipRight: 1
    property string chipText: ""
    property bool chipBusy: false            // the live preview: the chip is interactive and outlines the region
    property bool chipError: false           // full detail did not load: the chip says so with Try again
    property bool chipChosen: false
    property string chipAction: ""          // an act on the chip besides Try again (Compare's Choose)
    property bool chipLeft: true
    property rect region: Qt.rect(0, 0, 0, 0)
    property bool tint: false
    property url tintSource: ""
    property string emptyWords: ""
    property bool showFocus: false
    signal retry()
    signal chipActed()
    signal chipFocused()
    readonly property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property real fitScale: Math.min((width - 2 * Ae.sp16) / Math.max(1, vw), (height - 2 * Ae.sp16) / Math.max(1, vh))
    readonly property real drawScale: zoom > 0 ? zoom / dpr : fitScale
    readonly property real drawnW: vw * drawScale
    readonly property real drawnH: vh * drawScale
    readonly property real picX: drawnW <= width ? Math.round((width - drawnW) / 2) : Math.round(width / 2 - cx * drawnW)
    readonly property real picY: drawnH <= height ? Math.round((height - drawnH) / 2) : Math.round(height / 2 - cy * drawnH)
    readonly property bool hasPicture: source.toString() !== ""
    objectName: "picturePane"
    clip: true
    Accessible.role: Accessible.Graphic
    Accessible.name: chipText
    // what this pane draws, for the capture's pane check: the box of the picture inside the
    // pane's own part (Split's half), in window px, whether the picture loaded, and the chip's words
    function paneReport() {
        var l = Math.max(clipLeft * width, picX), r = Math.min(clipRight * width, picX + drawnW)
        var t = Math.max(0, picY), b = Math.min(height, picY + drawnH)
        var p = mapToItem(null, 0, 0)
        return { box: [Math.round(p.x + l), Math.round(p.y + t), Math.max(0, Math.round(r - l)), Math.max(0, Math.round(b - t))],
                 part: [clipLeft, clipRight], loaded: pic.status === Image.Ready, failed: pic.status === Image.Error,
                 chip: chipText, chipShown: chip.visible, hasPicture: hasPicture, picX: picX, picY: picY, zoom: zoom,
                 chipBox: chip.visible ? [Math.round(p.x + chip.x), Math.round(p.y + chip.y), Math.round(chip.width), Math.round(chip.height)] : null }
    }

    // the canvas under this pane's own part only: Split stacks Before over the result, each drawing its side of the seam,
    // so a pane never paints the canvas over the other's half (P1, v2's Before pane filled the whole canvas and the
    // result side showed the canvas tone)
    Rectangle { x: pv.clipLeft * pv.width; width: (pv.clipRight - pv.clipLeft) * pv.width; height: pv.height; color: Ae.canvas }
    Item {
        x: pv.clipLeft * pv.width
        width: (pv.clipRight - pv.clipLeft) * pv.width
        height: pv.height
        clip: true
        Image {
            id: pic
            objectName: "screenPicture"
            visible: pv.hasPicture
            x: pv.picX - parent.x
            y: pv.picY
            width: pv.drawnW
            height: pv.drawnH
            source: pv.source
            fillMode: Image.Stretch
            asynchronous: true
            smooth: true
            mipmap: pv.drawScale < 1
            cache: true
            // the live preview's next frame is loaded behind the one shown (each new frame blanked the pane
            // to the canvas tone until it was decoded, about once a second): only between frames of one live
            // feed, the same address with another seq, so another image or the final result never shows under an
            // old picture
            property string heldUrl: ""
            onSourceChanged: retainWhileLoading = pv.sameFeed(heldUrl, String(source))
            onStatusChanged: if (status === Image.Ready) heldUrl = String(source)
        }
        // full detail: when the picture is drawn larger than the display copy
        // holds pixels, the visible box is asked of the service at full size a moment after the view settles and drawn
        // over the copy; if it can't be loaded the chip says so, with Try again. The box is asked as the service serves
        // it (at 50 % on a 1440p or 4K screen a 2x result's box was wider than the service's 4096 px region
        // limit, every ask was refused and the result showed soft, under "Full detail did not load"): in regions
        // of at most 4096 px a side in the pane's own pixels (askScale), or under 100 % as the whole picture at its drawn
        // size (proxy?w=&h=, at most 8192 a side) when that holds fewer pixels than the box.
        Repeater {
            id: detailTiles
            model: pv.detailBoxes
            Image {
                required property var modelData
                objectName: "screenDetail"
                readonly property rect box: modelData.box          // in view px
                visible: status === Image.Ready && pv.detailWanted && box.width > 0
                x: pv.picX + box.x * pv.drawScale - parent.x
                y: pv.picY + box.y * pv.drawScale
                width: box.width * pv.drawScale
                height: box.height * pv.drawScale
                fillMode: Image.Stretch
                asynchronous: true
                smooth: true
                mipmap: modelData.sized === true ? false : pv.drawScale < 1
                cache: false
                source: modelData.url
                onStatusChanged: pv.tileStatus()
            }
        }
        MaskTint {
            visible: pv.tint && pv.tintSource.toString() !== ""
            x: pic.x; y: pic.y; width: pic.width; height: pic.height
            maskUrl: pv.tint ? pv.tintSource : ""
            edgeShown: pv.tintEdge
            tintOpacity: pv.tintOpacity
        }
    }
    // whether the copy on screen has fewer pixels than are drawn: then full detail is asked for
    readonly property real copyW: pic.status === Image.Ready ? pic.implicitWidth : 0
    readonly property bool detailWanted: regionSource !== null && zoom > 0 && hasPicture && copyW > 0 && drawnW > copyW * 1.05
    property var regionSource: null          // function (x, y, w, h) -> url of that box of the view at full size, or null
    property bool tintEdge: true
    property real tintOpacity: 0.35
    signal detailFailed()
    signal detailLoaded()
    // a box of the view at full size: regionSource(x, y, w, h) in view px; sizedSource(w, h) the whole picture at w x h
    // device px (null where there is none, a live preview); askScale: the pane's pixels per view px (a Before pane's
    // source, or a version of another size in Compare), so the 4096 px limit holds in what is asked
    property var sizedSource: null
    property real askScale: 1
    readonly property int regionMax: 4096                 // service/images.py region_png, service/plane_io.py VIEW_MAX_SIDE
    readonly property int sizedMax: 8192                  // service/images.py SIZED_MAX_SIDE
    property var detailBoxes: []                          // [{ box, url, sized }] being shown or asked
    function sameFeed(a, b) {
        var strip = function (u) { return String(u).replace(/([?&])seq=\d+/, "$1") }
        return a !== "" && b !== "" && a !== b && /[?&]seq=\d+/.test(b) && strip(a) === strip(b)
    }
    function boxesFor(b) {
        var out = []
        var dw = Math.round(vw * zoom), dh = Math.round(vh * zoom)
        if (zoom < 1 && sizedSource && Math.max(dw, dh) <= sizedMax && dw * dh <= b.width * b.height) {
            var u = sizedSource(dw, dh)
            if (u) return [{ box: Qt.rect(0, 0, vw, vh), url: u, sized: true }]
        }
        var side = Math.max(1, Math.floor((regionMax - 1) / Math.max(askScale, 1e-6)))
        for (var y = b.y; y < b.y + b.height; y += side)
            for (var x = b.x; x < b.x + b.width; x += side) {
                var w = Math.min(side, b.x + b.width - x), h = Math.min(side, b.y + b.height - y)
                out.push({ box: Qt.rect(x, y, w, h), url: regionSource(x, y, w, h), sized: false })
            }
        return out
    }
    function askDetail() {
        if (!detailWanted) { detailBoxes = []; return }
        var x0 = Math.max(0, -picX / drawScale), y0 = Math.max(0, -picY / drawScale)
        var x1 = Math.min(vw, (width - picX) / drawScale), y1 = Math.min(vh, (height - picY) / drawScale)
        var b = Qt.rect(Math.floor(x0), Math.floor(y0), Math.ceil(x1 - Math.floor(x0)), Math.ceil(y1 - Math.floor(y0)))
        if (b.width <= 0 || b.height <= 0) return
        // the same asks as those shown (a pan under 100 % keeps the whole picture's sized copy) are not made again
        var nb = boxesFor(b)
        if (sameBoxes(nb, detailBoxes)) return
        detailBoxes = nb
    }
    function sameBoxes(a, b) {
        if (!a || !b || a.length !== b.length) return false
        for (var i = 0; i < a.length; ++i)
            if (String(a[i].url) !== String(b[i].url) || a[i].box.x !== b[i].box.x || a[i].box.y !== b[i].box.y
                    || a[i].box.width !== b[i].box.width || a[i].box.height !== b[i].box.height) return false
        return true
    }
    // the tiles' state as one: failed when any is refused, loaded once all are drawn
    function tileStatus() {
        var n = detailTiles.count, ready = 0
        for (var i = 0; i < n; ++i) {
            var t = detailTiles.itemAt(i)
            if (!t) continue
            if (t.status === Image.Error && t.source.toString() !== "") { detailFailed(); return }
            if (t.status === Image.Ready) ++ready
        }
        if (n > 0 && ready === n) detailLoaded()
    }
    Timer { id: detailTimer; interval: 250; onTriggered: pv.askDetail() }
    onZoomChanged: detailTimer.restart()
    onCxChanged: detailTimer.restart()
    onCyChanged: detailTimer.restart()
    onWidthChanged: detailTimer.restart()
    onHeightChanged: detailTimer.restart()
    onDetailWantedChanged: detailTimer.restart()
    onAskScaleChanged: detailTimer.restart()
    // what the pane shows changed (Before and the result, another version): the old box's full detail is another
    // picture's, so it goes at once and the new box is asked for (the live walk found the result's detail left over
    // Before when the source's copy was already loaded, so detailWanted never changed)
    onRegionSourceChanged: { detailBoxes = []; detailTimer.restart() }
    function retryDetail() { detailBoxes = []; askDetail() }
    AeLines {
        visible: !pv.hasPicture && pv.emptyWords !== ""
        anchors.centerIn: parent
        room: parent.width - 2 * Ae.sp32
        width: Math.min(implicitWidth, room)
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        elide: Text.ElideNone
        words: Ae.nb(pv.emptyWords)
        color: Ae.ink("text2", Ae.canvas)
    }
    // the region being worked on, only while the Preview chip is hovered or focused: canvas, accent, canvas, 1 device px each
    Item {
        visible: pv.chipBusy && (chip.hovered || chip.kbFocus) && pv.region.width > 0
        x: Ae.snap(pv.picX + pv.region.x * pv.drawnW, pv.dpr)
        y: Ae.snap(pv.picY + pv.region.y * pv.drawnH, pv.dpr)
        width: Ae.snap(pv.region.width * pv.drawnW, pv.dpr)
        height: Ae.snap(pv.region.height * pv.drawnH, pv.dpr)
        readonly property real hair: 1 / pv.dpr
        Rectangle { anchors.fill: parent; anchors.margins: -parent.hair; color: "transparent"; border.width: parent.hair; border.color: Ae.canvas }
        Rectangle { anchors.fill: parent; color: "transparent"; border.width: parent.hair; border.color: Ae.ink("accent", Ae.canvas) }
        Rectangle { anchors.fill: parent; anchors.margins: parent.hair; color: "transparent"; border.width: parent.hair; border.color: Ae.canvas }
    }
    // a picture that does not load says so on its chip, with Try again: a pane is never left bare
    readonly property bool pictureFailed: hasPicture && pic.status === Image.Error
    // asked again by clearing it and binding it to the pane's source once more (assigning the address broke the
    // binding, so the pane kept that address for every image viewed after it, under the other image's name)
    function reloadPicture() { pic.source = ""; pic.source = Qt.binding(function () { return pv.source }) }
    AeChip {
        id: chip
        visible: pv.chipText !== "" || pv.pictureFailed
        // on the picture, 8 px in from its bottom-left (bottom-right for Split's right half), kept inside the pane
        readonly property real boxL: Math.max(pv.clipLeft * pv.width, pv.hasPicture ? pv.picX : 0)
        readonly property real boxR: Math.min(pv.clipRight * pv.width, pv.hasPicture ? pv.picX + pv.drawnW : pv.width)
        readonly property real boxB: Math.min(pv.height, pv.hasPicture ? pv.picY + pv.drawnH : pv.height)
        x: pv.chipLeft ? boxL + Ae.sp8 : boxR - width - Ae.sp8
        y: boxB - height - Ae.sp8
        maxWidth: Math.max(120, chip.boxR - chip.boxL - 2 * Ae.sp8)
        text: pv.pictureFailed ? (pv.width < 420 ? "Not loaded" : "This picture could not be loaded") : pv.chipText
        interactive: pv.chipBusy && !pv.pictureFailed
        chosen: pv.chipChosen
        error: pv.chipError || pv.pictureFailed
        actionText: pv.chipError || pv.pictureFailed ? "Try again" : pv.chipAction
        activeFocusOnTab: pv.chipBusy || pv.chipError || pv.pictureFailed || pv.chipAction !== "" || activeFocus
        onActionTriggered: { if (pv.pictureFailed) pv.reloadPicture(); else if (pv.chipError) pv.retry(); else pv.chipActed() }
        onActiveFocusChanged: if (activeFocus) pv.chipFocused()
    }
    AeFocusRing {
        shown: pv.showFocus
        inset: true
        targetRadius: 0
        anchors.margins: 1 / pv.dpr
        ground: Ae.canvas
        halo: true
    }
}
