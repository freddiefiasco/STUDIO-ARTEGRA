"""WP4's fixture captures: results, delivery, versions and the viewer.

    python tools/early_wp4_screens.py OUT --renders R0,R1,R2,R3 --scales 1.0,1.25 --sizes 1920x1080,1280x800 [--states S,..]
    python tools/early_wp4_screens.py --fixture STATE PATH [--renders R0,R1,R2,R3]
                                                                       writes one state's fixture (a driver's dry run)

This wraps tools/v6_screens.py (read-only here): it patches that module's health(), base() and media_record() in-process
(limits, engine.standard, fast.max_mp, engine.start, the memory profiles' changes_output, message, time_factor and
measured, arrangement, output; each plan's ram_limited and warnings; and /api/controls halo_reduction's
caveat_from_factor), then sets v6_screens.states to WP4's own list and calls v6_screens.main(). WP4's files read
output, the controls' caveat and the plans' ram_limited; the rest is added so the six packages' pictures agree. No
engine runs and no graphics card is used: the host plays the recordings (--state-fixture).

The consumer machines (3.4) are built with the real planner (service/media.py scales_for with each machine's memory cap
and one card), never with this computer's figures, with the same figures and sentences as WP5's wrapper: the 64 GB PC
with one RTX 5090, the 32 GB PC with a 16 GB card (every image refused today: 1.3 C) and the 64 GB PC with a 12 GB card.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
for p in (str(APP), str(APP / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import v6_screens as V  # noqa: E402

# ------------------------------------------------------------------ the contract's words, verbatim
LIMITS_NOTE = "Planner estimates; limits on 32 GB PCs are not measured yet."
START_NOTE = "The Beta's stated first start; not measured on this build."
FIRST_START_S = 180                       # the contract's stub (engine.start.first_start_s, measured false)
FAST_MAX_MP = 9.4                         # the contract's figure for Bolt (engine.fast.max_mp)
AUTO_BALANCED_MAX_GB = 24                 # service/memory_policy.py choose_profile: cards up to 24 GB run "balanced"
HALO_CAVEAT_FROM = 4                      # /api/controls halo_reduction.caveat_from_factor (2.3)
OUTPUT = {"colour": "srgb", "converts_profiles": True, "processing_bits": 8, "sidecar": True,
          "name": {"stem_suffix": "_cu{F}x", "mode_suffix": {"standard": "", "fast": "_bolt", "turbo": "_turbo"}, "taken": "_{n}"}}


def card_message(gpu: int, gb: int) -> str:
    """engine.memory.profiles[i].message, the plan's sentence with only the card number and size changed."""
    return (f"GPU {gpu + 1} has {gb} GB of graphics memory, so it works in smaller pieces. Results can differ slightly and "
            "take longer. The time is not measured on such cards yet.")


# ------------------------------------------------------------------ the machines (as WP5's wrapper)
MACHINES = {
    "128gb": {"ram_gb": 127.37, "ram_cap_gb": V.RAM_CAP_GB, "ram_class_gb": 128, "cards": None},
    "64gb": {"ram_gb": 61.56, "ram_cap_gb": 59.0, "ram_class_gb": 64,
             "cards": [{"name": "NVIDIA GeForce RTX 5090", "total": 31.84, "free": 30.8, "profile": "reference"}]},
    "32gb": {"ram_gb": 31.8, "ram_cap_gb": 29.3, "ram_class_gb": 32,
             "cards": [{"name": "NVIDIA GeForce RTX 4070 Ti SUPER", "total": 16.0, "free": 15.1, "profile": "balanced"}]},
    "12gbcard": {"ram_gb": 61.56, "ram_cap_gb": 59.0, "ram_class_gb": 64,
                 "cards": [{"name": "NVIDIA GeForce RTX 3060", "total": 12.0, "free": 11.2, "profile": "balanced"}]},
}


