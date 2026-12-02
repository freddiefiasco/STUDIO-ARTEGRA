import QtQuick
import QtQuick.Window
import "../ae"
import "logic.js" as L

// The window below the header (F1, F2): the canvas on the darkest neutral at the left, the
// permanent status row under it, the file table under that, and the 296 px panel at the right running to the foot.
// From the first image on, no zone edge moves because of state. The import page (no images yet) has no status row,
// table or commit. The table shows three rows by default, then scrolls; its top edge (the status row's top) drags to
// give it 2 to 60 % of the window; Ctrl+L or the table toggle collapses it; below 800 px of window height it starts
// collapsed. F11 hides the panels (the panel and the table) and keeps the frame.
Item {
    id: ws
    property var session: null
    property var app: null
    property bool tableShown: true
    property real tableShare: -1             // the person's height for the table, as a share of the window; -1 the default
    // the divider's keyboard path (Ctrl+Shift+Up and Down): a step of 5 % of the window, within the divider's 2 to 60 %
    function resizeTable(dir) {
        if (!tableShown) return
        var now = tableH / (height + 80)
        tableShare = Math.max(0.02, Math.min(0.6, now + dir * 0.05))
    }
    property bool panelsHidden: false
    readonly property alias canvas: canvasView
    readonly property alias panel: panelItem
    readonly property alias statusRow: status
    readonly property alias fileTable: tableItem
    readonly property alias importView: importItem
    // A region that hides (F11 hides the panel and the table, Ctrl+L and Compare the table, the import page the rest)
    // gives the keyboard focus to the picture, or to the import page, so no key reaches a control that is not drawn
    // (after F11 the arrows meant to pan moved a hidden slider on every checked image)
    function releaseFocus(region) {
        var w = ws.Window.window, f = w ? w.activeFocusItem : null
        for (var p = f; p; p = p.parent) if (p === region) {
            if (canvasView.visible) canvasView.forceActiveFocus(Qt.OtherFocusReason)
            else if (ws.app && ws.app.focusFirstIn) ws.app.focusFirstIn(importItem)
            return
        }
    }
    readonly property bool importPage: !session || !session.hasImages
    readonly property int rowCount: tableItem.entries.length
    readonly property real tableH: {
        // Compare hides the table while it is open (GS 2.3)
        if (!tableShown || panelsHidden || importPage || canvasView.viewMode === "compare") return 0
        var def = Ae.hRow + Math.min(3, Math.max(1, rowCount)) * Ae.hRow
        if (tableItem.table.list) def = Ae.hRow + Math.min(3, Math.max(1, rowCount)) * Ae.hListRow
        if (tableShare > 0) return Math.max(Ae.hRow + Ae.hRow, Math.min(0.6 * (height + 80), tableShare * (height + 80)))
        return def
    }
    readonly property real leftW: panelsHidden ? width : width - Ae.wPanel

    ImportPage {
        id: importItem
        visible: ws.importPage
        anchors.fill: parent
        session: ws.session
        app: ws.app
        recent: ws.app ? ws.app.recentFolders : []
        engineLine: ws.app ? ws.app.importEngineLine() : ""
        dragCount: ws.app ? ws.app.dragCount : 0
    }
    Item {
        id: body
        visible: !ws.importPage
        anchors.fill: parent
        onVisibleChanged: if (!visible) ws.releaseFocus(body)
        CanvasView {
            id: canvasView
            objectName: "canvas"
            width: ws.leftW
            height: ws.height - Ae.hBand - ws.tableH
            session: ws.session
            app: ws.app
            singleKeys: ws.app ? ws.app.singleKeys : true
            onAnnounce: (t) => { if (ws.app) ws.app.announce(t) }
        }
        AeStatusRow {
            id: status
            objectName: "statusRow"
            y: canvasView.height
            width: ws.leftW
            readonly property var st: ws.app ? ws.app.statusState() : ({ middle: "none" })
            count: ws.app ? ws.app.countWords() : ""
            tableShown: ws.tableShown && !ws.panelsHidden
            viewMode: canvasView.viewMode
            beforeOn: canvasView.beforeOn || canvasView.spaceBefore
            protectOn: canvasView.protectTint
            hasResult: canvasView.hasResult
            hasVersions: !!canvasView.lastVersion
            hasImage: !!(ws.session && ws.session.viewed)
            zoom: canvasView.shownZoom
            fit: canvasView.zoom === 0
            middle: st.middle || "none"
            kind: st.kind || ""
            words: st.words || ""
            shortWords: st.shortWords || ""
            progress: st.progress || 0
            passBoundary: st.passBoundary !== undefined ? st.passBoundary : -1
            actions: st.actions || []
            onStopImage: if (ws.session && ws.session.viewed) ws.session.stopImage(ws.session.viewed.id)
            onAction: (i) => ws.app.statusAction(i)
            onMoreRequested: ws.app.openStatusMore(status)
            onViewMenuRequested: ws.app.openViewMenu(status)
            onZoomMenuRequested: ws.app.openZoomMenu(status)
            onTableToggled: ws.app.toggleTable()
            onAddImages: ws.app.addImages(status)
            onAddMenuRequested: ws.app.openAddMenu(status)
            onBeforeToggled: canvasView.toggleBefore()
            onViewChosen: (m) => canvasView.chooseView(m)
            onProtectToggled: canvasView.protectTint = !canvasView.protectTint
            onZoomIn: canvasView.zoomIn()
            onZoomOut: canvasView.zoomOut()
            Rectangle { width: parent.width; height: 1; color: Ae.line }
            // the table's divider: drag the status row's top edge (2 to 60 % of the window), or use Ctrl+L
            MouseArea {
                width: parent.width
                height: Ae.sp4            // the divider's grab band over the status row's top edge
                y: -2
                cursorShape: Qt.SizeVerCursor
                enabled: ws.tableShown
                property real startY: 0
                property real startH: 0
                onPressed: (m) => { startY = mapToItem(ws, m.x, m.y).y; startH = ws.tableH }
                onPositionChanged: (m) => {
                    if (!pressed) return
                    var y = mapToItem(ws, m.x, m.y).y
                    ws.tableShare = Math.max(0.02, Math.min(0.6, (startH - (y - startY)) / (ws.height + 80)))
                }
            }
        }
        FileTable {
            id: tableItem
            objectName: "fileTable"
            y: canvasView.height + Ae.hBand
            width: ws.leftW
            height: ws.tableH
            visible: height > 0
            onVisibleChanged: if (!visible) ws.releaseFocus(tableItem)
            session: ws.session
            app: ws.app
        }
        Panel {
            id: panelItem
            objectName: "panel"
            visible: !ws.panelsHidden
            onVisibleChanged: if (!visible) ws.releaseFocus(panelItem)
            x: ws.width - Ae.wPanel
            height: ws.height
            session: ws.session
            app: ws.app
            canvas: canvasView
            matchEarlier: ws.app ? ws.app.matchEarlier : false
        }
    }
}
