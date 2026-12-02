"""WP5's fixture captures: the window's status row, cost band, guides, menus and Main's dialogs.

    python tools/early_wp5_screens.py OUT --renders R0,R1,R2,R3 --scales 1.0,1.25 --sizes 1920x1080,1280x800 [--states S,..]
    python tools/early_wp5_screens.py --fixture STATE PATH             writes one state's fixture (for a driver's dry run)

This wraps tools/v6_screens.py (read-only here): it patches that module's health() and media_record() in-process so
engine.standard, fast.max_mp, engine.start, the memory profiles' changes_output, message, time_factor and measured,
arrangement, output, and each plan's ram_limited and warnings), with the plan's sentences verbatim, then sets
v6_screens.states to WP5's own list and calls v6_screens.main(). No engine runs and no graphics card is used: the host
plays the recordings (--state-fixture).

The consumer machines (3.4) are built with the real planner (service/media.py scales_for with each machine's memory cap
and one card), never with this computer's figures: the 64 GB PC with one RTX 5090, the 32 GB PC with a 16 GB card (every
image refused today: 1.3 C) and the 64 GB PC with a 12 GB card. tests/test_early_wp5_window.py builds its fixtures here.
"""
from __future__ import annotations

import argparse
import json
import re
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


def card_message(gpu: int, gb: int) -> str:
    """engine.memory.profiles[i].message, the plan's sentence with only the card number and size changed."""
    return (f"GPU {gpu + 1} has {gb} GB of graphics memory, so it works in smaller pieces. Results can differ slightly and "
            "take longer. The time is not measured on such cards yet.")


# ------------------------------------------------------------------ the machines
MACHINES = {
    "128gb": {"ram_gb": 127.37, "ram_cap_gb": V.RAM_CAP_GB, "ram_class_gb": 128, "cards": None},
    "64gb": {"ram_gb": 61.56, "ram_cap_gb": 59.0, "ram_class_gb": 64,
             "cards": [{"name": "NVIDIA GeForce RTX 5090", "total": 31.84, "free": 30.8, "profile": "reference"}]},
    "32gb": {"ram_gb": 31.8, "ram_cap_gb": 29.3, "ram_class_gb": 32,
             "cards": [{"name": "NVIDIA GeForce RTX 4070 Ti SUPER", "total": 16.0, "free": 15.1, "profile": "balanced"}]},
    "12gbcard": {"ram_gb": 61.56, "ram_cap_gb": 59.0, "ram_class_gb": 64,
                 "cards": [{"name": "NVIDIA GeForce RTX 3060", "total": 12.0, "free": 11.2, "profile": "balanced"}]},
}


def _planner():
    from engine import planner
    return planner


def contract_health(h: dict, machine: str = "128gb", first_start: bool = False) -> dict:
    """Add the contract's /health fields (2.2) to a recorded answer, for that machine's figures."""
    from engine import controls
    m = MACHINES[machine]
    pl = _planner()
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
    h["output"] = {"colour": "srgb", "converts_profiles": True, "processing_bits": 8, "sidecar": True,
                   "name": {"stem_suffix": "_cu{F}x", "mode_suffix": {"standard": "", "fast": "_bolt", "turbo": "_turbo"},
                            "taken": "_{n}"}}
    return h


def plan_warnings(entry: dict, w: int, h: int, scale: int, machine: str) -> dict:
    """scales[s] gains ram_limited (always) and warnings (2.3): small_card for a plan a changes_output card would run,
    ram_limited duplicating the flag with text.notes[0] as its message."""
    from service import media
    m = MACHINES[machine]
    plan = media.make_plan(w, h, scale, m["ram_cap_gb"])
    rl = bool(getattr(plan, "ram_limited", False)) and bool(entry.get("ok"))
    entry["ram_limited"] = rl
    warns = []
    if entry.get("ok") and m["cards"]:
        for g, c in enumerate(m["cards"]):
            if c["profile"] != "reference":
                warns.append({"code": "small_card", "gpus": [g], "measured": False, "message": card_message(g, int(round(c["total"])))})
    if rl:
        notes = (entry.get("text") or {}).get("notes") or []
        warns.append({"code": "ram_limited", "gpus": [], "measured": False, "message": notes[0] if notes else ""})
    entry["warnings"] = warns
    return entry


_ORIG = {"health": V.health, "media_record": V.media_record}
_SCALES = {}


def machine_scales(w: int, h: int, machine: str) -> dict:
    """/api/inputs scales for this machine, from the real planner (its memory cap; one card on the consumer machines)."""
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


def install():
    """Patch v6_screens in-process (2.1 rule 5 keeps its builders' signatures)."""
    V.health = patched_health
    V.media_record = patched_media_record


