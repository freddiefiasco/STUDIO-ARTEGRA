"""

packages are merged (WP1 sends the contract's fields; WP3 copies the job item's plan onto the version). Each test runs
one scenario of tests/qa/early_wp2_drive.py in its own process, as tests/test_host_states.py does; nothing uses a
graphics card. With V6_EARLY_SHOTS=<dir> the walks save their pictures; V6_EARLY_SCALE sets the process scale.

- The mode rows, limits and times on the 64 GB PC, the 32 GB PC and the 64 GB PC with a 12 GB card (plan 3.4), and on
- Bolt's refusal for this computer's memory (plan 1.3 B): a refusal, said with no size figure and the service's sentence.
- A plan the service lightens for memory (plan 1.3 A): said before the run, and in the record after it.
- A small card: the service's message in the mode rows' tooltips.
- A 32 GB PC: every scale refused in the planner's own words (plan 1.3 C).

Each walk's assertions are named checks (CHECKS), so a dry run's findings can be read against them too:
    python tests/test_early_wp2_live.py --check <scenario> <found.json>
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "tests" / "qa" / "early_wp2_drive.py"
X = "×"

# the plan's machines (3.4), injected into the fake engine (service/runner.py gpu_list, service/settings.py), as WP6's
MACHINES = {
    "128gb": {"ENHANCER_TEST_RAM_GB": "127.37", "CU_FAKE_GPUS": "2", "CU_FAKE_GPU_NAME": "NVIDIA GeForce RTX 5090",
           "CU_FAKE_GPU_MEM_GB": "32", "CU_FAKE_VRAM_FREE": "30.8,31.1"},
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


# ---------------------------------------------------------------------------------------------- the words, from the figures
def duration_words(minutes):
    """logic.js durationWords, the same rule."""
    if minutes is None or not minutes >= 0:
        return ""
    s = round(minutes * 60)
    if s < 60:
        return "about %d s" % max(10, round(s / 10) * 10)
    m = round(minutes)
    if m < 60:
        return "about %d min" % m
    h, r = m // 60, m - (m // 60) * 60
    if h >= 3:
        r = round(r / 5) * 5
    if r == 60:
        h, r = h + 1, 0
    return "about %d h" % h + (" %d min" % r if r > 0 else "")


def scale_range(lo, hi):
    if not lo or not hi:
        return ""
    return f"{lo}{X} only" if lo == hi else f"{lo}{X} to {hi}{X}"


def expected_job_lines(health):
    """The job lines L.jobLine builds from the service's /health (plan 2.2), or the purpose alone without the figures."""
    e = (health or {}).get("engine") or {}
    std, fast = e.get("standard") or {}, e.get("fast") or {}
    scales = [s for s in std.get("scales") or [] if s]
    lo = min(scales) if scales else 0
    redux = "Finals." + (f" Every Look, {scale_range(lo, std.get('max_factor'))}." if std.get("looks") and lo else "")
    looks = fast.get("looks") or []
    parts = ([" and ".join(looks)] if len(looks) == 2 else ([", ".join(looks[:-1]) + " and " + looks[-1]] if len(looks) > 2 else looks))
    rng = scale_range(lo, fast.get("max_factor"))
    bolt = "Drafts." + (" " + ", ".join(parts + ([rng] if rng else [])) + "." if parts or rng else "")
    return redux, bolt


def refusal_reasons(found):
    return [((i.get("scales") or {}).get("2") or {}).get("finish", {}).get("fast_refusal") for i in found["service"]["inputs"]]


def c(name, ok):
    return (name, bool(ok))


