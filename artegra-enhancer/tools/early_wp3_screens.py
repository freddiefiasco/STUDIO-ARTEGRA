"""Package WP3's captures for the early interface lane: the session model's
regression states and two consumer-machine states, from the real host offscreen on demo fixtures.

    python tools/early_wp3_screens.py OUT --renders R0,R1,R2,R3 --scales 1.0,1.25 --sizes 1920x1080,1280x800
                                      --states S04-running,...

The first form is tools/v6_screens.py's own run (it starts no engine: host.app --state-fixture) with its builders patched
in this process so every fixture carries the lane's contract fields that WP3's files read:
/health limits, engine.start, engine.memory's profile facts, engine.speed_port, engine.arrangement and output; each
/api/inputs scale's ram_limited and warnings; each job item's engine. The sentences are the plan's, verbatim, with only
(service/media.py scales_for and make_plan) and never with this computer's figures.

every string value of the report, walked recursively, except the keys a capture stamps (captured, commit, name, input,
scene, qml_warnings, waited_s), equal or each difference with its listed reason.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
for p in (str(APP), str(APP / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import v6_screens as V  # noqa: E402

# ------------------------------------------------------------------ the contract's sentences, verbatim
LIMITS_NOTE = "Planner estimates; limits on 32 GB PCs are not measured yet."
START_NOTE = "The Beta's stated first start; not measured on this build."
SMALL_CARD_MESSAGE = ("GPU {n} has {gb} GB of graphics memory, so it works in smaller pieces. Results can differ slightly "
                      "and take longer. The time is not measured on such cards yet.")
FIRST_START_S = 180
AUTO_BALANCED_MAX_GB = 24
CLASSIC = {"id": "classic", "label": "Classic engine"}
# the cards the shipped time factors were measured on (service/ui_facts.py MEASURED_CARDS in WP1's branch)
MEASURED_CARDS = ("NVIDIA GeForce RTX 5090",)
RAM_CLASSES_GB = (16, 32, 48, 64, 96, 128)

# ------------------------------------------------------------------ the machines
MACHINES = {
    "128gb": {"ram_gb": 127.37, "cap": 122.2, "cards": [("NVIDIA GeForce RTX 5090", 32.0), ("NVIDIA GeForce RTX 5090", 32.0)]},
    "64gb": {"ram_gb": 61.56, "cap": 59.0, "cards": [("NVIDIA GeForce RTX 5090", 31.84)]},
    "32gb": {"ram_gb": 31.8, "cap": 29.3, "cards": [("NVIDIA GeForce RTX 4070 Ti SUPER", 16.0)]},
    "12gbcard": {"ram_gb": 61.56, "cap": 59.0, "cards": [("NVIDIA GeForce RTX 3060", 12.0)]},
}


def copy(x):
    return json.loads(json.dumps(x))


def ram_class_gb(ram_gb):
    return next((c for c in RAM_CLASSES_GB if float(ram_gb) <= c + 1e-9), None)


def profile_facts(p):
    """What the service adds to a card's memory profile (/health engine.memory.profiles[i]): time_factor, measured, and
    the card-named message only when the profile changes the output (service/ui_facts.py profile_facts, WP1)."""
    measured = p.get("name") == "reference" and str(p.get("gpu_name") or "").strip() in MEASURED_CARDS
    msg = None
    if p.get("changes_output"):
        msg = SMALL_CARD_MESSAGE.format(n=int(p.get("gpu") or 0) + 1, gb="%.0f" % float(p.get("total_vram_gb") or 0))
    return {"time_factor": 1.0 if measured else None, "measured": bool(measured), "message": msg}


def machine_profiles(machine):
    """The enabled cards' memory profiles as the service's memory_info builds them, with the contract's facts."""
    from service import memory_policy
    out = []
    for g, (name, total) in enumerate(MACHINES[machine]["cards"]):
        p = dict(gpu=g, gpu_name=name, total_vram_gb=total, driver_version=None, warnings=[],
                 **memory_policy.choose_profile(total, "auto").to_dict())
        p.update(profile_facts(p))
        out.append(p)
    return out


