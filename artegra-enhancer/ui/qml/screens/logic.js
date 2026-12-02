.pragma library
// test, the time and status words), so tests/test_v6_screens.py can run them without a window. Nothing here draws.
// Words follow the glossary, the design system's Ae.say where a sentence is shared, and the
// rulings (W2, W5, L3, U4). Every figure a person reads comes from the service's answers or from these rules.

var LOOK_ORDER = ["Light", "Default", "Strong", "Heavy", "Extreme"]
// what each Look does, in the guide's words, under the Look and beside each choice in its list (v4's choice relied on
// recall, and Custom's line was a colon gloss)
var LOOK_LINES = { Light: "Adds the least. Planting keeps its species.", Default: "New texture on plain surfaces. Shapes hold.",
                   Strong: "More new detail, for soft renders.", Heavy: "Much more new detail, for low-detail renders.",
                   Extreme: "The most new detail. Look closely at people.", Custom: "The sliders match no Look." }
function lookLine(look) { return look === null ? "The checked images have different Looks." : (LOOK_LINES[look] || "") }
var LOOK_VALUES = { Light: [10, 80, 15], Default: [50, 60, 35], Strong: [60, 56, 45], Heavy: [68, 53, 55], Extreme: [77, 48, 65] }
var PROTECT_ORDER = ["people", "furniture", "vehicles", "windows", "architecture"]
var PROTECT_LABELS = { people: "People", furniture: "Furniture and objects", vehicles: "Vehicles", windows: "Windows and glass",
                       architecture: "Architecture" }
var PROTECT_DEFAULT = ["people", "furniture", "vehicles", "windows"]
// The design's scale cells, drawn only until the service has said its own (/health engine.standard.scales, /api/controls
var SCALES = [2, 4, 6, 8]
var DEFAULT_SEED = "20261102"
var FORMAT_LABELS = { png8: "PNG 8-bit", png16: "PNG 16-bit", tiff16: "TIFF 16-bit", jpeg: "JPEG (quality 95)" }
var FORMAT_EXT = { png8: ".png", png16: ".png", tiff16: ".tif", jpeg: ".jpg" }
var MODE_SUFFIX = { standard: "", fast: "_bolt", turbo: "_turbo" }          // _cu2x, _cu2x_bolt, _cu2x_turbo
var EDITABLE = ["ready", "queued", "failed", "stopped", "notStarted", "tooLarge", "limit"]
// Turbo's words: the whole job line; the mode
// row's 220 px line keeps the purpose and the caveat, the rest in its tooltip with its limits, which
// are built from its own figures (limitsLine)
var TURBO_JOB_LINE = "Drafts and large batches. Fastest; small texture and colour differences."
var TURBO_ROW_LINE = "Large batches. Small texture shifts."
// 5.0.1's words for an image Bolt refuses for this computer's memory (Beta CuSettingsPanel.qml): the status row's
// sentence; the table's one-line cell takes the short form
var MEMORY_STAYS = "Too large for Bolt on this computer: runs in Redux."
var MEMORY_STAYS_SHORT = "Runs in Redux"
// 5.0.1's words for an image neither Bolt nor Redux fits at its scale on this computer (the service's 'memory_all';
// Beta CuSettingsPanel.qml): nothing runs it in Redux there, so the words never say it does
var MEMORY_ALL = "Too large for Bolt on this computer."
var MEMORY_ALL_SHORT = "Too large for Bolt"
// the same words for an image Turbo refuses for this computer's memory (the service's 'memory' and 'memory_all' for Turbo,
// service/engine_options.py turbo_plan_reason): the mode that refused it is named, never another
function memoryStays(mode) { return mode === "turbo" ? "Too large for Turbo on this computer: runs in Redux." : MEMORY_STAYS }
function memoryAll(mode) { return mode === "turbo" ? "Too large for Turbo on this computer." : MEMORY_ALL }
function memoryAllShort(mode) { return mode === "turbo" ? "Too large for Turbo" : MEMORY_ALL_SHORT }
// the service's colour keys (/health output.colour, /api/inputs icc) in the names people read
var COLOUR_NAMES = { srgb: "sRGB", adobe: "Adobe RGB", "adobe-rgb": "Adobe RGB", p3: "Display P3", "display-p3": "Display P3" }
// The control facts the service sends (/api/controls, engine/controls.py describe: presets[] with their values in their
// order, protect[].default, default_seed). The constants above are the drawn fallback before its first answer, and match
// the service's today (tests/test_early_fix.py test_the_drawn_fallback_is_the_services_describe pins them); once it answers, its own facts are used
// (Session.qml calls this), so a port that changes a preset's values changes the sliders, the Mixed comparison and Made
// with together, as the run uses them (the window kept copies no test compared). Returns whether anything changed.
function useControls(c) {
    if (!c) return false
    var before = JSON.stringify([LOOK_ORDER, LOOK_VALUES, PROTECT_DEFAULT, DEFAULT_SEED])
    var order = [], values = {}
    listOf(c.presets).forEach(function (p) {
        var v = p ? p.values : null
        if (!p || !p.name || !v) return
        var three = [Number(v.creativity), Number(v.resemblance), Number(v.restoration)]
        if (three.some(function (x) { return !isFinite(x) })) return
        order.push(String(p.name))
        values[String(p.name)] = three
    })
    if (order.length) { LOOK_ORDER = order; LOOK_VALUES = values }
    var prot = listOf(c.protect).filter(function (p) { return p && p.key })
    if (prot.length) PROTECT_DEFAULT = prot.filter(function (p) { return p["default"] === true }).map(function (p) { return String(p.key) })
    if (c.default_seed !== undefined && c.default_seed !== null && String(c.default_seed) !== "") DEFAULT_SEED = String(c.default_seed)
    return JSON.stringify([LOOK_ORDER, LOOK_VALUES, PROTECT_DEFAULT, DEFAULT_SEED]) !== before
}
function modeLabel(m) { return m === "fast" ? "Bolt" : (m === "turbo" ? "Turbo" : "Redux") }
// the key of a mode's own figures in a media record's finish (and finish.single): an image is timed in its own mode, never
// in Redux's for a mode that is not Bolt
function finishKey(m) { return m === "fast" ? "fast" : (m === "turbo" ? "turbo" : "standard") }
function grouped(n) { return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ",") }
function plural(n, one, many) { return grouped(n) + " " + (n === 1 ? one : many) }
function sizeWords(w, h) { return grouped(w) + " × " + grouped(h) }
function mp(w, h) { return Math.round(w * h / 1e5) / 10 }
function scaleWord(s) { return s + "×" }
// What the service takes for Variation and Description (engine/controls.py parse_seed, resolve): a seed of
// up to 19 digits no larger than 2^63 - 1, and a description of up to 400 characters. A typed Variation keeps its digits
// only, and one larger than the service takes is its largest (compared as text: the figure is beyond JavaScript's
// whole numbers).
var PROMPT_MAX = 400
var SEED_MAX = "9223372036854775807"
function seedOf(t) {
    var d = String(t || "").replace(/[^0-9]/g, "").slice(0, 19)
    if (d.length === 19 && d > SEED_MAX) return SEED_MAX
    return d
}

