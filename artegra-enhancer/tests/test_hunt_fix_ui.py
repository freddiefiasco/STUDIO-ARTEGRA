"""

  person's settings, checked and viewed as before; a file the service cannot add back is said, not shown; the re-add
  waits for the removal's answers; Redo removes again; an inputs answer that lands first makes no second row.
  the service's reason is said; a plan refusal is said only for an image no run holds.
  images run is held and applied when none runs, and the other settings are saved at once.
- CL-2: the service's spill warning (scales[s].vram_note before a run, the item's notes after it is queued) is shown:
  the row's status sentence, the viewed image's status row, the cost band and Activity.

Each runs Session.qml and logic.js in a QML engine with a scripted service (tests/test_early_fix.py STUB): no service is
started, no engine, no window.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from tests.test_early_fix import V, answer, fx, image, js, mid, qapp, sent, spin, status, stub_session  # noqa: F401,E402


OUT = V.DRIVE + "Out"                  # an invented output folder, built so no drive path is written in the source


def new_id(i):
    return "m%012x" % (0xb1b2c3d40000 + i)


def live(root):
    """A live service (not a recording), with the 1 s poller left off (connected false; the stub still answers)."""
    js(root, "svc.connected = false; svc.fixtureMode = false")


def posts(root, path):
    return [r for r in js(root, "svc.sent") if r["method"] == "POST" and r["path"] == path]


def readded(base, ids):
    """The service's records for the files it adds back: {lower-case path: record}, each under the id given."""
    out = {}
    for it in base["inputs"]["items"]:
        i = next((k for k in ids if mid(k) == it["id"]), None)
        if i is None:
            continue
        rec = json.loads(json.dumps(it))
        rec.update(id=ids[i], thumb_url="/api/media/%s/thumb" % ids[i], proxy_url="/api/media/%s/proxy" % ids[i])
        out[rec["path"].lower()] = rec
    return out


def readd_script(recs, rejected=(), fail=None):
    """POST /api/inputs answers the records for the paths it is given (or refuses the paths named, or fails whole)."""
    return '''var recs = %s, rej = %s, fail = %s
    if (method === "POST" && path === "/api/inputs") {
        if (fail) return { err: { code: "bad_request", status: 400, message: fail } }
        var items = [], rejected = []
        body.paths.forEach(function (p) {
            var k = String(p).toLowerCase()
            if (rej.indexOf(k) >= 0) rejected.push({ path: p, reason: "The file or folder was not found." })
            else if (recs[k]) items.push(recs[k])
        })
        return { err: null, data: { items: items, rejected: rejected } }
    }
    return null''' % (json.dumps(recs), json.dumps([r.lower() for r in rejected]), json.dumps(fail))


def ids_of(root):
    return js(root, "s.images.map(function (im) { return im.id })")


def path_of(base, i):
    return next(it["path"] for it in base["inputs"]["items"] if it["id"] == mid(i))


def test_undo_of_remove_takes_the_ids_the_service_gives_back(qapp):
    base = fx("64gb", [4, 5])
    root = stub_session(qapp, base)
    live(root)
    recs = readded(base, {4: new_id(4), 5: new_id(5)})
    answer(root, readd_script(recs))
    js(root, f's.checkOnly(function (im) {{ return im.id === "{mid(4)}" }}); s.setLook("Light")')
    spin(qapp, 4)
    js(root, f's.view("{mid(4)}"); s.checkAll(true); s.removeChecked(); s.undo()')
    # the re-add waits for the removal's answers (sent together, the service could add a file back before removing it),
    # and the rows that come back are not started or edited before the service has said their ids
    assert posts(root, "/api/inputs") == []
    assert js(root, "s.readyChecked.length") == 0 and js(root, "s.scope.length") == 0
    spin(qapp, 12)
    sent_paths = [r["body"]["paths"] for r in posts(root, "/api/inputs")]
    assert sent_paths == [[path_of(base, 4), path_of(base, 5)]]
    assert ids_of(root) == [new_id(4), new_id(5)]
    im = js(root, f's.byId["{new_id(4)}"]')
    assert im["settings"]["look"] == "Light" and im["thumbPath"] == "/api/media/%s/thumb" % new_id(4)
    assert not im.get("restoring")
    assert sorted(js(root, "Object.keys(s.checked)")) == sorted([new_id(4), new_id(5)])
    assert js(root, "s.viewedId") == new_id(4)
    stored = js(root, "prefsStore.itemSettings")
    assert new_id(4) in stored and mid(4) not in stored and stored[new_id(4)]["look"] == "Light"
    assert js(root, "s.readyChecked.map(function (im) { return im.id })") == [new_id(4), new_id(5)]
    # Upscale posts the ids the service has, so the start is not refused for an image it no longer lists
    js(root, "s.startGroups(%s, false, false, false)" % json.dumps(OUT))
    spin(qapp, 8)
    started = [m for r in sent(root, "/api/jobs") for m in r["body"]["media_ids"]]
    assert sorted(started) == sorted([new_id(4), new_id(5)])
    assert "Restored 2 images." in js(root, "notices")


