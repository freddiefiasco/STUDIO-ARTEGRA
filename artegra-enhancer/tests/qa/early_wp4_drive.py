"""Drive the real v6 window through one of WP4's walks and print what it found as JSON.

    python -B tests/qa/early_wp4_drive.py <scenario> <state_dir>       prints FOUND <json> and exits 0

Scenarios (results: delivery, versions and the viewer):
- names_written: G11 on the fake engine. The names the Upscale dialog promises, and the folders it says, are the names
  and folders the service writes; then three files of the same names as JPEG, made as JPEG into the same folder, where
  the earlier PNG results' settings files take those names, so each takes the next free number. One name's stem ends in
  a space, which the service trims. Each promise also carries the dialog's lighterRows entry (a lighter setting to fit
  memory: wired, drawn nowhere yet).
- drafts_beside: images from two folders (one file name in both), two of them in Bolt, Drafts on: the dialog opens on
  "Enhanced in each image's folder" and every result lands where the dialog said, the drafts in Enhanced\\Drafts.
- compare_versions: one image made twice (Default, then Light): Compare from the status row's button shows Before and
  the two real versions, each loaded from the service; Choose on the first marks it, and Save copies takes it.
- region_full: a 3,200 px result at 100 %: full detail is asked of the service (/api/media/<id>/region, kind=result,
  with the token) and drawn, with no failure chip; Before at 100 % asks the source's region. Then a 9,600 px result at
  25 %, where the asked region is wider than the service's 4,096 px limit (images.region_png): recorded, a known
  finding.
- mask_tint: the Protect workspace: the engine's mask from /api/mask-preview is asked with the token and painted in the
  tint (MaskTint drew it).
- region_failed: a result whose viewer copy is damaged (a stand-in for the service's region answer failing): at 100 %
  the chip says full detail did not load, with Try again; once the copy is good again, Try again draws it.

graphics card. Dry run: with V6_EARLY_FIXTURE=<fixture.json> the host plays that recording (--state-fixture) and starts no
service and no engine (host/app.py); each scenario then records which findings need the live service ("needs_live") and
which stand-ins it used ("stand_ins"), and finds every target it clicks.
Shots: with V6_EARLY_SHOTS=<dir>, <scenario>-<shot>-<W>x<H>-<pct>.png and the window's zone report (.json) at 1920 x 1080
and 1280 x 800, at the process scale (QT_SCALE_FACTOR, which tests/test_early_wp4_live.py sets from V6_EARLY_SCALE).

Harness copied from tests/qa/drive_v6.py (not imported, as the plan asks).
"""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

SCENARIO, STATE = sys.argv[1], Path(sys.argv[2])
STATE.mkdir(parents=True, exist_ok=True)
FIXTURE = os.environ.get("V6_EARLY_FIXTURE", "")
DRY = bool(FIXTURE)
SHOTS = os.environ.get("V6_EARLY_SHOTS", "")
SIZES = [(1920, 1080), (1280, 800)]

from PySide6 import QtQml, QtWidgets                      # noqa: E402
from PySide6.QtCore import QPoint, Qt, QTimer             # noqa: E402
from PySide6.QtQml import QQmlExpression                  # noqa: E402
from PySide6.QtTest import QTest                          # noqa: E402

from host import app as host                              # noqa: E402

engines = []
found = {"scenario": SCENARIO, "mode": "dry run on a fixture (no service)" if DRY else "live (demo service, fake engine)",
         "needs_live": [], "stand_ins": [], "targets": {}}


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


def jsj(code):
    return json.loads(js("JSON.stringify(" + code + ")"))


def bridge():
    return engines[0].rootContext().contextProperty("hostBridge")


def key(k, mod=Qt.NoModifier):
    QTest.keyClick(window(), k, mod)