// ---------------------------------------------------------------------------------------------- settings
function defaultSettings(base) {
    var s = { mode: "standard", scale: 2, look: "Default", custom: false, creativity: 50, resemblance: 60, restoration: 35,
              protectOn: true, protect: PROTECT_DEFAULT.slice(), seed: DEFAULT_SEED, prompt: "", outputFormat: "png8",
              haloReduction: false }
    if (base) for (var k in base) if (s.hasOwnProperty(k) && base[k] !== undefined && base[k] !== null) s[k] = copyValue(base[k])
    return s
}
// Settings from a saved record (Preferences > New images, a preset, the v5 tab's remembered choices): a Look that is
// not Custom brings its own three values
function settingsFrom(base) {
    var s = defaultSettings(base)
    if (base && base.look && !base.custom) s = withLook(s, base.look)
    if (base && base.mode) s.mode = base.mode
    return s
}
function copyValue(v) { return Array.isArray(v) ? v.slice() : v }
function copySettings(s) { var o = {}; for (var k in s) o[k] = copyValue(s[k]); return o }
function sameSettings(a, b) { return settingsKey(a) === settingsKey(b) }
function settingsKey(s) {
    if (!s) return ""
    return JSON.stringify([s.mode, s.scale, s.look, !!s.custom, s.creativity, s.resemblance, s.restoration, !!s.protectOn,
                           (s.protect || []).slice().sort(), String(s.seed), s.prompt || "", s.outputFormat, !!s.haloReduction])
}
// Halo Reduction (beta), per image like the mode: the service takes it only
// once its /api/controls lists halo_reduction (engine/controls.py resolve refuses a setting it does not know), so the
// request carries it only then, and only when on (off is 5.0.1's finish, the request as before). `halo` is whether the
// service lists it, which only the session knows (Session.haloAdvertised); one rule, haloRuns, decides it for the
// request and for every word the window says about it (version 6 counted the stored setting in the Upscale dialog,
// the band's tooltip and the preset sentence, so they said On for a job that ran without it).
// v6 Turbo (turbo:qa-fix): on a Turbo image the option runs only once the service says it runs on Turbo
// (/health engine.turbo.halo, engine_options.turbo_halo_on: its own row PT3-H); until then the service withholds it
// (runner.HALO_TURBO_NOTE), so the window says Off for that image, never On. `turboHalo` absent: it does not run.
// The run's mode decides (settings.mode): an image chosen in Turbo that runs in Redux for its limit runs with it.
function haloRuns(s, halo, turboHalo) {
    return !!(s && s.haloReduction) && halo === true && (s.mode !== "turbo" || turboHalo === true)
}
// Whether an image in this mode could run with the option at all (the switch's own scope)
function haloTakes(mode, halo, turboHalo) { return halo === true && (mode !== "turbo" || turboHalo === true) }
// the switch's reason while every image it would edit is in Turbo and the service does not run it on Turbo
var HALO_TURBO_REASON = "Not tested with Turbo yet."
// the tooltip's sentence for it (the service's own record says the same after a run: runner.HALO_TURBO_NOTE)
var HALO_TURBO_TIP = "Halo Reduction (beta) has not been tested with Turbo yet, so Turbo images run without it. Use Redux or Bolt for it."
// The request the service takes (engine/controls.py resolve): Look as preset, Custom with its three values.
function requestOf(s, halo, turboHalo) {
    var r = { mode: s.mode === "fast" ? "fast" : (s.mode === "turbo" ? "turbo" : "standard"), scale: s.scale, preset: s.look,
              protect: s.protectOn ? (s.protect || []).slice() : [], seed: String(s.seed || DEFAULT_SEED),
              output_format: s.outputFormat || "png8" }
    if (s.custom) { r.custom = true; r.creativity = s.creativity; r.resemblance = s.resemblance; r.restoration = s.restoration }
    if (s.prompt) r.prompt = s.prompt
    if (haloRuns(s, halo, turboHalo)) r.halo_reduction = true
    if (r.mode === "standard") delete r.mode
    return r
}
// What a service record of a run says, as settings (Made with, Use these settings).
function settingsOfEffective(e) {
    if (!e) return null
    var custom = e.preset === "Custom"
    var look = custom ? (e.base_preset || "Default") : (e.preset || "Default")
    return defaultSettings({ mode: e.mode || "standard", scale: Number(e.scale) || 2, look: look, custom: custom,
                             creativity: Number(e.creativity), resemblance: Number(e.resemblance), restoration: Number(e.restoration),
                             protectOn: (e.protect || []).length > 0, protect: (e.protect || []).length ? e.protect.slice() : PROTECT_DEFAULT.slice(),
                             seed: String(e.seed || DEFAULT_SEED), prompt: e.prompt_extra || "", outputFormat: e.output_format || "png8",
                             haloReduction: !!e.halo_reduction })
}
function lookValues(look) { return LOOK_VALUES[look] || LOOK_VALUES.Default }
function withLook(s, look) {
    var o = copySettings(s), v = lookValues(look)
    o.look = look; o.custom = false; o.creativity = v[0]; o.resemblance = v[1]; o.restoration = v[2]
    return o
}
function lookShown(s) { return s.custom ? "Custom" : s.look }
// The value a slider setting has for an image: its Look's value unless the image is Custom (v2 compared the stored
// figures, so a record holding only "Light" showed Default's 50 as if it were shared)
var LOOK_KEYS = ["creativity", "resemblance", "restoration"]
function effectiveValue(s, key) {
    var k = LOOK_KEYS.indexOf(key)
    if (k < 0 || !s) return s ? s[key] : null
    return s.custom ? s[key] : lookValues(s.look)[k]
}