def test_undo_of_remove_leaves_out_a_file_the_service_cannot_add_back_and_says_why(qapp):
    base = fx("64gb", [4, 5])
    root = stub_session(qapp, base)
    live(root)
    answer(root, readd_script(readded(base, {5: new_id(5)}), rejected=[path_of(base, 4)]))
    js(root, "s.checkAll(true); s.removeChecked(); notices = []; s.undo()")
    spin(qapp, 12)
    assert ids_of(root) == [new_id(5)]
    words = " ".join(js(root, "notices"))
    assert "Restored 1 image." in words and "could not be added back" in words and "The file or folder was not found." in words


def test_undo_of_remove_that_the_service_refuses_whole_brings_nothing_back(qapp):
    base = fx("64gb", [4])
    root = stub_session(qapp, base)
    live(root)
    answer(root, readd_script({}, fail="The image could not be read."))
    js(root, "s.checkAll(true); s.removeChecked(); notices = []; s.undo()")
    spin(qapp, 12)
    assert ids_of(root) == []
    assert any("could not be added back" in n and "The image could not be read." in n for n in js(root, "notices"))


@pytest.mark.parametrize("same", [True, False])
def test_undo_of_remove_keeps_results_only_where_the_service_kept_the_image(qapp, same):
    """A finished image: its versions and its Compare choice come back only under the id they were made for (the
    service serves a result only for its own image id)."""
    base = fx("64gb", [4])
    n, w, h = V.IMAGES[4]
    it = V.item(4, n, w, h, "done", output=OUT + "\\Sample02_Gallery_Int_V03_cu2x.png",
                started="2026-11-27T22:00:00", finished="2026-11-27T22:20:00")
    base["jobs"] = {"jobs": [V.job("jd1", "2026-11-27T21:59:00", [it], state="done")]}
    root = stub_session(qapp, base)
    live(root)
    js(root, f's.chooseVersion("{mid(4)}", "jd1/i001")')
    back = mid(4) if same else new_id(4)
    answer(root, readd_script(readded(base, {4: back})))
    js(root, "s.checkAll(true); s.removeChecked(); notices = []; s.undo()")
    spin(qapp, 12)
    assert ids_of(root) == [back]
    im = js(root, f's.byId["{back}"]')
    if same:
        assert im["run"]["state"] == "done" and len(im["versions"]) == 1
        assert js(root, f's.chosenVersions["{back}"]') == "jd1/i001"
        assert js(root, "notices") == ["Restored 1 image."]
    else:
        assert im["run"] is None and im["versions"] == []
        assert js(root, f'"{mid(4)}" in s.chosenVersions') is False
        assert js(root, "notices") == ["Restored 1 image. Its earlier results stay saved but are no longer listed."]


def test_redo_of_remove_removes_again_and_a_second_undo_brings_one_row_back(qapp):
    base = fx("64gb", [4, 5])
    root = stub_session(qapp, base)
    live(root)
    answer(root, readd_script(readded(base, {4: new_id(4), 5: new_id(5)})))
    js(root, "s.checkAll(true); s.removeChecked(); s.undo()")
    spin(qapp, 12)
    assert ids_of(root) == [new_id(4), new_id(5)]
    js(root, "s.redo()")
    spin(qapp, 8)
    assert ids_of(root) == []
    deleted = [r["path"] for r in js(root, "svc.sent") if r["method"] == "DELETE"]
    assert "/api/inputs/" + new_id(4) in deleted and "/api/inputs/" + new_id(5) in deleted
    js(root, "s.undo()")
    spin(qapp, 12)
    assert sorted(ids_of(root)) == sorted([new_id(4), new_id(5)])


def test_an_inputs_answer_that_lands_before_the_re_add_answer_makes_no_second_row(qapp):
    base = fx("64gb", [4, 5])
    root = stub_session(qapp, base)
    live(root)
    recs = readded(base, {4: new_id(4), 5: new_id(5)})
    answer(root, readd_script(recs))
    js(root, "s.checkAll(true); s.removeChecked(); s.undo(); s.mergeInputs(%s, false)" % json.dumps(list(recs.values())))
    spin(qapp, 12)
    assert sorted(ids_of(root)) == sorted([new_id(4), new_id(5)])