def limits(machine):
    from engine import planner
    m = MACHINES[machine]
    from service import ui_facts         # the service's own answer (L1: the class's Large-image figure, v6b:integrate)
    return ui_facts.limits(m["ram_gb"], m["cap"])


def contract_health(h, machine, profiles=None):
    """A /health answer with the contract's additions (2.2) for a machine. Profiles already in the answer keep their own
    fields; the facts are added beside them."""
    h = copy(h)
    from engine import controls
    h["limits"] = limits(machine)
    h["output"] = {"colour": "srgb", "converts_profiles": True, "processing_bits": 8, "sidecar": True,
                   "name": {"stem_suffix": "_cu{F}x", "mode_suffix": {"standard": "", "fast": "_bolt", "turbo": "_turbo"}, "taken": "_{n}"}}
    e = h.setdefault("engine", {})
    e["standard"] = {"available": True, "reason": None, "looks": list(controls.PRESET_ORDER), "max_factor": max(controls.SCALES),
                     "scales": list(controls.SCALES)}
    e["start"] = {"first_start": False, "first_start_s": FIRST_START_S, "measured": False, "note": START_NOTE}
    e["arrangement"] = {"kind": "two", "default_engine": "classic", "engines": [dict(CLASSIC), {"id": "large-image", "label": "Large-image engine"}], "measured": False}
    e["speed_port"] = {"on": False, "balanced": False, "multi": False}
    e["ram_cap_gb"] = MACHINES[machine]["cap"]
    mem = e.setdefault("memory", {"requested": "auto", "profiles": []})
    mem["auto_balanced_max_gb"] = AUTO_BALANCED_MAX_GB
    if profiles is not None:
        mem["profiles"] = copy(profiles)
    else:
        cards = MACHINES[machine]["cards"]
        rows = []
        for p in mem.get("profiles") or []:
            g = int(p.get("gpu") or 0)
            name, total = cards[g] if g < len(cards) else cards[-1]
            p = dict(p)
            p.setdefault("gpu_name", name)
            p.setdefault("total_vram_gb", total)
            p.setdefault("changes_output", p.get("name") != "reference")
            p.update(profile_facts(p))
            rows.append(p)
        mem["profiles"] = rows
    return h


def contract_scales(scales, w, h, cap, profiles):
    """/api/inputs scales[s] with `ram_limited` (always present) and `warnings` [{code, gpus, measured, message}]:
    ram_limited (the plan's own note) and one small_card per card whose profile changes the output; a refused scale
    carries neither (service/ui_facts.py scale_facts, WP1)."""
    from service import media
    out = copy(scales)
    for s, sc in out.items():
        plan = media.make_plan(w, h, int(s), cap)
        ok = bool(sc.get("ok"))
        limited = bool(ok and getattr(plan, "ram_limited", False))
        warnings = []
        if limited:
            warnings.append({"code": "ram_limited", "gpus": [], "measured": False, "message": ((sc.get("text") or {}).get("notes") or [None])[0]})
        if ok:
            for p in profiles or []:
                if p.get("changes_output"):
                    warnings.append({"code": "small_card", "gpus": [int(p.get("gpu") or 0)], "measured": False, "message": p.get("message")})
        sc["ram_limited"] = limited
        sc["warnings"] = warnings
    return out


def profiles_128gb():
    return [dict(gpu=g, name="reference", gpu_name=n, total_vram_gb=t, changes_output=False, **profile_facts(
        {"name": "reference", "gpu_name": n})) for g, (n, t) in enumerate(MACHINES["128gb"]["cards"])]


_ORIG = {}


def install():
    """Patch tools/v6_screens.py's builders in this process (never its file): every state then carries the contract."""
    if _ORIG:
        return
    _ORIG.update(health=V.health, media_record=V.media_record, item=V.item)

    def health(*a, **kw):
        return contract_health(_ORIG["health"](*a, **kw), "128gb")

    def media_record(i, name, w, h):
        rec = _ORIG["media_record"](i, name, w, h)
        rec["scales"] = contract_scales(rec["scales"], w, h, V.RAM_CAP_GB, profiles_128gb())
        return rec

    def item(*a, **kw):
        it = _ORIG["item"](*a, **kw)
        it["engine"] = dict(CLASSIC)
        return it

    V.health, V.media_record, V.item = health, media_record, item