// ---------------------------------------------------------------------------------------------- modes and limits
// scale and scales from /health engine.standard, Bolt's and Turbo's from engine.fast and engine.turbo (max_mp is the size
// figure the mode's own refusal uses), the output cap from /health limits. Absent means unknown (plan 2.1 rule 3): an
// unknown figure is 0 (or an empty list) and every word built from it leaves the figure out; it never falls back to a
// constant. An unknown largest scale moves nothing and refuses nothing (fitToMode, scaleReason).
function figure(v) { var n = Number(v); return isFinite(n) && n > 0 ? n : 0 }
// a list from an answer as a plain array (a recording's lists can arrive as sequences, not Arrays); [] for anything else
function listOf(v) {
    if (!v || typeof v === "string" || typeof v.length !== "number") return []
    var out = []
    for (var i = 0; i < v.length; ++i) out.push(v[i])
    return out
}
function figures(list) { return listOf(list).map(Number).filter(function (x) { return x > 0 }) }
function modeRules(mode, health) {
    var e = health && health.engine ? health.engine : null
    var lim = health && health.limits ? health.limits : null
    var cap = figure(lim ? lim.max_output_mp : 0), side = figure(lim ? lim.max_side_px : 0)
    var redux = e && e.standard ? e.standard : null
    var scales = figures(redux ? redux.scales : null)
    if (mode === "standard") return { mode: mode, shown: true, available: !redux || redux.available !== false, checking: false,
                                      unusable: false, looks: listOf(redux ? redux.looks : null),
                                      maxScale: figure(redux ? redux.max_factor : 0), maxMp: 0, maxOutputMp: cap, maxSidePx: side,
                                      scales: scales, reason: redux && redux.available === false ? String(redux.reason || "") : "" }
    var f = e ? (mode === "fast" ? e.fast : e.turbo) : null
    if (!f) return { mode: mode, shown: false, available: false, checking: false, unusable: false, looks: [], maxScale: 0, maxMp: 0,
                     maxOutputMp: cap, maxSidePx: side, scales: [], reason: "absent", halo: false }
    var reason = f.available === true ? "" : String(f.reason || "")
    // Turbo is shown only when the engine reports it; "not_proven" means not in this build: the row is absent.
    // Once the service offers it, its row stays when its file cannot be read, as Bolt's does, saying why (v6 Turbo).
    var shown = mode === "fast" ? reason !== "not_proven" && reason !== "absent"
                                : (f.available === true || reason === "checking" || reason === "unreadable" || reason === "files_missing"
                                   || reason === "no_recipe")
    var top = figure(f.max_factor)
    return { mode: mode, shown: shown, available: f.available === true, checking: reason === "checking",
             unusable: !f.available && reason !== "" && reason !== "checking" && reason !== "not_proven",
             looks: listOf(f.looks), maxScale: top,
             maxMp: Math.round(figure(f.max_mp) * 10) / 10, maxOutputMp: cap, maxSidePx: side,
             // Bolt 4x's size figure (engine.fast.max_mp_4x), sent only while Bolt runs at 4x (INT-B4X); 0 otherwise
             maxMp4x: Math.round(figure(f.max_mp_4x) * 10) / 10,
             scales: top > 0 ? scales.filter(function (x) { return x <= top }) : [], reason: reason,
             // Halo Reduction (beta) on Turbo's images: the service's own fact (/health engine.turbo.halo), absent
             // = it does not run; Bolt's images take it as Redux's do
             halo: mode === "turbo" ? f.halo === true : true }
}
// The scales the service has said: /health engine.standard.scales, else /api/controls scales, else the scales it
// planned for the images (/api/inputs scales); [] while none has answered. Every word with a scale in it reads this.
function scalesSaid(health, controls, images) {
    var e = health && health.engine && health.engine.standard ? figures(health.engine.standard.scales) : []
    if (e.length) return e
    var c = controls ? figures(controls.scales) : []
    if (c.length) return c
    var seen = {}, out = []
    for (var i = 0; images && i < images.length; ++i) for (var k in (images[i].scales || {})) {
        var n = Number(k)
        if (n > 0 && !seen[n]) { seen[n] = true; out.push(n) }
    }
    out.sort(function (a, b) { return a - b })
    return out
}
// The scale control's cells: the scales the service has said, else the design's four cells (drawn, never said as a limit)
function scaleChoices(health, controls, images) {
    var said = scalesSaid(health, controls, images)
    return said.length ? said : SCALES.slice()
}
// The Looks the service has said: /health engine.standard.looks, else /api/controls presets; [] while none has answered
function looksSaid(health, controls) {
    var e = listOf(health && health.engine && health.engine.standard ? health.engine.standard.looks : null)
    if (e.length) return e
    return listOf(controls ? controls.presets : null).map(function (x) { return String(x && x.name || "") }).filter(function (n) { return n !== "" })
}
// The Look control's cells: the Looks the service has said, else the design's five Looks (drawn, never said)
function lookChoices(health, controls) {
    var said = looksSaid(health, controls)
    return said.length ? said : LOOK_ORDER.slice()
}
// Redux makes every scale it lists: its largest is its own figure, else the largest the service offers
function reduxTop(rules, choices) { return rules && rules.maxScale > 0 ? rules.maxScale : (choices && choices.length ? Math.max.apply(null, choices) : 0) }
// "2× to 8×", "2× only", or "" when either end is unknown
function scaleRange(lo, hi) {
    if (!(lo > 0) || !(hi > 0)) return ""
    return lo === hi ? scaleWord(lo) + " only" : scaleWord(lo) + " to " + scaleWord(hi)
}
function andList(list) { return list.length < 2 ? (list[0] || "") : list.slice(0, -1).join(", ") + " and " + list[list.length - 1] }
// a mode's figures for its job line and its limits: its Looks (every Look, or their names) and its range of scales
function modeFigures(mode, rules, choices, allLooks) {
    var redux = mode === "standard"
    var looks = redux ? (rules && rules.looks && rules.looks.length ? rules.looks : (allLooks || [])) : (rules ? rules.looks : [])
    var every = looks.length > 0 && (redux || (allLooks && allLooks.length > 0 && allLooks.every(function (l) { return looks.indexOf(l) >= 0 })))
    var lo = choices && choices.length ? Math.min.apply(null, choices) : 0
    var hi = redux ? reduxTop(rules, choices) : (rules ? rules.maxScale : 0)
    return { looks: looks, every: every, range: scaleRange(lo, hi > 0 && lo > 0 && hi < lo ? 0 : hi) }
}
// The mode row's job line: its purpose, then its Looks and scales from the service's figures; the
// purpose alone when the service has not said them ("Finals. Every Look, 2× to 8×." / "Drafts. Light and Default, 2× only.")
function jobLine(mode, rules, choices, allLooks) {
    if (mode === "turbo") return TURBO_ROW_LINE
    var f = modeFigures(mode, rules, choices, allLooks), parts = []
    if (f.looks.length) parts.push(f.every ? "Every Look" : andList(f.looks))
    if (f.range !== "") parts.push(f.range)
    return (mode === "standard" ? "Finals." : "Drafts.") + (parts.length ? " " + parts.join(", ") + "." : "")
}
// The standing limits in the row's tooltip ("Redux makes every Look, 2× to 8×.", "Bolt makes Light and Default at 2×
// only.", Turbo's "2× only. Default Look."); "" when the service has said none of them
function limitsLine(mode, rules, choices, allLooks) {
    var f = modeFigures(mode, rules, choices, allLooks)
    if (mode === "turbo") {
        var t = []
        if (f.range !== "") t.push(f.range + ".")
        if (f.looks.length) t.push(f.looks.length === 1 ? f.looks[0] + " Look." : andList(f.looks) + ".")
        return t.join(" ")
    }
    if (!f.looks.length && f.range === "") return ""
    var w = modeLabel(mode) + " makes " + (f.looks.length ? (f.every ? "every Look" : andList(f.looks)) : "")
    if (f.range !== "") w += (f.looks.length ? (mode === "standard" ? ", " : " at ") : "") + f.range
    return w + "."
}
// what every checked image can take, from the service's largest scale (the scale line's fact); "" with no figure
function canGoUpTo(n, top) {
    if (!(top > 0) || !(n > 0)) return ""
    return (n === 1 ? "This image can" : "All " + grouped(n) + " can") + " go up to " + scaleWord(top) + "."
}
// a mode's own limit on the scale line: the first scale the service offers above the mode's largest ("4× and above are
// Redux only."); "" in Redux and when the mode's largest scale is unknown
// v6 Turbo (turbo:qa-fix): Turbo's own limit says what Turbo makes ("Turbo upscales 2× only."), never "Redux only":
// Bolt may make more than Turbo (Bolt 4x). Bolt's line, and the line for Bolt and Turbo images checked
// together (mode "mixed": their limits' union), say "Redux only", which is then true.
function reduxOnlyLine(mode, rules, choices) {
    if (mode === "standard" || !rules || !(rules.maxScale > 0)) return ""
    var next = (choices || []).filter(function (x) { return x > rules.maxScale })
    if (!next.length) return ""
    return mode === "turbo" ? ownScaleWords(mode, rules) : scaleWord(Math.min.apply(null, next)) + " and above are Redux only."
}
// "Turbo upscales 2× only." / "Turbo upscales up to 4×.": the mode's own scales, from the service's figures
function ownScaleWords(mode, rules) {
    var top = rules.maxScale, lo = rules.scales && rules.scales.length ? Math.min.apply(null, rules.scales) : top
    return modeLabel(mode) + " upscales " + (lo === top ? scaleWord(top) + " only" : "up to " + scaleWord(top)) + "."
}
// The limits the panel's controls draw for the images it edits: their one mode's own; with modes mixed, Redux's
// when any is Redux (every value is choosable and each image takes what its mode makes, Session.edit); with Bolt and Turbo
// images only, the union of their modes' rules as mode "mixed", so a cell is disabled only when no checked image's mode
// makes it, whatever image comes first (the panel once took the first image's limits for all). modes: the chosen modes;
// rulesOf: the session's rules for a mode.
function limitsOf(modes, rulesOf) {
    var seen = [], i
    for (i = 0; modes && i < modes.length; ++i) if (seen.indexOf(modes[i]) < 0) seen.push(modes[i])
    if (seen.length === 0) return { mode: "standard", rules: rulesOf("standard") }
    if (seen.indexOf("standard") >= 0) return { mode: "standard", rules: rulesOf("standard") }
    if (seen.length === 1) return { mode: seen[0], rules: rulesOf(seen[0]) }
    var all = seen.map(function (m) { return rulesOf(m) })
    var looks = [], scales = [], top = 0, unknownLooks = false, unknownTop = false
    all.forEach(function (r) {
        if (!r.looks || !r.looks.length) unknownLooks = true
        listOf(r.looks).forEach(function (l) { if (looks.indexOf(l) < 0) looks.push(l) })
        if (!(r.maxScale > 0)) unknownTop = true
        top = Math.max(top, r.maxScale || 0)
        listOf(r.scales).forEach(function (x) { if (scales.indexOf(x) < 0) scales.push(x) })
    })
    looks.sort(function (a, b) { return LOOK_ORDER.indexOf(a) - LOOK_ORDER.indexOf(b) })
    scales.sort(function (a, b) { return a - b })
    // a mode whose Looks or largest scale the service has not said limits nothing (plan 2.1 rule 3)
    return { mode: "mixed", rules: { mode: "mixed", shown: true, available: true, checking: false, unusable: false,
                                     looks: unknownLooks ? [] : looks, maxScale: unknownTop ? 0 : top, maxMp: 0, maxMp4x: 0,
                                     maxOutputMp: all[0].maxOutputMp, maxSidePx: all[0].maxSidePx, scales: scales, reason: "",
                                     halo: all.every(function (r) { return r.halo === true }) } }
}
// Fit one image's settings to a mode. Returns the new settings, what moved (said once, with Undo: the design) and
// whether the image stays in Redux because of its size (said on its row and in the cost band: the design). A figure
// the service has not given moves nothing.
function fitToMode(s, mode, image, rules) {
    var o = copySettings(s), moved = []
    o.mode = mode
    if (mode === "standard") return { settings: o, moved: moved, staysRedux: false }
    if (refusesSize(image, mode, rules, o.scale)) { o.mode = "standard"; return { settings: o, moved: moved, staysRedux: true } }
    if (rules.maxScale > 0 && o.scale > rules.maxScale) { moved.push({ key: "scale", from: o.scale, to: rules.maxScale }); o.scale = rules.maxScale }
    if (rules.looks.length > 0 && (o.custom || rules.looks.indexOf(o.look) < 0)) {
        var to = rules.looks.indexOf("Default") >= 0 ? "Default" : rules.looks[0]
        moved.push({ key: "look", from: lookShown(o), to: to })
        o = withLook(o, to)
        o.mode = mode
    }
    return { settings: o, moved: moved, staysRedux: false }
}
// The service's refusal of an image in a mode for its size or for this computer's memory, as it says it: the image's
// own answer at 2x (/api/inputs scales["2"].finish.fast_refusal {reason, message}); null when it takes the image.
// 5.0.1: "memory" and "memory_all" (neither mode fits this computer at that scale)
// are treated like "size": each is a refusal, with the service's own sentence.
var REFUSAL_REASONS = ["size", "memory", "memory_all"]
// INT-B4X: at the scale the mode would run the image at, its chosen scale clipped to the mode's largest (fitToMode moves it
// there), as the service plans each scale (/api/inputs scales[s].finish: Bolt 4x has its own size limit, max_mp_4x). With
// Bolt at 2x only, or no rules yet, that is 2x, as before.
// (with no rules yet, or no scale, the scale every mode makes: the smallest cell, 2x, as the window read it before)
function modeScale(im, rules, scale) {
    var sc = Number(scale) > 0 ? Number(scale) : figure(im && im.settings ? im.settings.scale : 0)
    return rules && rules.maxScale > 0 && sc > 0 ? Math.min(sc, rules.maxScale) : SCALES[0]
}
function refusalOf(im, mode, rules, scale) {
    if (mode === "standard" || !im || !im.scales) return null
    var sc = im.scales[String(modeScale(im, rules, scale))]
    var fr = sc && sc.finish ? sc.finish[(mode === "turbo" ? "turbo" : "fast") + "_refusal"] : null
    return fr && REFUSAL_REASONS.indexOf(fr.reason) >= 0 ? { reason: fr.reason, message: String(fr.message || "") } : null
}
function isMemoryReason(reason) { return reason === "memory" || reason === "memory_all" }
// Whether the engine refuses this image in a mode for its size or for memory: the service's own answer, never a figure
// the window invents.
function refusesSize(im, mode, rules, scale) { return refusalOf(im, mode, rules, scale) !== null }
// the size figure the mode row's line may name: the mode's own (max_mp) only when every image it refuses is refused for
// its size; a refusal for memory is not about megapixels, so then the line names none
// (INT-B4X: Bolt's 4x figure, max_mp_4x, for images it would run at 4x; with images at 2x and at 4x, no one figure)
function staysFigure(images, mode, rules) {
    var at4 = 0, at2 = 0
    for (var i = 0; images && i < images.length; ++i) {
        // an image kept in Redux for another reason than its size (memory, or the mode unusable here) is not over the figure
        if (images[i] && images[i].limitReason && images[i].limitReason !== "size") return 0
        var r = refusalOf(images[i], mode, rules); if (r && r.reason !== "size") return 0
        if (modeScale(images[i], rules) >= 4) ++at4; else ++at2
    }
    if (!rules) return 0
    if (at4 > 0) return at2 > 0 ? 0 : (rules.maxMp4x > 0 ? rules.maxMp4x : 0)
    return rules.maxMp
}
// the size figure a limit's word names for an image the mode would run at `scale` (INT-B4X); 0: no figure
function limitFigure(rules, scale) { return !rules ? 0 : (Number(scale) >= 4 ? (rules.maxMp4x > 0 ? rules.maxMp4x : 0) : rules.maxMp) }
// the service's own sentences for the images a mode refuses for memory (the row's tooltip), each once
function refusalMessages(images, mode, rules) {
    var out = []
    for (var i = 0; images && i < images.length; ++i) {
        var r = refusalOf(images[i], mode, rules)
        if (r && isMemoryReason(r.reason) && r.message !== "" && out.indexOf(r.message) < 0) out.push(r.message)
    }
    return out
}
// the deck's words with the mode's own size figure when the engine has one ("1 of 4 is over 9 MP and stays in Redux.";
// v4 said "too large for Bolt" and left the reason to a meta sentence in the tooltip)
// the mode row's limit line, inside the row's 220 px at every count with its reason kept ("3 of 12 are over 9 MP
// and stay in Redux." ran 2 px into the panel's inset)
function staysWords(n, total, mode, maxMp) {
    return grouped(n) + " of " + grouped(total) + (maxMp > 0 ? " over " + maxMp + " MP " : " too large for " + modeLabel(mode) + " ")
           + (n === 1 ? "stays" : "stay") + " in Redux."
}
// ---------------------------------------------------------------------------------------------- the service's notes
// Whether the service lightens an image's plan at its scale to fit this computer's memory (/api/inputs scales[s]
// ram_limited: a supersample lightened to fit memory always comes with a note that says so)
function lighterOf(im) {
    var sc = im && im.scales && im.settings ? im.scales[String(im.settings.scale)] : null
    return !!(sc && sc.ok !== false && sc.ram_limited === true)
}
// What the scale line says of it before the run: the service's own note for one image (scales[s].text.notes[0]),
// counted for several; "" when no checked image is lightened
function lighterLine(images) {
    var n = images ? images.length : 0, hit = []
    for (var i = 0; i < n; ++i) if (lighterOf(images[i])) hit.push(images[i])
    if (hit.length === 0) return ""
    if (n === 1) {
        var sc = hit[0].scales[String(hit[0].settings.scale)]
        var note = sc.text && sc.text.notes && sc.text.notes.length ? String(sc.text.notes[0]) : ""
        return note !== "" ? note : "It uses a lighter setting to fit this computer's memory."
    }
    var who = hit.length === n ? (n === 2 ? "Both use" : "All " + grouped(n) + " use") : grouped(hit.length) + " of " + grouped(n) + (hit.length === 1 ? " uses" : " use")
    return who + " a lighter setting to fit this computer's memory."
}
// onto the run and the version): null when it was not
// Halo Reduction (beta) by the plan the image ran with, not the setting alone (v6b:integrate). The job's setting reads
// on (effective.halo_reduction) also where the clamp did not fit this computer's
// memory and the image ran without it (service/runner.py HALO_MEMORY_NOTE, plan.halo_withheld_gb), and on a Classic plan
// 5.0.2 made, which never ran it (HALO_CLASSIC_NOTE). It ran only on a Large-image plan (engine 'banded') or a Classic plan
// with halo_fix (v6) that withheld nothing. A run or version with no plan recorded is said by its setting, as before.
var HALO_NOTE_HEAD = "Halo Reduction (beta) was not applied to this image"
function haloRan(effective, plan) {
    if (!effective || !effective.halo_reduction) return false
    if (!plan) return true
    var withheld = plan.halo_withheld_gb !== undefined && plan.halo_withheld_gb !== null
    return !withheld && (plan.engine === "banded" || (plan.halo_fix !== undefined && plan.halo_fix !== null))
}
// the record's row ({label, value, tip}); "Not applied" carries the service's own note (its notes for the image, found by
// the words every Halo Reduction note starts with), else the head of the memory note; null when the setting is not listed
function haloRecordRow(effective, plan, notes) {
    if (!effective || effective.halo_reduction === undefined) return null
    var label = "Halo Reduction (beta)"
    if (!effective.halo_reduction) return { label: label, value: "Off" }
    if (haloRan(effective, plan)) return { label: label, value: "On" }
    var ns = listOf(notes), said = ""
    for (var i = 0; i < ns.length && said === ""; ++i) if (String(ns[i]).indexOf(label) === 0) said = String(ns[i])
    // the folded row's short reason (L.recordRowWords: "Halo Reduction (beta): Not applied (<reason>).")
    var withheld = plan && plan.halo_withheld_gb !== undefined && plan.halo_withheld_gb !== null
    // v6 Turbo: the service withholds the option from a Turbo image until Turbo's own halo row passes (HALO_TURBO_NOTE)
    var turbo = said.indexOf(HALO_NOTE_HEAD + ": it has not been tested with Turbo") === 0
    var reason = turbo ? "it has not been tested with Turbo yet"
               : withheld || said.indexOf(HALO_NOTE_HEAD) === 0 ? "its last pass did not fit this computer's memory"
               : "the engine that ran this image did not apply it"
    return { label: label, value: "Not applied", tip: said !== "" ? said : HALO_NOTE_HEAD + ".", reason: reason }
}
// Whether a job item's run matched earlier results (/api/jobs items[].run.match_earlier), as the service froze it when the
// run started (service/runner.py _frozen_run; a Bolt run never does: engine_options.run_info); null when its run is not
// frozen, since store.run_view then rebuilds it from today's Settings
function runMatched(it) {
    var r = it && it.run
    return r && r.frozen === true && typeof r.match_earlier === "boolean" ? r.match_earlier : null
}
// the record's row for a run that matched earlier results: a fact of the run, never today's Preferences (the row followed
// the switch, so every result gained or lost it, a Bolt draft included); null otherwise
function matchedRecordRow(matched) { return matched === true ? { label: "Match earlier results", value: "On" } : null }
function lighterRecordRow(plan) {
    return plan && plan.ram_limited === true ? { label: "Lighter setting", value: "To fit this computer's memory" } : null
}
// The Made with record's Engine row ({label, value, tip}), 5.0.2's words ("Engine: Classic", "Engine: Large-image"; docs/
// STRINGS.md, Engines): said for a run on an engine other than the arrangement's default (/health engine.arrangement
// default_engine): the Large-image engine under 5.0.2's arrangement (kind two, default Classic), the Classic engine taking
// a plan instead under REPLACE, with the service's reason in the tooltip. A run on the default engine adds no row, so the
// record stays whole at rest on a short panel (P4; DRAWN-panel-facts caught a lead action under the cost band at 1280 x 800
// when every Classic run said it). null when the service does not say (absent is unknown).
function engineRecordRow(engine, health) {
    var arr = health && health.engine && health.engine.arrangement ? health.engine.arrangement : null
    if (!engine || !engine.id || !arr || !arr.default_engine || engine.id === arr.default_engine) return null
    var name = engine.id === "large-image" ? "Large-image" : (engine.id === "classic" ? "Classic" : String(engine.label || ""))
    if (name === "") return null
    // the reason: the service's (the executor's fragment, lower case), or for a Large-image run under 5.0.2's arrangement
    // 5.0.2's own words; the roomy row's tooltip says it as a sentence, the folded row in 5.0.2's form
    var why = engine.fallback && engine.fallback.text ? String(engine.fallback.text)
            : (engine.id === "large-image" && arr.kind === "two" ? LARGE_IMAGE_REASON : "")
    return why !== "" ? { label: "Engine", value: name, tip: sentenceOf(why), reason: why } : { label: "Engine", value: name }
}
var LARGE_IMAGE_REASON = "this size is beyond the Classic engine on this computer"
// a fragment as a sentence: its first letter capital, a full stop at its end
function sentenceOf(t) {
    var s = String(t || "").trim()
    if (s === "") return ""
    s = s.charAt(0).toUpperCase() + s.slice(1)
    return /[.!?]$/.test(s) ? s : s + "."
}
// The Made with record's optional rows (Description, Halo Reduction (beta), Matched, Lighter setting, Engine; each
// {label, value, tip}) as the panel draws them. Where the panel is roomy each is a row of its own. Where it is short
// (under 600 px of body: 1280 x 800 and smaller) the record holds one line for them, so its actions stay whole above the
// cost band at rest (P4; V19's rule, which folds Protected areas into a count the same way): two or more, or one whose
// value takes more than a line (a description, the lighter setting's words), become one row, "Also", that names the
// one or counts them, with every row's words in its tooltip and accessible name (an Engine row beside any other
// optional row put "Upscale again…" under the band at 1280 x 800, as Halo Reduction beside the lighter setting did).
var RECORD_LONG_ROWS = ["Description", "Lighter setting"]
function recordRowWords(r) {
    var v = String(r.value || ""), t = String(r.reason || r.tip || "")
    // an engine's reason in 5.0.2's form, "Engine: Large-image (this size is beyond the Classic engine on this computer)"
    var w = r.label + ": " + v + (t !== "" ? " (" + t.replace(/[.!?]+$/, "") + ")" : "")
    return /[.!?]$/.test(w) ? w : w + "."
}
function foldRecordRows(rows, roomy) {
    var list = (rows || []).filter(function (r) { return !!r })
    if (roomy || list.length === 0) return list
    var long = list.some(function (r) { return RECORD_LONG_ROWS.indexOf(r.label) >= 0 })
    if (list.length === 1 && !long) return list
    return [{ label: "Also", value: list.length === 1 ? list[0].label : plural(list.length, "detail", "details"),
              tip: list.map(recordRowWords).join(" ") }]
}
// the small-card and small-PC warnings of the images' plans at their scales (/api/inputs scales[s].warnings, codes
// and for a computer whose memory use is not measured yet (v6)
var MACHINE_WARNING_CODES = ["small_card", "small_pc"]
function cardWarnings(images) {
    var out = []
    for (var i = 0; images && i < images.length; ++i) {
        var im = images[i], sc = im && im.scales && im.settings ? im.scales[String(im.settings.scale)] : null
        var ws = listOf(sc ? sc.warnings : null)
        for (var k = 0; k < ws.length; ++k) if (MACHINE_WARNING_CODES.indexOf(ws[k].code) >= 0 && ws[k].message && out.indexOf(ws[k].message) < 0) out.push(String(ws[k].message))
    }
    return out
}
// The service's warning that an image needs more graphics memory than the card has, so part of it may run in shared
// memory and take longer than the time shown, as 5.0.1 runs it (service/runner.py VRAM_SPILL_NOTE: an
// image that fits only by spilling into shared memory runs, as in 5.0.1, with a note that it may take longer). Before a run it is the
// image's plan card's note at its scale (/api/inputs scales[s].vram_note: { on, off }, with and without protected areas,
// as the request carries them); once the image is queued, its job item's notes (the service works the note out again
// for the card the image starts on, and drops it when that card can hold it). Found in the item's notes by the service's
// own head (VRAM_SPILL_HEAD, pinned by tests/test_hunt_fix_ui.py), the same way service/runner.py is_vram_note finds it.
// "" when the service says none.
var SPILL_HEAD = "May run slowly: this image needs about "
function spillNote(img) {
    if (!img) return ""
    var r = img.run
    if (r && r.jobId && ["queued", "preparing", "running", "finishing"].indexOf(r.state) >= 0) {
        var ns = listOf(r.notes)
        for (var i = 0; i < ns.length; ++i) if (String(ns[i]).indexOf(SPILL_HEAD) === 0) return String(ns[i])
        return ""
    }
    // an image no run holds yet (or a start the window holds): its plan card's note; a run done or held by Pause: none
    if (r && r.jobId && !endedRun(r)) return ""
    var st = img.settings || {}
    var sc = img.scales ? img.scales[String(st.scale)] : null
    var v = sc && sc.ok !== false ? sc.vram_note : null
    if (!v) return ""
    var n = st.protectOn && (st.protect || []).length > 0 ? v.on : v.off
    return n ? String(n) : ""
}
// ---------------------------------------------------------------------------------------------- the batch's schedule
// The batch's schedule over the cards that can take work (Session.schedule): each card finishes
// the image it runs (its own end), then the queue goes in order, each image on the card that frees first, for its own
// one-card minutes. v6b:integrate: as the service admits them (service/runner.py _admit,
// memory_spread), a queued image starts only while the planned peaks of the images on the cards and its own fit the
// memory cap; otherwise it waits for one to end, and the images after it wait too. Without a cap, or for an image whose
// peak is not known, the cards alone decide, as before.
// cards: [gpu]; running: [{id, endMs, cards, peak}]; queued (in order): [{id, minutes, peak}]
// -> { at: {id: endMs (0: not known)}, endMs, known, atOnce }
function scheduleOf(cards, running, queued, cap, nowMs) {
    var ids = cards && cards.length ? cards.slice() : [0]
    var lanes = {}, at = {}, known = false, end = nowMs, on = [], start = nowMs, most = 0
    ids.forEach(function (g) { lanes[g] = nowMs })
    function first() { var b = ids[0]; ids.forEach(function (g) { if (lanes[g] < lanes[b]) b = g }); return b }
    ;(running || []).forEach(function (r) {
        at[r.id] = r.endMs; known = true; end = Math.max(end, r.endMs)
        var cs = (r.cards || []).filter(function (c) { return lanes[c] !== undefined })
        if (!cs.length) cs = [first()]
        cs.forEach(function (c) { lanes[c] = Math.max(lanes[c], r.endMs) })
        on.push([r.endMs, Number(r.peak) > 0 ? Number(r.peak) : 0])
    })
    most = on.length
    ;(queued || []).forEach(function (q) {
        var m = Number(q.minutes) > 0 ? Number(q.minutes) : 0, g = first(), t = Math.max(start, lanes[g])
        var pk = Number(q.peak) > 0 ? Number(q.peak) : 0
        if (m) known = true
        if (cap > 0 && pk > 0) {
            while (true) {
                var now = on.filter(function (x) { return x[0] > t }), sum = 0
                now.forEach(function (x) { sum += x[1] })
                if (!now.length || sum + pk <= cap) break
                t = Math.min.apply(null, now.map(function (x) { return x[0] }))
            }
        }
        start = t
        var e = t + m * 60000
        lanes[g] = e
        on.push([e, pk])
        most = Math.max(most, on.filter(function (x) { return x[0] > t }).length)
        at[q.id] = m ? e : 0
        end = Math.max(end, e)
    })
    return { at: at, endMs: end, known: known, atOnce: most }
}
// ---------------------------------------------------------------------------------------------- Resume's answer
// The images Resume could not carry on (/api/resume not_resumed [{job_id, item_id, reason}]): said once, in
// plain words; each row keeps the service's reason as its own message. "" when there are none.
function notResumedWords(list, names) {
    var l = listOf(list)
    if (!l.length) return ""
    if (l.length === 1) {
        var n = names && names[0] ? String(names[0]) : "A paused image"
        var why = String(l[0].reason || "").trim()
        return n + " could not carry on after the pause" + (why !== "" ? ": " + why.charAt(0).toLowerCase() + why.slice(1) : ".")
    }
    return grouped(l.length) + " paused images could not carry on. Each row says why."
}
// the notes of these images, each once
function spillNotes(images) {
    var out = []
    for (var i = 0; images && i < images.length; ++i) { var n = spillNote(images[i]); if (n !== "" && out.indexOf(n) < 0) out.push(n) }
    return out
}
// ---------------------------------------------------------------------------------------------- output facts
function colourName(key) { var k = String(key || "").toLowerCase(); return COLOUR_NAMES[k] || String(key || "") }
// the record's Colour row from the service's output facts (/health output.colour); "" when it has not said
function savedColour(health) {
    var o = health && health.output ? health.output : null
    return o && o.colour ? "Saved in " + colourName(o.colour) : ""
}
// ---------------------------------------------------------------------------------------------- Halo Reduction (beta)
// the scale from which the switch's caveat applies, from the service's listing (/api/controls halo_reduction
function haloCaveatFrom(controls) { return controls && controls.halo_reduction ? figure(controls.halo_reduction.caveat_from_factor) : 0 }
// the switch's one line: unavailable with its reason, mixed with its count, the caveat when a checked image is at its
// scale or above, else what it does
// v6 Turbo: n counts the checked images that can take it; turboOut, the checked Turbo images that can't (the
// service does not run it on Turbo yet): all of them Turbo, its reason; some, the line says they stay off
function haloSentence(listed, onCount, n, top, from, turboOut) {
    var out = Number(turboOut) > 0 ? Number(turboOut) : 0
    if ((n > 0 || out > 0) && !listed) return "This engine can't reduce halos yet."
    if (out > 0 && n === 0) return HALO_TURBO_REASON
    if (out > 0) return "Off for " + plural(out, "Turbo image", "Turbo images") + ": not tested."
    if (listed && onCount > 0 && onCount < n) return "On for " + grouped(onCount) + " of the " + grouped(n) + " checked images."
    if (from > 0 && top >= from) return "May lighten thin dark lines from " + scaleWord(from) + "."
    return "Softens light and dark outlines at edges."
}
function haloTip(from, mixed, n, turboOut) {
    return "Softens bright and dark outlines along edges." + (from > 0 ? " May lighten the sides of thin dark lines at " + scaleWord(from) + "." : "")
           + (mixed ? " A click turns it on for all " + grouped(n) + "." : "") + (Number(turboOut) > 0 ? " " + HALO_TURBO_TIP : "")
}
function movedNote(moved, mode) {
    var name = modeLabel(mode), parts = []
    for (var i = 0; i < moved.length; ++i) {
        if (moved[i].key === "scale") parts.push("Scale set to " + scaleWord(moved[i].to))
        else parts.push("Look set to " + moved[i].to)
    }
    return parts.length ? parts.join(", ") + " for " + name + "." : ""
}
// Why a scale or Look cell can't be used in a mode (disabled with its reason: the design, 5.8).
// Whether the service's planner refuses an image at a scale, in its own words (/api/inputs scales[s]: ok,
// reason): the window never applies a size rule of its own. "" when the plan is fine.
function planRefusal(im, scale) {
    var sc = im && im.scales ? im.scales[String(scale)] : null
    if (!sc || sc.ok !== false) return ""
    return String(sc.reason || (scaleWord(scale) + " is too large for this image."))
}
function refusingCount(images, scale) {
    var n = 0
    for (var i = 0; images && i < images.length; ++i) if (planRefusal(images[i], scale) !== "") ++n
    return n
}
// A refused size that only 5.0.2's processor check could lift (/api/inputs scales[s].probe, code probe_needed, or
// probe_reading while the engine's runtime is read; v6b:integrate-fix): the service's note says so after its
// refusal, the window asks for the check once the person chooses the size, and the size stays choosable. null otherwise.
function checkCanLift(im, scale) {
    var sc = im && im.scales ? im.scales[String(scale)] : null
    return sc && sc.ok === false && sc.probe && (sc.probe.code === "probe_needed" || sc.probe.code === "probe_reading") ? sc.probe : null
}
// A scale cell is disabled only when the mode can't make it or no checked image can take it; when
// some can, it stays choosable and the images that can't say so on their rows ("Too large for 4×", with Use 2×).
// A size the processor check could lift is never the reason a cell is disabled: choosing it asks for the check.
function scaleReason(scale, mode, rules, checkedImages) {
    if (mode !== "standard" && rules.maxScale > 0 && scale > rules.maxScale)
        return mode === "turbo" ? ownScaleWords(mode, rules) : scaleWord(scale) + " and above are Redux only."
    var n = checkedImages ? checkedImages.length : 0
    var over = refusingCount((checkedImages || []).filter(function (im) { return !checkCanLift(im, scale) }), scale)
    if (n === 0 || over < n) return ""
    if (n === 1) return planRefusal(checkedImages[0], scale)
    return scaleWord(scale) + " is too large for all " + grouped(n) + " checked images."
}
// The line under the scales that says, in place, which scales the checked images can't take:
// "4× would be too large for 3 of 12. 6× and 8× would be too large for all 12." Empty when every scale fits every image.
function scaleLimitLine(images, mode, rules) {
    var n = images ? images.length : 0
    if (n === 0) return ""
    var all = [], some = []
    // the scales the service planned for these images (their /api/inputs scales), each with its own answer
    var list = scalesSaid(null, null, images)
    for (var i = 0; i < list.length; ++i) {
        var sc = list[i]
        if (mode !== "standard" && rules.maxScale > 0 && sc > rules.maxScale) continue
        var k = refusingCount(images, sc)
        if (k === 0) continue
        if (k === n) all.push(sc); else some.push([sc, k])
    }
    var words = function (list) { var w = list.map(scaleWord); return w.length === 1 ? w[0] : w.slice(0, -1).join(", ") + " and " + w[w.length - 1] }
    var parts = []
    // v5: "would be", since it names what each scale would do, not what the images are set to
    some.forEach(function (p) { parts.push(scaleWord(p[0]) + " would be too large for " + grouped(p[1]) + " of " + grouped(n) + ".") })
    if (all.length) parts.push(words(all) + " would be too large for " + (n === 1 ? "this image." : "all " + grouped(n) + "."))
    return parts.join(" ")
}
function lookReason(look, mode, rules) {
    // a mode whose Looks the service has not said refuses none (the service's own refusal stands at Start)
    if (mode !== "standard" && rules.looks.length > 0 && rules.looks.indexOf(look) < 0) {
        // Turbo's own Looks (Bolt makes Light, so Light is not "Redux only"), the service's words for it
        // (turbo_recipe.REFUSALS 'look': "Turbo works at Default only. ...")
        if (mode === "turbo") return modeLabel(mode) + " works at " + andList(rules.looks) + " only."
        var off = LOOK_ORDER.filter(function (l) { return rules.looks.indexOf(l) < 0 })
        return off.slice(0, -1).join(", ") + (off.length > 1 ? " and " : "") + off[off.length - 1] + " are Redux only."
    }
    return ""
}

