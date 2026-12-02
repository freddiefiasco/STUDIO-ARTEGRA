"""WP1's fixture captures: the window drawing what the service now says on consumer machines.

    python tools/early_wp1_screens.py OUT --renders R0,R1,R2,R3 [--scales 1.0,1.25] [--sizes 1920x1080,1280x800]
                                      [--states X-early-limits-64gb,...]

This wraps tools/v6_screens.py (read-only): it sets v6_screens.states to WP1's own states and calls v6_screens.main(),
which starts the real host offscreen with --state-fixture (no service, no engine, no graphics card). Each state's
fixture is built from WP1's own functions and the real planner, never from the real machine's figures:
- /health: tools/v6_screens.health's shape for the machine's cards, the memory profiles memory_policy chooses for them,
  the split answer engine_options gives one card, and service/ui_facts.health_facts (limits, output, engine.standard,
  engine.start, engine.arrangement, the Bolt and Turbo size figures, each profile's time_factor, measured and message);
- /api/inputs: each image's scales from service/media.scales_for at the machine's cap, with the machine's finish
  figures and its cards (ram_limited and warnings);
- /api/controls: the controls' document as the real engine answers it (ui_facts.controls_answer): Halo Reduction (beta)
  is not listed, as it is not on the real engine in this lane.
The estimate is asked of the recording by the window, as v6_screens' states do (ui/qml/screens/Service.qml).

Machines: the 64 GB PC with one RTX 5090 (RAM 61.56, cap 59.0, 31.84 GB); the 32 GB PC with one
"NVIDIA GeForce RTX 4070 Ti SUPER" of 16 GB (RAM 31.8, cap 29.3, profile balanced); the small card: the 64 GB PC with
"NVIDIA GeForce RTX 3060" of 12 GB.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
APP = TOOLS.parent
for p in (str(APP), str(TOOLS)):
    if p not in sys.path:
        sys.path.insert(0, p)

import v6_screens as V                                    # noqa: E402
from engine import controls                               # noqa: E402
from service import engine_options, media, memory_policy, naming, ui_facts  # noqa: E402
from service.settings import default_ram_cap_gb           # noqa: E402

FIVE = "NVIDIA GeForce RTX 5090"
MACHINES = {
    "64gb": {"ram": 61.56, "cards": [(FIVE, 31.84)], "label": "64 GB PC, one RTX 5090"},
    "32gb": {"ram": 31.8, "cards": [("NVIDIA GeForce RTX 4070 Ti SUPER", 16.0)], "label": "32 GB PC, one 16 GB card"},
    "12gbcard": {"ram": 61.56, "cards": [("NVIDIA GeForce RTX 3060", 12.0)], "label": "64 GB PC, one 12 GB card"},
}
ORIGINAL_STATES = V.states
_SCALES = {}


def cap_of(machine):
    return default_ram_cap_gb(MACHINES[machine]["ram"])


def profiles_of(machine):
    """runner.memory_info()['profiles'] for the machine's cards (Auto)."""
    return [dict(gpu=g, gpu_name=name, total_vram_gb=total, driver_version=None, warnings=[],
                 **memory_policy.choose_profile(total, "auto").to_dict())
            for g, (name, total) in enumerate(MACHINES[machine]["cards"])]


def finish_of(machine):
    n = len(MACHINES[machine]["cards"])
    return lambda m, p: engine_options.finish_info(m, False, True, plan=p, cards={"standard": n, "fast": 1})


def scales_of(machine, w, h):
    key = (machine, w, h)
    if key not in _SCALES:
        _SCALES[key] = media.scales_for(w, h, cap_of(machine), finish_of(machine), cards=profiles_of(machine))
    return json.loads(json.dumps(_SCALES[key]))


def health_of(machine):
    m = MACHINES[machine]
    workers = [{"gpu": g, "name": name, "state": "idle", "vram_free_gb": round(total - 1.0, 1), "cards": [g], "starts": 1}
               for g, (name, total) in enumerate(m["cards"])]
    h = V.health(workers=workers)
    e = h["engine"]
    e["memory"] = {"requested": "auto", "profiles": profiles_of(machine), "system": None}
    e["split"] = engine_options.split_info(True, [w["gpu"] for w in workers],
                                           [{"index": w["gpu"], "mem_free_gb": w["vram_free_gb"]} for w in workers])
    e["fast"] = dict(e["fast"], split=False)
    e["ram_cap_gb"] = cap_of(machine)
    return ui_facts.health_facts(h, m["ram"], cap_of(machine), False)


def base_of(machine, imgs=None):
    """v6_screens.base() for the machine: its health, its images' scales, its cards, the real engine's controls."""
    imgs = V.IMAGES if imgs is None else imgs
    f = V.base(imgs)
    f["health"] = health_of(machine)
    f["inputs"] = {"items": []}
    for i, (n, w, h) in enumerate(imgs):
        rec = V.media_record(i, n, w, h)
        rec["scales"] = scales_of(machine, w, h)
        f["inputs"]["items"].append(rec)
    f["settings"] = dict(f["settings"], split=len(MACHINES[machine]["cards"]) > 1,
                         available_gpus=[{"index": g, "name": name, "mem_total_gb": total}
                                         for g, (name, total) in enumerate(MACHINES[machine]["cards"])])
    real = type("RealEngine", (), {"cfg": type("Cfg", (), {"fake_engine": False})()})()
    f["controls"] = ui_facts.controls_answer(naming.controls_doc(controls.describe()), real)
    return f


