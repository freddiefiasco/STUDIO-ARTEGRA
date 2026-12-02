"""Capture every v6 screen state from the real host, offscreen, on demo fixtures.

    python tools/v6_screens.py OUT --renders A.jpg,B.jpg,C.jpg[,D.jpg] [--scales 1.0,1.25,1.5] [--states S02,S04]
                               [--fontdir DIR] [--sizes 1920x1080,1280x800]

For each state this writes a fixture (recorded service answers in the service's own shapes, with invented studio file
names) and a capture plan into OUT/fixtures/, then runs ``host.app --demo --state-fixture F --capture P`` once per scale
(QT_SCALE_FACTOR) and size, so every size's input starts from the fixture as loaded, offscreen, at below-normal priority, with a font folder that holds no font (only the bundled
Instrument Sans can draw: the G7 proxy) unless --fontdir is given. No engine runs and no graphics card is used: the
fixture answers for the engine. The pictures are the renders passed in (never stored in the source), scaled into
OUT/media/. Each capture is OUT/<state>-<W>x<H>-<scale>.png with the window's zone report beside it (.json), and
OUT/INDEX.md lists them all, each line made from that picture's own report (never written by hand).

Version 2:
- every image's per-scale plan is the service's own (service/media.py scales_for with the ported planner and
- times are asked of the recording by the window like any answer: ui/qml/screens/Service.qml answers /api/estimate by
  the service's rule for exactly the images asked about (no fixed estimate in a fixture);
- states are reached through real input where a person reaches them: a shot's "input" clicks the row's "⋯", right-
  clicks a row, clicks the cost band's "⋯", a menu title, a mode row, hovers a control, presses keys (host/capture.py);
- Pausing, Paused, tight memory and a failed full-detail region are recorded service answers, not drawing flags; no
  fixture carries a time left: the window computes it from the service's answers and the fixture's clock (10:40 pm,
  so a running batch's finish crosses midnight). The flags that remain (the engine lost and restarting, setup and
  repair progress, What's new, Uninstall, a dragged table share, a pasted contrast palette) are named in the
  screens README with the test that proves each live path.
"""
from __future__ import annotations

import argparse
import json
import re
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))
CLOCK = "2026-11-20T22:40:00"            # 10:40 pm, so a running batch's computed finish crosses midnight
DRIVE = "P" + ":\\"                       # an invented project drive, built so no drive path is written in the source
SYSTEM = "C" + ":\\"                      # the system drive, built the same way
PROJECT = DRIVE + "Projects\\Sample01 House\\Renders"
FOLDERS = {"Sample01": DRIVE + "Projects\\Sample01 House\\Renders", "Sample02": DRIVE + "Projects\\Sample02 Gallery\\Renders",
           "Sample03": DRIVE + "Projects\\Sample03 Restaurant\\Renders", "Sample04": DRIVE + "Projects\\Sample04 Street\\Renders"}
RAM_CAP_GB = 122.2
SINGLE_CARDS = {"standard": 2, "fast": 1}

IMAGES = [  # invented studio names, real render sizes
    ("Sample01_2026_House_VIS_View-01_REV-D.jpg", 3840, 2400), ("Sample01_2026_House_VIS_View-02_REV-D.jpg", 3840, 2399),
    ("Sample01_2026_House_VIS_Aerial-01_REV-D.jpg", 3598, 2399), ("Sample01_2026_House_VIS_Aerial-02_REV-E.jpg", 4096, 2816),
    # v5: each name says what its render shows (the gallery interior, the garden, the planted street)
    ("Sample02_Gallery_Int_V03.jpg", 3000, 2000), ("Sample02_Gallery_Int_V02.jpg", 3000, 2000), ("Sample02_Gallery_Int_V01.jpg", 2400, 3000),
    ("Sample02_Gallery_Int_V04.jpg", 3500, 2188), ("Sample02_Stair_Int_V01.jpg", 3500, 2188),
    ("Sample03_VIS_Restaurant.jpg", 4000, 2500), ("Sample04_Street_V02.png", 3840, 2160),
    ("Sample04_Street_V01.png", 2800, 3500)]
# which of the four renders each name shows, so a name matches its picture (v3 showed one seated figure as a
# streetscape, an entry at dusk and a Sample House view): 0 the house with the car, 1 the houses with
# planting, 2 the gallery interior, 3 the seated figure. v6: one building per project: Sample01 House is the
# house with the car in four views, Sample02 Gallery the gallery interiors, Sample04 Street the planted
# street; each later view of a render is its own crop (make_media), so no two views are one picture
RENDER_OF = [0, 0, 0, 0, 2, 2, 2, 2, 2, 3, 1, 1]
# where a later view of the same render is cropped from (its centre, as a share of the render), 80 % of its size
VIEW_CROPS = [(0.5, 0.5), (0.3, 0.42), (0.7, 0.58), (0.4, 0.66), (0.62, 0.36)]
# the critic's stress names for v5, with the sizes of IMAGES at the same place; the rest are IMAGES' own names, and
# each name says what its render shows (a house exterior for the Japanese name, the gallery for Sample02)
STRESS_NAMES = ["Sample01_2026_House_Ground-Floor_Living-Dining-Kitchen_Option-B_Client-Markup_VIS_View-01_REV-D_FINAL_v2.jpg",
                "Sample01_2026_House_Ground-Floor_Living-Dining-Kitchen_Option-B_Client-Markup_VIS_View-01_REV-E_FINAL_v2.jpg",
                "Caf\u00e9 R\u00e9sidence \u2013 fa\u00e7ade nord (copie 2).jpg", "\u6771\u4eac_\u4f4f\u5b85_\u5916\u89b3_v3.png", "a.png",
                "Sample02 Gallery Int V03 with spaces and a very long descriptive suffix for the client.jpg", "Sample02_Gallery_Int_V01.jpg",
                "Sample02_Gallery_Int_V04.jpg", "Sample02_Stair_Int_V01.jpg", "Sample03_VIS_Restaurant.jpg", "Sample04_Street_V02.png",
                "Sample04_Street_V01.png"]
# The stress states hold an accented and a Japanese name: they draw with the system's fonts beside the bundled one, as
# Windows falls back to its own Japanese face (an empty font folder drew the Japanese name as empty boxes); every
# other state draws with the bundled Instrument Sans alone (the G7 proxy)
SYSTEM_FONT_STATES = {"X-stress-names", "X-stress-dialog"}


def fontdir_for(name, empty):
    return str(Path(os.environ.get("SystemRoot") or SYSTEM + "Windows") / "Fonts") if name in SYSTEM_FONT_STATES else empty


# the recorded GitHub answer each update state is checked against (tests/fixtures/github-releases); the rest find Beta 2
UPDATE_FIXTURES = {"X-update-current": "as-of-2026-11-17.json", "X-update-failed": "malformed.json"}
LOOKS = {"Light": (10, 80, 15), "Default": (50, 60, 35), "Strong": (60, 56, 45), "Heavy": (68, 53, 55), "Extreme": (77, 48, 65)}


def below_normal():
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)


def mid(i):
    return "m%012x" % (0xa1b2c3d40000 + i)


# ---------------------------------------------------------------------------------------------- the lane's contract
LIMITS_NOTE = "Planner estimates; limits on 32 GB PCs are not measured yet."
START_NOTE = "The Beta's stated first start; not measured on this build."
CARD_MESSAGE = ("GPU {n} has {gb} GB of graphics memory, so it works in smaller pieces. Results can differ slightly and take "
                "longer. The time is not measured on such cards yet.")
AUTO_BALANCED_MAX_GB = 24          # service/memory_policy.py choose_profile: sequential windows on cards up to 24 GiB
HALO_CAVEAT_FROM = 4               # the halo record: may lighten the sides of thin dark lines from 4x
# cards are (name, total GB) as /api/settings available_gpus gives them
MACHINES = {
    "128gb": {"ram_gb": 127.37, "ram_cap_gb": RAM_CAP_GB, "ram_class_gb": 128,
           "cards": [("NVIDIA GeForce RTX 5090", 32.0), ("NVIDIA GeForce RTX 5090", 32.0)]},
    "64gb": {"ram_gb": 61.56, "ram_cap_gb": 59.0, "ram_class_gb": 64, "cards": [("NVIDIA GeForce RTX 5090", 31.84)]},
    "32gb": {"ram_gb": 31.8, "ram_cap_gb": 29.3, "ram_class_gb": 32, "cards": [("NVIDIA GeForce RTX 4070 Ti SUPER", 16.0)]},
    "12gbcard": {"ram_gb": 61.56, "ram_cap_gb": 59.0, "ram_class_gb": 64, "cards": [("NVIDIA GeForce RTX 3060", 12.0)]},
}


def fast_max_mp():
    """Bolt's size figure (/health engine.fast.max_mp): the largest input whose 2x stage renders at the supersample its
    proof rendered within the planner's render cap (engine/planner.py RENDER_CAP_MP over (2 x 2)^2: about 9.4 MP)."""
    from engine import fast_recipe, planner
    return round(planner.RENDER_CAP_MP / (fast_recipe.MAX_FACTOR * max(fast_recipe.SUPERSAMPLES)) ** 2, 1)


def single_cards(machine="128gb"):
    return {"standard": len(MACHINES[machine]["cards"]), "fast": 1}


MEASURED_CARDS = ("NVIDIA GeForce RTX 5090",)


def memory_profiles(machine="128gb"):
    """/health engine.memory.profiles as the service builds them (runner.memory_info with memory_policy), plus the
    ui_facts.profile_facts gives them) and, for a card whose profile changes the output, its message (plan 2.2)."""
    from service import memory_policy
    out = []
    for i, (name, gb) in enumerate(MACHINES[machine]["cards"]):
        p = dict(gpu=i, gpu_name=name, total_vram_gb=gb, driver_version=None, warnings=[],
                 **memory_policy.choose_profile(gb, "auto").to_dict())
        measured = p["name"] == "reference" and name in MEASURED_CARDS
        p.update(time_factor=1.0 if measured else None, measured=measured,
                 message=CARD_MESSAGE.format(n=i + 1, gb=int(round(gb))) if p["changes_output"] else None)
        out.append(p)
    return out


ITEM_ENGINE = {"id": "classic", "label": "Classic engine"}     # a job item's engine (plan 2.3; WP1's ui_facts.item_engine)


def pass_starts(plan):
    """/api/live items' pass_starts (plan 2.3, a seam the window does not read in this lane): where each pass starts as a
    share of the image's progress, by WP1's rule (ui_facts.pass_starts: the passes' minutes, times 0.99)."""
    mins = [float((st or {}).get("minutes") or 0) for st in (plan or {}).get("stages") or []]
    total = sum(mins) or 1.0
    return [round(sum(mins[:k]) / total * 0.99, 4) for k in range(len(mins))]


def with_live_facts(fixture):
    """Each /api/live item gains pass_starts from its job item's plan, as the service sends it (plan 2.3)."""
    plans = {(j["id"], it["id"]): it.get("plan") for j in (fixture.get("jobs") or {}).get("jobs") or [] for it in j.get("items") or []}
    for li in (fixture.get("live") or {}).get("items") or []:
        li.setdefault("pass_starts", pass_starts(plans.get((li.get("job_id"), li.get("item_id")))))
    return fixture


_PLANS = {}