def contract_health(h: dict, machine: str = "128gb", first_start: bool = False) -> dict:
    """Add the contract's /health fields (2.2) to a recorded answer, for that machine's figures."""
    from engine import controls, planner
    m = MACHINES[machine]
    e = h.setdefault("engine", {})
    from service import ui_facts         # the service's own answer (L1, v6b:integrate)
    h["limits"] = ui_facts.limits(m["ram_gb"], m["ram_cap_gb"])
    e["standard"] = {"available": True, "reason": None, "looks": list(controls.PRESET_ORDER), "max_factor": max(controls.SCALES),
                     "scales": list(controls.SCALES)}
    if isinstance(e.get("fast"), dict):
        e["fast"]["max_mp"] = FAST_MAX_MP
    if isinstance(e.get("turbo"), dict):
        e["turbo"].setdefault("max_mp", None)
    e["start"] = {"first_start": bool(first_start), "first_start_s": FIRST_START_S, "measured": False, "note": START_NOTE}
    mem = e.setdefault("memory", {"requested": "auto", "profiles": []})
    mem["auto_balanced_max_gb"] = AUTO_BALANCED_MAX_GB
    cards = m["cards"]
    profiles = []
    for w in e.get("workers") or []:
        g = w["gpu"]
        c = cards[g] if cards and g < len(cards) else None
        name = c["profile"] if c else "reference"
        p = {"gpu": g, "name": name, "changes_output": name != "reference", "time_factor": None, "measured": False}
        if name != "reference":
            p["message"] = card_message(g, int(round(c["total"])))
        profiles.append(p)
    mem["profiles"] = profiles
    e["arrangement"] = {"kind": "two", "default_engine": "classic", "engines": [{"id": "classic", "label": "Classic engine"}, {"id": "large-image", "label": "Large-image engine"}],
                        "measured": False}
    h["output"] = json.loads(json.dumps(OUTPUT))
    return h


def plan_warnings(entry: dict, w: int, h: int, scale: int, machine: str) -> dict:
    """scales[s] gains ram_limited (always) and warnings (2.3), in the service's order (service/ui_facts.py scale_facts):
    ram_limited with text.notes[0] as its message, then small_card for each card whose profile changes the output."""
    from service import media
    m = MACHINES[machine]
    plan = media.make_plan(w, h, scale, m["ram_cap_gb"])
    rl = bool(getattr(plan, "ram_limited", False)) and bool(entry.get("ok"))
    entry["ram_limited"] = rl
    warns = []
    if rl:
        notes = (entry.get("text") or {}).get("notes") or []
        warns.append({"code": "ram_limited", "gpus": [], "measured": False, "message": notes[0] if notes else None})
    if entry.get("ok") and m["cards"]:
        for g, c in enumerate(m["cards"]):
            if c["profile"] != "reference":
                warns.append({"code": "small_card", "gpus": [g], "measured": False, "message": card_message(g, int(round(c["total"])))})
    entry["warnings"] = warns
    return entry


_ORIG = {"health": V.health, "media_record": V.media_record, "base": V.base, "states": V.states}
_SCALES = {}


def machine_scales(w: int, h: int, machine: str) -> dict:
    """/api/inputs scales for this machine, from the real planner, cached per machine (v6_screens caches by size only,
    """
    key = (w, h, machine)
    if key not in _SCALES:
        if machine == "128gb":
            sc = V.scales(w, h)
        else:
            from service import engine_options, media
            cap = MACHINES[machine]["ram_cap_gb"]
            sc = media.scales_for(w, h, cap, lambda mins, p: engine_options.finish_info(mins, False, True, plan=p,
                                                                                     cards={"standard": 1, "fast": 1}))
        for f, entry in sc.items():
            plan_warnings(entry, w, h, int(f), machine)
        _SCALES[key] = json.loads(json.dumps(sc))
    return json.loads(json.dumps(_SCALES[key]))


def patched_health(*a, **kw):
    return contract_health(_ORIG["health"](*a, **kw), "128gb")


def patched_media_record(i, name, w, h):
    rec = _ORIG["media_record"](i, name, w, h)
    rec["scales"] = machine_scales(w, h, "128gb")
    return rec


def patched_base(*a, **kw):
    """The recording's /api/controls halo_reduction with the caveat's factor (2.3)."""
    f = _ORIG["base"](*a, **kw)
    halo = (f.get("controls") or {}).get("halo_reduction")
    if isinstance(halo, dict):
        halo.setdefault("caveat_from_factor", HALO_CAVEAT_FROM)
    return f