REFUSAL = "4\u00d7 is too large for this image on this computer."


def queued_fixture(refuse_scale=4):
    """Image 4 queued at 2x on the 64 GB PC; the window's own answer for it refuses `refuse_scale` (the planner's)."""
    base = fx("64gb", [4])
    n, w, h = V.IMAGES[4]
    for it in base["inputs"]["items"]:
        it["scales"][str(refuse_scale)].update(ok=False, reason=REFUSAL)
    q = V.item(4, n, w, h, "queued")
    q["timings"]["queued"] = "2026-11-27T21:59:00"
    job = V.job("jq", "2026-11-27T21:59:00", [q])
    base["jobs"] = {"jobs": [job]}
    return base, job


def refusing_items_script(job, whole=None):
    return '''var job = %s, whole = %s
    if (method === "POST" && path === "/api/items/settings") {
        if (whole) return { err: { code: "bad_settings", status: 400, message: whole } }
        return { err: null, data: { applied: [], refused: body.items.map(function (r) {
            return { job_id: r.job_id, item_id: r.item_id, code: "plan_refused", reason: "%s" } }) } }
    }
    if (method === "GET" && path.indexOf("/api/jobs") === 0) return { err: null, data: { jobs: [job] } }
    return null''' % (json.dumps(job), json.dumps(whole), REFUSAL)


@pytest.mark.parametrize("whole", [None, "These settings cannot be used."])
def test_a_queued_images_edit_the_service_refuses_is_not_kept(qapp, whole):
    base, job = queued_fixture()
    root = stub_session(qapp, base)
    live(root)
    answer(root, refusing_items_script(job, whole))
    assert status(root, 4)["status"] == "queued"
    js(root, f's.checkOnly(function (im) {{ return im.id === "{mid(4)}" }}); notices = []; s.setScale(4)')
    assert len(posts(root, "/api/items/settings")) == 1
    spin(qapp, 12)
    # the image keeps the settings its run will use, and its row its run's state; the service's reason is said
    assert image(root, 4)["settings"]["scale"] == 2 and not image(root, 4)["tooLarge"]
    assert status(root, 4)["status"] == "queued"
    words = " ".join(js(root, "notices"))
    assert "keeps its settings" in words and (whole or REFUSAL) in words
    assert js(root, "prefsStore.itemSettings")[mid(4)]["scale"] == 2


def test_a_held_edit_released_later_reads_the_services_answer_too(qapp):
    base, job = queued_fixture()
    root = stub_session(qapp, base)
    live(root)
    answer(root, refusing_items_script(job))
    js(root, f'(function () {{ var l = s.images.slice(); var im = Object.assign({{}}, l[0]); im.settings = L.copySettings(im.settings); '
             f'im.settings.scale = 4; im.tooLarge = s.tooLargeWords(im); l[0] = im; s.images = l }})()')
    js(root, 's.held = [{ items: [{ job_id: "jq", item_id: "i005" }], settings: { scale: 4, preset: "Default", protect: [], seed: "1", output_format: "png8" } }]')
    js(root, "notices = []; s.releaseHeld()")
    spin(qapp, 12)
    assert image(root, 4)["settings"]["scale"] == 2 and status(root, 4)["status"] == "queued"
    assert any(REFUSAL in n for n in js(root, "notices"))


@pytest.mark.parametrize("state,want", [("queued", "queued"), ("running", "working"), ("finishing", "saving"), ("done", "done"),
                                        ("failed", "tooLarge"), ("cancelled", "tooLarge")])
def test_a_plan_refusal_is_said_only_for_an_image_no_run_holds(qapp, state, want):
    """
    and that waits for a new start still says why it can't start."""
    root = stub_session(qapp, fx("64gb", [4]))
    run = {"state": state, "jobId": "j1", "itemId": "i001", "progress": 0.4, "cards": [0], "stage": 0, "stages": 1, "message": ""}
    st = js(root, f'L.statusOf(Object.assign({{}}, s.byId["{mid(4)}"], {{ tooLarge: "{REFUSAL}", run: {json.dumps(run)} }}), null)')
    assert st["status"] == want, st
    if want != "tooLarge":
        assert st["sentence"] != REFUSAL


