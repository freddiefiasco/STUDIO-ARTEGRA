import QtQuick
import "../ae"

// The protect tint on the picture: the engine's own mask of the protected areas (/api/mask-preview),
// drawn in the protect tint, only while the Protect workspace is open or Protected areas is on. The mask is a grey
// picture (white = protected); this colours it once per mask on a Canvas, as v5 did.
// the tint's opacity is the person's (the Protect workspace's slider, 40 % by
// default, read at Fit on foliage, concrete, glass and sky), and every area is ringed by an edge in the tint at near
// full strength, as thick in mask pixels as one screen pixel is at the size it is drawn, so the edge stays about one
// screen pixel at Fit instead of a mask pixel scaled away.
Item {
    id: tint
    objectName: "maskTint"                   // the walks find it to read whether the engine's mask was painted
    property url maskUrl: ""
    property real tintOpacity: 0.40
    property bool edgeShown: true
    property int edgeAlpha: 235
    property string drawnKey: ""
    // mask pixels per screen pixel at the drawn size, rounded: the edge's thickness in mask pixels
    readonly property int edgePx: Math.max(1, Math.min(6, Math.round(probe.implicitWidth / Math.max(1, width))))
    readonly property string key: maskUrl.toString() + ":" + tintOpacity.toFixed(2) + ":" + (edgeShown ? edgePx : 0)
    onKeyChanged: repaint.restart()
    Timer { id: repaint; interval: 80; onTriggered: if (canvas.isImageLoaded(tint.maskUrl)) canvas.requestPaint() }
    Image {
        id: probe
        visible: false
        asynchronous: true
        source: tint.maskUrl
        onStatusChanged: if (status === Image.Ready) { canvas.loadImage(tint.maskUrl); waiter.tries = 0; waiter.start() }
    }
    Timer {
        id: waiter
        property int tries: 0
        interval: 60
        repeat: true
        onTriggered: { tries++; if (canvas.isImageLoaded(tint.maskUrl)) { stop(); canvas.requestPaint() } else if (tries > 100) stop() }
    }
    Canvas {
        id: canvas
        width: Math.max(1, probe.implicitWidth)
        height: Math.max(1, probe.implicitHeight)
        visible: tint.maskUrl.toString() !== "" && tint.drawnKey === tint.key
        transform: Scale { xScale: tint.width / Math.max(1, canvas.width); yScale: tint.height / Math.max(1, canvas.height) }
        onImageLoaded: requestPaint()
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var url = tint.maskUrl.toString()
            if (url === "" || !isImageLoaded(url)) return
            var img = ctx.createImageData(url)
            var d = img.data, w = img.width, h = img.height
            if (w < 2 || h < 2) return
            var c = Ae.protectTint
            var r = Math.round(c.r * 255), g = Math.round(c.g * 255), b = Math.round(c.b * 255)
            var n = w * h, lum = new Uint8Array(n)
            for (var p = 0; p < n; ++p) lum[p] = d[p * 4]
            var k = tint.edgeShown ? tint.edgePx : 0
            for (var q = 0; q < n; ++q) {
                var v = lum[q], x = q % w, edge = false
                if (k > 0 && v > 127) {
                    for (var s = 1; s <= k && !edge; ++s)
                        edge = (x - s < 0 || lum[q - s] <= 127) || (x + s >= w || lum[q + s] <= 127)
                               || (q - s * w < 0 || lum[q - s * w] <= 127) || (q + s * w >= n || lum[q + s * w] <= 127)
                }
                var i = q * 4
                d[i] = r; d[i + 1] = g; d[i + 2] = b
                d[i + 3] = edge ? tint.edgeAlpha : Math.round(v * tint.tintOpacity)
            }
            ctx.drawImage(img, 0, 0, width, height)
            tint.drawnKey = tint.key
        }
    }
}
