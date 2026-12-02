"""WP1's live walks: the service's new facts reach the real v6 window on the fake engine.

SERVICE-STARTING: each test runs tests/qa/early_wp1_drive.py in its own process, which starts the real host and the demo
(V6_EARLY_FIXTURE, no service) was run by WP1.

Machines are injected through the fake engine's switches (service/runner.py gpu_list; settings.machine_ram_gb):
V6_EARLY_SHOTS=<dir> saves the walks' pictures; V6_EARLY_SCALE sets the process scale (QT_SCALE_FACTOR)."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "tests" / "qa" / "early_wp1_drive.py"
sys.path.insert(0, str(ROOT))

pytest.importorskip("PySide6")
pytest.importorskip("PIL")

from service import ui_facts                     # noqa: E402
from service.settings import default_ram_cap_gb  # noqa: E402

FIVE = "NVIDIA GeForce RTX 5090"
MACHINES = {
    "128gb": {"ram": 127.37, "cards": [(FIVE, 31.84), (FIVE, 31.84)]},
    "64gb": {"ram": 61.56, "cards": [(FIVE, 31.84)]},
    "32gb": {"ram": 31.8, "cards": [("NVIDIA GeForce RTX 4070 Ti SUPER", 16.0)]},
    "12gbcard": {"ram": 61.56, "cards": [("NVIDIA GeForce RTX 3060", 12.0)]},
}
LIGHTER = "Uses a lighter setting to fit this computer's memory."


def machine_env(machine):
    m = MACHINES[machine]
    return {"ENHANCER_TEST_RAM_GB": str(m["ram"]), "CU_FAKE_GPUS": str(len(m["cards"])),
            "CU_FAKE_GPU_NAME": "|".join(n for n, _ in m["cards"]), "CU_FAKE_GPU_MEM_GB": str(m["cards"][0][1]),
            "CU_FAKE_VRAM_FREE": ",".join(str(t - 0.5) for _, t in m["cards"])}


def drive(scenario, tmp_path, **env_extra):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic",
               CU_FAKE_STAGE_SECONDS="1.5", CU_FAKE_GPUS="1", CU_LIVE_PREVIEW="off")
    for name in [k for k in env if k.startswith(("CU_FAST", "CU_SPLIT", "CU_FAKE_FAULT", "CU_FAKE_HALO"))]:
        env.pop(name)
    if os.name == "nt":
        env["QT_QPA_FONTDIR"] = str(Path(os.environ["SystemRoot"]) / "Fonts")
    if os.environ.get("V6_EARLY_SCALE"):
        env["QT_SCALE_FACTOR"] = os.environ["V6_EARLY_SCALE"]
    env.update(env_extra)
    result = subprocess.run([sys.executable, "-B", str(DRIVER), scenario, str(tmp_path / "state")], cwd=ROOT, env=env,
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    out = result.stdout + result.stderr
    match = re.search(r"^FOUND (.*)$", result.stdout, re.M)
    assert match and result.returncode == 0, out[-4000:]
    return json.loads(match.group(1))


def by_size(found):
    return {(im["w"], im["h"]): im["scales"] for im in found["images"]}


@pytest.mark.parametrize("machine", ["64gb", "32gb", "12gbcard", "128gb"])
def test_the_machines_facts_reach_the_window_and_the_services_records(machine, tmp_path):
    found = drive("contract", tmp_path, CU_LIVE_PREVIEW="", **machine_env(machine))      # live pictures on: pass_starts
    m = MACHINES[machine]
    cap = default_ram_cap_gb(m["ram"])
    h = found["health"]
    # the runner adds its plans_key (v6b:integrate-fix): 'off' with the demo service's fake engine
    assert {k: v for k, v in h["limits"].items() if k != "plans_key"} == ui_facts.limits(m["ram"], cap)
    assert h["limits"]["plans_key"] == "off"
    assert h["standard"] == ui_facts.standard_info() and h["arrangement"] == ui_facts.arrangement()
    assert h["output"] == ui_facts.output_info()
    # Turbo is offered, with its tested size figure
    assert (h["fast_max_mp"], h["turbo_max_mp"], h["auto_balanced_max_gb"]) == (9.4, 9.8, 24)
    assert [p["gpu_name"] for p in h["profiles"]] == [n for n, _ in m["cards"]]
    for p in h["profiles"]:
        assert p["message"] == ui_facts.profile_facts(p)["message"]
        assert (p["message"] is not None) == bool(p["changes_output"])
    sc = by_size(found)
    for (w, hh), scales in sc.items():
        for s, x in scales.items():
            assert x["ram_limited"] in (True, False) and isinstance(x["warnings"], list), (w, hh, s)
            if not x["ok"]:
                assert x["warnings"] == [] and x["ram_limited"] is False and x["reason"], (w, hh, s)
    est = found["estimate"]
    if machine == "32gb":
        # re-based (tests/integrate_premises.py): the merged planner refuses 2x of the large pictures in its own words
        # and plans the small ones, each with the service's small-PC warning (memory use not measured there)
        assert sc[(4600, 2875)]["2"]["ok"] is False and sc[(2048, 2048)]["2"]["ok"] is False
        assert sc[(1200, 800)]["2"]["ok"] is True and sc[(640, 480)]["2"]["ok"] is True
        for scales in sc.values():
            for s, x in scales.items():
                assert any(w["code"] == "small_pc" for w in x["warnings"]) == x["ok"], (s, x)
        assert est["standard"]["measured"] is False
    if machine == "64gb":
        assert sc[(4600, 2875)]["2"]["ram_limited"] is True
        assert sc[(4600, 2875)]["2"]["warnings"] == [{"code": "ram_limited", "gpus": [], "measured": False, "message": LIGHTER}]
        assert sc[(4600, 2875)]["2"]["notes"] == [LIGHTER]
        assert est["standard"]["measured"] is True
    if machine == "12gbcard":
        msg = h["profiles"][0]["message"]
        assert msg.startswith("GPU 1 has 12 GB of graphics memory")
        for scales in sc.values():
            for s, x in scales.items():
                assert ({"code": "small_card", "gpus": [0], "measured": False, "message": msg} in x["warnings"]) == x["ok"]
        assert est["standard"]["measured"] is False
        assert any(w["code"] == "small_card" for w in est["standard"]["warnings"])
    if machine == "128gb":
        assert all(x["warnings"] == [] for scales in sc.values() for x in scales.values())
        assert est["standard"]["measured"] is True
    assert found["job_items"] == [{"engine": {"id": "classic", "label": "Classic engine"}, "ram_limited": False, "stages": 1}]
    assert found["job_state"] == "done"
    assert found["live_pass_starts"] == [[0.0]], found["live_pass_starts"]          # one pass: it starts at 0
    assert found["first_start_service"]["first_start"] is False
    assert found["first_start_record"] and found["first_start_record"]["from"] in ("ready", "earlier_records")


def test_halo_is_listed_off_accepted_and_echoed_as_v6_ships_it(tmp_path):
    found = drive("halo", tmp_path, **machine_env("64gb"))
    assert found["controls_halo"] == {"key": "halo_reduction", "label": "Halo Reduction (beta)", "default": False,
                                      "caveat_from_factor": 4}
    assert found["before"]["advertised"] is True and found["switch_found"] is True
    assert found["before"]["switchOn"] is False                                 # off by default on a new image
    assert found["after_click"]["switchOn"] is True and found["requests"] == [True]
    assert found["jobs"] == 1
    assert found["record"] == {"state": "done", "effective_halo": True, "job_settings_halo": True}
    assert found["sidecar_halo"] is True


def test_halo_is_never_listed_without_it_and_nothing_carries_it(tmp_path):
    # a service without the option (CU_FAKE_HALO=0: the fake engine answers as one)
    found = drive("halo", tmp_path, CU_FAKE_HALO="0", **machine_env("64gb"))
    assert found["controls_halo"] is None and found["before"]["advertised"] is False
    assert found["before"]["sentence"] == "This engine can't reduce halos yet."
    assert found["requests"] == [False]
    assert found["jobs"] == 1 and found["record"]["effective_halo"] == "absent"
