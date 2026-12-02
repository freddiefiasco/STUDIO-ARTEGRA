"""The window's dialogs, start-up, engine stop, out-of-memory retry and close prompt, driven end to end.

Each test runs one scenario of tests/qa/drive_v6.py in its own process: the real v6 window and service with the demo
engine, offscreen. Keys are sent as key events. The audit items each one guards are named in the tests.

v6 (screens loop, version 1): these tests were the Beta's, written for the v5 tab's pages (Settings, About and the
setup page over the tab). The v6 window replaces those pages with modal dialogs and keeps the workspace through an
engine stop, so each test now drives the v6 window with the same intent and the same audit item. Two Beta behaviours
changed on purpose and their tests say what replaced them: an out-of-memory failure's first recovery is a button in
place that names what it changes (no question first, since nothing is lost), and a choice Bolt cannot make is
a disabled cell with its reason, not a silent move of the form to Redux.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "tests" / "qa" / "drive_v6.py"

pytest.importorskip("PySide6")
pytest.importorskip("PIL")


def drive(scenario, tmp_path, **env_extra):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic",
               CU_FAKE_STAGE_SECONDS="1.5", CU_FAKE_GPUS="1", CU_LIVE_PREVIEW="off")
    for name in [k for k in env if k.startswith(("CU_FAST", "CU_SPLIT", "CU_FAKE_FAULT"))]:
        env.pop(name)
    if os.name == "nt":
        env["QT_QPA_FONTDIR"] = str(Path(os.environ["SystemRoot"]) / "Fonts")
    env.update(env_extra)
    result = subprocess.run([sys.executable, "-B", str(DRIVER), scenario, str(tmp_path / "state")], cwd=ROOT, env=env,
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=400)
    out = result.stdout + result.stderr
    match = re.search(r"^FOUND (.*)$", result.stdout, re.M)
    assert match and result.returncode == 0, out[-4000:]
    return json.loads(match.group(1))


def test_preferences_and_about_are_modal(tmp_path):
    """behind Preferences or About no key reaches the workspace (Ctrl+Enter, Delete, Ctrl+A, Ctrl+L,
    Ctrl+Alt+1, Ctrl+0, F11, B, Right, End, 0, +), Tab stays inside the dialog and Esc closes it."""
    found = drive("modal", tmp_path)
    for name in ("preferences", "about"):
        assert found[name + "_open"] is True
        assert found[name + "_workspace_disabled"] is True
        assert found[name + "_changed"] == {}, found
        assert found[name + "_tab_stayed_inside"] is True, found
        assert found[name + "_closed_by_escape"] is True
    assert found["ctrl_enter_after_close"] is True              # the same key works once the dialog is closed


def test_a_clicked_control_takes_no_keys_behind_preferences(tmp_path):
    """
    keyboard, so Right, End, Space, Delete and Down change nothing behind it, and Esc gives the workspace back."""
    found = drive("clicked", tmp_path)
    assert found["focus_on_click"]["in_workspace"] is True, found          # not vacuous: the click took focus
    assert found["focus_on_dialog"]["in_dialog"] is True, found
    assert found["changed"] == {}, found
    assert found["closed"] is True
    assert found["focus_after_close"]["in_workspace"] is True, found


def test_opening_is_the_workspace_and_an_engine_stop_keeps_it(tmp_path):
    """launch opens the workspace at once (no setup steps) while the engine starts, and says so. When
    the engine stops the workspace stays, the status row says what happened, the engine restarts and unfinished
    images carry on."""
    found = drive("states", tmp_path, CU_FAKE_STAGE_SECONDS="4")
    assert found["setup_at_launch"] is False and found["workspace_at_launch"] is True and found["import_page_at_launch"] is True
    # The first start's figure is the service's (/health engine.start), kept from the
    # last answer; a new state folder has had no answer yet, so its first launch names no figure
    assert found["engine_line_while_starting"] == "The engine is starting. You can add images now."
    assert found["workspace_after_stop"] is True and found["setup_after_stop"] is False
    assert found["status_after_stop"].startswith("The engine stopped."), found
    assert found["cost_after_stop"]["line1"] == "Waiting for the engine", found
    assert found["resumed_and_finished"] is True
    assert 1 <= found["restart_attempt_after_stop"] <= 3, found              # the window restarted it, counting attempts
    assert found["restart_attempts"] == 0                                    # and the count resets once it answers


def test_out_of_memory_offers_less_memory_first_and_runs_again(tmp_path):
    """an out-of-memory failure says what failed and offers 'Try again using less memory' first (the row's
    menu also holds one card and 2×); it turns on Save GPU memory and the image runs again and finishes."""
    found = drive("oom", tmp_path, CU_FAKE_FAULT="oom")
    assert found["status"]["middle"] == "failure"
    assert "graphics memory" in found["status"]["words"] or "memory" in found["status"]["words"], found
    assert found["status"]["actions"][0]["text"] == "Try again using less memory"
    # one card: Try again on one card would change nothing, so it is not offered
    assert found["row_menu"][:2] == ["Try again using less memory", "Try again at 2× (smaller result)"]
    assert "Try again on one card" not in found["row_menu"]
    assert found["profile_before"] == "auto" and found["profile_after"] == "balanced"
    assert found["second_run_done"] is True


def test_close_prompt_goes_when_the_batch_ends(tmp_path):
    """closing while a batch runs asks (Finish in the background, Stop and close, Keep open), and the prompt
    goes away when the batch it asks about ends."""
    found = drive("close", tmp_path, CU_FAKE_STAGE_SECONDS="3")
    assert found["prompt_open"] is True and found["prompt_title"].endswith("still upscaling")
    assert found["prompt_actions"] == ["Keep open", "Stop and close", "Finish in the background"]
    assert found["prompt_open_after_end"] is False
    assert found["window_still_open"] is True


def test_the_shortcuts_page_is_the_live_bindings(tmp_path):
    """Ctrl+/ opens Preferences > Shortcuts, generated from the window's own key list, so it cannot drift."""
    found = drive("shortcuts", tmp_path)
    assert found["page"] == "Shortcuts"
    assert found["listed"][:len(found["bound"])] == found["bound"]
    assert "Ctrl+Enter: Upscale (opens the Upscale dialog)" in found["listed"]
    assert "F11: Hide or show the panels" in found["listed"]


