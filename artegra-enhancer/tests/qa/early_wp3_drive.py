"""WP3's live walks (WP3 item 4): drive the real v6 window and service on the fake engine,
offscreen, through every Session-borne flow, and print the findings as JSON.

    python -B tests/qa/early_wp3_drive.py <scenario> <state_dir> [--fixture F]

The window, the screens and the service are the real ones; only the engine is the fake one and nothing is on screen.
The machine comes from the environment the test sets (ENHANCER_TEST_RAM_GB, CU_FAKE_GPUS, CU_FAKE_GPU_NAME,
CU_FAKE_GPU_MEM_GB, CU_FAKE_VRAM_FREE; service/runner.py:255-289), Halo Reduction (beta)'s listing from CU_FAKE_HALO=1
(WP1's fake engine only). Every request the window sends is kept (Service.keepSent) and printed with the findings, so
the test checks each one against the service's own handlers.

With V6_EARLY_SHOTS=<dir> each walk also saves <scenario>-<shot>-<W>x<H>-<pct>.png and the window's zone report (.json)
at 1920 x 1080 and 1280 x 800; the scale is the process's QT_SCALE_FACTOR (the test sets it from V6_EARLY_SCALE).

--fixture F is the dry run: the window plays a recorded fixture with no service and no engine
(host.app --state-fixture), every step runs, every target is looked for and every finding is read, but a wait that only a
live service can end is given 2 s and listed under "unmet", and a step that needs a live engine (stopping it, a second
launch) is listed under "needs_live". The job store reads are the recording's own answers.

The copied harness is tests/qa/drive_v6.py's (window, js, keys, pictures, the tick loop), not imported from it.
"""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

ARGS = sys.argv[1:]
SCENARIO, STATE = ARGS[0], Path(ARGS[1])
FIXTURE = Path(ARGS[ARGS.index("--fixture") + 1]) if "--fixture" in ARGS else None
DRY = FIXTURE is not None
STATE.mkdir(parents=True, exist_ok=True)
SHOTS = Path(os.environ["V6_EARLY_SHOTS"]) if os.environ.get("V6_EARLY_SHOTS") else None

from PySide6 import QtQml, QtWidgets                      # noqa: E402
from PySide6.QtCore import QPoint, Qt, QTimer             # noqa: E402
from PySide6.QtQml import QQmlExpression                  # noqa: E402
from PySide6.QtTest import QTest                          # noqa: E402

from host import app as host                              # noqa: E402

engines = []
found = {"scenario": SCENARIO, "dry": DRY, "unmet": [], "needs_live": [], "targets": {}, "shots": []}


class CapturedEngine(QtQml.QQmlApplicationEngine):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        engines.append(self)


def window():
    return engines[0].rootObjects()[0]


def js(code):
    expr = QQmlExpression(QtQml.QQmlEngine.contextForObject(window()), window(), code)
    value = expr.evaluate()
    if isinstance(value, tuple):
        value = None if value[1] else value[0]
    if hasattr(value, "toVariant"):
        value = value.toVariant()
    if expr.hasError():
        raise RuntimeError(f"{code[:70]}: {expr.error().toString()}")
    return value


def jj(code):
    """A QML value as plain JSON (arrays and objects through JSON.stringify)."""
    text = js(f"JSON.stringify({code})")
    return json.loads(text) if text not in (None, "undefined") else None


def bridge():
    return engines[0].rootContext().contextProperty("hostBridge")


def key(k, mod=Qt.NoModifier):
    QTest.keyClick(window(), k, mod)


