import QtQuick
import "logic.js" as L

// The workspace's one model: every image with its own settings from the moment it is added, the
// viewed image and the checked scope, the undo stack, the batch and the engine, read from the service (or from a demo
// fixture through the same client). The screens bind to it and call it; nothing here draws.
//   Scope: the checked images are what the panel edits and the commit counts; the viewed image is what the
//   canvas shows. The panel edits only checked images that have not started (ready, queued, failed, stopped).
//   Undo: a change records the ids it touched and their settings before and after, when it is made. Its
//   Undo restores exactly those, whatever is viewed or checked later; an image that started meanwhile is named.
//   The checking hold: while the engine checks Bolt's (or Turbo's) files, no request that
//   resolves to that mode is sent by any route; held images wait in the window and go once the files are checked.
QtObject {
    id: s
    property var service: null
    property var prefs: null                // Main's Settings (the state folder's preferences.ini)
    property var presetStore: null          // the host's presets (workspaceBridge): Undo of a removed preset saves it again
    property var host: null                 // hostBridge (engine start, logs) or null
    // ------------------------------------------------------------------ what the service says
    property var health: null
    property var controls: null
    // the service's control facts replace the drawn fallback (L.useControls); each image that has not started and
    // follows a Look takes that Look's values as the service gives them, so the sliders and Mixed read the service's
    onControlsChanged: {
        if (!L.useControls(controls)) return
        var list = images.slice()
        for (var i = 0; i < list.length; ++i) {
            if (list[i].settings.custom || !notStarted(list[i])) continue
            var im = Object.assign({}, list[i]); im.settings = L.withLook(im.settings, im.settings.look); list[i] = im
        }
        images = list
        refreshEstimate()
    }
    // whether the service takes Halo Reduction (beta): its /api/controls lists halo_reduction (the
    // service parameter and the finish node are the build script's, v6b:integrate). Until it does, a request never
    // carries it (the service refuses settings it does not know) and the switch says why it can't be used.
    readonly property bool haloAdvertised: !!(controls && controls.halo_reduction)
    // the one rule for "this image runs with Halo Reduction (beta)": its setting is on and the service
    // lists it. The request (requestFor), the job grouping, the estimate, the panel's switch, the table's and the
    // queue's rows, the Upscale dialog, the band's tooltip and the preset sentence all read it, as every surface reads
    // destinationOf for where a result goes. The stored setting is kept as the person chose it (it comes back to life
    // when the service lists it), and settingsKey keeps it, so a change of it alone is still an edit with an Undo.
    // v6 Turbo (turbo:qa-fix): on a Turbo image it runs only once the service says so (/health engine.turbo.halo,
    // its own row PT3-H); until then the service withholds it, so every surface says Off for that image and the request
    // does not carry it
    readonly property bool turboHalo: rulesTurbo.halo === true
    function haloOn(im) { return L.haloRuns(im ? im.settings : null, haloAdvertised, turboHalo) }
    // whether the switch can turn it on for this image at all (Turbo's images, not until the service runs it on Turbo)
    function haloTakes(im) { return !!im && L.haloTakes(im.settings.mode, haloAdvertised, turboHalo) }
    function haloRunsFor(settings) { return L.haloRuns(settings, haloAdvertised, turboHalo) }
    function requestFor(settings) { return L.requestOf(settings, haloAdvertised, turboHalo) }
    function requestOf(im) { return requestFor(im.settings) }
    property var serviceSettings: null
    property var live: ({})                 // "jobId/itemId" -> the live answer's item
    property var estimate: null
    property string estimateKey: ""
    property bool healthSeen: false
    property bool lostEngine: false
    property real lostSince: 0
    property int restartAttempt: 0
    // ------------------------------------------------------------------ the workspace
    property var images: []
    // 5.0.2's processor check, reachable from the window (v6b:integrate-fix): the sizes it was asked for (image id and
    // scale), and what the service's planner counts for the Large-image engine (/health limits.plans_key)
    property var checksAsked: ({})
    property string plansKey: ""
    onImagesChanged: askChecks()
    property string viewedId: ""
    property var checked: ({})
    property var undoStack: []
    property var redoStack: []
    // the starts the window holds ([{ media_ids, settings, output_dir, redux_dir, draft_dir, beside, body, tries }]: a mode's
    // files being checked, the engine not answering) and queued images' new settings waiting for a mode's files ([{ items,
    // settings }]); releaseHeld sends them
    property var held: []
    // the images whose settings the person changed while their start was held by the window or not yet answered by the
    // service (image id: true). Such a start goes with its rows' settings (releaseHeld), and the answer that first gives the
    // image its job keeps the person's settings and sends them for that job when they are not what it was made from
    // (mergeJobInto), so the change is never lost
    property var editsWaiting: ({})
    property var startsAwaiting: ({})       // image id: how many posts of a start naming it wait for the service's answer
    property bool restoredOnce: false
    property int restoredCount: 0
    // ------------------------------------------------------------------ the batch
    property var batchIds: []               // the images in the current or last batch
    property real batchStarted: 0
    property bool pausing: false
    property bool stopping: false
    property var lastSummary: null          // { done, failed, finished: ms, tookS }
    property var activity: []               // [{ time, kind, text, technical }]
    property var masks: ({})                // image id -> { url, key }: the engine's protected-areas mask
    property var movedNote: null            // { text, depth }: what the last mode change moved, until anything else changes
    property bool scaleLineShown: true      // the panel's scale line is on screen to say it (Panel binds this)
    // image id -> "jobId/itemId": the version a person chose in Compare; Save copies
    // takes it, its table row says Chosen; kept with the state folder's preferences
    property var chosenVersions: ({})
    function chooseVersion(id, key) {
        var m = Object.assign({}, chosenVersions)
        m[id] = key
        chosenVersions = m
        if (prefs && !service.fixtureMode) prefs.setValue("chosenVersions", m)
        var im = byId[id]
        announce("Chosen: " + (im ? im.name : "the version"), false)
    }
    function chosenVersion(im) {
        var vs = im && im.versions ? im.versions : []
        var key = im ? chosenVersions[im.id] : ""
        for (var i = 0; key && i < vs.length; ++i) if (vs[i].jobId + "/" + vs[i].itemId === key) return vs[i]
        return vs.length ? vs[vs.length - 1] : null
    }
    // ------------------------------------------------------------------ clock (injectable for captures)
    property real nowMs: Date.now()
    property real fixtureOffset: 0
    property bool clock24: false
    readonly property var now: new Date(nowMs)
    signal notice(string text, string actionText, int undoDepth)
    signal announce(string text, bool assertive)

    // ================================================================== derived
    readonly property var byId: { var m = {}; for (var i = 0; i < images.length; ++i) m[images[i].id] = images[i]; return m }
    readonly property var viewed: byId[viewedId] || null
    readonly property var checkedImages: images.filter(function (im) { return !!checked[im.id] })
    readonly property var editableChecked: checkedImages.filter(function (im) { return isEditable(im) })
    readonly property var lockedChecked: checkedImages.filter(function (im) { return !isEditable(im) })
    readonly property var readyChecked: checkedImages.filter(function (im) { return isReadyToStart(im) })
    readonly property int checkedCount: checkedImages.length
    readonly property bool hasImages: images.length > 0
    readonly property var activeImages: images.filter(function (im) { return im.run && ["queued", "preparing", "running", "finishing"].indexOf(im.run.state) >= 0 })
    // a paused batch whose last images are held by Pause (none queued) is still a batch: its band keeps Resume
    // (found with that reason, which must not call those images done)
    // ... and while a resume waits for the jobs answer after it (resuming)
    readonly property bool running: activeImages.length > 0 || stopping || resuming || (paused && images.some(function (im) { return L.isPausedRun(im.run) }))
    readonly property bool paused: !!(health && health.engine && health.engine.paused && health.engine.paused.paused)
    readonly property var rulesFast: L.modeRules("fast", health)
    readonly property var rulesTurbo: L.modeRules("turbo", health)
    readonly property var rulesRedux: L.modeRules("standard", health)
    function rulesOf(mode) { return mode === "fast" ? rulesFast : (mode === "turbo" ? rulesTurbo : rulesRedux) }
    // the limits the controls draw for these images ({mode, rules}; L.limitsOf): their shared chosen mode's, else
    // Redux's when any runs in Redux, else the union of their modes' (Bolt and Turbo checked together), never the first
    // image's for all. The panel's cells and the Look menu's reasons read it.
    function limitsFor(list) {
        var shared = L.sharedMode(list || [])
        if (shared) return { mode: shared, rules: rulesOf(shared) }
        return L.limitsOf((list || []).map(function (im) { return im.settings.mode }), rulesOf)
    }
    readonly property bool engineReady: !!(health && health.engine && health.engine.ready === true) && !lostEngine
    // The engine is starting ("Not answering yet", 5.5 "Launch"): the
    // service answers and the restored workspace is there at once, while the engine's cards are not ready yet. The
    // commit stays live; a batch started now waits for the engine. Its seconds count from when the window first saw it.
    // only while the service is still checking the engine (/health checking): an engine with a problem is not
    // "starting", and a machine whose every card failed says so instead (allCardsFailed)
    readonly property bool allCardsFailed: workers.length > 0 && workers.every(function (w) { return w.state === "failed" })
    readonly property bool engineStarting: healthSeen && !lostEngine && !!(health && health.engine) && health.engine.ready !== true
                                           && health.checking === true && !allCardsFailed
    property real engineStartMs: 0
    // service records a successful start), else unknown and left false; writable, as fixtures and probes set it
    property bool firstStart: false
    function firstStartOf(h) {
        var st = h && h.engine && h.engine.start ? h.engine.start : null
        return st && typeof st.first_start === "boolean" ? st.first_start : undefined
    }
    onEngineStartingChanged: if (engineStarting && engineStartMs === 0) engineStartMs = nowMs
    readonly property var workers: health && health.engine && health.engine.workers ? health.engine.workers : []
    readonly property var failedCards: workers.filter(function (w) { return w.state === "failed" })
    // how many cards the machine has (is this a two-card machine: the status row's and band's card words) ...
    readonly property int cardCount: workers.length
    // ... and how many can take work now, which is what every time is divided over (v3 divided a batch by both
    // cards while GPU 1 was off and promised about half the real time). A card that failed to start
    // takes none until it starts again; one that is ready, working, starting, or stopped while idle (the service starts
    // it again for the next image; service/runner.py _dispatch) does.
    readonly property var workingCards: workers.filter(function (w) { return w.state !== "failed" })
    // Whether the service is still trying a card that failed to start (/health engine.workers[i]: retrying,
    // start_failures, retry_limit; service/workers.py retry_info), the one test the status row and the cost band
    // read. The service tries again by itself with no limit (retry_limit null), so no count "of 3" is said ("Trying
    // again": "Retry" is a Never word). An answer
    // without the fields (an older service, a recording) is unknown, and the card is said as off.
    function cardRetry(w) {
        return { retrying: !!w && w.state === "failed" && w.retrying === true, failures: Number(w && w.start_failures) || 0,
                 limit: Number(w && w.retry_limit) || 0 }
    }
    readonly property int workingCount: workers.length ? Math.max(1, workingCards.length) : 1

    function isEditable(im) { return L.statusOf(im, null).editable === true && !im.refused && !im.restoring }
    // an image no run holds: never started, or its run ended without a result it carries on from (failed, stopped,
    // cancelled); its settings are the person's to change and the chosen mode is fitted to it (fitChosen)
    function notStarted(im) {
        if (im.refused || im.restoring || L.isPausedRun(im.run)) return false
        return !im.run || ["failed", "cancelled", "stopped"].indexOf(im.run.state) >= 0
    }
    function isReadyToStart(im) {
        if (im.refused || im.tooLarge || im.restoring) return false
        if (L.isPausedRun(im.run)) return false          // Resume carries it on with its own settings
        var st = im.run ? im.run.state : "ready"
        return !im.run || st === "failed" || st === "cancelled" || st === "stopped"
    }
    // the images the panel edits: checked and not started
    readonly property var scope: editableChecked
    function sharedValue(key) { return L.shared(scope, key) }

    // ================================================================== clock
    property Timer clock: Timer {
        interval: 1000; repeat: true; running: true
        onTriggered: s.nowMs = Date.now() + s.fixtureOffset
    }
    function setClock(iso) {
        var t = new Date(iso).getTime()
        if (!isNaN(t)) { fixtureOffset = t - Date.now(); nowMs = t }
    }
    function clockText(ms) { return L.clockWords(new Date(ms), now, clock24) }
    function log(kind, text, technical) {
        var t = L.clockOnly(new Date(nowMs), clock24)
        activity = activity.concat([{ time: t, kind: kind, text: text, technical: technical || "" }]).slice(-500)
    }

    // ================================================================== reading the service
    property Timer poller: Timer {
        interval: 1000; repeat: true; running: s.service !== null && s.service.connected && !s.service.fixtureMode
        triggeredOnStart: true
        onTriggered: s.poll()
    }
    property int pollTick: 0
    function poll() {
        ++pollTick
        service.get("/health", function (err, data) {
            if (err || !data) { engineAnswerLost(err); return }
            lostEngine = false
            lostSince = 0
            restartAttempt = 0
            health = data
            plansChanged(data)
            // the first start comes from the service (/health engine.start.first_start: no engine start recorded on
            // this state folder); an answer that does not say leaves it as it was
            var fs = firstStartOf(data)
            if (fs !== undefined) firstStart = fs
            if (!healthSeen) { healthSeen = true; firstLoad() }
            releaseHeld()
            sendUnsent()
        }, { quiet: true, timeoutMs: 6000 })
        if (healthSeen && (activeImages.length > 0 || pollTick % 5 === 0)) refreshJobs()
        if (healthSeen && activeImages.some(function (im) { return im.run.state === "running" })) {
            service.get("/api/live", function (err, data) {
                if (err || !data) return
                var m = {}
                for (var i = 0; i < (data.items || []).length; ++i) { var it = data.items[i]; m[it.job_id + "/" + it.item_id] = it }
                live = m
            }, { quiet: true, timeoutMs: 4000 })
        }
    }
    // the planner's table for the Large-image engine changed (the processor check landed or failed, the runtime was read,
    // a check was asked for): every image is planned again from the service's answer, so a size the check lifted can be
    // started and one it could not lift says why; the first answer only sets the key
    function plansChanged(data) {
        var k = data && data.limits && data.limits.plans_key !== undefined ? String(data.limits.plans_key) : ""
        if (k === "" || k === plansKey) return
        var had = plansKey !== ""
        plansKey = k
        if (!had || !healthSeen) return
        service.get("/api/inputs", function (e, d) { if (!e && d) mergeInputs(d.items || [], false) }, { quiet: true })
    }
    // Asks the service for the processor check for each image that waits for a start at a size only the check could lift
    // (L.checkCanLift, code probe_needed), once per image and size: the person chose that size, and the check runs when the
    // app is free (the service's rule), never beside an image. A row action could call the same
    // route instead.
    function askChecks() {
        if (!service || service.fixtureMode) return
        var byScale = {}, asked = null
        for (var i = 0; i < images.length; ++i) {
            var im = images[i]
            if (im.refused || !notStarted(im)) continue
            var pr = L.checkCanLift(im, im.settings.scale)
            if (!pr || pr.code !== "probe_needed") continue
            var key = im.id + "|" + im.settings.scale
            if (checksAsked[key]) continue
            if (asked === null) asked = Object.assign({}, checksAsked)
            asked[key] = true
            ;(byScale[im.settings.scale] = byScale[im.settings.scale] || []).push(im.id)
        }
        if (asked === null) return
        checksAsked = asked
        for (var sc in byScale)
            service.post("/api/engine/processor-check", { media_ids: byScale[sc], scale: Number(sc) }, null, { quiet: true })
    }
    function engineAnswerLost(err) {
        if (!healthSeen) return
        if (!lostEngine) { lostEngine = true; lostSince = nowMs; log("warning", "The engine stopped answering.", err ? err.message : "") }
    }
    function firstLoad() {
        // a Graphics memory choice held when the app last closed is applied now, or when the images running now finish
        var hm = prefs ? prefs.value("heldMemoryProfile", "") : ""
        if (hm && heldMemoryProfile === "") heldMemoryProfile = String(hm)
        service.get("/api/controls", function (e, d) { if (!e && d) controls = d }, { quiet: true })
        service.get("/api/settings", function (e, d) { if (!e && d) serviceSettings = d }, { quiet: true })
        service.get("/api/inputs", function (e, d) {
            if (e || !d) return
            mergeInputs(d.items || [], false)
            refreshJobs(function () {
                if (!restoredOnce && images.length > 0 && !(service.fixtureMode)) {
                    restoredOnce = true
                    restoredCount = images.length
                    notice("Restored " + L.plural(images.length, "image", "images") + " from the last session.", "", -1)
                }
                if (viewedId === "" && images.length > 0) viewedId = images[0].id
            })
        })
    }
    function refreshJobs(done) {
        service.get("/api/jobs?limit=200", function (e, d) {
            if (!e && d) {
                var jobs = (d.jobs || []).slice().sort(function (a, b) { return String(a.created).localeCompare(String(b.created)) })
                mergeJobs(jobs)
                // the jobs were merged onto the service's images only once those are in the list (C2-4: the 1 s poll's
                // answer could come before /api/inputs, merge nothing and still count as the first answer, so the next
                // one put a failed run's settings over the person's later edit)
                if (inputsSeen) jobsSeen = true
                finishBatchIfDone()
            }
            if (done) done()
        }, { quiet: true })
    }
    // A media record becomes an image with its own settings (the ones a person chose before, or Preferences > New images).
    function mergeInputs(items, checkNew) {
        var list = images.slice(), known = {}, added = [], waiting = {}
        for (var i = 0; i < list.length; ++i) { known[list[i].id] = i; if (list[i].restoring) waiting[pathKey(list[i].path)] = true }
        var stored = storedSettings()
        for (var k = 0; k < items.length; ++k) {
            var m = items[k]
            // a file an Undo of Remove is adding back becomes its own row when the service answers that
            if (known[m.id] === undefined && waiting[pathKey(m.path)]) continue
            // an image the person removed, whose removal the service has not answered or not got: it stays out
            if (known[m.id] === undefined && (deleting[m.id] || unsentDeletes[m.id])) continue
            var rec = known[m.id] !== undefined ? Object.assign({}, list[known[m.id]]) : null
            var base = mediaFields(m)
            if (rec === null) {
                rec = Object.assign(base, { settings: L.settingsFrom(stored[m.id] || newImageDefaults()), run: null, versions: [] })
                list.push(rec)
                added.push(rec.id)
            } else {
                rec = Object.assign(rec, base)
                list[known[m.id]] = rec
            }
            rec.tooLarge = tooLargeWords(rec)
            // the mode it takes (Preferences > New images, its stored settings) against the service's answer for it, when it
            // is added and again whenever its scales answer comes (an image Bolt refuses was added in Bolt with no limit
            // word, and the whole start was refused)
            if (notStarted(rec)) fitChosen(rec, L.chosenMode(rec))
        }
        images = list
        inputsSeen = true
        if (checkNew && added.length > 0) {
            var c = Object.assign({}, checked)
            for (var a = 0; a < added.length; ++a) c[added[a]] = true
            checked = c
            viewedId = added[0]
        }
        return added
    }
    function tooLargeWords(im) {
        // the service's planner decides, in its own words; the window applies no size rule
        return L.planRefusal(im, im.settings.scale)
    }
    // ================================================================== the chosen mode and its limit
    // One rule for every route that sets an image's settings (added, its scales answered, the rules answered, edited,
    // undone or redone, upscaled again, a job's answer, restored, recorded): the mode the person chose is kept (limitMode,
    // when the image runs in Redux), and whether that mode takes the image is the service's own answer for it
    // (L.fitToMode, L.refusalOf). The limit's word, sentence and reason follow from that alone (setLimit), so no route
    // leaves an image the mode refuses without its word, or keeps a word the service no longer says.
    // im: a copy the caller owns. Returns fitToMode's answer (what moved, whether it stays in Redux).
    function fitChosen(im, mode) {
        // a mode the service says is not in this build (Turbo while it is off: /health engine.turbo 'not_proven') takes
        // the image in Redux, as a preset saved in it does (restored settings kept 'turbo' with no row, and the start
        // was refused whole); never on 'absent', before the service has answered
        if (modeGone(mode)) mode = "standard"
        if (!mode || mode === "standard") {
            if (im.settings.mode !== "standard") { im.settings = L.copySettings(im.settings); im.settings.mode = "standard" }
            setLimit(im, "")
            return { settings: im.settings, moved: [], staysRedux: false }
        }
        // a mode the service says cannot be used here (its files missing or unreadable, not while they are checked): the
        // image runs in Redux and keeps the mode it was chosen in, as a limit does, so the service's answer that the mode
        // is back fits it again (New images in Bolt added a Ready Bolt image whose start was refused whole)
        if (rulesOf(mode).unusable) {
            if (im.settings.mode !== "standard") { im.settings = L.copySettings(im.settings); im.settings.mode = "standard" }
            im.tooLarge = tooLargeWords(im)
            setLimit(im, mode, "unusable")
            return { settings: im.settings, moved: [], staysRedux: true }
        }
        var res = L.fitToMode(im.settings, mode, im, rulesOf(mode))
        im.settings = res.settings
        im.tooLarge = tooLargeWords(im)
        setLimit(im, res.staysRedux ? mode : "")
        return res
    }
    // whether the service says `mode` is not in this build (its row absent with the reason 'not_proven')
    function modeGone(mode) {
        if (!mode || mode === "standard") return false
        var r = rulesOf(mode)
        return !r.shown && r.reason === "not_proven"
    }
    // A whole set of settings put into a mode by a person (a preset, Use these settings, Apply these settings to all ready
    // images), by fitChosen's rule: a mode the service says cannot be used here (its files missing or unreadable)
    // takes the image in Redux with its limit's words, so no route leaves a Ready row whose start is refused whole; else
    // L.fitToMode. The answer's `unusable` gives edit() the limit's reason.
    function fitInto(st, mode, im) {
        if (mode && mode !== "standard" && rulesOf(mode).unusable) {
            var o = L.copySettings(st)
            o.mode = "standard"
            return { settings: o, moved: [], staysRedux: true, unusable: true }
        }
        return L.fitToMode(st, mode, im, rulesOf(mode))
    }
    // the mode a person's whole-settings change goes on in: one this build does not show goes on in Redux (v6 Turbo)
    function shownMode(mode) { return mode && mode !== "standard" && !rulesOf(mode).shown ? "standard" : (mode || "standard") }
    // the limit's words for an image that runs in Redux because `mode` refuses it ("" clears them)
    // (reason: the service's own, when it said it at the start and the image's answer did not: postJob)
    function setLimit(im, mode, reason) {
        var rules = mode ? rulesOf(mode) : null
        var r = mode ? L.refusalOf(im, mode, rules) : null
        im.limitMode = mode || ""
        im.limitReason = !mode ? "" : (reason || (r ? r.reason : (im.limitReason || "size")))
        im.limit = mode ? limitWord(mode, im.limitReason, L.modeScale(im, rules)) : ""
        im.limitSentence = !mode ? "" : im.limitReason === "memory_all" ? L.memoryAll(mode)
                                      : im.limitReason === "unusable" ? L.modeLabel(mode) + " can't be used, so it runs in Redux."
                                      : "Too large for " + L.modeLabel(mode) + ", so it runs in Redux."
    }
    // the parts of an image's state an edit changes: its settings and the mode it was chosen in
    function editKey(im) { return L.settingsKey(im.settings) + "|" + (im.limitMode || "") }
    // the service's rules for the modes, as a key: when they change (the first /health, Bolt's files checked, a new
    // figure), every image that waits for a start is fitted to its chosen mode again (health itself changes every second)
    readonly property string rulesKey: JSON.stringify([rulesFast.available, rulesFast.checking, rulesFast.maxScale, rulesFast.maxMp, rulesFast.maxMp4x, rulesFast.looks,
                                                       rulesTurbo.available, rulesTurbo.checking, rulesTurbo.maxScale, rulesTurbo.maxMp, rulesTurbo.looks,
                                                       rulesFast.shown, rulesFast.reason, rulesTurbo.shown, rulesTurbo.reason])
    onRulesKeyChanged: refitWaiting()
    function refitWaiting() {
        var list = images.slice(), changed = false
        for (var i = 0; i < list.length; ++i) {
            var mode = L.chosenMode(list[i])
            if (!mode || mode === "standard" || !notStarted(list[i])) continue
            var im = Object.assign({}, list[i]), was = editKey(im) + "|" + im.limit
            fitChosen(im, mode)
            if (editKey(im) + "|" + im.limit !== was) { list[i] = im; changed = true }
        }
        if (changed) { images = list; refreshEstimate() }
    }
    // One job's answer onto its images: the newest job of an image is its run; a finished result is one of its versions.
    property var spillSaid: ({})            // "jobId/itemId|note": the spill warnings Activity has said
    // jobsSeen: the service's jobs have been merged once since the window started (the first answer of /api/jobs, or a
    // recording's), so a run that ends later is one this window saw end
    property bool jobsSeen: false
    // inputsSeen: an answer of the service's images (/api/inputs) has been merged since the window started
    property bool inputsSeen: false
    function mergeJob(job) { mergeJobs([job]) }
    // The jobs of one answer, merged on one working copy of the list that is assigned once, and only when an image's run,
    // versions, settings or refusal actually changed (every job of every answer reassigned the whole list, so every
    // binding on the images ran once per job on every poll; 120 finished jobs took about half a second of the window's
    // thread each second of a batch). Later jobs of the answer see what earlier ones merged, as before.
    function mergeJobs(jobs) {
        var list = images.slice(), idx = {}, changed = false, ctx = { follow: [], seen: [] }
        for (var i = 0; i < list.length; ++i) idx[list[i].id] = i
        for (var j = 0; jobs && j < jobs.length; ++j) if (mergeJobInto(list, idx, jobs[j], ctx)) changed = true
        if (changed) { images = list; renumberQueue() }
        if (ctx.seen.length) {
            var w = Object.assign({}, editsWaiting)
            ctx.seen.forEach(function (id) { delete w[id] })
            editsWaiting = w
        }
        // the changes made while those images' starts waited, for the jobs they now have
        if (ctx.follow.length) {
            var groups = {}
            ctx.follow.forEach(function (f) {
                var k = JSON.stringify(f.settings)
                if (!groups[k]) groups[k] = { settings: f.settings, items: [] }
                groups[k].items.push({ job_id: f.job_id, item_id: f.item_id })
            })
            sendItemGroups(groups)
        }
    }
    // a request as one comparable value, whatever order its fields came in (the service keeps a job's request as it was posted)
    function requestKey(r) {
        if (r === null || typeof r !== "object") return JSON.stringify(r)
        if (Array.isArray(r)) return "[" + r.map(requestKey).join(",") + "]"
        return "{" + Object.keys(r).sort().map(function (k) { return JSON.stringify(k) + ":" + requestKey(r[k]) }).join(",") + "}"
    }
    // a run as one comparable value; its queue place is renumberQueue's, across every job
    function runKey(r) { return r ? JSON.stringify(Object.assign({}, r, { queuePlace: 0 })) : "" }
    function mergeJobInto(list, idx, job, ctx) {
        var changed = false
        var items = job.items || []
        var queuedPlace = 0
        for (var k = 0; k < items.length; ++k) {
            var it = items[k], at = idx[it.media_id]
            if (at === undefined) continue
            var was = list[at]
            var im = Object.assign({}, was)
            var mine = im.run && im.run.jobId === job.id && im.run.itemId === it.id
            // after Upscale again the image has no run, but the job it came from is still in the service's answers: only
            // A start the window holds (markHeld) keeps the newest job the image had before it as its floor: only a job
            // made after that is the start's (an earlier job in the refresh's answer put the row back on its old run, and
            // the start's own job was then cancelled as taken out of the batch: a failed image started again while the engine was away)
            var floor = isWindowHeld(was) ? String(was.run.created || "") : null
            var newer = !im.run ? !im.againAfter || L.timeOrder(job.created, im.againAfter) > 0
                                : floor !== null ? floor === "" || L.timeOrder(job.created, floor) > 0
                                : L.timeOrder(job.created, im.run.created || "") >= 0
            if (!mine && !newer) {
                if (it.state === "done") im.versions = addVersion(im.versions, job, it)
                if (im.versions !== was.versions) { list[at] = im; changed = true }
                continue
            }
            if (it.state === "queued") ++queuedPlace
            if (requeuePending.hasOwnProperty(it.media_id) && (["failed", "stopped", "cancelled"].indexOf(it.state) < 0
                    || String((it.timings || {}).queued || "") !== requeuePending[it.media_id])) {
                var rp = Object.assign({}, requeuePending); delete rp[it.media_id]; requeuePending = rp
            }
            var cards = []
            var w = workers.filter(function (x) { return x.job_id === job.id && x.item_id === it.id })
            if (w.length) cards = w[0].cards || [w[0].gpu]
            else if (it.run && it.run.cards && it.run.cards.length) cards = it.run.cards
            else if (im.run && im.run.cards) cards = im.run.cards
            var started = it.timings && it.timings.started ? new Date(it.timings.started).getTime() : 0
            var finished = it.timings && it.timings.finished ? new Date(it.timings.finished).getTime() : 0
            im.run = { jobId: job.id, itemId: it.id, created: job.created, state: it.state, stage: it.stage || 0, stages: it.stages || 1,
                       progress: it.progress || 0, etaS: it.eta_s, message: it.message || "", error: it.error || null,
                       output: it.output || "", effective: it.effective || null, runMode: it.run ? it.run.mode : "",
                       cards: cards, started: started, finished: finished, queuePlace: it.state === "queued" ? queuedPlace : 0,
                       queueFront: it.queue_front || 0, itemIndex: k,
                       outputSize: it.plan && it.plan.output_size ? it.plan.output_size : null,
                       // each part's planned minutes: where the bar's tick goes
                       partMinutes: it.plan && it.plan.stages ? it.plan.stages.map(function (p) { return Number(p.minutes) || 0 }) : null,
                       savingMb: it.saving_mb || 0, held: "", queuedAt: String((it.timings || {}).queued || ""),
                       // the service's plan for this item (its ram_limited says a lighter supersample was used to fit
                       // memory) and the engine that runs it ({id, label}), as the service gives them; null when it
                       // does not say
                       plan: it.plan || null, engine: it.engine || null,
                       // the item's notes as the service gives them: its spill warning among them (L.spillNote)
                       notes: L.listOf(it.notes),
                       // whether the run matched earlier results, as the service froze it when the run started
                       matchEarlier: L.runMatched(it),
                       // the start that made the job (its client_request_id): a row its own start's job holds is never held again
                       requestId: String(job.client_request_id || "") }
            // a start the service refused stays on the row while this answer is the same ended run the image held (the
            // refresh merges an image's newest job every few seconds); a new run, or this one queued again, clears it
            var prevRun = list[at].run
            var sameEnded = !!prevRun && prevRun.jobId === job.id && prevRun.itemId === it.id && L.endedRun(im.run)
            if (!sameEnded) im.startRefused = ""
            if (it.state === "done") im.versions = addVersion(im.versions, job, it)
            var prev = list[at].run
            var fresh = !prev || prev.jobId !== job.id || prev.itemId !== it.id || prev.state !== it.state
            // the announcement's words go to Activity too, the image first (Activity named the card only)
            if (fresh && prev && it.state === "failed") {
                var failWords = "Failed: " + im.name + ". " + (L.statusOf(im, null).sentence || "")
                announce(failWords, true)
                log("failed", failWords.trim(), it.error && it.error.log_ref ? "log " + it.error.log_ref : "")
            }
            // the service's spill warning for a waiting or running image goes to Activity once per image and sentence, the
            // image first, as 5.0.2's start line did (vram_spill_expected)
            var spill = ["queued", "preparing", "running"].indexOf(it.state) >= 0 ? L.spillNote(im) : ""
            if (spill !== "" && !spillSaid[job.id + "/" + it.id + "|" + spill]) {
                var said = Object.assign({}, spillSaid); said[job.id + "/" + it.id + "|" + spill] = true; spillSaid = said
                log("warning", im.name + ": " + spill)
            }
            // the run's settings are the image's while the service holds it at them (queued, stopped, interrupted), and
            // when this window saw it end; a failed or cancelled run in the service's first answer after a restart, after
            // any earlier jobs of the image, leaves the settings the person chose since (stored), which the service never
            // held (an edit made after the failure was undone at the next start, and Try again ran the
            // settings that had failed)
            var keepStored = !jobsSeen && ["failed", "cancelled"].indexOf(it.state) >= 0 && storedSettings().hasOwnProperty(it.media_id)
            // the person changed the image while its start waited (editsWaiting). The answer that first gives it
            // this job keeps the person's settings when the job was made from others (job.settings: the request as the
            // service got it; a first post that reached it late, or a change made while the start was posted again), and
            // they go to the service for this job's image (mergeJobs): it takes them while the image waits, or says why
            // the image keeps the run's (keepRunSettings). An answer with no request of its own is taken as other settings.
            var person = false
            if (ctx && editsWaiting[it.media_id] && (!was.run || was.run.jobId !== job.id || was.run.itemId !== it.id)) {
                ctx.seen.push(it.media_id)
                var asked = job.settings && typeof job.settings === "object" ? requestKey(job.settings) : ""
                person = requestKey(requestOf(was)) !== asked
                if (person && ["failed", "cancelled"].indexOf(it.state) < 0)
                    ctx.follow.push({ job_id: job.id, item_id: it.id, settings: requestOf(was) })
            }
            if (fresh && !person && !keepStored && it.effective && ["queued", "failed", "cancelled", "stopped", "interrupted"].indexOf(it.state) >= 0) {
                im.settings = L.settingsOfEffective(it.effective)
                im.tooLarge = tooLargeWords(im)
                // the service ran it in Redux while it was chosen in Bolt: its limit's words stay; in the mode: none
                setLimit(im, im.limitMode && im.settings.mode === "standard" ? im.limitMode : "")
            }
            // nothing the window shows changed (the answer every poll repeats): the image keeps its object, so nothing
            // bound to the list runs again for it
            if (runKey(im.run) === runKey(was.run) && im.versions === was.versions && im.settings === was.settings
                    && String(im.startRefused || "") === String(was.startRefused || "")) continue
            list[at] = im
            changed = true
        }
        return changed
    }
    // A queued image's place is its place in the service's one queue (service/store.py queue_order): images queued again
    // at the front first (the newest first), then every job in the order it was made, its images in order (v3 counted
    // places within each job, so a batch of two settings groups said "Queued, 1st" twice and the schedule started the
    // second group's images early)
    function queueOrderOf(a, b) {
        var fa = a.run.queueFront || 0, fb = b.run.queueFront || 0
        if (fa !== fb) return fb - fa
        var c = String(a.run.created || "").localeCompare(String(b.run.created || ""))
        if (c !== 0) return c
        c = String(a.run.jobId).localeCompare(String(b.run.jobId))
        return c !== 0 ? c : (a.run.itemIndex || 0) - (b.run.itemIndex || 0)
    }
    function renumberQueue() {
        var q = images.filter(function (im) { return im.run && im.run.state === "queued" && im.run.jobId })
        q.sort(queueOrderOf)
        var place = {}
        q.forEach(function (im, i) { place[im.id] = i + 1 })
        var list = images.slice(), moved = false
        for (var i = 0; i < list.length; ++i) {
            var p = place[list[i].id]
            if (p === undefined || list[i].run.queuePlace === p) continue
            var c = Object.assign({}, list[i]); c.run = Object.assign({}, list[i].run, { queuePlace: p }); list[i] = c; moved = true
        }
        if (moved) images = list
    }
    // the same list when it holds this result already (a refresh that adds nothing changes nothing)
    function addVersion(versions, job, it) {
        var v0 = versions || []
        for (var i = 0; i < v0.length; ++i) if (v0[i].jobId === job.id && v0[i].itemId === it.id) return versions
        var v = v0.slice()
        var e = it.effective || {}
        var started = it.timings && it.timings.started ? new Date(it.timings.started).getTime() : 0
        var finished = it.timings && it.timings.finished ? new Date(it.timings.finished).getTime() : 0
        v.push({ jobId: job.id, itemId: it.id, mode: e.mode || (it.run ? it.run.mode : "standard"), scale: e.scale || 2,
                 look: e.preset || "Default", output: it.output || "", outputSize: it.plan ? it.plan.output_size : null,
                 effective: e, finished: finished, tookS: started && finished ? (finished - started) / 1000 : 0,
                 cards: it.run && it.run.cards ? it.run.cards : [],
                 // the plan the version was made with and the engine that made it, as the service recorded them
                 plan: it.plan || null, engine: it.engine || null,
                 // and whether it matched earlier results, as its frozen run says; null when not said
                 matchEarlier: L.runMatched(it) })
        return v
    }

    // ================================================================== adding and removing
    function addPaths(paths) {
        if (!paths || paths.length === 0) return
        notice("Adding " + L.plural(paths.length, "item", "items") + "…", "", -1)
        service.post("/api/inputs", { paths: paths }, function (err, data) {
            if (err || !data) { notice(err ? err.message : "The images could not be added.", "", -1); return }
            var added = mergeInputs(data.items || [], true)
            var refused = data.rejected || []
            var words = L.plural(added.length, "image", "images") + " added."
            if (refused.length) words += " " + L.plural(refused.length, "file was", "files were") + " not added."
            notice(words, "", -1)
            log("added", words, refused.length ? JSON.stringify(refused).slice(0, 400) : "")
            announce(words, false)
        }, { timeoutMs: 60000 })
    }
    // Why an image stays in the list when it is removed, or "" when it can go: one rule for every door (the row menu,
    // Edit > Remove checked, the Delete key, Clear finished, Redo of a Remove; the row menu kept a paused image, with a
    // running image's reason, while the Delete key and Remove checked removed it, and Resume then warned about an image
    // the person had removed on purpose). A run the service holds stays: waiting in the batch, on a card,
    // saving, carrying on after a restart, or held by Pause after a pass.
    function heldReason(im) {
        if (!im) return ""
        if (im.restoring) return "This image is being added back to the list."
        if (L.isPausedRun(im.run)) return "A paused image stays until you resume or stop the batch."
        var st = im.run ? im.run.state : ""
        if (st === "queued") return "A queued image stays until you take it out of the batch."
        if (["preparing", "running", "finishing", "interrupted"].indexOf(st) >= 0) return "A running image stays until it finishes or stops."
        return ""
    }
    function removable(im) { return !!im && heldReason(im) === "" }
    readonly property var removableChecked: checkedImages.filter(function (im) { return removable(im) })
    function removeChecked() {
        var ids = removableChecked.map(function (im) { return im.id })
        if (ids.length === 0) {
            // nothing checked can go (the Delete key reaches here with the Edit menu's entry disabled): its reason, once
            var held = checkedImages.filter(function (im) { return !removable(im) })
            if (held.length) notice(heldReason(held[0]), "", -1)
            return
        }
        removeIds(ids)
    }
    // Removes these images, whatever is checked (the row menu's Remove and Clear finished first checked only the
    // images they removed, so the person's checked set was gone and Undo did not bring it back): the checks of the
    // others stay, and Undo puts back the checks as they were (checkedBefore)
    function removeIds(ids) {
        ids = ids.filter(function (id) { return removable(byId[id]) })
        if (ids.length === 0) return
        var viewed = viewedId, before = Object.assign({}, checked)
        var removed = takeOut(ids)
        pushUndo({ label: "Remove", kind: "remove", removed: removed, viewed: viewed, checkedBefore: before })
        var words = "Removed " + L.plural(ids.length, "image", "images") + "."
        notice(words, "Undo", undoStack.length)
        announce(words, false)
        log("info", words)
    }
    // Takes these images out of the list and asks the service to remove them (it deletes each image's record and files,
    // service/media.py delete); returns [{ at, rec }] for Undo. Each removal is remembered until the service answers it,
    // so an Undo adds the files back only after that (sent together, the service could add a file back first and then
    // remove it).
    property var deleting: ({})             // image id -> true while its DELETE /api/inputs/<id> has not been answered
    function takeOut(ids) {
        var removed = [], keep = []
        ids = ids.filter(function (id) { return removable(byId[id]) })     // the one rule, whoever asks (heldReason)
        for (var i = 0; i < images.length; ++i) {
            if (ids.indexOf(images[i].id) >= 0) removed.push({ at: i, rec: images[i] })
            else keep.push(images[i])
        }
        images = keep
        var c = Object.assign({}, checked)
        for (var k = 0; k < ids.length; ++k) delete c[ids[k]]
        checked = c
        if (!byId[viewedId]) viewedId = keep.length ? keep[0].id : ""
        if (!service.fixtureMode) ids.forEach(sendDelete)
        return removed
    }
    // a removal the engine did not get (not reached, or no answer: L.isTransport) is not done, and it is not lost:
    // the image stays out of the list, its DELETE is sent again once /health answers (sendUnsent), an /api/inputs answer
    // meanwhile never brings it back (mergeInputs), and an Undo puts the row back as it was, same id and results, with no
    // request (putBack), since the service still has it. The window and the service then agree on what the list holds.
    property var unsentDeletes: ({})        // image id -> true: its DELETE did not reach the service yet
    function sendDelete(id) {
        var d = Object.assign({}, deleting); d[id] = true; deleting = d
        var u = Object.assign({}, unsentDeletes); delete u[id]; unsentDeletes = u
        service.del("/api/inputs/" + id, function (err) {
            var m = Object.assign({}, deleting); delete m[id]; deleting = m
            if (err && L.isTransport(err)) {
                // an Undo that waits for this answer takes the row back as it was; otherwise the removal goes again later
                if (!keepRestoredRow(id)) {
                    var u2 = Object.assign({}, unsentDeletes); u2[id] = true; unsentDeletes = u2
                    log("warning", "The engine did not get a removal. It is sent again when the engine answers.", err.message || "")
                }
                flushRestores()
                return
            }
            flushRestores()
            // the service keeps an image a job still holds (image_in_batch): its row comes back with the
            // service's answer, and its reason is said
            if (err && err.code === "image_in_batch") {
                notice(err.message, "", -1)
                service.get("/api/inputs", function (e, d) { if (!e && d) { mergeInputs(d.items || [], false); refreshJobs() } }, { quiet: true })
            }
        }, { quiet: true })
    }
    // the removals that did not reach the service, sent again (on an answer of /health); one an Undo put back stays
    function sendUnsent() {
        var ids = Object.keys(unsentDeletes)
        if (ids.length === 0 || service.fixtureMode) return
        ids.forEach(function (id) {
            if (byId[id]) { var u = Object.assign({}, unsentDeletes); delete u[id]; unsentDeletes = u; return }
            sendDelete(id)
        })
    }
    // An Undo of a removal waits (restoring) for the removal's answer; the engine did not get the removal, so the row is
    // the service's image still: it is back as it was, and nothing is added back. Returns whether one waited.
    function keepRestoredRow(id) {
        var found = false
        restoring = restoring.map(function (r) {
            var rest = r.removed.filter(function (x) { if (x.rec.id === id) { found = true; return false } return true })
            return { removed: rest }
        }).filter(function (r) { return r.removed.length > 0 })
        if (!found) return false
        var list = images.slice()
        for (var i = 0; i < list.length; ++i) if (list[i].id === id && list[i].restoring) { var im = Object.assign({}, list[i]); delete im.restoring; list[i] = im }
        images = list
        return true
    }
    // Undo of Remove. The service removed the images' records and files, so it adds the files back and names each
    // image again (POST /api/inputs; service/media.py gives a file it no longer lists a new id). The rows come back at
    // once, waiting ("Adding back"), and become the service's images when it answers: each takes the id it is given,
    // with the person's settings, checked and viewed as before. Its earlier results stay only when the service kept its
    // id: the service serves a result only for the image it was made from (service/api.py _result_dir), so under a new
    // id they are no longer listed (their files stay saved). A file the service could not add back is not shown, and
    // the toast says why. A recording (fixture) has nothing to ask: its rows come back as they were.
    property var restoring: []              // [{ removed }] re-adds that wait for their removals' answers
    // A removal the service never got (unsentDeletes) is undone here alone: the row comes back as it was, with its id
    // and results. The checks are put back as they were when the images were removed (checkedBefore, every image put
    // back was checked, and the person's own checks were not).
    function putBack(e) {
        var list = images.slice(), have = byId, live = !service.fixtureMode, back = [], local = []
        e.removed.slice().sort(function (a, b) { return a.at - b.at }).forEach(function (r) {
            if (have[r.rec.id]) return                     // already in the list: never twice
            var here = !live || !!unsentDeletes[r.rec.id]
            var rec = here ? r.rec : Object.assign({}, r.rec, { restoring: true })
            list.splice(Math.min(r.at, list.length), 0, rec)
            back.push(r)
            if (here) local.push(r.rec.id)
        })
        if (back.length === 0) return
        images = list
        if (local.length && live) {
            var u = Object.assign({}, unsentDeletes)
            local.forEach(function (id) { delete u[id] })
            unsentDeletes = u
        }
        var c = Object.assign({}, checked)
        back.forEach(function (r) { if (!e.checkedBefore || e.checkedBefore[r.rec.id]) c[r.rec.id] = true; else delete c[r.rec.id] })
        checked = c
        // the image that was viewed when they were removed is viewed again, as is one of them when nothing is
        var ids = back.map(function (r) { return r.rec.id })
        if (ids.indexOf(e.viewed) >= 0) viewedId = e.viewed
        else if (!byId[viewedId]) viewedId = ids[0]
        var sent = back.filter(function (r) { return local.indexOf(r.rec.id) < 0 })
        if (sent.length === 0) { notice("Restored " + L.plural(back.length, "image", "images") + ".", "", -1); return }
        restoring = restoring.concat([{ removed: sent }])
        flushRestores()
    }
    function flushRestores() {
        if (restoring.length === 0) return
        var wait = [], go = []
        restoring.forEach(function (r) { (r.removed.some(function (x) { return !!deleting[x.rec.id] }) ? wait : go).push(r) })
        if (go.length === 0) return
        restoring = wait
        go.forEach(function (r) {
            service.post("/api/inputs", { paths: r.removed.map(function (x) { return x.rec.path }) }, function (err, data) { restored(r, err, data) },
                         { timeoutMs: 60000, quiet: true })
        })
    }
    function pathKey(p) { return String(p || "").replace(/\//g, "\\").toLowerCase() }
    function restored(r, err, data) {
        var items = !err && data ? (data.items || []) : [], rejected = !err && data ? (data.rejected || []) : []
        var used = {}, list = images.slice(), ids = {}, back = 0, lost = [], unlisted = 0
        function at(id) { for (var i = 0; i < list.length; ++i) if (list[i].id === id) return i; return -1 }
        r.removed.forEach(function (x) {
            var old = x.rec.id, key = pathKey(x.rec.path), m = null
            for (var i = 0; i < items.length; ++i) if (!used[i] && pathKey(items[i].path) === key) { m = items[i]; used[i] = true; break }
            var k = at(old)
            // removed again meanwhile (Redo): the file the service just added back goes too
            if (k < 0 || !list[k].restoring) { if (m && k < 0) service.del("/api/inputs/" + m.id, null, { quiet: true }); return }
            if (!m) {
                var why = rejected.filter(function (j) { return pathKey(j.path) === key }).map(function (j) { return String(j.reason || "") })[0]
                lost.push({ name: x.rec.name, why: why || (err ? err.message : "") })
                list.splice(k, 1)
                return
            }
            var im = Object.assign({}, list[k])
            delete im.restoring
            if (m.id !== old) {
                if ((im.versions || []).length) ++unlisted
                im.run = null; im.versions = []; im.startRefused = ""
                delete im.againAfter
                ids[old] = m.id
                // a row an /api/inputs answer already made for the new id gives way to this one
                for (var j = list.length - 1; j >= 0; --j) if (j !== k && list[j].id === m.id) { list.splice(j, 1); if (j < k) --k }
            }
            Object.assign(im, mediaFields(m))
            im.tooLarge = tooLargeWords(im)
            if (notStarted(im)) fitChosen(im, L.chosenMode(im))
            list[k] = im
            ++back
        })
        images = list
        renameIds(ids)
        storeSettings()
        refreshEstimate()
        var words = back > 0 ? "Restored " + L.plural(back, "image", "images") + "." : ""
        if (unlisted > 0) words += " " + (back === 1 ? "Its" : "Their") + " earlier results stay saved but are no longer listed."
        if (lost.length) {
            var whys = []
            lost.forEach(function (l) { if (l.why !== "" && whys.indexOf(l.why) < 0) whys.push(l.why) })
            words += (words !== "" ? " " : "") + (lost.length === 1 ? lost[0].name : L.plural(lost.length, "image", "images")) + " could not be added back."
                     + (whys.length ? " " + whys.join(" ") : "")
        }
        if (words === "") return
        notice(words.trim(), "", -1)
        announce(words.trim(), lost.length > 0)
        log(lost.length ? "warning" : "info", words.trim())
    }
    // what an image's media record says (/api/inputs items), the fields mergeInputs copies
    function mediaFields(m) {
        return { id: m.id, name: m.name, path: m.path || "", w: m.width, h: m.height, alpha: !!m.alpha, format: m.format || "",
                 bitDepth: m.bit_depth || 8, icc: m.icc || "", thumbPath: m.thumb_url || "", proxyPath: m.proxy_url || "",
                 scales: m.scales || {}, refused: "" }
    }
    // An image the service now names with another id: every place the window keeps by image id follows it (the checks,
    // the viewed image, the batch, the undo and redo steps); its Compare choice and protected-areas mask are of results
    // and pictures under the old id, and go.
    function renameIds(ids) {
        var olds = Object.keys(ids)
        if (olds.length === 0) return
        var c = Object.assign({}, checked)
        olds.forEach(function (o) { if (c[o]) { c[ids[o]] = true; delete c[o] } })
        checked = c
        if (ids[viewedId]) viewedId = ids[viewedId]
        batchIds = batchIds.map(function (id) { return ids[id] || id })
        var cv = Object.assign({}, chosenVersions), ms = Object.assign({}, masks), cvChanged = false
        olds.forEach(function (o) { if (cv.hasOwnProperty(o)) { delete cv[o]; cvChanged = true } delete ms[o] })
        if (cvChanged) { chosenVersions = cv; if (prefs && !service.fixtureMode) prefs.setValue("chosenVersions", cv) }
        masks = ms
        function keyed(map) {
            if (!map) return map
            var out = {}
            for (var k in map) out[ids[k] || k] = map[k]
            return out
        }
        function entry(e) {
            if (e.kind === "remove") {
                var n = Object.assign({}, e)
                n.removed = e.removed.map(function (x) { return ids[x.rec.id] && byId[ids[x.rec.id]] ? { at: x.at, rec: byId[ids[x.rec.id]] } : x })
                if (e.checkedBefore) n.checkedBefore = keyed(e.checkedBefore)
                return n
            }
            if (e.kind !== "settings") return e
            return Object.assign({}, e, { before: keyed(e.before), after: keyed(e.after), chosenBefore: keyed(e.chosenBefore), chosenAfter: keyed(e.chosenAfter) })
        }
        undoStack = undoStack.map(entry)
        redoStack = redoStack.map(entry)
    }
    function clearFinished() {
        removeIds(images.filter(function (im) { return im.run && im.run.state === "done" }).map(function (im) { return im.id }))
    }

    // ================================================================== selection
    function view(id) { if (byId[id]) viewedId = id }
    // order: the image ids as the table shows them (sorted, filtered), so a Shift range is the rows between the two on
    // screen, never images in the order they were added
    function clickRow(id, modifiers, order) {
        if (modifiers & Qt.ShiftModifier && viewedId !== "") { checkRange(viewedId, id, order); viewedId = id; return }
        if (modifiers & Qt.ControlModifier) { toggleCheck(id, !checked[id]); viewedId = id; return }
        var c = {}; c[id] = true
        checked = c
        viewedId = id
    }
    function toggleCheck(id, on) {
        var c = Object.assign({}, checked)
        if (on) c[id] = true; else delete c[id]
        checked = c
    }
    function checkAll(on) {
        var c = {}
        if (on) images.forEach(function (im) { c[im.id] = true })
        checked = c
    }
    function checkRange(fromId, toId, order) {
        var ids = order && order.indexOf(fromId) >= 0 && order.indexOf(toId) >= 0 ? order : images.map(function (im) { return im.id })
        var a = ids.indexOf(fromId), b = ids.indexOf(toId)
        if (a < 0 || b < 0) return
        var c = Object.assign({}, checked)
        for (var k = Math.min(a, b); k <= Math.max(a, b); ++k) c[ids[k]] = true
        checked = c
    }
    // exactly these images checked (the table's Check all over the rows it shows)
    function checkIds(ids) {
        var c = {}
        ids.forEach(function (id) { if (byId[id]) c[id] = true })
        checked = c
    }
    function checkOnly(filter) {
        var c = {}
        images.forEach(function (im) { if (filter(im)) c[im.id] = true })
        checked = c
    }

    // ================================================================== editing
    // edit(label, change): change(settings, image) returns { settings, moved, staysRedux }. Records exact ids.
    // ids: the images it is for, when not the checked ones (a typed field's, taken after the checks changed)
    function edit(label, change, mode, merge, ids) {
        var targets = ids ? images.filter(function (im) { return ids.indexOf(im.id) >= 0 && isEditable(im) }) : scope
        if (targets.length === 0) return
        var list = images.slice(), idx = {}
        for (var i = 0; i < list.length; ++i) idx[list[i].id] = i
        var before = {}, after = {}, chosenBefore = {}, chosenAfter = {}, moved = [], stays = 0, movedMode = ""
        for (var t = 0; t < targets.length; ++t) {
            var was = list[idx[targets[t].id]]
            var im = Object.assign({}, was)
            var res = change(L.copySettings(im.settings), im)
            im.settings = res.settings
            // the limit follows from the mode the person chose, whether or not the settings changed (picking Bolt for an
            // image Bolt refuses left its Redux settings as they were, so the edit skipped it and stored no limit, and
            // its row said Ready): a mode pick (and Apply, Use these settings) chooses `mode`; any other change keeps
            // the mode the image was chosen in
            if (mode) setLimit(im, res.staysRedux ? mode : "", res.unusable ? "unusable" : undefined)
            else if (!was.limitMode && im.settings.mode !== "standard") {
                // checked with Redux images, a Bolt image takes only what Bolt makes: a scale, a Look or a slider it can't
                // is fitted to Bolt, as choosing Bolt does, and said with Undo (the panel used the first
                // image's limits for all, and the service refused the Bolt group at Start)
                var own = L.fitToMode(im.settings, im.settings.mode, im, rulesOf(im.settings.mode))
                // the mode refuses it at its new settings (Bolt at 4x refuses a larger image for its size: INT-B4X): it runs
                // in Redux with its limit's words, as choosing the mode for it does
                if (own.staysRedux) { var chosen = im.settings.mode; im.settings = own.settings; setLimit(im, chosen) }
                else if (own.moved && own.moved.length) { im.settings = own.settings; moved = moved.concat(own.moved); movedMode = im.settings.mode }
            } else if (was.limitMode) {
                // still refused, it keeps its word; taken now, it moves into its chosen mode, as choosing it would
                if (rulesOf(was.limitMode).unusable) setLimit(im, was.limitMode, "unusable")
                else if (L.refusesSize(im, was.limitMode, rulesOf(was.limitMode))) setLimit(im, was.limitMode)
                else {
                    var into = L.fitToMode(im.settings, was.limitMode, im, rulesOf(was.limitMode))
                    im.settings = into.settings
                    setLimit(im, "")
                    if (into.moved && into.moved.length) moved = moved.concat(into.moved)
                }
            }
            if (editKey(im) === editKey(was)) continue
            im.startRefused = ""                // changed, a start the service refused is no longer its word
            before[im.id] = L.copySettings(was.settings)
            after[im.id] = L.copySettings(im.settings)
            chosenBefore[im.id] = was.limitMode || ""
            chosenAfter[im.id] = im.limitMode || ""
            if (res.moved && res.moved.length) moved = moved.concat(res.moved)
            if (res.staysRedux) ++stays
            im.tooLarge = tooLargeWords(im)
            list[idx[im.id]] = im
        }
        if (Object.keys(after).length === 0) return
        images = list
        pushUndo({ label: label, kind: "settings", before: before, after: after, chosenBefore: chosenBefore, chosenAfter: chosenAfter,
                   mode: mode || "", merge: merge === true })
        sendQueued(after)
        storeSettings()
        // what a mode moved is said once, at the scale control, with Undo (v2 said it in a toast over the picture); any
        // later change or a new selection takes the note away
        if (moved.length) {
            var uniq = [], seen = {}
            moved.forEach(function (m) { var k = m.key + m.to; if (!seen[k]) { seen[k] = true; uniq.push(m) } })
            movedNote = { text: L.movedNote(uniq, mode || movedMode), depth: undoStack.length }
            announce(movedNote.text, false)
            if (!scaleLineShown) notice(movedNote.text, "Undo", undoStack.length)
        } else movedNote = null
        refreshEstimate()
    }
    // the row's limit word keeps its reason at every table width (the compact cell said only "Runs in Redux"); the
    // figure is the engine's envelope for the mode (L.modeRules maxMp)
    // a refusal for this computer's memory is not about megapixels: its word names no figure (L.statusOf says 5.0.1's)
    // scale: the scale the mode would run it at (L.modeScale): at 4x Bolt's 4x figure (INT-B4X)
    function limitWord(mode, reason, scale) {
        var r = rulesOf(mode)
        if (reason === "memory_all") return L.memoryAllShort(mode)     // neither mode fits it here: never "runs in Redux"
        var mp = L.limitFigure(r, scale)
        return reason === "size" && mp > 0 ? "Over " + mp + " MP: runs in Redux" : "Runs in Redux"
    }
    // ids: these images, not the checked ones (a row's own Use 2x)
    function setScale(sc, ids) { edit("Scale", function (st, im) { st.scale = sc; return { settings: st } }, "", false, ids && ids.length ? ids : null) }
    function setMode(mode) {
        var rules = rulesOf(mode)
        if (mode !== "standard" && (rules.checking || !rules.available)) return
        edit("Mode", function (st, im) { return L.fitToMode(st, mode, im, rules) }, mode)
    }
    function setLook(look) { edit("Look", function (st) { return { settings: L.withLook(st, look) } }) }
    // a slider's drag and its typed digits arrive as many changes: they are one Undo step (merge)
    // Fine-tuning is Redux only: a Bolt image checked with Redux ones keeps its Look
    function setSlider(key, v) {
        edit(key, function (st) { if (st.mode !== "standard") return { settings: st }; st[key] = Math.round(v); st.custom = true; return { settings: st } }, "", true)
    }
    function setProtectOn(on) { edit("Protect", function (st) { st.protectOn = on; return { settings: st } }) }
    // per image like the mode: the checked images it can edit, one Undo step
    // (v6 Turbo, a checked Turbo image keeps its own setting while the service does not run it on Turbo, so the switch never
    // stores a choice the image's row and record would not show. Only Turbo's images are held: a Redux or Bolt image stores
    // the choice whether or not the service lists the option, as before Turbo, so it comes back to life when the service lists
    // it; the regression 9bec9b6 brought, which held every image while the option was unlisted)
    function setHalo(on) {
        edit("Halo Reduction (beta)", function (st) {
            if (st.mode !== "turbo" || L.haloTakes(st.mode, haloAdvertised, turboHalo)) st.haloReduction = !!on
            return { settings: st }
        })
    }
    function setProtectAreas(list) { edit("Protected areas", function (st) { st.protect = list.slice(); st.protectOn = list.length > 0; return { settings: st } }) }
    function setSeed(v, ids) { edit("Variation", function (st) { st.seed = String(v); return { settings: st } }, "", false, ids && ids.length ? ids : null) }
    function setPrompt(v, ids) { edit("Description", function (st) { st.prompt = String(v).slice(0, L.PROMPT_MAX); return { settings: st } }, "", false, ids && ids.length ? ids : null) }
    function setFormat(f) { edit("Format", function (st) { st.outputFormat = f; return { settings: st } }) }
    function applyToAllReady() {
        if (!viewed) return
        var from = L.copySettings(viewed.settings)
        from.mode = L.chosenMode(viewed)        // the mode the viewed image was chosen in, not the one a limit runs it in
        var keep = checked
        checkOnly(function (im) { return isEditable(im) && im.id !== viewed.id })
        from.mode = shownMode(from.mode)
        edit("Apply these settings to all ready images", function (st, im) {
            var r = fitInto(from, from.mode, im)
            r.settings.seed = st.seed
            return r
        }, from.mode)
        var note = movedNote
        checked = keep
        movedNote = note
    }
    // A preset onto the checked images: only what a preset holds (mode, Look, sliders, Protect
    // and its areas, scale, Output, Halo Reduction) goes onto each image's own settings, so its Variation and Description
    // stay; a preset saved before Protect on or off was kept is on when it has areas.
    readonly property var presetKeys: ["mode", "scale", "look", "custom", "creativity", "resemblance", "restoration", "protect",
                                       "protectOn", "outputFormat", "haloReduction"]
    function applyPreset(p) {
        if (!p) return
        // a preset saved in a mode this build does not show (Turbo while it is off) goes on in Redux (v6 Turbo); one in a mode
        // that cannot be used here goes on in Redux with that mode's limit (fitInto)
        var mode = shownMode(p.mode || "standard")
        edit("Preset", function (st, im) {
            var o = L.copySettings(st)
            presetKeys.forEach(function (k) { if (p[k] !== undefined && p[k] !== null) o[k] = L.copyValue(p[k]) })
            if (p.protectOn === undefined || p.protectOn === null) o.protectOn = (o.protect || []).length > 0
            o.custom = !!p.custom
            return fitInto(o, mode, im)
        }, mode)
    }
    // What Save as preset keeps of an image: for one that has started or finished, the settings its run
    // was made with (its record), as Use these settings takes them; for one that has not, its settings in the mode it was
    // chosen in (a Bolt image that runs in Redux for its size keeps Bolt).
    function presetSettingsOf(im) {
        if (!im) return null
        if (!isEditable(im)) {
            var eff = im.run && im.run.effective ? im.run.effective : (im.versions && im.versions.length ? im.versions[im.versions.length - 1].effective : null)
            if (eff) return L.settingsOfEffective(eff)
        }
        var st = L.copySettings(im.settings)
        st.mode = L.chosenMode(im)
        return st
    }
    function useSettingsOf(settings) {
        if (!settings) return
        var from = L.copySettings(settings)
        from.mode = shownMode(from.mode)            // a record made in Turbo while this build has none goes on in Redux
        edit("Use these settings", function (st, im) { return fitInto(from, from.mode, im) }, from.mode)
    }
    // Upscale again… / Upscale again in Redux: a new editable version of a finished image.
    // eff: the record of the version to start from, when it is not the latest run's (Compare's active pane;
    // the record showed the older version and Upscale again took the newest run's settings)
    // eff: the record of the version to start from (the panel's record), with its run's key { jobId, itemId };
    // none: the image's last run
    function upscaleAgain(id, inRedux, eff, key) {
        var list = images.slice()
        for (var i = 0; i < list.length; ++i) if (list[i].id === id) {
            var im = Object.assign({}, list[i])
            var from = eff ? L.settingsOfEffective(eff) : (im.run && im.run.effective ? L.settingsOfEffective(im.run.effective) : L.copySettings(im.settings))
            // the mode it was chosen in: from the image's last run, the mode the person chose (a finished image Bolt refused
            // ran in Redux, and keeps Bolt as its choice); from an earlier version, the mode that version ran in.
            // The record of the last run and the row menu then agree (C2-3: the record passed its version always, so its
            // Upscale again… dropped the Bolt choice the row menu's kept).
            var chosen = inRedux ? "standard" : (!eff || isLastRun(im, key) ? (im.limitMode || from.mode) : from.mode)
            im.settings = from
            // the finished job stays in the service's answers; mergeJob takes only a later job as the run again
            if (im.run) im.againAfter = String(im.run.created || "")
            im.run = null
            fitChosen(im, chosen)
            list[i] = im
        }
        images = list
        var c = {}; c[id] = true
        checked = c
        viewedId = id
        storeSettings()
        refreshEstimate()
    }
    // whether a version's run key ({ jobId, itemId }) is the image's last run: its run, or its newest version when no run
    // holds it (after Upscale again)
    function isLastRun(im, key) {
        if (!key || !key.jobId) return false
        var last = im.run && im.run.jobId ? im.run : ((im.versions || []).length ? im.versions[im.versions.length - 1] : null)
        return !!last && last.jobId === key.jobId && last.itemId === key.itemId
    }
    // A slider drag or typed digits make many changes of one kind in a row: they are one Undo (the first "before",
    // the last "after"), when they touch the same images within 1.5 s. Only those merge (two clicks of the halo
    // switch within 1.5 s became one step whose before and after were the same, so its Undo changed nothing); a
    // merged step that ends where it began is dropped, so Undo never takes a step that does nothing.
    function pushUndo(entry) {
        entry.t = Date.now()
        var last = undoStack.length ? undoStack[undoStack.length - 1] : null
        if (last && entry.merge && last.merge && entry.kind === "settings" && last.kind === "settings" && last.label === entry.label && entry.t - last.t < 1500
                && Object.keys(last.after).sort().join() === Object.keys(entry.after).sort().join()) {
            var merged = { label: last.label, kind: "settings", before: last.before, after: entry.after, chosenBefore: last.chosenBefore,
                           chosenAfter: entry.chosenAfter, mode: entry.mode, t: entry.t, merge: true }
            var same = Object.keys(merged.after).every(function (id) {
                return L.sameSettings(merged.before[id], merged.after[id]) && (merged.chosenBefore || {})[id] === (merged.chosenAfter || {})[id]
            })
            undoStack = same ? undoStack.slice(0, -1) : undoStack.slice(0, -1).concat([merged])
        } else undoStack = undoStack.concat([entry]).slice(-100)
        redoStack = []
    }
    // Undo exactly the ids recorded with the change; images that started meanwhile keep their settings, and say so.
    function undo() {
        if (undoStack.length === 0) return
        var e = undoStack[undoStack.length - 1]
        undoStack = undoStack.slice(0, -1)
        redoStack = redoStack.concat([e])
        if (e.kind === "preset") { presetUndo(e, true); return }
        if (e.kind === "remove") { putBack(e); return }
        var restored = restoreSettings(e.before, e.chosenBefore)
        if (restored.started.length) {
            var mode = L.modeLabel(byId[restored.started[0]].settings.mode)
            notice(L.plural(restored.started.length, "image had", "images had") + " already started and " + (restored.started.length === 1 ? "stays" : "stay") + " in " + mode + ".", "", -1)
        }
    }
    function redo() {
        if (redoStack.length === 0) return
        var e = redoStack[redoStack.length - 1]
        redoStack = redoStack.slice(0, -1)
        undoStack = undoStack.concat([e])
        if (e.kind === "preset") { presetUndo(e, false); return }
        if (e.kind === "settings") restoreSettings(e.after, e.chosenAfter)
        // Redo of Remove removes the images again (it did nothing, and the next Undo put a second copy of each back)
        if (e.kind === "remove") {
            var all = e.removed.map(function (r) { return r.rec.id }).filter(function (id) { return !!byId[id] })
            var ids = all.filter(function (id) { return removable(byId[id]) })
            if (ids.length === 0) { if (all.length) notice(heldReason(byId[all[0]]), "", -1); return }
            takeOut(ids)
            notice("Removed " + L.plural(ids.length, "image", "images") + ".", "", -1)
        }
    }
    // A removed preset (Manage presets…) is a step of Edit > Undo and Ctrl+Z like any other change, so the toast's Undo
    // is a second door, never the only one (it was the toast's alone, gone after 10 s and out of the
    // keyboard's reach while the dialog was open, and Ctrl+Z undid another change)
    function removedPreset(name, settings) {
        pushUndo({ label: "Remove preset", kind: "preset", name: String(name), settings: JSON.parse(JSON.stringify(settings || {})) })
    }
    function presetUndo(e, back) {
        if (!presetStore) return
        var why = back ? presetStore.savePreset(e.name, e.settings) : presetStore.deletePreset(e.name)
        notice(why ? why : (back ? "Restored the preset " + e.name + "." : "Removed the preset " + e.name + "."), "", -1)
    }
    // undo and redo put back exactly the settings and the chosen mode recorded with the change (they cleared the
    // limit, so an undone Bolt pick's refused image lost its word)
    function restoreSettings(map, chosenMap) {
        var list = images.slice(), started = [], back = {}
        for (var i = 0; i < list.length; ++i) {
            var id = list[i].id
            if (!map.hasOwnProperty(id)) continue
            if (!isEditable(list[i])) { started.push(id); continue }
            var im = Object.assign({}, list[i])
            im.settings = L.copySettings(map[id])
            im.tooLarge = tooLargeWords(im)
            setLimit(im, chosenMap && chosenMap[id] ? chosenMap[id] : "")
            list[i] = im
            back[id] = im.settings
        }
        images = list
        sendQueued(back)
        storeSettings()
        refreshEstimate()
        return { started: started }
    }

    // ================================================================== the service's queued images, and the hold
    // Queued images change only when checked; their new settings go to the service (/api/items/settings),
    // grouped by settings. A group that resolves to a mode whose files are being checked is held.
    function sendQueued(after) {
        var groups = {}, waiting = null
        for (var id in after) {
            var im = byId[id]
            // an image whose start the window holds, or whose start the service has not answered yet, has no job to change:
            // the change waits with its start (it went to /api/items/settings with no job or item, so it was never
            // applied, and the held start then went as it was). The start goes with the rows' settings (releaseHeld), and
            // the answer that gives the image its job takes the change when the job was made from others (mergeJobInto).
            // Every change of settings comes here: an edit, its Undo and its Redo.
            if (im && (isWindowHeld(im) || startsAwaiting[id])) {
                if (!waiting) waiting = Object.assign({}, editsWaiting)
                waiting[id] = true
                continue
            }
            // the service takes new settings for an image it holds (service/runner.py set_item_settings: queued,
            // interrupted, stopped); a cancelled image's settings are the window's own until it is started again
            if (!im || !im.run || !im.run.jobId || ["queued", "stopped", "interrupted"].indexOf(im.run.state) < 0) continue
            var req = requestFor(after[id])
            var key = JSON.stringify(req)
            if (!groups[key]) groups[key] = { settings: req, items: [] }
            groups[key].items.push({ job_id: im.run.jobId, item_id: im.run.itemId })
        }
        if (waiting) editsWaiting = waiting
        sendItemGroups(groups)
    }
    // new settings for queued images, one request per settings group; a group in a mode whose files are being checked is
    // held until they are
    function sendItemGroups(groups) {
        for (var k in groups) {
            var g = groups[k]
            if (g.settings.mode && rulesOf(g.settings.mode).checking) { held = held.concat([{ items: g.items, settings: g.settings }]); continue }
            postItemSettings(g.items, g.settings)
        }
    }
    // New settings for queued images, and the service's answer: the service answers 200 with the images it took
    // and the ones it refused (service/runner.py set_item_settings: started meanwhile, or a plan it refuses), and keeps
    // a refused image queued at the settings it had. The window then keeps those too: it reads the run's own settings
    // again (refreshJobs) and puts them back on the image, and says the service's reason, so a row never shows settings
    // its run does not use. A request refused whole is the same for every image in it.
    function postItemSettings(items, settings) {
        // only images the service has: a job and an image in it
        items = items.filter(function (r) { return !!r && String(r.job_id || "") !== "" && String(r.item_id || "") !== "" })
        if (items.length === 0) return
        service.post("/api/items/settings", { items: items, settings: settings }, function (err, data) {
            var refused = err ? items.map(function (r) { return { job_id: r.job_id, item_id: r.item_id, reason: err.message } })
                              : ((data && data.refused) || [])
            if (refused.length === 0) return
            refreshJobs(function () { keepRunSettings(refused) })
        }, { quiet: true })
    }
    function keepRunSettings(refused) {
        var list = images.slice(), names = [], whys = []
        for (var i = 0; i < list.length; ++i) {
            var r = list[i].run
            if (!r || !r.jobId) continue
            var ref = refused.filter(function (x) { return x && x.job_id === r.jobId && x.item_id === r.itemId })[0]
            if (!ref) continue
            var im = Object.assign({}, list[i])
            if (r.effective) {
                im.settings = L.settingsOfEffective(r.effective)
                im.tooLarge = tooLargeWords(im)
                // as a job's answer does (mergeJob): run in Redux while chosen in Bolt, its limit's words stay
                setLimit(im, im.limitMode && im.settings.mode === "standard" ? im.limitMode : "")
            }
            list[i] = im
            names.push(im.name)
            var why = String(ref.reason || "")
            if (why !== "" && whys.indexOf(why) < 0) whys.push(why)
        }
        if (names.length === 0) return
        images = list
        storeSettings()
        refreshEstimate()
        var words = (names.length === 1 ? names[0] + " keeps its settings." : L.plural(names.length, "image keeps", "images keep") + " their settings.")
                    + (whys.length ? " " + whys.join(" ") : "")
        notice(words, "", -1)
        log("warning", words)
    }
    // Called on every answer of /health: the holds whose reason has ended go. A mode's files checked, or a start the engine
    // did not answer, now that it answers: that start is posted again as the same request, so the service gives back
    // the job of a first post that reached it after all (service/store.py find_request) instead of queueing it twice.
    // a held start goes with its rows' settings as they are now (heldGroups), so a change made while it waited is in
    // it: unchanged, it goes as it was; changed, one never sent goes as new requests, and one sent before as postHeldChanged
    // says. A group now in a mode whose files are being checked keeps the whole start held, and its rows say what they wait for.
    function releaseHeld() {
        if (held.length === 0) return
        var keep = [], go = []
        for (var i = 0; i < held.length; ++i) {
            var h = held[i]
            if (h.items) { if (h.settings.mode && rulesOf(h.settings.mode).checking) keep.push(h); else go.push({ h: h }); continue }
            var groups = heldGroups(h)
            var checking = (groups || [{ ids: h.media_ids, settings: h.settings }]).filter(function (g) { return g.settings.mode && rulesOf(g.settings.mode).checking })
            if (checking.length) {
                // every image of it waits for those files now, whatever it waited for before (the engine answers)
                keep.push(h)
                markHeld(h.media_ids, filesWait(checking[0].settings.mode), h.body ? h.body.client_request_id : "")
                continue
            }
            go.push({ h: h, groups: groups })
        }
        held = keep
        go.forEach(function (x) {
            var h = x.h
            if (h.items) { postItemSettings(h.items, h.settings); return }
            if (h.adopt) { adoptHeld(h, h.adopt, heldAnswered); return }
            var o = { reduxDir: h.redux_dir || h.output_dir, draftDir: h.draft_dir || "", beside: !!h.beside, tries: h.tries || 0, done: heldAnswered }
            var g = x.groups
            if (!g || (g.length === 1 && requestKey(g[0].settings) === requestKey(h.settings)))
                postJob(h.media_ids, h.settings, h.output_dir, Object.assign(o, { body: h.body || null }))
            else if (!h.body) g.forEach(function (one) { postHeldGroup(one, h, o) })
            else postHeldChanged(h, g, o)
        })
    }
    function filesWait(mode) { return "Waiting for " + L.modeLabel(mode) + "'s files" }
    // A held start's images as their rows say now, one group per request, each with its folder (heldDir). null when some of
    // them no longer wait in the window (the service gave them a job meanwhile: a first post that reached it late), so the
    // start goes again exactly as it was and the service answers with that job.
    function heldGroups(h) {
        var ids = h.media_ids.filter(function (id) { return isWindowHeld(byId[id]) })
        if (ids.length !== h.media_ids.length) return null
        var groups = {}, order = []
        ids.forEach(function (id) {
            var req = requestOf(byId[id]), key = requestKey(req)
            if (!groups[key]) { groups[key] = { settings: req, ids: [], dir: heldDir(h, req) }; order.push(key) }
            groups[key].ids.push(id)
        })
        return order.map(function (k) { return groups[k] })
    }
    // where a held group's results go, as destinationOf says for its mode: Redux in the start's folder, the other modes in
    // its draft folder when drafts were on (a mode changed while the start waited changes the folder too)
    function heldDir(h, req) { return req.mode ? (h.draft_dir || h.output_dir) : (h.redux_dir || h.output_dir) }
    function postHeldGroup(g, h, o) {
        // beside each image, a draft's Enhanced is made first, as at the start (startGroups)
        if (h.beside && g.dir !== (h.redux_dir || h.output_dir) && typeof workspaceBridge !== "undefined" && workspaceBridge) workspaceBridge.ensureFolder(g.dir)
        postJob(g.ids, g.settings, g.dir, Object.assign({}, o, { body: null }))
    }
    // A start sent before and changed while it waited. Its first post may have reached the service with no answer, so no part
    // of it goes under a new request id while that is unknown (the image would be queued twice): its first group goes under
    // the start's own id, with the request built anew. The service makes that job now when no post of this id reached it,
    // or answers that the id has a job already (request_conflict: the job of a post that did reach it, which is this start's,
    // adoptHeld). The other groups go, as new requests, only once the service has made the first one; while the engine
    // still does not answer, the start is held again whole (postJob, opts.entry).
    function postHeldChanged(h, groups, o) {
        var first = groups[0], rest = groups.slice(1)
        var body = { client_request_id: h.body.client_request_id, media_ids: first.ids, settings: first.settings }
        if (first.dir) body.output_dir = first.dir
        if (h.beside && first.dir !== (h.redux_dir || h.output_dir) && typeof workspaceBridge !== "undefined" && workspaceBridge) workspaceBridge.ensureFolder(first.dir)
        postJob(first.ids, first.settings, first.dir, Object.assign({}, o, { body: body, entry: h, done: function (n, refused, w, how) {
            heldAnswered(n, refused)
            if (!how) rest.forEach(function (g) { postHeldGroup(g, h, o) })
        } }))
    }
    // A changed held start whose request id already has a job (request_conflict): that job is the start's. It is read and
    // merged onto its rows (their changes then go to it: mergeJobInto), and an image of the start it does not hold goes as a
    // new request, which is safe now: the id's job is known. Not read (the engine went away again): the start is held again
    // to be read at the next answer, never posted as new.
    function adoptHeld(h, jobId, done) {
        service.get("/api/jobs/" + jobId, function (err, job) {
            if (err || !job || !job.id) {
                if ((h.tries || 0) < engineReposts) {
                    held = held.concat([Object.assign({}, h, { adopt: jobId, tries: (h.tries || 0) + 1 })])
                    done(0, null, h.media_ids.length, "held")
                    return
                }
                var why = err ? err.message : "The batch could not start."
                log("failed", why, err ? (err.code || "") : "")
                unholdRows(h.media_ids)
                done(0, { ids: h.media_ids, message: why, code: err ? String(err.code || "") : "", dir: String(h.output_dir || "") }, 0, "unanswered")
                return
            }
            mergeJob(job)
            var left = heldGroups(Object.assign({}, h, { media_ids: h.media_ids.filter(function (id) { return isWindowHeld(byId[id]) }) })) || []
            var o = { reduxDir: h.redux_dir || h.output_dir, draftDir: h.draft_dir || "", beside: !!h.beside, tries: h.tries || 0, done: heldAnswered }
            left.forEach(function (g) { postHeldGroup(g, h, o) })
            done(h.media_ids.length - left.reduce(function (n, g) { return n + g.ids.length }, 0), null, 0, "landed")
        }, { quiet: true, timeoutMs: 30000 })
    }
    // a held start's answer: one the service refused says so on its rows and in a toast (postJob), as a start does
    function heldAnswered(n, refused) { if (refused) [].concat(refused).forEach(function (r) { setStartRefused(r.ids, r.message, r.code) }) }
    // how many times a start the engine did not answer is held and posted again before it is said as not started
    readonly property int engineReposts: 3

    // ================================================================== starting, pausing, stopping
    // one job per settings group, and with `beside` one per group and source folder, each saved to a folder named
    // Enhanced in its images' own folder (the service takes a job's output_dir)
    function folderOf(im) { return String(im.path || "").replace(/[\\/][^\\/]*$/, "") }
    // where an image's result goes: beside its own folder in a folder named Enhanced, else the one output folder; a
    // draft in Drafts under it when drafts are on (one rule, read by the job, the dialog's names and the capture)
    // An image already in a folder named Enhanced (a result upscaled again) is saved in that folder, never in
    // Enhanced\Enhanced.
    function destinationOf(im, outputDir, draftsOn, beside) {
        var f = folderOf(im)
        var dir = beside && f !== "" ? (/(^|[\\/])Enhanced$/i.test(f) ? f : f + "\\Enhanced") : outputDir
        if (draftsOn && im.settings.mode && im.settings.mode !== "standard") dir = String(dir).replace(/[\\/]+$/, "") + "\\Drafts"
        return dir
    }
    function startGroups(outputDir, draftsOn, useDrafts, beside) {
        var groups = {}, order = []
        readyChecked.forEach(function (im) {
            var req = requestOf(im)
            var key = JSON.stringify(req) + (beside ? "|" + folderOf(im).toLowerCase() : "")
            if (!groups[key]) { groups[key] = { settings: req, ids: [], dir: destinationOf(im, outputDir, false, beside), out: destinationOf(im, outputDir, draftsOn && useDrafts, beside) }; order.push(key) }
            groups[key].ids.push(im.id)
        })
        var ids = readyChecked.map(function (im) { return im.id })
        if (ids.length === 0) return 0
        setStartRefused(ids, "")
        if (!running) { batchIds = ids; batchStarted = nowMs; lastSummary = null }
        else batchIds = batchIds.concat(ids)
        // Started and Upscaling are said once the service has answered every group, for the images it took (they were
        // said before /api/jobs answered, for a start the service then refused whole); held images count, as their
        // rows say they wait in this batch. A group the service refused is said in the same words, after the ones it
        // took, and its rows keep the service's sentence (the refusal's toast was replaced at once by "Upscaling 1
        // image." and its rows stayed Ready with no word)
        // a group the engine did not answer waits for it, held with its request: said as waiting, never as started
        var pending = order.length, taken = 0, refusals = [], waiting = 0
        function answered(n, refused, w) {
            taken += n
            waiting += w || 0
            refusals = refusals.concat(refused ? [].concat(refused) : [])
            if (--pending > 0) return
            if (refusals.length) refusals.forEach(function (r) { setStartRefused(r.ids, r.message, r.code) })
            // a long folder in a refusal is said short in the toast; the rows and Activity keep the whole sentence
            var words = L.startWords(taken, L.shortRefusals(refusals), waiting)
            if (words === "") return
            if (taken > 0) log("started", "Started " + L.plural(taken, "image", "images") + ".")
            notice(words, "", -1)
            announce(words, false)
        }
        for (var k = 0; k < order.length; ++k) {
            var g = groups[order[k]]
            var dir = g.out
            // beside each image, a draft's Enhanced is made first: the service makes only the last level of a folder
            if (beside && dir !== g.dir && typeof workspaceBridge !== "undefined" && workspaceBridge) workspaceBridge.ensureFolder(dir)
            // the group's draft folder, kept with a held start for a mode changed while it waits (destinationOf's rule)
            var draft = draftsOn && useDrafts ? String(g.dir).replace(/[\\/]+$/, "") + "\\Drafts" : g.dir
            if (g.settings.mode && rulesOf(g.settings.mode).checking) {
                held = held.concat([{ media_ids: g.ids, settings: g.settings, output_dir: dir, redux_dir: g.dir, draft_dir: draft, beside: !!beside }])
                markHeld(g.ids, filesWait(g.settings.mode))
                answered(g.ids.length)
                continue
            }
            postJob(g.ids, g.settings, dir, { reduxDir: g.dir, draftDir: draft, beside: !!beside, done: answered, collect: true })
        }
        return ids.length
    }
    // a start the service refused for these images: its sentence on their rows until they are changed or started ("" clears)
    // code: the refusal's own (err.code), which gives the row its word (L.refusedWord)
    function setStartRefused(ids, words, code) {
        var list = images.slice(), changed = false
        for (var i = 0; i < list.length; ++i) {
            if (ids.indexOf(list[i].id) < 0 || (String(list[i].startRefused || "") === String(words || "")
                                                && String(list[i].startRefusedCode || "") === String(code || ""))) continue
            var im = Object.assign({}, list[i]); im.startRefused = words || ""; im.startRefusedCode = words ? String(code || "") : ""; list[i] = im; changed = true
        }
        if (changed) images = list
    }
    // the run an image had before the window held it is kept with the hold, so a hold dropped (Stop batch, Take out of this
    // batch, a refusal of the held start) puts the image back as it was
    // The hold's created is its floor: the newest job the image had before this start (its run's, or the one Upscale again
    // left), so only a job made after it is the start's (mergeJobInto). A row already held with these words is left alone.
    // A row the service already carries in a job is never held again (a first post that reached it late, its job given to the
    // row by the refresh, then the start posted again with no answer): the hold would take only a job newer than that one, so
    // the row would wait for ever while the service ran it. So: a queued, running, paused or finished run, and an ended one
    // when its job is this start's own (rid, the start's client_request_id).
    function markHeld(ids, words, rid) {
        var list = images.slice(), changed = false
        for (var i = 0; i < list.length; ++i) if (ids.indexOf(list[i].id) >= 0) {
            var r0 = list[i].run
            if (r0 && r0.jobId && (!L.endedRun(r0) || (!!rid && r0.requestId === rid))) continue
            var again = isWindowHeld(list[i])
            if (again && list[i].run.held === words) continue
            var im = Object.assign({}, list[i])
            var before = again ? (im.run.before || null) : (im.run || null)
            var floor = again ? String(im.run.created || "") : (before ? String(before.created || "") : String(im.againAfter || ""))
            im.run = { state: "queued", held: words, jobId: "", itemId: "", created: floor, progress: 0, stage: 0, stages: 1, cards: [], plan: null,
                       engine: null, before: before }
            list[i] = im
            changed = true
        }
        if (changed) images = list
    }
    // the changes a start's rows waited with go with them when the hold is dropped: the rows are as before the start
    function forgetWaiting(ids) {
        var w = null
        ids.forEach(function (id) { if (editsWaiting[id]) { if (!w) w = Object.assign({}, editsWaiting); delete w[id] } })
        if (w) editsWaiting = w
    }
    function isWindowHeld(im) { return !!(im && im.run && im.run.held && !im.run.jobId) }
    // Drops these images (every image when ids is null) from the starts the window holds: their rows are as before the
    // start, and a group left empty goes. Returns how many images it took out.
    function dropHeld(ids) {
        var out = 0, keep = []
        held.forEach(function (h) {
            if (!h.media_ids) { keep.push(h); return }
            var rest = ids ? h.media_ids.filter(function (id) { return ids.indexOf(id) < 0 }) : []
            out += h.media_ids.length - rest.length
            if (rest.length === h.media_ids.length) keep.push(h)
            // a start held with its request is the same request only whole: what is left goes as a new one
            else if (rest.length) keep.push(Object.assign({}, h, { media_ids: rest, body: null }))
        })
        held = keep
        var list = images.slice(), changed = false, dropped = []
        for (var i = 0; i < list.length; ++i) {
            if (!isWindowHeld(list[i]) || (ids && ids.indexOf(list[i].id) < 0)) continue
            var im = Object.assign({}, list[i]); im.run = list[i].run.before || null; list[i] = im; changed = true
            dropped.push(im.id)
        }
        if (changed) images = list
        forgetWaiting(dropped)
        return out
    }
    // One settings group's job. opts: { done(n): told how many images the service took; reduxDir: where the group's
    // images go in Redux (a draft folder is Bolt's and Turbo's only); retried: this is the post after a refusal }.
    // A mode that refuses some of the images for their size or this computer's memory (400 fast_unavailable with
    // refused_ids, service/runner.py create_job) moves them to Redux with their limit's words, as choosing the mode
    // would have, and the group is posted again without them; they go in their own Redux group, so the images the mode
    // takes still start (one refusal refused the whole job and nothing started). Once only: any other refusal is
    // the service's own sentence, and the other groups still start.
    // a start the engine did not answer (not reached, or no answer in 30 s: L.isTransport) is not a refusal. While the
    // engine reconnects the commit stays live and the batch waits: the group is held with its request, its
    // rows say they wait for the engine, and once /health answers it is posted again as the same request (releaseHeld), up
    // to engineReposts times. Only the service's own answer refuses a start: a 4xx, or a server error.
    // opts.body: the request to send again as it was; opts.tries: how many times it went unanswered.
    // opts.reduxDir, opts.draftDir, opts.beside: the start's folders, kept with a hold (heldDir); opts.entry: the held start
    // whose changed first group this post is (postHeldChanged). done(n, refused, waits, how): how is "held" (held again for
    // the engine), "landed" (the id's job adopted), "unanswered" (the engine never answered) or undefined (the service answered).
    function postJob(ids, settings, dir, opts) {
        var o = opts || {}
        var done = o.done || function () {}
        var body = o.body || { client_request_id: requestId(), media_ids: ids, settings: settings }
        if (dir && !o.body) body.output_dir = dir
        awaitStart(ids, 1)
        service.post("/api/jobs", body, function (err, job) {
            awaitStart(ids, -1)
            if (err && L.isTransport(err) && (o.tries || 0) < engineReposts) {
                // a changed start's first group is held again as the whole start it came from, built again at the next answer
                var entry = o.entry ? Object.assign({}, o.entry, { tries: (o.tries || 0) + 1 })
                                    : { media_ids: ids, settings: settings, output_dir: dir, redux_dir: o.reduxDir || dir, draft_dir: o.draftDir || "",
                                        beside: !!o.beside, body: body, tries: (o.tries || 0) + 1 }
                held = held.concat([entry])
                markHeld(entry.media_ids, L.ENGINE_WAIT, entry.body ? entry.body.client_request_id : "")
                log("warning", L.plural(entry.media_ids.length, "image waits", "images wait") + " for the engine.", err.message || "")
                done(0, null, entry.media_ids.length, "held")
                return
            }
            // the start's id has a job already: a post of it reached the service after all (postHeldChanged, adoptHeld)
            if (err && err.code === "request_conflict" && o.entry) {
                adoptHeld(o.entry, String((err.data && err.data.job_id) || ""), done)
                return
            }
            var moved = !err || o.retried ? [] : refusedForLimit(err, ids)
            if (moved.length) {
                var mode = settings.mode || "fast"
                var list = images.slice(), at = {}
                for (var i = 0; i < list.length; ++i) at[list[i].id] = i
                moved.forEach(function (r) {
                    if (at[r.media_id] === undefined) return
                    var im = Object.assign({}, list[at[r.media_id]])
                    im.settings = L.copySettings(im.settings); im.settings.mode = "standard"
                    setLimit(im, mode, r.reason)
                    list[at[r.media_id]] = im
                })
                images = list
                storeSettings()
                refreshEstimate()
                var stayIds = moved.map(function (r) { return r.media_id })
                var rest = ids.filter(function (id) { return stayIds.indexOf(id) < 0 })
                var words = L.staysWords(stayIds.length, ids.length, mode, moved.every(function (r) { return r.reason === "size" })
                                         ? L.staysFigure(stayIds.map(function (id) { return byId[id] }).filter(function (x) { return !!x }), mode, rulesOf(mode)) : 0)
                log("info", words, err.message || "")
                var redux = JSON.parse(JSON.stringify(settings)); delete redux.mode
                var left = rest.length ? 2 : 1, took = 0, refs = [], waits = 0
                var both = function (n, ref, w) { took += n; waits += w || 0; refs = refs.concat(ref ? [].concat(ref) : []); if (--left === 0) done(took, refs, waits) }
                var dest = { draftDir: o.draftDir, beside: o.beside }
                if (rest.length) postJob(rest, settings, dir, Object.assign({ done: both, reduxDir: o.reduxDir, retried: true, collect: o.collect }, dest))
                postJob(stayIds, redux, o.reduxDir || dir, Object.assign({ done: both, retried: true, collect: o.collect }, dest))
                return
            }
            if (err || !job) {
                var why = err ? err.message : "The batch could not start."
                // a start's groups say their refusals once, with the images the service took (startGroups)
                if (!o.collect) notice(why, "", -1)
                log("failed", why, err ? (err.code || "") : "")
                // a changed start that the engine never answered is not started, all of it (its other groups were never sent)
                var none = o.entry && L.isTransport(err) ? o.entry.media_ids : ids
                unholdRows(none)
                done(0, { ids: none, message: why, code: err ? String(err.code || "") : "", dir: String(body.output_dir || "") }, 0,
                     none !== ids ? "unanswered" : undefined)
                return
            }
            // a held start taken out of the batch while it was posted again (Stop batch, Take out of this batch): the job
            // the service made for it is cancelled, never started behind the person's back
            // (a first post that reached the service late is already this job on its rows: that is not taken out)
            if (o.tries > 0 && !ids.some(function (id) { var im = byId[id]; return isWindowHeld(im) || (!!im && !!im.run && im.run.jobId === job.id) })) {
                service.post("/api/jobs/" + job.id + "/cancel", {}, function () { refreshJobs() }, { quiet: true })
                done(0)
                return
            }
            mergeJob(job)
            done(ids.length)
        }, { timeoutMs: 30000 })
    }
    // rows the window held for a start that the service has now refused: as they were before it
    function unholdRows(ids) {
        var list = images.slice(), changed = false
        for (var i = 0; i < list.length; ++i) {
            if (ids.indexOf(list[i].id) < 0 || !isWindowHeld(list[i])) continue
            var im = Object.assign({}, list[i]); im.run = list[i].run.before || null; list[i] = im; changed = true
        }
        if (changed) images = list
        forgetWaiting(ids)
    }
    // the images of a refused start that a mode refuses for their size or memory: the service's list, with its reasons
    function refusedForLimit(err, ids) {
        // Bolt's refusal, or Turbo's (v6 Turbo: 400 turbo_unavailable, the same refused_ids)
        if (!err || (err.code !== "fast_unavailable" && err.code !== "turbo_unavailable") || !err.data) return []
        return (err.data.refused_ids || []).filter(function (r) {
            return r && ids.indexOf(r.media_id) >= 0 && (r.reason === "size" || r.reason === "memory")
        })
    }
    function requestId() { var h = ""; for (var i = 0; i < 32; ++i) h += "0123456789abcdef".charAt(Math.floor(Math.random() * 16)); return h }
    // a start's post for these images is sent (+1) or answered (-1): a change made in between waits with it (sendQueued)
    function awaitStart(ids, d) {
        var m = Object.assign({}, startsAwaiting)
        ids.forEach(function (id) { var n = (m[id] || 0) + d; if (n > 0) m[id] = n; else delete m[id] })
        startsAwaiting = m
    }
    function pause() { if (running && !paused && !pausing) { pausing = true; service.post("/api/pause", {}, function () { pausing = false }) } }
    // A resume the service carries out (Resume, or Finish in the background on a paused batch: service/lifecycle.py
    // close_request) keeps the batch running until the jobs answer after it is merged. /health says the pause
    // has ended before /api/jobs says the held images are queued again, and the poll reads the jobs of a batch with
    // nothing on a card only every 5 s, so for up to 5 s the batch read as ended: the window in the tray then closed the
    // app, and the engine with it, while the image carried on. Ended by the answer, or by its failure.
    property bool resuming: false
    function resumeAsked() { resuming = true }
    function resumeAnswered() { refreshJobs(function () { resuming = false }) }
    // Resume: the images it could not carry on are said once, by the service's reasons
    function resume() {
        resumeAsked()
        service.post("/api/resume", {}, function (err, data) {
            resumeAnswered()
            var l = !err && data ? L.listOf(data.not_resumed) : []
            if (!l.length) return
            var names = l.map(function (r) {
                var im = images.filter(function (x) { return x.run && x.run.jobId === r.job_id && x.run.itemId === r.item_id })[0]
                return im ? im.name : ""
            })
            var words = L.notResumedWords(l, names.filter(function (n) { return n !== "" }).length === l.length ? names : null)
            notice(words, "", -1)
            log("warning", words)
        })
    }
    // Stop batch cancels the batch's jobs: those of its images waiting or on a card, and of the images Pause holds after a
    // part (the service cancels a held image too: service/runner.py cancel_item). Once every cancel is answered it ends
    // a pause, so the next batch is not held for a Resume (a paused batch whose images were all held by Pause had
    // nothing to cancel, so Stop did nothing, and a Stop never ended the pause). Never before: Resume queues the held
    // images again at the front, so resuming first, or after a cancel the service refused, would start the batch again.
    function stopBatch() {
        var jobs = {}
        images.forEach(function (im) {
            if (im.run && im.run.jobId && (["queued", "preparing", "running", "finishing"].indexOf(im.run.state) >= 0 || L.isPausedRun(im.run)))
                jobs[im.run.jobId] = true
        })
        var ids = Object.keys(jobs), n = ids.length, refused = ""
        var wasPaused = paused || pausing
        function endPause() {
            if (wasPaused) service.post("/api/resume", {}, function () { refreshJobs() }, { quiet: true })
            else refreshJobs()
        }
        // the starts the window holds (a mode's files being checked, the engine not answering) never reached the
        // service: they are dropped here, so nothing of the stopped batch starts later
        dropHeld(null)
        if (n === 0) { if (wasPaused) endPause(); return }
        stopping = true
        ids.forEach(function (j) {
            service.post("/api/jobs/" + j + "/cancel", {}, function (err) {
                if (err && refused === "") refused = err.message
                if (--n > 0) return
                stopping = false
                if (refused === "") { endPause(); return }
                notice(refused, "", -1)
                log("warning", refused)
                refreshJobs()
            }, { quiet: true })
        })
    }
    function stopImage(id) {
        var im = byId[id]
        // a start the window holds is taken out here: it never reached the service
        if (isWindowHeld(im)) { dropHeld([id]); return }
        if (!im || !im.run || !im.run.jobId) return
        service.post("/api/jobs/" + im.run.jobId + "/items/" + im.run.itemId + "/stop", {}, function () { refreshJobs() })
    }
    // Recoveries by the kind of failure the service sends (error.code): for the graphics card's memory,
    // less memory first, then one card, then a smaller upscale; for the computer's memory a smaller upscale (the
    // service's own advice: a smaller upscale, or close other programs); each offered only where it changes something
    // (one card on a one-card PC, less memory on a card Auto already runs light, 2x on an image at 2x), and plain
    // Try again when nothing else is left. Each: { how, disabled, reason, scale } (Main says them).
    // what Try again using less memory sets: Preferences > Graphics, Use less memory (/api/settings memory_profile)
    readonly property string lighterProfile: "balanced"
    function smallestScale() { return Math.min.apply(null, L.scaleChoices(health, controls, images)) }
    // whether every card the image ran on (every card, when it does not say) already runs the lighter profile
    function onLighterProfile(im) {
        var mem = health && health.engine && health.engine.memory ? health.engine.memory : null
        var profs = L.listOf(mem ? mem.profiles : null)
        var cards = im && im.run && im.run.cards && im.run.cards.length ? im.run.cards : null
        var mine = profs.filter(function (p) { return p && (!cards || cards.indexOf(p.gpu) >= 0) })
        return mine.length > 0 && mine.every(function (p) { return p.name === lighterProfile })
    }
    // Less memory is a setting the service changes only while nothing runs (service/api.py: 409 engine_busy while an image,
    // a preview or an engine is busy), so it is offered, disabled with its reason, while other images of the batch run or
    // wait (offered mid-batch, every change was refused and the identical request ran again and failed again)
    function othersInBatch(im) { return activeImages.some(function (x) { return x.id !== im.id }) || stopping || resuming }
    function memoryRecovery(im) {
        var busy = othersInBatch(im)
        return { how: "memory", disabled: busy, reason: busy ? "Use less memory can be turned on once the other images in this batch finish." : "" }
    }
    function recoveriesOf(im) {
        var fs = im ? L.statusOf(im, null) : null
        if (!fs || fs.status !== "failed") return []
        var low = smallestScale(), out = []
        var smaller = { how: "two", scale: low, disabled: !(im.settings.scale > low), reason: "This image is already at " + L.scaleWord(low) + "." }
        var twoCards = !!(im.run && im.run.cards && im.run.cards.length > 1)
        if (fs.cause === "oom") {
            if (!onLighterProfile(im)) out.push(memoryRecovery(im))
            if (twoCards) out.push({ how: "one" })
            out.push(smaller)
        } else if (fs.cause === "ram" || fs.code === "too_large") out.push(smaller)
        // the engine stopped with an error (G12): Try again first (the engine is started again for the next image),
        // and beside it the requests that change something, as for the graphics card's memory; never the same request alone
        else if (fs.code === "engine") {
            out.push({ how: "same" })
            if (!onLighterProfile(im)) out.push(memoryRecovery(im))
            if (twoCards) out.push({ how: "one" })
        }
        // the mode could not make it (the service's sentence: "Queue it again in Redux."): Redux is the recovery that
        // changes something (plain Try again asked the same mode again)
        if (fs.code === "mode_unavailable" && im.settings.mode && im.settings.mode !== "standard") out.unshift({ how: "redux" })
        if (!out.some(function (r) { return !r.disabled })) out.push({ how: "same" })
        return out
    }
    function retry(id, how) {
        var im = byId[id]
        if (!im || !im.run) return
        var st = L.copySettings(im.settings)
        if (how === "two") st.scale = smallestScale()
        if (how === "redux") st.mode = "standard"
        var go = function () {
            service.post("/api/jobs/" + im.run.jobId + "/items/" + im.run.itemId + "/requeue", { settings: requestFor(st), front: true }, function (err) {
                if (err) notice(err.message, "", -1)
                else requeued(id)
            })
        }
        if (how === "memory") {
            // engine refuses the change while a card is still releasing the failed image, so it is asked again. A change
            // it never takes queues nothing (the identical request was queued again, ran on the same profile and failed
            // again, with only a toast to say the change had not happened).
            var tries = 0
            var ask = function () {
                service.post("/api/settings", { memory_profile: lighterProfile }, function (err) {
                    if (err && err.code === "engine_busy" && ++tries < 20) { retryLater.fire = ask; retryLater.restart(); return }
                    if (err) { notice("Use less memory could not be turned on, so the image was not queued again. " + err.message, "", -1); return }
                    notice("The next images use less memory.", "", -1)
                    holdMemory(""); refreshSettings()       // it replaces a held Preferences choice
                    go()
                }, { quiet: true })
            }
            ask()
        } else if (how === "one") {
            // the service has no per-image switch: Preferences' "Use both GPUs for one image" goes off for every later
            // image, and the window says so (it changed with no word, and a failed change was ignored)
            service.post("/api/settings", { split: false }, function (err) {
                if (err) { notice("Try again on one card could not change the setting. " + err.message, "", -1); return }
                notice("Use both GPUs for one image is now off for the next images. Turn it on again in Preferences.", "", -1)
                refreshSettings()
                go()
            }, { quiet: true })
        } else go()
    }
    // A recovery or Queue again starts a new run of this image: the last batch's summary no longer describes it, and the
    // image is in the batch whose summary comes next ("0 done, 1 failed" stayed after the retry was done). Until
    // the service's answer shows it queued, no summary is made from its failed run.
    property var requeuePending: ({})
    function requeued(id) {
        var waiting = Object.keys(requeuePending).length > 0
        // the run's queued time as the service gave it: a requeue gives the item a new one (runner.requeue_item)
        var rp = Object.assign({}, requeuePending); rp[id] = String((byId[id] && byId[id].run && byId[id].run.queuedAt) || ""); requeuePending = rp
        lastSummary = null
        if (!running && !waiting) { batchIds = [id]; batchStarted = nowMs }
        else if (batchIds.indexOf(id) < 0) batchIds = batchIds.concat([id])
        refreshJobs()
    }
    property Timer retryLater: Timer { interval: 500; property var fire: null; onTriggered: if (fire) fire() }
    function refreshSettings() { service.get("/api/settings", function (e, d) { if (!e && d) serviceSettings = d }, { quiet: true }) }
    // ================================================================== Preferences' service settings
    // A Save posts the service settings it changes (L.prefsChanges), and a Graphics memory choice on its own: the service
    // refuses a memory change while images or previews run (409 engine_busy, service/api.py r_settings_post), and refused
    // the whole request with it, after the dialog had closed. Such a choice is held, kept with the state folder's
    // preferences, and applied once no image runs (asked again every 5 s while a preview still holds it); the dialog shows
    // it; a later Save that picks again replaces it. done(words): what the toast says.
    property string heldMemoryProfile: ""
    readonly property string memoryWaits: "Graphics memory changes when the current images finish."
    function saveSettings(body, memory, done) {
        var say = function (w) { if (done) done(w) }
        var rest = function () {
            if (!memory) { say("Preferences saved."); return }
            setMemoryProfile(memory, function (state, err) {
                say(state === "held" ? "Preferences saved. " + memoryWaits : (state === "error" ? err.message : "Preferences saved."))
            })
        }
        if (!body || Object.keys(body).length === 0) { rest(); return }
        service.post("/api/settings", body, function (err, data) {
            if (err) { say(err.message); return }
            if (data) serviceSettings = data
            rest()
        })
    }
    function setMemoryProfile(p, cb) {
        service.post("/api/settings", { memory_profile: p }, function (err, data) {
            if (err && err.code === "engine_busy") { holdMemory(p); cb("held", err); return }
            holdMemory("")
            if (err) { cb("error", err); return }
            if (data) serviceSettings = data
            cb("saved", null)
        }, { quiet: true })
    }
    function holdMemory(p) {
        if (heldMemoryProfile === p) return
        heldMemoryProfile = p
        if (prefs && !service.fixtureMode) prefs.setValue("heldMemoryProfile", p)
    }
    property bool memoryAsking: false
    property Timer memoryLater: Timer {
        interval: 5000; repeat: true; triggeredOnStart: true
        running: s.heldMemoryProfile !== "" && !s.running && !!s.service && !s.service.fixtureMode
        onTriggered: s.applyHeldMemory()
    }
    function applyHeldMemory() {
        var p = heldMemoryProfile
        if (p === "" || memoryAsking) return
        memoryAsking = true
        setMemoryProfile(p, function (state, err) {
            memoryAsking = false
            if (state === "saved") { var w = "Graphics memory is now set to " + L.memoryLabel(p) + "."; notice(w, "", -1); log("info", w) }
            else if (state === "error") notice("Graphics memory could not be changed. " + err.message, "", -1)
        })
    }
    function queueAgain(id) {
        var im = byId[id]
        if (!im || !im.run) return
        service.post("/api/jobs/" + im.run.jobId + "/items/" + im.run.itemId + "/requeue", { as_before: true, front: false }, function (err) {
            if (err) notice(err.message, "", -1); else requeued(id)
        })
    }
    function finishBatchIfDone() {
        var pend = Object.keys(requeuePending)
        if (pend.some(function (id) { return !byId[id] })) {
            var rp = {}; pend.forEach(function (id) { if (byId[id]) rp[id] = requeuePending[id] }); requeuePending = rp
        }
        if (batchIds.length === 0 || running || lastSummary || Object.keys(requeuePending).length > 0) return
        var done = 0, failed = 0, last = 0, notStarted = 0
        batchIds.forEach(function (id) {
            var im = byId[id]
            // an image of the batch whose start the service refused is said in the summary ("1 done." said nothing of it
            // once the toast had gone)
            if (im && L.statusOf(im, null).status === "notStarted" && im.startRefused) { ++notStarted; return }
            if (!im || !im.run) return
            if (im.run.state === "done") ++done
            if (im.run.state === "failed") ++failed
            last = Math.max(last, im.run.finished || 0)
        })
        if (done + failed === 0) return
        lastSummary = { done: done, failed: failed, notStarted: notStarted, finished: last || nowMs, tookS: batchStarted ? ((last || nowMs) - batchStarted) / 1000 : 0 }
        var words = summaryWords()
        log(failed ? "warning" : "done", words)
        announce(words, failed > 0)
    }
    // "3 done", "2 done, 1 failed", "1 done, 1 not started" (the summary's counts, also its short form)
    function summaryCounts() {
        if (!lastSummary) return ""
        return lastSummary.done + " done" + (lastSummary.failed ? ", " + lastSummary.failed + " failed" : "")
               + (lastSummary.notStarted ? ", " + lastSummary.notStarted + " not started" : "")
    }
    function summaryWords() {
        if (!lastSummary) return ""
        var w = summaryCounts() + "."
        w += " Finished " + L.clockOnly(new Date(lastSummary.finished), clock24)
        if (lastSummary.tookS > 0) w += ", took " + L.pastWords(lastSummary.tookS)
        return w + "."
    }

    // ================================================================== the protected areas' mask (/api/mask-preview)
    function previewMask(id) {
        var im = byId[id]
        if (!im) return
        var protect = im.settings.protectOn ? im.settings.protect.slice() : []
        var key = protect.join(",")
        if (masks[id] && masks[id].key === key) return
        service.post("/api/mask-preview", { media_id: id, protect: protect, quick_protect: null }, function (err, data) {
            if (err || !data || !data.mask_url) { if (err) notice("The protected areas could not be shown. " + err.message, "", -1); return }
            var m = Object.assign({}, masks)
            m[id] = { url: service.mediaUrl(data.mask_url), key: key }
            masks = m
        }, { timeoutMs: 180000, quiet: true })
    }

    property Timer estimateTimer: Timer { interval: 300; onTriggered: s.fetchEstimate() }
    function refreshEstimate() { estimateTimer.restart() }
    onCheckedChanged: { movedNote = null; refreshEstimate() }
    onWorkingCountChanged: refreshEstimate()      // a card going off or back changes every time
    // the window never adds up per-image, one-card minutes. The service ignores a request's
    // mode and answers every mode for the images it is given (service/runner.py estimate), so:
    //   the batch as set (the cost band, the Upscale dialog): one question per settings group and the mode each image
    //     will run in; a mode's answer for its own images, plus Redux's answer for the ones it can't take (they run in
    //     Redux: "too large for Bolt"), summed over the groups;
    //   each mode's row: the time if that mode were chosen for every checked image, limits included: one question per
    //     settings group (mode left out), that mode's answer, plus Redux's answer for the images it refuses.
    //   The batch is the checked images that are ready; the rows describe the images the panel edits (its scope:
    //   ready, queued and failed ones), so a queued image being edited during a run still gets each mode's time.
    function fetchEstimate() {
        var list = readyChecked, edited = scope
        if (list.length === 0 && edited.length === 0) { estimate = null; estimateKey = ""; return }
        var groups = {}, runs = {}
        function keyOf(im) { var req = requestOf(im), mode = req.mode || "standard"; delete req.mode; return { req: req, mode: mode, k: JSON.stringify(req) } }
        list.forEach(function (im) {
            var o = keyOf(im), rk = o.k + "|" + o.mode
            if (!runs[rk]) runs[rk] = { settings: o.req, mode: o.mode, ids: [] }
            runs[rk].ids.push(im.id)
        })
        edited.forEach(function (im) {
            var o = keyOf(im)
            if (!groups[o.k]) groups[o.k] = { settings: o.req, ids: [] }
            groups[o.k].ids.push(im.id)
        })
        var myKey = Object.keys(runs).join("~") + "#" + Object.keys(groups).join("~") + "#" + list.concat(edited).map(function (im) { return im.id }).join(",")
        estimateKey = myKey
        // the batch as set and each mode's row carry the service's own facts beside their minutes: `warnings`, the
        // union of the warnings of every answer whose minutes they add (each warning once, by code, cards and words,
        // in the order first seen), and `measured`, whether every such answer said its
        // minutes rest on factors measured for these cards (false as soon as one says false or one does not say
        // while another does; left out when none says, since absent means unknown)
        var out = { minutes: 0, known: list.length > 0, modes: {}, warnings: [] }
        var lacking = {}
        function fold(target, key, m) {
            addWarnings(target.warnings, m && m.warnings)
            if (m && typeof m.measured === "boolean") target.measured = target.measured === undefined ? (m.measured && !lacking[key]) : (target.measured && m.measured)
            else { lacking[key] = true; if (target.measured !== undefined) target.measured = false }
        }
        var pending = 0
        function ask(ids, settings, cb) {
            ++pending
            service.post("/api/estimate", { media_ids: ids, settings: settings }, function (err, d) {
                if (estimateKey !== myKey) return
                cb(err, onWorkingCards(d, ids, settings))
                if (--pending === 0) estimate = out
            }, { quiet: true })
        }
        function refusedIds(m) { return (m && m.refused ? m.refused : []).map(function (x) { return x.media_id }).filter(function (x) { return !!x }) }
        function addRedux(ids, settings, add) {
            ask(ids, settings, function (e2, d2) {
                var s2 = d2 && d2.modes ? d2.modes.standard : null
                if (e2 || !s2 || s2.minutes === null || s2.minutes === undefined) add(null, null); else add(s2.minutes, s2)
            })
        }
        Object.keys(runs).forEach(function (rk) {
            var r = runs[rk]
            ask(r.ids, r.settings, function (err, d) {
                var m = d && d.modes ? d.modes[r.mode] : null
                var refused = r.mode !== "standard" ? refusedIds(m) : []
                if (err || !m || ((m.minutes === null || m.minutes === undefined) && refused.length < r.ids.length)) { out.known = false; return }
                if (m.minutes !== null && m.minutes !== undefined) { out.minutes += m.minutes; fold(out, "batch", m) }
                if (refused.length) addRedux(refused, r.settings, function (v, s2) { if (v === null) out.known = false; else { out.minutes += v; fold(out, "batch", s2) } })
            })
        })
        // each mode's row: the images that mode can take, at the settings choosing it would give them (a scale or Look
        // it can't make is moved, as setMode moves it: "Scale set to 2× for Bolt"), plus the ones too large for it
        // at their own settings in Redux (they stay in Redux)
        Object.keys(groups).forEach(function (k) {
            var g = groups[k]
            ;["standard", "fast", "turbo"].forEach(function (mk) {
                var rw = row(mk)
                // a mode's row is its time for the images it can take: the ones the planner refuses at their scale are
                // left out, as the cost band leaves them out ("About 2 h 13 min for 10 images"), never a blank row
                // (P5, v2 counted a group the planner refused whole as unknown)
                function counted(mm, ids) {
                    var refusedN = (mm && mm.refused ? mm.refused : []).length
                    if (!mm || ((mm.minutes === null || mm.minutes === undefined) && refusedN < ids.length)) { rw.known = false; return }
                    if (mm.minutes !== null && mm.minutes !== undefined) { rw.minutes += mm.minutes; rw.counted += ids.length - refusedN; fold(rw, mk, mm) }
                }
                if (mk === "standard") {
                    ask(g.ids, g.settings, function (err, d) {
                        if (err) { rw.known = false; return }
                        counted(d && d.modes ? d.modes.standard : null, g.ids)
                    })
                    return
                }
                var rules = rulesOf(mk)
                if (!rules.shown) return
                var fitted = JSON.parse(JSON.stringify(g.settings))
                if (fitted.scale > rules.maxScale) fitted.scale = rules.maxScale
                if (fitted.custom || rules.looks.indexOf(fitted.preset) < 0) {
                    delete fitted.custom; delete fitted.creativity; delete fitted.resemblance; delete fitted.restoration
                    fitted.preset = rules.looks.indexOf("Default") >= 0 ? "Default" : rules.looks[0]
                }
                var stays = g.ids.filter(function (id) { return L.refusesSize(byId[id], mk, rules) })
                var takes = g.ids.filter(function (id) { return stays.indexOf(id) < 0 })
                rw.refused += stays.length
                if (takes.length) ask(takes, fitted, function (err, d) {
                    var mm = d && d.modes ? d.modes[mk] : null
                    if (err || !mm) { rw.known = false; return }
                    if (!mm.available) { rw.available = false; rw.message = mm.message || ""; return }
                    if (mm.placeholder) { rw.placeholder = mm.placeholder; return }
                    counted(mm, takes)
                })
                // the ones too large for this mode run in Redux at their own settings; any the planner refuses at their
                // scale can't run at all and are left out, as above
                if (stays.length) ask(stays, g.settings, function (err, d) {
                    if (err) { rw.known = false; return }
                    counted(d && d.modes ? d.modes.standard : null, stays)
                })
            })
        })
        function row(mk) {
            if (!out.modes[mk]) out.modes[mk] = { minutes: 0, available: true, known: true, refused: 0, message: "", placeholder: "", counted: 0, warnings: [] }
            return out.modes[mk]
        }
    }
    // a warning list's union, in place: each {code, gpus, measured, message} once, by code, cards and words, in the
    // order first seen (the service's own rule for /api/estimate modes[m].warnings)
    function warningKey(w) { return String(w.code || "") + "|" + (w.gpus || []).join(",") + "|" + String(w.message || "") }
    function addWarnings(into, list) {
        var seen = {}
        into.forEach(function (w) { seen[warningKey(w)] = true })
        ;(list || []).forEach(function (w) {
            if (!w || seen[warningKey(w)]) return
            seen[warningKey(w)] = true
            into.push(JSON.parse(JSON.stringify(w)))
        })
        return into
    }
    // The batch's schedule, one source for the cost band's time left and finish and every row's clock (v3's
    // band divided the queue over every card and its rows used their own lanes, so with GPU 1 off the band said 2 h
    // 41 min for about 5 h of work and the first queued row started on the card that was off). Only the
    // cards that can take work have a lane: each finishes the image it runs (its own eta, on the cards the service gave
    // it), then the queue goes in order, each image on the card that frees first, for its own one-card minutes.
    // v6b:integrate: a queued image starts only while the planned peaks fit the memory
    // cap, as the service admits it (L.scheduleOf); the peak is the run's plan's, else its scale card's
    function plannedPeak(im) {
        var p = im.run && im.run.plan ? Number(im.run.plan.peak_ram_gb) : NaN
        if (!(p > 0)) {
            var st = im.run && im.run.effective ? im.run.effective : im.settings
            var sc = im.scales && st ? im.scales[String(st.scale)] : null
            p = sc ? Number(sc.peak_ram_gb) : NaN
        }
        return p > 0 ? p : 0
    }
    readonly property var schedule: {
        var ids = workingCards.map(function (w) { return w.gpu })
        if (!ids.length) ids = [0]
        var running = activeImages.filter(function (im) { return im.run.state !== "queued" && im.run.etaS > 0 })
                                  .map(function (im) { return { id: im.id, endMs: nowMs + im.run.etaS * 1000, cards: im.run.cards || [], peak: plannedPeak(im) } })
        var q = activeImages.filter(function (im) { return im.run.state === "queued" })
        q.sort(function (a, b) { return (a.run.queuePlace || 0) - (b.run.queuePlace || 0) })
        var cap = serviceSettings && Number(serviceSettings.ram_cap_gb) > 0 ? Number(serviceSettings.ram_cap_gb) : 0
        var r = L.scheduleOf(ids, running, q.map(function (im) { return { id: im.id, minutes: imageMinutes(im) || 0, peak: plannedPeak(im) } }), cap, nowMs)
        // while the service holds queued images for its processor check (or its runtime read), when they start is not
        // known: the batch's finish is not known, and no queued image has a time (the band said "Done around" as if
        // they started now, beside a status row saying nothing starts for up to an hour). The clock comes back
        // when the hold ends.
        if (checkHold !== "") {
            var at = {}
            Object.keys(r.at).forEach(function (k) { at[k] = q.some(function (im) { return im.id === k }) ? 0 : r.at[k] })
            return { at: at, endMs: r.endMs, leftS: 0, known: false, cards: ids.length, atOnce: r.atOnce, held: checkHold }
        }
        return { at: r.at, endMs: r.endMs, leftS: Math.max(0, (r.endMs - nowMs) / 1000), known: r.known, cards: ids.length, atOnce: r.atOnce, held: "" }
    }
    // the service's sentence for the first queued image it holds for its processor check or runtime read ("" when none)
    readonly property string checkHold: {
        for (var i = 0; i < activeImages.length; ++i) {
            var r = activeImages[i].run
            if (r.state === "queued" && L.checkWait(r) !== "") return String(r.message || "")
        }
        return ""
    }
    // when a queued image will be done (0 when its time is not known)
    function queuedFinish(target) { return schedule.at[target.id] || 0 }
    // The service's estimate on the cards that can take work. /api/estimate spreads a batch
    // over the configured cards (its answer's `cards`) and gives one image alone its single time on as many cards as the
    // split policy would give it; while a card is off, a batch is spread over the working cards instead, and one image
    // alone on more cards than work takes its one-card minutes from its own plan. Once the service counts only the
    // working cards (build script: /api/estimate's n_cards) this changes nothing.
    function onWorkingCards(d, ids, settings) {
        if (!d || !d.modes || !workers.length) return d
        var n = Number(d.cards) || cardCount || 1, w = workingCount
        if (w >= n) return d
        var out = JSON.parse(JSON.stringify(d))
        Object.keys(out.modes).forEach(function (mk) {
            var mm = out.modes[mk]
            if (!mm || mm.minutes === null || mm.minutes === undefined) return
            if ((mm.images || 0) > 1) { mm.minutes = Math.round(mm.minutes * n / w * 10) / 10; return }
            if ((mm.cards_per_image || 1) <= w) return
            var refused = (mm.refused || []).map(function (x) { return x.media_id })
            var one = ids.filter(function (id) { return refused.indexOf(id) < 0 })[0]
            var im = byId[one], sc = im && im.scales ? im.scales[String(settings.scale || 2)] : null
            var f = sc && sc.finish ? sc.finish[L.finishKey(mk)] : null
            mm.minutes = f && f.minutes !== undefined ? f.minutes : null
            mm.cards_per_image = w
        })
        return out
    }
    // One image alone has one time: the service's single time on as many cards as can take work, the figure the band,
    // the mode row and the Upscale dialog's foot give it (its row and its queue row said its one-card 32 min
    // beside the band's 24 min). Every other ready row keeps its one-card time.
    function aloneMinutes(im) {
        var sc = im.scales ? im.scales[String(im.settings.scale)] : null
        var f = sc && sc.finish && sc.finish.single ? sc.finish.single[L.finishKey(im.settings.mode)] : null
        if (!f || f.minutes === undefined || f.minutes === null) return imageMinutes(im)
        return (f.cards || 1) <= workingCount ? f.minutes : imageMinutes(im)
    }
    function readyMinutes(im) { return readyChecked.length === 1 && readyChecked[0].id === im.id ? aloneMinutes(im) : imageMinutes(im) }
    // an image's own time in its own mode, from its media record (the planner's minutes times the mode's factor)
    function imageMinutes(im) {
        var sc = im.scales ? im.scales[String(im.settings.scale)] : null
        if (!sc || !sc.finish) return null
        var f = sc.finish[L.finishKey(im.settings.mode)]
        return f && f.minutes !== undefined ? f.minutes : null
    }

    // ================================================================== persistence (the state folder's own file)
    function newImageDefaults() {
        if (!prefs) return null
        return prefs.value("newImages", null)
    }
    function storedSettings() {
        if (!prefs) return {}
        return prefs.value("itemSettings", {}) || {}
    }
    function storeSettings() {
        if (!prefs || service.fixtureMode) return
        var m = {}
        // with the mode it was chosen in, so a restart fits it again (fitChosen) and keeps its limit's words
        images.forEach(function (im) {
            if (!im.run || isEditable(im)) { var st = L.copySettings(im.settings); if (im.limitMode) st.mode = im.limitMode; m[im.id] = st }
        })
        prefs.setValue("itemSettings", m)
    }

    // ================================================================== fixtures: read once, as the service would answer
    function loadFixture(f) {
        if (!f) return
        if (f.clock) setClock(f.clock)
        if (f.platform && f.platform.clock24 !== undefined) clock24 = !!f.platform.clock24
        var stored = f.item_settings || {}
        // the recorded /health first: the chosen modes are fitted by its rules (fitChosen), as the live window's are
        health = f.health || null
        mergeInputs((f.inputs || { items: [] }).items || [], false)
        var list = images.slice()
        for (var i = 0; i < list.length; ++i) if (stored[list[i].id]) {
            // a record that names a Look takes that Look's values, as choosing it does (L.settingsFrom; v2 kept
            // Default's 50 / 60 / 35 under "Light")
            var im = Object.assign({}, list[i]); im.settings = L.settingsFrom(stored[list[i].id]); im.tooLarge = tooLargeWords(im)
            // the mode the record was chosen in (an older recording's limit fields name it), fitted by the service's
            // answer for the image: the limit's words are derived, never taken from the recording
            var rec = stored[list[i].id]
            fitChosen(im, rec.limitMode || (rec.limit ? "fast" : im.settings.mode))
            if (stored[list[i].id].refused) im.refused = stored[list[i].id].refused
            list[i] = im
        }
        images = list
        var jobs = ((f.jobs || {}).jobs || []).slice().sort(function (a, b) { return String(a.created).localeCompare(String(b.created)) })
        health = f.health || null
        mergeJobs(jobs)
        jobsSeen = true
        var lv = {}
        var li = (f.live || {}).items || []
        for (var k = 0; k < li.length; ++k) lv[li[k].job_id + "/" + li[k].item_id] = li[k]
        live = lv
        controls = f.controls || null
        serviceSettings = f.settings || null
        chosenVersions = f.chosen_versions || {}
        activity = f.activity || []
        healthSeen = true
        var scene = f.scene || {}
        if (scene.lostEngine) { lostEngine = true; lostSince = nowMs - (scene.lostSeconds || 4) * 1000; restartAttempt = scene.restartAttempt || 0 }
        if (scene.batch) {
            batchIds = scene.batch.ids || images.map(function (im) { return im.id })
            batchStarted = scene.batch.started ? new Date(scene.batch.started).getTime() : nowMs
            if (scene.batch.summary) lastSummary = { done: scene.batch.summary.done, failed: scene.batch.summary.failed,
                                                     finished: new Date(scene.batch.summary.finished).getTime(), tookS: scene.batch.summary.tookS }
        }
        // pausing and paused come from the service's /health answer (engine.paused), never from a fixture flag
        // a restored session says so once, as the live window does after its first answer (5.5)
        if (scene.restored) { restoredCount = scene.restored; notice("Restored " + L.plural(scene.restored, "image", "images") + " from the last session.", "", -1) }
        if (scene.startingSeconds !== undefined) engineStartMs = nowMs - scene.startingSeconds * 1000
        // the recorded /health says it (engine.start.first_start); a design fixture's scene flag still says it too
        firstStart = !!scene.firstStart || firstStartOf(f.health) === true
        var c = {}
        ;(scene.checked || images.map(function (im) { return im.id })).forEach(function (id) { c[id] = true })
        checked = c
        viewedId = scene.viewed || (images.length ? images[0].id : "")
        // times are asked of the (recorded) service like any live answer: Service.qml answers /api/estimate by the
        // service's own rule for exactly the images asked about
        estimate = null
        refreshEstimate()
    }
    function estimateFromFixture(d) {
        var total = { minutes: 0, modes: {}, known: !!d.modes }
        for (var mk in d.modes || {}) {
            var mm = d.modes[mk]
            total.modes[mk] = { minutes: mm.minutes || 0, available: !!mm.available, refused: (mm.refused || []).length, message: mm.message || "" }
        }
        var mode = (L.shared(readyChecked, "mode")) || "standard"
        total.minutes = total.modes[mode] ? total.modes[mode].minutes : 0
        if (d.total_minutes !== undefined) total.minutes = d.total_minutes
        return total
    }
}