def picture(rel, size=(320, 240)):
    """A synthetic picture (no private images) at STATE/<rel>, small unless a size is asked for."""
    from PIL import Image
    path = STATE / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    w, h = size
    if (w, h) == (320, 240):
        img = Image.new("RGB", (w, h))
        img.putdata([((x * 7) % 256, (y * 5) % 256, ((x // 16 + y // 16) % 2) * 160 + 40) for y in range(h) for x in range(w)])
    else:
        img = Image.linear_gradient("L").resize((w, h)).convert("RGB")
    img.save(path)
    return str(path)


def connected():
    return bool(js("window.tabConnected"))


def wait_images(n):
    return lambda: int(js("session.images.length")) >= n and bool(js("session.images.every(function (im) { return im.w > 0 })"))


def all_done(ids):
    return lambda: bool(js("%s.every(function (id) { var im = session.byId[id]; return im && im.run && ['done', 'failed'].indexOf(im.run.state) >= 0 })"
                           % json.dumps(ids)))


def items_under(root):
    stack = list(root.childItems()) if root is not None else []
    while stack:
        item = stack.pop(0)
        stack.extend(item.childItems())
        yield item


def named(prop, value):
    """The first visible item whose property (objectName, a11yName, text) is this value."""
    for item in items_under(window().contentItem()):
        try:
            v = item.objectName() if prop == "objectName" else item.property(prop)
        except Exception:                                    # an item without the property
            continue
        if v == value and item.isVisible() and item.width() > 0 and item.height() > 0:
            return item
    return None


def all_named(name):
    return [it for it in items_under(window().contentItem()) if it.objectName() == name and it.isVisible()]


def at(name):
    """The middle of a named target (Main.targetRect, as the capture's real input finds it), in window coordinates."""
    r = js(f"JSON.stringify(window.targetRect('{name}'))")
    r = json.loads(r) if r and r != "null" else None
    return QPoint(int(r[0] + r[2] / 2), int(r[1] + r[3] / 2)) if r else None


def click_target(name, label=None):
    """Click a named target the way a person does; records whether it was found (the dry run's first proof)."""
    pt = at(name)
    found["targets"][label or name] = pt is not None
    if pt is None:
        raise RuntimeError(f"target not found: {name}")
    QTest.mouseMove(window(), pt)
    QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, pt)


def click_item(item, label):
    found["targets"][label] = item is not None
    if item is None:
        raise RuntimeError(f"target not found: {label}")
    p = item.mapToScene(item.boundingRect().center())
    pt = QPoint(int(p.x()), int(p.y()))
    QTest.mouseMove(window(), pt)
    QTest.mouseClick(window(), Qt.LeftButton, Qt.NoModifier, pt)


def menu_index(prefix):
    texts = jsj("menus.items.map(function (i) { return i.separator ? '-' : String(i.text) })")
    return next((k for k, t in enumerate(texts) if t.startswith(prefix)), -1), texts


def shot(label):
    """The window as it stands, at each size (only with V6_EARLY_SHOTS); back to 1920 x 1080 after."""
    if not SHOTS:
        return
    out = Path(SHOTS)
    out.mkdir(parents=True, exist_ok=True)
    pct = int(round(float(os.environ.get("QT_SCALE_FACTOR", "1") or 1) * 100))
    for w, h in SIZES:
        js(f"window.minimumWidth = 0; window.minimumHeight = 0; window.width = {w}; window.height = {h}")
        for _ in range(8):
            QtWidgets.QApplication.processEvents()
            time.sleep(0.04)
        name = f"{SCENARIO}-{label}-{w}x{h}-{pct}"
        window().grabWindow().save(str(out / (name + ".png")))
        js("window.sceneReportAsk = window.sceneReportAsk + 1")
        rep = json.loads(js("window.sceneReport") or "{}")
        rep.update(name=name, walk=SCENARIO, dry=DRY)
        (out / (name + ".json")).write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    js("window.width = 1920; window.height = 1080")
    # the window lays out again at 1920 x 1080 before the walk's next click (the merge's whole-suite run with shots on:
    # clicks right after the shots missed their targets, as before the 1.5 s warm-up the walks take after any resize)
    for _ in range(30):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.05)


def size_1080():
    js("window.minimumWidth = 0; window.minimumHeight = 0; window.width = 1920; window.height = 1080")


def settle_1080():
    """The window at 1920 x 1080, then the capture's own warm-up (host/capture.py: 1.5 s) before the first click."""
    size_1080()
    yield ("sleep", 1.5)


def need(text):
    found["needs_live"].append(text)


def stand_in(text):
    found["stand_ins"].append(text)


def service_get(path):
    """The demo service's own answer (the job store), read with the window's token: the proof is the service's record."""
    import urllib.request
    b = bridge()
    req = urllib.request.Request(b.property("endpoint") + path, headers={"Authorization": "Bearer " + b.property("token")})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def written():
    """media id -> every output path the service wrote for it, oldest first (the job store's items)."""
    out = {}
    jobs = sorted(service_get("/api/jobs?limit=200").get("jobs", []), key=lambda j: str(j.get("created")))
    for job in jobs:
        for it in service_get("/api/jobs/" + job["id"]).get("items", []):
            if it.get("state") == "done" and it.get("output"):
                out.setdefault(it["media_id"], []).append(it["output"])
    return out


def norm(p):
    return str(p).replace("/", "\\").rstrip("\\").lower()


def promised():
    """What the open Upscale dialog says for each queued image: its result's name and folder."""
    return jsj("upscaleDialog.queue.map(function (im, i) { return { id: im.id, image: im.name, name: upscaleDialog.names[i],"
               " folder: upscaleDialog.destOf(im), lighter: upscaleDialog.lighterRows[i] } })")


def open_dialog(label):
    # what the commit said and where it was, so a dialog that does not open is explained in the record
    found[f"commit_{label}"] = {"rect": js("JSON.stringify(window.targetRect('commit'))"),
                                "text": str(js("String(workspace.panel.commitBand.text)")),
                                "disabled": bool(js("!!workspace.panel.commitBand.disabled")),
                                "checked": int(js("session.readyChecked.length"))}
    click_target("commit", f"commit ({label})")
    yield ("wait", lambda: bool(js("upscaleDialog.open")), 10)
    yield ("sleep", 0.6)


def start_from_dialog(label):
    click_item(named("objectName", "dialogAction1"), f"Start ({label})")
    yield ("sleep", 0.4)
    found[f"dialog_closed_{label}"] = not bool(js("upscaleDialog.open"))


def job_folders():
    """media id -> (output folder, format) of its newest job: as sent (a dry run keeps the window's requests:
    Service.qml's fixture mode), or as the service's job store holds it (live)."""
    out = {}
    if DRY:
        for r in jsj("service.sent.filter(function (r) { return r.method === 'POST' && r.path === '/api/jobs' }).map(function (r) {"
                     " return { ids: r.body.media_ids, dir: r.body.output_dir || '', format: r.body.settings.output_format || 'png8' } })"):
            for i in r["ids"]:
                out[i] = (r["dir"], r["format"])
        return out
    for job in sorted(service_get("/api/jobs?limit=200").get("jobs", []), key=lambda j: str(j.get("created"))):
        full = service_get("/api/jobs/" + job["id"])             # the store's job: output_dir, effective, items
        for it in full.get("items", []):
            eff = it.get("effective") or full.get("effective") or {}
            out[it["media_id"]] = (str(full.get("output_dir") or ""), str(eff.get("output_format") or ""))
    return out


def check_requests(label, before, fmt):
    """Each queued image's job goes to the folder the dialog said for it, in the dialog's format."""
    jobs = job_folders()
    rows = [{"image": p["image"], "promised": p["folder"], "job": (jobs.get(p["id"]) or ("", ""))[0],
             "format": (jobs.get(p["id"]) or ("", ""))[1]} for p in before]
    found[f"{label}_jobs"] = rows
    found[f"{label}_jobs_go_where_promised"] = bool(rows) and all(norm(r["job"]) == norm(r["promised"]) and r["format"] == fmt for r in rows)


def compare_promises(label, before, ids):
    """Each image's newest written result against what the dialog promised for it."""
    w = written()
    rows, same = [], True
    for p in before:
        paths = w.get(p["id"]) or []
        got = paths[-1] if paths else ""
        ok = got != "" and norm(got) == norm(p["folder"] + "\\" + p["name"])
        same = same and ok
        rows.append({"image": p["image"], "promised": p["folder"] + "\\" + p["name"], "written": got, "same": ok})
    found[f"{label}_rows"] = rows
    found[f"{label}_written_equal_promised"] = same and len(rows) == len(ids)


# ---------------------------------------------------------------------------------------------------------- scenarios
def names_written():
    """G11: the names written are the dialog's, in PNG and then for same-named files as JPEG."""
    yield ("wait", connected, 90)
    yield from settle_1080()
    if not DRY:
        paths = [picture("in/facade.png"), picture("in/court.png"), picture("in/Kitchen view .png")]
        js(f"window.addPaths({json.dumps(paths)})")
        yield ("wait", wait_images(3), 60)
        js("session.checkAll(true)")
    # a dry run keeps the recording's own checked images (S06-upscale-drafts: three Bolt drafts to one folder, one of
    # whose names an earlier draft takes), so the dialog's numbered name is exercised; all 12 would come from four
    # folders, the dialog would save each beside its image, and no name would be taken there
    ids = jsj("session.readyChecked.map(function (im) { return im.id })")
    found["queued"] = len(ids)
    yield from open_dialog("first")
    first = promised()
    found["first_promised"] = first
    found["first_format"] = str(js("upscaleDialog.format"))
    shot("dialog-first")
    yield from start_from_dialog("first")
    yield ("sleep", 1.0)
    check_requests("first", first, found["first_format"])
    if DRY:
        need("first_written_equal_promised: the service writes the results only live (a recording's jobs never run)")
    else:
        yield ("wait", all_done(ids), 240)
        compare_promises("first", first, ids)
        found["first_failed"] = jsj("%s.filter(function (id) { return session.byId[id].run.state === 'failed' })" % json.dumps(ids))
        # three more files of the same names as JPEG, in the same folder, to be made as JPEG: the first round's PNG
        # results' settings files take those names, so each takes the next free number. (New files rather than Upscale
        # again: Session.mergeJob gives an image whose run was cleared its finished run back at the next refresh.)
        js(f"window.addPaths({json.dumps([picture('in/facade.jpg'), picture('in/court.jpg'), picture('in/Kitchen view .jpg')])})")
        yield ("wait", wait_images(6), 60)
        ids = [i for i in jsj("session.images.map(function (im) { return im.id })") if i not in ids]
        js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(ids))
        found["again_queued"] = len(ids)
    yield from open_dialog("again")
    click_target("upscale_format", "Format")
    yield ("sleep", 0.4)
    k, texts = menu_index("JPEG")
    found["format_menu"] = texts
    if k < 0:
        raise RuntimeError("JPEG is not in the Format menu")
    click_target(f"menuItem:{k}", "JPEG (Format menu)")
    yield ("sleep", 0.5)
    again = promised()
    found["again_promised"] = again
    found["again_format"] = str(js("upscaleDialog.format"))
    found["again_numbered"] = str(js("upscaleDialog.numbered"))
    shot("dialog-jpeg")
    yield from start_from_dialog("again")
    yield ("sleep", 1.0)
    check_requests("again", again, "jpeg")
    if DRY:
        need("again_written_equal_promised: the JPEG run is written only live")
        return
    yield ("wait", all_done(ids), 240)
    compare_promises("again", again, ids)


def drafts_beside():
    """Drafts and beside each folder: every result where the dialog said."""
    yield ("wait", connected, 90)
    yield from settle_1080()
    if not DRY:
        paths = [picture("in/p1/hall.png"), picture("in/p1/stair.png"), picture("in/p2/garden.png"), picture("in/p2/hall.png")]
        js(f"window.addPaths({json.dumps(paths)})")
        yield ("wait", wait_images(4), 60)
        ids = jsj("session.images.map(function (im) { return im.id })")
        found["bolt_available"] = bool(js("session.rulesFast.available"))
        bolt = [i for i in ids if str(js(f"session.byId['{i}'].name")) in ("stair.png", "garden.png")]
        js("session.checkOnly(function (im) { return %s.indexOf(im.id) >= 0 })" % json.dumps(bolt))
        js("session.setMode('fast')")
        found["bolt_set"] = jsj("%s.map(function (id) { return session.byId[id].settings.mode })" % json.dumps(bolt))
    js("session.checkAll(true)")
    ids = jsj("session.readyChecked.map(function (im) { return im.id })")
    found["drafts_on"] = bool(js("window.draftsOn"))
    yield from open_dialog("beside")
    found["save_beside"] = bool(js("upscaleDialog.beside"))
    found["save_to_value"] = str(js("window.saveBeside ? 'beside' : 'one folder'"))
    found["save_to_line"] = str(js("upscaleDialog.saveToLine"))
    before = promised()
    found["promised"] = before
    found["drafts_said_in_drafts"] = all(("\\drafts" in norm(p["folder"])) == (str(js(f"session.byId['{p['id']}'].settings.mode")) != "standard")
                                         for p in before)
    shot("dialog")
    fmt = str(js("upscaleDialog.format"))
    yield from start_from_dialog("beside")
    yield ("sleep", 1.0)
    check_requests("beside", before, fmt)
    if DRY:
        need("beside_written_equal_promised: the results land in their folders only live")
        return
    yield ("wait", all_done(ids), 240)
    compare_promises("beside", before, ids)


def compare_versions():
    """Compare of two real versions, Choose, and Save copies taking the chosen one."""
    yield ("wait", connected, 90)
    yield from settle_1080()
    if not DRY:
        js(f"window.addPaths({json.dumps([picture('in/house.png', (1600, 1000))])})")
        yield ("wait", wait_images(1), 60)
        mid = str(js("session.images[0].id"))
        js(f"session.checkOnly(function (im) {{ return im.id === '{mid}' }}); window.startBatch()")
        yield ("wait", all_done([mid]), 240)
        js(f"session.upscaleAgain('{mid}'); session.setLook('Light'); window.startBatch()")
        yield ("wait", lambda: bool(js(f"(session.byId['{mid}'].versions || []).length >= 2")), 240)
    else:
        mid = str(js("session.viewedId"))
    js(f"session.view('{mid}')")
    yield ("sleep", 0.6)
    found["versions"] = jsj(f"session.byId['{mid}'].versions.map(function (v) {{ return {{ key: v.jobId + '/' + v.itemId, look: v.look, mode: v.mode, scale: v.scale }} }})")
    click_target("compareButton", "Compare (status row)")
    yield ("sleep", 2.0)
    found["view_mode"] = str(js("workspace.canvas.viewMode"))
    panes = jsj("window.paneScan()")
    found["panes"] = [{"chip": p.get("chip"), "loaded": p.get("loaded"), "failed": p.get("failed")} for p in panes]
    found["pane_count"] = len(panes)
    found["pane_sources"] = [str(it.property("source").toString()).split("token=")[0] for it in all_named("screenPicture")]
    if DRY:
        stand_in("the versions' pictures are the recording's demo results (media), not the service's proxies")
    shot("compare")
    versions = found["versions"]
    first = versions[0] if versions else None
    if first is None:
        raise RuntimeError("no version to choose")
    chip = None
    for it in items_under(window().contentItem()):
        try:
            a = str(it.property("a11yName") or "")
        except Exception:
            continue
        if a.endswith(", Choose") and it.isVisible() and f", {first['look']}" in a and "chosen" not in a:
            chip = it
            break
    click_item(chip, f"Choose on the {first['look']} version's chip")
    yield ("sleep", 0.6)
    found["chosen_key"] = str(js(f"session.chosenVersions['{mid}'] || ''"))
    found["chosen_is_first"] = found["chosen_key"] == first["key"]
    found["chips_after"] = [p.get("chip") for p in jsj("window.paneScan()")]
    # leave Compare, then Save copies of the image: the copy is made from the chosen version
    click_target("compareButton", "Compare (to leave it)")
    yield ("sleep", 0.6)
    js(f"session.checkOnly(function (im) {{ return im.id === '{mid}' }}); window.openCopies()")
    yield ("sleep", 0.8)
    found["copies_open"] = bool(js("copiesDialog.open"))
    found["copies_from"] = jsj("copiesDialog.results.map(function (r) { return r.v.jobId + '/' + r.v.itemId })")
    found["copies_take_the_chosen"] = found["copies_from"] == [found["chosen_key"]]
    js("copiesDialog.open = false")


def region_full():
    """A full-detail region at 100 % (result and Before), then 25 % on a 9,600 px result."""
    yield ("wait", connected, 90)
    yield from settle_1080()
    if not DRY:
        js(f"window.addPaths({json.dumps([picture('in/large.png', (1600, 1000))])})")
        yield ("wait", wait_images(1), 60)
        mid = str(js("session.images[0].id"))
        js(f"session.checkOnly(function (im) {{ return im.id === '{mid}' }}); window.startBatch()")
        yield ("wait", all_done([mid]), 240)
    else:
        mid = str(js("session.viewedId"))
    js(f"session.view('{mid}'); workspace.canvas.chooseView('single'); workspace.canvas.beforeOn = false")
    yield ("sleep", 0.6)
    found["result_width"] = js("workspace.canvas.vw")
    on_picture = "window.activeFocusItem === workspace.canvas"
    f6 = 0
    while not bool(js(on_picture)) and f6 < 8:
        key(Qt.Key_F6)
        f6 += 1
    found["targets"]["the picture (F6)"] = bool(js(on_picture))
    key(Qt.Key_1)
    yield ("sleep", 2.5)
    found["zoom"] = js("workspace.canvas.zoom")

    def details():
        ds = all_named("screenDetail")
        return {"drawn": len(ds), "sources": [str(d.property("source").toString()).split("token=")[0] for d in ds],
                "token": [("token=" in str(d.property("source").toString())) for d in ds],
                "failed_chip": bool(js("workspace.canvas.regionFailed"))}
    found["result_100"] = details()
    shot("result-100")
    key(Qt.Key_B)
    yield ("sleep", 2.5)
    found["before_100"] = details()
    key(Qt.Key_B)
    if DRY:
        need("result_100 and before_100 drawn: a recording answers no region (Service.qml fixture mode), so nothing is drawn")
        need("low_zoom: the 9,600 px result is made only live")
        return
    # 25 % on a 9,600 x 6,000 result: the visible box is wider than images.region_png's 4,096 px
    js(f"window.addPaths({json.dumps([picture('in/wide.png', (2400, 1500))])})")
    yield ("wait", wait_images(2), 60)
    big = str(js("session.images[1].id"))
    js(f"session.checkOnly(function (im) {{ return im.id === '{big}' }}); session.setScale(4)")
    refused = str(js(f"session.byId['{big}'].tooLarge || ''"))
    if refused:                                  # this computer's planner refuses 4x of it: said, not walked
        found["low_zoom"] = {"skipped": refused}
        return
    js("window.startBatch()")
    yield ("wait", all_done([big]), 400)
    js(f"session.view('{big}'); workspace.canvas.chooseView('single')")
    yield ("sleep", 0.6)
    js("workspace.canvas.setZoom(0.25)")
    yield ("sleep", 3.0)
    # what the shown pane asks: whether it wants full detail at this size (the drawn picture holds more pixels than its
    # display copy), and the box it asked, in result pixels (PictureView's screenDetail.box)
    panes = [p for p in all_named("picturePane")]
    asked = []
    for p in panes:
        for d in items_under(p):
            if d.objectName() == "screenDetail":
                b = d.property("box")
                asked.append(max(b.width(), b.height()) if b is not None else 0)
    found["low_zoom"] = dict(details(), width=js("workspace.canvas.vw"), zoom=js("workspace.canvas.zoom"),
                             wanted=any(bool(p.property("detailWanted")) for p in panes), asked_side=max(asked or [0]))


def mask_tint():
    """The engine's mask, asked of /api/mask-preview with the token, painted in the protect tint."""
    yield ("wait", connected, 90)
    yield from settle_1080()
    if not DRY:
        js(f"window.addPaths({json.dumps([picture('in/street.png', (1200, 800))])})")
        yield ("wait", wait_images(1), 60)
    mid = str(js("session.viewedId || session.images[0].id"))
    js(f"session.checkOnly(function (im) {{ return im.id === '{mid}' }}); session.view('{mid}')")
    yield ("sleep", 0.5)
    click_target("modeRow_standard", "Redux's mode row")
    yield ("sleep", 0.6)
    click_target("editAreas", "Edit areas")
    yield ("wait", lambda: bool(js(f"!!session.masks['{mid}']")), 200)
    yield ("sleep", 1.5)
    found["protect_tint_on"] = bool(js("workspace.canvas.protectTint"))
    found["mask_url"] = str(js(f"session.masks['{mid}'].url")).split("token=")[0]
    found["mask_url_has_token"] = DRY or "token=" in str(js(f"session.masks['{mid}'].url"))
    tints = all_named("maskTint")
    found["tint_painted"] = [bool(t.property("drawnKey")) and t.property("drawnKey") == t.property("key") for t in tints]
    found["tint_opacity"] = [t.property("tintOpacity") for t in tints]
    if DRY:
        stand_in("the mask is the recording's stand-in (v6_screens make_media), answered by Service.qml's fixture mode")
    shot("protect")


def region_failed():
    """Full detail that does not load: the chip says so with Try again; once it can load, Try again draws it."""
    yield ("wait", connected, 90)
    yield from settle_1080()
    damaged = None
    if not DRY:
        js(f"window.addPaths({json.dumps([picture('in/court.png', (1600, 1000))])})")
        yield ("wait", wait_images(1), 60)
        mid = str(js("session.images[0].id"))
        js(f"session.checkOnly(function (im) {{ return im.id === '{mid}' }}); window.startBatch()")
        yield ("wait", all_done([mid]), 240)
        v = jsj(f"session.byId['{mid}'].versions[0]")
        views = [p for p in STATE.rglob("view.jpg") if v["jobId"] in str(p) and v["itemId"] in str(p)]
        found["viewer_copy_found"] = len(views) == 1
        if len(views) != 1:
            raise RuntimeError(f"the result's viewer copy was not found: {views}")
        damaged = views[0]
        good = damaged.read_bytes()
        damaged.write_bytes(b"not a picture")
        stand_in("the region answer fails because the walk damaged the result's viewer copy (view.jpg) in its own state folder")
    else:
        mid = str(js("session.viewedId"))
        stand_in("the recording's region_error: an address with no file, as Service.qml's fixture mode answers it")
    js(f"session.view('{mid}'); workspace.canvas.chooseView('single'); workspace.canvas.beforeOn = false")
    yield ("sleep", 0.6)
    js("workspace.canvas.setZoom(1)")
    yield ("sleep", 2.5)
    found["failed_chip"] = bool(js("workspace.canvas.regionFailed"))
    found["chips"] = [p.get("chip") for p in jsj("window.paneScan()")]
    shot("failed")
    retry = next((it for it in items_under(window().contentItem())
                  if str(it.property("a11yName") or "").endswith(", Try again") and it.isVisible()), None)
    click_item(retry, "Try again (chip)")
    yield ("sleep", 2.5)
    found["failed_after_retry_while_damaged"] = bool(js("workspace.canvas.regionFailed"))
    if DRY:
        need("drawn_after_repair: the recording's region never loads, so only the failure and Try again are checked")
        return
    damaged.write_bytes(good)
    retry = next((it for it in items_under(window().contentItem())
                  if str(it.property("a11yName") or "").endswith(", Try again") and it.isVisible()), None)
    click_item(retry, "Try again (chip, repaired)")
    yield ("sleep", 2.5)
    found["failed_after_repair"] = bool(js("workspace.canvas.regionFailed"))
    found["drawn_after_repair"] = len(all_named("screenDetail"))


SCENARIOS = {"names_written": names_written, "drafts_beside": drafts_beside, "compare_versions": compare_versions,
             "region_full": region_full, "mask_tint": mask_tint, "region_failed": region_failed}


def run(gen):
    state = {"until": 0.0, "pred": None, "deadline": 0.0}

    def tick():
        try:
            now = time.monotonic()
            if now < state["until"]:
                QTimer.singleShot(30, tick)
                return
            if state["pred"] is not None:
                if not state["pred"]():
                    if now > state["deadline"]:
                        raise TimeoutError("timed out waiting")
                    QTimer.singleShot(50, tick)
                    return
                state["pred"] = None
            step = next(gen)
            if step[0] == "sleep":
                state["until"] = now + step[1]
            elif step[0] == "wait":
                state["pred"], state["deadline"] = step[1], now + step[2]
            QTimer.singleShot(10, tick)
        except StopIteration:
            print("FOUND " + json.dumps(found, default=str), flush=True)
            js("window.closingAccepted = true")
            QtWidgets.QApplication.instance().exit(0)
        except Exception as exc:                                  # report, then let the host close normally
            import traceback
            traceback.print_exc()
            print("FOUND " + json.dumps(found, default=str), flush=True)
            print("FAILED " + repr(exc), flush=True)
            js("window.closingAccepted = true")
            QtWidgets.QApplication.instance().exit(2)

    QTimer.singleShot(200, tick)


class DrivenApplication(QtWidgets.QApplication):
    def exec(self):
        run(SCENARIOS[SCENARIO]())
        return super().exec()


QtQml.QQmlApplicationEngine = CapturedEngine
QtWidgets.QApplication = DrivenApplication
args = ["--demo", "--state", str(STATE)]
if FIXTURE:
    args += ["--state-fixture", FIXTURE]
code = host.main(args)
print("EXIT", code, flush=True)
raise SystemExit(code)