def picture(name, size=(320, 240)):
    """A synthetic picture (no private images)."""
    from PIL import Image
    path = STATE / name
    path.parent.mkdir(parents=True, exist_ok=True)
    w, h = size
    img = Image.new("RGB", (w, h))
    img.putdata([((x * 7) % 256, (y * 5) % 256, ((x // 16 + y // 16) % 2) * 160 + 40) for y in range(h) for x in range(w)])
    img.save(path)
    return str(path)


def connected():
    return bool(js("window.tabConnected"))


def at(name):
    """The middle of a named target (Main.targetRect), in window coordinates; every look is recorded."""
    r = jj(f"window.targetRect('{name}')")
    found["targets"][name] = bool(r)
    return QPoint(int(r[0] + r[2] / 2), int(r[1] + r[3] / 2)) if r else None


def click(name):
    pt = at(name)
    if pt is None:
        return False
    QTest.mouseMove(window(), pt)
    QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, pt)
    return True


def wait(pred, timeout, label):
    """A wait the tick loop runs; in a dry run it is bounded at 2 s and an unmet one is listed, not raised."""
    return ("wait", pred, min(timeout, 2.0) if DRY else timeout, label)


def needs_live(what):
    found["needs_live"].append(what)


# ------------------------------------------------------------------ the service (the job store is the proof)
def service_get(path):
    """The demo service's own answer, read with the window's token; in a dry run, the recording's answer."""
    if DRY:
        return jj(f"service.fixtureAnswer('GET', {json.dumps(path)}, null)") or {}
    import urllib.request
    b = bridge()
    req = urllib.request.Request(b.property("endpoint") + path, headers={"Authorization": "Bearer " + b.property("token")})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def service_post(path, body):
    """A request the walk itself makes (never the window's): through the window's client, so it is answered by the
    fixture in a dry run and kept with the window's own requests (marked by the walk's flag)."""
    js(f"service.post({json.dumps(path)}, {json.dumps(body)}, null, {{ quiet: true }})")


def store_items():
    """media id -> what the job store holds for its newest item: state, message, settings and the engine's echo."""
    out = {}
    for job in sorted(service_get("/api/jobs?limit=200").get("jobs", []), key=lambda j: str(j.get("created"))):
        full = service_get("/api/jobs/" + job["id"]) or job
        for it in full.get("items", []):
            e = it.get("effective") or {}
            out[it["media_id"]] = {"job": job["id"], "item": it["id"], "state": it.get("state"), "message": it.get("message") or "",
                                   "preset": e.get("preset"), "scale": e.get("scale"), "protect": sorted(e.get("protect") or []),
                                   "mode": e.get("mode") or "standard", "halo": e.get("halo_reduction"), "output": it.get("output") or "",
                                   "output_dir": job.get("output_dir") or "", "engine": it.get("engine")}
    return out


def stop_engine(why):
    """The engine ends under the window (its restart path); needs the live service."""
    if DRY:
        needs_live("engine stop: " + why)
        return False
    bridge().service.close()
    return True


def recorded(jid, rows):
    """A dry run's stand-in for a job answer the live service would give (rows: (media id, state, extra fields)), merged
    as the window merges any job answer, so the window-side steps that follow (a menu, a recovery's requests) still run
    on a recording. Listed under needs_live; never used on the live service."""
    if not DRY:
        return
    items = []
    for k, (m, st, extra) in enumerate(rows):
        eff = dict(jj(f"session.requestOf(session.byId['{m}'])") or {})
        eff.setdefault("mode", "standard")
        it = {"id": "i%03d" % (k + 1), "media_id": m, "state": st, "progress": 0.3 if st == "running" else 0, "effective": eff,
              "run": {"mode": eff["mode"], "cards": [0] if st == "running" else []}}
        it.update(extra or {})
        items.append(it)
    js("session.mergeJob(%s)" % json.dumps({"id": jid, "created": "2026-11-27T10:00:0%d" % (len(found["needs_live"]) % 10), "items": items}))
    needs_live(f"recorded job {jid} ({', '.join(st for _m, st, _e in rows)}) stands in for the service's answer")


def machine():
    return {"ram_env": os.environ.get("ENHANCER_TEST_RAM_GB", ""), "cards": jj("session.workers.map(function (w) { return w.name || '' })"),
            "profiles": jj("session.health && session.health.engine && session.health.engine.memory ? session.health.engine.memory.profiles.map(function (p) { return p.name }) : []"),
            "limits": jj("session.health ? session.health.limits || null : null")}


_taken = []


def add(names, size=(320, 240)):
    """Add pictures as a person does (window.addPaths) and return their ids, in order. A dry run's recording answers
    the request with nothing added, so the walk takes the recording's next images instead."""
    before = set(jj("session.images.map(function (im) { return im.id })") or [])
    js(f"window.addPaths({json.dumps([picture(n, size) for n in names])})")
    if DRY:
        ids = [i for i in jj("session.images.map(function (im) { return im.id })") if i not in _taken][:len(names)]
        _taken.extend(ids)
        if len(ids) < len(names):
            found["unmet"].append(f"the recording holds {len(ids)} more images, the walk adds {len(names)}")
        return ids
    return [i for i in (jj("session.images.map(function (im) { return im.id })") or []) if i not in before]


def wait_added(names):
    if DRY:
        return lambda: True
    want = {Path(n).name for n in names}
    return lambda: want <= set(jj("session.images.filter(function (im) { return im.w > 0 }).map(function (im) { return im.name })") or [])


def ids_named(names):
    if DRY:
        return []
    by = {im["name"]: im["id"] for im in jj("session.images.map(function (im) { return { name: im.name, id: im.id } })")}
    return [by.get(Path(n).name) for n in names]


def run_of(i):
    return jj(f"session.byId['{i}'] && session.byId['{i}'].run ? session.byId['{i}'].run : null")


def state_of(i):
    r = run_of(i)
    return r["state"] if r else None


def shots(label):
    """The window at 1920 x 1080 and 1280 x 800 with its zone report (V6_EARLY_SHOTS); the size is put back after."""
    if SHOTS is None:
        return
    SHOTS.mkdir(parents=True, exist_ok=True)
    pct = int(round(float(os.environ.get("QT_SCALE_FACTOR", "1") or 1) * 100))
    w0, h0 = int(js("window.width")), int(js("window.height"))
    for (w, h) in ((1920, 1080), (1280, 800)):
        js(f"window.minimumWidth = 0; window.minimumHeight = 0; window.width = {w}; window.height = {h}")
        yield ("sleep", 0.8)
        name = f"{SCENARIO}-{label}-{w}x{h}-{pct}"
        image = window().grabWindow()
        image.save(str(SHOTS / (name + ".png")))
        rep = jj("window.zoneReport()") or {}
        rep.update(name=name, logical=[w, h], pixels=[image.width(), image.height()], dry=DRY,
                   captured=time.strftime("%Y-%m-%d %H:%M:%S"))
        (SHOTS / (name + ".json")).write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
        found["shots"].append(name)
    js(f"window.width = {w0}; window.height = {h0}")
    yield ("sleep", 0.3)


def begin():
    yield wait(connected, 90, "the window connected")
    js("window.minimumWidth = 0; window.minimumHeight = 0; window.width = 1920; window.height = 1080")
    window().requestActivate()
    js("service.keepSent = true")
    found["machine"] = machine()


def finish():
    found["sent"] = jj("service.sent") or []


# ================================================================== the walks
def scope():
    """
    exteriors Strong at 4x; Upscale with the queue paused; change 3 queued; Apply these settings to all ready images on
    two more; Undo. The proof is the job store's item settings against each image's plan, before and after each step."""
    yield from begin()
    names = [f"interior-{i}.png" for i in range(1, 7)] + [f"exterior-{i}.png" for i in range(1, 4)]
    added = add(names)
    yield wait(wait_added(names), 60, "9 images added")
    ids = ids_named(names) if not DRY else added
    interiors, exteriors = ids[:6], ids[6:]
    js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(interiors))
    js("session.setLook('Light'); session.setProtectOn(true)")
    js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(exteriors))
    js("session.setLook('Strong'); session.setScale(4)")
    settings = jj("session.images.reduce(function (m, im) { m[im.id] = im.settings; return m }, {})")
    plan = {i: {"preset": "Custom" if settings[i].get("custom") else settings[i]["look"], "scale": settings[i]["scale"],
                "protect": sorted(settings[i]["protect"]) if settings[i].get("protectOn") else [], "mode": settings[i].get("mode") or "standard"}
            for i in ids}
    found["plan"] = plan
    found["scope_checked"] = int(js("session.checkedCount"))
    service_post("/api/pause", {})                     # queued images stay queued, so they can be changed
    yield ("sleep", 0.5)
    js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(ids))
    js("window.startBatch()")
    yield wait(lambda: len([i for i in ids if i in store_items()]) >= 9, 60, "9 images in the job store")
    yield ("sleep", 0.8)
    after_start = store_items()
    found["store_after_upscale"] = {i: after_start.get(i) for i in ids}
    found["store_equals_plan"] = all((after_start.get(i) or {}).get(k) == plan[i][k] for i in ids for k in ("preset", "scale", "protect", "mode"))
    yield from shots("queued")
    three = interiors[:3]
    js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(three))
    js("session.setLook('Default')")
    yield ("sleep", 1.5)
    after_change = store_items()
    found["store_after_changing_three"] = {i: after_change.get(i) for i in ids}
    found["changed_ids"] = sorted(i for i in ids if (after_change.get(i) or {}).get("preset") != (after_start.get(i) or {}).get("preset"))
    found["three"] = sorted(three)
    extra_names = ["extra-1.png", "extra-2.png"]
    extra = add(extra_names)
    yield wait(wait_added(extra_names), 60, "2 more images added")
    if not DRY:
        extra = ids_named(extra_names)
    js(f"session.view('{exteriors[0]}')")
    before_apply = jj("%s.map(function (id) { return session.byId[id].settings })" % json.dumps(extra))
    depth = int(js("session.undoStack.length"))
    js("session.applyToAllReady()")
    applied = jj("%s.map(function (id) { return session.byId[id].settings })" % json.dumps(extra))
    found["apply_made_one_undo"] = int(js("session.undoStack.length")) == depth + 1
    found["apply_took_the_viewed_settings"] = all(a["look"] == "Strong" and a["scale"] == 4 for a in applied)
    js("session.undo()")
    restored = jj("%s.map(function (id) { return session.byId[id].settings })" % json.dumps(extra))
    found["undo_restored"] = restored == before_apply
    found["queued_untouched_by_apply"] = {i: store_items().get(i) for i in ids} == {i: after_change.get(i) for i in ids}
    service_post("/api/resume", {})
    js("session.stopBatch()")
    yield wait(lambda: not bool(js("session.running")), 90, "the batch stopped")
    finish()