def early_states():
    """WP1's states: name -> (fixture, [shots], note), as v6_screens.states() gives them."""
    orig = ORIGINAL_STATES()
    S = {}
    s02_shots = orig["S02-images-added"][1]
    for machine in ("64gb", "32gb", "12gbcard"):
        S[f"X-early-limits-{machine}"] = (base_of(machine), V.copy(s02_shots),
                                          f"S02's twelve renders on the {MACHINES[machine]['label']}: each row's plan, "
                                          "the mode list's times, cost band and commit, from the service's facts for "
                                          "this machine")
    f13, s13_shots, _ = orig["S13-mode-settings"]
    chosen = sorted(f13["item_settings"])
    # the four checked images of S13, with the settings a person chose; the window's own limit words are left out, so
    # the window decides them from this machine's answers
    plain = {k: {x: v for x, v in st.items() if x not in ("limit", "limitSentence")} for k, st in f13["item_settings"].items()}
    f = base_of("32gb")
    f["item_settings"] = plain
    f["scene"] = V.copy(f13["scene"])
    S["X-early-modes-32gb"] = (f, V.copy(s13_shots), "S13's four images with Bolt's settings open, on the 32 GB PC: "
                                                     "every scale refused in the planner's words, the commit disabled "
                                                     "with its reason")
    f = base_of("64gb")
    f["item_settings"] = {k: {"mode": "standard", "scale": 4, "look": "Default"} for k in chosen}
    f["scene"] = V.copy(f13["scene"])
    S["X-early-scale4-64gb"] = (f, [{"input": [{"click": "modeRow_standard"}, {"rest": True}, {"wait": 0.5}]}],
                                "S13's four images at 4x in Redux on the 64 GB PC: the planner's refusals and what fits")
    return S


SKIP = {"captured", "commit", "name", "input", "scene", "qml_warnings", "waited_s"}
REFERENCE = {"X-early-limits-": "S02-images-added", "X-early-modes-": "S13-mode-settings", "X-early-scale4-": "S13-mode-settings"}


def strings(value, path=""):
    if isinstance(value, dict):
        for k, v in value.items():
            if k in SKIP:
                continue
            yield from strings(v, f"{path}.{k}" if path else k)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from strings(v, f"{path}[{i}]")
    elif isinstance(value, str):
        yield path, value


def compare(out: Path, refdir: Path):
    lines = ["# WORDS: WP1's captures against the reference screens", "",
             "Rule: for every state that also exists in the reference screens, every string value of the "
             "capture's report must equal the reference's for the same state, size and scale, except the listed copy changes.", "",
             "WP1 changes no window file (it owns the service seams only), so it lists no copy change. None of its five "
             "states exists in the reference: each is a consumer machine's state built from the service's facts. For each, the "
             "words are set beside the reference state they were built from, at the same size and scale, so the differences a "
             "machine makes are visible; they are the machine's answers, not copy changes.", ""]
    reports = sorted(p for p in out.glob("X-early-*.json") if re.search(r"-\d+x\d+-\d+\.json$", p.name))
    for rep in reports:
        m = re.match(r"(X-early-[a-z0-9]+-[a-z0-9]+)(?:-([a-z0-9-]+))?-(\d+x\d+)-(\d+)\.json$", rep.name)
        if not m:
            continue
        state, _shot, size, pct = m.groups()
        ref_state = next((v for k, v in REFERENCE.items() if state.startswith(k)), None)
        lines.append(f"## {rep.stem}")
        lines.append("")
        lines.append(f"- In the reference: no state named {state} (new state).")
        ref = refdir / f"{ref_state}-{size}-{pct}.json" if ref_state else None
        if ref is None or not ref.is_file():
            lines += [f"- Built from {ref_state}: no reference report at {size} {pct} %.", ""]
            continue
        a = dict(strings(json.loads(ref.read_text(encoding="utf-8"))))
        b = dict(strings(json.loads(rep.read_text(encoding="utf-8"))))
        diff = [k for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
        if not diff:
            lines += [f"- Beside {ref.name}: equal.", ""]
            continue
        lines.append(f"- Beside {ref.name}: {len(diff)} string(s) differ (the machine's answers):")
        for k in diff:                        # every difference (plan 3.4), each value in full
            lines.append(f"  - `{k}`: reference {json.dumps(a.get(k), ensure_ascii=False)} -> "
                         f"{json.dumps(b.get(k), ensure_ascii=False)}")
        lines.append("")
    if not reports:
        lines.append("No WP1 capture reports were found in this folder.")
    (out / "WORDS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out / "WORDS.md"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--compare" in argv:
        i = argv.index("--compare")
        print(compare(Path(argv[0]).resolve(), Path(argv[i + 1]).resolve()))
        return 0
    V.states = early_states                   # v6_screens.main reads states() at call time
    return V.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