def install():
    """Patch v6_screens in-process (2.1 rule 5 keeps its builders' signatures)."""
    V.health = patched_health
    V.media_record = patched_media_record
    V.base = patched_base


def machine_fixture(machine: str, imgs=None) -> dict:
    """A base fixture for one consumer machine: its card, its memory, its profiles, its planner's answers."""
    install()
    f = V.base(imgs)
    m = MACHINES[machine]
    if m["cards"]:
        workers = [{"gpu": g, "name": c["name"], "state": "idle", "vram_free_gb": c["free"], "cards": [g], "starts": 1}
                   for g, c in enumerate(m["cards"])]
        h = _ORIG["health"](workers=workers)
        from service import engine_options
        h["engine"]["split"] = engine_options.split_info(True, [w["gpu"] for w in workers],
                                                         [{"index": w["gpu"], "mem_free_gb": w["vram_free_gb"]} for w in workers],
                                                         proven=True, floor_gb=19.0)
        f["health"] = contract_health(h, machine)
        f["settings"]["available_gpus"] = [{"index": g, "name": c["name"], "mem_total_gb": c["total"]} for g, c in enumerate(m["cards"])]
        f["settings"]["memory_profile"] = "auto"
        for rec in f["inputs"]["items"]:
            rec["scales"] = machine_scales(rec["width"], rec["height"], machine)
    return f


# ------------------------------------------------------------------ WP4's states
V7_STATES = ["S06-upscale-dialog", "S06-upscale-16bit", "S06-upscale-drafts", "S06-upscale-mixed", "S06-upscale-save-to",
             "S07-save-copies", "S07-save-copies-16bit", "S03-compare", "X-compare-versions", "X-split", "X-same-name",
             "X-region-failed", "S14-protect", "X-halo-dialog"]
OPEN_DIALOG = [{"click": "commit"}, {"rest": True}, {"wait": 0.6}]
# the 64 GB PC's images whose 2x plan uses a lighter setting to fit its memory (the planner at cap 59.0: 3840 x 2400,
# 4096 x 2816 and 3840 x 2160), and one whose plan does not (3000 x 2000)
LIGHTER = [0, 3, 10]
PLAIN = [4]


def states():
    install()
    allv7 = _ORIG["states"]()
    S = {n: allv7[n] for n in V7_STATES}
    f64 = machine_fixture("64gb")
    S["X-early-upscale-64gb"] = (f64, [{"input": OPEN_DIALOG}],
                                 "64 GB PC, one RTX 5090: the Upscale dialog for the 12 images, each fact from /health output, the times for one card")
    fl = machine_fixture("64gb")
    fl["scene"] = {"checked": [V.mid(i) for i in LIGHTER + PLAIN], "viewed": V.mid(LIGHTER[0])}
    S["X-early-upscale-lighter-64gb"] = (fl, [{"input": OPEN_DIALOG}],
                                         "64 GB PC: three images whose plan uses a lighter setting to fit memory, and one that does not; "
                                         "the dialog has no slot for it, so the picture equals the plain dialog's; "
                                         "the wiring (lighterRows) is shown by the unit test and the names_written dry run")
    f12 = machine_fixture("12gbcard")
    S["X-early-upscale-12gbcard"] = (f12, [{"input": OPEN_DIALOG}],
                                     "64 GB PC with a 12 GB card: the Upscale dialog's queue and times on the small card")
    f32 = machine_fixture("32gb")
    f32["scene"] = {"checked": [V.mid(i) for i in range(len(V.IMAGES))], "viewed": V.mid(0)}
    S["X-early-refused-32gb"] = (f32, [{"suffix": "", "tableShare": 0.55},
                                       {"suffix": "row-tip", "tableShare": 0.55, "input": [{"hover": "row:0"}, {"wait": 1.2}]}],
                                 "32 GB PC with a 16 GB card, the table dragged taller: every image refused by the planner, in its own words")
    return S