def groups():
    """One job per settings group (Redux 2x, Redux 4x, Bolt 2x), each image run with its own settings and
    named as the Upscale dialog says, the Bolt draft in Drafts; then images from two folders saved beside each one:
    one job per group and folder, each result in its own folder's Enhanced, the draft in Enhanced\\Drafts."""
    yield from begin()
    yield wait(lambda: bool(js("session.rulesFast.available")), 90, "Bolt available")
    names = ["a-redux.png", "b-redux4.png", "c-bolt.png"]
    ids = add(names)
    yield wait(wait_added(names), 30, "3 images added")
    if not DRY:
        ids = ids_named(names)
    js(f"session.checkOnly(function (im) {{ return im.id === '{ids[1]}' }}); session.setScale(4)")
    js(f"session.checkOnly(function (im) {{ return im.id === '{ids[2]}' }}); session.setMode('fast')")
    js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(ids))
    yield wait(lambda: bool(js("session.estimate !== null && session.estimate.known")), 30, "the estimate known")
    found["estimate"] = jj("session.estimate")
    found["commit_clicked"] = click("commit")
    yield ("sleep", 0.6)
    found["dialog_open"] = bool(js("upscaleDialog.open"))
    found["planned"] = jj("%s.map(function (id) { var im = session.byId[id]; return { id: id, mode: im.settings.mode, scale: im.settings.scale, name: window.expectedResult(id) } })" % json.dumps(ids))
    yield from shots("dialog")
    n0 = len(jj("service.sent") or [])
    js("upscaleDialog.open = false; window.startBatch()")
    yield wait(lambda: all(state_of(i) == "done" for i in ids), 300, "the three done")
    found["posted_jobs"] = [r["body"] for r in (jj("service.sent") or [])[n0:] if r["path"] == "/api/jobs"]
    found["ran"] = [dict(store_items().get(i) or {}, id=i) for i in ids]
    found["output_folder"] = str(js("window.outputFolder"))
    found["drafts_on"] = bool(js("window.draftsOn"))
    # two folders, saved beside each: one job per group and folder
    beside = ["projA/a1.png", "projA/a2.png", "projB/b1.png", "projB/b2-bolt.png"]
    ids2 = add(beside)
    yield wait(wait_added(beside), 30, "4 images from two folders added")
    if not DRY:
        ids2 = [i for i in jj("session.images.filter(function (im) { return /proj[AB]/.test(im.path) }).map(function (im) { return im.id })")]
    bolt2 = [i for i in ids2 if "b2-bolt" in str(js(f"session.byId['{i}'].path"))] or ids2[-1:]
    js(f"session.checkOnly(function (im) {{ return im.id === '{bolt2[0]}' }}); session.setMode('fast')")
    js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(ids2))
    yield wait(lambda: bool(js("session.estimate !== null && session.estimate.known")), 30, "the estimate known (two folders)")
    js("window.openUpscale(null)")
    yield ("sleep", 0.6)
    found["beside"] = {"folders": int(js("upscaleDialog.sourceFolders.length")), "opens_beside": bool(js("upscaleDialog.beside")),
                       "save_to": str(js("upscaleDialog.saveToLine")),
                       "planned": jj("upscaleDialog.queue.map(function (im, i) { return { id: im.id, path: im.path, mode: im.settings.mode, name: upscaleDialog.names[i] } })")}
    n1 = len(jj("service.sent") or [])
    js("upscaleDialog.open = false; window.startBatch()")
    yield wait(lambda: all(state_of(i) == "done" for i in ids2), 300, "the four done")
    found["beside"]["posted_jobs"] = [r["body"] for r in (jj("service.sent") or [])[n1:] if r["path"] == "/api/jobs"]
    found["beside"]["ran"] = [dict(store_items().get(i) or {}, id=i, path=str(js(f"session.byId['{i}'].path"))) for i in ids2]
    finish()


