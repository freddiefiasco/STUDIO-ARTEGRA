"""WP5's live walks: the window's status row, cost band, close prompt and update check on the

Each test runs one scenario of tests/qa/early_wp5_drive.py in its own process and holds its FOUND to that scenario's
checks (CHECKS below). The same checks are evaluated on each scenario's fixture dry run (evaluate(); the package's
done condition), where a check marked live may fail because a recording cannot do what it needs (the result says which).
With V6_EARLY_SHOTS=<dir> the driver also saves each walk's pictures and zone reports at 1920 x 1080 and 1280 x 800;
V6_EARLY_SCALE sets the process scale (QT_SCALE_FACTOR). Machines are injected through the service's test variables
(service/runner.py, settings.py).
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "tests" / "qa" / "early_wp5_drive.py"
CARD12 = ("GPU 1 has 12 GB of graphics memory, so it works in smaller pieces. Results can differ slightly and take longer. "
          "The time is not measured on such cards yet.")
LIVE, BOTH = True, False          # whether a check needs the live service (a dry run on a recording may fail it)


def _start(f):
    return f.get("engine_start") or {}


def _off(f):
    w = [x for x in f.get("workers") or [] if x.get("state") == "failed"]
    return w[0]["gpu"] + 1 if len(w) == 1 else 0


# scenario -> [(what the check holds, needs the live service, check)]
CHECKS = {
    "launch_first": [
        ("every target found", BOTH, lambda f: all(f["targets"].values())),
        ("before the first answer the line names no figure (none kept yet)", LIVE,
         lambda f: f["line_before_answer"] == "The engine is starting. You can add images now." and f["kept_before"] is None),
        ("the answer carries engine.start with a figure, measured false and its note (WP1's stub)", BOTH,
         lambda f: _start(f).get("first_start_s", 0) > 0 and _start(f).get("measured") is False and bool(_start(f).get("note"))),
        ("the answer's figure is kept with the state folder's preferences", BOTH, lambda f: f["kept_equals_answer"] is True),
        ("two images added for the restored launch", LIVE, lambda f: f["images"] == 2),
    ],
    "launch_restored": [
        ("every target found", BOTH, lambda f: all(f["targets"].values())),
        ("before the answer the line names the kept figure", BOTH,
         lambda f: bool(f["kept_before"]) and f["line_before_answer"] == "The engine is starting. The first start takes about %d min. "
         "You can add images now." % round(f["kept_before"]["first_start_s"] / 60)),
        ("the workspace is restored and says so", BOTH,
         lambda f: f["images"] > 0 and f["restored_count"] == f["images"]
         and f["toast"] == "Restored %d images from the last session." % f["images"]),
    ],
    "engine_restarts": [
        ("every target found", BOTH, lambda f: all(f["targets"].values())),
        ("each of three restarts is said with its attempt", LIVE,
         lambda f: f["attempts_seen"] == [1, 2, 3]
         and f["attempt_words"] == ["The engine stopped. Restarting it (attempt %d of 3)…" % k for k in (1, 2, 3)]),
        ("then the engine stopped, with Restart engine", BOTH,
         lambda f: f["status"] == "The engine stopped." and f["status_actions"] == ["Restart engine"]),
        ("the band says what to do", BOTH,
         lambda f: f["band"][0] == "The engine stopped" and re.fullmatch(r"Restart it to carry on with \d+ images?", f["band"][1]) is not None),
        ("Restart engine starts it, and the window stops giving up", LIVE,
         lambda f: f["ready_after_restart"] is True and f["gave_up_after_restart"] is False),
    ],
    "one_card_failing": [
        ("every target found", BOTH, lambda f: all(f["targets"].values())),
        ("exactly one card is off", BOTH, lambda f: _off(f) > 0),
        ("its words name it, retrying or off", BOTH,
         lambda f: f["status"]["words"] == "GPU %d could not start. Trying again." % _off(f)
         or f["status"]["words"] in ("GPU %d is off. Every image runs on GPU %d." % (_off(f), 3 - _off(f)),
                                     "GPU %d is off for this batch. GPU %d carries on." % (_off(f), 3 - _off(f)))),
        ("its one act is Try GPU N again", BOTH, lambda f: [a["text"] for a in f["status"]["actions"]] == ["Try GPU %d again" % _off(f)]),
        ("the Upscale dialog's time is said for the card that works", BOTH,
         lambda f: f["dialog_time"].split(".")[0].endswith(" on GPU %d" % (3 - _off(f)))),
        ("Try GPU N again asks the service to start it", BOTH,
         lambda f: f.get("card_back") is True or f.get("retry_request") == ["POST /api/engine/retry"]),
        ("the card starts again", LIVE, lambda f: f.get("card_back") is True),
    ],
    "reconnect": [
        ("every target found", BOTH, lambda f: all(f["targets"].values())),
        ("the host still holds the paused service", LIVE, lambda f: f.get("host_ready_while_paused") is True),
        ("the status row reads Reconnecting with its seconds and no Restart engine", BOTH,
         lambda f: (lambda st: st["middle"] == "engine" and not st.get("actions")
                    and re.fullmatch(r"Reconnecting to the engine… \d+ s", st["words"]) is not None)(f.get("status_live_rule") or f["status"])),
        ("the band waits for the engine", BOTH, lambda f: f["band"][0] == "Waiting for the engine"),
        ("the answers come back with no restart", LIVE, lambda f: f.get("back") is True and f.get("restart_attempts") == 0),
    ],
    "close_running": [
        ("every target found", BOTH, lambda f: all(f["targets"].values())),
        ("the prompt opens while the batch runs", BOTH,
         lambda f: f["running"] and f["prompt_open"] and f["prompt_title"].endswith("still upscaling")),
        ("its three answers in order, Finish in the background focused", BOTH,
         lambda f: f["prompt_actions"] == ["Keep open", "Stop and close", "Finish in the background"]
         and f["focused_answer"] == "Finish in the background"),
        ("its finish is the band's clock", BOTH,
         lambda f: bool(f["finish"]) and f["finish"] in f["prompt_message"] and f["finish"] in f["band_line2"]),
        ("Esc keeps the window and the batch", BOTH,
         lambda f: f["open_after_escape"] is False and f["window_after_escape"] and f["running_after_escape"]),
        ("the prompt goes when the batch ends, the window stays", LIVE,
         lambda f: f.get("prompt_again") is True and f.get("prompt_open_after_end") is False and f.get("window_still_open") is True),
    ],
    "update_check": [
        ("every target found", BOTH, lambda f: all(f["targets"].values())),
        ("one check, when asked, on the recording", BOTH,
         lambda f: f["state_before"] == "idle" and f["state"] == {"with-beta-2.json": "available", "as-of-2026-11-17.json": "current",
                                                                  "malformed.json": "failed"}[f["update_recording"]] and f["dialog_open"]),
        ("the dialog's title and words", BOTH,
         lambda f: f["dialog_title"] == ("Update available" if f["state"] == "available" else "Check for updates") and bool(f["dialog_message"])),
        ("Esc closes it", BOTH, lambda f: f["closed_by_escape"] is True),
    ],
    "small_card_batch": [
        ("every target found", BOTH, lambda f: all(f["targets"].values())),
        ("the service runs the card in its lighter profile, with its sentence (WP1)", BOTH,
         lambda f: len(f["profiles"]) == 1 and f["profiles"][0].get("changes_output") is True and f["profiles"][0].get("message") == CARD12),
        ("no low-memory warning before the run", BOTH,
         lambda f: f["tight"] is False and f["cost_before"].get("batchState", "") != "tightMemory"),
        ("the band's tooltip says the sentence before the run, and it is drawn on hover", BOTH,
         lambda f: f["notes_before"] == [CARD12] and f["cost_before"]["tip"].endswith(CARD12) and any(CARD12 in t for t in f["band_tip_shown"])),
        ("the band's tooltip says it while the batch runs", LIVE,
         lambda f: f.get("notes_running") == [CARD12] and (f.get("cost_running") or {}).get("tip", "").endswith(CARD12)),
        ("the batch finishes", LIVE, lambda f: f.get("done") is True),
    ],
}


def evaluate(scenario, found):
    """[{check, live, result}] for one FOUND: pass, fail, or error (a finding the run did not record)."""
    out = []
    for what, live, fn in CHECKS[scenario]:
        try:
            result = "pass" if fn(found) else "fail"
        except (KeyError, TypeError, IndexError, AttributeError, ValueError) as exc:
            result = "error: " + type(exc).__name__ + " " + str(exc)[:80]
        out.append({"check": what, "live": live, "result": result})
    return out


def drive(scenario, state, **env_extra):
    pytest.importorskip("PySide6")
    pytest.importorskip("PIL")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic",
               CU_FAKE_STAGE_SECONDS="1.5", CU_FAKE_GPUS="1", CU_LIVE_PREVIEW="off", PYTHONIOENCODING="utf-8")
    for name in [k for k in env if k.startswith(("CU_FAST", "CU_SPLIT", "CU_FAKE_FAULT", "CU_FAKE_GPU_", "CU_FAKE_VRAM"))]:
        env.pop(name)
    env.pop("V6_EARLY_FIXTURE", None)
    if os.environ.get("V6_EARLY_SCALE"):
        env["QT_SCALE_FACTOR"] = os.environ["V6_EARLY_SCALE"]
    if os.name == "nt":
        env["QT_QPA_FONTDIR"] = str(Path(os.environ["SystemRoot"]) / "Fonts")
    env.update(env_extra)
    result = subprocess.run([sys.executable, "-B", str(DRIVER), scenario, str(state)], cwd=ROOT, env=env,
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    out = result.stdout + result.stderr
    match = re.search(r"^FOUND (.*)$", result.stdout, re.M)
    assert match and result.returncode == 0, out[-4000:]
    found = json.loads(match.group(1))
    assert found["mode"].startswith("live"), found
    return found


def holds(scenario, found):
    failed = [c for c in evaluate(scenario, found) if c["result"] != "pass"]
    assert failed == [], (failed, found)


def test_launch_first_then_restored_keeps_the_services_start_figure(tmp_path):
    """WP5 item 1: a new state folder's first launch names no figure (none kept yet); the service's /health engine.start
    is kept once it answers; the next launch names that figure before the answer and restores the workspace."""
    state = tmp_path / "state"
    holds("launch_first", drive("launch_first", state, CU_FAKE_START_SECONDS="4"))
    holds("launch_restored", drive("launch_restored", state, CU_FAKE_START_SECONDS="4"))


def test_three_restarts_then_the_engine_stopped_and_restart_engine(tmp_path):
    """
    starts it."""
    holds("engine_restarts", drive("engine_restarts", tmp_path / "state"))


def test_one_card_failing_says_which_and_the_other_carries_on(tmp_path):
    """The card that could not start is named with its retries and Try GPU N again; every time is said for the
    card that works; Try GPU N again asks the service to start it."""
    holds("one_card_failing", drive("one_card_failing", tmp_path / "state", CU_FAKE_GPUS="2", CU_FAKE_FAULT="nostart",
                                    CU_START_BACKOFF_SECONDS="60"))


def test_a_pause_in_the_answers_reconnects_with_no_restart(tmp_path):
    """
    /health's 6 s timeout while the host still holds it."""
    holds("reconnect", drive("reconnect", tmp_path / "state"))


