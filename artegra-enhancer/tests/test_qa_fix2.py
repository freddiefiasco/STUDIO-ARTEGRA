"""v6b:qa-fix-2 (30 Nov 2026): the defects v6b:qa-2 found at 002ac026f, each fixed at its root and tested here (red at
002ac026f unless a test says it is a guard).

  named in comments and docs), and the suite's scan test passed wherever the list was absent without saying so.
  /api/items/settings with no job and no item, and the held start was posted again as it was.
  again, or a finished one upscaled again, while the engine was away) was cancelled when the refresh's answer came
  before the repost's: the earlier job counted as newer than the hold, put the row back on its old run, and the start's
  own job was then cancelled as taken out of the batch. (Try again itself requeues the failed run and is not held.)

Harness: Session.qml with a scripted service that answers as the service does (service/runner.py create_job and
set_item_settings, service/store.py find_request): a job is made from the posted request and keeps its settings; the same
request id with the same request gives that job back, and with another request is refused with request_conflict and the
id's job; GET /api/jobs/<id> reads one job; /api/items/settings takes new settings for a queued image only. `gone` makes
the engine not answer; `lose` makes a start reach the service while its answer is lost (a timeout). Nothing starts a
service, and nothing uses a graphics card.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_the_public_scan_had_the_private_word_list():
    """The scan's test (tests/test_qa_fix1.py) runs the private-word checks only where .local/private-terms.txt is, and
    passed without them in every clone the rounds used, so a pass there was read as a full one while six tracked lines
    failed the full scan. This test is skipped, with this reason in the summary, where the list is absent (CI, a fresh
    clone), and passes only where the list was read and the whole scan passed with it. The suite's header says the same."""
    from tools import public_scan
    if not public_scan.FORBIDDEN:
        pytest.skip("No .local/private-terms.txt in this tree: the public scan ran its generic checks only, so this is "
                    "not a full pass. Run it where the list is before a package.")
    assert public_scan.scan(ROOT) == []