def paused_fixture(queued_too=False):
    """Image 4 held by Pause after part 1 of 2 (the service's own item: state stopped, "Paused after pass 1 of 2"), on a
    service that says it is paused; with queued_too, image 5 waits in another job."""
    idx = [4, 5] if queued_too else [4]
    base = fx("64gb", idx)
    n, w, h = V.IMAGES[4]
    p = V.item(4, n, w, h, "stopped", stage=1, stages=2, progress=0.5, message="Paused after pass 1 of 2")
    jobs = [V.job("jp", "2026-11-27T21:59:00", [p])]
    if queued_too:
        n5, w5, h5 = V.IMAGES[5]
        jobs.append(V.job("jq", "2026-11-27T21:59:30", [V.item(5, n5, w5, h5, "queued")]))
    base["jobs"] = {"jobs": jobs}
    return base, jobs


def pause_health(root):
    js(root, 's.health = Object.assign({}, s.health, { engine: Object.assign({}, s.health.engine, '
             '{ paused: { paused: true, since: "2026-11-27T22:10:00", images: [{ job_id: "jp", item_id: "i005" }], after: "pass" } }) })')


def answer_keeping(root, script):
    """answer() with a state kept between requests (`done`)."""
    js(root, "svc.answer = (function () { var done = {}; return function (method, path, body) { %s } })()" % script)


def cancelling_script(jobs, fail=()):
    """Cancel answers (a job named in fail is refused); the jobs read back with their open images cancelled."""
    return '''var jobs = %s, fail = %s
    var m = path.indexOf("/api/jobs/") === 0 && path.slice(-7) === "/cancel" ? [path, path.split("/")[3]] : null
    if (method === "POST" && m) {
        if (fail.indexOf(m[1]) >= 0) return { err: { code: "busy", status: 409, message: "This batch could not be stopped." } }
        done[m[1]] = true
        return null
    }
    if (method === "GET" && path.indexOf("/api/jobs") === 0) return { err: null, data: { jobs: jobs.map(function (j) {
        var c = JSON.parse(JSON.stringify(j))
        if (done[j.id]) c.items.forEach(function (it) { if (it.state !== "done") { it.state = "cancelled"; it.message = "Cancelled" } })
        return c }) } }
    return null''' % (json.dumps(jobs), json.dumps(list(fail)))


def order(root):
    return [(r["method"], r["path"]) for r in js(root, "svc.sent") if r["path"].endswith("/cancel") or r["path"] == "/api/resume"]


def test_stop_batch_cancels_the_images_pause_holds_and_then_ends_the_pause(qapp):
    base, jobs = paused_fixture()
    root = stub_session(qapp, base)
    live(root)
    pause_health(root)
    answer_keeping(root, cancelling_script(jobs))
    assert js(root, "s.running") is True and status(root, 4)["status"] == "paused"
    js(root, "s.stopBatch()")
    # resuming before the cancels are answered would start the held images again
    assert order(root) == [("POST", "/api/jobs/jp/cancel")]
    spin(qapp, 12)
    assert order(root) == [("POST", "/api/jobs/jp/cancel"), ("POST", "/api/resume")]
    assert js(root, "s.running") is False and js(root, "s.stopping") is False
    assert status(root, 4)["status"] != "paused"


def test_stop_batch_cancels_queued_and_held_images_and_ends_the_pause_once(qapp):
    base, jobs = paused_fixture(queued_too=True)
    root = stub_session(qapp, base)
    live(root)
    pause_health(root)
    answer_keeping(root, cancelling_script(jobs))
    js(root, "s.stopBatch()")
    spin(qapp, 12)
    got = order(root)
    assert sorted(got[:2]) == [("POST", "/api/jobs/jp/cancel"), ("POST", "/api/jobs/jq/cancel")]
    assert got[2:] == [("POST", "/api/resume")]


def test_a_cancel_the_service_refuses_leaves_the_pause_as_it_is_and_says_so(qapp):
    base, jobs = paused_fixture()
    root = stub_session(qapp, base)
    live(root)
    pause_health(root)
    answer_keeping(root, cancelling_script(jobs, fail=["jp"]))
    js(root, "notices = []; s.stopBatch()")
    spin(qapp, 12)
    assert order(root) == [("POST", "/api/jobs/jp/cancel")]
    assert "This batch could not be stopped." in js(root, "notices")


