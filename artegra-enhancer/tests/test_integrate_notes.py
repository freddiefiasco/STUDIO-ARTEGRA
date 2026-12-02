"""v6b:integrate, attempt 2: the window's follow-ups from the merge, with no service: logic.js and Session.qml in a QML engine with a scripted
service (tests/test_early_fix.py's stub), the host's helpers in plain Python, and the QML's wiring read from its source.

- note 2: the batch's schedule starts a queued image only while the planned peaks fit the memory cap, as the
  service admits it; without a cap the cards alone decide, as before.
- note 3: the images Resume could not carry on are said once, by the service's reasons.
- note 4: the close prompt of a paused batch says that Finish in the background carries it on, and keeping the
  pause is the first choice.
- note 5: a window back from the tray tells the service (POST /api/lifecycle/reopen).
- note 7: Preferences and the uninstall prompt name the app's copies of your images.
- note 8 (c, d): support details start in Documents with a dated name and say their own sentence; an
  uninstaller that cannot start says why; an output folder can be chosen while the engine is stopped; a moved output
  folder is said once.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
from tests.test_early_fix import qapp  # noqa: F401,E402  (the QML engine's application)

ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / "ui" / "qml"


def src(rel):
    return (QML / rel).read_text(encoding="utf-8")


# ------------------------------------------------------------------ note 2: the schedule under the memory cap
@pytest.fixture
def root(qapp):
    pytest.importorskip("PySide6")
    from tests.test_early_fix import stub_session
    return stub_session(qapp)


def sched(root, cards, running, queued, cap):
    from tests.test_early_fix import js
    return js(root, "L.scheduleOf(%s, %s, %s, %s, 0)" % (json.dumps(cards), json.dumps(running), json.dumps(queued),
                                                          json.dumps(cap)))


MIN = 60000


def test_two_cards_run_one_image_at_a_time_when_two_peaks_exceed_the_cap(root):
    q = [{"id": "a", "minutes": 10, "peak": 38}, {"id": "b", "minutes": 10, "peak": 38}, {"id": "c", "minutes": 10, "peak": 38}]
    held = sched(root, [0, 1], [], q, 59)
    assert held["at"] == {"a": 10 * MIN, "b": 20 * MIN, "c": 30 * MIN} and held["atOnce"] == 1
    free = sched(root, [0, 1], [], q, 0)                    # no cap known: the cards alone, as before
    assert free["at"] == {"a": 10 * MIN, "b": 10 * MIN, "c": 20 * MIN} and free["atOnce"] == 2
    roomy = sched(root, [0, 1], [], q, 122.2)
    assert roomy["at"] == free["at"]


def test_a_queued_image_waits_for_the_running_one_whose_peak_leaves_no_room(root):
    running = [{"id": "r", "endMs": 5 * MIN, "cards": [0], "peak": 38}]
    got = sched(root, [0, 1], running, [{"id": "a", "minutes": 10, "peak": 38}], 59)
    assert got["at"] == {"r": 5 * MIN, "a": 15 * MIN} and got["endMs"] == 15 * MIN
    small = sched(root, [0, 1], running, [{"id": "a", "minutes": 10, "peak": 20}], 59)
    assert small["at"]["a"] == 10 * MIN                     # 38 + 20 fit: it starts on the free card now


def test_the_queue_starts_in_order_and_an_unknown_peak_is_not_held(root):
    q = [{"id": "a", "minutes": 10, "peak": 50}, {"id": "b", "minutes": 1, "peak": 5}, {"id": "c", "minutes": 4, "peak": 0}]
    got = sched(root, [0, 1], [], q, 59)
    # b fits beside a, so it starts at once; c's peak is not known: the cards alone decide for it
    assert got["at"] == {"a": 10 * MIN, "b": 1 * MIN, "c": 5 * MIN}


def test_the_sessions_schedule_reads_the_cap_and_the_peaks():
    s = src("screens/Session.qml")
    assert "L.scheduleOf(ids, running, q.map(" in s and "serviceSettings.ram_cap_gb" in s
    assert "function plannedPeak(im)" in s and "im.run.plan.peak_ram_gb" in s and "sc.peak_ram_gb" in s


# ------------------------------------------------------------------ note 3: Resume's not_resumed
def test_the_images_resume_could_not_carry_on_are_said_in_plain_words(root):
    from tests.test_early_fix import js
    one = [{"job_id": "j1", "item_id": "i1", "reason": "This image is no longer in the list. Add it again."}]
    assert js(root, "L.notResumedWords(%s, ['Kitchen.png'])" % json.dumps(one)) == \
        "Kitchen.png could not carry on after the pause: this image is no longer in the list. Add it again."
    assert js(root, "L.notResumedWords(%s, null)" % json.dumps(one)).startswith("A paused image could not carry on")
    two = one + [{"job_id": "j1", "item_id": "i2", "reason": "x"}]
    assert js(root, "L.notResumedWords(%s, null)" % json.dumps(two)) == "2 paused images could not carry on. Each row says why."
    assert js(root, "L.notResumedWords([], null)") == ""


def test_resume_says_the_services_not_resumed_list_once(qapp, root):
    from tests.test_early_fix import answer, js, spin
    answer(root, "if (path === '/api/resume') return { err: null, data: { paused: false, images: [], not_resumed: "
                 "[{ job_id: 'jx', item_id: 'ix', reason: 'Its plan is refused now.' }] } }; return null")
    js(root, "s.resume()")
    spin(qapp)
    said = js(root, "notices")
    assert said.count("A paused image could not carry on after the pause: its plan is refused now.") == 1
    answer(root, "if (path === '/api/resume') return { err: null, data: { paused: false, images: [], not_resumed: [] } }; return null")
    js(root, "s.resume()")
    spin(qapp)
    assert js(root, "notices") == said                      # nothing more for a Resume that carried everything on


# ------------------------------------------------------------------ notes 4 and 5: closing and the tray
def test_a_paused_batch_close_prompt_says_finish_carries_it_on():
    m = src("Main.qml")
    assert 'confirm.title = held ? "The batch is paused"' in m
    assert '" Finish in the background carries the batch on; Close keeps it paused for the next start."' in m
    assert '{ text: "Close", kind: "primary", value: "stop" }' in m
    # the prompt is dismissed when the batch ends by its own flag, not by a title's words
    assert "window.batchClosePrompt" in m and 'confirm.title.indexOf("still upscaling")' not in m


def test_a_window_back_from_the_tray_tells_the_service():
    m = src("Main.qml")
    assert 'service.post("/api/lifecycle/reopen", {}' in m
    assert "onVisibleChanged: if (visible && inTray) backFromTray()" in m
    assert "function onOpenRequested() { window.backFromTray();" in m


# ------------------------------------------------------------------ note 7: the copies of your images
def test_preferences_and_the_uninstall_prompt_name_the_copies_of_your_images():
    p, m = src("screens/PreferencesDialog.qml"), src("Main.qml")
    assert "Your results are not counted" not in p
    assert "Logs, records and the app's copies of your images " in p
    assert "the models, your settings and the app's copies of your images go too" in p
    assert "the downloaded models, your settings and the app's copies of your images. Your results are never removed." in m


# ------------------------------------------------------------------ note 8: the host
def test_support_details_start_in_documents_with_a_dated_name(tmp_path):
    from host import app
    docs = tmp_path / "Documents"
    t = app.bundle_target(str(docs), now=1764400000.0)
    assert Path(t).parent == docs and Path(t).name.startswith("artegra-support-")
    assert Path(t).suffix == ".zip" and len(Path(t).stem) == len("artegra-support-20251129-1706")


def test_saving_support_details_says_its_own_sentence(tmp_path):
    from host import app
    state = tmp_path / "state"
    (state / "logs").mkdir(parents=True)
    (state / "logs" / "app-20261129.jsonl").write_text("{}\n", encoding="utf-8")
    assert app.save_bundle(state, "") == ""
    assert app.save_bundle(state, str(tmp_path / "s.zip")) == app.BUNDLE_SAVED and (tmp_path / "s.zip").is_file()
    assert app.save_bundle(state, str(tmp_path / "missing" / "deeper" / "s.zip")) in (app.BUNDLE_SAVED, app.BUNDLE_FAILED)
    blocker = tmp_path / "file"
    blocker.write_text("x")
    assert app.save_bundle(state, str(blocker / "s.zip")) == app.BUNDLE_FAILED


def test_the_window_says_the_bundle_and_uninstall_sentences_itself():
    m, setup = src("Main.qml"), src("SetupView.qml")
    assert "var said = hostBridge.saveDiagnosticBundle(); if (said !== \"\") window.toast(said" in m
    assert "var why = hostBridge.uninstallProblem" in m and "prefsDialog.open = true" in m
    assert "setup.bundleWords = hostBridge.saveDiagnosticBundle()" in setup and 'property string bundleWords: ""' in setup
    host = (ROOT / "host" / "app.py").read_text(encoding="utf-8")
    assert "self._status = \"Diagnostic bundle" not in host and "self._uninstall_problem = UNINSTALL_FAILED" in host


def test_an_output_folder_may_be_chosen_while_the_engine_is_stopped(tmp_path):
    from host import app
    assert app.may_remember_output(str(tmp_path), ready=True, busy=False)
    assert app.may_remember_output(str(tmp_path), ready=False, busy=False)      # stopped, not starting
    assert not app.may_remember_output(str(tmp_path), ready=False, busy=True)   # while it starts, the start's folder
    assert not app.may_remember_output(str(tmp_path / "away"), ready=True, busy=False)
    assert not app.may_remember_output("", ready=True, busy=False)


def test_a_moved_output_folder_is_said_once(tmp_path):
    from host import app, installation
    assert app.take_output_notice(tmp_path) == ""
    rec = tmp_path / installation.OUTPUT_MOVED_RECORD
    rec.write_text(json.dumps({"from": str(tmp_path / "away" / "Renders"), "to": str(tmp_path / "Pictures"), "message": installation.OUTPUT_MOVED,
                               "at": 1.0}), encoding="utf-8")
    assert app.take_output_notice(tmp_path) == installation.OUTPUT_MOVED
    assert app.take_output_notice(tmp_path) == ""
    assert json.loads(rec.read_text(encoding="utf-8"))["seen"] is True
    m = src("Main.qml")
    assert "hostBridge.takeOutputNotice()" in m and "function onCompleted() { window.sayOutputNotice() }" in m


# ------------------------------------------------------------------ note 9: the ui checker's UIC-1 and UIC-6
def test_a_lighter_memory_choice_made_after_a_failure_replaces_the_held_one():
    """"Try again using less memory" and the band's "Use less memory" set the memory profile themselves; a choice
    Preferences held for later must not be applied over them by the 5 s timer."""
    m, s = src("Main.qml"), src("screens/Session.qml")
    assert 'function useLessMemory() { service.post("/api/settings", { memory_profile: "balanced" }, function (err) { if (!err) session.holdMemory("");' in m
    # (v6b:qa-fix-1, a refused change returns first, so the taken one holds nothing and queues the image)
    assert 'if (err) { notice("Use less memory could not be turned on, so the image was not queued again. " + err.message, "", -1); return }' in s
    assert 'holdMemory(""); refreshSettings()       // it replaces a held Preferences choice' in s


def test_a_row_being_added_back_says_so_in_its_remove_reason():
    # v6b:integrate-fix: the row menu's reason is the one rule's (Session.heldReason), a row being added back first
    m, s = src("Main.qml"), src("screens/Session.qml")
    assert 'items.push({ text: "Remove", disabled: !s.removable(im), reason: s.heldReason(im),' in m
    assert 'if (!im) return ""\n        if (im.restoring) return "This image is being added back to the list."' in s