def fixture_file(name: str, path: Path, renders=None) -> Path:
    """One state's fixture as the host reads it (a driver's dry run): with the demo pictures when renders are given,
    made beside the fixture, else with none."""
    install()
    f, _shots, _note = states()[name]
    f = V.copy(f)
    if renders:
        media = V.make_media([Path(r) for r in renders], path.parent / (path.stem + "-media"))
        f["media"] = {k: dict(v) for k, v in media.items()}
        for a, b in (f.pop("media_alias", None) or {}).items():
            f["media"][a] = dict(f["media"][b])
        for m_, kinds in (f.pop("version_results", None) or {}).items():
            for key, kind in kinds.items():
                if kind in f["media"].get(m_, {}):
                    f["media"][m_]["result@" + key] = f["media"][m_][kind]
    else:
        f["media"] = {}
        for k in ("media_alias", "version_results"):
            f.pop(k, None)
    if f.get("region_error"):
        # the address of an answer that did not load (no file is there), as v6_screens resolves it
        f["region_error"] = str((path.parent / "region-not-recorded.png").resolve())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(f), encoding="utf-8")
    return path


SKIP = {"captured", "commit", "name", "input", "scene", "qml_warnings", "waited_s"}
# service's figures are equal, so none is expected.
LISTED = []


def strings(v, path=""):
    if isinstance(v, dict):
        for k in sorted(v):
            if path == "" and k in SKIP:
                continue
            yield from strings(v[k], f"{path}.{k}" if path else k)
    elif isinstance(v, list):
        for i, x in enumerate(v):
            yield from strings(x, f"{path}[{i}]")
    elif isinstance(v, str):
        yield path, v


def compare(out: Path, refdir: Path) -> int:
    lines = ["# WP4's captures against the reference: every drawn word compared", "",
             "Each WP4 capture of a state the reference also has is compared with the reference's report for the same state, size and scale: every",
             "string value, walked recursively, except the keys " + ", ".join(sorted(SKIP)) + ". \"equal\" means every string is",
             "the same. A difference is listed with its reason; an unlisted difference fails. A state the reference has no capture of",
             "(WP4's new states, and reference states at a size or scale the reference did not capture) is listed as such.", ""]
    unlisted = 0
    counts = {"equal": 0, "listed": 0, "unlisted": 0, "no reference": 0}
    for rep in sorted(out.glob("*.json")):
        if rep.name.endswith(".plan.json") or rep.parent != out:
            continue
        mine = json.loads(rep.read_text(encoding="utf-8"))
        theirs_p = refdir / rep.name
        if not theirs_p.exists():
            counts["no reference"] += 1
            lines.append(f"- {rep.stem}: no reference capture" + (" (a new state)" if rep.stem.startswith("X-early-") else ""))
            continue
        theirs = json.loads(theirs_p.read_text(encoding="utf-8"))
        a, b = dict(strings(theirs)), dict(strings(mine))
        diffs = [(k, a.get(k), b.get(k)) for k in sorted(set(a) | set(b)) if (a.get(k) or "") != (b.get(k) or "")]
        if not diffs:
            counts["equal"] += 1
            lines.append(f"- {rep.stem}: equal")
            continue
        rows, worst = [], "listed"
        for k, old, new in diffs:
            reason = next((r for (o, n, r) in LISTED if o == old and n == new), None)
            if reason is None:
                worst = "unlisted"
                rows.append(f"  - {k}: UNLISTED {old!r} -> {new!r}")
            else:
                rows.append(f"  - {k}: {old!r} -> {new!r} ({reason})")
        counts[worst] += 1
        unlisted += worst == "unlisted"
        lines.append(f"- {rep.stem}: {worst}")
        lines += rows
    lines += ["", "Counts: " + ", ".join(f"{k} {v}" for k, v in counts.items()), ""]
    (out / "WORDS.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"WORDS.md: {counts}")
    return 1 if unlisted else 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--compare":
        ap = argparse.ArgumentParser()
        ap.add_argument("--compare", type=Path, required=True)
        ap.add_argument("--refdir", type=Path, required=True)
        a = ap.parse_args(argv)
        return compare(a.compare, a.refdir)
    if argv and argv[0] == "--fixture":
        ap = argparse.ArgumentParser()
        ap.add_argument("--fixture", nargs=2, required=True)
        ap.add_argument("--renders", default="")
        a = ap.parse_args(argv)
        fixture_file(a.fixture[0], Path(a.fixture[1]), [r for r in a.renders.split(",") if r])
        print(a.fixture[1])
        return 0
    install()
    V.states = states
    return V.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