def _two_part_batch():
    """Two 4x images (two parts each on the fake engine's planner) and two at 2x, started; waits for a running one."""
    names = ["p-four-1.png", "p-four-2.png", "p-two-1.png", "p-two-2.png"]
    ids = add(names)
    yield wait(wait_added(names), 30, "4 images added")
    if not DRY:
        ids = ids_named(names)
    js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(ids[:2]))
    js("session.setScale(4)")
    js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(ids))
    found["stages"] = {i: (jj(f"session.byId['{i}'].scales[String(session.byId['{i}'].settings.scale)]") or {}).get("passes") for i in ids}
    js("window.startBatch()")
    yield wait(lambda: any(state_of(i) == "running" for i in ids), 60, "one image running")
    recorded("jdry0000001", [(ids[0], "running", None)] + [(i, "queued", None) for i in ids[1:]])
    return ids


PAUSED = ("session.images.filter(function (im) { return im.run && im.run.message && /^Paused after pass/.test(im.run.message) })"
          ".map(function (im) { return { id: im.id, state: im.run.state, message: im.run.message, stage: im.run.stage, stages: im.run.stages } })")


def _paused_view(ids):
    """What the window and the job store say while paused: the held images (the service's own message), each table row's
    status word and measure as drawn, the band, the status row, and the store's items."""
    rows = [r for r in (jj("window.zoneReport().tableRows") or []) if r.get("id") in ids]
    return {"paused": bool(js("session.paused")), "held": jj(PAUSED), "band": jj("window.costState()"),
            "status": str(js("window.statusState().words || ''")),
            "rows": [{k: r.get(k) for k in ("id", "status", "statusWord", "measure", "statusSentence")} for r in rows],
            "store": {i: store_items().get(i) for i in ids}}