# ------------------------------------------------------------------ the consumer machines (their own planner figures)
def machine_cards_split(machine):
    return {"standard": 1, "fast": 1} if len(MACHINES[machine]["cards"]) < 2 else dict(V.SINGLE_CARDS)


def machine_scales(w, h, machine):
    from service import engine_options, media
    m = MACHINES[machine]
    cards = machine_cards_split(machine)
    sc = media.scales_for(w, h, m["cap"], lambda mins, p: engine_options.finish_info(mins, False, True, plan=p, cards=cards))
    return contract_scales(copy(sc), w, h, m["cap"], machine_profiles(machine))


def machine_media_record(i, name, w, h, machine):
    rec = (_ORIG.get("media_record") or V.media_record)(i, name, w, h)
    rec["scales"] = machine_scales(w, h, machine)
    return rec


def machine_health(machine, paused=None, vram=None):
    from service import engine_options
    cards = MACHINES[machine]["cards"]
    free = vram or [round(t * 0.96, 1) for _n, t in cards]
    workers = [{"gpu": g, "name": n, "state": "idle", "vram_free_gb": free[g], "cards": [g], "starts": 1} for g, (n, _t) in enumerate(cards)]
    h = (_ORIG.get("health") or V.health)(workers=workers, paused=paused)
    split = engine_options.split_info(True, list(range(len(cards))), [{"index": g, "mem_free_gb": free[g]} for g in range(len(cards))], proven=True)
    h["engine"]["split"] = split
    h["engine"]["memory"] = {"requested": "auto", "profiles": machine_profiles(machine)}
    return contract_health(h, machine, profiles=machine_profiles(machine))


def machine_settings(machine):
    s = copy(V.base([])["settings"])
    s["available_gpus"] = [{"index": g, "name": n, "mem_total_gb": t} for g, (n, t) in enumerate(MACHINES[machine]["cards"])]
    s["split"] = len(MACHINES[machine]["cards"]) > 1
    return s


def machine_base(machine, rows, **health_kw):
    """V.base for a machine: rows are (index, name, w, h); the index picks the demo picture (v6_screens.make_media)."""
    f = V.base([])
    f["health"] = machine_health(machine, **health_kw)
    f["inputs"] = {"items": [machine_media_record(i, n, w, h, machine) for i, n, w, h in rows]}
    f["settings"] = machine_settings(machine)
    return f


def machine_item(i, name, w, h, state, machine, **kw):
    from service import media
    it = (_ORIG.get("item") or V.item)(i, name, w, h, state, **kw)
    plan = media.make_plan(w, h, kw.get("scale", 2), MACHINES[machine]["cap"]).to_dict()
    it["plan"] = plan
    if kw.get("stages") is None:
        it["stages"] = max(1, len(plan.get("stages") or []))
    it["engine"] = dict(CLASSIC)
    return it


def machine_minutes(w, h, machine, scale=2):
    sc = machine_scales(w, h, machine)[str(scale)]
    f = (sc.get("finish") or {}).get("standard")
    return f["minutes"] if f else None