// ---------------------------------------------------------------------------------------------- Mixed
// The shared value of a setting across the images the panel edits, or null when they differ ("Mixed").
// Creativity, Resemblance and Restoration compare each image's effective value (its Look's unless Custom): Default,
// Light and Strong checked together are Mixed on all three sliders.
function shared(list, key) {
    if (!list || list.length === 0) return null
    var val = function (im) { return LOOK_KEYS.indexOf(key) >= 0 ? effectiveValue(im.settings, key) : im.settings[key] }
    var first = JSON.stringify(val(list[0]))
    for (var i = 1; i < list.length; ++i) if (JSON.stringify(val(list[i])) !== first) return null
    return val(list[0])
}
// The mode a person chose for an image: an image that runs in Redux because it is too large for Bolt keeps Bolt as
// its choice (the limit is said on its row; the mode list and header still show the choice)
function chosenMode(im) { return im.limit && im.limitMode ? im.limitMode : im.settings.mode }
function sharedMode(list) {
    if (!list || list.length === 0) return null
    var f = chosenMode(list[0])
    for (var i = 1; i < list.length; ++i) if (chosenMode(list[i]) !== f) return null
    return f
}
function sharedLook(list) {
    if (!list || list.length === 0) return null
    var f = lookShown(list[0].settings)
    for (var i = 1; i < list.length; ++i) if (lookShown(list[i].settings) !== f) return null
    return f
}