def machine_fixture(machine: str, imgs=None, starting: bool = False, first_start: bool = False) -> dict:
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
        f["health"] = contract_health(h, machine, first_start=first_start)
        f["settings"]["available_gpus"] = [{"index": g, "name": c["name"], "mem_total_gb": c["total"]} for g, c in enumerate(m["cards"])]
        f["settings"]["memory_profile"] = "auto"
        for rec in f["inputs"]["items"]:
            rec["scales"] = machine_scales(rec["width"], rec["height"], machine)
    elif first_start:
        f["health"]["engine"]["start"]["first_start"] = True
    if starting:
        f["health"]["engine"]["ready"] = False
        f["health"]["checking"] = True
        for w_ in f["health"]["engine"]["workers"]:
            w_["state"] = "starting"
    return f


# ------------------------------------------------------------------ WP5's states
V7_STATES = ["S01-empty", "X-launch-first", "X-launch-restored", "S12-engine-stopped", "S12-engine-gave-up", "S12-reconnecting",
             "X-one-card-failed", "X-one-card-ready", "X-tight-memory", "X-tight-memory-4x", "S10-update", "X-update-current",
             "X-update-failed", "X-uninstall", "X-close-prompt", "X-guide", "X-help-header", "X-menus", "X-batch-menu",
             "X-support", "X-stop-confirm"]
BAND_TIP = {"suffix": "band-tip", "input": [{"hover": "costBand"}, {"wait": 1.4}]}
COMMIT_TIP = {"suffix": "commit-tip", "input": [{"hover": "commit"}, {"wait": 1.4}]}


def states():
    install()
    allv7 = _ORIG_STATES()
    S = {n: allv7[n] for n in V7_STATES}
    # X-launch-first: the first start from the service's own answer (engine.start.first_start), not a recording's flag
    f, shots, note = S["X-launch-first"]
    f = V.copy(f)
    f["health"]["engine"]["start"]["first_start"] = True
    f["scene"].pop("firstStart", None)
    S["X-launch-first"] = (f, shots, note + " (WP5: first start from /health engine.start)")
    # comparison): a first start with the figure, and an answer that sends none
    fi = machine_fixture("128gb", [], starting=True, first_start=True)
    fi["scene"] = {"startingSeconds": 12}
    S["X-early-import-first"] = (fi, [{}], "Import page while the engine starts, first start: the line's figure is /health engine.start's")
    fn = V.copy(fi)
    fn["health"]["engine"].pop("start")
    S["X-early-import-nofigure"] = (fn, [{}], "Import page while the engine starts, on an answer with no engine.start: the line names no figure")
    # the cost band on the consumer machines
    f64 = machine_fixture("64gb")
    S["X-early-band-64gb"] = (f64, [{"suffix": ""}, BAND_TIP], "64 GB PC, one RTX 5090: 12 images checked, the band's time and its tooltip")
    f12 = machine_fixture("12gbcard")
    S["X-early-band-12gbcard"] = (f12, [{"suffix": ""}, BAND_TIP],
                                  "64 GB PC with a 12 GB card: no low-memory warning; the band's tooltip says the service's small-card sentence")
    f12s = machine_fixture("12gbcard", starting=True, first_start=True)
    f12s["scene"] = {"startingSeconds": 42, "viewed": V.mid(0)}
    S["X-early-launch-12gbcard"] = (f12s, [{"suffix": ""}, BAND_TIP],
                                    "First start on the 12 GB card: the status row's expected time from engine.start, the band waits, its tooltip names the card")
    f32 = machine_fixture("32gb", starting=True)
    f32["scene"] = {"restored": 12, "startingSeconds": 42, "viewed": V.mid(0)}
    S["X-early-launch-32gb"] = (f32, [{"suffix": ""}, BAND_TIP, COMMIT_TIP],
                                "32 GB PC at launch, every image refused by the planner: the band and the commit say why nothing can start")
    # the guides, from the rules and /health output (opened from the import page's Guides, as a person opens them)
    fg = machine_fixture("64gb", [])
    S["X-early-guide-modes"] = (fg, [{"input": [{"click": "importGuide:1"}, {"rest": True}, {"wait": 0.6}]}],
                                "The modes guide: Redux's and Bolt's limits from the service's rules")
    S["X-early-guide-print"] = (fg, [{"input": [{"click": "importGuide:2"}, {"rest": True}, {"wait": 0.6}]}],
                                "The print guide: Redux's largest scale, and the colour and bit depth from /health output")
    return S


_ORIG_STATES = V.states