def pause():
    """B-E5: Pause stops each image on a card after its current part and holds it ("Paused after pass k of n"), nothing
    new starts, the band says Paused with Resume; Resume carries every image on to the end."""
    yield from begin()
    ids = yield from _two_part_batch()
    # a two-part (4x) image must be on a card when Pause is pressed: a one-part (2x) image there just finishes, so nothing
    # is held after a part (the merge's live run: the service ran a 2x image first in one run of three)
    yield wait(lambda: any(state_of(i) == "running" for i in ids[:2]), 90, "a two-part image on a card")
    yield ("sleep", 1.0)
    found["on_cards_at_pause"] = [i for i in ids if state_of(i) == "running"]
    js("session.pause()")
    yield wait(lambda: bool(js("session.paused")) and not any(state_of(i) in ("preparing", "running", "finishing") for i in ids), 90, "paused, nothing on a card")
    yield ("sleep", 2.0)
    found["while_paused"] = _paused_view(ids)
    found["states_2s_later"] = {i: state_of(i) for i in ids}
    yield from shots("paused")
    js("session.resume()")
    yield wait(lambda: all(state_of(i) == "done" for i in ids), 300, "all done after Resume")
    found["after_resume"] = {i: (store_items().get(i) or {}).get("state") for i in ids}
    finish()


def pause_restart():
    """B-E5 across a service restart: paused with an image held after a part, the engine and service end; the window
    restarts them, the batch is still paused with the same image held, and Resume carries it on to the end."""
    yield from begin()
    ids = yield from _two_part_batch()
    # a two-part (4x) image must be on a card when Pause is pressed: a one-part (2x) image there just finishes, so nothing
    # is held after a part (the merge's live run: the service ran a 2x image first in one run of three)
    yield wait(lambda: any(state_of(i) == "running" for i in ids[:2]), 90, "a two-part image on a card")
    yield ("sleep", 1.0)
    js("session.pause()")
    yield wait(lambda: bool(js("session.paused")) and not any(state_of(i) in ("preparing", "running", "finishing") for i in ids), 90, "paused, nothing on a card")
    found["before_restart"] = _paused_view(ids)
    if stop_engine("the service ends while paused"):
        yield wait(lambda: bool(js("session.lostEngine || !hostBridge.ready")), 30, "the window saw the engine end")
        yield wait(lambda: bool(js("hostBridge.ready")) and not bool(js("session.lostEngine")), 120, "the engine back")
        yield ("sleep", 2.0)
    found["after_restart"] = _paused_view(ids)
    yield from shots("paused-after-restart")
    js("session.resume()")
    yield wait(lambda: all(state_of(i) == "done" for i in ids), 300, "all done after Resume")
    found["after_resume"] = {i: (store_items().get(i) or {}).get("state") for i in ids}
    finish()


def stop():
    """Stop this image (the running one stops, the batch carries on) and Stop batch (every job of the batch stops; no
    image is left queued or running)."""
    yield from begin()
    names = ["s1.png", "s2.png", "s3.png", "s4.png"]
    ids = add(names)
    yield wait(wait_added(names), 30, "4 images added")
    if not DRY:
        ids = ids_named(names)
    js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(ids))
    js("window.startBatch()")
    yield wait(lambda: any(state_of(i) == "running" for i in ids), 60, "one image running")
    recorded("jdry0000002", [(ids[0], "running", None)] + [(i, "queued", None) for i in ids[1:]])
    first = next((i for i in ids if state_of(i) == "running"), ids[0])
    found["stopped_image"] = first
    js(f"session.stopImage('{first}')")
    yield wait(lambda: state_of(first) in ("stopped", "cancelled"), 60, "the image stopped")
    yield ("sleep", 0.5)
    found["after_stop_image"] = {i: (store_items().get(i) or {}).get("state") for i in ids}
    found["others_carry_on"] = any(state_of(i) in ("queued", "preparing", "running", "finishing", "done") for i in ids if i != first)
    found["batch_menu_opened"] = click("batchMenu")
    yield ("sleep", 0.4)
    found["batch_menu"] = jj("menus.open ? menus.items.map(function (i) { return i.text || '' }) : []")
    js("menus.close()")
    yield from shots("one-stopped")
    js("session.stopBatch()")
    yield wait(lambda: not bool(js("session.running")), 90, "the batch stopped")
    yield ("sleep", 1.0)
    found["after_stop_batch"] = {i: (store_items().get(i) or {}).get("state") for i in ids}
    finish()