def scales(w, h, machine="128gb"):
    """The service's own per-scale answer for an image (/api/inputs scales), from the ported planner at the machine's
    memory cap, with the lane's ram_limited and warnings (plan 2.3; kept as the service sends them where it does)."""
    if (w, h, machine) not in _PLANS:
        from service import engine_options, media
        cap, cards = MACHINES[machine]["ram_cap_gb"], single_cards(machine)
        profiles = memory_profiles(machine)
        finish = lambda m, p: engine_options.finish_info(m, False, True, plan=p, cards=cards)
        # the service's own scale facts with this machine's cards (runner.media.cards_fn), as /api/inputs sends them
        out = media.scales_for(w, h, cap, finish, cards=profiles)
        small = [p for p in profiles if p["changes_output"]]
        for f, sc in out.items():
            sc.setdefault("ram_limited", bool(sc["ok"] and getattr(media.make_plan(w, h, int(f), cap), "ram_limited", False)))
            if "warnings" not in sc:
                warn = []
                if sc["ok"] and sc["ram_limited"]:
                    warn.append({"code": "ram_limited", "gpus": [], "measured": False, "message": (sc["text"].get("notes") or [""])[0]})
                if sc["ok"]:
                    warn += [{"code": "small_card", "gpus": [p["gpu"]], "measured": False, "message": p["message"]} for p in small]
                sc["warnings"] = warn
        _PLANS[(w, h, machine)] = out
    return json.loads(json.dumps(_PLANS[(w, h, machine)]))


def minutes(w, h, scale, mode="standard"):
    sc = scales(w, h)[str(scale)]
    f = (sc.get("finish") or {}).get(mode)
    return f["minutes"] if f else None


def health(turbo=False, fast="ready", workers=None, paused=None, failed_card=None, vram=(30.8, 31.1), machine="128gb"):
    m = MACHINES[machine]
    if workers:
        w = workers
    elif machine == "128gb":
        w = [{"gpu": 0, "name": "NVIDIA GeForce RTX 5090", "state": "idle", "vram_free_gb": vram[0], "cards": [0], "starts": 1},
             {"gpu": 1, "name": "NVIDIA GeForce RTX 5090", "state": "idle", "vram_free_gb": vram[1], "cards": [1], "starts": 1}]
    else:
        w = [{"gpu": i, "name": n, "state": "idle", "vram_free_gb": round(gb - 0.9, 1), "cards": [i], "starts": 1}
             for i, (n, gb) in enumerate(m["cards"])]
    if failed_card is not None:
        w[failed_card] = dict(w[failed_card], state="failed", problem="GPU %d could not start." % (failed_card + 1), starts=0,
                              start_failures=3, retrying=True, retry_limit=None, retry_in_s=120)
    f = {"available": fast == "ready", "reason": None if fast == "ready" else fast, "looks": ["Light", "Default"], "max_factor": 2,
         "max_mp": fast_max_mp()}
    t = ({"available": True, "reason": None, "looks": ["Default"], "max_factor": 2, "max_mp": None} if turbo
         else {"available": False, "reason": "not_proven", "message": "Turbo is not available in this build.", "max_mp": None})
    if machine == "128gb":
        split = {"available": True, "proven": True, "on": True, "setting": True, "floor_gb": 19.0, "reason": None,
                 "cards": [{"gpu": c["gpu"], "vram_free_gb": c.get("vram_free_gb"),
                            "above_floor": (c.get("vram_free_gb") or 99) >= 19.0} for c in w]}
    else:
        from service import engine_options
        split = engine_options.split_info(True, [c["gpu"] for c in w],
                                          [{"index": c["gpu"], "mem_free_gb": c.get("vram_free_gb")} for c in w], proven=True)
    from engine import controls, planner
    def _limits(m):
        from service import ui_facts     # the service's own answer (L1: the class's Large-image figure, v6b:integrate)
        return ui_facts.limits(m["ram_gb"], m["ram_cap_gb"])
    return {"ok": True, "contract": "creative-upscaler-service-v1", "fake_engine": True, "checking": False,
            "limits": _limits(m),
            "engine": {"ready": True, "mode": "fake", "workers": w, "fast": f, "turbo": t, "faster": {"available": False},
                       "standard": {"available": True, "reason": None, "looks": list(controls.PRESET_ORDER),
                                    "max_factor": max(controls.SCALES), "scales": list(controls.SCALES)},
                       "start": {"first_start": False, "first_start_s": 180, "measured": False, "note": START_NOTE},
                       "paused": paused or {"paused": False, "since": None, "images": [], "after": "pass"},
                       "memory": {"requested": "auto", "auto_balanced_max_gb": AUTO_BALANCED_MAX_GB, "profiles": memory_profiles(machine)},
                       "split": split,
                       "arrangement": {"kind": "two", "default_engine": "classic",
                                       "engines": [{"id": "classic", "label": "Classic engine"}, {"id": "large-image", "label": "Large-image engine"}], "measured": False}},
            "output": {"colour": "srgb", "converts_profiles": True, "processing_bits": 8, "sidecar": True,
                       "name": {"stem_suffix": "_cu{F}x", "mode_suffix": {"standard": "", "fast": "_bolt", "turbo": "_turbo"},
                                "taken": "_{n}"}},
            "problems": []}


def folder_of(name):
    return FOLDERS.get(name[:len("Sample01")], PROJECT)      # a name's project code, as the sample names begin


def media_record(i, name, w, h, machine="128gb"):
    return {"id": mid(i), "name": name, "path": folder_of(name) + "\\" + name, "width": w, "height": h,
            "megapixels": round(w * h / 1e6, 2), "format": "JPEG" if name.endswith(".jpg") else "PNG", "bit_depth": 8,
            "alpha": False, "icc": "srgb", "thumb_url": "/api/media/%s/thumb" % mid(i), "proxy_url": "/api/media/%s/proxy" % mid(i),
            "scales": scales(w, h, machine)}


def effective(scale=2, look="Default", mode="standard", seed="20261102"):
    c, r, s = LOOKS[look]
    return {"preset": look, "base_preset": look, "creativity": c, "resemblance": r, "restoration": s, "scale": scale,
            "protect": ["people", "furniture", "vehicles", "windows"], "seed": seed, "prompt_extra": "", "output_format": "png8", "mode": mode}


_ITEM_PLANS = {}


def item_plan(w, h, scale, machine="128gb"):
    """The plan the service stores on a job's item (service/runner.py: plan.to_dict()), from the ported planner: its
    parts and each part's minutes, so a fixture's part count and the bar's tick are the service's, never set by hand
    (v5's paused rows were 2x images, one part, held 'after pass 1 of 2'). It keeps ram_limited
    when the planner lightened a stage for the machine's memory (engine/planner.py)."""
    if (w, h, scale, machine) not in _ITEM_PLANS:
        from service import media
        _ITEM_PLANS[(w, h, scale, machine)] = media.make_plan(w, h, scale, MACHINES[machine]["ram_cap_gb"]).to_dict()
    return json.loads(json.dumps(_ITEM_PLANS[(w, h, scale, machine)]))


def item(i, name, w, h, state, *, scale=2, look="Default", mode="standard", progress=0.0, cards=None, stage=0, stages=None, eta=None,
         started=None, finished=None, error=None, output=None, message=""):
    plan = item_plan(w, h, scale)
    it = {"id": "i%03d" % (i + 1), "media_id": mid(i), "name": name, "size": [w, h], "state": state, "stage": stage,
          "stages": stages if stages is not None else max(1, len(plan.get("stages") or [])),
          "progress": progress, "eta_s": eta, "message": message, "error": error, "output": output,
          "plan": plan, "effective": effective(scale, look, mode), "engine": dict(ITEM_ENGINE),
          "run": {"mode": mode, "cards": cards or []}, "timings": {}}
    if started:
        it["timings"]["started"] = started
    if finished:
        it["timings"]["finished"] = finished
    return it


# the engine's exception for each kind of failure a recording shows, as the engine reports it (service/fake_comfy.py)
ENGINE_EXCEPTIONS = {"gpu_oom": ("torch.OutOfMemoryError", "CUDA out of memory. Tried to allocate 2.00 GiB"),
                     "ram_oom": ("MemoryError", "Unable to allocate 1.47 GiB for an array with shape (8000, 6600, 3)"),
                     "engine": ("RuntimeError", "The engine failed")}


def service_error(kind="gpu_oom", scale=2, cards=None, machine="128gb", log_ref="app-20261120.jsonl#4411", part=0, parts=1):
    """A failed item's error as the service records it (service/runner.py: error {text, log_ref, code};
    recording's failure words are the service's, never typed. cards: a worker's cards when it holds several."""
    from service.runner import Runner
    ex = ENGINE_EXCEPTIONS[kind]
    status = {"status_str": "error", "messages": [["execution_error", {"exception_type": ex[0], "exception_message": ex[1]}]]}
    cap = MACHINES[machine]["ram_cap_gb"]

    class _Settings:
        @staticmethod
        def get():
            return {"ram_cap_gb": cap}

    class _Runner:
        settings = _Settings()

    code, text = Runner._engine_error(_Runner(), status, part, parts, scale, cards=cards)
    return {"text": text, "log_ref": log_ref, "code": code}


def job(jid, created, items, state="running"):
    return {"id": jid, "created": created, "state": state, "items": items, "summary": {}}


def out_name(name, scale=2, mode="standard"):
    stem = name.rsplit(".", 1)[0]
    return stem + "_cu%dx%s.png" % (scale, {"standard": "", "fast": "_bolt", "turbo": "_turbo"}[mode])


def base(state_imgs=None, machine="128gb", **kw):
    imgs = state_imgs if state_imgs is not None else IMAGES
    on = {} if machine == "128gb" else {"machine": machine}
    gpus = [{"index": i, "name": n, "mem_total_gb": gb} for i, (n, gb) in enumerate(MACHINES[machine]["cards"])]
    settings = {"notify": True, "hold_sleep": True, "match_earlier": False, "split": True, "memory_profile": "auto", "available_gpus": gpus}
    if machine != "128gb":
        settings["ram_cap_gb"] = MACHINES[machine]["ram_cap_gb"]
    return {"health": health(**kw, **on), "inputs": {"items": [media_record(i, n, w, h, **on) for i, (n, w, h) in enumerate(imgs)]},
            "jobs": {"jobs": []}, "live": {"items": []}, "clock": CLOCK, "output_dir": DRIVE + "Projects\\Sample01 House\\Enhanced",
            "settings": settings,
            "scene": {}, "platform": {"clock24": False},
            # the parameter and the finish node are v6b:integrate's), so the switch is live in the pictures; X-halo-
            # unavailable draws today's service, which does not list it. Its caveat's scale is the listing's (plan 2.3)
            "controls": {"halo_reduction": {"key": "halo_reduction", "label": "Halo Reduction (beta)", "default": False,
                                            "caveat_from_factor": HALO_CAVEAT_FROM}},
            "presets_folder": DRIVE + "Studio\\Artegra Enhancer\\Presets",
            "disk_use": {"models_folder": SYSTEM + "ProgramData\\Artegra Enhancer\\models", "models_bytes": 14_100_000_000,
                         "state_folder": SYSTEM + "ProgramData\\Artegra Enhancer\\state", "state_bytes": 212_000_000}}


def copy(f):
    return json.loads(json.dumps(f))