def test_the_stop_question_says_what_happens_to_the_paused_images(qapp):
    root = stub_session(qapp, fx("64gb", [4]))
    one = js(root, "L.stopWords(0, 0, 1)")
    assert one == "Finished images stay. The paused image stops and is ready again. Its finished parts are not kept."
    assert js(root, "L.stopWords(1, 2, 2)") == ("Finished images stay. The image in progress stops and is ready again. Its work so far "
                                                 "is not kept. The 2 paused images stop and are ready again. Their finished parts are "
                                                 "not kept. 2 queued images stay in the list, not started.")
    # Main's question counts the images Pause holds and reads these words
    src = (Path(__file__).resolve().parents[1] / "ui" / "qml" / "Main.qml").read_text(encoding="utf-8")
    assert "L.stopWords(onCards, waiting, held)" in src and "L.isPausedRun(im.run)" in src


SAVED = {"notify": True, "holdSleep": True, "matchEarlier": False, "split": True, "memoryProfile": "auto", "reduceMotion": "windows",
         "nMode": "standard", "nLook": "Default", "nScale": 2, "nFormat": "png8", "drafts": True, "singleKeys": True}


def test_only_the_service_settings_that_changed_are_posted_and_graphics_memory_on_its_own(qapp):
    root = stub_session(qapp, fx("64gb", [4]))
    ch = js(root, "L.prefsChanges(%s, %s)" % (json.dumps(dict(SAVED, matchEarlier=True, memoryProfile="balanced", singleKeys=False)),
                                             json.dumps(SAVED)))
    assert ch == {"body": {"match_earlier": True}, "memory": "balanced"}
    assert js(root, "L.prefsChanges(%s, %s)" % (json.dumps(dict(SAVED, singleKeys=False)), json.dumps(SAVED))) == {"body": {}, "memory": None}


BUSY_MEMORY = '''var ss = %s, busy = %s
    if (method === "POST" && path === "/api/settings") {
        if (body.memory_profile !== undefined && body.memory_profile !== ss.memory_profile && busy)
            return { err: { code: "engine_busy", status: 409, message: "Wait for the current images and previews to finish before changing the memory profile." } }
        for (var k in body) ss[k] = body[k]
        return { err: null, data: JSON.parse(JSON.stringify(ss)) }
    }
    return null'''


def running_fixture():
    base = fx("64gb", [4])
    n, w, h = V.IMAGES[4]
    base["jobs"] = {"jobs": [V.job("jr", "2026-11-27T21:59:00", [V.item(4, n, w, h, "running", progress=0.3, cards=[0])])]}
    return base


def test_a_graphics_memory_change_refused_during_a_batch_is_held_and_the_rest_is_saved(qapp):
    base = running_fixture()
    root = stub_session(qapp, base)
    js(root, "s.serviceSettings = %s" % json.dumps(base["settings"]))
    live(root)
    answer(root, BUSY_MEMORY % (json.dumps(base["settings"]), "true"))
    assert js(root, "s.running") is True
    js(root, 'notices = []; s.saveSettings({ match_earlier: true }, "balanced", function (w) { notices = notices.concat([w]) })')
    spin(qapp, 10)
    bodies = [r["body"] for r in posts(root, "/api/settings")]
    assert bodies == [{"match_earlier": True}, {"memory_profile": "balanced"}]
    assert js(root, "s.serviceSettings.match_earlier") is True
    assert js(root, "s.heldMemoryProfile") == "balanced" and js(root, "prefsStore.heldMemoryProfile") == "balanced"
    assert js(root, "notices") == ["Preferences saved. Graphics memory changes when the current images finish."]
    # nothing is asked again while the batch runs ...
    spin(qapp, 10)
    assert len(posts(root, "/api/settings")) == 2
    # ... and once no image runs the held choice is applied, and said
    answer(root, BUSY_MEMORY % (json.dumps(dict(base["settings"], match_earlier=True)), "false"))
    n, w, h = V.IMAGES[4]
    done = V.job("jr", "2026-11-27T21:59:00", [V.item(4, n, w, h, "done", progress=1, cards=[0], started="2026-11-27T22:00:00", finished="2026-11-27T22:20:00")], state="done")
    js(root, "s.mergeJob(%s)" % json.dumps(done))
    assert js(root, "s.running") is False
    spin(qapp, 12)
    assert [r["body"] for r in posts(root, "/api/settings")][2:] == [{"memory_profile": "balanced"}]
    assert js(root, "s.heldMemoryProfile") == "" and js(root, "s.serviceSettings.memory_profile") == "balanced"
    assert "Graphics memory is now set to Use less memory." in js(root, "notices")