def recover():
    """The recoveries by cause on one 4x image the fake engine fails three times for memory
    (CU_FAKE_FAULT=oom,oom@0,oom@1 with CU_FAKE_FAULT_DIR): less memory first (Save GPU memory on, asked again while
    the card releases: engine_busy), then one card, then 2x; each is a requeue in the job store; then Queue again runs
    it once more with the same settings."""
    yield from begin()
    yield wait(lambda: bool(js("session.serviceSettings !== null")), 30, "the settings answer")
    found["profile_before"] = str(js("session.serviceSettings ? session.serviceSettings.memory_profile : ''"))
    found["card_profile"] = str(js("session.health && session.health.engine && session.health.engine.memory && session.health.engine.memory.profiles.length"
                                   " ? session.health.engine.memory.profiles[0].name : ''"))
    names = ["r-four.png"]
    ids = add(names)
    yield wait(wait_added(names), 30, "the image added")
    if not DRY:
        ids = ids_named(names)
    i = ids[0]
    js(f"session.checkOnly(function (im) {{ return im.id === '{i}' }}); session.setScale(4)")
    js("window.startBatch()")
    steps = []
    for k, how in enumerate(("memory", "one", "two")):
        yield wait(lambda: state_of(i) == "failed", 180, f"failed before '{how}'")
        # the service's own shape (error {text, log_ref, code})
        recorded("jdry000001%d" % k, [(i, "failed", {"error": {"text": "The graphics card ran out of memory in pass 1 of 2. Try a smaller upscale, "
                                                                        "or close other programs that use it.", "log_ref": "dry", "code": "gpu_oom"}})])
        yield ("sleep", 0.5)
        entry = {"how": how, "state": state_of(i), "error": (run_of(i) or {}).get("error"), "status": jj("window.statusState()"),
                 "row_menu": jj(f"window.rowItems({{ kind: 'image', id: '{i}', im: session.byId['{i}'] }}).map(function (x) {{ return x.text || '' }})")}
        if how == "memory":
            found["row_more_clicked"] = click("rowMore:0")
            yield ("sleep", 0.4)
            entry["row_menu_drawn"] = jj("menus.open ? menus.items.map(function (x) { return x.text || '' }) : []")
            js("menus.close()")
            yield from shots("out-of-memory")
        n0 = len(jj("service.sent") or [])
        js(f"session.retry('{i}', '{how}')")
        yield wait(lambda: state_of(i) in ("queued", "preparing", "running", "done"), 60, f"requeued by '{how}'")
        yield ("sleep", 0.5)
        entry["requests"] = [r for r in (jj("service.sent") or [])[n0:]]
        entry["store"] = store_items().get(i)
        steps.append(entry)
    found["steps"] = steps
    yield wait(lambda: state_of(i) == "done", 240, "done at 2x")
    found["profile_after"] = str(js("session.serviceSettings ? session.serviceSettings.memory_profile : ''"))
    found["done_store"] = store_items().get(i)
    found["versions"] = int(js(f"(session.byId['{i}'].versions || []).length"))
    if not DRY:
        # Queue again is a stopped image's act (Main.qml rowItems), and the service requeues only a stopped, failed or
        # cancelled image (runner.requeue_item: a done one is 409 not_requeueable). So the image runs once more as it
        # last ran (Upscale again), is stopped on its card, and is queued again from there (the merge's live run: the walk
        # asked Queue again of the done image, which the service refuses and the window never offers)
        js(f"session.upscaleAgain('{i}', false); session.checkOnly(function (im) {{ return im.id === '{i}' }}); window.startBatch()")
        yield wait(lambda: state_of(i) in ("preparing", "running"), 120, "running once more")
        js(f"session.stopImage('{i}')")
        yield wait(lambda: state_of(i) in ("stopped", "cancelled"), 60, "stopped on its card")
        found["row_menu_stopped"] = jj(f"window.rowItems({{ kind: 'image', id: '{i}', im: session.byId['{i}'] }}).map(function (x) {{ return x.text || '' }})")
    n0 = len(jj("service.sent") or [])
    js(f"session.queueAgain('{i}')")
    yield wait(lambda: int(js(f"(session.byId['{i}'].versions || []).length")) > found["versions"], 240, "Queue again done")
    found["queue_again_requests"] = (jj("service.sent") or [])[n0:]
    found["versions_after_queue_again"] = int(js(f"(session.byId['{i}'].versions || []).length"))
    found["last_versions"] = jj(f"(session.byId['{i}'].versions || []).map(function (v) {{ return {{ scale: v.scale, mode: v.mode, engine: v.engine, plan: v.plan ? {{ factor: v.plan.factor, ram_limited: !!v.plan.ram_limited }} : null }} }})")
    finish()