def running_fixture(mode="standard"):
    """S04: two working rows (GPU 1 viewed in pass 2 of 2), two done, the rest queued; the finish crosses midnight."""
    f = base()
    items = []
    for i, (n, w, h) in enumerate(IMAGES):
        if i in (0, 1):
            items.append(item(i, n, w, h, "running", mode=mode, progress=0.64 if i == 0 else 0.31, cards=[i], eta=900 if i == 0 else 1500,
                              started="2026-11-20T22:31:00"))
        elif i in (2, 3):
            items.append(item(i, n, w, h, "done", progress=1, cards=[i - 2], started="2026-11-20T21:50:00", finished="2026-11-20T22:28:00",
                              output=folder_of(n).replace("Renders", "Enhanced") + "\\" + out_name(n)))
        else:
            items.append(item(i, n, w, h, "queued", mode=mode))
    f["jobs"]["jobs"] = [job("j0000000002a", "2026-11-20T21:49:00", items)]
    f["health"]["engine"]["workers"][0].update(state="working", job_id="j0000000002a", item_id="i001", media_id=mid(0))
    f["health"]["engine"]["workers"][1].update(state="working", job_id="j0000000002a", item_id="i002", media_id=mid(1))
    f["live"] = {"items": [{"job_id": "j0000000002a", "item_id": "i001", "media_id": mid(0), "pass": "detail", "pass_index": 2, "passes": 2,
                            "canvas_url": "/api/jobs/j0000000002a/items/i001/live.jpg?seq=27", "rects": [{"x": 0.42, "y": 0.28, "w": 0.18, "h": 0.3}]},
                           # v5: the other running image's live answer too, as the service gives one for each;
                           # v6: at 31 % it is still in its first pass, building structure
                           {"job_id": "j0000000002a", "item_id": "i002", "media_id": mid(1), "pass": "structure", "pass_index": 1, "passes": 2,
                            "canvas_url": "/api/jobs/j0000000002a/items/i002/live.jpg?seq=14", "rects": [{"x": 0.2, "y": 0.4, "w": 0.2, "h": 0.25}]}]}
    f["scene"] = {"viewed": mid(0), "checked": [mid(0)], "batch": {"ids": [mid(i) for i in range(12)], "started": "2026-11-20T21:49:00"}}
    return f


def versions_fixture(n_versions=2):
    """One image with versions stacked under it: a Bolt draft, the Redux final and, for Compare, a Redux 4x final."""
    f = base()
    im0 = IMAGES[0]
    enh = folder_of(im0[0]).replace("Renders", "Enhanced")
    jobs = [job("j0000000001a", "2026-11-20T17:02:00", [item(0, *im0, "done", mode="fast", progress=1, cards=[0], started="2026-11-20T17:02:10",
                                                              finished="2026-11-20T17:11:40", output=enh + "\\Drafts\\" + out_name(im0[0], 2, "fast"))], "done"),
            job("j0000000001b", "2026-11-20T17:20:00", [item(0, *im0, "done", progress=1, cards=[0], started="2026-11-20T17:20:05",
                                                              finished="2026-11-20T17:38:12", output=enh + "\\" + out_name(im0[0]))], "done")]
    if n_versions >= 3:
        # a third version with a stronger Look, the case Compare is for: which Look to deliver
        jobs.append(job("j0000000001c", "2026-11-20T17:45:00", [item(0, *im0, "done", look="Strong", progress=1, cards=[0, 1], started="2026-11-20T17:45:05",
                                                                     finished="2026-11-20T18:04:30", output=enh + "\\" + out_name(im0[0]).replace(".png", "_2.png"))], "done"))
    f["jobs"]["jobs"] = jobs
    f["scene"] = {"checked": [mid(0)], "viewed": mid(0)}
    # each version's own demo result (the capture maps them onto the media as "result@job/item")
    f["version_results"] = {mid(0): {"j0000000001a/i001": "result_soft", "j0000000001b/i001": "result", "j0000000001c/i001": "result_strong"}}
    return f