def test_a_save_with_no_service_setting_changed_posts_nothing(qapp):
    root = stub_session(qapp, fx("64gb", [4]))
    live(root)
    js(root, 'notices = []; s.saveSettings({}, null, function (w) { notices = notices.concat([w]) })')
    spin(qapp, 6)
    assert posts(root, "/api/settings") == [] and js(root, "notices") == ["Preferences saved."]


def test_the_window_saves_preferences_through_the_one_rule_and_shows_a_held_choice():
    src = (Path(__file__).resolve().parents[1] / "ui" / "qml" / "Main.qml").read_text(encoding="utf-8")
    assert "L.prefsChanges(d, was || prefsValues())" in src and "session.saveSettings(" in src
    assert "memoryProfile: session.heldMemoryProfile || ss.memory_profile" in src
    dlg = (Path(__file__).resolve().parents[1] / "ui" / "qml" / "screens" / "PreferencesDialog.qml").read_text(encoding="utf-8")
    assert "app.savePrefs(draft, saved)" in dlg


def test_the_graphics_page_says_when_a_memory_change_applies(qapp):
    import early_wp6_screens as w
    from tests.test_early_wp6_prefs_host import spin as pspin
    probe = w.PrefsProbe(Path(__file__).resolve().parents[1] / "ui" / "qml", fx("64gb", [4]))
    try:
        got = probe.page("Graphics", spin=lambda: pspin(qapp))
    finally:
        probe.close()
    assert got["warnings"] == []
    text = " ".join(got["drawn"])
    assert "Graphics memory changes when no image is upscaling." in text
    assert "Other changes apply to the next image a card starts." in text


# ------------------------------------------------------------------ CL-2: the service's spill warning
def spill_note(gb=14, card=12, who="this card has"):
    """The service's own sentence (service/runner.py VRAM_SPILL_NOTE), as _vram_note words it."""
    from service.runner import VRAM_SPILL_NOTE
    return VRAM_SPILL_NOTE.format(gb=gb, who=who, card=card)


NOTE_ON, NOTE_OFF = spill_note(15), spill_note(14)


def with_spill(base, i, scale=2, on=NOTE_ON, off=NOTE_OFF):
    for it in base["inputs"]["items"]:
        if it["id"] == mid(i):
            it["scales"][str(scale)]["vram_note"] = {"on": on, "off": off}
    return base


def test_the_windows_spill_head_is_the_services():
    from service.runner import VRAM_SPILL_HEAD
    src = (Path(__file__).resolve().parents[1] / "ui" / "qml" / "screens" / "logic.js").read_text(encoding="utf-8")
    assert 'var SPILL_HEAD = "%s"' % VRAM_SPILL_HEAD in src


@pytest.mark.parametrize("protect", [True, False])
def test_a_ready_image_says_the_services_spill_warning_for_its_own_settings(qapp, protect):
    base = with_spill(fx("64gb", [4, 5]), 4)
    root = stub_session(qapp, base)
    js(root, f's.checkOnly(function (im) {{ return im.id === "{mid(4)}" }}); s.setProtectOn({str(protect).lower()})')
    want = NOTE_ON if protect else NOTE_OFF
    st = status(root, 4)
    assert st["status"] == "ready" and st["sentence"] == "Ready. " + want
    assert js(root, f'L.spillNote(s.byId["{mid(4)}"])') == want
    assert js(root, "L.spillNotes(s.images)") == [want]
    assert status(root, 5)["sentence"] == ""                   # an image the service says nothing for
    # a scale the planner refuses runs nothing, so it warns of nothing
    js(root, "s.setScale(8)")
    assert js(root, f'L.spillNote(s.byId["{mid(4)}"])') == ""


def test_a_queued_image_says_its_items_spill_note_and_activity_says_it_once(qapp):
    base = fx("64gb", [4])
    root = stub_session(qapp, base)
    n, w, h = V.IMAGES[4]
    q = V.item(4, n, w, h, "queued")
    q["notes"] = ["This file is identical to another image in the list.", NOTE_OFF]
    job = V.job("jq", "2026-11-27T21:59:00", [q])
    js(root, "s.mergeJob(%s)" % json.dumps(job))
    js(root, "s.mergeJob(%s)" % json.dumps(job))                # the next refresh: said once
    st = status(root, 4)
    assert st["status"] == "queued" and st["sentence"] == "Queued. " + NOTE_OFF
    lines = [a["text"] for a in js(root, "s.activity") if NOTE_OFF in a["text"]]
    assert lines == [n + ": " + NOTE_OFF]
    # on a card it no longer needs: the service drops the note at the start (_spill_at_start), and so does the row
    r = V.item(4, n, w, h, "running", progress=0.2, cards=[0])
    r["notes"] = []
    js(root, "s.mergeJob(%s)" % json.dumps(V.job("jq", "2026-11-27T21:59:00", [r])))
    assert js(root, f'L.spillNote(s.byId["{mid(4)}"])') == ""