// ---------------------------------------------------------------------------------------------- time
function durationWords(minutes) {
    if (minutes === null || minutes === undefined || !(minutes >= 0)) return ""
    var s = Math.round(minutes * 60)
    if (s < 60) return "about " + Math.max(10, Math.round(s / 10) * 10) + " s"
    var m = Math.round(minutes)
    if (m < 60) return "about " + m + " min"
    var h = Math.floor(m / 60), r = m - h * 60
    if (h >= 3) r = Math.round(r / 5) * 5
    if (r === 60) { h += 1; r = 0 }
    return "about " + h + " h" + (r > 0 ? " " + r + " min" : "")
}
function capital(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : s }
var DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
// A clock time rounded to the nearest minute, one rule for every clock the window says (v2 truncated, so a
// finish at 12:41:57 read 12:41 in the close prompt and 12:42 a second later in the band)
function toMinute(d) { return new Date(Math.round(d.getTime() / 60000) * 60000) }
function clockOnly(d, h24) {
    d = toMinute(d)
    var h = d.getHours(), m = d.getMinutes()
    var mm = (m < 10 ? "0" : "") + m
    if (h24) return (h < 10 ? "0" : "") + h + ":" + mm
    var ap = h < 12 ? "am" : "pm", h12 = h % 12 === 0 ? 12 : h % 12
    return h12 + ":" + mm + " " + ap
}
// A clock time with its day once it passes midnight ("1:25 am tomorrow"), the weekday beyond that.
function clockWords(d, now, h24) {
    d = toMinute(d)
    var t = clockOnly(d, h24)
    var a = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
    var b = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
    var days = Math.round((b - a) / 86400000)
    if (days <= 0) return t
    if (days === 1) return t + " tomorrow"
    return DAYS[d.getDay()] + " " + t
}
// a time that has passed, to the minute, never rounded as an estimate is ("took 3 h 30 min" for 12,660 s, the
// estimate's 5-minute rounding on a past fact)
function pastWords(seconds) {
    if (!(seconds >= 0)) return ""
    if (seconds < 60) return Math.max(1, Math.round(seconds)) + " s"
    var m = Math.round(seconds / 60)
    if (m < 60) return m + " min"
    var h = Math.floor(m / 60), r = m - h * 60
    return h + " h" + (r > 0 ? " " + r + " min" : "")
}
function tookWords(seconds) {
    if (!(seconds >= 0)) return ""
    return "Took " + pastWords(seconds)
}

