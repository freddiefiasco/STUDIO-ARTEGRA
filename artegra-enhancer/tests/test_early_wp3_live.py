"""
fake engine, offscreen, on the 64 GB PC with one RTX 5090 and on the 64 GB PC with a 12 GB RTX 3060 (the service's fake
cards; nothing runs on a graphics card). SERVICE-STARTING: the packages never run this file.

Each test runs one scenario of tests/qa/early_wp3_drive.py in its own process and checks what it found: the job store's
records (the proof), the window's words, and every request the window sent against the service's own handlers
(tests/test_early_wp3_session.py check_request: the handlers' body keys read from the service's source, settings through
engine/controls.py resolve, Halo Reduction (beta) only while listed).

    V6_EARLY_SHOTS=<dir>   the walks also save their pictures and zone reports there (1920 x 1080 and 1280 x 800)
    V6_EARLY_SCALE=1.25    the process scale (QT_SCALE_FACTOR)

The dry run, no service, a recorded fixture per scenario, one process each at 1920 x 1080:

    python -B tests/test_early_wp3_live.py --dry-run OUT [--budget SECONDS]

the live service marked so, every target the walk clicks and whether it was found, the unmet waits and the live-only
steps. Each finished walk keeps its entry in its work folder, so a second call resumes where the first stopped; with
--budget a call starts no walk after that many seconds and exits 3 while walks are left.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "tests" / "qa" / "early_wp3_drive.py"
for p in (str(ROOT / "tools"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)


def session_checks():
    """tests/test_early_wp3_session.py, loaded by its path (the tests folder is never put on sys.path: its service/
    package would shadow the app's)."""
    import importlib.util
    if "wp3_session_checks" not in sys.modules:
        spec = importlib.util.spec_from_file_location("wp3_session_checks", ROOT / "tests" / "test_early_wp3_session.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["wp3_session_checks"] = mod
        spec.loader.exec_module(mod)
    return sys.modules["wp3_session_checks"]

# the consumer machines of the lane, as the fake service is told them
MACHINE_ENV = {
    "64gb": {"ENHANCER_TEST_RAM_GB": "61.56", "CU_FAKE_GPUS": "1", "CU_FAKE_GPU_NAME": "NVIDIA GeForce RTX 5090",
             "CU_FAKE_GPU_MEM_GB": "31.84", "CU_FAKE_VRAM_FREE": "30.6"},
    "12gbcard": {"ENHANCER_TEST_RAM_GB": "61.56", "CU_FAKE_GPUS": "1", "CU_FAKE_GPU_NAME": "NVIDIA GeForce RTX 3060",
                 "CU_FAKE_GPU_MEM_GB": "12", "CU_FAKE_VRAM_FREE": "11.5"},
}
MACHINES = list(MACHINE_ENV)


def drive(scenario, state, machine, fixture=None, timeout=600, **env_extra):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic",
               CU_FAKE_STAGE_SECONDS="2", CU_LIVE_PREVIEW="off")
    for name in [k for k in env if k.startswith(("CU_FAST", "CU_SPLIT", "CU_FAKE_FAULT", "CU_FAKE_HALO"))]:
        env.pop(name)
    if os.name == "nt":
        env["QT_QPA_FONTDIR"] = str(Path(os.environ["SystemRoot"]) / "Fonts")
    if os.environ.get("V6_EARLY_SCALE"):
        env["QT_SCALE_FACTOR"] = os.environ["V6_EARLY_SCALE"]
    env.update(MACHINE_ENV[machine])
    env.update(env_extra)
    cmd = [sys.executable, "-B", str(DRIVER), scenario, str(state)] + (["--fixture", str(fixture)] if fixture else [])
    result = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    match = re.search(r"^FOUND (.*)$", result.stdout, re.M)
    out = result.stdout + result.stderr
    return (json.loads(match.group(1)) if match else None), result.returncode, out


# ------------------------------------------------------------------ the checks: (label, check, needs the live service)
# the walks whose window need send nothing: the second launch of the restored workspace only reads (its proof that the
# restart started nothing is its own check); every other walk must have sent requests, so an empty record is a failure
SENDS_NOTHING = {"restored"}


def requests_ok(f):
    check_request = session_checks().check_request
    listed = bool(f.get("listed")) if f.get("scenario") == "halo" else False
    for req in f.get("sent") or []:
        check_request(req, listed)
    return bool(f.get("sent")) or f.get("scenario") in SENDS_NOTHING


def held_ok(view):
    held = (view or {}).get("held") or []
    ok = bool(held)
    for h in held:
        m = re.fullmatch(r"Paused after pass (\d+) of (\d+)", h.get("message") or "")
        ok = ok and bool(m) and int(m.group(1)) < int(m.group(2))
    rows = {r["id"]: r for r in (view or {}).get("rows") or []}
    for h in held:
        r = rows.get(h["id"]) or {}
        m = re.fullmatch(r"Paused after pass (\d+) of (\d+)", h["message"])
        ok = ok and r.get("statusWord") == "Paused" and r.get("measure") == f"after part {m.group(1)} of {m.group(2)}"
    return ok


def ran_as_planned(f):
    planned = f.get("planned") or []
    ran = f.get("ran") or []
    return (len(ran) == len(planned) == 3 and all(r.get("mode") == p["mode"] and r.get("scale") == p["scale"] and
                                                  Path(r.get("output") or "").name == p["name"] for p, r in zip(planned, ran)))


def beside_ok(f):
    b = f.get("beside") or {}
    ran = b.get("ran") or []
    if len(ran) != 4:
        return False
    for r in ran:
        folder = Path(r["path"]).parent / "Enhanced"
        want = folder / "Drafts" if r.get("mode") == "fast" else folder
        if Path(r.get("output") or "").parent != want:
            return False
    return True


def last(f, key):
    v = f.get(key) or []
    return v[-1] if v else {}


def halo_jobs_ok(f):
    """Listed: the image with it on is a job of its own that carries halo_reduction, the other a job without it.
    Unlisted: no job carries it (the two images are one settings group)."""
    on, off = list(f["store"])[:2]
    jobs = f["posted_jobs"]
    if not jobs:
        return False
    for j in jobs:
        carries = bool(j["settings"].get("halo_reduction"))
        if carries is not (f["listed"] and j["media_ids"] == [on]):
            return False
    return sorted(m for j in jobs for m in j["media_ids"]) == sorted([on, off])


CHECKS = {
    "scope": [
        ("the job store holds each image's own settings (G4)", lambda f: f["store_equals_plan"] is True, True),
        ("changing three queued changes those three only", lambda f: f["changed_ids"] == f["three"], True),
        ("Apply to all ready is one Undo step", lambda f: f["apply_made_one_undo"] is True, False),
        ("Apply takes the viewed image's settings", lambda f: f["apply_took_the_viewed_settings"] is True, False),
        ("Undo puts back exactly what Apply changed", lambda f: f["undo_restored"] is True, False),
        ("Apply leaves queued images as the store holds them", lambda f: f["queued_untouched_by_apply"] is True, True),
    ],
    "groups": [
        ("the dialog's planned modes and scales", lambda f: [(p["mode"], p["scale"]) for p in f["planned"]] == [("standard", 2), ("standard", 4), ("fast", 2)], False),
        ("one job per settings group is posted", lambda f: len(f["posted_jobs"]) == 3 and sorted(len(j["media_ids"]) for j in f["posted_jobs"]) == [1, 1, 1], False),
        ("each image ran with its own settings, named as the dialog said", ran_as_planned, True),
        ("three jobs in the store", lambda f: len({r.get("job") for r in f["ran"]}) == 3, True),
        ("the Bolt draft is in Drafts", lambda f: f["drafts_on"] is False or Path(f["ran"][2].get("output") or "").parent == Path(f["output_folder"]) / "Drafts", True),
        ("two folders: the dialog opens on saving beside each", lambda f: f["beside"]["opens_beside"] is True and f["beside"]["folders"] == 2, True),
        ("one job per group and folder", lambda f: len(f["beside"]["posted_jobs"]) == 3, True),
        ("each result in its own folder's Enhanced, the draft in Enhanced\\Drafts", beside_ok, True),
    ],
    "pause": [
        ("paused, with the held images in the service's words", lambda f: f["while_paused"]["paused"] is True and held_ok(f["while_paused"]), True),
        ("the band says Paused", lambda f: (f["while_paused"]["band"] or {}).get("batchState") == "paused", True),
        ("nothing starts while paused", lambda f: not any(s in ("preparing", "running", "finishing") for s in f["states_2s_later"].values()), True),
        ("Resume carries every image to the end", lambda f: all(s == "done" for s in f["after_resume"].values()), True),
    ],
    "pause_restart": [
        ("paused before the restart", lambda f: f["before_restart"]["paused"] is True and held_ok(f["before_restart"]), True),
        ("still paused after the restart, the same images held at the same part",
         lambda f: f["after_restart"]["paused"] is True and held_ok(f["after_restart"]) and
         [(h["id"], h["message"]) for h in f["after_restart"]["held"]] == [(h["id"], h["message"]) for h in f["before_restart"]["held"]], True),
        ("Resume carries every image to the end", lambda f: all(s == "done" for s in f["after_resume"].values()), True),
    ],
    "stop": [
        ("Stop this image stops it", lambda f: f["after_stop_image"][f["stopped_image"]] in ("stopped", "cancelled"), True),
        ("the batch carries on", lambda f: f["others_carry_on"] is True, True),
        ("the batch menu holds Stop batch", lambda f: any("Stop" in t for t in f["batch_menu"]), True),
        ("Stop batch leaves nothing queued or running", lambda f: all(s in ("stopped", "cancelled", "done") for s in f["after_stop_batch"].values()), True),
    ],
    "recover": [
        # Less memory only for a card not already on the lighter profile, one card only for an
        # image that ran on two; the 4x image's smaller upscale always
        ("out of memory offers the first recovery that changes something",
         lambda f: f["steps"][0]["status"]["actions"][0]["text"] == ("Try again at 2× (smaller result)" if f["card_profile"] == "balanced"
                                                                      else "Try again using less memory"), True),
        ("the row's menu: the recoveries that change something",
         lambda f: (lambda want: f["steps"][0]["row_menu"][:len(want)] == want)(
             ["Try again at 2× (smaller result)"] if f["card_profile"] == "balanced"
             else ["Try again using less memory", "Try again at 2× (smaller result)"])
         and "Try again on one card" not in f["steps"][0]["row_menu"], True),
        ("the failure's sentence is the service's", lambda f: f["steps"][0]["status"]["words"] == ((f["steps"][0]["error"] or {}).get("text") or ""), True),
        ("less memory: Save GPU memory asked (again while the card releases), then a requeue at the front",
         lambda f: any(r["path"] == "/api/settings" and r["body"] == {"memory_profile": "balanced"} for r in f["steps"][0]["requests"])
         and any(r["path"].endswith("/requeue") and r["body"].get("front") is True and "settings" in r["body"] for r in f["steps"][0]["requests"]), False),
        ("one card: split off, then a requeue",
         lambda f: any(r["path"] == "/api/settings" and r["body"] == {"split": False} for r in f["steps"][1]["requests"])
         and any(r["path"].endswith("/requeue") for r in f["steps"][1]["requests"]), False),
        ("2x: a requeue at scale 2", lambda f: any(r["path"].endswith("/requeue") and (r["body"].get("settings") or {}).get("scale") == 2 for r in f["steps"][2]["requests"]), False),
        ("Save GPU memory is on in the service", lambda f: f["profile_after"] == "balanced", True),
        ("the image finished at 2x", lambda f: (f["done_store"] or {}).get("state") == "done" and (f["done_store"] or {}).get("scale") == 2, True),
        ("Queue again: as before, at the back", lambda f: any(r["path"].endswith("/requeue") and r["body"] == {"as_before": True, "front": False} for r in f["queue_again_requests"]), False),
        ("a stopped image offers Queue again", lambda f: "Queue again" in (f.get("row_menu_stopped") or []), True),
        ("Queue again made one more version", lambda f: f["versions_after_queue_again"] == f["versions"] + 1, True),
        ("the version keeps its plan (and its engine when the service says it)",
         lambda f: (last(f, "last_versions").get("plan") or {}).get("factor") == 2 and
         (last(f, "last_versions").get("engine") is None or bool(last(f, "last_versions")["engine"].get("id"))), True),
    ],
    "halo": [
        ("listed as v6 ships it, unlisted only where the service answers without it (CU_FAKE_HALO=0)",
         lambda f: f["listed"] is (os.environ.get("WP3_HALO_EXPECTED") == "1"), False),
        ("the setting is on for the first image only", lambda f: f["stored"] == [True, False], False),
        ("the request carries it only when listed, for that image only",
         lambda f: bool(f["requests_of"][0].get("halo_reduction")) is f["listed"] and "halo_reduction" not in f["requests_of"][1], False),
        ("the posted jobs carry it only when listed, in a job of its own", halo_jobs_ok, False),
        ("the job store echoes it, and only for that image",
         lambda f: [v.get("halo") for v in f["store"].values()] == ([True, None] if f["listed"] else [None, None]), True),
        ("the version and its record keep the echo",
         lambda f: list(f["record_halo"].values()) == ([True, False] if f["listed"] else [False, False]), True),
    ],
    "reconnect": [
        ("the workspace stays and says the engine stopped", lambda f: f["lost"]["workspace"] is True and f["lost"]["status"].startswith("The engine stopped"), True),
        ("the band waits for the engine", lambda f: (f["lost"]["band"] or {}).get("line1") == "Waiting for the engine", True),
        ("reconnected", lambda f: f["reconnected"]["lost"] is False, True),
        ("every image carries on to the end", lambda f: all(s == "done" for s in f["after"].values()), True),
    ],
    "restore_setup": [
        ("each image holds the settings set on it (4x; Light; Bolt)",
         lambda f: [(i["scale"], i["look"], i["mode"]) for i in f["set"]] == [(4, "Default", "standard"), (2, "Light", "standard"), (2, "Default", "fast")], False),
        ("the three images are the walk's own", lambda f: [i["name"] for i in f["set"]] == ["w-four.png", "w-light.png", "w-bolt.png"], True),
    ],
    "restored": [
        ("the workspace is back, said once", lambda f: f["restored_count"] == 3 and f["toast"] == "Restored 3 images from the last session.", True),
        ("each image keeps its own settings",
         lambda f: sorted((i["name"], i["scale"], i["look"], i["mode"]) for i in f["images"]) ==
         sorted([("w-bolt.png", 2, "Default", "fast"), ("w-four.png", 4, "Default", "standard"), ("w-light.png", 2, "Light", "standard")]), True),
        ("the restart started nothing", lambda f: f["jobs"] == 0 and all(i["run"] is None for i in f["images"]), True),
    ],
    "hold": [
        ("Bolt reads checking", lambda f: f["checking"] is True, False),
        ("Bolt can't be chosen meanwhile", lambda f: f["redux_image_mode_during_checking"] == "standard", False),
        ("no job resolves to Bolt while checking; the Redux image starts",
         lambda f: not any(j["settings"].get("mode") == "fast" for j in f["while_checking"]["posted"]) and len(f["while_checking"]["posted"]) == 1, False),
        ("the Bolt images wait in the window", lambda f: sorted(v for v in f["while_checking"]["rows"].values() if v) == ["Waiting for Bolt's files"] * 2, False),
        ("the job store holds no Bolt image meanwhile", lambda f: not any((v or {}).get("mode") == "fast" for v in f["while_checking"]["store"].values()), True),
        ("released once the files are checked: one Bolt job", lambda f: sum(1 for j in f["after_release"]["posted"] if j["settings"].get("mode") == "fast") == 1, False),
        ("every image done after the release", lambda f: all((v or {}).get("state") == "done" for v in f["after_release"]["store"].values()), True),
    ],
}
COMMON = [("every request is one the service takes", requests_ok, False),
          ("the walk ran to its end", lambda f: "failed" not in f, False),
          ("every target the walk clicks was found", lambda f: all(f.get("targets", {}).values()), False)]


def evaluate(scenario, f):
    out = []
    for label, fn, live in CHECKS[scenario] + COMMON:
        try:
            ok = bool(fn(f))
            err = ""
        except Exception as exc:                   # a finding the recording cannot give (needs the live service)
            ok, err = False, f"{type(exc).__name__}: {exc}"[:300]
        out.append({"check": label, "ok": ok, "needs_live": live, "error": err})
    return out


def assert_checks(scenario, f, out):
    assert f is not None, out[-4000:]
    bad = [r for r in evaluate(scenario, f) if not r["ok"]]
    assert not bad, (bad, {k: v for k, v in f.items() if k != "sent"})


pytest.importorskip("PySide6")
pytest.importorskip("PIL")


@pytest.mark.parametrize("machine", MACHINES)
@pytest.mark.parametrize("scenario", ["scope", "groups", "pause", "pause_restart", "stop", "reconnect", "hold"])
def test_session_flow_on_the_fake_engine(tmp_path, scenario, machine):
    f, code, out = drive(scenario, tmp_path / "state", machine, CU_FAKE_STAGE_SECONDS="3" if scenario.startswith("pause") else "2")
    assert code == 0, out[-4000:]
    assert_checks(scenario, f, out)


@pytest.mark.parametrize("machine", MACHINES)
def test_recoveries_and_queue_again_on_the_fake_engine(tmp_path, machine):
    f, code, out = drive("recover", tmp_path / "state", machine, CU_FAKE_FAULT="oom,oom@0,oom@1",
                         CU_FAKE_FAULT_DIR=str(tmp_path / "faults"))
    assert code == 0, out[-4000:]
    assert_checks("recover", f, out)


@pytest.mark.parametrize("machine", MACHINES)
@pytest.mark.parametrize("listed", [False, True])
def test_halo_reaches_the_request_only_when_listed_and_its_echo_lands_in_the_version(tmp_path, machine, listed, monkeypatch):
    monkeypatch.setenv("WP3_HALO_EXPECTED", "1" if listed else "0")
    # CU_FAKE_HALO=0 makes the fake engine answer as a service without the option, so the window's unlisted state is walked
    extra = {} if listed else {"CU_FAKE_HALO": "0"}
    f, code, out = drive("halo", tmp_path / "state", machine, **extra)
    assert code == 0, out[-4000:]
    assert_checks("halo", f, out)


@pytest.mark.parametrize("machine", MACHINES)
def test_the_restored_workspace_after_a_restart(tmp_path, machine):
    state = tmp_path / "state"
    f, code, out = drive("restore_setup", state, machine)
    assert code == 0, out[-4000:]
    assert_checks("restore_setup", f, out)
    f, code, out = drive("restored", state, machine)
    assert code == 0, out[-4000:]
    assert_checks("restored", f, out)


# ------------------------------------------------------------------ the dry run (no service)
DRY_SIZES = [(1500, 1000), (1200, 1500), (1600, 1000)]       # sizes whose 4x plans fit a 64 GB PC in two parts


def dry_fixture(scenario, machine, listed=False):
    import early_wp3_screens as E
    import v6_screens as V
    rows = [(i, V.IMAGES[i][0], *DRY_SIZES[i % 3]) for i in range(12)]
    f = E.machine_base(machine, rows)
    f["scene"] = {"checked": [], "viewed": V.mid(0)}
    if listed:
        f["controls"] = {"halo_reduction": {"key": "halo_reduction", "label": "Halo Reduction (beta)", "default": False, "caveat_from_factor": 4}}
    else:
        f.pop("controls", None)
    return f


def dry_run(out: Path, machines=("64gb", "12gbcard"), budget_s=None):
    """Every walk once per machine on a recorded fixture of that machine. `out` is a scratch folder (each run's fixture
    work folder holds entry.json is not run again; with budget_s no walk starts after that many seconds, and the call
    returns the number of walks left (the report is written only when none is left)."""
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    left = 0
    runs = [(m, s, listed) for m in machines for s, listed in
            [("scope", False), ("groups", False), ("pause", False), ("pause_restart", False), ("stop", False), ("recover", False),
             ("halo", False), ("halo", True), ("reconnect", False), ("restore_setup", False), ("restored", False), ("hold", False)]]
    report = []
    for machine, scenario, listed in runs:
        work = out / f"work-{machine}-{scenario}{'-listed' if listed else ''}"
        work.mkdir(parents=True, exist_ok=True)
        kept = work / "entry.json"
        if kept.exists():
            report.append(json.loads(kept.read_text(encoding="utf-8")))
            continue
        if budget_s is not None and time.monotonic() - started > budget_s:
            left += 1
            continue
        fx = work / "fixture.json"
        fx.write_text(json.dumps(dry_fixture(scenario, machine, listed)), encoding="utf-8")
        os.environ["WP3_HALO_EXPECTED"] = "1" if listed else "0"
        f, code, text = drive(scenario, work / "state", machine, fixture=fx, timeout=300)
        entry = {"scenario": scenario + (" (listed)" if listed else ""), "machine": machine, "exit": code,
                 "ran_to_end": bool(f) and "failed" not in f, "failed": (f or {}).get("failed"),
                 "targets": (f or {}).get("targets"), "unmet_waits": (f or {}).get("unmet"), "needs_live": (f or {}).get("needs_live"),
                 "requests": len((f or {}).get("sent") or []),
                 "checks": evaluate(scenario, f) if f and scenario in CHECKS else [],
                 "tail": "" if f else text[-1500:]}
        kept.write_text(json.dumps(entry, ensure_ascii=False), encoding="utf-8")
        report.append(entry)
        print(f"{machine} {entry['scenario']}: exit {code}, checks {sum(c['ok'] for c in entry['checks'])}/{len(entry['checks'])}", flush=True)
    if left:
        return report, None, left
    (out / "dry-runs.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    lines = ["# WP3 live walks: fixture dry runs", "",
             "Each walk of tests/qa/early_wp3_drive.py run once per machine (" + ", ".join(machines) + ") on a recorded fixture of",
             "that machine (no service, no engine; host.app --state-fixture) at 1920 x 1080. A check marked live needs the live",
             "service (the job store, a run, a restart), so a recorded answer may fail it; every other check must pass here.", ""]
    for e in report:
        lines.append(f"## {e['scenario']} on {e['machine']}")
        lines.append("")
        lines.append(f"- exit {e['exit']}; ran to its end: {e['ran_to_end']}" + (f"; failed: {e['failed']}" if e["failed"] else ""))
        lines.append(f"- targets clicked: " + (", ".join(f"{k} {'found' if v else 'NOT FOUND'}" for k, v in (e["targets"] or {}).items()) or "none"))
        lines.append(f"- waits only a live service ends: {len(e['unmet_waits'] or [])}" + (": " + "; ".join(e["unmet_waits"]) if e["unmet_waits"] else ""))
        if e["needs_live"]:
            lines.append("- steps that need the live engine: " + "; ".join(e["needs_live"]))
        lines.append(f"- requests the window sent: {e['requests']}")
        for c in e["checks"]:
            mark = "pass" if c["ok"] else ("fails on the recording (needs live)" if c["needs_live"] else "FAIL")
            lines.append(f"  - {c['check']}: {mark}" + (f" ({c['error']})" if c["error"] and not c["ok"] else ""))
        if e["tail"]:
            lines += ["", "```", e["tail"], "```"]
        lines.append("")
    (out / "dry-runs.md").write_text("\n".join(lines), encoding="utf-8")
    bad = [(e["machine"], e["scenario"], c["check"]) for e in report for c in e["checks"] if not c["ok"] and not c["needs_live"]]
    return report, bad, 0


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--dry-run":
        _budget = float(sys.argv[sys.argv.index("--budget") + 1]) if "--budget" in sys.argv else None
        _report, _bad, _left = dry_run(Path(sys.argv[2]), budget_s=_budget)
        if _left:
            print(f"{_left} walks left; run the same command again to resume")
            raise SystemExit(3)
        print("checks that must pass on a recording and did not:", _bad or "none")
        raise SystemExit(1 if _bad else 0)
    raise SystemExit("usage: python -B tests/test_early_wp3_live.py --dry-run OUT [--budget SECONDS]")