def states():
    """state name -> (fixture, [shots], note); a shot is a scene dict, with "input" (real input steps) and "suffix"."""
    S = {}
    S["S01-empty"] = (dict(base([]), scene={"engineLine": "The engine is starting. The first start takes about 3 min. You can add images now."}),
                      [{}], "Import page: drop target, Add images and Add a folder, formats, the engine's start line, Recent folders and Guides")
    S["S02-images-added"] = (base(), [{}], "12 renders, two cards: each row its own plan, the mode list with the service's times, cost band and commit")
    S["S03-compare"] = (versions_fixture(2), [{"viewMode": "side", "zoom": 1, "cx": 0.46, "cy": 0.52}],
                        "One image, Side by side at 100 %, versions stacked, Made with, its actions pinned, commit disabled with its reason")
    S["S04-running"] = (running_fixture(), [{}], "Running: preview chip, stage and bar in the status row, every working row's bar, time left with a day, Pause")
    f = running_fixture()
    f["scene"]["checked"] = [mid(i) for i in range(12)]
    S["S04-running-editing"] = (f, [{"suffix": ""}, {"suffix": "commit-tip", "input": [{"hover": "commit"}, {"wait": 1.4}]}],
                                "Running with every image checked: the panel edits the queued ones and its Upscale title says so; the disabled commit's reason on hover")
    # S05 finished: 11 done, 1 failed
    f = base()
    items = []
    for i, (n, w, h) in enumerate(IMAGES):
        if i == 9:
            err = service_error("gpu_oom", scale=2)
            items.append(item(i, n, w, h, "failed", progress=0.64, cards=[1], started="2026-11-20T21:30:00", finished="2026-11-20T21:52:00",
                              error=err, message=err["text"]))
        else:
            t0 = 19 * 60 + 41 + (i // 2) * 34
            t1 = t0 + int(minutes(w, h, 2)) + 2
            items.append(item(i, n, w, h, "done", progress=1, cards=[i % 2], started="2026-11-20T%02d:%02d:00" % (t0 // 60, t0 % 60),
                              finished="2026-11-20T%02d:%02d:00" % (t1 // 60 % 24, t1 % 60), output=folder_of(n).replace("Renders", "Enhanced") + "\\" + out_name(n)))
    f["jobs"]["jobs"] = [job("j0000000003a", "2026-11-20T19:41:00", items, "done")]
    f["scene"] = {"checked": [], "viewed": mid(0), "batch": {"ids": [mid(i) for i in range(12)], "started": "2026-11-20T19:41:00",
                                                             "summary": {"done": 11, "failed": 1, "finished": "2026-11-20T23:12:00", "tookS": 12660}}}
    f["clock"] = "2026-11-20T23:14:00"
    S["S05-finished"] = (f, [{}], "Batch finished: the outcome first in the status row, Show failed, Save copies, saved-as notes and open-folder icons")
    S["S07-save-copies"] = (f, [{"input": [{"key": "A", "mods": ["Ctrl"]}, {"click": "menuTitle:0"}, {"click": "menuItem:4"}, {"rest": True}, {"wait": 0.6}]}], "Save copies of finished results: format, quality and long edge, colour, folder, what is added to each name")
    S["S06-upscale-dialog"] = (base(), [{"input": [{"click": "commit"}, {"rest": True}, {"wait": 0.6}]}], "Upscale dialog: the queue (images from four folders, said in Save to), exact names, sizes, modes and times")
    # v5: with images from several folders, Save to's menu holds the one output folder and a folder named Enhanced
    # in each image's folder, which the dialog opens on
    S["S06-upscale-save-to"] = (base(), [{"input": [{"click": "commit"}, {"rest": True}, {"wait": 0.6}, {"click": "upscale_saveTo"}, {"rest": True}, {"wait": 0.5}]}],
                                "Upscale dialog, Save to open: the one output folder, or a folder named Enhanced in each image's folder (chosen, since the images come from four folders)")
    # S06 with drafts queued and a name already taken (_2)
    f = versions_fixture(2)
    # image 1's later run was stopped before it started, so it is ready again; its Bolt draft's name is taken
    f["jobs"]["jobs"].append(job("j0000000001d", "2026-11-20T18:40:00", [item(0, *IMAGES[0], "cancelled", mode="fast")], "cancelled"))
    # v6: three images of one folder, so their drafts go where the earlier draft is, and its name is taken there
    # (v5 checked an Sample02 image too: saved beside each folder, the draft's folder held no such name, and '_2' was false)
    f["item_settings"] = {mid(i): {"mode": "fast", "scale": 2, "look": "Default"} for i in (0, 1, 2)}
    f["scene"] = {"checked": [mid(0), mid(1), mid(2)], "viewed": mid(1)}
    S["S06-upscale-drafts"] = (f, [{"input": [{"click": "commit"}, {"rest": True}, {"wait": 0.6}]}], "Upscale dialog with three Bolt drafts: their Drafts folder named, a taken name shown with its next free number (_2)")
    # v4 (P2-1): finals and drafts in one queue, each said with its own folder
    f = base()
    f["item_settings"] = {mid(i): {"mode": "fast", "scale": 2, "look": "Default"} for i in (0, 1, 4)}
    f["scene"] = {"checked": [mid(i) for i in range(9)], "viewed": mid(0)}
    S["S06-upscale-mixed"] = (f, [{"input": [{"click": "commit"}, {"rest": True}, {"wait": 0.6}]}],
                              "Upscale dialog with 6 finals and 3 Bolt drafts: Save to names both folders")
    # Preferences opened with Ctrl+, and each page chosen by a click on its row in the page tree
    prefs_pages = ["General", "New images", "Output", "Upscaling", "Graphics", "Shortcuts", "Maintenance", "About"]
    S["S08-preferences"] = (base(), [{"page": p, "input": [{"key": "Comma", "mods": ["Ctrl"]}, {"wait": 0.6},
                                                           {"click": "pageRow:%d" % prefs_pages.index(p)}, {"rest": True}, {"wait": 0.4}]}
                                     for k, p in enumerate(("Graphics", "General", "New images", "Output", "Upscaling", "Shortcuts", "Maintenance", "About"))],
                            "Preferences, all eight pages (the Graphics page first, as S08 draws it)")
    setup = {"picture": "media/setup.jpg", "beforePicture": "media/setup-before.jpg"}
    f = base([])
    f["scene"] = {"setup": dict(setup, stage=0, progress=0, fraction="")}
    S["S09-setup-licence"] = (f, [{}], "First-run setup, the licence step: its own controls under it, no bar and no Pause")
    f = base([])
    f["scene"] = {"setup": dict(setup, stage=1, progress=0.44, fraction="6.2 of 14.1 GB, about 9 min left", accepted=True)}
    S["S09-setup"] = (f, [{}], "First-run setup, downloading: the real fraction and bar, Pause, Repair installation at the foot")
    f = base([])
    f["scene"] = {"setup": dict(setup, stage=2, progress=0.6, fraction="Checking the files, 9 of 15", accepted=True)}
    S["S09-setup-check"] = (f, [{}], "First-run setup, checking the files and starting the engine (nothing to pause)")
    S["S10-update"] = (base(), [{"input": [{"click": "menuTitle:3"}, {"click": "menuItem:7"}, {"rest": True}, {"wait": 1.0}]}], "Update available after Help > Check for updates: the header's Update and the dialog")
    S["X-update-current"] = (base(), [{"input": [{"click": "menuTitle:3"}, {"click": "menuItem:7"}, {"rest": True}, {"wait": 1.0}]}], "Check for updates when this is the newest release")
    S["X-update-failed"] = (base(), [{"input": [{"click": "menuTitle:3"}, {"click": "menuItem:7"}, {"rest": True}, {"wait": 1.0}]}], "Check for updates when GitHub's answer can't be read")
    # S11: out of memory on the viewed image; the others carry on
    f = base()
    items = []
    for i, (n, w, h) in enumerate(IMAGES):
        if i == 0:
            err = service_error("gpu_oom", scale=4, part=0, parts=2)
            items.append(item(i, n, w, h, "failed", scale=4, progress=0.64, cards=[1], started="2026-11-20T22:31:00", finished="2026-11-20T22:37:00",
                              error=err, message=err["text"]))
        elif i == 1:
            items.append(item(i, n, w, h, "running", progress=0.42, cards=[0], eta=1200, started="2026-11-20T22:32:00"))
        else:
            items.append(item(i, n, w, h, "queued"))
    f["jobs"]["jobs"] = [job("j0000000004a", "2026-11-20T22:30:00", items)]
    f["health"]["engine"]["workers"][0].update(state="working", job_id="j0000000004a", item_id="i002", media_id=mid(1))
    # v6: the running image's live answer, as the service gives one for every running image
    f["live"] = {"items": [{"job_id": "j0000000004a", "item_id": "i002", "media_id": mid(1), "pass": "detail", "pass_index": 2, "passes": 2,
                            "canvas_url": "/api/jobs/j0000000004a/items/i002/live.jpg?seq=19", "rects": [{"x": 0.3, "y": 0.35, "w": 0.2, "h": 0.25}]}]}
    f["scene"] = {"viewed": mid(0), "checked": [mid(0)], "batch": {"ids": [mid(i) for i in range(12)], "started": "2026-11-20T22:30:00"}}
    S["S11-out-of-memory"] = (f, [{}], "Out of graphics memory on the viewed image: the sentence and its recoveries in place, the batch carrying on")
    S["S11-row-menu"] = (f, [{"input": [{"click": "rowMore:0"}]}], "The failed row's menu, opened by its own button: the recoveries by cause")
    S["S11-row-menu-right"] = (f, [{"input": [{"rclick": "row:2", "at": [0.55, 0.5]}]}], "A queued row's menu, opened by a right-click on the row, at the pointer")
    # S12: the engine stopped, restarting
    f = base()
    # the two images the engine held when it stopped, each at its own point (v3, P14: v2 drew both at 31 %)
    items = [item(i, n, w, h, "interrupted" if i < 2 else "queued", progress=(0.31, 0.58)[i] if i < 2 else 0) for i, (n, w, h) in enumerate(IMAGES[:10])]
    f["jobs"]["jobs"] = [job("j0000000005a", "2026-11-20T22:30:00", items)]
    f["scene"] = {"lostEngine": True, "restartAttempt": 2, "viewed": mid(0), "batch": {"ids": [mid(i) for i in range(10)], "started": "2026-11-20T22:30:00"}}
    S["S12-engine-stopped"] = (f, [{}], "Engine stopped: restarting it (attempt 2 of 3), rows will resume, the workspace kept")
    f2 = copy(f)
    f2["scene"].update(engineGaveUp=True, restartAttempt=3)
    S["S12-engine-gave-up"] = (f2, [{}], "Engine stopped after three attempts: Restart engine, Save support details, Open logs")
    f3 = copy(f)
    f3["scene"].update(restartAttempt=0, reconnecting=True, lostSeconds=4)
    S["S12-reconnecting"] = (f3, [{}], "Reconnecting to the engine: rows wait, the commit queues")
    # S13: Bolt for four checked images, one too large for Bolt (the service's own refusal)
    f = base()
    chosen = [0, 1, 4, 9]
    # the stored limit word is the session's own (Session.limitWord) with the service's figure (/health engine.fast.max_mp)
    f["item_settings"] = {mid(i): {"mode": "fast" if i != 9 else "standard", "scale": 2, "look": "Default",
                                   "limit": "Over %g MP: runs in Redux" % fast_max_mp() if i == 9 else "",
                                   "limitSentence": "Too large for Bolt, so it runs in Redux." if i == 9 else ""} for i in chosen}
    f["scene"] = {"checked": [mid(i) for i in chosen], "viewed": mid(0)}
    S["S13-mode-settings"] = (f, [{"input": [{"click": "modeRow_fast"}, {"rest": True}, {"wait": 0.5}]}], "Bolt's settings open in place: disabled cells with reasons, Fine-tuning kept, one content line, the limit in the cost band")
    S["S13-mode-list-limit"] = (f, [{}], "The mode list when a limit bites: each row's time is the service's for these four images, limits included")
    S["S13-look-open"] = (f, [{"input": [{"click": "modeRow_fast"}, {"rest": True}, {"wait": 0.5}, {"hover": "lookCell:2"}, {"wait": 1.2}]}],
                          "Bolt's Look: all five Looks in sight, Strong, Heavy and Extreme drawn unavailable, the reason on hovering Strong")
    # v6 (the anti-slop judge's unjudged item): an available Look hovered shows what it does
    fr_hint = base()
    fr_hint["scene"] = {"checked": [mid(i) for i in (0, 1, 2)], "viewed": mid(0)}
    S["X-look-hint"] = (fr_hint, [{"input": [{"click": "modeRow_standard"}, {"rest": True}, {"wait": 0.5}, {"hover": "lookCell:0"}, {"wait": 1.2}]}],
                        "Redux's Look: Light hovered says what it does")
    fs = base()
    fs["scene"] = {"checked": [mid(i) for i in chosen], "viewed": mid(0)}
    S["S13-redux-same"] = (fs, [{"input": [{"click": "modeRow_standard"}, {"rest": True}, {"wait": 0.5}]}], "The same four images in Redux: every row at the same top as in Bolt (G6)")
    fr = base()
    fr["scene"] = {"checked": [mid(i) for i in (0, 1, 2)], "viewed": mid(0)}
    S["S13-redux-settings"] = (fr, [{"input": [{"click": "modeRow_standard"}, {"rest": True}, {"wait": 0.5}]}], "Redux's settings: the Look, Fine-tuning's sliders live, Protect, Variation and description")
    S["S14-protect"] = (base(), [{"input": [{"click": "modeRow_standard"}, {"rest": True}, {"wait": 0.4}, {"click": "editAreas"}, {"rest": True}, {"wait": 1.0}]}], "Protect workspace: areas named in full, the tint at 25 % with a 1 px edge, its opacity, Done")
    # more states the direction names
    # v4: a 16-bit format chosen in the Upscale dialog and in Save copies, each with its bit-depth line
    S["S06-upscale-16bit"] = (base(), [{"input": [{"click": "commit"}, {"rest": True}, {"wait": 0.6}, {"click": "upscale_format"}, {"click": "menuItem:2"}, {"rest": True}, {"wait": 0.5}]}],
                              "Upscale dialog with TIFF 16-bit chosen: the line says the file is 16-bit, processed in 8-bit")
    S["S07-save-copies-16bit"] = (S["S05-finished"][0], [{"input": [{"key": "A", "mods": ["Ctrl"]}, {"click": "menuTitle:0"}, {"click": "menuItem:4"}, {"rest": True}, {"wait": 0.6},
                                                                   {"click": "copies_format", "at": [0.64, 0.75]}, {"rest": True}, {"wait": 0.5}]}],
                                  "Save copies with TIFF 16-bit chosen: the results are 8-bit, so a 16-bit copy holds 8-bit detail")
    # v4 (P2-3, W7): the presets' own dialogs, a guide, the settings' fold, a Custom Look, Protect off, hover
    S["X-save-preset"] = (base(), [{"input": [{"click": "menuTitle:1"}, {"hover": "menuItem:7"}, {"wait": 0.6}, {"click": "submenuItem:5"}, {"rest": True}, {"wait": 0.6}]}],
                          "Edit > Presets > Save as preset…: the name, what the preset keeps, where it is saved")
    S["X-manage-presets"] = (base(), [{"input": [{"click": "menuTitle:1"}, {"hover": "menuItem:7"}, {"wait": 0.6}, {"click": "submenuItem:6"}, {"rest": True}, {"wait": 0.6}]}],
                             "Edit > Presets > Manage presets…: the studio presets to duplicate, the person's own to remove (with Undo), the folder")
    S["X-guide"] = (base(), [{"input": [{"click": "menuTitle:3"}, {"click": "menuItem:0"}, {"rest": True}, {"wait": 0.6}]}],
                    "Help > Quick guide: Choosing a Look, in plain paragraphs true of this build")
    fr2 = base()
    fr2["scene"] = {"checked": [mid(i) for i in (0, 1, 2)], "viewed": mid(0)}
    S["S13-variation-open"] = (fr2, [{"input": [{"click": "modeRow_standard"}, {"rest": True}, {"wait": 0.5}, {"click": "panel_variationRow"}, {"rest": True}, {"wait": 0.5}]}],
                               "Redux's settings with Variation and description open: the number and the words added")
    S["X-custom-look"] = (fr2, [{"input": [{"click": "modeRow_standard"}, {"rest": True}, {"wait": 0.5}, {"click": "panel_slider_creativity", "at": [0.86, 0.82]}, {"rest": True}, {"wait": 0.5}]}],
                          "A slider moved for three images: the Look reads Custom and says why")
    S["X-protect-off"] = (fr2, [{"input": [{"click": "modeRow_standard"}, {"rest": True}, {"wait": 0.5}, {"click": "panel_protect"}, {"rest": True}, {"wait": 0.5}]}],
                          "Protect switched off for three images: every area may change")
    S["X-hover"] = (base(), [{"suffix": "mode", "input": [{"hover": "modeRow_fast"}, {"wait": 1.2}]}, {"suffix": "row", "input": [{"hover": "row:2"}, {"wait": 1.2}]}],
                    "Hover: a mode row (its body and tooltip) and a table row (its body)")
    S["X-turbo"] = (base(turbo=True), [{}], "Turbo present (demo fixture only): three mode rows, Turbo's time a placeholder until the service gives one")
    fc = versions_fixture(3)
    fc["chosen_versions"] = {mid(0): "j0000000001b/i001"}
    S["X-compare-versions"] = (fc, [{"zoom": 0.5, "cx": 0.74, "cy": 0.55, "input": [{"click": "compareButton"}, {"wait": 1.0}]}],
                               "Compare versions from the status row's button: Before and three versions in a 2 x 2 grid at 100 %, synced, the table hidden, the active pane outlined, the chosen version marked")
    fcb4 = versions_fixture(3)
    fcb4["chosen_versions"] = {mid(0): "j0000000001b/i001"}
    S["X-compare-before"] = (fcb4, [{"zoom": 0.5, "cx": 0.74, "cy": 0.55, "input": [{"click": "compareButton"}, {"wait": 1.0}, {"click": "pane:0"}, {"rest": True}, {"wait": 0.6}]}],
                             "Compare, then a click on the Before pane: the outline and the record move together; the record shows the source's facts")
    S["X-bolt-checking"] = (base(fast="checking"), [{}], "Bolt's files being checked: its row waits and cannot be chosen")
    # v4: every launch: the restored workspace at once, the engine starting in the status row, the
    # commit live and saying it waits for the engine; and the first start, with its expected time
    f = base()
    f["health"]["engine"]["ready"] = False
    f["health"]["checking"] = True             # the service is still checking the engine (/health checking)
    for w_ in f["health"]["engine"]["workers"]:
        w_["state"] = "starting"
    f["scene"] = {"restored": 12, "startingSeconds": 42, "viewed": mid(0)}
    S["X-launch-restored"] = (f, [{"suffix": ""}, {"suffix": "commit-tip", "input": [{"hover": "commit"}, {"wait": 1.4}]}],
                              "Launch: the restored workspace at once, Restored 12 images, the engine starting with its seconds, the commit live with Waits for the engine")
    f = copy(f)
    f["scene"] = {"startingSeconds": 42, "firstStart": True, "viewed": mid(0)}
    S["X-launch-first"] = (f, [{}], "The first start with images added before the engine is ready: its expected time in the status row")
    f = base()
    f["health"] = health(failed_card=0)
    items = [item(i, n, w, h, "running" if i == 1 else "queued", progress=0.5 if i == 1 else 0, cards=[1] if i == 1 else None, eta=1300 if i == 1 else None)
             for i, (n, w, h) in enumerate(IMAGES)]
    f["jobs"]["jobs"] = [job("j0000000006a", "2026-11-20T22:30:00", items)]
    f["health"]["engine"]["workers"][1].update(state="working", job_id="j0000000006a", item_id="i002", media_id=mid(1))
    # v6: the running image's live answer
    f["live"] = {"items": [{"job_id": "j0000000006a", "item_id": "i002", "media_id": mid(1), "pass": "detail", "pass_index": 2, "passes": 2,
                            "canvas_url": "/api/jobs/j0000000006a/items/i002/live.jpg?seq=22", "rects": [{"x": 0.4, "y": 0.3, "w": 0.2, "h": 0.25}]}]}
    f["scene"] = {"viewed": mid(1), "batch": {"ids": [mid(i) for i in range(12)], "started": "2026-11-20T22:30:00"}}
    S["X-one-card-failed"] = (f, [{}], "One card could not start: that card's words, the other carries on")
    # v4 (P1-1): the same card off before a run, so every time before a run is said for the one card that works
    f = base()
    f["health"] = health(failed_card=0)
    S["X-one-card-ready"] = (f, [{"suffix": ""}, {"suffix": "dialog", "input": [{"click": "commit"}, {"rest": True}, {"wait": 0.6}]}],
                             "GPU 1 could not start before a run: the mode rows, the cost band and the Upscale dialog say the time on GPU 2 alone")
    # v4: a batch of two settings groups is two jobs; the queue runs across them in the service's one order, the places
    # count across both and the clocks follow (the schedule's order; the time gate's two-job case)
    f = base()
    # v5: the running items carry their start time and a live pass, as the service reports them
    a_items = [item(i, *IMAGES[i], "running" if i == 0 else "queued", progress=0.58 if i == 0 else 0, cards=[0] if i == 0 else None,
                    eta=900 if i == 0 else None, started="2026-11-20T22:31:00" if i == 0 else None) for i in range(4)]
    b_items = [item(i, *IMAGES[i], "running" if i == 4 else "queued", mode="fast", progress=0.2 if i == 4 else 0, cards=[1] if i == 4 else None,
                    eta=500 if i == 4 else None, started="2026-11-20T22:34:00" if i == 4 else None) for i in range(4, 8)]
    for k, it in enumerate(b_items):
        it["id"] = "i%03d" % (k + 1)
    f["jobs"]["jobs"] = [job("j0000000007a", "2026-11-20T22:30:00", a_items), job("j0000000007b", "2026-11-20T22:30:05", b_items)]
    f["health"]["engine"]["workers"][0].update(state="working", job_id="j0000000007a", item_id="i001", media_id=mid(0))
    f["health"]["engine"]["workers"][1].update(state="working", job_id="j0000000007b", item_id="i001", media_id=mid(4))
    f["live"] = {"items": [{"job_id": "j0000000007a", "item_id": "i001", "media_id": mid(0), "pass": "detail", "pass_index": 2, "passes": 2,
                            "canvas_url": "/api/jobs/j0000000007a/items/i001/live.jpg?seq=12", "rects": [{"x": 0.42, "y": 0.28, "w": 0.18, "h": 0.3}]},
                           {"job_id": "j0000000007b", "item_id": "i001", "media_id": mid(4), "pass": "detail", "pass_index": 1, "passes": 1,
                            "canvas_url": "/api/jobs/j0000000007b/items/i001/live.jpg?seq=4", "rects": [{"x": 0.1, "y": 0.5, "w": 0.2, "h": 0.2}]}]}
    f["scene"] = {"viewed": mid(0), "checked": [mid(0)], "batch": {"ids": [mid(i) for i in range(8)], "started": "2026-11-20T22:30:00"}}
    S["X-two-jobs-running"] = (f, [{}], "A batch of two settings groups (Redux and Bolt) runs as two jobs: the places count across both, and every clock follows the service's one queue")
    fp = running_fixture()
    # v6: the two held images are 4x images, made in two parts, held after the first; the service's own message
    for k in range(2):
        n, w, h = IMAGES[k]
        fp["jobs"]["jobs"][0]["items"][k] = item(k, n, w, h, "stopped", scale=4, progress=0.495, cards=[], started="2026-11-20T22:02:00",
                                                 message="Paused after pass 1 of 2")
    fp["health"]["engine"]["paused"] = {"paused": True, "since": "2026-11-20T22:38:00", "after": "pass",
                                        "images": [{"job_id": "j0000000002a", "item_id": "i001"}, {"job_id": "j0000000002a", "item_id": "i002"}]}
    for w_ in fp["health"]["engine"]["workers"]:
        w_.update(state="idle", job_id=None, item_id=None, media_id=None)
    fp["live"] = {"items": []}
    fp["scene"].pop("batch", None)
    fp["scene"]["batch"] = {"ids": [mid(i) for i in range(12)], "started": "2026-11-20T21:49:00"}
    # v5: the disabled commit's reason while paused, hovered, as well as at rest
    S["X-paused"] = (fp, [{"suffix": ""}, {"suffix": "commit-tip", "input": [{"hover": "commit"}, {"wait": 1.4}]}],
                     "Paused (the service's answer): two 4x images held after the first of their two parts say Paused after part 1 of 2 with no bar, the band Paused over the images waiting, Resume; the commit's reason hovered")
    fps = running_fixture()
    fps["health"]["engine"]["paused"] = {"paused": True, "since": "2026-11-20T22:39:00", "after": "pass", "images": []}
    S["X-pausing"] = (fps, [{}], "Pausing (the service's answer: paused, the images on the cards finishing their part)")
    # v6: a 4x image made in two parts, in its first: the words name the part, the bar's tick is where the part
    # ends by the plan's minutes
    f4 = running_fixture()
    n0, w0, h0 = IMAGES[0]
    f4["jobs"]["jobs"][0]["items"][0] = item(0, n0, w0, h0, "running", scale=4, progress=0.31, cards=[0], eta=4200, started="2026-11-20T22:12:00")
    f4["item_settings"] = {mid(0): {"scale": 4}}         # the image was set to 4x before it started, as its job says
    S["X-running-4x"] = (f4, [{}], "A 4x image in the first of its two parts: the status row says Adding detail, part 1 of 2, the bar's tick at the part's end")
    S["X-stop-confirm"] = (running_fixture(), [{"input": [{"click": "batchMenu"}, {"click": "menuItem:2"}, {"rest": True}, {"wait": 0.6}]}], "Stop batch, confirmed (Keep working is focused)")
    S["X-close-prompt"] = (running_fixture(), [{"dialog": "close"}], "Closing while a batch runs: Finish in the background, Stop and close, Keep open")
    # Closing a paused batch, where Finish in the background carries it on
    S["X-close-paused"] = (fp, [{"dialog": "close"}],
                           "Closing while the batch is paused: Finish in the background carries it on; Close keeps it paused and is the first choice")
    S["X-batch-menu"] = (running_fixture(), [{"input": [{"click": "batchMenu"}]}], "The cost band's batch menu, opened by its own button, above it")
    fr = versions_fixture(2)
    fr["region_error"] = "media/region-not-recorded.png"
    S["X-region-failed"] = (fr, [{"viewMode": "single", "zoom": 1, "cx": 0.5, "cy": 0.5, "settle": 1.5}],
                            "100 %: the service's full-detail region did not load; the chip says so, with Try again")
    fm = running_fixture()
    fm["platform"]["clock24"] = True
    S["X-clock-24h"] = (fm, [{}], "The same batch on a 24-hour clock, crossing midnight")
    ft = base(vram=(30.8, 6.2))
    S["X-tight-memory"] = (ft, [{}], "Before a run, GPU 2 reports 6.2 GB free (/health): the band names the scale the images are set to and the card")
    ft4 = base(vram=(30.8, 6.2))
    ft4["item_settings"] = {mid(i): {"scale": 4} for i in range(3)}
    ft4["scene"] = {"checked": [mid(i) for i in range(3)], "viewed": mid(0)}
    S["X-tight-memory-4x"] = (ft4, [{}], "The same at 4x: the band says 4x")
    S["X-menus"] = (base(), [{"suffix": str(k), "input": [{"click": "menuTitle:%d" % k}]} for k in range(4)], "The menu bar's four menus, each opened by its title")
    S["X-presets-menu"] = (base(), [{"input": [{"click": "menuTitle:1"}, {"hover": "menuItem:7"}, {"wait": 0.6}]}],
                           "Edit > Presets: the three studio presets, Save as preset and Manage presets")
    S["X-help-header"] = (base(), [{"input": [{"click": "helpButton"}]}], "The header's Help button opens the Help menu under it")
    S["X-about"] = (base(), [{"input": [{"click": "menuTitle:3"}, {"click": "menuItem:9"}, {"rest": True}, {"wait": 0.6}]}], "About: the wordmark, the name, the version, Check for updates and links")
    S["X-support"] = (base(), [{"input": [{"click": "menuTitle:3"}, {"click": "menuItem:4"}, {"rest": True}, {"wait": 0.6}]}], "Save support details")
    S["X-uninstall"] = (base(), [{"dialog": "uninstall"}], "Uninstall, confirmed (Keep it is focused)")
    S["X-repair"] = (dict(base(), scene={"repair": {"progress": 792 / 1600, "fraction": "Restoring 2 of 14 files, 792 MB of 1.6 GB"}}), [{"dialog": "repair"}],
                     "Repair: the progress card over the workspace, its bar by bytes")
    S["X-whats-new"] = (base(), [{"dialog": "whatsNew"}],
                        "What's new, once after an update: a title, two lines that name the changes, Close (no picture until the release bundles one)")
    ftu = base()
    ftu["scene"] = {"checked": [mid(i) for i in (3, 4, 5)], "viewed": mid(0)}
    S["X-toast-undo"] = (ftu, [{"focus": "row", "row": 3, "input": [{"key": "Delete"}, {"wait": 0.6}]}],
                         "Remove: three checked rows removed with Delete; the toast offers Undo and the count says 9 images")
    S["X-table-collapsed"] = (base(), [{"tableShown": False}], "The table collapsed (Ctrl+L): the picture's largest share")
    S["X-one-image"] = (base(IMAGES[:1]), [{}], "One image added: the table's one row, the picture's share with one image (G2)")
    S["X-idle"] = (base(), [{"suffix": "t0"}, {"suffix": "t60", "input": [{"wait": 60}]}],
                   "The same window 60 s apart with nothing running: G15's idle diff (nothing on screen moves on its own)")
    S["X-panels-hidden"] = (base(), [{"panelsHidden": True}], "Hide panels (F11): the frame stays whole")
    S["X-focus-picture"] = (versions_fixture(2), [{"viewMode": "single", "focus": "canvas"}], "The picture with keyboard focus (F6)")
    fc = base()
    fc["platform"]["system_colours"] = {"window": "#000000", "windowText": "#FFFFFF", "highlight": "#1AEBFF", "highlightText": "#000000",
                                        "buttonFace": "#000000", "buttonText": "#FFFF00", "grayText": "#3FF23F"}
    S["X-contrast-theme"] = (fc, [{}], "A Windows contrast theme's palette (injected, W9; Windows is never changed)")
    S["X-split"] = (versions_fixture(2), [{"viewMode": "split", "zoom": 1, "cx": 0.5, "cy": 0.5}], "Split at 100 %: Before left of the full-height seam")
    # v3: Mixed reached by a person's clicks, never by a fixture's settings: Light chosen for image 2, Strong at 4x
    # for image 3, then images 1 to 3 checked together (a click and two Ctrl+clicks)
    mixed_clicks = [{"click": "row:1"}, {"click": "modeRow_standard"}, {"rest": True}, {"wait": 0.4},
                    {"click": "lookCell:0"}, {"rest": True}, {"wait": 0.3},
                    {"click": "row:2"}, {"wait": 0.3}, {"click": "lookCell:2"}, {"rest": True}, {"wait": 0.3},
                    {"click": "scaleCell:1"}, {"rest": True}, {"wait": 0.3},
                    {"click": "row:2"}, {"click": "row:1", "mods": ["Ctrl"]}, {"click": "row:0", "mods": ["Ctrl"]}, {"rest": True}, {"wait": 0.8}]
    S["X-mixed"] = (base(), [{"input": mixed_clicks}], "Three images given Default, Light and Strong at 4x by clicks, then checked together: Mixed on every slider, the Look and the scale")
    fn = base()
    fn["scene"] = {"checked": [], "viewed": mid(0)}
    S["X-none-checked"] = (fn, [{}], "Nothing checked: the mode list at the same top as with images checked, the scale line saying what to do (G6)")
    fo = base()
    fo["scene"] = {"checked": [mid(0)], "viewed": mid(0)}
    S["X-one-checked"] = (fo, [{}], "One image checked: the mode list's rows at their tops, the scale line's fact for one image (G6)")
    S["X-status-filter"] = (S["S05-finished"][0], [{"input": [{"click": "statusFilter"}]}], "The Status header's filter, with counts")
    fq = base()
    fq["item_settings"] = {mid(3): {"scale": 4}, mid(11): {"scale": 4}}
    fq["scene"] = {"checked": [mid(i) for i in range(12)], "viewed": mid(3)}
    S["X-refused"] = (fq, [{"tableShare": 0.55}], "The table dragged taller: two rows Too large for 4x (the planner's refusal, with Use 2x in their menus); the scale line says which scales fit")
    S["X-refused-menu"] = (fq, [{"tableShare": 0.55, "input": [{"click": "rowMore:3"}, {"wait": 0.4}]}], "A row too large for 4x, its menu opened by its own button: Use 2x, the one-press fix")
    f13 = copy(S["S13-mode-settings"][0])
    S["S13-rows"] = (f13, [{"tableShare": 0.55}], "The table dragged taller in S13: the image too large for Bolt says Runs in Redux on its row")
    fmv = base()
    fmv["item_settings"] = {mid(i): {"scale": 4} for i in (0, 1, 2)}
    fmv["scene"] = {"checked": [mid(i) for i in (0, 1, 2)], "viewed": mid(0)}
    S["X-mode-moved"] = (fmv, [{"input": [{"click": "modeRow_fast"}, {"rest": True}, {"wait": 0.8}]}],
                         "Choosing Bolt for three images at 4x: Scale set to 2x for Bolt, said once with Undo")
    fb = versions_fixture(2)
    fb["jobs"]["jobs"] = fb["jobs"]["jobs"][:1]
    S["X-bolt-draft"] = (fb, [{}], "A Bolt draft's record: Draft, saved in Drafts, with Upscale again in Redux")
    S["X-record-menu"] = (fb, [{"input": [{"click": "panel_recordMore"}, {"wait": 0.4}]}],
                          "A draft's record, its More menu opened by its own button: Use these settings and Upscale again…")
    S["X-bolt-running"] = (running_fixture("fast"), [{}], "A batch running in Bolt: the stage words lead with the mode")
    fcb = base()
    fcb["item_settings"] = {mid(i): {"mode": "fast", "scale": 2, "look": "Default"} for i in (0, 1, 2, 4)}
    fcb["scene"] = {"checked": [mid(i) for i in (0, 1, 2, 4)], "viewed": mid(0)}
    S["X-commit-bolt"] = (fcb, [{}], "Four images in Bolt: the commit names the mode and the factor")
    fa = base()
    fa["activity"] = [{"time": "10:02 pm", "kind": "info", "text": "Added 12 images from 4 folders.", "technical": ""},
                      {"time": "10:05 pm", "kind": "working", "text": "GPU 1 started Sample01_2026_House_VIS_View-01_REV-D.jpg.", "technical": "job j0000000002a item i001"},
                      {"time": "10:05 pm", "kind": "working", "text": "GPU 2 started Sample01_2026_House_VIS_View-02_REV-D.jpg.", "technical": "job j0000000002a item i002"},
                      {"time": "10:21 pm", "kind": "failed", "text": "Failed: Sample01_2026_House_VIS_View-02_REV-D.jpg. " + service_error("gpu_oom")["text"], "technical": "log app-20261120.jsonl#4411"},
                      {"time": "10:28 pm", "kind": "done", "text": "Saved Sample01_2026_House_VIS_Aerial-01_REV-D_cu2x.png.", "technical": ""}]
    S["X-activity"] = (fa, [{"activity": True, "grab": "activity"}], "Help > Activity: the plain timeline in its own window")
    fl = running_fixture()
    items = fl["jobs"]["jobs"][0]["items"]
    items[4].update(state="failed", error=service_error("gpu_oom"), message=service_error("gpu_oom")["text"], cards=[1],
                    timings={"started": "2026-11-20T18:40:00", "finished": "2026-11-20T18:52:00"})
    fl["scene"].update(tableShown=True)
    S["X-compact-list"] = (fl, [{"tableShown": True, "focus": "row", "row": 0}],
                           "The compact two-line list (the owner's 19 Nov note): a busy row with keyboard focus keeps both lines and its bar under the words; a failed row; long names")
    # v5: the stress names: two 110-character names that
    # differ only in the middle (REV-D, REV-E), accented and Japanese names, a one-letter name, spaces, in the table and
    # in the Upscale dialog's queue, so DRAWN-names reads the cut rule on them
    fs = base([(n, w, h) for n, (_n, w, h) in zip(STRESS_NAMES, IMAGES)])
    S["X-stress-names"] = (fs, [{}], "Stress names in the table: the REV-D and REV-E pair of 110 characters, accented and Japanese names, a one-letter name")
    S["X-stress-dialog"] = (fs, [{"input": [{"click": "commit"}, {"rest": True}, {"wait": 0.6}]}],
                            "Stress names in the Upscale dialog's queue: each cut row keeps the word that tells it from the others")
    # v6: a Look chosen by pointer, then the pointer moved to the commit and to a row (the v5 critic's C-look-chosen)
    flc = base()
    flc["scene"] = {"viewed": mid(0), "checked": [mid(0), mid(1), mid(2)]}
    S["X-look-chosen"] = (flc, [{"input": LOOK_CHOSEN_INPUT}],
                          "A Look chosen by pointer, then the pointer moved to the commit and to a row: no tooltip is left without its control")
    # v6: an unavailable menu item hovered (its reason beside the menu), then Esc twice: the first closes the
    # reason (Esc closes a tooltip first), the second the menu (one Esc in the first capture left the menu open)
    S["X-menu-closed-tip"] = (base(), [{"input": [{"click": "menuTitle:1"}, {"hover": "menuItem:0"}, {"wait": 1.2}, {"key": "Escape"}, {"wait": 0.3},
                                                 {"key": "Escape"}, {"wait": 0.8}]}],
                              "Edit's Undo hovered while unavailable, its reason beside the menu, then Esc twice (the reason first, then the menu): nothing is left up")
    # v6: one file name in two folders, and a source that is itself a result in an Enhanced folder (the v5
    # critic's C-same-name), in the Upscale dialog
    fsn = base(IMAGES[:6])
    its = fsn["inputs"]["items"]
    its[4]["name"] = its[0]["name"]
    its[4]["path"] = DRIVE + "Projects\\Sample01 House\\Renders\\Archive\\" + its[0]["name"]
    # the archived View-01 is the Sample House render at its own size, not a gallery interior under its name
    its[4].update(width=its[0]["width"], height=its[0]["height"], megapixels=its[0]["megapixels"], scales=its[0]["scales"])
    fsn["media_alias"] = {mid(4): mid(0)}
    its[5]["name"] = "Sample02_Gallery_Int_V02_cu2x.png"
    its[5]["path"] = DRIVE + "Projects\\Sample02 Gallery\\Enhanced\\Sample02_Gallery_Int_V02_cu2x.png"
    fsn["scene"] = {"viewed": mid(0), "checked": [mid(i) for i in range(6)]}
    # (Mixed); its line in the Upscale dialog; a run made with it, in its record; and today's service, which does not
    # list it, so the switch says why it can't be used
    fh = base()
    fh["item_settings"] = {mid(i): {"haloReduction": True} for i in (0, 1, 2)}
    fh["scene"] = {"checked": [mid(i) for i in (0, 1, 2)], "viewed": mid(0)}
    S["X-halo-on"] = (fh, [{"suffix": ""}, {"suffix": "tip", "input": [{"hover": "panel_halo"}, {"wait": 1.2}]}],
                      "Halo Reduction (beta) on for the three checked images, under the Mode rows; its tooltip hovered")
    fhm = base()
    fhm["item_settings"] = {mid(i): {"haloReduction": True} for i in (0, 1)}
    fhm["scene"] = {"checked": [mid(i) for i in (0, 1, 2, 3)], "viewed": mid(0)}
    S["X-halo-mixed"] = (fhm, [{}], "Halo Reduction (beta) on for two of the four checked images: its line says so")
    S["X-halo-dialog"] = (fh, [{"input": [{"click": "commit"}, {"rest": True}, {"wait": 0.6}]}],
                          "The Upscale dialog with Halo Reduction (beta) on for the three images")
    fhr = versions_fixture(2)
    for j in fhr["jobs"]["jobs"]:
        for it in j["items"]:
            it["effective"]["halo_reduction"] = True
            it["plan"]["halo_fix"] = "edge3f"      # v6 runs the clamp on the Classic engine's last pass (its plan says so)
    fhr["scene"] = {"checked": [], "viewed": mid(0)}
    S["X-halo-record"] = (fhr, [{}], "A result made with Halo Reduction (beta) on: its record says so")
    # v6b:integrate-fix: the record's optional rows, alone and together, on the engines the service names. Under
    # engine took instead names it with the service's reason. On a short panel the optional rows share one line, "Also"
    from engine import executor
    replace = {"kind": "replace", "default_engine": "large-image", "fallback_engine": "classic",
               "engines": [{"id": "large-image", "label": "Large-image engine"}, {"id": "classic", "label": "Classic engine"}],
               "measured": False}

    def classic_instead(why):
        return {"id": "classic", "label": "Classic engine", "fallback": {"code": why, "text": executor.FALLBACKS[why]}}

    def record_of(draft=False, engine=None, arrangement=None, halo=None, lighter=False, matched=False, described="",
                  withheld=None):
        f = versions_fixture(2)
        if draft:
            f["jobs"]["jobs"] = f["jobs"]["jobs"][:1]
        it = f["jobs"]["jobs"][-1]["items"][0]
        if engine is not None:
            it["engine"] = engine
        if arrangement is not None:
            f["health"]["engine"]["arrangement"] = json.loads(json.dumps(arrangement))
        if halo is not None:
            it["effective"]["halo_reduction"] = halo
            if halo and withheld is None:
                it["plan"]["halo_fix"] = "edge3f"      # the plan ran the clamp (v6's classic last pass)
        if withheld is not None:
            # v6b:integrate: the setting was on, the clamp did not fit this computer's memory, the image ran
            # without it, and the item's notes say so (service/runner.py HALO_MEMORY_NOTE, plan.halo_withheld_gb)
            from service import runner as _runner
            it["effective"]["halo_reduction"] = True
            it["plan"].pop("halo_fix", None)
            it["plan"]["halo_withheld_gb"] = withheld
            it["notes"] = list(it.get("notes") or []) + [_runner.HALO_MEMORY_NOTE.format(gb=withheld)]
        if lighter:
            it["plan"]["ram_limited"] = True
        if described:
            it["effective"]["prompt_extra"] = described
        f["settings"]["match_earlier"] = matched
        # the run as the service froze it when it started (v6b:qa-fix-1): a Bolt run never matches earlier results
        # (engine_options.run_info), so the record says it for a Redux run only, whatever Preferences say now
        it["run"] = dict(it.get("run") or {}, frozen=True, match_earlier=bool(matched) and it["effective"].get("mode", "standard") != "fast")
        f["scene"] = {"checked": [], "viewed": mid(0)}
        return f
    large = {"id": "large-image", "label": "Large-image engine"}
    S["X-record-large"] = (record_of(engine=large), [{}], "A Redux final the Large-image engine made (5.0.2's arrangement): its record names the engine")
    S["X-record-large-matched"] = (record_of(engine=large, matched=True), [{}],
                                   "A Large-image run with Match earlier results on: two optional rows, one line on a short panel")
    S["X-record-replace-lighter"] = (record_of(engine=classic_instead("no_class"), arrangement=replace, lighter=True), [{}],
                                     "REPLACE: a lightened Redux final the Classic engine made instead (no machine class), with its reason")
    S["X-record-replace-draft"] = (record_of(draft=True, engine=classic_instead("bolt_not_proven"), arrangement=replace, halo=True, matched=True), [{}],
                                   "REPLACE: a Bolt draft on the Classic engine, Halo Reduction (beta) on, with the draft's three actions (Match earlier results is on in Preferences; a Bolt run never uses it)")
    S["X-record-halo-lighter"] = (record_of(halo=True, lighter=True), [{}], "A lightened run with Halo Reduction (beta) on: two optional rows, no Engine row")
    S["X-record-lighter"] = (record_of(lighter=True), [{}], "A lightened run alone: the lighter setting's words take more than a line")
    S["X-record-halo-withheld"] = (record_of(withheld=61.4), [{}],
                                   "Halo Reduction (beta) asked, but its last pass did not fit this computer's memory: the record says Not applied, with the service's note")
    S["X-record-every-row"] = (record_of(draft=True, engine=classic_instead("bolt_not_proven"), arrangement=replace, halo=True, lighter=True,
                                         matched=True, described="Late afternoon light on the harbour, timber deck and glass balustrade"), [{}],
                               "Every optional row a Bolt draft can have: description, Halo Reduction (beta), lighter setting and engine (a Bolt run never matches earlier results)")
    # v6b:integrate-fix: on a 64 GB PC whose processor no finish table covers yet, a size only 5.0.2's processor
    # check could lift (the service's refusal with its note, as Runner.scale_probe adds it; the scale stays choosable),
    # and an image the service holds while the check runs (its own sentence, with the check's upper bound)
    from service import bxf_probe

    def check_card(f, i, scale=4, minutes=82):
        for it in f["inputs"]["items"]:
            if it["id"] == mid(i):
                sc = it["scales"][str(scale)]
                sc["probe"] = {"code": "probe_needed", "minutes": minutes}
                sc["reason"] = (sc["reason"] or "") + bxf_probe.say(bxf_probe.PROBE_POSSIBLE, minutes)
        return f
    def on_64gb():
        # still fits every call here
        f = base()
        f["health"] = health(machine="64gb")
        for rec in f["inputs"]["items"]:
            rec["scales"] = scales(rec["width"], rec["height"], "64gb")
        f["settings"]["available_gpus"] = [{"index": i, "name": n, "mem_total_gb": gb} for i, (n, gb) in enumerate(MACHINES["64gb"]["cards"])]
        f["settings"]["ram_cap_gb"] = MACHINES["64gb"]["ram_cap_gb"]
        return f
    fk = check_card(on_64gb(), 7)
    fk["item_settings"] = {mid(7): {"scale": 4}}
    fk["scene"] = {"checked": [mid(4), mid(7)], "viewed": mid(7)}
    S["X-check-size"] = (fk, [{"suffix": "", "tableShare": 0.55}, {"suffix": "row-tip", "tableShare": 0.55, "input": [{"hover": "row:7"}, {"wait": 1.4}]}],
                         "A 64 GB PC before its processor check: 4x of a 3500 x 2188 render is refused, and the service says the check may lift it")
    fh2 = check_card(on_64gb(), 7)
    fh2["item_settings"] = {mid(7): {"scale": 4}}
    n4, w4, h4 = IMAGES[4]
    fh2["jobs"]["jobs"] = [job("j0000000003a", "2026-11-20T21:49:00",
                               [item(4, n4, w4, h4, "queued", message=bxf_probe.say(bxf_probe.PROBE_HELD, 61))])]
    fh2["scene"] = {"checked": [], "viewed": mid(4)}
    S["X-check-held"] = (fh2, [{"tableShare": 0.55}], "An image queued while the processor check runs: its row and the status row say the service's hold")
    # v6b:integrate-fix: the integration's GPU walks at their W2-ready moment (a render node, one RTX 5090, a warm
    # idle engine after a run): /health engine.workers[0] read 17.08 GB raw free, under the 19 GB floor, and the service's
    # own figure for the next image (engine.split.cards[0], this app's idle engine counted free) 30.7 GB. No low-memory
    # band: the run that followed finished at its planned size (mark M2a)
    fw = on_64gb()
    fw["health"]["engine"]["workers"][0].update(state="idle", vram_free_gb=17.08)
    fw["health"]["engine"]["split"]["cards"] = [{"gpu": 0, "vram_free_gb": 30.7, "above_floor": True}]
    fw["scene"] = {"checked": [mid(4)], "viewed": mid(4)}
    S["X-warm-engine-ready"] = (fw, [{}], "A 5090 whose idle engine is still warm after a run (the GPU walks' W2-ready answer): the next image "
                                          "finds the engine's memory free, so the band says the cost, not low graphics memory")
    fhu = base()
    fhu.pop("controls")
    S["X-halo-unavailable"] = (fhu, [{}], "Today's service, which does not list Halo Reduction (beta): the switch says why it can't be used")
    # settings that carry it on a service that does not list it (from a
    # preset, stored settings restored at launch, or Use these settings): at rest, the band's tooltip, the Upscale dialog
    fhs = base()
    fhs.pop("controls")
    fhs["item_settings"] = {mid(i): {"haloReduction": True} for i in (0, 1, 2)}
    fhs["scene"] = {"checked": [mid(i) for i in (0, 1, 2)], "viewed": mid(0)}
    S["X-halo-stored-unlisted"] = (fhs, [{"suffix": ""}, {"suffix": "band-tip", "input": [{"hover": "costBand"}, {"wait": 1.4}]},
                                         {"suffix": "dialog", "input": [{"click": "commit"}, {"rest": True}, {"wait": 0.6}]}],
                                   "Settings carrying Halo Reduction (beta) on a service that does not list it: every place says it can't run")
    S["X-halo-band-tip"] = (fh, [{"input": [{"hover": "costBand"}, {"wait": 1.4}]}],
                            "Halo Reduction (beta) on for the three checked images: the cost band's tooltip says so")
    S["X-halo-mixed-dialog"] = (fhm, [{"input": [{"click": "commit"}, {"rest": True}, {"wait": 0.6}]}],
                                "The Upscale dialog for a mixed batch: two of the four with Halo Reduction (beta), traced row by row")
    S["X-halo-preset"] = (fh, [{"input": [{"click": "menuTitle:1"}, {"hover": "menuItem:7"}, {"wait": 0.6}, {"click": "submenuItem:5"}, {"rest": True}, {"wait": 0.6}]}],
                          "Save as preset with Halo Reduction (beta) on: the sentence keeps it")
    f4h = base()
    f4h["item_settings"] = {mid(i): {"haloReduction": True, "scale": 4} for i in (4, 5, 6)}
    f4h["scene"] = {"checked": [mid(i) for i in (4, 5, 6)], "viewed": mid(4)}
    S["X-halo-4x"] = (f4h, [{}], "Halo Reduction (beta) on with the checked images at 4x: the row says what it may do at 4x")
    S["X-halo-settings"] = (fh, [{"input": [{"click": "modeRow_standard"}, {"rest": True}, {"wait": 0.5}]}],
                            "Redux's settings opened with Halo Reduction (beta) on: the switch under the mode's header")
    fht = base(turbo=True)
    fht["item_settings"] = {mid(i): {"haloReduction": True} for i in (0, 1, 2)}
    fht["scene"] = {"checked": [mid(i) for i in (0, 1, 2)], "viewed": mid(0)}
    S["X-halo-turbo"] = (fht, [{}], "Turbo's row shown (demo fixture) with Halo Reduction (beta) on: the switch above the cost band")
    fho = base()
    fho["scene"] = {"checked": [mid(i) for i in (0, 1, 2)], "viewed": mid(0)}
    S["X-halo-undo"] = (fho, [{"suffix": "on", "input": [{"click": "panel_halo"}, {"rest": True}, {"wait": 0.5}]},
                              {"suffix": "undone", "input": [{"key": "Z", "mods": ["Ctrl"]}, {"wait": 0.5}]}],
                        "Halo Reduction (beta) turned on by its switch for the three checked images, then Ctrl+Z: one Undo step takes it back")
    # v6: one image alone in the Upscale dialog: its queue row and the footer say one time
    S["X-one-image-dialog"] = (base(IMAGES[:1]), [{"input": [{"click": "commit"}, {"rest": True}, {"wait": 0.6}]}],
                               "One image in the Upscale dialog: its queue row's time and the footer's are one figure")
    S["X-same-name"] = (fsn, [{"input": [{"click": "commit"}, {"rest": True}, {"wait": 0.6}]}],
                        "One file name in two folders and a result upscaled again, in the Upscale dialog: each name as its own folder will give it")
    for fx, _shots, _note in S.values():
        with_live_facts(fx)
    return S


# the Look chosen by pointer (X-look-chosen): its settings opened, the Look's third choice clicked, the pointer moved away
LOOK_CHOSEN_INPUT = [{"click": "modeRow_standard"}, {"rest": True}, {"click": "lookCell:2"}, {"rest": True},
                     {"hover": "commit"}, {"wait": 1.6}, {"hover": "row:2"}, {"wait": 1.6}]
# Every dialog, card and confirmation, for the compact sizes 960 x 540 and 1280 x 672 (below the floor the Upscale
# dialog, Preferences and Save copies ran off the window, and the compact set held no dialog)
COMPACT_DIALOGS = ["S06-upscale-dialog", "S06-upscale-mixed", "S06-upscale-drafts", "S06-upscale-save-to", "S07-save-copies", "S08-preferences",
                   "S09-setup", "S09-setup-check", "S10-update", "X-update-current", "X-update-failed", "X-stop-confirm",
                   "X-close-prompt", "X-uninstall", "X-save-preset", "X-manage-presets", "X-guide", "X-about", "X-support",
                   "X-repair", "X-whats-new", "X-same-name"]


def make_media(renders, out: Path):
    """Scaled copies of the renders: thumb, proxy (before), result (sharper), live (a preview forming), and a stand-in mask."""
    from PIL import Image, ImageDraw, ImageFilter
    import numpy as np
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    seen = {}
    for i, (name, w, h) in enumerate(IMAGES):
        r = RENDER_OF[i] if i < len(RENDER_OF) else i
        src = renders[r % len(renders)]
        key = mid(i)
        view = seen.get(r % len(renders), 0)
        seen[r % len(renders)] = view + 1
        with Image.open(src) as im:
            im = im.convert("RGB")
            if view > 0:
                # a later view of the same render: its own crop, so two views of one building are two pictures
                cx, cy = VIEW_CROPS[view % len(VIEW_CROPS)]
                cw, ch = int(im.width * 0.8), int(im.height * 0.8)
                x0 = min(max(0, int(im.width * cx - cw / 2)), im.width - cw)
                y0 = min(max(0, int(im.height * cy - ch / 2)), im.height - ch)
                im = im.crop((x0, y0, x0 + cw, y0 + ch))
            if h > w:
                cw = int(im.height * w / h)
                im = im.crop(((im.width - cw) // 2, 0, (im.width - cw) // 2 + cw, im.height))
            res = im.copy()
            res.thumbnail((2400, 2400))
            before = res.resize((max(1, res.width // 3), max(1, res.height // 3)), Image.Resampling.BILINEAR).resize(res.size, Image.Resampling.BICUBIC)
            live = before.copy()
            band = int(res.height * 0.58)
            live.paste(res.crop((0, 0, res.width, band)), (0, 0))
            thumb = res.copy()
            thumb.thumbnail((128, 128))
            # a stand-in for the engine's mask (the demo has no segmentation model): the strongly green pixels (the
            # render's car) and, on the first render, its window and its door as boxes on neutral surfaces (glass on a
            # pale wall, a pale door); labelled a stand-in in INDEX.md
            a = np.asarray(res).astype(int)
            green = (a[:, :, 1] - np.maximum(a[:, :, 0], a[:, :, 2]) > 40) & (a[:, :, 1] > 90)
            mask = Image.fromarray((green * 255).astype("uint8"), "L").filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(5))
            if r % len(renders) == 0 and view == 0:
                d = ImageDraw.Draw(mask)
                W, H = mask.size
                d.rectangle([int(W * 0.688), int(H * 0.327), int(W * 0.85), int(H * 0.587)], fill=255)
                d.rectangle([int(W * 0.448), int(H * 0.373), int(W * 0.508), int(H * 0.64)], fill=255)
            p = {}
            pics = [("thumb", thumb), ("proxy", before), ("result", res), ("live", live), ("mask", mask)]
            if i == 0:
                # Compare's versions as three visibly different demo results of one render, the way the modes
                # differ (Bolt's draft softer, Strong with more texture); labelled as demo media in the README
                from PIL import ImageEnhance
                pics.append(("result_soft", res.filter(ImageFilter.GaussianBlur(1.1))))
                pics.append(("result_strong", ImageEnhance.Color(ImageEnhance.Contrast(
                    res.filter(ImageFilter.UnsharpMask(radius=3, percent=220, threshold=1))).enhance(1.12)).enhance(1.1)))
            for kind, pic in pics:
                path = out / (f"{key}-{kind}.png" if kind == "mask" else f"{key}-{kind}.jpg")
                pic.save(path) if kind == "mask" else pic.save(path, quality=90)
                p[kind] = str(path)
            files[key] = p
    with Image.open(renders[0]) as im:
        im = im.convert("RGB")
        im.thumbnail((1200, 1200))
        im.save(out / "setup.jpg", quality=90)
        im.resize((max(1, im.width // 3), max(1, im.height // 3)), Image.Resampling.BILINEAR).resize(im.size, Image.Resampling.BICUBIC).save(out / "setup-before.jpg", quality=90)
    return files


def commit_id():
    # a capture from a file copy of a tree (no .git) is stamped with the commit it was copied from (v4's red-proof
    # pictures carried a blank commit field)
    if os.environ.get("V6_CAPTURE_COMMIT"):
        return os.environ["V6_CAPTURE_COMMIT"] + "+file-copy"
    try:
        rev = subprocess.run(["git", "rev-parse", "--short=8", "HEAD"], cwd=str(APP), capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=str(APP), capture_output=True, text=True).stdout.strip()
        return rev + ("+working-tree" if dirty else "")
    except OSError:
        return ""


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("--renders", required=True)
    ap.add_argument("--scales", default="1.0,1.25")
    ap.add_argument("--sizes", default="1920x1080,1280x800")
    ap.add_argument("--states", default="")
    ap.add_argument("--fontdir", type=Path)
    ap.add_argument("--python", default=sys.executable)
    args = ap.parse_args(argv)
    below_normal()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    renders = [Path(p) for p in args.renders.split(",") if p]
    media = make_media(renders, out / "media")
    all_states = states()
    names = [s for s in (args.states.split(",") if args.states else all_states) if s]
    # "compact-dialogs" names every dialog state of the compact set
    names = [n for s in names for n in (COMPACT_DIALOGS if s == "compact-dialogs" else [s])]
    unknown = [n for n in names if n not in all_states]
    if unknown:
        raise SystemExit("Unknown states: " + ", ".join(unknown))
    sizes = [tuple(int(v) for v in s.split("x")) for s in args.sizes.split(",")]
    empty = tempfile.TemporaryDirectory(prefix="v6-no-fonts-")
    # every launch's state folder lives under one temporary folder, removed when the run ends
    states_root = tempfile.TemporaryDirectory(prefix="v6-screens-state-", ignore_cleanup_errors=True)
    commit = commit_id()
    failures = []
    for scale in [float(s) for s in args.scales.split(",")]:
        pct = int(round(scale * 100))
        for name in names:
            fixture, scenes, note = all_states[name]
            fixture = copy(fixture)
            fixture["media"] = {k: dict(v) for k, v in media.items()}
            # one image shown with another's pictures, and versions with their own results
            for a, b in (fixture.pop("media_alias", None) or {}).items():
                fixture["media"][a] = dict(fixture["media"][b])
            for m_, kinds in (fixture.pop("version_results", None) or {}).items():
                for key, kind in kinds.items():
                    if kind in fixture["media"].get(m_, {}):
                        fixture["media"][m_]["result@" + key] = fixture["media"][m_][kind]
            sc = fixture.get("scene", {})
            if "setup" in sc:
                for k in ("picture", "beforePicture"):
                    if sc["setup"].get(k):
                        sc["setup"][k] = (out / sc["setup"][k]).resolve().as_uri()
            if sc.get("whatsNewPicture"):
                sc["whatsNewPicture"] = (out / sc["whatsNewPicture"]).resolve().as_uri()
            if fixture.get("region_error"):
                fixture["region_error"] = str((out / fixture["region_error"]).resolve())
            fdir = out / "fixtures"
            fdir.mkdir(exist_ok=True)
            fpath = fdir / f"{name}.json"
            fpath.write_text(json.dumps(fixture, indent=1), encoding="utf-8")
            # one fresh start of the app per size (v2): a state's input is replayed on the fixture as loaded, never on what
            # the previous size's clicks left (a second click on Compare closed it, a mode row was already behind its settings)
            for (w, h) in sizes:
                shots = []
                for k, scene in enumerate(scenes):
                    scene = dict(scene)
                    steps = scene.pop("input", None)
                    suffix = scene.pop("suffix", None)
                    grab = scene.pop("grab", None)
                    settle = scene.pop("settle", None)
                    if suffix is None and len(scenes) > 1:
                        suffix = str(scene.pop("page", None) or k)
                    scene.pop("page", None)
                    sfx = "-" + str(suffix).replace(" ", "-").lower() if suffix else ""
                    shot = {"name": f"{name}{sfx}-{w}x{h}-{pct}", "width": w, "height": h, "scene": scene}
                    if steps:
                        shot["input"] = steps
                    if grab:
                        shot["grab"] = grab
                    if settle:
                        shot["settle"] = settle
                    shots.append(shot)
                plan = fdir / f"{name}-{pct}-{w}x{h}.plan.json"
                plan.write_text(json.dumps({"out": str(out), "commit": commit, "shots": shots}, indent=1), encoding="utf-8")
                env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR=repr(scale), QT_ENABLE_HIGHDPI_SCALING="1",
                           QT_QPA_FONTDIR=str(args.fontdir) if args.fontdir else fontdir_for(name, empty.name), QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic")
                state_dir = Path(states_root.name) / f"{name}-{pct}-{w}x{h}"
                # the capture's compiled QML stays in its own demo state folder, as host.app keeps it
                env["QML_DISK_CACHE_PATH"] = str(state_dir / "demo" / "qmlcache")
                t0 = time.monotonic()
                releases = UPDATE_FIXTURES.get(name, "with-beta-2.json")
                cmd = [args.python, "-B", "-m", "host.app", "--demo", "--state", str(state_dir), "--state-fixture", str(fpath),
                       "--update-fixture", str(APP / "tests" / "fixtures" / "github-releases" / releases), "--capture", str(plan)]
                proc = subprocess.Popen(cmd, cwd=str(APP), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                try:
                    so, se = proc.communicate(timeout=900)
                except subprocess.TimeoutExpired:
                    # end the whole process tree this run started (never anything else)
                    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
                    so, se = proc.communicate()
                    proc.returncode = proc.returncode if proc.returncode is not None else -1
                ok = proc.returncode == 0
                print(f"{name} {w}x{h} @ {pct} %: {'ok' if ok else 'FAILED'} ({time.monotonic() - t0:.0f} s)", flush=True)
                if not ok:
                    failures.append(f"{name} {w}x{h} {pct}")
                    (out / f"{name}-{w}x{h}-{pct}.log").write_text((so or "") + "\n" + (se or ""), encoding="utf-8")
    index(out, all_states)
    states_root.cleanup()
    empty.cleanup()
    return 1 if failures else 0


def index(out: Path, all_states):
    """INDEX.md from the pictures' own reports: each line says what the window reported drawing (never by hand)."""
    lines = ["# v6 screens: every state, captured from the real host", "",
             "Each picture is the real window (host.app, PySide6 and QML, offscreen, demo fixtures that play recorded service",
             "answers; no engine and no graphics card). Sizes are the window's client area in logical pixels at the scale",
             "named (100 % = 1 logical px per device px). Fonts: only the bundled Instrument Sans (an empty system font folder).",
             "Each line after a picture is generated from that picture's own zone report (.json beside it): what the count,",
             "the status row, the panel's scope note, the cost band and the commit said, any open menu and the input that",
             "reached the state. The state notes in italics are the plan; the words after each picture are the proof.", ""]
    for name, (_f, _s, note) in all_states.items():
        def order(plan):
            m = re.fullmatch(re.escape(name) + r"-(\d+)-(\d+)x(\d+)\.plan\.json", plan.name)
            return (int(m.group(1)), -int(m.group(2))) if m else (0, 0)
        plans = sorted((p for p in (out / "fixtures").glob(f"{name}-*.plan.json")
                        if re.fullmatch(re.escape(name) + r"-\d+-\d+x\d+\.plan\.json", p.name)), key=order)
        if not plans:
            continue
        lines += [f"## {name}", "", f"*{note}*", ""]
        for plan in plans:
            for shot in json.loads(plan.read_text(encoding="utf-8"))["shots"]:
                png = out / (shot["name"] + ".png")
                if not png.exists():
                    lines.append(f"- {shot['name']}.png: NOT CAPTURED")
                    continue
                rep = png.with_suffix(".json")
                said = ""
                if rep.exists():
                    d = json.loads(rep.read_text(encoding="utf-8"))
                    cost = d.get("cost") or {}
                    parts = []
                    if d.get("count"):
                        parts.append(f"count \"{d['count']}\"")
                    if d.get("scopeNote"):
                        parts.append(f"panel \"{d['scopeNote']}\"")
                    if d.get("status"):
                        parts.append(f"status \"{d['status']}\"")
                    drawn = d.get("panel") and not d.get("importPage") and not (d.get("scene") or {}).get("setup")
                    if d.get("costShown") and drawn:
                        parts.append(f"cost band \"{d['costShown']}\"")
                    if d.get("commitText") and drawn:
                        parts.append(f"commit \"{d['commitText']}\"")
                    if d.get("menu"):
                        parts.append(f"menu open at {d['menu'].get('menu')}")
                    if d.get("input"):
                        parts.append("input " + ", ".join(f"{s.get('act', 'key')} {s.get('target', s.get('key', ''))}" for s in d["input"]))
                    parts.append(f"picture {d.get('pictureShare', 0)} %")
                    if d.get("qml_warnings"):
                        parts.append("QML WARNINGS: " + " | ".join(d["qml_warnings"])[:300])
                    said = ": " + "; ".join(parts)
                lines.append(f"- [{png.name}]({png.name}){said}")
        lines.append("")
    (out / "INDEX.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