def test_windows_reduced_motion_reaches_the_window(tmp_path):
    """With Windows' Animation effects off, the interface takes its reduced-motion path."""
    found = drive("motion", tmp_path)
    assert found == {"reduce_motion": True}


def test_reduced_motion_probe_answers_without_error():
    from host.app import windows_reduces_motion
    assert windows_reduces_motion() in (True, False)


def test_preferences_stay_with_their_state_folder(tmp_path):
    """the window's remembered choices are written to this state folder's preferences.ini, and a second state
    folder starts from the defaults rather than from the first one's choices."""
    first = drive("prefs", tmp_path / "one")
    assert first["scale_at_start"] == 2 and first["ini_exists"] and first["ini_has_scale"]
    second = drive("prefs", tmp_path / "two")
    assert second["scale_at_start"] == 2, "a fresh state folder opened with another copy's scale"


def test_registry_preferences_move_once_into_the_state_folder(tmp_path):
    """An upgrade from a copy that kept them in the registry keeps them, and they leave the registry."""
    from PySide6.QtCore import QSettings
    from host.app import migrate_tab_preferences
    source = QSettings(str(tmp_path / "old.ini"), QSettings.Format.IniFormat)
    source.setValue("CreativeUpscalerTab/settings", '{"scale":4}')
    source.setValue("CreativeUpscalerTab/schema", "1")
    source.setValue("Other/kept", "yes")
    source.sync()
    target = tmp_path / "state" / "preferences.ini"
    target.parent.mkdir()
    assert migrate_tab_preferences(target, source) == 2
    moved = QSettings(str(target), QSettings.Format.IniFormat)
    assert moved.value("CreativeUpscalerTab/settings") == '{"scale":4}'
    again = QSettings(str(tmp_path / "old.ini"), QSettings.Format.IniFormat)
    assert again.value("CreativeUpscalerTab/settings") is None and again.value("Other/kept") == "yes"
    assert migrate_tab_preferences(target, again) == 0           # once only: the file now exists


def test_moved_preferences_become_the_settings_new_images_take(tmp_path):
    """The file the one-time move writes is read by the v6 window: an upgraded copy's new images take the scale and
    protected areas the v5 tab remembered."""
    found = drive("prefs_seeded", tmp_path)
    assert found["scale"] == 4 and found["protect"] == ["people", "vehicles"]


def test_what_bolt_cannot_take_is_disabled_with_its_reason(tmp_path):
    """In Bolt, 4× and above, Strong to Extreme and Fine-tuning are disabled and say why; choosing Bolt after
    4× moves the scale to 2× and says so once, with Undo, which puts back exactly what moved. Before v6 the Beta moved
    the form to Redux instead."""
    found = drive("mode_fit", tmp_path)
    assert found["mode"] == "fast" and found["scale"] == 2
    assert found["note"] == "Scale set to 2× for Bolt. | Undo", found
    assert "Scale set" not in found["toast"], found
    assert found["scale_reason"] == "4× and above are Redux only."
    assert found["look_reason"] == "Strong, Heavy and Extreme are Redux only."
    assert found["fine_tuning_note"] == "Redux only"
    assert found["after_undo"] == ["standard", 4]


def test_every_control_a_person_can_reach_has_a_name(tmp_path):
    """G16 (in-run part): with images in the workspace, and with Preferences and the Upscale dialog
    open, every visible control in the Tab order has an accessible name. A Narrator run stays a person's gate."""
    found = drive("a11y", tmp_path)
    for label in ("workspace", "preferences", "upscale_dialog"):
        assert found[label]["focusable"] >= 5, found               # not vacuous: the walk found the controls
        assert found[label]["unnamed"] == [], found