def check_mode_rows(found):
    p, h = found["panel"], found["service"]["health"]
    redux, bolt = expected_job_lines(h)
    rows = p["rows"]
    out = [c("health has engine.standard (WP1)", (h.get("engine") or {}).get("standard")),
           c("health has fast.max_mp (WP1)", "max_mp" in ((h.get("engine") or {}).get("fast") or {})),
           c("health has limits (WP1)", h.get("limits")),
           c("Redux job line from the service's figures", rows["standard"]["jobLine"] == redux),
           c("Bolt job line from the service's figures", not rows["fast"]["visible"] or rows["fast"]["jobLine"] == bolt),
           c("scale line on at most two lines", p["scale_line_lines"] <= 2),
           c("the window's rules carry the service's max_mp",
             p["rules"]["fast"]["maxMp"] == round(float(((h.get("engine") or {}).get("fast") or {}).get("max_mp") or 0), 1)),
           c("the window's rules carry the service's output cap",
             p["rules"]["standard"]["maxOutputMp"] == float((h.get("limits") or {}).get("max_output_mp") or 0))]
    est = (p.get("estimate") or {}).get("modes") or {}
    svc = (found["service"].get("estimate") or {}).get("modes") or {}
    if est.get("standard", {}).get("counted"):
        out.append(c("Redux row's time is the window's estimate", rows["standard"]["time"] == duration_words(est["standard"]["minutes"])))
    if svc.get("standard") and not svc["standard"].get("refused"):
        out.append(c("the window's Redux minutes are the service's", abs((est.get("standard", {}).get("minutes") or 0) - (svc["standard"]["minutes"] or 0)) < 0.05))
    reasons = [r["reason"] for r in refusal_reasons(found) if r]
    if rows["fast"]["visible"] and rows["fast"]["error"]:
        if reasons and all(r == "size" for r in reasons):
            out.append(c("Bolt's stay line names the service's size figure", f"over {p['rules']['fast']['maxMp']:g} MP" in rows["fast"]["line"]))
        else:
            out.append(c("Bolt's stay line names no size figure for a memory refusal", "MP" not in rows["fast"]["line"]))
    return out


def check_bolt_memory(found):
    p = found["panel"]
    rf = {r["id"]: r for r in found["refusals"]}
    mem = [r for r in found["refusals"] if (r.get("fast_refusal") or {}).get("reason") == "memory"]
    out = [c("the service refuses the 2048 x 1280 picture for memory", mem and mem[0]["w"] == 2048),
           c("Bolt's row says a limit bites", p["rows"]["fast"]["error"]),
           c("Bolt's stay line names no size figure", "MP" not in p["rows"]["fast"]["line"]),
           c("Bolt's stay line is the no-figure form", re.fullmatch(r"\d+ of \d+ too large for Bolt stays? in Redux\.", p["rows"]["fast"]["line"] or "")),
           c("Bolt's tooltip carries the service's sentence", mem and mem[0]["fast_refusal"]["message"] in (p["rows"]["fast"]["tip"] or "")),
           c("the hovered row's tooltip is up with it (Main.tipReport, cut at 160)", found.get("hovered") and mem and any(
               mem[0]["fast_refusal"]["message"][:60] in t.get("tip", "") for t in found.get("tip_report") or []))]
    for t in p["table"]:
        r = rf.get(t["id"]) or {}
        # every image Bolt refuses for memory runs in Redux with its row's word, whatever route chose Bolt (the fix
        # role, this check ran only when the row already said 'limit', so a Ready row passed)
        if (r.get("fast_refusal") or {}).get("reason") == "memory":
            out.append(c("the memory image's row is a limit row", t["status"] == "limit"))
            out.append(c("the memory image's cell names no size figure", t["statusWord"] == "Runs in Redux"))
            out.append(c("the memory image's sentence is 5.0.1's", t["statusSentence"] == "Too large for Bolt on this computer: runs in Redux."))
    return out


def check_ram_limited(found):
    b = found["before"]
    plan = b["plan"]
    out = [c("the service says the plan is lightened (WP1's ram_limited)", plan.get("ram_limited") is True),
           c("the scale line says the service's note first", plan.get("notes") and b["scale_line"].startswith(plan["notes"][0]))]
    if "after" in found:
        a = found["after"]
        out += [c("the job item's plan keeps ram_limited", any((it.get("plan") or {}).get("ram_limited") for it in a["job_items"])),
                c("the version carries the plan (WP3)", (a.get("version_plan") or {}).get("ram_limited") is True),
                c("the record says the lighter setting", {"label": "Lighter setting", "value": "To fit this computer's memory"} in (a.get("record_rows") or []))]
    return out