def test_the_suites_header_says_whether_the_list_was_there():
    import importlib.util
    spec = importlib.util.spec_from_file_location("suite_conftest", ROOT / "tests" / "conftest.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    from tools import public_scan
    line = mod.pytest_report_header(None)
    assert line == mod.scan_line() and line.startswith("public scan: ")
    assert ("private-word list found" in line) == bool(public_scan.FORBIDDEN)

    class Reporter:
        lines = []

        def write_line(self, text):
            self.lines.append(text)
    mod.pytest_terminal_summary(Reporter(), 0, None)
    assert Reporter.lines == [line], "said again before the summary, which -q keeps"


# ====================================================================================== the window: Session.qml, scripted
pytest.importorskip("PySide6")

from tests.test_early_fix import fx  # noqa: E402
from tests.test_early_wp3_session import js, make, mid, qapp, spin  # noqa: E402,F401

SERVICE = '''import QtQuick
import "logic.js" as L
QtObject {
    id: root
    property var svc: QtObject {
        property bool fixtureMode: true
        property bool connected: true
        property var sent: []
        property var answer: null          // a test's own answer, before the service's
        property bool gone: false          // the engine does not answer
        property int lose: 0               // the next starts reach the service, and their answers are lost
        property bool startAtOnce: false   // a new job's images are on a card at once
        property var made: ({})            // request id: { k: the request, id: its job }
        property var jobs: ({})
        property var order: []
        property int n: 0
        function copy(x) { return JSON.parse(JSON.stringify(x)) }
        function mediaUrl(p) { return String(p) }
        function url(p) { return String(p) }
        function seed(job) { var j = copy(jobs); j[job.id] = copy(job); jobs = j; order = order.concat([job.id]) }
        function reply(method, path, body) {
            if (gone) return { err: { code: "unreachable", status: 0, message: "The engine is not answering." } }
            if (method === "POST" && path === "/api/jobs") {
                var rid = body.client_request_id, k = JSON.stringify(body), hit = made[rid]
                if (hit && hit.k !== k) return { err: { code: "request_conflict", status: 409, message: "This request id was already used for a different upscale.", data: { job_id: hit.id } } }
                if (hit) return { err: null, data: copy(jobs[hit.id]) }
                n = n + 1
                var st = body.settings || {}, at = new Date(Date.now() + n).toISOString(), id = "j" + n
                var job = { id: id, created: at, client_request_id: rid, settings: copy(st), output_dir: body.output_dir || "", state: "queued",
                            items: body.media_ids.map(function (m, i) {
                                return { id: "i00" + (i + 1), media_id: m, state: startAtOnce ? "running" : "queued", progress: 0, stage: 0, stages: 1,
                                         effective: { mode: st.mode || "standard", scale: st.scale, preset: st.preset || "Default" },
                                         run: { mode: st.mode || "standard", cards: startAtOnce ? [0] : [] }, timings: { queued: at } } }) }
                var m = copy(made); m[rid] = { k: k, id: id }; made = m
                seed(job)
                if (lose > 0) { lose = lose - 1; return { err: { code: "timeout", status: 0, message: "The engine did not answer in time." } } }
                return { err: null, data: copy(job) }
            }
            if (method === "GET" && path.indexOf("/api/jobs?") === 0) return { err: null, data: { jobs: order.map(function (i) { return copy(jobs[i]) }) } }
            var one = /^[/]api[/]jobs[/]([^/]+)$/.exec(path)
            if (method === "GET" && one) return jobs[one[1]] ? { err: null, data: copy(jobs[one[1]]) } : { err: { code: "not_found", status: 404, message: "That job is not in the list." } }
            if (method === "POST" && path === "/api/items/settings") {
                var took = [], refused = [], j2 = copy(jobs)
                body.items.forEach(function (r) {
                    var it = j2[r.job_id] ? j2[r.job_id].items.filter(function (x) { return x.id === r.item_id })[0] : null
                    if (!it || it.state !== "queued") { refused.push({ job_id: r.job_id, item_id: r.item_id, reason: "It has started." }); return }
                    it.effective = { mode: body.settings.mode || "standard", scale: body.settings.scale, preset: body.settings.preset || "Default" }
                    took.push({ job_id: r.job_id, item_id: r.item_id })
                })
                jobs = j2
                return { err: null, data: { updated: took, refused: refused } }
            }
            if (method === "POST" && /[/]cancel$/.test(path)) return { err: null, data: { ok: true } }
            return null
        }
        function request(method, path, body, cb) {
            sent = sent.concat([{ method: method, path: String(path), body: body ? copy(body) : null }])
            var a = (answer ? answer(method, String(path), body) : null) || reply(method, String(path), body) || { err: null, data: { ok: true } }
            Qt.callLater(function () { if (cb) cb(a.err || null, a.data === undefined ? null : a.data, a.err ? (a.err.status || 0) : 200) })
        }
        function get(p, cb, o) { request("GET", p, null, cb) }
        function post(p, b, cb, o) { request("POST", p, b || {}, cb) }
        function del(p, cb, o) { request("DELETE", p, null, cb) }
    }
    property var prefsStore: ({})
    property var prefs: QtObject {
        function value(k, d) { return root.prefsStore.hasOwnProperty(k) ? JSON.parse(JSON.stringify(root.prefsStore[k])) : d }
        function setValue(k, v) { var m = Object.assign({}, root.prefsStore); m[k] = JSON.parse(JSON.stringify(v)); root.prefsStore = m }
        function legacy(a, b) { return null }
    }
    property var notices: []
    property var s: Session { service: root.svc; prefs: root.prefs; onNotice: (t, a, d) => root.notices = root.notices.concat([t]) }
}'''


def session(qapp, idx=(4, 5)):
    engine, root = make(qapp, SERVICE)
    js(root, "s.loadFixture(%s)" % json.dumps(fx("64gb", list(idx))))
    spin(qapp)
    js(root, "notices = []")
    return root


def sent(root, path):
    return [r for r in js(root, "svc.sent") if r["path"] == path]


def job_posts(root):
    return [p["body"] for p in sent(root, "/api/jobs") if p["method"] == "POST"]


def row(root, i):
    return js(root, f's.byId["{mid(i)}"]')


def word(root, i):
    return js(root, f'L.statusOf(s.byId["{mid(i)}"], null)')


def service_items(root):
    """every image the scripted service holds: (job, item, media, state, scale)"""
    out = []
    for jid in js(root, "svc.order"):
        job = js(root, f'svc.jobs["{jid}"]')
        out += [(jid, it["id"], it["media_id"], it["state"], it["effective"]["scale"]) for it in job["items"]]
    return out


def hold(qapp, idx=(4, 5), lose=False, drafts=False):
    """a start the engine does not answer (gone), or one that reached the service with its answer lost (lose)"""
    root = session(qapp, idx)
    js(root, "svc.lose = 1" if lose else "svc.gone = true")
    js(root, f's.startGroups("Out", {str(drafts).lower()}, {str(drafts).lower()}, false)')
    spin(qapp, 8)
    for i in idx:
        assert word(root, i)["word"] == "Waiting for the engine", word(root, i)
    return root


def change(root, i, scale=4):
    js(root, f's.checked = {{ "{mid(i)}": true }}; s.setScale({scale})')


def back(qapp, root):
    js(root, "svc.gone = false; s.releaseHeld()")
    spin(qapp, 12)


def test_a_held_row_is_editable_and_its_change_waits_with_the_start(qapp):
    """
    never sent as settings for an image with no job (the defect posted items [{job_id '', item_id ''}])."""
    root = hold(qapp)
    assert js(root, f's.isEditable(s.byId["{mid(4)}"])') is True
    change(root, 4)
    spin(qapp, 6)
    assert row(root, 4)["settings"]["scale"] == 4
    assert sent(root, "/api/items/settings") == []


def test_a_change_made_while_the_start_waits_for_the_engine_goes_with_it(qapp):
    """The engine never got the first post: when it answers, the changed image goes at its new scale under the start's
    own request id, and the image left as it was goes after it as a new request. One job per image, at the row's scale."""
    root = hold(qapp)
    first = job_posts(root)[0]
    change(root, 4)
    back(qapp, root)
    posts = job_posts(root)
    assert posts[1] == {"client_request_id": first["client_request_id"], "media_ids": [mid(4)],
                        "settings": dict(first["settings"], scale=4), "output_dir": "Out"}, posts
    assert posts[2]["media_ids"] == [mid(5)] and posts[2]["settings"] == first["settings"]
    assert posts[2]["client_request_id"] != first["client_request_id"]
    items = service_items(root)
    assert sorted((m, sc) for _, _, m, _, sc in items) == [(mid(4), 4), (mid(5), 2)], items
    assert row(root, 4)["settings"]["scale"] == 4 and row(root, 4)["run"]["jobId"] == items[0][0]
    assert row(root, 5)["run"]["jobId"] == items[1][0]
    assert sent(root, "/api/items/settings") == [] and not [r for r in js(root, "svc.sent") if r["path"].endswith("/cancel")]
    assert js(root, "notices") == ["2 images wait for the engine."]


def test_a_change_to_every_image_of_a_held_start_goes_as_that_start(qapp):
    root = hold(qapp)
    first = job_posts(root)[0]
    js(root, f's.checked = {{ "{mid(4)}": true, "{mid(5)}": true }}; s.setScale(4)')
    back(qapp, root)
    posts = job_posts(root)
    assert len(posts) == 2 and posts[1] == dict(first, settings=dict(first["settings"], scale=4)), posts
    assert [sc for *_, sc in service_items(root)] == [4, 4]


def test_undo_of_a_change_made_while_held_leaves_the_start_as_it_was(qapp):
    root = hold(qapp)
    first = job_posts(root)[0]
    change(root, 4)
    js(root, "s.undo()")
    spin(qapp, 4)
    assert row(root, 4)["settings"]["scale"] == 2
    back(qapp, root)
    assert job_posts(root) == [first, first], "the same request again, as H2-2 sends it"
    assert sent(root, "/api/items/settings") == []


def test_a_first_post_that_reached_the_service_takes_the_change_made_while_it_waited(qapp):
    """The first post reached the service and its answer was lost (a timeout), so a job holds both images at 2x. The
    changed start is posted under the same id; the service answers that the id has its job (request_conflict), the window
    reads that job, and the change goes to it for the changed image: no second job, and nothing posted under a new id."""
    root = hold(qapp, lose=True)
    rid = job_posts(root)[0]["client_request_id"]
    change(root, 4)
    back(qapp, root)
    assert [p["client_request_id"] for p in job_posts(root)] == [rid, rid]
    assert [r["path"] for r in js(root, "svc.sent") if r["method"] == "GET" and r["path"].startswith("/api/jobs/")] == ["/api/jobs/j1"]
    follow = sent(root, "/api/items/settings")
    assert [f["body"]["items"] for f in follow] == [[{"job_id": "j1", "item_id": "i001"}]] and follow[0]["body"]["settings"]["scale"] == 4
    assert service_items(root) == [("j1", "i001", mid(4), "queued", 4), ("j1", "i002", mid(5), "queued", 2)]
    assert row(root, 4)["settings"]["scale"] == 4 and row(root, 4)["run"]["jobId"] == "j1"
    assert row(root, 5)["settings"]["scale"] == 2 and row(root, 5)["run"]["jobId"] == "j1"
    assert js(root, "s.held.length") == 0


def test_the_late_job_the_refresh_finds_takes_the_change(qapp):
    """The same late job, found by the refresh before the engine's next answer: the rows take it, the changed one keeps
    its settings and sends them for that job; the start then goes again as it was and the service gives that job back."""
    root = hold(qapp, lose=True)
    change(root, 4)
    js(root, "s.refreshJobs()")
    spin(qapp, 8)
    assert row(root, 4)["run"]["jobId"] == "j1" and row(root, 4)["settings"]["scale"] == 4
    assert [f["body"]["items"] for f in sent(root, "/api/items/settings")] == [[{"job_id": "j1", "item_id": "i001"}]]
    back(qapp, root)
    assert len(js(root, "svc.order")) == 1 and service_items(root)[0][4] == 4
    assert row(root, 4)["settings"]["scale"] == 4


@pytest.mark.parametrize("ended", [False, True])
def test_a_row_that_has_its_starts_job_is_never_held_again(qapp, ended):
    """A first post reached the service late and the refresh gave the rows its job (j1); the start is then posted again
    as it was and gets no answer. The rows keep j1 (queued, or failed already) and are never held again: a hold would take
    only a job newer than j1, so the repost's answer (j1 itself) could never take it and the row would wait for ever."""
    root = hold(qapp, lose=True)
    js(root, "s.refreshJobs()")
    spin(qapp, 8)
    assert row(root, 4)["run"]["jobId"] == "j1"
    if ended:
        js(root, 'var j = svc.copy(svc.jobs); j["j1"].items.forEach(function (it) { it.state = "failed"; it.error = { code: "engine", message: "The engine stopped." } }); svc.jobs = j')
        js(root, "s.refreshJobs()")
        spin(qapp, 8)
        assert row(root, 4)["run"]["state"] == "failed"
    js(root, "svc.gone = true; s.releaseHeld()")
    spin(qapp, 8)
    for i in (4, 5):
        assert row(root, i)["run"]["jobId"] == "j1" and word(root, i)["word"] != "Waiting for the engine", word(root, i)
    back(qapp, root)
    for i in (4, 5):
        assert row(root, i)["run"]["jobId"] == "j1" and row(root, i)["run"]["state"] == ("failed" if ended else "queued")
    assert js(root, "s.held.length") == 0 and len(js(root, "svc.order")) == 1


def test_a_change_made_while_the_start_is_posted_again_goes_to_its_job(qapp):
    """The repost is in flight (its request already built) when the person changes the image: the job is made from the
    request as it was, and the change goes to that job once the answer gives it to the row."""
    root = hold(qapp)
    js(root, f'svc.gone = false; s.releaseHeld(); s.checked = {{ "{mid(4)}": true }}; s.setScale(4)')
    spin(qapp, 12)
    assert job_posts(root)[1]["settings"]["scale"] == 2
    follow = sent(root, "/api/items/settings")
    assert [f["body"]["items"] for f in follow] == [[{"job_id": "j1", "item_id": "i001"}]] and follow[0]["body"]["settings"]["scale"] == 4
    assert service_items(root)[0][4] == 4 and row(root, 4)["settings"]["scale"] == 4


def test_a_change_made_before_the_first_post_is_answered_goes_to_its_job(qapp):
    """Not held at all: the person changes the images in the moment between Upscale and the service's answer."""
    root = session(qapp)
    js(root, 's.startGroups("Out", false, false, false); s.setScale(4)')
    spin(qapp, 12)
    assert job_posts(root)[0]["settings"]["scale"] == 2
    follow = sent(root, "/api/items/settings")
    assert len(follow) == 1 and sorted(r["item_id"] for r in follow[0]["body"]["items"]) == ["i001", "i002"]
    assert [sc for *_, sc in service_items(root)] == [4, 4]
    assert row(root, 4)["settings"]["scale"] == 4 and row(root, 5)["settings"]["scale"] == 4


def test_a_change_the_service_can_no_longer_take_is_said_and_the_row_shows_its_run(qapp):
    """The repost's image went onto a card at once: the change is refused, said with the service's reason, and the row
    shows the settings its run uses."""
    root = hold(qapp)
    js(root, f'svc.startAtOnce = true; svc.gone = false; s.releaseHeld(); s.checked = {{ "{mid(4)}": true }}; s.setScale(4)')
    spin(qapp, 16)
    assert row(root, 4)["settings"]["scale"] == 2
    said = [n for n in js(root, "notices") if "keeps its settings" in n]
    assert len(said) == 1 and said[0].endswith("It has started."), js(root, "notices")


def test_a_held_start_changed_to_bolt_goes_to_the_draft_folder(qapp):
    """Drafts on: a Redux start is held; one image is changed to Bolt while it waits, so it goes to Drafts, as a Bolt
    image of the start would have (Session.destinationOf)."""
    root = hold(qapp, drafts=True)
    if not js(root, "s.rulesFast.available") or js(root, "s.rulesFast.checking"):
        pytest.skip("the fixture's engine has no Bolt")
    js(root, f's.checked = {{ "{mid(4)}": true }}; s.setMode("fast")')
    spin(qapp, 4)
    assert row(root, 4)["settings"]["mode"] == "fast"
    back(qapp, root)
    posts = job_posts(root)
    by = {tuple(p["media_ids"]): p for p in posts[1:]}
    assert by[(mid(4),)]["settings"]["mode"] == "fast" and by[(mid(4),)]["output_dir"] == "Out\\Drafts", posts
    assert "mode" not in by[(mid(5),)]["settings"] and by[(mid(5),)]["output_dir"] == "Out"


def test_a_held_start_with_a_group_in_a_mode_being_checked_waits_for_its_files(qapp):
    """A held image changed to Bolt, then Bolt's files are checked again when the engine answers: the start goes only once
    they are checked, every image of it says what it waits for, and then it goes as the rows say."""
    root = hold(qapp)
    if not js(root, "s.rulesFast.available"):
        pytest.skip("the fixture's engine has no Bolt")
    js(root, f's.checked = {{ "{mid(4)}": true }}; s.setMode("fast")')
    spin(qapp, 4)
    ready = js(root, "s.health")
    checking = json.loads(json.dumps(ready))
    checking["engine"]["fast"] = dict(checking["engine"]["fast"], available=False, reason="checking")
    js(root, "s.health = %s" % json.dumps(checking))
    spin(qapp, 4)
    back(qapp, root)
    assert len(job_posts(root)) == 1, "nothing goes while Bolt's files are checked"
    assert [word(root, i)["word"] for i in (4, 5)] == ["Waiting for Bolt's files"] * 2
    assert js(root, "s.held.length") == 1
    js(root, "s.health = %s" % json.dumps(ready))
    spin(qapp, 4)
    js(root, "s.releaseHeld()")
    spin(qapp, 12)
    posts = job_posts(root)
    assert [(p["media_ids"], p["settings"].get("mode", "standard")) for p in posts[1:]] == [([mid(4)], "fast"), ([mid(5)], "standard")]
    assert posts[1]["client_request_id"] == posts[0]["client_request_id"]
    assert js(root, "s.held.length") == 0


def test_a_changed_start_the_engine_never_answers_is_not_started_whole(qapp):
    """While the engine still does not answer, the changed start is held again whole (no group goes under a new id while
    the first post may be at the service); after H2-2's bound, every image of it says it was not started."""
    root = hold(qapp)
    rid = job_posts(root)[0]["client_request_id"]
    change(root, 4)
    for _ in range(int(js(root, "s.engineReposts"))):
        js(root, "s.releaseHeld()")
        spin(qapp, 8)
    assert {p["client_request_id"] for p in job_posts(root)} == {rid}
    assert js(root, "s.held.length") == 0
    for i in (4, 5):
        assert word(root, i)["status"] == "notStarted", word(root, i)
    assert js(root, "s.running") is False


def _earlier(i, state):
    at = "2026-11-29T09:00:00"
    it = {"id": "i001", "media_id": mid(i), "state": state, "progress": 1 if state == "done" else 0, "stage": 0, "stages": 1,
          "effective": {"mode": "standard", "scale": 2, "preset": "Default"}, "run": {"mode": "standard", "cards": [0]},
          "timings": {"queued": at, "started": "2026-11-29T09:00:05", "finished": "2026-11-29T09:01:00"}}
    if state == "failed":
        it["error"] = {"code": "engine", "message": "The engine stopped."}
    else:
        it["output"] = "Out\\earlier_cu2x.png"
    return {"id": "jold", "created": at, "client_request_id": "0" * 32, "settings": {"scale": 2}, "state": state, "items": [it]}


@pytest.mark.parametrize("how", ["failed_started_again", "upscale_again"])
@pytest.mark.parametrize("first", ["refresh", "repost"])
def test_an_earlier_job_of_the_image_never_takes_its_held_start(qapp, how, first):
    root = session(qapp, (4,))
    old = _earlier(4, "failed" if how == "failed_started_again" else "done")
    js(root, "svc.seed(%s); s.mergeJob(%s); s.jobsSeen = true" % (json.dumps(old), json.dumps(old)))
    spin(qapp, 4)
    if how == "upscale_again":
        js(root, f's.upscaleAgain("{mid(4)}", false, null, null)')
        spin(qapp, 4)
    js(root, f's.checked = {{ "{mid(4)}": true }}; svc.gone = true; s.startGroups("Out", false, false, false)')
    spin(qapp, 8)
    assert word(root, 4)["word"] == "Waiting for the engine"
    js(root, "svc.gone = false")
    if first == "refresh":
        js(root, "s.refreshJobs()")
        spin(qapp, 6)
        assert word(root, 4)["word"] == "Waiting for the engine", "the earlier job is not this start's run"
        js(root, "s.releaseHeld()")
    else:
        js(root, "s.releaseHeld(); s.refreshJobs()")
    spin(qapp, 12)
    assert not [r for r in js(root, "svc.sent") if r["path"].endswith("/cancel")]
    assert row(root, 4)["run"]["jobId"] == "j1" and row(root, 4)["run"]["state"] == "queued"
    assert js(root, "s.running") is True
    js(root, "s.refreshJobs()")
    spin(qapp, 6)
    assert row(root, 4)["run"]["jobId"] == "j1", "the next refresh keeps it"
