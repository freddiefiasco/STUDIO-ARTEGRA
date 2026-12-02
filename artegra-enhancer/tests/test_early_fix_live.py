"""

These START THE SERVICE (the demo service with the fake engine, on ports 18950-18969; nothing uses a graphics card). Each
test runs one scenario of tests/qa/early_fix_drive.py in its own process, offscreen, on a consumer machine the fake service
is told. With V6_EARLY_SHOTS=<dir> the walks save their pictures; V6_EARLY_SCALE sets the scale.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "tests" / "qa" / "early_fix_drive.py"
X = "×"

M64 = {"ENHANCER_TEST_RAM_GB": "61.56", "CU_FAKE_GPUS": "1", "CU_FAKE_GPU_NAME": "NVIDIA GeForce RTX 5090",
       "CU_FAKE_GPU_MEM_GB": "31.84", "CU_FAKE_VRAM_FREE": "30.9"}
M32 = {"ENHANCER_TEST_RAM_GB": "31.8", "CU_FAKE_GPUS": "1", "CU_FAKE_GPU_NAME": "NVIDIA GeForce RTX 4070 Ti SUPER",
       "CU_FAKE_GPU_MEM_GB": "16", "CU_FAKE_VRAM_FREE": "15.1"}
M12 = {"ENHANCER_TEST_RAM_GB": "61.56", "CU_FAKE_GPUS": "1", "CU_FAKE_GPU_NAME": "NVIDIA GeForce RTX 3060",
       "CU_FAKE_GPU_MEM_GB": "12", "CU_FAKE_VRAM_FREE": "11.1"}

pytest.importorskip("PySide6")
pytest.importorskip("PIL")


def drive(scenario, tmp_path, machine, **env_extra):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic",
               CU_FAKE_STAGE_SECONDS="1.5", CU_LIVE_PREVIEW="off")
    for name in [k for k in env if k.startswith(("CU_FAST", "CU_SPLIT", "CU_FAKE_FAULT", "V6_EARLY_FIXTURE"))]:
        env.pop(name)
    if os.environ.get("V6_EARLY_SCALE"):
        env["QT_SCALE_FACTOR"] = os.environ["V6_EARLY_SCALE"]
    if os.name == "nt":
        env["QT_QPA_FONTDIR"] = str(Path(os.environ["SystemRoot"]) / "Fonts")
    env.update(machine)
    env.update(env_extra)
    result = subprocess.run([sys.executable, "-B", str(DRIVER), scenario, str(tmp_path / "state")], cwd=ROOT, env=env,
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=500)
    out = result.stdout + result.stderr
    match = re.search(r"^FOUND (.*)$", result.stdout, re.M)
    assert match and result.returncode == 0, out[-4000:]
    return json.loads(match.group(1))


def by_width(trace, w):
    return [m for m in trace["modes"] if m["w"] == w][0]


def row_of(trace, name):
    return [t for t in trace["table"] if t["name"] == name][0]


def test_bolt_picked_from_redux_keeps_the_refused_images_limit_word(tmp_path):
    """the 4000 x 2500 render Bolt refuses for its size says why on its row, and the band splits the batch."""
    f = drive("bolt_from_redux", tmp_path, M64)
    big = [r for r in f["refusals"] if r["w"] == 4000][0]
    assert (big["fast_refusal"] or {}).get("reason") == "size"
    a = f["after_bolt"]
    m = by_width(a, 4000)
    assert m["mode"] == "standard" and m["limitMode"] == "fast" and m["limit"].startswith("Over ")
    row = row_of(a, m["name"])
    assert row["status"] == "limit" and row["statusWord"] == m["limit"], row
    assert by_width(a, 3000)["mode"] == "fast"
    assert a["cost"]["line1"].endswith(": 1 in Bolt, 1 in Redux"), a["cost"]
    assert "runs in Redux" in (a["cost"].get("tip") or a["costTip"] or ""), (a["cost"], a["costTip"])
    assert f["undo"] == 1
    assert by_width(f["after_undo"], 4000)["limit"] == "" and by_width(f["after_undo"], 3000)["mode"] == "standard"
    assert by_width(f["after_redo"], 4000)["limitMode"] == "fast" and by_width(f["after_redo"], 3000)["mode"] == "fast"


def test_new_images_in_bolt_start_and_the_refused_one_runs_in_redux(tmp_path):
    """with Preferences > New images in Bolt, the refused render is added in Redux with its word; Upscale starts
    both (Bolt for one, Redux for the other); "Upscaling 2 images." is said once, after the service took them."""
    f = drive("bolt_by_default", tmp_path, M64)
    m = by_width(f["added"], 4000)
    assert m["mode"] == "standard" and m["limitMode"] == "fast"
    assert row_of(f["added"], m["name"])["status"] == "limit"
    assert by_width(f["added"], 3000)["mode"] == "fast"
    assert "Upscaling 2 images." in f["toasts_after_start"]
    assert not any("Bolt works on images" in t for t in f["toasts_after_start"]), f["toasts_after_start"]
    ran = {i["name"]: (i["mode"], i["state"]) for j in f["service_jobs"] for i in j["items"]}
    assert ran[m["name"]] == ("standard", "done") and ran[by_width(f["added"], 3000)["name"]] == ("fast", "done"), ran
    started = [a for a in f["after_done"]["activity"] if a["kind"] == "started"]
    assert [a["text"] for a in started] == ["Started 2 images."]
    # held by its run, the refused render's row reads the run (never its limit word), and once done it is a done
    # row that is not edited, while the chosen mode stays on the image (v6b:integrate)
    held = row_of(f["while_held"], m["name"])
    assert held["status"] in ("queued", "starting", "working", "saving", "done") and "Redux" not in (held["statusWord"] or ""), held
    done = row_of(f["after_done"], m["name"])
    assert done["status"] == "done" and "Redux" not in (done["statusWord"] or ""), done
    assert {e["w"]: e["editable"] for e in f["after_done"]["editable"]}[4000] is False
    assert by_width(f["after_done"], 4000)["limitMode"] == "fast"


def test_a_start_bolt_refuses_for_one_image_moves_it_to_redux_and_starts_both(tmp_path):
    """
    refused image to Redux with its word; both images start, one job each; one "Upscaling 2 images." and no refusal."""
    f = drive("bolt_split_at_start", tmp_path, M64)
    assert all(m["mode"] == "fast" and not m["limit"] for m in f["forced"]["modes"]), f["forced"]["modes"]
    assert "Upscaling 2 images." in f["toasts_after_start"]
    assert not any("Bolt works on images" in t for t in f["toasts_after_start"]), f["toasts_after_start"]
    ran = {i["name"]: (i["mode"], i["state"]) for j in f["service_jobs"] for i in j["items"]}
    big, small = by_width(f["after_done"], 4000), by_width(f["after_done"], 3000)
    assert ran[big["name"]] == ("standard", "done") and ran[small["name"]] == ("fast", "done"), ran
    assert len(f["service_jobs"]) == 2, "one job for each mode"
    assert big["limitMode"] == "fast" and big["limit"].startswith("Over "), big
    # done, the refused render's row is a done row (v6b:integrate)
    done = row_of(f["after_done"], big["name"])
    assert done["status"] == "done" and "Redux" not in (done["statusWord"] or ""), done


def test_out_of_memory_on_one_large_card_recovers_and_the_status_row_follows(tmp_path):
    """one 32 GB card: no Try again on one card; less memory first; once it is done, no stale summary."""
    f = drive("recover_one_card", tmp_path, M64, CU_FAKE_FAULT="oom", CU_FAKE_FAULT_DIR=str(tmp_path / "faults"))
    assert f["service_error"]["code"] == "gpu_oom"
    st = f["failed"]["status"]
    assert st["words"] == f["service_error"]["text"]
    assert [a["text"] for a in st["actions"]] == ["Try again using less memory"]
    menu = [x["text"] for x in f["row_menu"]]
    assert "Try again on one card" not in menu and menu[:2] == ["Try again using less memory", "Try again at 2" + X + " (smaller result)"]
    assert f["settings_before"]["split"] == f["settings_after"]["split"], "no switch changed with no word"
    assert f["settings_after"]["memory_profile"] == "balanced"
    done = f["after_done"]["status"]
    assert done.get("middle") == "summary" and done["words"].startswith("1 done."), done
    assert "The next images use less memory." in f["toasts_after_recovery"]


def test_out_of_memory_on_a_card_auto_already_runs_light_offers_plain_try_again(tmp_path):
    """a 12 GB card is already on the lighter profile, at 2x: Try again, the setting unchanged, and it says nothing
    """
    f = drive("recover_small_card", tmp_path, M12, CU_FAKE_FAULT="oom", CU_FAKE_FAULT_DIR=str(tmp_path / "faults"))
    assert [p["name"] for p in f["health_memory_before"]] == ["balanced"]
    st = f["failed"]["status"]
    assert [a["text"] for a in st["actions"]] == ["Try again"]
    menu = f["row_menu"]
    assert "Try again using less memory" not in [x["text"] for x in menu]
    assert {"text": "Try again at 2" + X + " (smaller result)", "disabled": True, "reason": "This image is already at 2" + X + "."} in menu
    assert f["settings_after"] == f["settings_before"]
    assert not any("less memory" in t for t in f.get("toasts_after_recovery", []))
    assert f["after_done"]["status"]["words"].startswith("1 done.")


def test_the_computers_memory_running_out_says_so_and_offers_the_smaller_upscale(tmp_path):
    """a system-memory failure (the fake fault ramoom): the service's own sentence and code; the first recovery is
    the smaller upscale, never the graphics-memory profile; pressed, the image runs at 2x."""
    f = drive("recover_system_memory", tmp_path, M64, CU_FAKE_FAULT="ramoom", CU_FAKE_FAULT_DIR=str(tmp_path / "faults"))
    err = f["service_error"]
    assert err["code"] == "ram_oom" and "system memory" in err["text"]
    st = f["failed"]["status"]
    assert st["words"] == err["text"] and "graphics" not in st["words"]
    assert [a["text"] for a in st["actions"]] == ["Try again at 2" + X + " (smaller result)"]
    assert "Try again using less memory" not in [x["text"] for x in f["row_menu"]]
    assert f["settings_after"]["memory_profile"] == f["settings_before"]["memory_profile"]
    last = f["service_jobs"][0]["items"][0]
    assert last["state"] == "done" and last["scale"] == 2


def test_use_2x_on_a_row_already_at_2x_says_why_it_cannot(tmp_path):
    """the 32 GB PC refuses the image at 2x (3000 x 2000; tests/integrate_premises.py); Use 2x would change
    nothing, so it is disabled with its reason."""
    f = drive("refused_row_menu", tmp_path, M32)
    use = [x for x in f["row_menu"] if x["text"].startswith("Use ")]
    assert use == [{"text": "Use 2" + X, "disabled": True, "reason": "This image is already at 2" + X + "."}], f["row_menu"]