def halo():
    """Halo Reduction (beta): with the service listing it (CU_FAKE_HALO=1, the fake engine only) the switch, clicked as a
    person clicks it, puts halo_reduction in the request for the image that has it on only; the job store echoes it
    (effective.halo_reduction) and the version keeps it. Unlisted, no request carries it and no record has it."""
    yield from begin()
    yield ("sleep", 0.5)
    found["listed"] = bool(js("session.haloAdvertised"))
    names = ["h-on.png", "h-off.png"]
    ids = add(names)
    yield wait(wait_added(names), 30, "2 images added")
    if not DRY:
        ids = ids_named(names)
    js(f"session.checkOnly(function (im) {{ return im.id === '{ids[0]}' }}); session.view('{ids[0]}')")
    yield ("sleep", 0.5)
    found["switch_clicked"] = click("panel_halo")
    yield ("sleep", 0.4)
    found["switch_took_the_click"] = bool(js(f"session.byId['{ids[0]}'].settings.haloReduction"))
    if not found["switch_took_the_click"]:
        # unlisted, the switch says why it can't be used; the setting is put on by the window's own call (as a preset or
        # stored settings would carry it), so the walk proves the request still leaves it out
        js("session.setHalo(true)")
    found["stored"] = jj("%s.map(function (id) { return !!session.byId[id].settings.haloReduction })" % json.dumps(ids))
    found["requests_of"] = jj("%s.map(function (id) { return session.requestOf(session.byId[id]) })" % json.dumps(ids))
    yield from shots("switch")
    js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(ids))
    n0 = len(jj("service.sent") or [])
    js("window.startBatch()")
    yield wait(lambda: all(state_of(i) == "done" for i in ids), 240, "both done")
    found["posted_jobs"] = [r["body"] for r in (jj("service.sent") or [])[n0:] if r["path"] == "/api/jobs"]
    found["store"] = {i: store_items().get(i) for i in ids}
    found["versions"] = {i: jj(f"(session.byId['{i}'].versions || []).map(function (v) {{ return v.effective || {{}} }})") for i in ids}
    found["record_halo"] = {i: jj(f"(function () {{ var v = session.chosenVersion(session.byId['{i}']); return v && v.effective ? !!v.effective.halo_reduction : null }})()") for i in ids}
    finish()


def reconnect():
    """the engine ends mid-batch; the workspace stays, the status row says so and the band waits, the window
    restarts the engine and reconnects, and every unfinished image carries on to the end."""
    yield from begin()
    names = ["c1.png", "c2.png", "c3.png"]
    ids = add(names)
    yield wait(wait_added(names), 30, "3 images added")
    if not DRY:
        ids = ids_named(names)
    js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(ids))
    js("window.startBatch()")
    yield wait(lambda: bool(js("session.running")), 30, "running")
    yield ("sleep", 1.0)
    if stop_engine("the engine ends mid-batch"):
        yield wait(lambda: bool(js("session.lostEngine || !hostBridge.ready")), 30, "the window saw the engine end")
    found["lost"] = {"lost": bool(js("session.lostEngine")), "status": str(js("window.statusState().words || ''")),
                     "band": jj("window.costState()"), "workspace": bool(js("workspace.visible && !workspace.importPage")),
                     "states": {i: state_of(i) for i in ids}}
    yield from shots("reconnecting")
    yield wait(lambda: bool(js("hostBridge.ready")) and not bool(js("session.lostEngine")), 120, "reconnected")
    found["reconnected"] = {"lost": bool(js("session.lostEngine")), "attempts": int(js("window.restartAttempt"))}
    yield wait(lambda: all(state_of(i) == "done" for i in ids), 240, "all done after reconnecting")
    found["after"] = {i: (store_items().get(i) or {}).get("state") for i in ids}
    finish()


RESTORE_NAMES = ["w-four.png", "w-light.png", "w-bolt.png"]


def restore_setup():
    """The first launch of the restored-workspace walk: three images, each with its own settings (4x; Light; Bolt);
    nothing started; the window then closes and keeps its state folder."""
    yield from begin()
    yield wait(lambda: bool(js("session.rulesFast.available")), 90, "Bolt available")
    ids = add(RESTORE_NAMES)
    yield wait(wait_added(RESTORE_NAMES), 30, "3 images added")
    if not DRY:
        ids = ids_named(RESTORE_NAMES)
    js(f"session.checkOnly(function (im) {{ return im.id === '{ids[0]}' }}); session.setScale(4)")
    js(f"session.checkOnly(function (im) {{ return im.id === '{ids[1]}' }}); session.setLook('Light')")
    js(f"session.checkOnly(function (im) {{ return im.id === '{ids[2]}' }}); session.setMode('fast')")
    yield ("sleep", 1.0)
    # the three images the walk set, in the walk's order (a dry run sets the recording's first three instead)
    found["set"] = jj("%s.map(function (id) { var im = session.byId[id]; return { name: im.name, scale: im.settings.scale, look: im.settings.look, mode: im.settings.mode } })" % json.dumps(ids))
    finish()


def restored():
    """The second launch on the same state folder: the workspace is back at once, said once ("Restored 3 images from
    the last session."), each image with its own settings; nothing was started by the restart."""
    if DRY:
        needs_live("a second launch on the first launch's state folder")
    yield wait(connected, 90, "the window connected")
    js("service.keepSent = true")
    found["machine"] = machine()
    yield wait(lambda: int(js("session.images.length")) >= 3, 30, "3 images back")
    yield ("sleep", 1.0)
    found["restored_count"] = int(js("session.restoredCount"))
    found["toast"] = str(js("toastItem.text"))
    found["images"] = jj("session.images.map(function (im) { return { name: im.name, scale: im.settings.scale, look: im.settings.look, mode: im.settings.mode, run: im.run ? im.run.state : null } })")
    found["jobs"] = len(service_get("/api/jobs?limit=50").get("jobs", []))
    yield from shots("restored")
    finish()