SPILL_EVALS = {"cost": "window.costState()", "status": "window.statusState()", "spill": "L.spillNotes(session.readyChecked)"}


@pytest.fixture(scope="module")
def spill_probe(tmp_path_factory):
    """Main's band and status row in the real window (the host plays the recordings, as tests/test_early_wp5_window.py
    does: no service, no engine)."""
    import os
    import subprocess
    import sys
    from tests.test_early_wp5_window import PROBE, _screens
    _screens()
    import early_wp3_screens as E
    tmp = tmp_path_factory.mktemp("spillprobe")
    n4, w4, h4 = V.IMAGES[4]
    n5, w5, h5 = V.IMAGES[5]
    rows = [(4, n4, w4, h4), (5, n5, w5, h5)]

    def fixture(vram=None, spill=True, jobs=None, viewed=4, checked=(4,)):
        f = E.machine_base("64gb", rows, **({"vram": vram} if vram else {}))
        if spill:
            with_spill(f, 4)
        f["item_settings"] = {}
        f["scene"] = {"viewed": mid(viewed), "checked": [mid(i) for i in checked]}
        if jobs:
            f["jobs"] = {"jobs": jobs}
        return f

    q = V.item(4, n4, w4, h4, "queued")
    q["notes"] = [NOTE_OFF]
    running = V.item(5, n5, w5, h5, "running", progress=0.3, cards=[0], eta=600)
    cases = [{"name": "ready", "fixture": fixture(), "setup": [], "evals": SPILL_EVALS},
             {"name": "ready-two", "fixture": fixture(checked=(4, 5)), "setup": [], "evals": SPILL_EVALS},
             {"name": "tight", "fixture": fixture(vram=[10.0]), "setup": [], "evals": SPILL_EVALS},
             {"name": "tight-no-spill", "fixture": fixture(vram=[10.0], spill=False), "setup": [], "evals": SPILL_EVALS},
             {"name": "queued", "fixture": fixture(jobs=[V.job("jr", "2026-11-27T21:58:00", [running]), V.job("jq", "2026-11-27T21:59:00", [q])]),
              "setup": [], "evals": SPILL_EVALS}]
    (tmp / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    first = tmp / "first.json"
    first.write_text(json.dumps(cases[0]["fixture"]), encoding="utf-8")
    (tmp / "probe.py").write_text(PROBE, encoding="utf-8")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic", PYTHONIOENCODING="utf-8")
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run([sys.executable, "-B", str(tmp / "probe.py"), str(root), str(tmp / "cases.json"), str(tmp / "state"), str(first)],
                          cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    line = [x for x in done.stdout.splitlines() if x.startswith("CASES ")]
    assert line and done.returncode == 0, (done.stdout + done.stderr)[-4000:]
    got = json.loads(line[0][6:])
    errors = {k: {e: v for e, v in r.items() if isinstance(v, dict) and "__probe_error" in v} for k, r in got.items()}
    assert not any(errors.values()), errors
    return got


def test_the_band_says_an_image_may_run_slowly_with_the_services_sentence(spill_probe):
    """New images take protected areas (Preferences' default), so the service's note with them is the one said."""
    r = spill_probe["ready"]
    assert r["spill"] == [NOTE_ON]
    c = r["cost"]
    assert c.get("batchState", "") == "" and c["error"] is True
    assert c["line2"] == "May run slowly: low graphics memory" and c["line2Short"] == "May run slowly"
    assert c["line1"].endswith("for 1 image")
    assert c["tip"].startswith("If the batch starts now. Done around ") and c["tip"].endswith(NOTE_ON)
    # the viewed image's status row says it, with the warning's mark
    st = r["status"]
    assert st["middle"] == "engine" and st["kind"] == "warning" and st["words"] == NOTE_ON and st["shortWords"] == "May run slowly"


def test_the_band_counts_the_images_that_may_run_slowly(spill_probe):
    c = spill_probe["ready-two"]["cost"]
    assert c["line2"] == "1 image may run slowly" and c["error"] is True and NOTE_ON in c["tip"]


def test_low_free_memory_says_may_run_slowly_where_the_service_says_the_image_spills(spill_probe):
    t = spill_probe["tight"]["cost"]
    assert t["batchState"] == "tightMemory" and t["tightLine"] == "2× may run slowly on GPU 1" and t["line2Short"] == "2× may run slowly"
    assert NOTE_ON in t["tip"]
    # with no spill from the service, the window's own low-memory words stay
    u = spill_probe["tight-no-spill"]["cost"]
    assert u["batchState"] == "tightMemory" and u["tightLine"] == "2× may fail on GPU 1"


def test_a_queued_image_that_may_run_slowly_says_so_during_the_run(spill_probe):
    r = spill_probe["queued"]
    assert r["status"]["words"] == NOTE_OFF and r["status"]["kind"] == "warning"
    assert NOTE_OFF in r["cost"]["tip"]


def test_a_cancelled_image_writes_no_spill_line_to_activity(qapp):
    """Activity says the warning for an image that waits or runs; a stopped batch's images say nothing (the plan card's
    note is for a new start, and the row and the band say it then)."""
    base = with_spill(fx("64gb", [4]), 4)
    root = stub_session(qapp, base)
    n, w, h = V.IMAGES[4]
    c = V.item(4, n, w, h, "cancelled", message="Cancelled")
    js(root, "s.mergeJob(%s)" % json.dumps(V.job("jc", "2026-11-27T21:59:00", [c], state="done")))
    assert [a for a in js(root, "s.activity") if "May run slowly" in a["text"]] == []


def test_undo_of_remove_names_no_results_for_an_image_that_had_none(qapp):
    """A failed image has a run but no result: under a new id nothing is said about results."""
    base = fx("64gb", [4])
    n, w, h = V.IMAGES[4]
    err = V.service_error("engine", machine="64gb")
    it = V.item(4, n, w, h, "failed", error=err, message=err["text"], started="2026-11-27T22:00:00", finished="2026-11-27T22:05:00")
    base["jobs"] = {"jobs": [V.job("jf", "2026-11-27T21:59:00", [it], state="done")]}
    root = stub_session(qapp, base)
    live(root)
    answer(root, readd_script(readded(base, {4: new_id(4)})))
    js(root, "s.checkAll(true); s.removeChecked(); notices = []; s.undo()")
    spin(qapp, 12)
    assert ids_of(root) == [new_id(4)] and js(root, "notices") == ["Restored 1 image."]


# the band forms CL-2 adds, drawn as tests/test_v6_band.py draws every form: at the panel's width, the longest values, at
# 100, 125 and 150 %, none cut
SPILL_BANDS = r'''
        out.push({ name: "may run slowly", line1: longest + " for " + L.plural(1248, "image", "images"), line1Short: longest,
                   line2: "May run slowly: low graphics memory", line2Short: "May run slowly", error: true })
        out.push({ name: "some may run slowly", line1: longest + " for " + L.plural(1248, "image", "images"), line1Short: longest,
                   line2: L.plural(1247, "image", "images") + " may run slowly", line2Short: "May run slowly", error: true })
        out.push({ name: "low graphics memory, may run slowly at 8x", batchState: "tightMemory", tightScale: "8\\u00d7",
                   tightLine: "8\\u00d7 may run slowly on GPU 2", line2Short: "8\\u00d7 may run slowly" })
        return out
    }
    Repeater'''


@pytest.mark.parametrize("scale", ["1.0", "1.25", "1.5"])
def test_the_may_run_slowly_band_forms_fit(tmp_path, scale):
    import os
    import subprocess
    import sys
    from tests.test_v6_band import HARNESS
    anchor = "        return out\n    }\n    Repeater"
    assert HARNESS.count(anchor) == 1
    script = tmp_path / "band_probe.py"
    script.write_text(HARNESS.replace(anchor, SPILL_BANDS.lstrip("\n").replace("\r\n", "\n")), encoding="utf-8")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR=scale, QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic",
               PYTHONIOENCODING="utf-8")
    if os.name == "nt":
        env["QT_QPA_FONTDIR"] = str(tmp_path)            # only the bundled Instrument Sans draws, as test_v6_band
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run([sys.executable, "-B", str(script), str(root)], cwd=root, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=180)
    line = [x for x in done.stdout.splitlines() if x.startswith("BAND ")]
    assert line, (done.stdout + done.stderr)[-3000:]
    bands = {b["name"]: b for b in json.loads(line[0][5:])}
    for name in ("may run slowly", "some may run slowly", "low graphics memory, may run slowly at 8x"):
        b = bands[name]
        assert b["texts"] and [t for t in b["texts"] if t["truncated"] or t["over"]] == [], b