def fixture_file(name: str, path: Path) -> Path:
    """One state's fixture as the host reads it, with no pictures (a driver's dry run)."""
    f, _shots, _note = states()[name]
    f = V.copy(f)
    f["media"] = {}
    for k in ("media_alias", "version_results", "region_error"):
        f.pop(k, None)
    sc = f.get("scene", {})
    sc.pop("whatsNewPicture", None)
    if "setup" in sc:
        sc["setup"].pop("picture", None)
        sc["setup"].pop("beforePicture", None)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(f), encoding="utf-8")
    return path


SKIP = {"captured", "commit", "name", "input", "scene", "qml_warnings", "waited_s"}
NEW_KEYS = {"engineLine", "cardNotes", "formatsLine"}
LISTED = []
NOT_IN_REPORTS = [
    ("S01-empty (the drop target's formats line)", "PNG, JPEG, TIFF, WebP or BMP.", "PNG, JPEG, TIFF, WebP or BMP. Results up to 150 MP.",
     "the recording now carries /health limits.max_output_mp (WP1); ImportPage.qml already read it "
     "and the reference's recording sent none"),
]
# a difference only in the seconds the engine has been starting (the recording's 42 s plus the capture's own wait)
COUNTER = re.compile(r"^Starting the engine… \d+ s(\. The first start takes about \d+ min\.| of about \d+ min)?$")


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
    lines = ["# WP5's captures against the reference: every drawn word compared", "",
             "Each WP5 capture of a state the reference also has is compared with the reference's report for the same state, size and scale: every",
             "string value, walked recursively, except the keys " + ", ".join(sorted(SKIP)) + ". \"equal\" means every string is",
             "the same. A difference is listed with its reason; an unlisted difference fails. The seconds counter of a starting",
             "engine (the recording's 42 s plus the capture's own wait) is reported as timing, not as a word change. A string",
             "one report has as \"\" and the other lacks is the same nothing (WP5's band forms carry an empty tooltip). New report",
             "keys (" + ", ".join(sorted(NEW_KEYS)) + ") are WP5's additions to the window's report and are not in the reference's.", ""]
    unlisted = 0
    counts = {"equal": 0, "listed": 0, "timing": 0, "unlisted": 0, "no reference": 0}
    for rep in sorted(out.glob("*.json")):
        if rep.name.endswith(".plan.json") or rep.parent != out:
            continue
        mine = json.loads(rep.read_text(encoding="utf-8"))
        theirs_p = refdir / rep.name
        if not theirs_p.exists():
            counts["no reference"] += 1
            lines.append(f"- {rep.stem}: new state (no reference capture)")
            continue
        theirs = json.loads(theirs_p.read_text(encoding="utf-8"))
        a = {k: x for k, x in strings(theirs) if k.split(".")[0].split("[")[0] not in NEW_KEYS}
        b = {k: x for k, x in strings(mine) if k.split(".")[0].split("[")[0] not in NEW_KEYS}
        diffs = []
        for k in sorted(set(a) | set(b)):
            # a key one side has as "" and the other has not at all is the same nothing (WP5's band forms now carry a
            if (a.get(k) or "") != (b.get(k) or ""):
                diffs.append((k, a.get(k), b.get(k)))
        if not diffs:
            counts["equal"] += 1
            lines.append(f"- {rep.stem}: equal")
            continue
        rows = []
        worst = "timing"
        for k, old, new in diffs:
            reason = next((r for (o, n, r) in LISTED if o == old and n == new), None)
            if reason is None and old is not None and new is not None and COUNTER.match(old) and COUNTER.match(new) \
                    and re.sub(r"\d+ s", "# s", old) == re.sub(r"\d+ s", "# s", new):
                rows.append(f"  - {k}: timing ({old!r} / {new!r})")
                continue
            if reason is None:
                worst = "unlisted"
                rows.append(f"  - {k}: UNLISTED {old!r} -> {new!r}")
            else:
                worst = "listed" if worst != "unlisted" else worst
                rows.append(f"  - {k}: {old!r} -> {new!r} ({reason})")
        counts[worst] += 1
        unlisted += worst == "unlisted"
        lines.append(f"- {rep.stem}: {worst}")
        lines += rows
    lines += ["", "Counts: " + ", ".join(f"{k} {v}" for k, v in counts.items()), ""]
    lines += ["## Word changes the reference's reports cannot show", "",
              "the reference's zone reports hold no import-page line, so these are listed from the pictures and the code:", ""]
    lines += [f"- {state}: {old!r} -> {new!r} ({why})" for state, old, new, why in NOT_IN_REPORTS] + [""]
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
        fixture_file(argv[1], Path(argv[2]))
        print(argv[2])
        return 0
    install()
    V.states = states
    return V.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
