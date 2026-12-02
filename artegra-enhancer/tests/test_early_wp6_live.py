"""

packages are merged. Each test runs one scenario of tests/qa/early_wp6_drive.py in its own process, as
tests/test_host_states.py does; nothing uses a graphics card. With V6_EARLY_SHOTS=<dir> the walks save their pictures,
and V6_EARLY_SCALE sets the process scale (QT_SCALE_FACTOR).

- First-run setup on a demo state (host.app --demo --setup-walk): the licence step, then the real steps and fraction
  of the demo installation, Pause and Resume, the receipt, and the engine starting after it.
- Repair: a removed file restored under the Repair card, which closes when the repair ends; first-run setup never shows.
- A Preferences change reaching the service (/api/settings) and coming back.
- Preferences > Graphics on the three consumer machines (plan 3.4), each with its own figures.

The merge gated setup and Repair on installationBridge.available (Main.qml setupShown, repairAvailable), so the walks need
no stopgap: setup shows and Repair is offered on the setup walk's demo by the window's own rules, and each walk asserts
that its findings name none.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "tests" / "qa" / "early_wp6_drive.py"

pytest.importorskip("PySide6")

# the plan's consumer machines (3.4), injected into the fake engine (service/runner.py gpu_list, service/settings.py)
MACHINES = {
    "64gb": {"ENHANCER_TEST_RAM_GB": "61.56", "CU_FAKE_GPUS": "1", "CU_FAKE_GPU_NAME": "NVIDIA GeForce RTX 5090",
             "CU_FAKE_GPU_MEM_GB": "31.84", "CU_FAKE_VRAM_FREE": "30.9"},
    "32gb": {"ENHANCER_TEST_RAM_GB": "31.8", "CU_FAKE_GPUS": "1", "CU_FAKE_GPU_NAME": "NVIDIA GeForce RTX 4070 Ti SUPER",
             "CU_FAKE_GPU_MEM_GB": "16", "CU_FAKE_VRAM_FREE": "15.1"},
    "12gbcard": {"ENHANCER_TEST_RAM_GB": "61.56", "CU_FAKE_GPUS": "1", "CU_FAKE_GPU_NAME": "NVIDIA GeForce RTX 3060",
                 "CU_FAKE_GPU_MEM_GB": "12", "CU_FAKE_VRAM_FREE": "11.1"},
}


def drive(scenario, tmp_path, **env_extra):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic",
               CU_FAKE_STAGE_SECONDS="1.5", CU_FAKE_GPUS="1", CU_LIVE_PREVIEW="off")
    for name in [k for k in env if k.startswith(("CU_FAST", "CU_SPLIT", "CU_FAKE_FAULT"))]:
        env.pop(name)
    env.pop("V6_EARLY_FIXTURE", None)                  # live: never a recording
    if os.environ.get("V6_EARLY_SCALE"):
        env["QT_SCALE_FACTOR"] = os.environ["V6_EARLY_SCALE"]
    if os.name == "nt":
        env["QT_QPA_FONTDIR"] = str(Path(os.environ["SystemRoot"]) / "Fonts")
    env.update(env_extra)
    result = subprocess.run([sys.executable, "-B", str(DRIVER), scenario, str(tmp_path / "state")], cwd=ROOT, env=env,
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=400)
    out = result.stdout + result.stderr
    match = re.search(r"^FOUND (.*)$", result.stdout, re.M)
    assert match and result.returncode == 0, out[-4000:]
    return json.loads(match.group(1))


def test_first_run_setup_walks_the_real_steps_on_the_demo_state(tmp_path):
    found = drive("setup_first_run", tmp_path)
    assert found["stopgaps"] == [], found["stopgaps"]
    assert found["licence_step"]["stage"] == 0 and not found["licence_step"]["workspace_enabled"], found
    assert found["licence_step"]["start_disabled"] and found["licence_step"]["start_reason"] == "Accept the licences to start.", found
    assert not found["licence_step"]["engine_started"], "no engine starts before setup has finished"
    assert found["keys_behind_changed_nothing"], found
    assert found["accepted"] and found["pause_pressed"] and found["resume_pressed"], found
    assert found["paused"]["stage"] == "paused" and found["paused"]["card_paused"] and found["paused"]["parts_kept"] >= 1, found
    assert re.fullmatch(r"Paused at \d+\.\d of 12\.0 MB", found["paused"]["words"]), found["paused"]
    assert found["fractions_never_go_back"] and found["fraction_values"] > 5, found
    assert {0, 1, 3} <= set(found["stages_seen"]), found
    assert found["workspace_disabled_throughout"] and found["complete"] and found["setup_hidden_after"], found
    assert all(found["model_files"].values()) and found["written_under_state"], found
    assert found["engine_ready_after"] and found["connected_after"], found


def test_repair_restores_what_is_missing_under_its_card(tmp_path):
    found = drive("repair", tmp_path)
    assert found["stopgaps"] == [], found["stopgaps"]
    assert found["maintenance_repair"]["found"] and not found["maintenance_repair"]["disabled"], found["maintenance_repair"]
    assert found["complete_at_start"] and not found["setup_shown_at_start"], found
    assert found["confirm"]["title"] == "Repair the installation?" and found["confirm_pressed"], found
    assert found["repair_ran"] and found["card_shown_while_running"] and found["setup_never_shown"], found
    assert found["complete_throughout"] and found["repairing_flag"] and found["fractions_never_go_back"], found
    assert found["workspace_disabled_while_running"], found
    assert found["card_closed_after"] and found["end_stage"] == "ready", found
    assert all(found["model_files"].values()), found
    assert found["engine_ready_after"], found


def test_a_preferences_change_reaches_the_service_and_comes_back(tmp_path):
    found = drive("prefs_change", tmp_path, CU_FAKE_GPUS="2")
    assert found["before"] == {"memory_profile": "auto", "split": True, "notify": True}, found
    assert found["draft"] == {"memory_profile": "balanced", "split": False, "notify": False}, found
    assert found["dialog_closed_on_save"], found
    assert found["service_after"] == {"memory_profile": "balanced", "split": False, "notify": False}, found
    assert found["came_back"] == found["service_after"] and found["radio_chosen"] == ["Use less memory"], found


@pytest.mark.parametrize("machine", sorted(MACHINES))
def test_each_machine_shows_its_own_graphics_page(tmp_path, machine):
    env = MACHINES[machine]
    found = drive("graphics_machine", tmp_path, **env)
    svc = found["service"]
    mem = float(env["CU_FAKE_GPU_MEM_GB"])
    assert svc["cards"] == [{"name": env["CU_FAKE_GPU_NAME"], "mem_total_gb": mem}], found
    assert found["card_rows"] == ["GPU 1", f"{env['CU_FAKE_GPU_NAME']}, {round(mem)} GB"], found
    small = mem <= 24
    assert svc["profiles"] == ["balanced" if small else "reference"], found
    assert ("Uses less memory now." if small else "Uses the original settings now.") in found["words"], found
    one = "This computer has one graphics card."
    assert found["split"] == {"disabled": True, "chosen": False, "reason": one, "sentence": one}, found
    # the memory line's figure is the service's own, once it sends it (WP1); never one the window holds
    figure = svc["auto_balanced_max_gb"]
    line = (f"For cards up to {figure:g} GB and very large images. Slower." if figure
            else "For smaller cards and very large images. Slower.")
    assert line in found["words"], found
    lim = svc["limits"]
    if lim:
        assert found["dialog_machine"]["ramGb"] == pytest.approx(float(env["ENHANCER_TEST_RAM_GB"])), found
        assert found["dialog_machine"]["capGb"] == pytest.approx(svc["ram_cap_gb"]) and found["dialog_machine"]["measured"] is False, found
    else:
        assert found["dialog_machine"] is None, found


def test_whats_new_opens_once_after_an_update_and_close_marks_it_seen(tmp_path):
    """The merge's Main.qml lines (whatsNewWanted, whatsNew.seen): the host says the card is due, the window opens it by
    itself, and Close tells the host, which keeps this version so the card does not open again."""
    found = drive("whats_new", tmp_path)
    assert found["opened_by_itself"] and found["due_while_open"], found
    assert found["title"].startswith("What's new in "), found
    assert found["close_pressed"] and found["closed"] and not found["due_after"], found
    assert found["kept_version"] and found["kept_version"] != "4.9.0", found