def test_the_close_prompt_while_a_batch_runs(tmp_path):
    """The prompt's three answers in order, Finish in the background focused, the band's clock in
    its message; Esc keeps the window and the batch; the prompt goes when the batch ends."""
    holds("close_running", drive("close_running", tmp_path / "state", CU_FAKE_STAGE_SECONDS="3"))


@pytest.mark.parametrize("recording", ["with-beta-2.json", "as-of-2026-11-17.json", "malformed.json"])
def test_check_for_updates_from_the_help_menu(tmp_path, recording):
    """BP 6: one check when the person asks, on a recorded GitHub answer (never the network in a test)."""
    holds("update_check", drive("update_check", tmp_path / "state", V6_EARLY_UPDATE=recording))


def test_a_small_card_batch_says_the_services_sentence(tmp_path):
    """WP5 item 2 live: one 12 GB card on a 64 GB PC: no low-memory warning before the run, the service's small-card
    sentence in the band's tooltip before and during the batch, and the batch finishes."""
    holds("small_card_batch", drive("small_card_batch", tmp_path / "state", CU_FAKE_GPUS="1", CU_FAKE_GPU_NAME="NVIDIA GeForce RTX 3060",
                                    CU_FAKE_GPU_MEM_GB="12", CU_FAKE_VRAM_FREE="11.2", ENHANCER_TEST_RAM_GB="61.56",
                                    CU_FAKE_STAGE_SECONDS="2"))


if __name__ == "__main__":
    # a dry run's evaluation: python tests/test_early_wp5_live.py <scenario> <found.json> (prints JSON)
    print(json.dumps(evaluate(sys.argv[1], json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))), indent=1))
