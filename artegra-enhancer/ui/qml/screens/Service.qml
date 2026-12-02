import QtQuick

// The window's client for its own engine service (docs/HOST-CONTRACT.md): the host gives the endpoint and the per-run
// token; only http://127.0.0.1 on ports 18950-18969 is accepted; JSON requests carry the token as a Bearer header and
// picture requests carry it in their local URL (QML Image cannot attach headers). Nothing else is ever contacted.
// Demo state fixtures: when the host gives a fixture, every answer comes from its recorded service answers
// instead of the network, in the same shapes, through the same callbacks, so the screens' model reads a fixture exactly
// as it reads a live answer. A fixture answers requests that change things with the service's plain acceptance and
// keeps its recording as it is.
QtObject {
    id: svc
    property string endpoint: ""
    property string token: ""
    property var fixture: null
    readonly property bool fixtureMode: fixture !== null && fixture !== undefined
    readonly property bool addressOk: /^http:\/\/127\.0\.0\.1:189[56][0-9]$/.test(endpoint) && token !== ""
    readonly property bool connected: fixtureMode || addressOk
    property int timeoutMs: 8000
    property var pending: []
    // what the window asked for (every request but a GET): always kept from a fixture; kept from the live service
    // only when a walk turns keepSent on (tests/qa/early_wp3_drive.py: no request carries a field the service does
    // not list), so a person's window keeps nothing; the last 2000 only
    property var sent: []
    property bool keepSent: false
    signal requestFailed(string method, string path, var error)

    function url(path) {
        if (!addressOk) return ""
        var p = String(path)
        return endpoint + (p.charAt(0) === "/" ? p : "/" + p)
    }
    // A picture: the engine's own address with the token, or the fixture's file for that image.
    function mediaUrl(path) {
        if (!path) return ""
        var p = String(path)
        if (fixtureMode) {
            // full detail: the demo's pictures are their own full detail, so a recording answers no region, unless it
            // recorded the service failing one (region_error: the address of an answer that did not load)
            if (/\/api\/media\/[^/]+\/region/.test(p)) return fixture.region_error ? String(fixture.region_error) : ""
            var m = p.match(/\/api\/media\/([^/]+)\/(thumb|proxy|region|mask)/)
            var media = fixture.media || {}
            if (m && media[m[1]] && m[2] === "mask") return media[m[1]].mask || ""
            // a version's own result when the recording has one ("result@job/item"; Compare's versions differ)
            var jm = p.match(/[?&]job=([^&]+)&item=([^&]+)/)
            if (m && media[m[1]] && /kind=result/.test(p) && jm && media[m[1]]["result@" + jm[1] + "/" + jm[2]]) return media[m[1]]["result@" + jm[1] + "/" + jm[2]]
            if (m && media[m[1]] && /kind=result/.test(p)) return media[m[1]].result || ""
            if (m && media[m[1]]) return media[m[1]][m[2]] || media[m[1]].proxy || ""
            var l = p.match(/\/api\/jobs\/[^/]+\/items\/[^/]+\/(live|live-thumb|live-pass|live-region)\.jpg/)
            var lm = p.match(/[?&]media=([^&]+)/)
            if (l && lm && media[lm[1]]) return media[lm[1]].live || media[lm[1]].proxy || ""
            return ""
        }
        var u = url(p)
        return u === "" ? "" : u + (u.indexOf("?") >= 0 ? "&" : "?") + "token=" + encodeURIComponent(token)
    }
    function errorFor(status, data, timedOut) {
        if (timedOut) return { code: "timeout", status: 0, message: "The engine did not answer in time. It may be busy; the window keeps trying." }
        if (status === 0) return { code: "unreachable", status: 0, message: "The engine is not answering." }
        if (data && data.error) return { code: String(data.error.code || ("http_" + status)), status: status,
                                         message: String(data.error.message || "The engine did not accept the request."),
                                         log_ref: data.error.log_ref ? String(data.error.log_ref) : "", data: data.error.data || null }
        return { code: "http_" + status, status: status, message: "The engine did not accept the request." }
    }
    function fixtureAnswer(method, path, body) {
        var f = fixture, p = String(path).replace(/\?.*$/, "")
        if (method === "GET") {
            if (p === "/health") return f.health || null
            if (p === "/api/inputs") return f.inputs || { items: [] }
            if (p === "/api/jobs") return f.jobs || { jobs: [] }
            if (p === "/api/live") return f.live || { seq: 0, items: [] }
            if (p === "/api/settings") return f.settings || {}
            if (p === "/api/controls") return f.controls || null
            var j = p.match(/^\/api\/jobs\/([^/]+)$/)
            if (j) { var all = (f.jobs || { jobs: [] }).jobs; for (var i = 0; i < all.length; ++i) if (all[i].id === j[1]) return all[i] }
            return null
        }
        if (p === "/api/estimate") return estimateAnswer(f, body)
        if (p === "/api/mask-preview") return body && body.media_id ? { mask_url: "/api/media/" + body.media_id + "/mask/demo" } : null
        if (p === "/api/plan") {
            var key = body ? body.width + "x" + body.height + "@" + body.scale + ":" + (body.mode || "standard") : ""
            return (f.plans && f.plans[key]) || null
        }
        return { ok: true, fixture: true }
    }
    // POST /api/estimate answered from a recording by the service's own rule (service/runner.py estimate): for
    // exactly the images asked about, each image's recorded plan for the asked scale (/api/inputs scales[s]: ok,
    // finish.standard / fast / single, fast_refusal); one image alone takes its `single` time, a batch
    // spreads the one-card minutes over the cards in use; images a mode can't make are listed as refused. Turbo reads
    // unavailable unless the recording's /health reports it; then its time is the brief's placeholder (6.4).
    // Python's round(x, 1) on the same double: the nearer tenth by the exact values, a tie to the even one (x * 10
    // alone rounds 53.149999… up to 53.2, where the service says 53.1)
    function round1(x) {
        var n = Math.floor(x * 10)
        var lo = n / 10, hi = (n + 1) / 10, dl = x - lo, dh = hi - x
        if (dl < 0) return round1(x - 1e-12)
        return dl < dh ? lo : (dh < dl ? hi : (n % 2 === 0 ? lo : hi))
    }
    function estimateAnswer(f, body) {
        var ids = body && body.media_ids ? body.media_ids : []
        var scale = String((body && body.settings && body.settings.scale) || 2)
        var items = ((f.inputs || {}).items) || [], byId = {}
        for (var i = 0; i < items.length; ++i) byId[items[i].id] = items[i]
        var st = f.settings || {}
        var cards = Math.max(1, (st.gpus || st.available_gpus || [0]).length)
        var eng = f.health && f.health.engine ? f.health.engine : {}
        var fastNow = eng.fast || { available: false }
        var rows = { standard: [], fast: [] }, refused = { standard: [], fast: [] }, warned = { standard: [], fast: [] }
        // v6: images whose engine starts again after another classic image in it (finish.engine_start_s, the
        // service's own figure), counted as the service counts them (engine_options.with_engine_starts); a recording knows
        // of no engine warm now, so the first image on each card starts none
        var fresh = { standard: 0, fast: 0 }, startS = { standard: 0, fast: 0 }
        ids.forEach(function (m) {
            var rec = byId[m], sc = rec && rec.scales ? rec.scales[scale] : null
            if (!sc || !sc.ok) {
                var why = sc ? (sc.reason || "") : "This image is no longer in the list. Add it again."
                refused.standard.push({ media_id: m, reason: why }); refused.fast.push({ media_id: m, reason: why }); return
            }
            var fin = sc.finish || {}, single = fin.single || {}
            // the planned peak the service's admission counts (scales[s].peak_ram_gb)
            var peak = Number(sc.peak_ram_gb || 0)
            rows.standard.push([fin.standard.minutes, single.standard || fin.standard, peak])
            warned.standard.push(sc.warnings || [])
            if (fin.engine_start_s) { fresh.standard += 1; startS.standard = fin.engine_start_s }
            if (!fin.fast || fin.fast_refusal) refused.fast.push({ media_id: m, reason: fin.fast_refusal ? fin.fast_refusal.message : "Bolt is not available. Choose Redux." })
            else {
                rows.fast.push([fin.fast.minutes, single.fast || fin.fast, peak]); warned.fast.push(sc.warnings || [])
                if (fin.engine_start_s) { fresh.fast += 1; startS.fast = fin.engine_start_s }
            }
        })
        // modes[m].measured and .warnings by the service's rule (service/ui_facts.py mode_facts):
        // measured only when the mode is available with minutes, every card in use has a memory profile the service
        // calls measured (/health engine.memory.profiles[i].measured; never worked out here from a card's name), and
        // the speed port is off (/health engine.speed_port.on); warnings, the union of the scales[s].warnings of the
        // images that mode takes, each once, in the order first seen
        var profiles = eng.memory && eng.memory.profiles ? eng.memory.profiles : []
        var factorsMeasured = profiles.length > 0 && profiles.every(function (p) { return p && p.measured === true })
                              && !(eng.speed_port && eng.speed_port.on === true)
        function union(lists) {
            var out = [], seen = {}
            lists.forEach(function (ws) {
                (ws || []).forEach(function (w) {
                    var k = String(w.code || "") + "|" + (w.gpus || []).join(",") + "|" + String(w.message || "")
                    if (seen[k]) return
                    seen[k] = true
                    out.push(JSON.parse(JSON.stringify(w)))
                })
            })
            return out
        }
        // Python's sum() of floats (3.12 and later): Neumaier's compensated sum, as the service adds them
        function pysum(vs) {
            var s = 0, comp = 0
            for (var k = 0; k < vs.length; ++k) {
                var v = vs[k], t = s + v
                comp += Math.abs(s) >= Math.abs(v) ? (s - t) + v : (v - t) + s
                s = t
            }
            return s + comp
        }
        // (service/runner.py _lanes): [makespan, most at once] of rows [minutes, peak] started in order on the
        // cards; the next image takes a free card only when the planned peaks running and its own fit the cap (null: no
        // limit), else it waits for one to end, and the images after it wait too
        function lanes(rs, cap) {
            var free = [], running = [], t = 0, end = 0, most = 0
            for (var c = 0; c < Math.max(1, cards); ++c) free.push(0)
            for (var i = 0; i < rs.length; ++i) {
                var minutes = rs[i][0], peak = rs[i][1], lane = 0, on = []
                while (true) {
                    lane = 0
                    for (var k = 1; k < free.length; ++k) if (free[k] < free[lane]) lane = k
                    t = Math.max(t, free[lane])
                    on = running.filter(function (r) { return r[0] > t })
                    if (cap === null || !on.length || pysum(on.map(function (r) { return r[1] })) + peak <= cap) break
                    t = Math.min.apply(null, on.map(function (r) { return r[0] }))
                }
                on.push([t + minutes, peak])
                running = on
                free[lane] = t + minutes
                end = Math.max(end, t + minutes)
                most = Math.max(most, on.length)
            }
            return [end, most]
        }
        // the memory cap the service's estimate reads (its Settings), as runner.memory_spread uses it
        var ramCap = Number(st.ram_cap_gb !== undefined ? st.ram_cap_gb : ((f.health && f.health.limits) || {}).ram_cap_gb)
        function total(rs) {
            if (!rs.length) return [null, 0, 0]
            if (rs.length === 1) return [rs[0][1].minutes, rs[0][1].cards || 1, 1]
            var spread = pysum(rs.map(function (r) { return r[0] })) / Math.max(1, cards)
            if (cards <= 1) return [round1(spread), 1, 1]
            var pairs = rs.map(function (r) { return [r[0], r[2]] })
            var free = lanes(pairs, null), held = lanes(pairs, ramCap)
            return [round1(held[0] > free[0] ? held[0] : spread), 1, held[1]]
        }
        var modes = {}
        // engine_options.with_engine_starts, as the service counts them (spread over the cards)
        function withStarts(minutes, key) {
            var starts = Math.max(0, fresh[key] - cards)
            if (minutes === null || !starts) return minutes
            var add = starts * startS[key] / 60
            return round1(minutes + (rows[key].length === 1 ? add : add / cards))
        }
        ;["standard", "fast"].forEach(function (key) {
            var t = total(rows[key])
            t[0] = withStarts(t[0], key)
            var available = key === "standard" || !!fastNow.available
            modes[key] = { available: available, minutes: t[0], images: rows[key].length,
                           cards_per_image: t[1] || null, at_once: t[2] || null, refused: refused[key], reason: key === "standard" ? null : (fastNow.reason || null),
                           message: key === "standard" ? null : (fastNow.message || null),
                           measured: available && t[0] !== null && factorsMeasured, warnings: union(warned[key]) }
        })
        var tu = eng.turbo || { available: false }
        // Turbo has no minutes in this build, so its figure is never measured; the demo's Turbo row takes Bolt's images
        modes.turbo = tu.available ? { available: true, minutes: null, placeholder: "[estimate]", images: rows.fast.length, refused: refused.fast,
                                       measured: false, warnings: union(warned.fast) }
                                   : { available: false, minutes: null, images: 0, refused: [], reason: tu.reason || "not_proven", message: tu.message || "Turbo is not available in this build.",
                                       measured: false, warnings: [] }
        return { scale: Number(scale), images: ids.length, cards: cards, modes: modes, basis: "the planner's minutes times each mode's factor; times are about" }
    }
    function keep(method, path, body) {
        if (method !== "GET") sent = sent.concat([{ method: method, path: String(path), body: body === undefined ? null : JSON.parse(JSON.stringify(body)) }]).slice(-2000)
    }
    function request(method, path, body, callback, options) {
        var opts = options || {}
        if (fixtureMode) {
            // what the window asked for, kept so tests can read the requests a fixture run made (the job-store diff, G4)
            keep(method, path, body)
            var answer = fixtureAnswer(method, path, body)
            Qt.callLater(function () { if (callback) callback(answer === null ? { code: "not_recorded", status: 404, message: "Not in this recording." } : null, answer, 200) })
            return null
        }
        if (keepSent) keep(method, path, body)
        var full = url(path)
        if (full === "") {
            if (callback) callback({ code: "not_connected", status: 0, message: "The engine is not connected yet." }, null, 0)
            return null
        }
        var xhr = new XMLHttpRequest()
        var rec = { xhr: xhr, done: false, deadline: Date.now() + (opts.timeoutMs || timeoutMs) }
        function finish(err, data, status) {
            if (rec.done) return
            rec.done = true
            var i = svc.pending.indexOf(rec)
            if (i >= 0) { var p = svc.pending.slice(); p.splice(i, 1); svc.pending = p }
            if (err && !opts.quiet) svc.requestFailed(method, String(path), err)
            if (callback) callback(err, data, status)
        }
        rec.finish = finish
        xhr.onreadystatechange = function () {
            if (xhr.readyState !== XMLHttpRequest.DONE || rec.done) return
            var data = null
            if (xhr.responseText && xhr.responseText.length > 0) {
                try { data = JSON.parse(xhr.responseText) } catch (e) {
                    if (xhr.status >= 200 && xhr.status < 300) { finish({ code: "bad_json", status: xhr.status, message: "The engine sent an answer the window could not read." }, null, xhr.status); return }
                }
            }
            if (xhr.status >= 200 && xhr.status < 300) finish(null, data, xhr.status)
            else finish(errorFor(xhr.status, data, false), data, xhr.status)
        }
        pending = pending.concat([rec])
        try {
            xhr.open(method, full)
            xhr.setRequestHeader("Authorization", "Bearer " + token)
            if (body !== undefined && body !== null) { xhr.setRequestHeader("Content-Type", "application/json"); xhr.send(JSON.stringify(body)) }
            else xhr.send()
        } catch (e) {
            finish({ code: "request_failed", status: 0, message: "The engine did not accept the request." }, null, 0)
        }
        return rec
    }
    function get(path, cb, o) { return request("GET", path, null, cb, o) }
    function post(path, body, cb, o) { return request("POST", path, body || {}, cb, o) }
    function del(path, cb, o) { return request("DELETE", path, null, cb, o) }
    // timeouts: a request that has not answered by its deadline ends as "timeout" (the window keeps trying)
    property Timer watchdog: Timer {
        interval: 500; repeat: true; running: svc.pending.length > 0
        onTriggered: {
            var now = Date.now(), list = svc.pending.slice()
            for (var i = 0; i < list.length; ++i) if (!list[i].done && now > list[i].deadline) {
                try { list[i].xhr.abort() } catch (e) {}
                list[i].finish(svc.errorFor(0, null, true), null, 0)
            }
        }
    }
    function abortAll() {
        var list = pending.slice()
        pending = []
        for (var i = 0; i < list.length; ++i) { list[i].done = true; try { list[i].xhr.abort() } catch (e) {} }
    }
}