def check_small_card(found):
    p, h = found["panel"], found["service"]["health"]
    profs = ((h.get("engine") or {}).get("memory") or {}).get("profiles") or []
    msgs = [x.get("message") for x in profs if x.get("changes_output") and x.get("message")]
    out = [c("the service gives the card's message (WP1)", msgs),
           c("Redux's tooltip carries it", msgs and msgs[0] in (p["rows"]["standard"]["tip"] or "")),
           c("Bolt's tooltip carries it", not p["rows"]["fast"]["visible"] or (msgs and msgs[0] in (p["rows"]["fast"]["tip"] or ""))),
           c("Redux's row keeps its time", p["rows"]["standard"]["time"] not in ("", None)),
           c("the hovered Redux row's tooltip is up with it (Main.tipReport, cut at 160)", found.get("hovered") and msgs and any(
               msgs[0][:100] in t.get("tip", "") for t in found.get("tip_report") or [])),
           c("the scales' warnings carry small_card (WP1)",
             any(w.get("code") == "small_card" for i in found["service"]["inputs"] for w in (((i.get("scales") or {}).get("2") or {}).get("warnings") or [])))]
    return out


def check_modes_32gb(found):
    p = found["panel"]
    inputs = found["service"]["inputs"]
    def out2(i):                    # the service's facts carry each image's plans: its 2x output names its size
        return tuple(((i.get("scales") or {}).get("2") or {}).get("output_size") or ())
    large = [i for i in inputs if out2(i) == (7680, 4800)]
    small = [i for i in inputs if out2(i) == (2400, 1600)]
    # re-based (tests/integrate_premises.py): the merged planner refuses the large picture at every scale and plans 2x of
    # the small one; the cells above 2x are refused for both, with the planner's reason
    out = [c("the planner refuses every scale of the 3840 x 2400 picture", large and all(
               sc.get("ok") is False for sc in (large[0].get("scales") or {}).values())),
           c("the planner plans 2x of the 1200 x 800 picture", small and ((small[0].get("scales") or {}).get("2") or {}).get("ok") is True),
           c("the cells above 2x are disabled with their reason", all(cell["reason"] for cell in found["cells"][1:])),
           c("the small picture can start", not found["commit_disabled"])]
    by = {i["id"]: i for i in inputs}
    for t in p["table"]:
        sc = ((by.get(t["id"]) or {}).get("scales") or {}).get("2") or {}
        if sc.get("ok") is False:
            out.append(c(f"{t['name']}: the planner's own sentence", t["status"] == "tooLarge" and t["statusSentence"] == sc.get("reason")))
        else:
            out.append(c(f"{t['name']}: ready", t["status"] == "ready"))
    return out


CHECKS = {"mode_rows": check_mode_rows, "bolt_memory": check_bolt_memory, "ram_limited": check_ram_limited,
          "small_card": check_small_card, "modes_32gb": check_modes_32gb}


def assert_checks(scenario, found):
    failed = [name for name, ok in CHECKS[scenario](found) if not ok]
    assert failed == [], (failed, found)


# ---------------------------------------------------------------------------------------------- the walks
if __name__ != "__main__":
    import pytest

    pytest.importorskip("PySide6")

    @pytest.mark.parametrize("machine", ["128gb", "64gb", "32gb", "12gbcard"])
    def test_mode_rows_limits_and_times_are_the_services_on_each_machine(tmp_path, machine):
        assert_checks("mode_rows", drive("mode_rows", tmp_path, **MACHINES[machine]))

    def test_bolt_refuses_an_image_for_memory_without_a_size_figure(tmp_path):
        # re-based (tests/integrate_premises.py): Bolt's memory reason is the 32 GB PC's under the merged planner
        assert_checks("bolt_memory", drive("bolt_memory", tmp_path, **MACHINES["32gb"]))

    def test_a_plan_lightened_for_memory_is_said_before_and_after_the_run(tmp_path):
        assert_checks("ram_limited", drive("ram_limited", tmp_path, **MACHINES["64gb"]))

    def test_a_small_card_is_said_in_the_mode_rows_tooltips(tmp_path):
        assert_checks("small_card", drive("small_card", tmp_path, **MACHINES["12gbcard"]))

    def test_a_32gb_pc_says_the_planners_refusals_and_starts_what_fits(tmp_path):
        assert_checks("modes_32gb", drive("modes_32gb", tmp_path, **MACHINES["32gb"]))


if __name__ == "__main__" and len(sys.argv) == 4 and sys.argv[1] == "--check":
    data = Path(sys.argv[3]).read_text(encoding="utf-8")
    m = re.search(r"^FOUND (.*)$", data, re.M)
    results = CHECKS[sys.argv[2]](json.loads(m.group(1) if m else data))
    for name, ok in results:
        print(("ok    " if ok else "FAIL  ") + name)
    raise SystemExit(0)