// ---------------------------------------------------------------------------------------------- status
var STAGE_WORDS = { structure: "building structure", detail: "adding detail", finish: "saving" }
// Two words for two things (one word per concept): a "pass" is one of the engine's two
// passes inside a part (building structure, then adding detail; the live answer's pass_index of passes); a "part" is
// one of the service's steps an image is made in (a 4× image in two: run.stage of run.stages, which the service's own
// messages call "pass"). The service pauses between parts, so Pause speaks of parts. An image made in one part says
// its pass ("Adding detail, pass 2 of 2") and its bar has no tick, since the live answer gives no split between the
// two passes; an image made in more parts says its part ("Adding detail, part 1 of 2") and its bar's tick is where
// that part ends by the plan's minutes, as the service counts progress.
function passWords(live, item) {
    var multi = item && item.stages > 1
    var w = live && live.pass ? (live.pass === "structure" ? "Building structure" : "Adding detail") : "Upscaling"
    if (multi) return w + ", part " + ((item.stage || 0) + 1) + " of " + item.stages
    if (live && live.pass) return w + ", pass " + (live.pass_index || 1) + " of " + (live.passes || 1)
    return w
}
// where the part an image is in ends, as a share of its whole progress (service/runner.py: progress is (the parts
// done + this part's share) of the plan's minutes, times 0.99); -1 for an image made in one part or with no minutes
function partTick(run) {
    var m = run && run.partMinutes
    if (!m || m.length < 2) return -1
    var total = 0
    for (var i = 0; i < m.length; ++i) total += m[i]
    if (!(total > 0)) return -1
    var k = Math.max(0, Math.min(m.length - 2, run.stage || 0)), done = 0
    for (var j = 0; j <= k; ++j) done += m[j]
    return Math.round(done / total * 0.99 * 10000) / 10000
}
// the service's "Paused after pass k of n" (its parts) in the window's word for them
function pauseWords(message) {
    var m = String(message || "").match(/after pass (\d+) of (\d+)/)
    return m ? "after part " + m[1] + " of " + m[2] : ""
}
// the row's stage in the status row's own words, from the same field (v4's row guessed "adding detail" with no live
// answer while the status row said "Upscaling"); an image made in parts names its part
function cellPass(live, run) {
    if (run && run.stages > 1) return "part " + ((run.stage || 0) + 1) + " of " + run.stages + ","
    return live && live.pass ? (live.pass === "structure" ? "building structure" : "adding detail") : "upscaling"
}
function gpuWord(cards) {
    if (!cards || cards.length === 0) return ""
    if (cards.length > 1) return "GPU " + cards.map(function (c) { return c + 1 }).join(" + ")
    return "GPU " + (cards[0] + 1)
}
function ordinal(n) { var s = ["th", "st", "nd", "rd"], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]) }
// The kind of a failure, from the code the service sends with it (error.code, service/ui_facts.py FAILURE_CODES; v6
// drive, else "other". Never read from the sentence's words (the check found nine of ten sentences classed wrong that
// way: every system-memory failure called graphics memory, an output folder named "Full res" called a full drive). A
// failure with no code (an older service, a recording) is "other", and its sentence is the service's own.
var FAILURE_CAUSES = { gpu_oom: "oom", ram_oom: "ram", disk_full: "disk" }
function failureCode(item) { return String((item && item.error && item.error.code) || "") }
function failureCause(item) { return FAILURE_CAUSES[failureCode(item)] || "other" }
// The status cell for one image: { status, word, measure, sentence, kind, progress, passBoundary, editable }
function statusOf(img, live, now, h24) {
    var r = img.run
    if (img.refused) return { status: "cantUse", word: "", measure: "", sentence: img.refused, editable: false }
    // an Undo of Remove adding the file back: it waits for the service to name it again (Session.putBack)
    if (img.restoring) return { status: "waiting", word: "Adding back", measure: "", sentence: "Adding the image back to the list.", editable: false }
    // the chosen mode's limit and a refused start are said only for an image no run holds (a Bolt-refused image kept "Over
    // 9.4 MP: runs in Redux" while it ran, after it was done and when it failed, so it counted as Ready, stayed editable
    // and lost its run's menu and recoveries); a run's own state comes first, and limitMode stays on the image
    if (!r) return idleStatus(img)
    // a start the service refused for an image whose last run ended (failed, stopped, taken out of the batch) is the
    // newest fact about it, so it is said before that run's state (such a row kept "Failed: out of memory", "Stopped at
    // detail 40 %" or a bare "Not started" while the refusal was only in the toast and Activity); it is cleared when
    // the image is changed or started, and a run held by Pause is never started again (Resume carries it on)
    if (img.startRefused && endedRun(r)) return { status: "notStarted", word: refusedWord(img.startRefusedCode), measure: "", sentence: img.startRefused, editable: true,
                                                  code: String(img.startRefusedCode || "") }
    // the planner's refusal of the image's own settings, likewise only once its run has ended (a queued image whose edit
    // the service refused read "Too large for 4x" while queued, running and done, stayed editable and lost its run's
    // menu, while its run made the picture at the old settings)
    if (img.tooLarge && endedRun(r)) return { status: "tooLarge", word: "Too large for " + scaleWord(img.settings.scale), measure: "",
                                              sentence: img.tooLarge, editable: true }
    return runStatus(img, r, live)
}
// a run that ended without a result it carries on from: failed, stopped or taken out of the batch (not held by Pause)
function endedRun(r) { return !!r && ["failed", "cancelled", "stopped"].indexOf(r.state) >= 0 && !isPausedRun(r) }
// an image no run holds: its limit, a start the service refused (the service's own sentence, until the image is
// changed or started), its size refusal, or Ready
function idleStatus(img) {
    if (img.startRefused) return { status: "notStarted", word: refusedWord(img.startRefusedCode), measure: "", sentence: img.startRefused, editable: true,
                                   code: String(img.startRefusedCode || "") }
    if (img.limit) {
        // refused for this computer's memory, not for its size (the service's reason, 1.3 B): no size figure is said
        var lr = refusalOf(img, img.limitMode || "fast")
        var why = img.limitReason || (lr ? lr.reason : "")
        if (why === "memory") return { status: "limit", word: MEMORY_STAYS_SHORT, measure: "", sentence: memoryStays(img.limitMode), editable: true }
        // neither mode fits it at this scale here: Redux's own answer when the window has it (its scale's sentence), else
        // 5.0.1's words, which never say it runs in Redux
        if (why === "memory_all") return img.tooLarge ? { status: "tooLarge", word: "Too large for " + scaleWord(img.settings.scale), measure: "", sentence: img.tooLarge, editable: true }
                                                      : { status: "limit", word: memoryAllShort(img.limitMode), measure: "", sentence: memoryAll(img.limitMode), editable: true }
        return { status: "limit", word: img.limit, measure: "", sentence: img.limitSentence || img.limit, editable: true }
    }
    if (img.tooLarge) return { status: "tooLarge", word: "Too large for " + scaleWord(img.settings.scale), measure: "",
                               sentence: img.tooLarge, editable: true }
    // the service's spill warning in the row's tooltip and accessible name, after its word
    var sp = spillNote(img)
    return { status: "ready", word: "", measure: "", sentence: sp !== "" ? "Ready. " + sp : "", editable: true }
}
// an image a run holds: the run's own state, as the service gives it
function runStatus(img, r, live) {
    var st = r.state
    if (st === "queued" && r.held) return { status: "waiting", word: r.held, measure: "", sentence: r.held + ".", editable: true }
    // held by the service for 5.0.2's processor check, or while the Large-image engine reads its runtime: the service's
    // own sentence, with its upper bound (a batch started while the check ran sat at "Queued, 1st" with no reason)
    var cw = checkWait(r)
    if (st === "queued" && cw !== "") return { status: "waiting", word: cw, shortWord: "Waiting for a check", measure: "",
                                               sentence: String(r.message), editable: true }
    if (st === "queued") {
        var qs = spillNote(img)
        return { status: "queued", word: "", measure: r.queuePlace > 0 ? ordinal(r.queuePlace) : "", sentence: qs !== "" ? "Queued. " + qs : "", editable: true }
    }
    if (st === "preparing") return { status: "starting", word: "", measure: "", sentence: "", editable: false }
    if (st === "running") {
        var pct = Math.round((r.progress || 0) * 100)
        var lv = live || null
        var full = gpuWord(r.cards) + ", " + cellPass(lv, r) + " " + pct + " %"
        return { status: "working", word: gpuWord(r.cards) || "Upscaling", measure: cellPass(lv, r) + " " + pct + " %",
                 sentence: capital(full), progress: r.progress || 0,
                 passBoundary: partTick(r), editable: false }
    }
    if (st === "finishing") return { status: "saving", word: "", measure: r.savingMb ? grouped(r.savingMb) + " MB" : "", sentence: "Saving the result.",
                                     progress: 1, editable: false }
    if (st === "done") return { status: "done", word: "", measure: "", sentence: "", editable: false }
    if (st === "failed") {
        var cause = failureCause(r)
        // the deck's short cell words by the service's code; the sentence is the service's own (failureSentence)
        var cell = cause === "oom" || cause === "ram" ? "Out of memory" : (cause === "disk" ? "Drive full" : "Failed")
        var where = r.cards && r.cards.length ? " on " + gpuWord(r.cards) : ""
        // the deck's form, the Status filter's word first: "Failed: out of memory on GPU 2"
        // the cell's room (196 px) takes the cause; the card is in the status row's sentence and the cell's tooltip
        var said = cause === "other" ? "Failed" : "Failed: " + cell.charAt(0).toLowerCase() + cell.slice(1)
        return { status: "failed", word: said, shortWord: said, where: where, measure: "", sentence: failureSentence(r), editable: true, cause: cause,
                 code: failureCode(r) }
    }
    // with its finished passes and its own settings, and Resume carries it on
    if (isPausedRun(r)) {
        var pm = pauseWords(r.message)
        return { status: "paused", word: "Paused", measure: pm, sentence: pm !== "" ? "Paused " + pm + "." : "Paused.", editable: false }
    }
    if (st === "cancelled" || st === "stopped") {
        if ((r.progress || 0) > 0.001) return { status: "stopped", word: "", measure: "detail " + Math.round(r.progress * 100) + " %",
                                                 sentence: "Stopped at detail " + Math.round(r.progress * 100) + " %.", editable: true }
        return { status: "notStarted", word: "Not started", measure: "", sentence: "", editable: true }
    }
    if (st === "interrupted") return { status: "resume", word: "", measure: "detail " + Math.round((r.progress || 0) * 100) + " %",
                                       sentence: "Will resume at detail " + Math.round((r.progress || 0) * 100) + " %.", editable: false }
    return { status: "ready", word: "", measure: "", sentence: "", editable: true }
}
// The order of two of the service's times (ISO text, with or without an offset): parsed, so a daylight-saving change does
// not misorder them (Upscale again compared the text); text order only where either cannot be read; "" is earliest
function timeOrder(a, b) {
    var sa = String(a || ""), sb = String(b || "")
    if (sa === sb) return 0
    if (sa === "") return -1
    if (sb === "") return 1
    var ta = Date.parse(sa), tb = Date.parse(sb)
    if (isFinite(ta) && isFinite(tb) && ta !== tb) return ta < tb ? -1 : 1
    return sa < sb ? -1 : (sa > sb ? 1 : 0)
}
// Preferences' settings that are the service's (/api/settings), by the dialog's names, and which of them a Save changes:
// only those are posted, and Graphics memory on its own, as the service refuses a memory change while images or
// previews run and refuses the whole request with it. saved: the dialog's values when it opened (all are sent without).
var SERVICE_PREFS = [["notify", "notify"], ["holdSleep", "hold_sleep"], ["matchEarlier", "match_earlier"], ["split", "split"]]
function prefsChanges(draft, saved) {
    var body = {}
    SERVICE_PREFS.forEach(function (k) { if (!saved || draft[k[0]] !== saved[k[0]]) body[k[1]] = draft[k[0]] })
    var memory = draft.memoryProfile && (!saved || draft.memoryProfile !== saved.memoryProfile) ? draft.memoryProfile : null
    return { body: body, memory: memory }
}
var MEMORY_LABELS = { auto: "Auto", reference: "Original settings", balanced: "Use less memory" }
function memoryLabel(p) { return MEMORY_LABELS[p] || String(p || "") }
// The Stop batch question's words: what happens to each kind of image in the batch and what of their
// work is lost, in the service's terms (Stop batch cancels them, service/runner.py cancel_job, and their work folder
// goes, finished parts included); the images Pause holds after a part too
function stopWords(onCards, waiting, held) {
    var w = ["Finished images stay."]
    if (onCards) w.push(onCards === 1 ? "The image in progress stops and is ready again. Its work so far is not kept."
                                      : "The " + onCards + " images in progress stop and are ready again. Their work so far is not kept.")
    if (held) w.push(held === 1 ? "The paused image stops and is ready again. Its finished parts are not kept."
                                : "The " + held + " paused images stop and are ready again. Their finished parts are not kept.")
    if (waiting) w.push(plural(waiting, "queued image stays", "queued images stay") + " in the list, not started.")
    return w.join(" ")
}
// The words of a start once the service has answered every settings group: the images it took, then how many it
// refused and each refusal's own sentence once; a start refused whole says the service's sentences alone
// The row's word for a start the service refused, by the refusal's code (never by its words, one rule): the
// reason in a few words, so the row still says why once the toast has gone; the service's whole sentence is the row's
// tooltip and Activity's line. A code with no word of its own reads "Not started".
var REFUSED_WORDS = { bad_output_dir: "Not started: can't save", plan_refused: "Not started: too large",
                      timeout: "Not started: no answer", unreachable: "Not started: no answer", not_connected: "Not started: no answer",
                      request_failed: "Not started: no answer" }
