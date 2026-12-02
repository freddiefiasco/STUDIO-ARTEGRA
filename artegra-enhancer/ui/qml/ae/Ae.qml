pragma Singleton
import QtQuick

// Artegra Enhancer v6 design tokens: the v6 design system (UX direction, section 3).
// Every surface is R = G = B and opaque. Names describe roles, so the contrast theme is a remap of the same names.
QtObject {
    id: ae

    // ---------------------------------------------------------------- colour (trackRaised as designed)
    readonly property var designed: ({
        canvas: "#161616", panel: "#202020", band: "#2A2A2A", bandHover: "#363636", bandPressed: "#404040", raised: "#383838",
        raisedHover: "#404040", raisedPressed: "#484848", dangerPressed: "#242424",
        float: "#262626", floatHover: "#303030", floatEdge: "#3C3C3C", line: "#343434",
        trackRest: "#767676", trackRaised: "#868686",
        text1: "#EDEDED", text2: "#B3B3B3", text3: "#949494", text4: "#6A6A6A", text4Raised: "#808080",
        accent: "#F2F2F2", accentHover: "#FFFFFF", accentPressed: "#D9D9D9", onAccent: "#161616",
        controlEdge: "#7A7A7A", chosenEdge: "#6E6E6E",
        danger: "#F08C72", protectTint: "#E0694E",
        scrim: "#99000000", checkA: "#3A3A3A", checkB: "#474747"
    })

    // Windows contrast themes: the host injects the system palette, the roles remap, every cue becomes 2 px.
    // Keys: window, windowText, highlight, highlightText, buttonFace, buttonText, grayText.
    property var systemColours: null
    readonly property bool contrastTheme: systemColours !== null && systemColours !== undefined
    function sys(k) { return systemColours[k] }
    readonly property var mapped: contrastTheme ? ({
        canvas: sys("window"), panel: sys("window"), band: sys("buttonFace"), bandHover: sys("buttonFace"), bandPressed: sys("highlight"),
        raisedHover: sys("highlight"), raisedPressed: sys("highlight"), dangerPressed: sys("highlight"),
        raised: sys("highlight"), float: sys("window"), floatHover: sys("highlight"), floatEdge: sys("windowText"),
        line: sys("windowText"), trackRest: sys("grayText"), trackRaised: sys("highlightText"),
        text1: sys("windowText"), text2: sys("windowText"), text3: sys("windowText"), text4: sys("grayText"), text4Raised: sys("grayText"),
        accent: sys("highlight"), accentHover: sys("highlight"), accentPressed: sys("highlight"), onAccent: sys("highlightText"),
        controlEdge: sys("windowText"), chosenEdge: sys("highlightText"),
        danger: sys("windowText"), protectTint: sys("highlight"),
        scrim: "#99000000", checkA: sys("window"), checkB: sys("buttonFace")
    }) : designed

    readonly property color canvas: mapped.canvas
    readonly property color panel: mapped.panel
    readonly property color band: mapped.band
    readonly property color bandHover: mapped.bandHover
    readonly property color bandPressed: mapped.bandPressed
    readonly property color raised: mapped.raised
    readonly property color raisedHover: mapped.raisedHover
    readonly property color raisedPressed: mapped.raisedPressed
    readonly property color dangerPressed: mapped.dangerPressed
    readonly property color float: mapped.float
    readonly property color floatHover: mapped.floatHover
    readonly property color floatEdge: mapped.floatEdge
    readonly property color line: mapped.line
    readonly property color trackRest: mapped.trackRest
    readonly property color trackRaised: mapped.trackRaised
    readonly property color text1: mapped.text1
    readonly property color text2: mapped.text2
    readonly property color text3: mapped.text3
    readonly property color text4: mapped.text4
    readonly property color text4Raised: mapped.text4Raised
    readonly property color accent: mapped.accent
    readonly property color accentHover: mapped.accentHover
    readonly property color accentPressed: mapped.accentPressed
    readonly property color onAccent: mapped.onAccent
    readonly property color controlEdge: mapped.controlEdge
    readonly property color chosenEdge: mapped.chosenEdge
    readonly property color danger: mapped.danger
    readonly property color protectTint: mapped.protectTint
    readonly property color scrim: mapped.scrim
    readonly property color checkA: mapped.checkA
    readonly property color checkB: mapped.checkB

    // ---------------------------------------------------------------- ink on a ground: the one tone rule
    // Every word, glyph, mark, tick and control edge takes its tone from Ae.ink(tone, ground), where ground is the colour
    // of the body it actually sits on (a hovered, pressed, chosen or selected body, a float, the panel). Nothing else
    // picks a tone, so no pair can fall under its limit by accident, and the census of every board checks the result.
    //   designed scheme: text3, then text2, then text1, stepping up until the pair reaches 4.5:1 (so a helper on raised
    //     is text2 and on raisedPressed is text1; the design's never-draw pairs cannot occur); a control edge steps
    //     controlEdge, text3, text2 until 3:1; disabled words (text4) lift to text4Raised on raised bodies, where text4
    //     is 2.17:1 (exempt under WCAG 1.4.3, but hard to read); danger stays danger, because every body danger words sit
    //     on is chosen to keep 4.5:1 (dangerBody); accent marks on an accent body become onAccent.
    //   contrast theme: on a body that maps to the system highlight, everything (words, glyphs, ticks, the NE1 bar, an
    //     inset ring) is highlightText; elsewhere windowText; disabled is grayText.
    function sameColour(a, b) { return Qt.colorEqual(a, b) }
    function onHighlight(ground) { return contrastTheme && Qt.colorEqual(ground, sys("highlight")) }
    function ink(tone, ground) {
        var g = ground === undefined || ground === null ? panel : ground
        if (contrastTheme) {
            if (tone === "text4") return sys("grayText")
            if (Qt.colorEqual(g, sys("highlight"))) return sys("highlightText")
            if (tone === "accent") return sys("highlight")
            if (tone === "onAccent") return sys("highlightText")
            return sys("windowText")
        }
        if (tone === "text4") return ratio(text4, g) >= 2.5 ? text4 : text4Raised
        if (tone === "danger") return danger
        if (tone === "accent") return Qt.colorEqual(g, accent) || Qt.colorEqual(g, accentHover) || Qt.colorEqual(g, accentPressed) ? onAccent : accent
        if (tone === "onAccent") return onAccent
        if (tone === "edge") return ratio(controlEdge, g) >= 3 ? controlEdge : (ratio(text3, g) >= 3 ? text3 : text2)
        var ladder = [text3, text2, text1]
        var i = tone === "text3" ? 0 : (tone === "text2" ? 1 : 2)
        while (i < 2 && ratio(ladder[i], g) < 4.5) ++i
        return ladder[i]
    }
    // The ground a control rests on when it shows no body of its own.
    function groundOf(onFloat) { return onFloat ? float : panel }
    // Kept for older call sites: a helper or an edge on a filled body (raised) or on the panel.
    function helperOn(body) { return ink("text3", body ? raised : panel) }
    function edgeOn(body) { return ink("edge", body ? raised : panel) }
    // Bodies under danger words: danger needs 4.5:1, which the lighter steps break (raisedHover and bandPressed 4.30,
    // raisedPressed 3.79). So a danger button's press is the one press that goes darker, and it keeps an edge:
    // on a float to floatHover (5.47:1), docked to dangerPressed #242424 (6.43:1), 1.29:1 from its hover, so a click
    // shows. On a float its hover keeps the raised body and draws the edge. Named in D11.
    function dangerBody(onFloat, hovered, down) {
        if (contrastTheme) return down ? sys("highlight") : band
        if (down) return onFloat ? floatHover : dangerPressed
        return onFloat ? raised : (hovered ? bandHover : band)
    }
    // The ground a control sits on decides its secondary body: band on docked grounds, raised on floats.
    // Contrast themes, as Windows draws its own controls: a resting button is the button face with
    // button text and a 2 px button-text edge; hover keeps the face and draws a 2 px highlight outline (AeHoverEdge);
    // pressed, chosen and selected are the highlight fill. So chosen and hovered never look alike on any palette.
    // Every press is at least 1.1:1 from its hover (the buttons board measures it): docked, hover
    // bandHover #363636 and press bandPressed #404040 (1.17:1); on a float raisedHover and raisedPressed (1.13:1).
    // A toggle that is on (chosen) keeps raised, so on and pressed are two looks.
    function secondaryBody(onFloat) { return contrastTheme ? band : (onFloat ? raised : band) }
    function secondaryHover(onFloat) { return contrastTheme ? band : (onFloat ? raisedHover : bandHover) }
    function secondaryPressed(onFloat) { return onFloat ? raisedPressed : bandPressed }
    function secondaryChosen(onFloat) { return onFloat ? raisedPressed : raised }
    function quietHover(onFloat) { return contrastTheme ? groundOf(onFloat) : (onFloat ? floatHover : band) }
    // The press of a quiet control resting on a ground: one step past its hover (hoverOver), never equal to it.
    function pressOver(ground) {
        if (contrastTheme) return sys("highlight")
        if (Qt.colorEqual(ground, raised) || Qt.colorEqual(ground, float)) return raisedPressed
        return bandPressed
    }
    // One tone step above a ground: the hover body of a quiet control resting on that ground (a button on the cost
    // band lights to bandHover, not to band, which would not show). In a contrast theme hover keeps the ground and the
    // control draws the highlight outline instead.
    function hoverOver(ground) {
        if (contrastTheme) return ground
        if (Qt.colorEqual(ground, band)) return bandHover
        if (Qt.colorEqual(ground, raised)) return raisedHover
        if (Qt.colorEqual(ground, float)) return floatHover
        return band
    }
    // Words and glyphs on a button body: button text on the button face in a contrast theme, the tone rule elsewhere.
    function buttonInk(tone, ground) {
        if (contrastTheme && !onHighlight(ground) && tone !== "text4") return sys("buttonText") || sys("windowText")
        return ink(tone, ground)
    }
    // The 2 px edge a resting button draws in a contrast theme (Windows draws one). Transparent in the designed scheme.
    readonly property color buttonEdge: contrastTheme ? (sys("buttonText") || sys("windowText")) : "transparent"
    readonly property color hoverEdge: contrastTheme ? sys("highlight") : "transparent"
    // NE1 and a chosen cell's edge sit inside the body in a contrast theme, never on its outer edge, where the highlight
    // text can equal the window colour (Desert) and the bar would vanish: this is the inset, in logical px.
    function cueInset(dpr) { return contrastTheme ? devPx("bar", dpr) / (dpr > 0 ? dpr : 1) : 0 }

    // WCAG 2.2 relative luminance and ratio, used by the boards and tests.
    function luminance(c) {
        function ch(v) { return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4) }
        return 0.2126 * ch(c.r) + 0.7152 * ch(c.g) + 0.0722 * ch(c.b)
    }
    function ratio(a, b) {
        var la = luminance(a), lb = luminance(b)
        return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05)
    }

    // ---------------------------------------------------------------- type
    // Each bundled file is registered from its bytes by the host (host/fonts.py), which hands QML the family name and
    // style that file loaded under (context property aeFontFamilies). A role resolves by that name, never by asking for
    // "Instrument Sans" plus a weight (the cause: on Windows the Medium file can register its legacy family name).
    // The FontLoaders are only name resolvers for harnesses that start QML without the host.
    readonly property var hostFaces: (typeof aeFontFamilies !== "undefined" && aeFontFamilies) ? aeFontFamilies : null
    readonly property FontLoader regularFace: FontLoader { source: Qt.resolvedUrl("../creative/fonts/InstrumentSans-Regular.ttf") }
    readonly property FontLoader mediumFace: FontLoader { source: Qt.resolvedUrl("../creative/fonts/InstrumentSans-Medium.ttf") }
    readonly property FontLoader semiboldFace: FontLoader { source: Qt.resolvedUrl("../creative/fonts/InstrumentSans-SemiBold.ttf") }
    function weightKey(weight) { return weight >= 600 ? "600" : (weight >= 500 ? "500" : "400") }
    function familyFor(weight) {
        var k = weightKey(weight)
        if (hostFaces && hostFaces[k] && hostFaces[k].family) return hostFaces[k].family
        var loader = k === "600" ? semiboldFace : (k === "500" ? mediumFace : regularFace)
        if (loader.status === FontLoader.Ready && loader.name !== "") return loader.name
        return "Instrument Sans"
    }
    function styleFor(weight) {
        var k = weightKey(weight)
        if (hostFaces && hostFaces[k] && hostFaces[k].style) return hostFaces[k].style
        return k === "600" ? "SemiBold" : (k === "500" ? "Medium" : "Regular")
    }
    readonly property bool facesReady: hostFaces !== null || (regularFace.status === FontLoader.Ready
                                       && mediumFace.status === FontLoader.Ready && semiboldFace.status === FontLoader.Ready)

    readonly property var type: ({
        meta:       { size: 12, line: 16, weight: 400, track: 0.1 },
        body:       { size: 13, line: 18, weight: 400, track: 0.05 },
        bodyStrong: { size: 13, line: 18, weight: 500, track: 0.05 },
        title:      { size: 15, line: 20, weight: 600, track: 0 },
        heading:    { size: 18, line: 24, weight: 600, track: -0.1 }
    })
    readonly property var typeRoles: ["meta", "body", "bodyStrong", "title", "heading"]
    function roleOf(role) { return type[role] || type.body }
    function font(role, tabular) {
        var s = roleOf(role)
        return Qt.font({ family: familyFor(s.weight), styleName: styleFor(s.weight), pixelSize: s.size, weight: s.weight, letterSpacing: s.track,
                         hintingPreference: Font.PreferVerticalHinting, features: { "tnum": tabular ? 1 : 0 } })
    }
    function lineOf(role) { return roleOf(role).line }
    readonly property int renderType: Text.NativeRendering

    // ---------------------------------------------------------------- space and sizes
    readonly property int sp2: 2
    readonly property int sp4: 4
    readonly property int sp8: 8
    readonly property int sp12: 12
    readonly property int sp16: 16
    readonly property int sp24: 24
    readonly property int sp32: 32
    readonly property int hControl: 32
    readonly property int hBand: 48
    readonly property int hMenuBar: 32
    readonly property int hMenuItem: 32
    readonly property int hRow: 40
    // 64: the design's pitch. Every mode row's line is one line (AeModeRow's one-line forms), so a limit,
    // Turbo's job line or a disabled row's fix never moves the rows under it (G6)
    readonly property int hModeRow: 64
    readonly property int hSettingRow: 56
    readonly property int hSlider: 48
    readonly property int wPanel: 296
    readonly property int panelInset: 16
    readonly property int panelContent: 264
    readonly property int navH: 150
    readonly property int hMenuHeading: 28          // a menu's section heading row
    readonly property int thumb: 32
    readonly property int icon: 16
    readonly property int check: 16
    readonly property int splitCell: 24
    readonly property int sliderThumb: 14
    readonly property int sliderTrack: 4
    readonly property int sliderField: 48
    readonly property int hChip: 24
    readonly property int hKeycap: 20
    readonly property int hBar: 2
    readonly property int scrollTrack: 4
    readonly property int menuMinWidth: 200
    readonly property int tooltipMaxWidth: 280
    // The file table's columns (with one deviation): [key, width, heading]; -1 is the Image column, which takes
    // what is left. Time is 184 in the full set, so a clock past midnight keeps its day on its line ("around 12:59 am
    // tomorrow", 164 px at 13 px tabular; at 144 the cell dropped "tomorrow"); the compact set
    // keeps 144, where a clock that does not fit draws its day on a second line (AeTableRow.timeDay), so the 984 px
    // table's names keep their room; its Mode and Look gives 16 (the cell no longer draws the mark, "Redux, Extreme" is 95 px) to the names. The end column is 72 for two 32 px
    // targets. AeTableRow, AeTable's header and every board caption read these, so they cannot drift.
    readonly property var tableFull: [["check", 40, ""], ["image", -1, "Image"], ["input", 112, "Input"], ["scale", 52, "Scale"],
        ["output", 128, "Output"], ["mode", 92, "Mode"], ["look", 76, "Look"], ["status", 196, "Status"], ["time", 184, "Time"], ["end", 72, ""]]
    readonly property var tableCompact: [["check", 40, ""], ["image", -1, "Image"], ["output", 132, "Output"], ["modeLook", 112, "Mode and Look"],
        ["status", 200, "Status"], ["time", 144, "Time"], ["end", 72, ""]]
    function columnWidth(cols, key) { for (var i = 0; i < cols.length; ++i) if (cols[i][0] === key) return cols[i][1]; return 0 }
    // The table's forms by its own width (v5; deviation V11): the full set from 1400 px, where its Image
    // column (the width less 952 fixed) first has as much room as the compact set's has just under the switch (the
    // width less 700), so widening the window never shortens a name; the compact set from 984, the canvas column at
    // the supported floor (1280 x 672), where a name keeps about 204 px with the scroll track showing; under 984 the
    // two-line list (the name over its plan and status), down to the 960 x 540 canvas's 664 px. v5 switched at
    // 760 px, where the compact set left a name no room at all.
    readonly property int tableFullFrom: 1400
    readonly property int tableListBelow: 984
    readonly property int hListRow: 56
    // The status row's forms by its own width: its room budget. full from 1400
    // (every view button and the zoom slider); folded from 1200 (Single, Split and Side by side in one View menu, no
    // slider); compact from 880 (Add images as its glyph); narrow under 880 (Before and Protected areas join the View
    // menu, the zoom control is its glyph). Each step keeps the middle at least 300 px for the longest short failure
    // with its recovery and More (the 960 x 540 canvas, 664 px, is narrow). The forms change with the width only,
    // never with state.
    readonly property int statusFullFrom: 1400
    readonly property int statusFoldedFrom: 1200
    readonly property int statusNarrowBelow: 880
    readonly property int dialogQuestion: 440
    readonly property int dialogForm: 640
    // the screens' larger dialogs (named, not scattered): a question with a longer sentence, the
    // Preferences dialog with its page tree, and the Upscale dialog with its queue and its five fields
    readonly property int dialogMessage: 520
    property bool menuOpen: false           // a menu is open (the window's menu layer sets it); other tooltips wait
    readonly property int dialogPrefs: 880
    readonly property int dialogUpscale: 1040
    readonly property int prefsTree: 184

    // ---------------------------------------------------------------- radii: only 0, 2, 3, 4, 8 and round
    readonly property int rControl: 4
    readonly property int rInner: 2
    readonly property int rCheck: 3
    readonly property int rFloat: 8
    readonly property int rZone: 0

    // ---------------------------------------------------------------- elevation
    // Docked surfaces are flat. A float (menu, tooltip, toast, dialog) casts one shadow made of two layers, drawn
    // exactly: 0 2 4 at 30 % and 0 12 32 at 40 % black (CSS box-shadow terms: y offset, blur; sigma = blur / 2).
    // Each layer is a stack of expanded rounded rectangles whose alphas compose to the Gaussian edge profile, so no
    // image asset is needed (AeShadow). Dialogs sit over the scrim as well.
    readonly property var shadowSpec: [{ dy: 2, blur: 4, alpha: 0.30, step: 1 }, { dy: 12, blur: 32, alpha: 0.40, step: 3 }]
    function phi(z) {
        // standard normal CDF (Abramowitz and Stegun 7.1.26 via erf), error under 1.5e-7
        var t = 1 / (1 + 0.3275911 * Math.abs(z) / Math.SQRT2)
        var y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t
                * Math.exp(-z * z / 2)
        return z >= 0 ? (1 + y) / 2 : (1 - y) / 2
    }
    function shadowLayer(spec) {
        var sigma = spec.blur / 2, reach = 2.5 * sigma, out = [], prev = 0
        for (var e = reach; e > -reach - 1e-6; e -= spec.step) {
            var target = spec.alpha * phi(-(e - spec.step / 2) / sigma)
            var a = prev >= 1 ? 0 : 1 - (1 - target) / (1 - prev)
            if (a > 0.0005) out.push({ dy: spec.dy, e: e, a: a })
            prev = target
        }
        return out
    }
    readonly property var shadowLevels: shadowLayer(shadowSpec[1]).concat(shadowLayer(shadowSpec[0]))
    readonly property url checkerTile: Qt.resolvedUrl("../creative/assets/checker-8.png")
    readonly property url wordmark: Qt.resolvedUrl("../creative/assets/brand/SA_LOGO-03.svg")
    // the wordmark in white, the brand's own light form, for a head on a dark float (About)
    readonly property url wordmarkLight: Qt.resolvedUrl("../creative/assets/brand/SA_LOGO-02.svg")

    // ---------------------------------------------------------------- device pixels (DS5's snap and devPx, kept)
    readonly property var devPxTable: ({
        line:  [1, 1, 1, 1, 2],
        bar:   [2, 2, 3, 3, 4],
        ring:  [2, 3, 3, 3, 4],
        icon:  [1, 2, 2, 2, 3]
    })
    function scaleColumn(dpr) {
        var d = dpr > 0 ? dpr : 1
        return d >= 1.999 ? 4 : (d >= 1.749 ? 3 : (d >= 1.499 ? 2 : (d >= 1.249 ? 1 : 0)))
    }
    function devPx(mark, dpr) {
        var w = (devPxTable[mark] || devPxTable.line)[scaleColumn(dpr)]
        return contrastTheme && mark === "line" ? Math.max(2, w) : w
    }
    function strokePx(dpr) { return devPx("icon", dpr) }
    function snap(v, dpr) { var d = dpr > 0 ? dpr : 1; return Math.round(v * d) / d }
    // where an item lands on the device-pixel grid of its window. dx, dy move it (in logical px)
    // to the nearest whole device pixel; w, h are its size in whole device px, so its far edges round the same way.
    // Strokes that must read equal on every side (the focus ring, a running row's bar) are drawn from this.
    // Strokes are drawn inside a holder scaled by 1 / dpr at the snapped offset, so their sizes are whole device px:
    // a plain Rectangle sized in logical px can cover one device px more than its stroke at 125 % (v6's open ring
    // drew 4 device px on its sides and the bar 2 under it).
    property int layoutTick: 0
    function deviceSnap(item, dpr) {
        var d = dpr > 0 ? dpr : 1
        if (!item) return { dx: 0, dy: 0, w: 0, h: 0 }
        var p = item.mapToItem(null, 0, 0), q = item.mapToItem(null, item.width, item.height)
        var x0 = p.x * d, y0 = p.y * d
        return { dx: (Math.round(x0) - x0) / d, dy: (Math.round(y0) - y0) / d,
                 w: Math.round(q.x * d) - Math.round(x0), h: Math.round(q.y * d) - Math.round(y0) }
    }
    function px(n, dpr) { var d = dpr > 0 ? dpr : 1; return n / d }

    // ---------------------------------------------------------------- motion
    // The host sets reduceMotion from Windows' "Animation effects" (or the Preferences override). Travel becomes 0,
    // colour and opacity keep at most 120 ms, and the working glyph becomes the static clock.
    property bool reduceMotion: typeof aeReduceMotion !== "undefined" ? !!aeReduceMotion : false
    readonly property int durHoverIn: 0
    readonly property int durHoverOut: 120
    readonly property int durPress: 60
    readonly property int durChosen: reduceMotion ? 0 : 160
    // a panel swap's cross-fade: the new view fades in moving 12 px in the reading direction while the old one fades out
    // (v4 declared it and nothing ran it); slowed with the dialogs for G15's strip
    readonly property int durSwap: Math.round((reduceMotion ? 120 : 180) * motionSlow)
    readonly property int swapTravel: reduceMotion ? 0 : 12
    // a recording hook: G15's frame strip slows the dialog and float motion ten times so a window
    // grab, about 85 ms offscreen, falls inside it; the app never sets it
    property real motionSlow: 1
    readonly property int durDialogIn: Math.round((reduceMotion ? 120 : 160) * motionSlow)
    readonly property int durDialogOut: Math.round(100 * motionSlow)
    readonly property int dialogRise: reduceMotion ? 0 : 8
    readonly property int durFloatIn: Math.round(100 * motionSlow)
    readonly property int durFloatOut: Math.round(80 * motionSlow)
    readonly property int durFill: reduceMotion ? 0 : 250
    readonly property int durMark: 300
    readonly property int tooltipDelay: 500
    readonly property int tooltipPeerWindow: 400
    readonly property int toastLife: 10000
    readonly property var ease: [0.16, 1, 0.3, 1, 1, 1]

    // Keyboard focus shows the ring; pointer focus does not (WCAG 2.4.7). The host's application key filter
    // (host/keyboard.py, context property aeKeyboard) is the one source of truth: a navigation key turns keyboard mode on,
    // a pointer press turns it off. Without the host (a QML-only harness) the library keeps the mode itself, from
    // AeControl's own Tab handling and pointer presses.
    readonly property var keyboardSource: (typeof aeKeyboard !== "undefined" && aeKeyboard) ? aeKeyboard : null
    property bool localKeyboardMode: false
    readonly property bool keyboardMode: keyboardSource ? keyboardSource.keyboardMode : localKeyboardMode
    function noteKeyboard() { if (keyboardSource) keyboardSource.setKeyboardMode(true); else localKeyboardMode = true }
    function notePointer() { if (keyboardSource) keyboardSource.setKeyboardMode(false); else localKeyboardMode = false }
    // Space held shows Before "while the pointer is over the canvas or the picture has focus" (a row
    // clicked last kept the focus, and the held Space flipped its check some thirty times a second). The canvas
    // says when the pointer is over it and how to hold Before (pictureSpace); a control that would take Space gives a
    // pointer-led hold to it instead (a person working by keyboard keeps Space for the focused control), and the release
    // of a hold it took goes back to it wherever the pointer is then.
    property bool pointerOnPicture: false
    property var pictureSpace: null
    property bool pictureHeld: false
    function spaceToPicture(e, down) {
        if (e.key !== Qt.Key_Space || (e.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.ShiftModifier))) return false
        if (!down) {
            if (!pictureHeld) return false
            if (!e.isAutoRepeat) { pictureHeld = false; if (pictureSpace) pictureSpace(false) }
            e.accepted = true
            return true
        }
        // never while a dialog or a menu is over the picture: Space is then the dialog's or the menu's
        if (!pictureHeld && (!pointerOnPicture || keyboardMode || !pictureSpace || modalDialog !== null || menuOpen)) return false
        if (!e.isAutoRepeat && !pictureHeld) { pictureHeld = true; pictureSpace(true) }
        e.accepted = true
        return true
    }

    // Modal dialogs (WCAG 2.4.3, gate G5). An open AeDialog registers itself; while one is registered, Tab
    // and Shift+Tab from any control go to the topmost dialog's cycle(), so focus cannot leave it and the page is out of
    // the tab chain. Esc closes the topmost tooltip first, then a menu (menus take Esc themselves), then the dialog.
    property var modalStack: []
    readonly property var modalDialog: modalStack.length > 0 ? modalStack[modalStack.length - 1] : null
    function pushModal(d) { if (modalStack.indexOf(d) < 0) modalStack = modalStack.concat([d]) }
    function popModal(d) { if (modalStack.indexOf(d) >= 0) modalStack = modalStack.filter(function (x) { return x !== d }) }
    function routeTab(from, dir) {
        var d = modalDialog
        if (!d || !d.open || !d.visible) return false
        d.cycle(dir)
        return true
    }
    // The control whose tooltip shows now. dismissTip() closes it (Esc's first job) and reports whether it did.
    property var shownTipOwner: null
    function dismissTip() {
        var o = shownTipOwner
        if (o && o.tipShown) { o.tipDismissed = true; return true }
        return false
    }

    // The eight states every component designs, in the order the boards and the state matrix use.
    readonly property var stateNames: ["rest", "hover", "pressed", "focus", "disabled", "chosen", "busy", "error"]
    readonly property var stateLabels: ({ rest: "Rest", hover: "Hover", pressed: "Pressed", focus: "Keyboard focus",
        disabled: "Disabled, with its reason", chosen: "Chosen or selected", busy: "Busy", error: "Error",
        disabledFocus: "Disabled, with keyboard focus", chosenFocus: "Chosen, with keyboard focus",
        chosenHover: "Chosen, hovered", busyFocus: "Busy, with keyboard focus" })

    // Sentences that more than one component says, from one place, so a condition has one wording.
    readonly property var say: ({
        noneReady: "No checked image is ready to upscale.",
        // says what Ready means and what to do; "Check images" read as "verify" (the checkbox's act
        // is ticking it)
        checkReady: "Check an image marked Ready.",
        runningLocked: "Running images keep their settings.",
        batchRunning: "This can't change while a batch runs.",
        // failures and fallbacks: what happened first, then what to do; a short cell form for columns
        previewFallback: "Full detail did not load. Showing the preview.",
        previewFallbackShort: "Showing the preview.",
        previewMissing: "The preview did not load.",        // with its own Try again button
        modeChecking: "Checking its files…",
        driveFull: "The result could not be written. The drive is full. Free some space or choose another folder.",
        // the cause-first vocabulary: the table's status cell and the status row's short form say a
        // condition in the same words; "Failed" is the glyph and the accessible name, never a word before the cause
        driveFullCell: "Drive full",
        outOfMemoryCell: "Out of memory",
        engineStopped: "The engine stopped.",
        engineStoppedShort: "Engine stopped",
        // a recovery's short label keeps what it changes: never a bare "Try again" for a different request
        lessMemory: "Try again using less memory",
        // the retry keeps its verb in its short form, so it is never named like the setting before a run (the status
        // row's "Use less memory" was also the tight band's button)
        lessMemoryShort: "Try with less memory",
        // the setting before a tight run ("Use less memory"): its own words, never the retry's
        lessMemorySetting: "Use less memory",
        fileUnreadable: "This file can't be read. It may be damaged or still copying.",
        fileUnreadableCell: "Can't read",
        // the status cell's words for the design's other states: preparing, finishing, refused at add; a held
        // queue says what it waits for ("Waiting for memory", engineWaiting, "Waiting for the output folder")
        cellStarting: "Starting",
        cellSaving: "Saving",
        cantUseCell: "Can't use",
        waitingMemory: "Waiting for memory",
        waitingFolder: "Waiting for the output folder",
        fileLoading: "Loading the picture…",
        noActivity: "No activity yet. What the app does appears here, newest last.",
        nothingToCopy: "Nothing to copy yet.",
        // a mode that can't be used because a file it needs can't be read: the row's one line (cause and fix), and the whole
        // sentence after the mode's name in its tooltip; Repair is Preferences > Maintenance's Repair installation
        // one name and one place for the action, Repair installation in Preferences > Maintenance; the row's
        // one line says what to do, the cause is in the tooltip's second line
        repairShort: "Needs Repair installation.",
        repairWhere: "Use Repair installation in Preferences > Maintenance.",
        // the app's own dialog is Preferences (the design's glossary); Repair lives in Preferences > Maintenance. The word
        // Settings names only Windows' own (Installed apps in Windows Settings).
        repairWhole: "A file it needs can't be read. Use Repair installation in Preferences > Maintenance.",
        // a batch's states in the cost band: never a finish time while paused or estimating
        estimating: "Estimating the time…",
        pausing: "Pausing after the current part…",
        stopping: "Stopping…",
        // paused is "Paused" over "8 images waiting" with a Resume button that says its word; Pause's
        // reasons while it can't be used; the tight-memory line before a run, with Use less memory
        pausedWord: "Paused",
        pauseWhilePausing: "The batch is already pausing.",
        pauseWhileStopping: "The batch is stopping.",
        memoryLow: "Low graphics memory",
        engineWaiting: "Waiting for the engine",
        // a Bolt or Turbo result's note in the table
        draftNote: "Draft. Saved in Drafts.",
        // a control whose value differs across the checked images
        mixed: "Mixed"
    })
    // the first sentence on a line of its own in every mode's tooltip, so Redux's and Bolt's take one shape
    function modeUnusable(mode) { return modeLabel(mode) + " can't be used.\n" + say.repairWhole }
    function imagesCount(n) { return grouped(n) + (n === 1 ? " image" : " images") }
    function waitingLine(n) { return imagesCount(n) + " waiting" }
    // the Made with record's failure: one form, "Failed." on its first line beside the failed glyph
    readonly property string failedWord: "Failed."
    function mayFailLine(scale) { return scale + " may fail" }
    // one wording for the engine-away line, as the design gives it
    function engineAwayLine(n) { return imagesCount(n) + " will carry on when it is back." }
    // a refused plan's cell: the scale it can't take, with Use 2× in the row's menu
    function tooLargeCell(scale) { return "Too large for " + scale }
    function stillUpscaling(n) { return imagesCount(n) + (n === 1 ? " is" : " are") + " still upscaling" }

    // Labels joined into one value keep sentence case and keep every name's capital: the first label as given; a later
    // label is lower-cased only when it is a common noun from the engine's
    // own lists ("people", "furniture and objects"), never a mode, a Look, a product or a code ("Redux 4×", "Default",
    // "GPU 1", "Sample05"). A list drawn one item per line (AeRecord) keeps each label as given.
    readonly property var properNames: ["Redux", "Bolt", "Turbo", "Light", "Default", "Strong", "Heavy", "Extreme", "Artegra",
        "Preferences", "GPU", "PNG", "TIFF", "JPEG", "WebP", "Drafts", "Enhanced"]
    function keepsCapital(s) {
        var first = String(s).split(/[ ,×]/)[0]
        return properNames.indexOf(first) >= 0 || /^[A-Z0-9]{2}/.test(s) || /^\d/.test(s)
    }
    function joinLabels(list) {
        var out = []
        for (var i = 0; list && i < list.length; ++i) {
            var s = String(list[i])
            out.push(i === 0 || keepsCapital(s) ? s : s.charAt(0).toLowerCase() + s.slice(1))
        }
        return out.join(", ")
    }

    // One condition, one glyph and one tone, everywhere it is said (v5). A
    // component that says a condition asks for its kind's glyph and tone here, so the status row, Activity, the cost
    // band, message lines, mode rows and the table cannot disagree; the census fails one sentence drawn two ways.
    //   done     everything finished                    check, text1
    //   partial  a batch finished with failures          warning, text2 (never the check)
    //   warning  a card dropped, the rest carries on     warning, text2
    //   limit    a limit bites, the run goes ahead      warning, text2 (never danger)
    //   failed   something stopped                      failed, danger
    //   refused  a request can't be made as asked        warning, danger
    //   working  in progress                             working, text2
    readonly property var kinds: ({
        done: { glyph: "check", tone: "text1" }, partial: { glyph: "warning", tone: "text2" },
        warning: { glyph: "warning", tone: "text2" }, limit: { glyph: "warning", tone: "text2" },
        failed: { glyph: "failed", tone: "danger" }, refused: { glyph: "warning", tone: "danger" },
        working: { glyph: "working", tone: "text2" }, info: { glyph: "", tone: "text3" }
    })
    function kindGlyph(k) { return (kinds[k] || kinds.info).glyph }
    function kindTone(k) { return (kinds[k] || kinds.info).tone }
    // a batch's outcome: the check only when nothing failed
    function outcomeKind(failed) { return failed > 0 ? "partial" : "done" }

    // The paper line beside a pixel size (v5): megapixels, then the largest A size the long edge prints at
    // 200 ppi or more, with its ppi (v5's rule, CuSettingsPanel). Every board takes its figures from here, and a test
    // recomputes every "at N ppi" it draws from the pixel size beside it.
    function grouped(n) { return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ",") }
    function paperLine(w, h) {
        var longPx = Math.max(w, h), sizes = [["A0", 1189], ["A1", 841], ["A2", 594], ["A3", 420]]
        var a = "A3", ppi = Math.round(longPx / (420 / 25.4))
        for (var k = 0; k < sizes.length; ++k) {
            var v = longPx / (sizes[k][1] / 25.4)
            if (v >= 200) { a = sizes[k][0]; ppi = Math.round(v); break }
        }
        return mpWords(w, h) + ", " + a + " at " + ppi + " ppi"
    }
    // Megapixels, one rule everywhere (v2 said 37 MP and 36.9 MP for one image): whole numbers from
    // 10 MP, one decimal under 10 ("4.9 MP"), never under 0.1
    function mpWords(w, h) {
        var m = w * h / 1e6
        return (m >= 10 ? String(Math.round(m)) : String(Math.max(0.1, Math.round(m * 10) / 10))) + " MP"
    }
    function sizeLine(w, h) { return grouped(w) + " × " + grouped(h) + " px, " + paperLine(w, h) }

    // Balanced wrapping: the narrowest width at which words wrap, greedily as Text wraps them,
    // into no more lines than they need at their whole room, so a last line is never one word alone. Breaks only at
    // breakable spaces (Ae.nb's no-break spaces hold). widthOf(s) gives the drawn width of s.
    function linesAt(words, w, widthOf) {
        var n = 1, line = ""
        for (var i = 0; i < words.length; ++i) {
            var t = line === "" ? words[i] : line + " " + words[i]
            if (line !== "" && widthOf(t) > w) { n++; line = words[i] } else line = t
        }
        return n
    }
    function balance(text, room, widthOf) {
        var words = String(text).split(" ")
        if (words.length < 3 || widthOf(text) <= room) return room
        var n = linesAt(words, room, widthOf)
        var lo = Math.ceil(room / 2), hi = Math.floor(room)
        while (lo < hi) { var mid = Math.floor((lo + hi) / 2); if (linesAt(words, mid, widthOf) <= n) hi = mid; else lo = mid + 1 }
        return hi
    }

    // Lines set by meaning: words that do not fit their room break between sentences first,
    // each sentence on a line of its own when it fits ("That folder can't be written to. / Choose another."), and
    // sentences that fit together share a line. Only a sentence longer than the room is broken inside, and then it is
    // balanced so its last line is never one word alone, never ends a line on an article or a preposition (they are
    // held to the word after them), and a file name breaks after an underscore, never inside "REV-B". Figures keep
    // their units (nb, applied by the caller first). Returns the words with "\n" where the lines break; widthOf(s)
    // gives the drawn width of s. v5 balanced the whole text, so it broke sentences mid-phrase ("can't be written / to.").
    // a line never ends on "or" or "and" either, nor on an auxiliary that needs its verb
    // ("could not / be read", "can't be / upscaled"); a figure is held to the "of" after it ("for 2 of the 1,248")
    readonly property var glueWords: ["a", "an", "the", "to", "of", "in", "on", "at", "by", "for", "with", "from", "into", "onto", "as", "per", "than",
        "or", "and", "be", "not", "can", "can't", "cannot", "could", "will", "would", "may", "must"]
    function sentencesOf(s) {
        var words = String(s).split(" "), out = [], cur = []
        for (var i = 0; i < words.length; ++i) {
            cur.push(words[i])
            if (i + 1 < words.length && /[.!?…][”"')]?$/.test(words[i]) && /^[A-Z0-9“"'(]/.test(words[i + 1])) { out.push(cur.join(" ")); cur = [] }
        }
        if (cur.length) out.push(cur.join(" "))
        // a one-word sentence ("On.", "Off.") is read with the sentence after it, so it never sits alone
        for (var k = out.length - 2; k >= 0; --k) if (out[k].split(" ").length === 1) { out[k] = out[k] + " " + out[k + 1]; out.splice(k + 1, 1) }
        return out
    }
    function wrapSentence(t, room, widthOf) {
        // units: words, with articles and prepositions held to the next word, and a name too long for the room cut
        // after its underscores; sep is what joins a unit to the one before it
        var words = String(t).split(" "), units = []
        for (var i = 0; i < words.length; ++i) {
            var w = words[i]
            if (widthOf(w) > room && w.indexOf("_") > 0) {
                var parts = w.split("_")
                for (var p = 0; p < parts.length; ++p) units.push({ t: parts[p] + (p < parts.length - 1 ? "_" : ""), sep: p === 0 ? " " : "" })
            } else units.push({ t: w, sep: " " })
        }
        var glued = []
        for (var g = 0; g < units.length; ++g) {
            var u = units[g], prev = glued.length ? glued[glued.length - 1] : null
            if (prev && prev.glue && u.sep === " " && widthOf(prev.t + " " + u.t) <= room) { prev.t += " " + u.t; prev.glue = glueWords.indexOf(u.t.toLowerCase()) >= 0; continue }
            var figureOf = /^[\d,]+$/.test(u.t) && g + 1 < units.length && units[g + 1].t === "of"
            glued.push({ t: u.t, sep: u.sep, glue: u.sep === " " && (glueWords.indexOf(u.t.toLowerCase()) >= 0 || figureOf) && g + 1 < units.length })
        }
        function greedy(w) {
            var lines = [], line = ""
            for (var k = 0; k < glued.length; ++k) {
                var cand = line === "" ? glued[k].t : line + (glued[k].sep === " " ? " " : "") + glued[k].t
                if (line !== "" && widthOf(cand) > w) { lines.push(line); line = glued[k].t } else line = cand
            }
            if (line !== "") lines.push(line)
            return lines
        }
        var n = greedy(room).length
        var lo = Math.ceil(room / 2), hi = Math.floor(room)
        while (lo < hi) { var mid = Math.floor((lo + hi) / 2); if (greedy(mid).length <= n) hi = mid; else lo = mid + 1 }
        return greedy(hi)
    }
    // Running text: a paragraph fills its measure with its sentences running on and
    // breaks only where the measure ends, as a person sets a paragraph; a line never ends on a glue word (it goes down
    // with the word after it), and the last line is never one word alone (the word before it comes down with it).
    // setLines (sentences first) stays for short stacked lines: chips, toasts, tooltips, message lines.
    function setRunning(text, room, widthOf) {
        var s = String(text)
        if (s.indexOf("\n") >= 0) return s.split("\n").map(function (p) { return setRunning(p, room, widthOf) }).join("\n")
        if (s === "" || room <= 0 || widthOf(s) <= room) return s
        var words = s.split(" "), lines = [], line = []
        for (var i = 0; i < words.length; ++i) {
            if (line.length && widthOf(line.concat([words[i]]).join(" ")) > room) {
                var carry = []
                while (line.length > 1 && glueWords.indexOf(line[line.length - 1].toLowerCase()) >= 0) carry.unshift(line.pop())
                lines.push(line)
                line = carry
            }
            line.push(words[i])
        }
        if (line.length) lines.push(line)
        var n = lines.length
        if (n >= 2 && lines[n - 1].length === 1 && lines[n - 2].length > 2
                && widthOf(lines[n - 2][lines[n - 2].length - 1] + " " + lines[n - 1][0]) <= room) lines[n - 1].unshift(lines[n - 2].pop())
        return lines.map(function (l) { return l.join(" ") }).join("\n")
    }
    function setLines(text, room, widthOf) {
        var s = String(text)
        if (s.indexOf("\n") >= 0) return s.split("\n").map(function (p) { return setLines(p, room, widthOf) }).join("\n")
        if (s === "" || room <= 0 || widthOf(s) <= room) return s
        var sents = sentencesOf(s), lines = []
        for (var k = 0; k < sents.length; ++k) {
            var t = sents[k], last = lines.length ? lines[lines.length - 1] : null
            if (widthOf(t) <= room) {
                if (last && last.whole && widthOf(last.t + " " + t) <= room) last.t += " " + t
                else lines.push({ t: t, whole: true })
            } else {
                var w = wrapSentence(t, room, widthOf)
                for (var m = 0; m < w.length; ++m) lines.push({ t: w[m], whole: false })
            }
        }
        return lines.map(function (l) { return l.t }).join("\n")
    }
    // A value cut to its room between words or list items, never inside a word: the longest
    // run of whole words (a comma's item first) that fits with its ellipsis; the whole value is the caller's tooltip.
    function elideWords(text, room, widthOf) {
        var s = String(text)
        if (widthOf(s) <= room) return s
        var cuts = []
        for (var i = 1; i < s.length; ++i) if (s[i] === " " && s[i - 1] !== " ") cuts.push(s[i - 1] === "," ? i - 1 : i)
        for (var c = cuts.length - 1; c >= 0; --c) { var t = s.slice(0, cuts[c]) + "…"; if (widthOf(t) <= room) return t }
        return ""
    }

    // A file name cut to its room at word boundaries.
    // Names are cut only between words: at an underscore, or at a hyphen before a word of four letters or more, so no
    // fragment such as "…sk_" is left, and an ellipsis always stands for at least one word. Every word where the name
    // first differs from a neighbour ("View-01" beside "View-02", "bolt" beside its Redux version, "Dusk" beside "Day") is
    // kept. Of the forms that keep them, the one that fills the room best is drawn (v3 drew the first that fitted, so a
    // Bolt version read "Sample01_…bolt.png" in 103 px of a 190 px column): the project prefix and as many leading words as
    // fit, then an ellipsis, then the tail from a word on ("Sample01_2026_…VIS_View-01_REV-D.jpg"); or the prefix, the
    // differing words and the tail ("Sample01_…View-01…cu2x.png"). With opts.front the prefix may go too, for a value whose
    // image is named elsewhere (the record: "…View-01_cu2x.png", the sheet's form). Whatever is cut is in the
    // caller's tooltip. widthOf(s) gives the drawn width of s.
    function elideName(name, room, widthOf, neighbours, opts) {
        if (name === "" || widthOf(name) <= room) return name
        var o = opts || {}
        var toks = name.match(/[^_\-. ]+|[_\-. ]/g) || [name]
        function isSep(k) { return /^[_\-. ]$/.test(toks[k]) }
        var words = []
        for (var i = 0; i < toks.length; ++i) if (!isSep(i)) words.push(i)
        if (words.length < 3) return name
        var L = toks.length
        // the first word where the name differs from each neighbour, past the prefix
        var diffs = []
        var nb = neighbours || []
        for (var n = 0; n < nb.length; ++n) {
            if (!nb[n] || nb[n] === name) continue
            var other = nb[n].match(/[^_\-. ]+|[_\-. ]/g) || []
            for (var j = 0; j < toks.length; ++j) if (toks[j] !== other[j]) {
                var d = isSep(j) ? j + 1 : j
                if (d > words[0] + 1 && d < L && diffs.indexOf(d) < 0) diffs.push(d)
                break
            }
        }
        function join(a, b) { return toks.slice(a, b).join("") }
        function hasWord(a, b) { for (var k = a; k < b; ++k) if (!isSep(k)) return true; return false }
        // where a kept run may start: at a word after an underscore or a space, or after a hyphen before a long word
        function runStart(k) { var sep = toks[k - 1]; return sep === "_" || sep === " " || (sep === "-" && toks[k].length >= 4) }
        // a kept word runs to its following separator, so "Dusk_" stays whole before the ellipsis
        function runEnd(k) { return k + 1 < L && isSep(k + 1) && toks[k + 1] !== "." ? k + 2 : k + 1 }
        var starts = []
        for (var w = 1; w < words.length; ++w) if (runStart(words[w])) starts.push(words[w])
        // a front cut (a version row, the record) starts at the first word that tells the image from the others when that
        // tail fits whole, so a final's row and its draft's line up and only the suffix differs ("…View-01_cu2x.png",
        // "…View-01_cu2x_bolt.png"; v4 cut siblings by different rules)
        if (o.front && diffs.length) {
            var d0 = Math.min.apply(null, diffs)
            while (d0 > 0 && isSep(d0 - 1) && toks[d0 - 1] === "-") d0 -= 2       // "REV-D": a short word after a hyphen keeps its first part
            if (d0 > 0 && widthOf("…" + join(d0, L)) <= room) return "…" + join(d0, L)
        }
        // with nothing to tell it from, a front cut keeps the longest whole tail that fits from a word's start
        if (o.front && !diffs.length) {
            for (var t0 = 1; t0 < words.length; ++t0) {
                var k0 = words[t0]
                if (runStart(k0) && widthOf("…" + join(k0, L)) <= room) return "…" + join(k0, L)
            }
        }
        // the head can end after any word that a run start follows (the prefix "Sample01_" at least, unless opts.front)
        var heads = []
        if (o.front) heads.push(0)
        for (var h = 0; h < words.length - 1; ++h) {
            var e = runEnd(words[h])
            // a head ends after an underscore or a space, never inside "Courtyard-Pool"
            if ((toks[e - 1] === "_" || toks[e - 1] === " ") && heads.indexOf(e) < 0) heads.push(e)
        }
        // runs around the differing words, for a three-part form: each kept with up to three runs before it and two
        // words after it, so the middle can grow to fill the room as the head and the tail can
        var mids = []
        function addMid(m) { for (var q = 0; q < mids.length; ++q) if (mids[q][0] === m[0] && mids[q][1] === m[1]) return; mids.push(m) }
        if (diffs.length) {
            var dMin = Math.min.apply(null, diffs), dMax = Math.max.apply(null, diffs)
            var spanFrom = dMin
            for (var b2 = starts.length - 1; b2 >= 0; --b2) if (starts[b2] <= dMin) { spanFrom = starts[b2]; break }
            addMid([spanFrom, runEnd(dMax)])
            diffs.forEach(function (dd) {
                var from = [dd].concat(starts.filter(function (x) { return x < dd }).slice(-3))
                var wi = words.indexOf(dd), to = []
                for (var k2 = wi; k2 >= 0 && k2 < words.length && k2 <= wi + 2; ++k2) to.push(runEnd(words[k2]))
                from.forEach(function (f) { to.forEach(function (t2) { if (t2 > f) addMid([f, t2]) }) })
            })
        }
        // kept ranges joined by an ellipsis where at least one word is left out; ranges that meet are one run
        function textOf(ranges) {
            var out = ranges[0][0] === 0 ? join(0, ranges[0][1]) : "…" + join(ranges[0][0], ranges[0][1])
            if (ranges[0][0] > 0 && !hasWord(0, ranges[0][0])) return ""
            for (var r = 1; r < ranges.length; ++r) {
                if (ranges[r][0] < ranges[r - 1][1]) return ""
                if (ranges[r][0] === ranges[r - 1][1]) { out += join(ranges[r][0], ranges[r][1]); continue }
                if (!hasWord(ranges[r - 1][1], ranges[r][0])) return ""
                out += "…" + join(ranges[r][0], ranges[r][1])
            }
            return out
        }
        // a tail may also start at a differing word itself, even a short one after a hyphen
        // ("…Day_View-00_REV-D.jpg"), or at the run start before it
        var tails = starts.slice()
        diffs.forEach(function (dd) { if (tails.indexOf(dd) < 0) tails.push(dd) })
        tails.sort(function (x, y) { return x - y })
        // how many of the differing words a form keeps: the form that keeps the most wins, then the one that fills the room
        function kept(ranges) {
            var n = 0
            for (var q = 0; q < diffs.length; ++q)
                for (var r = 0; r < ranges.length; ++r) if (diffs[q] >= ranges[r][0] && diffs[q] < ranges[r][1]) { ++n; break }
            return n
        }
        // of the forms that keep as many, one ellipsis is read before two whenever it fills 90 % of the room
        var best = "", bestW = -1, bestK = -1, bestG = -1, bestE = 9
        function consider(ranges) {
            var t = textOf(ranges)
            if (t === "" || t.length >= name.length) return
            var tw = widthOf(t)
            if (tw > room) return
            var k = kept(ranges), e = ranges.length - (ranges[0][0] === 0 ? 1 : 0), g = tw >= 0.9 * room ? 1 : 0
            var better = k !== bestK ? k > bestK : (g !== bestG ? g > bestG : (g === 1 && e !== bestE ? e < bestE : tw > bestW))
            if (better) { best = t; bestW = tw; bestK = k; bestG = g; bestE = e }
        }
        for (var a = 0; a < heads.length; ++a) {
            for (var c = 0; c < tails.length; ++c) {
                if (tails[c] < heads[a]) continue
                var hr = heads[a] === 0 ? null : [0, heads[a]]
                consider(hr ? [hr, [tails[c], L]] : [[tails[c], L]])
                for (var m = 0; m < mids.length; ++m)
                    if (mids[m][0] >= heads[a] && mids[m][1] <= tails[c]) consider(hr ? [hr, mids[m], [tails[c], L]] : [mids[m], [tails[c], L]])
            }
        }
        if (best !== "") return best
        // nothing whole fits: the prefix and the last word group, which the caller lets Text elide at its right
        var last = starts.length ? starts[starts.length - 1] : -1
        return last > 0 ? (textOf([[0, runEnd(words[0])], [last, L]]) || name) : name
    }

    // Whether a shown (cut) name still holds the word where the whole name first differs from each neighbour: the
    // census fails a row whose cut name lost it, so Day, Dusk and Night can never read alike.
    function lostDifference(name, shown, neighbours) {
        if (shown === name) return false
        var toks = name.match(/[^_\-. ]+|[_\-. ]/g) || [name]
        var nb = neighbours || []
        for (var n = 0; n < nb.length; ++n) {
            if (!nb[n] || nb[n] === name) continue
            var other = nb[n].match(/[^_\-. ]+|[_\-. ]/g) || []
            for (var j = 0; j < toks.length; ++j) if (toks[j] !== other[j]) {
                var d = /^[_\-. ]$/.test(toks[j]) ? j + 1 : j
                if (d < toks.length && String(shown).indexOf(toks[d]) < 0) return true
                break
            }
        }
        return false
    }
    // The least room a file name is given in a table row: below it a row cannot show what tells it apart.
    readonly property int nameRoomMin: 160

    // Figures stay with their units: a breakable space between a figure and its unit, between the two
    // figures of a size ("7,680 × 4,800") or inside a duration ("2 h 5 min") becomes a no-break space (U+00A0, which the
    // bundled Instrument Sans maps). Every component passes what it draws through nb(), so no caller can forget it.
    readonly property string nbsp: "\u00A0"
    function nb(s) {
        if (s === undefined || s === null) return ""
        var t = String(s)
        if (t.indexOf(" ") < 0) return t
        t = t.replace(/(\d) (?=(px|MP|ppi|GB|MB|KB|TB|GiB|MiB|min|ms|bit|h|s)(?![A-Za-z])|%|×)/g, "$1\u00A0")
        t = t.replace(/× (?=[\d,]+)/g, "×\u00A0")
        t = t.replace(/(\d\u00A0h) (?=\d)/g, "$1\u00A0")
        t = t.replace(/(\d\u00A0min) (?=\d+\u00A0s)/g, "$1\u00A0")
        t = t.replace(/(GPU|pass|attempt|tile|step) (?=\d)/g, "$1\u00A0")
        t = t.replace(/(\d) \+ (?=\d)/g, "$1\u00A0+\u00A0")          // "GPU 1 + 2", the glossary's form
        // a two-word name of a thing and a menu path stay whole ("graphics memory", "Preferences > Maintenance")
        t = t.replace(/\b(graphics|output) (memory|folder)\b/g, "$1\u00A0$2")
        t = t.replace(/(\w) > (?=\w)/g, "$1\u00A0>\u00A0")
        return t
    }

    property double tipClosedAt: 0
    function tipDelay() { return (Date.now() - tipClosedAt) < tooltipPeerWindow ? 0 : tooltipDelay }

    // ---------------------------------------------------------------- the glyph set
    readonly property var glyphs: ["add", "addFolder", "folder", "openFolder", "tableToggle", "before", "single", "split",
        "sideBySide", "compare", "protect", "zoom", "zoomOut", "zoomIn", "chevronRight", "chevronLeft", "chevronDown", "chevronUp",
        "back", "more", "close", "help", "update", "check", "ready", "clock", "working", "warning", "failed", "stop", "pause",
        "play", "undo", "redo", "reset", "brushAdd", "brushRemove", "remove", "activity",
        "modeRedux", "modeBolt", "modeTurbo", "modeTurboB"]
    function isGlyph(name) { return glyphs.indexOf(name) >= 0 }
    function modeGlyph(mode) { return mode === "fast" ? "modeBolt" : (mode === "turbo" ? "modeTurbo" : "modeRedux") }
    function modeLabel(mode) { return mode === "fast" ? "Bolt" : (mode === "turbo" ? "Turbo" : "Redux") }
}