def hold():
    """The checking hold: while Bolt's files are being checked no request resolves to Bolt;
    images set to Bolt wait in the window ("Waiting for Bolt's files") and go once the files are checked. The fake engine
    never checks Bolt's files (service/runner.py _fast_check_due: the real engine only), so the walk holds the window's
    poll and gives it the service's own checking answer (engine.fast reason 'checking'); the release is the live poll."""
    yield from begin()
    yield wait(lambda: bool(js("session.rulesFast.available")), 90, "Bolt available")
    names = ["k-bolt-1.png", "k-bolt-2.png", "k-redux.png"]
    ids = add(names)
    yield wait(wait_added(names), 30, "3 images added")
    if not DRY:
        ids = ids_named(names)
    js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(ids[:2]))
    js("session.setMode('fast')")
    # the service's checking answer, held: the poll stops (any answer already asked for lands first) and /health says
    # Bolt's files are being checked
    js("session.poller.running = false")
    yield ("sleep", 1.5)
    js("(function () { var h = JSON.parse(JSON.stringify(session.health)); h.engine.fast = Object.assign({}, h.engine.fast, "
       "{ available: false, reason: 'checking', message: 'Checking the files Bolt needs.' }); session.health = h })()")
    found["checking"] = bool(js("session.rulesFast.checking"))
    js(f"session.checkOnly(function (im) {{ return im.id === '{ids[2]}' }}); session.setMode('fast')")
    found["redux_image_mode_during_checking"] = str(js(f"session.byId['{ids[2]}'].settings.mode"))
    js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(ids))
    n0 = len(jj("service.sent") or [])
    js("window.startBatch()")
    yield ("sleep", 2.0)
    found["while_checking"] = {"posted": [r["body"] for r in (jj("service.sent") or [])[n0:] if r["path"] == "/api/jobs"],
                               "held": jj("session.held"), "rows": {i: (run_of(i) or {}).get("held", "") for i in ids},
                               "store": {i: store_items().get(i) for i in ids}}
    yield from shots("held")
    js("session.poller.running = true; session.poll()")
    yield wait(lambda: bool(js("session.rulesFast.available")) and int(js("session.held.length")) == 0, 30, "the hold released")
    yield wait(lambda: all(state_of(i) == "done" for i in ids), 240, "all done after the release")
    found["after_release"] = {"posted": [r["body"] for r in (jj("service.sent") or [])[n0:] if r["path"] == "/api/jobs"],
                              "store": {i: store_items().get(i) for i in ids}}
    finish()


SCENARIOS = {"scope": scope, "groups": groups, "pause": pause, "pause_restart": pause_restart, "stop": stop, "recover": recover,
             "halo": halo, "reconnect": reconnect, "restore_setup": restore_setup, "restored": restored, "hold": hold}


def run(gen):
    state = {"until": 0.0, "pred": None, "deadline": 0.0, "label": ""}

    def tick():
        try:
            now = time.monotonic()
            if now < state["until"]:
                QTimer.singleShot(30, tick)
                return
            if state["pred"] is not None:
                if not state["pred"]():
                    if now > state["deadline"]:
                        if not DRY:
                            raise TimeoutError("timed out waiting: " + state["label"])
                        found["unmet"].append(state["label"])
                    else:
                        QTimer.singleShot(50, tick)
                        return
                state["pred"] = None
            step = next(gen)
            if step[0] == "sleep":
                state["until"] = now + (min(step[1], 0.6) if DRY else step[1])
            elif step[0] == "wait":
                state["pred"], state["deadline"], state["label"] = step[1], now + step[2], step[3] if len(step) > 3 else ""
            QTimer.singleShot(10, tick)
        except StopIteration:
            print("FOUND " + json.dumps(found, default=str), flush=True)
            js("window.closingAccepted = true")
            QtWidgets.QApplication.instance().exit(0)
        except Exception as exc:                                  # report, then let the host close normally
            import traceback
            traceback.print_exc()
            found["failed"] = repr(exc)
            print("FOUND " + json.dumps(found, default=str), flush=True)
            print("FAILED " + repr(exc), flush=True)
            QtWidgets.QApplication.instance().exit(2)

    QTimer.singleShot(200, tick)


class DrivenApplication(QtWidgets.QApplication):
    def exec(self):
        run(SCENARIOS[SCENARIO]())
        return super().exec()


QtQml.QQmlApplicationEngine = CapturedEngine
QtWidgets.QApplication = DrivenApplication
argv = ["--demo", "--state", str(STATE)] + (["--state-fixture", str(FIXTURE)] if DRY else [])
code = host.main(argv)
print("EXIT", code, flush=True)
raise SystemExit(code)