function refusedWord(code) { return REFUSED_WORDS[String(code || "")] || "Not started" }
// A long folder said short in a toast: its drive (or server and share) and its last two folders around an
// ellipsis, "<drive>\…\folder-locked\Enhanced"; one of 60 characters or fewer as it is. The whole path stays in the row's
// sentence and in Activity.
function shortPath(p) {
    var s = String(p || "")
    var parts = s.split(/[\\/]/), head = /^[\\/]{2}/.test(s) ? 4 : 1
    if (s.length <= 60 || parts.length <= head + 2) return s
    return parts.slice(0, head).join("\\") + "\\…\\" + parts.slice(-2).join("\\")
}
// a start's refusals for its toast: the folder each was posted with ({ dir }) said short in its sentence, where it is
function shortRefusals(refusals) {
    return listOf(refusals).map(function (r) {
        var d = r && r.dir ? String(r.dir) : ""
        return d !== "" && String(r.message || "").indexOf(d) >= 0 ? Object.assign({}, r, { message: String(r.message).split(d).join(shortPath(d)) }) : r
    })
}
// waiting: the images held because the engine did not answer the start, which start when it answers
function startWords(taken, refusals, waiting) {
    var msgs = [], n = 0
    for (var i = 0; refusals && i < refusals.length; ++i) {
        n += (refusals[i].ids || []).length
        var m = String(refusals[i].message || "")
        if (m !== "" && msgs.indexOf(m) < 0) msgs.push(m)
    }
    var parts = []
    if (taken > 0) parts.push("Upscaling " + plural(taken, "image", "images") + ".")
    if (waiting > 0) parts.push(plural(waiting, "image waits", "images wait") + " for the engine.")
    if (n > 0 && parts.length) parts.push(grouped(n) + " could not start.")
    if (msgs.length) parts.push(msgs.join(" "))
    return parts.join(" ")
}
// A request the service never answered: the window could not reach it, or it did not answer in time
// (Service.qml errorFor and request: status 0). Any answer, a refusal or a server error included, is the service's.
// A dropped file's path from its address, as Qt gives it (QUrl.fromLocalFile): file:///<drive>:/... for a drive, and
// file://<server>/<share>/... for a share by its name (only the first form was read, so a render dragged from a
// share opened by its name was posted as "file:" + its path and not added); the address's escapes (%20, %23, %25) decoded
function localPathOf(url) {
    var u = String(url || "")
    if (/^file:\/\/\//i.test(u)) return decodeURIComponent(u.slice(8)).replace(/\//g, "\\")
    if (/^file:\/\//i.test(u)) return "\\\\" + decodeURIComponent(u.slice(7)).replace(/\//g, "\\")
    return decodeURIComponent(u).replace(/\//g, "\\")
}
// a held start's row word while the engine does not answer (the cost band's Ae.say.engineWaiting)
var ENGINE_WAIT = "Waiting for the engine"
var TRANSPORT_CODES = ["timeout", "unreachable", "not_connected", "request_failed"]
function isTransport(err) { return !!err && !(Number(err.status) > 0) && TRANSPORT_CODES.indexOf(String(err.code || "")) >= 0 }
// the cell's word for a queued image the service holds for its processor check (service/bxf_probe.py PROBE_PREFIX, every
// such row's message starts with it) or for the engine's runtime read (PROBE_READING); "" otherwise
var CHECK_PREFIX = "Waiting for the processor check"
var READING_WAIT = "Waiting for the Large-image engine to read its runtime."
function checkWait(r) {
    var m = String((r && r.message) || "")
    if (m.indexOf(CHECK_PREFIX) === 0) return CHECK_PREFIX
    if (m === READING_WAIT) return "Waiting for the engine"
    return ""
}
function isPausedRun(r) { return !!r && r.state === "stopped" && /^Paused after pass/.test(String(r.message || "")) }
// The status sentence of a failed image: the service's own (error.text, else the item's message), with its advice, its
// figures and its part ("in pass 2 of 2") as the service says them (the window's own sentences dropped them and named
// a pass the service never sent)
function failureSentence(r) {
    var m = r && r.error && r.error.text ? String(r.error.text) : String((r && r.message) || "")
    return m !== "" ? m : "The image did not finish."
}

// ---------------------------------------------------------------------------------------------- names
// The service's own rule (service/images.py output_candidates): <stem>_cu<F>x<suffix><ext>, then _2, _3 ...
function resultName(name, scale, mode, fmt, taken) {
    var stem = String(name).replace(/\.[^.]+$/, "")
    var base = stem + "_cu" + scale + "x" + (MODE_SUFFIX[mode] || ""), ext = FORMAT_EXT[fmt] || ".png"
    var n = base + ext, k = 2
    while (taken && taken[n.toLowerCase()]) { n = base + "_" + k + ext; ++k }
    return n
}
function suffixNote(name) { var m = String(name).match(/(_cu\d+x[^.]*\.[a-z]+)$/i); return m ? m[1] : name }

// ---------------------------------------------------------------------------------------------- the commit and cost band
function commitWords(n, scale, mode, running) {
    if (n <= 0) return "Upscale"
    var w = "Upscale " + (running ? grouped(n) + " more " + (n === 1 ? "image" : "images") : plural(n, "image", "images"))
    if (mode && mode !== "standard") w += " in " + modeLabel(mode)
    if (scale) w += " at " + scaleWord(scale)
    return w
}