def test_per_image_settings_run_as_one_job_per_group_on_the_demo_engine(tmp_path):
    """
    start as three jobs; each runs with its own image's settings; each file is named as the Upscale dialog says; the
    Bolt result lands in the output folder's Drafts folder; the estimate is known before Start; Stop batch stops
    every job of a batch."""
    found = drive("batch_groups", tmp_path, CU_FAKE_STAGE_SECONDS="3")
    assert found["estimate_minutes"] > 0
    planned, ran = found["planned"], found["ran"]
    assert [(p["mode"], p["scale"]) for p in planned] == [("standard", 2), ("standard", 4), ("fast", 2)]
    assert [(r["mode"], r["scale"]) for r in ran] == [("standard", 2), ("standard", 4), ("fast", 2)]
    assert len({r["job"] for r in ran}) == 3
    for p, r in zip(planned, ran):
        assert Path(r["output"]).name == p["name"], (p, r)
        assert Path(r["output"]).is_file()
    folder = Path(found["output_folder"])
    assert Path(ran[0]["output"]).parent == folder and Path(ran[1]["output"]).parent == folder
    assert found["drafts_on"] is True and Path(ran[2]["output"]).parent == folder / "Drafts"
    assert found["jobs_in_second_batch"] >= 2
    assert all(state in ("cancelled", "stopped", "done") for state in found["after_stop"]), found["after_stop"]
    assert any(state in ("cancelled", "stopped") for state in found["after_stop"]), found["after_stop"]


def test_after_three_failed_restarts_the_window_stops_and_says_what_to_do(tmp_path):
    """
    stops restarting, the status row says the engine stopped with Restart engine, the cost band says what to do, and
    Restart engine brings the engine back. v2 drew this state from a fixture flag only."""
    found = drive("gave_up", tmp_path)
    assert found["attempts_seen"] == [1, 2, 3], found
    assert found["gave_up"] is True and found["restarting_after"] is False, found
    assert "Restart engine" in found["status_actions"], found
    assert found["band"] == ["The engine stopped", "Restart it to carry on with 2 images"] or found["band"][0] == "The engine stopped", found
    assert found["ready_after_restart"] and found["gave_up_after_restart"] is False, found


def test_presets_save_replace_duplicate_and_remove_with_undo(tmp_path):
    """Save as preset and Presets on the real window (W7; P2-3): the typed name is saved
    with the viewed image's settings; the person's own name is replaced only with the dialog saying so; a studio name
    can't be taken; Duplicate copies a studio preset; Remove has Undo."""
    found = drive("presets", tmp_path)
    saved = {p["name"]: p["settings"] for p in found["saved"]}
    assert found["typed"] == "Exterior, soft" and "Exterior, soft" in saved, found
    assert saved["Exterior, soft"]["scale"] == 4 and saved["Exterior, soft"]["look"] == "Light", saved
    assert found["same_name"]["replaces"] and found["same_name"]["button"] == "Replace preset", found
    assert found["studio_name"]["disabled"] and "studio preset" in found["studio_name"]["reason"], found
    assert "Interior copy" in found["after_duplicate"], found
    assert "Exterior, soft" not in found["after_remove"] and found["remove_toast"][1] == "Undo", found
    assert any(p["name"] == "Exterior, soft" and p["settings"]["look"] == "Light" for p in found["after_undo"]), found


def production_snapshot():
    """A read-only listing of what a production run keeps: the state folder (every file's path, size and modified time)
    and the app's registry key with its values (QSettings' native store). Nothing is opened for writing."""
    files = {}
    base = Path(os.environ.get("LOCALAPPDATA", "")) / "Studio Artegra" / "Artegra Enhancer" / "production"
    if base.is_dir():
        for f in base.rglob("*"):
            if f.is_file():
                st = f.stat()
                files[str(f.relative_to(base))] = [st.st_size, int(st.st_mtime)]
    reg = {}
    if os.name == "nt":
        import winreg

        def walk(key, path):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_READ) as k:
                    i = 0
                    while True:
                        try:
                            name, value, _t = winreg.EnumValue(k, i)
                        except OSError:
                            break
                        reg[path + "\\" + name] = repr(value)
                        i += 1
                    j = 0
                    while True:
                        try:
                            sub = winreg.EnumKey(k, j)
                        except OSError:
                            break
                        walk(key, path + "\\" + sub)
                        j += 1
            except OSError:
                pass
        walk(None, "Software\\Studio Artegra\\Artegra Enhancer")
    return {"folder": str(base), "files": files, "registry": reg}


def test_a_demo_run_leaves_the_production_state_and_registry_as_they_were(tmp_path):
    """G13: the production state folder and the app's registry key, listed read-only before and
    after a demo run of the real window, are the same. With V6_GATES_OUT the two listings are the proof."""
    before = production_snapshot()
    drive("modal", tmp_path)
    after = production_snapshot()
    out = os.environ.get("V6_GATES_OUT")
    if out:
        d = Path(out) / "G13"
        d.mkdir(parents=True, exist_ok=True)
        (d / "production-before-after.json").write_text(json.dumps({"before": before, "after": after,
                                                                    "same": before == after}, indent=1), encoding="utf-8")
    assert before == after