def running_64gb():
    """A batch running on the 64 GB PC with one RTX 5090: GPU 1 on the first image, two done, the rest queued."""
    mc = "64gb"
    rows = [(i, n, w, h) for i, (n, w, h) in enumerate(V.IMAGES)]
    f = machine_base(mc, rows)
    items, t = [], 19 * 60 + 50
    for i, n, w, h in rows:
        if i == 0:
            items.append(machine_item(i, n, w, h, "running", mc, progress=0.42, cards=[0], eta=1100, started="2026-11-20T22:31:00"))
        elif i in (1, 2):
            t1 = t + int(machine_minutes(w, h, mc) or 30) + 2
            items.append(machine_item(i, n, w, h, "done", mc, progress=1, cards=[0], started="2026-11-20T%02d:%02d:00" % (t // 60, t % 60),
                                      finished="2026-11-20T%02d:%02d:00" % (t1 // 60 % 24, t1 % 60),
                                      output=V.folder_of(n).replace("Renders", "Enhanced") + "\\" + V.out_name(n)))
            t = t1 + 1
        else:
            items.append(machine_item(i, n, w, h, "queued", mc))
    f["jobs"]["jobs"] = [V.job("j0000000008a", "2026-11-20T19:49:00", items)]
    f["health"]["engine"]["workers"][0].update(state="working", job_id="j0000000008a", item_id="i001", media_id=V.mid(0))
    f["live"] = {"items": [{"job_id": "j0000000008a", "item_id": "i001", "media_id": V.mid(0), "pass": "detail", "pass_index": 2, "passes": 2,
                            "canvas_url": "/api/jobs/j0000000008a/items/i001/live.jpg?seq=21", "rects": [{"x": 0.42, "y": 0.28, "w": 0.18, "h": 0.3}]}]}
    f["scene"] = {"viewed": V.mid(0), "checked": [V.mid(0)], "batch": {"ids": [V.mid(i) for i in range(12)], "started": "2026-11-20T19:49:00"}}
    return f


# the gallery views at sizes whose 4x plans fit a 64 GB PC in two parts (cap 59.0: planner, 26 Nov)
PAUSED_ROWS = [(4, V.IMAGES[4][0], 1500, 1000), (5, V.IMAGES[5][0], 1500, 1000), (6, V.IMAGES[6][0], 1200, 1500),
               (7, V.IMAGES[7][0], 1600, 1000), (8, V.IMAGES[8][0], 1600, 1000)]


def paused_12gbcard():
    """Paused on the 64 GB PC with a 12 GB RTX 3060 (the service's answer, B-E5): the image on the card held after the
    first of its two parts, the rest queued, every 4x plan the planner's own at the 64 GB cap."""
    from service import media
    mc = "12gbcard"
    jid = "j0000000009a"
    f = machine_base(mc, PAUSED_ROWS)
    items = []
    for k, (i, n, w, h) in enumerate(PAUSED_ROWS):
        if k == 0:
            plan = media.make_plan(w, h, 4, MACHINES[mc]["cap"])
            mins = [s.minutes for s in plan.stages]
            share = round(sum(mins[:1]) / (sum(mins) or 1) * 0.99, 3)
            it = machine_item(i, n, w, h, "stopped", mc, scale=4, progress=share, cards=[], started="2026-11-20T22:02:00",
                              message="Paused after pass 1 of 2")
        else:
            it = machine_item(i, n, w, h, "queued", mc, scale=4)
        it["id"] = "i%03d" % (k + 1)
        items.append(it)
    f["jobs"]["jobs"] = [V.job(jid, "2026-11-20T22:00:00", items)]
    f["health"] = machine_health(mc, paused={"paused": True, "since": "2026-11-20T22:38:00", "after": "pass",
                                             "images": [{"job_id": jid, "item_id": "i001"}]})
    f["item_settings"] = {V.mid(i): {"scale": 4} for i, _n, _w, _h in PAUSED_ROWS}
    f["scene"] = {"viewed": V.mid(4), "checked": [V.mid(4)], "batch": {"ids": [V.mid(i) for i, _n, _w, _h in PAUSED_ROWS], "started": "2026-11-20T22:00:00"}}
    return f


# ------------------------------------------------------------------ the states
REGRESSION = ["S04-running", "S05-finished", "X-paused", "X-pausing", "S11-out-of-memory", "S11-row-menu", "X-two-jobs-running",
              "X-halo-stored-unlisted", "S12-reconnecting", "X-one-card-failed"]
NEW = ["X-early-running-64gb", "X-early-paused-12gbcard"]


def states():
    """tools/v6_screens.py's states (built by its patched builders) and WP3's two new ones."""
    install()
    S = _orig_states()
    S["X-early-running-64gb"] = (running_64gb(), [{}], "The 64 GB PC with one RTX 5090 (cap 59.0, the planner's own plans): GPU 1 on the first image, two done, the rest queued")
    S["X-early-paused-12gbcard"] = (paused_12gbcard(), [{"suffix": ""}, {"suffix": "commit-tip", "input": [{"hover": "commit"}, {"wait": 1.4}]}],
                                    "The 64 GB PC with a 12 GB RTX 3060, paused: the image on the card held after part 1 of 2 (4x, the planner's two parts at cap 59.0), the rest queued; the commit's reason hovered")
    return S


_orig_states = V.states


SKIP = {"captured", "commit", "name", "input", "scene", "qml_warnings", "waited_s"}
# (state glob, report path prefix, why): differences that are this package's own additions to data the report dumps,
# never words on screen: the estimate digest's new keys
REPORT_ONLY = [("estimate.warnings", "the estimate digest's new warnings (2.5); a report key, not drawn"),
               ("estimate.modes.", "the estimate digest's new per-mode warnings (2.5); a report key, not drawn")]
# (old, new, why) for each word this package changes on screen: none
COPY_CHANGES = []


def strings(d, path=""):
    out = {}
    if isinstance(d, dict):
        for k, v in d.items():
            if k in SKIP:
                continue
            out.update(strings(v, f"{path}.{k}" if path else k))
    elif isinstance(d, list):
        for i, v in enumerate(d):
            out.update(strings(v, f"{path}[{i}]"))
    elif isinstance(d, str):
        out[path] = d
    return out


def report_only(path):
    for prefix, why in REPORT_ONLY:
        if path.startswith(prefix) and (prefix != "estimate.modes." or ".warnings" in path):
            return why
    return None


def compare(out: Path, refdir: Path, names=None):
    lines = ["# WORDS: WP3's captures against the reference screens", "",
             "Each capture's report (.json beside its picture) against the reference's for the same state, size and scale: every string",
             "value walked recursively, leaving out " + ", ".join(sorted(SKIP)) + ". A difference is listed with its reason",
             "(a copy change of this package, or a report-only key this package adds); any other difference is UNLISTED.", ""]
    unlisted = 0
    reports = sorted(p for p in out.glob("*.json") if p.parent == out)
    for rep in reports:
        state = rep.stem
        if names and not any(state.startswith(n + "-") for n in names):
            continue
        twin = refdir / rep.name
        if not twin.exists():
            lines.append(f"- {rep.name}: new state, no reference capture")
            continue
        a = strings(json.loads(twin.read_text(encoding="utf-8")))
        b = strings(json.loads(rep.read_text(encoding="utf-8")))
        diffs = []
        for k in sorted(set(a) | set(b)):
            if a.get(k) == b.get(k):
                continue
            why = report_only(k) or next((c[2] for c in COPY_CHANGES if a.get(k) == c[0] and b.get(k) == c[1]), None)
            if why is None:
                unlisted += 1
            diffs.append(f"  - `{k}`: reference {json.dumps(a.get(k), ensure_ascii=False)} -> now {json.dumps(b.get(k), ensure_ascii=False)}"
                         f" ({why or 'UNLISTED'})")
        lines.append(f"- {rep.name}: " + ("equal" if not diffs else f"{len(diffs)} difference(s)"))
        lines += diffs
    lines += ["", f"Unlisted differences: {unlisted}", ""]
    (out / "WORDS.md").write_text("\n".join(lines), encoding="utf-8")
    return unlisted


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "words":
        import argparse
        ap = argparse.ArgumentParser(description="Compare WP3's capture reports with the reference's")
        ap.add_argument("out", type=Path)
        ap.add_argument("--refdir", type=Path, required=True)
        ap.add_argument("--states", default="")
        a = ap.parse_args(argv[1:])
        n = compare(a.out.resolve(), a.refdir.resolve(), [s for s in a.states.split(",") if s])
        print(f"WORDS.md written; unlisted differences: {n}")
        return 1 if n else 0
    V.states = states
    return V.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
