"""WP4 of the early interface lane: results, delivery, versions and the viewer.

- The Upscale dialog's Colour, bit-depth and settings-file lines come from /health output, and its halo caveat from
  out: never a constant in its place (2.1 rule 3).
- The names the dialog promises are the names the service writes: service/images.py output_candidates, fed as
  runner._encode_publish feeds it (images.safe_stem, images.OUTPUT_EXT, the runner's own suffix rule), on real files in
  the pytest folder, for the stress names, every mode, every format and taken names.
- Save copies stays the host's (host/workspace_qt.py save_copy): sRGB, never larger, never over a file, no settings file.
- A literal scan of WP4's six files: no output fact in a person's words unless it is built from a service field or is
  the host's own, each allowed line named with its reason.

No service, no host process and no engine: the QML runs in an offscreen engine with a recorded fixture (Service.qml's
fixture mode), and the service's naming functions run on files in the pytest folder.
"""
from __future__ import annotations

import io
import json
import os
import re
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCREENS = ROOT / "ui" / "qml" / "screens"
WP4_FILES = ["UpscaleDialog.qml", "SaveCopiesDialog.qml", "FileTable.qml", "CanvasView.qml", "PictureView.qml", "MaskTint.qml"]

pytest.importorskip("PySide6")


# ------------------------------------------------------------------ QML in an offscreen engine (as tests/test_v6_screens.py)
@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication.instance() or QGuiApplication([sys.argv[0]])
    yield app


_alive = []


def make(source):
    from PySide6.QtCore import QByteArray, QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    engine = QQmlEngine()
    comp = QQmlComponent(engine)
    comp.setData(QByteArray(source.encode()), QUrl.fromLocalFile(str(SCREENS / "probe.qml")))
    obj = comp.create()
    assert obj is not None, comp.errorString()
    QQmlEngine.setObjectOwnership(obj, QQmlEngine.ObjectOwnership.CppOwnership)
    _alive.append((engine, comp, obj))
    return obj


def spin(n=8):
    from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
    for _ in range(n):
        loop = QEventLoop()
        QTimer.singleShot(5, loop.quit)
        loop.exec()
        QCoreApplication.processEvents()


def js(obj, code):
    from PySide6.QtQml import QQmlEngine, QQmlExpression
    expr = QQmlExpression(QQmlEngine.contextForObject(obj), obj, code)
    value = expr.evaluate()
    if isinstance(value, tuple):
        value = None if value[1] else value[0]
    assert not expr.hasError(), expr.error().toString()
    if hasattr(value, "toVariant"):
        value = value.toVariant()
    return value


def jsj(obj, code):
    return json.loads(js(obj, "JSON.stringify(" + code + ")"))


def mid(i):
    return "m%012d" % i


# the contract's /health output and controls halo row (2.3), verbatim
OUTPUT = {"colour": "srgb", "converts_profiles": True, "processing_bits": 8, "sidecar": True,
          "name": {"stem_suffix": "_cu{F}x", "mode_suffix": {"standard": "", "fast": "_bolt", "turbo": "_turbo"}, "taken": "_{n}"}}
HALO = {"key": "halo_reduction", "label": "Halo Reduction (beta)", "default": False, "caveat_from_factor": 4}
ENGINE = {"ready": True, "workers": [{"gpu": 0, "state": "idle"}],
          "fast": {"available": True, "reason": None, "looks": ["Light", "Default"], "max_factor": 2},
          "turbo": {"available": False, "reason": "not_proven"}}
DRIVE = "P" + ":\\"                      # an invented project drive, built so no drive path is written here
OUT_DIR = DRIVE + "Projects\\Out"


def fixture(queue, *, output=OUTPUT, controls=None, versions=(), folder=DRIVE + "Projects\\Renders", engine=None):
    """A recording: the queued images (name, settings) all checked, and optionally earlier results (versions of one
    image that is not queued, so they only take their names) in their folders."""
    items, settings = [], {}
    for i, (n, s) in enumerate(queue):
        s = dict(s)
        items.append({"id": mid(i), "name": n, "path": folder + "\\" + n, "width": 1200, "height": 800, "scales": s.pop("scales", {})})
        settings[mid(i)] = s
    jobs = []
    if versions:
        holder = mid(900)
        items.append({"id": holder, "name": "holder.jpg", "path": folder + "\\holder.jpg", "width": 1200, "height": 800, "scales": {}})
        jobs.append({"id": "j0000000000aa", "created": "2026-11-20T10:00:00", "state": "done", "summary": {},
                     "items": [{"id": "i%03d" % (k + 1), "media_id": holder, "name": "holder.jpg", "state": "done", "progress": 1,
                                "output": path, "effective": {"mode": "standard", "scale": 2, "preset": "Default", "output_format": "png8"},
                                "run": {"mode": "standard", "cards": []}, "timings": {}} for k, path in enumerate(versions)]})
    health = {"engine": engine or ENGINE}
    if output is not None:
        health["output"] = output
    f = {"health": health, "inputs": {"items": items}, "jobs": {"jobs": jobs}, "item_settings": settings,
         "scene": {"checked": [mid(i) for i in range(len(queue))]}}
    if controls is not None:
        f["controls"] = controls
    return f


def dialog(qapp, fx, *, out=OUT_DIR, drafts=False, beside=False, which="UpscaleDialog"):
    src = ("import QtQuick\nItem {\n    id: root\n    width: 1920\n    height: 1080\n"
           "    property var svc: Service { fixture: FIX }\n"
           "    property var s: Session { service: root.svc }\n"
           "    property var app: QtObject {\n"
           "        property string outputFolder: OUT\n"
           "        property bool draftsOn: DRAFTS\n"
           "        property bool saveBeside: BESIDE\n"
           "        function dialogTimeWords() { return \"\" }\n"
           "        function openSaveToMenu(c) { }\n"
           "        function openFormatMenu(c, d) { }\n"
           "        function openCopyFormatMenu(c, d) { }\n"
           "        function openCopiesSaveToMenu(c, d) { }\n"
           "        function saveCopies(d) { }\n"
           "    }\n"
           "    property alias d: dlg\n"
           "    WHICH { id: dlg; session: root.s; app: root.app; width: 1920; height: 1080 }\n"
           "    Component.onCompleted: { s.loadFixture(FIX); dlg.open = true }\n}")
    # the fixture goes in last, so no word inside it is taken for a placeholder
    src = (src.replace("OUT", json.dumps(out)).replace("DRAFTS", "true" if drafts else "false")
           .replace("BESIDE", "true" if beside else "false").replace("WHICH", which).replace("FIX", json.dumps(fx)))
    obj = make(src)
    spin()
    return obj


# ================================================================== the Upscale dialog's facts (/health output, controls)
def test_colour_bit_depth_and_settings_file_are_the_services_words(qapp):
    d = dialog(qapp, fixture([("render.jpg", {"outputFormat": "png16"})]))
    assert js(d, "d.colourValue") == "sRGB"
    assert js(d, "d.colourLine") == "Adobe RGB and P3 sources are converted."
    assert js(d, "d.formatLine") == "16-bit file, processed in 8-bit."
    assert js(d, "d.sidecarShown") is True
    assert js(d, "d.sidecarValue") == "Beside each result"
    # the drawn wells and lines follow them (the capture's report holds what is drawn)
    assert js(d, "d.colourShown") is True
    js(d, "d.format = 'tiff16'")
    assert js(d, "d.formatLine") == "16-bit file, processed in 8-bit."
    js(d, "d.format = 'jpeg'")
    assert js(d, "d.formatLine") == "Transparency is filled in a JPEG."     # a format's own fact, not the service's
    js(d, "d.format = 'png8'")
    assert js(d, "d.formatLine") == ""


def test_with_no_output_answer_the_dialog_leaves_those_lines_out(qapp):
    """Absent means unknown (2.1 rule 3): no colour, no bit-depth caveat and no settings file is said."""
    d = dialog(qapp, fixture([("render.jpg", {"outputFormat": "png16"})], output=None))
    assert js(d, "d.colourValue") == "" and js(d, "d.colourLine") == "" and js(d, "d.colourShown") is False
    assert js(d, "d.formatLine") == ""
    assert js(d, "d.sidecarShown") is False


@pytest.mark.parametrize("output, colour, line, bits, sidecar", [
    (dict(OUTPUT, colour="display-p3"), "", "", "16-bit file, processed in 8-bit.", True),
    (dict(OUTPUT, converts_profiles=False), "sRGB", "", "16-bit file, processed in 8-bit.", True),
    (dict(OUTPUT, processing_bits=16), "sRGB", "Adobe RGB and P3 sources are converted.", "", True),  # nothing to warn of
    (dict(OUTPUT, sidecar=False), "sRGB", "Adobe RGB and P3 sources are converted.", "16-bit file, processed in 8-bit.", False),
    ({k: v for k, v in OUTPUT.items() if k != "processing_bits"}, "sRGB", "Adobe RGB and P3 sources are converted.", "", True),
])
def test_each_output_field_decides_only_its_own_line(qapp, output, colour, line, bits, sidecar):
    d = dialog(qapp, fixture([("render.jpg", {"outputFormat": "png16"})], output=output))
    assert js(d, "d.colourValue") == colour
    assert js(d, "d.colourLine") == line
    assert js(d, "d.formatLine") == bits
    assert js(d, "d.sidecarShown") is sidecar


def halo_dialog(qapp, scale, control):
    q = [("render-%d.jpg" % i, {"scale": scale, "haloReduction": True}) for i in range(2)]
    return dialog(qapp, fixture(q, controls=None if control is None else {"halo_reduction": control}))


@pytest.mark.parametrize("scale, control, line", [
    (4, HALO, "May lighten thin dark lines from 4\u00d7."),
    (2, HALO, "Softens light and dark outlines at edges."),
    (4, dict(HALO, caveat_from_factor=6), "Softens light and dark outlines at edges."),
    (6, dict(HALO, caveat_from_factor=6), "May lighten thin dark lines from 6\u00d7."),
    # listed with no figure: the caveat's factor is unknown, so the sentence that names it is left out
    (8, {k: v for k, v in HALO.items() if k != "caveat_from_factor"}, "Softens light and dark outlines at edges."),
    (4, None, "This engine can't reduce halos yet, so these images run without it."),
])
def test_the_halo_caveat_comes_from_the_controls_answer(qapp, scale, control, line):
    d = halo_dialog(qapp, scale, control)
    assert js(d, "d.haloShown") is True
    assert js(d, "d.haloLine") == line


def test_turbo_images_with_the_stored_choice_say_why_they_run_without_it(qapp):
    """
    chosen), the dialog says Turbo has not been tested with it, never that the engine can't reduce halos; unlisted, the
    engine's reason stays."""
    turbo = dict(ENGINE, turbo={"available": True, "reason": None, "message": None, "looks": ["Default"], "max_factor": 2,
                                "split": False, "max_mp": 9.8})
    q = [("render-%d.jpg" % i, {"mode": "turbo", "scale": 2, "haloReduction": True}) for i in range(2)]
    d = dialog(qapp, fixture(q, controls={"halo_reduction": HALO}, engine=turbo))
    assert js(d, "d.haloCount") == 0 and js(d, "d.haloShown") is True
    assert js(d, "d.haloLine") == "Not tested with Turbo yet, so these images run without it."
    d = dialog(qapp, fixture(q, controls=None, engine=turbo))
    assert js(d, "d.haloLine") == "This engine can't reduce halos yet, so these images run without it."


def test_a_ram_limited_image_is_known_to_the_dialog_with_the_services_sentence(qapp):
    """
    the plan's own sentence (text.notes[0]); an answer with no flag says nothing."""
    note = "Uses a lighter setting to fit this computer's memory."
    limited = {"2": {"ok": True, "ram_limited": True, "text": {"notes": [note]},
                     "warnings": [{"code": "ram_limited", "gpus": [], "measured": False, "message": note}]}}
    plain = {"2": {"ok": True, "ram_limited": False, "text": {"notes": []}, "warnings": []}}
    unflagged = {"2": {"ok": True, "text": {"notes": ["Later passes use a lighter setting at this size."]}}}
    d = dialog(qapp, fixture([("a.jpg", {"scales": limited}), ("b.jpg", {"scales": plain}), ("c.jpg", {"scales": unflagged})]))
    assert jsj(d, "d.lighterRows") == [note, "", ""]
    assert js(d, "d.lighterCount") == 1


# ================================================================== names: the dialog's against the service's
def runner_suffix(mode):
    """The suffix runner._encode_publish gives output_candidates (service/runner.py, pinned below; v6 Turbo: its one rule,
    runner.mode_suffix)."""
    return {"fast": "_bolt", "turbo": "_turbo"}.get(mode, "")


RUNNER_SUFFIX_LINE = "suffix = mode_suffix((it.get('run') or {}).get('mode') or self._item_mode(job, it))"


def test_the_runners_suffix_rule_is_the_one_this_test_mirrors():
    assert RUNNER_SUFFIX_LINE in (ROOT / "service" / "runner.py").read_text(encoding="utf-8"), \
        "runner._encode_publish's suffix rule changed: update runner_suffix() and the Turbo case below"
    from service import runner
    assert all(runner.mode_suffix(m) == runner_suffix(m) for m in ("standard", "fast", "turbo"))


def service_writes(folder, queue, existing=()):
    """The names the service writes: each result published in queue order beside its settings file, after the results
    that are already there (each with its own settings file, as the service writes them)."""
    from service import images
    folder.mkdir(parents=True, exist_ok=True)
    for name in existing:
        (folder / name).write_bytes(b"x")
        (folder / (name.rsplit(".", 1)[0] + ".json")).write_bytes(b"{}")
    out = []
    for name, scale, mode, fmt in queue:
        path, side = next(images.output_candidates(folder, images.safe_stem(name), scale, images.OUTPUT_EXT[fmt],
                                                   suffix=runner_suffix(mode)))
        path.write_bytes(b"x")
        side.write_bytes(b"{}")
        out.append(path.name)
    return out


def dialog_names(qapp, queue, existing=(), drafts=False, engine=None):
    q = [(name, {"scale": scale, "mode": mode, "outputFormat": fmt}) for name, scale, mode, fmt in queue]
    d = dialog(qapp, fixture(q, versions=[OUT_DIR + "\\" + e for e in existing], engine=engine), drafts=drafts)
    return jsj(d, "d.names")


def stress_names():
    sys.path.insert(0, str(ROOT / "tools"))
    import v6_screens
    return [n for n, _w, _h in v6_screens.IMAGES] + list(v6_screens.STRESS_NAMES)


# names a person's files can have whose stem the service cuts or trims (service/images.py safe_stem)
EDGE_NAMES = ["Kitchen view .jpg", "Render final..png", "  Lobby.jpg", "B" * 151 + ".jpg", ".png", "v1.2 street.tif"]


@pytest.mark.parametrize("mode", ["standard", "fast"])
@pytest.mark.parametrize("fmt", ["png8", "png16", "tiff16", "jpeg"])
def test_the_dialogs_names_are_the_names_the_service_writes(qapp, tmp_path_factory, mode, fmt):
    """G11's unit form: the stress names, the studio names and names the service trims, every format, Redux and Bolt,
    one batch into one folder (the studio and stress lists share six names, so those take the next free number)."""
    names = stress_names() + EDGE_NAMES
    queue = [(n, 2, mode, fmt) for n in names]
    assert dialog_names(qapp, queue) == service_writes(tmp_path_factory.mktemp("n"), queue)


@pytest.mark.parametrize("fmt", ["png8", "tiff16", "jpeg"])
def test_a_taken_name_is_taken_in_every_format_as_the_service_counts_it(qapp, tmp_path_factory, fmt):
    """The service skips a name whose result or settings file (<name>.json) is in the folder, so an earlier PNG result
    """
    existing = ["Sample02_Gallery_Int_V03_cu2x.png", "Sample02_Gallery_Int_V03_cu2x_2.png", "Sample02_Gallery_Int_V01_cu2x_bolt.png",
                "Sample01_View-01_cu4x.jpg"]
    queue = [("Sample02_Gallery_Int_V03.jpg", 2, "standard", fmt), ("Sample02_Gallery_Int_V01.jpg", 2, "fast", fmt),
             ("Sample02_Gallery_Int_V01.jpg", 2, "standard", fmt), ("Sample01_View-01.png", 4, "standard", fmt),
             ("Sample01_View-01.png", 2, "standard", fmt), ("Sample02_Gallery_Int_V03.jpg", 2, "standard", fmt)]
    assert dialog_names(qapp, queue, existing) == service_writes(tmp_path_factory.mktemp("t"), queue, existing)


def test_drafts_take_their_names_in_the_drafts_folder(qapp, tmp_path_factory):
    """With drafts on, a Bolt result goes to Drafts under the output folder (Session.destinationOf), where an earlier
    draft's name is taken; a Redux result of the same image goes to the output folder, where it is not."""
    q = [("Sample01_View-01.jpg", {"mode": "fast"}), ("Sample01_View-01.jpg", {"mode": "standard"})]
    d = dialog(qapp, fixture(q, versions=[OUT_DIR + "\\Drafts\\Sample01_View-01_cu2x_bolt.png"]), drafts=True)
    root = tmp_path_factory.mktemp("d")
    drafts = service_writes(root / "Drafts", [("Sample01_View-01.jpg", 2, "fast", "png8")], ["Sample01_View-01_cu2x_bolt.png"])
    finals = service_writes(root, [("Sample01_View-01.jpg", 2, "standard", "png8")])
    assert jsj(d, "d.names") == drafts + finals


def test_turbo_names_are_the_names_the_service_writes(qapp, tmp_path_factory):
    queue = [("Sample01_View-01.jpg", 2, "turbo", "png8")]
    # the recording reports Turbo as the service does while it is on: in a build without Turbo ('not_proven') a stored Turbo
    # setting goes on in Redux (turbo:qa-fix), so its name would rightly be Redux's
    on = dict(ENGINE, turbo={"available": True, "reason": None, "looks": ["Default"], "max_factor": 2})
    assert dialog_names(qapp, queue, engine=on) == service_writes(tmp_path_factory.mktemp("u"), queue)


# ------------------------------------------------------------------ logic.js resultName itself (WP2's file, guarded here)
@pytest.fixture(scope="module")
def logic(qapp):
    obj = make('import QtQuick\nimport "logic.js" as L\nQtObject { function call(name, args) { return L[name].apply(null, args) } }')
    from PySide6.QtCore import Q_ARG, Q_RETURN_ARG, QMetaObject

    def call(name, *args):
        v = QMetaObject.invokeMethod(obj, "call", Q_RETURN_ARG("QVariant"), Q_ARG("QVariant", name), Q_ARG("QVariant", list(args)))
        return v.toVariant() if hasattr(v, "toVariant") else v
    yield call


@pytest.mark.parametrize("mode", ["standard", "fast"])
@pytest.mark.parametrize("fmt", ["png8", "png16", "tiff16", "jpeg"])
def test_logic_result_name_is_the_services_name_for_the_studio_and_stress_names(logic, tmp_path_factory, mode, fmt):
    """L.resultName (logic.js:408-414), the rule both sides share, with the taken names as they are written."""
    root = tmp_path_factory.mktemp("l")
    for k, name in enumerate(dict.fromkeys(stress_names())):
        assert logic("resultName", name, 2, mode, fmt, {}) == service_writes(root / str(k), [(name, 2, mode, fmt)])[0], name
    taken = ["Sample02_Gallery_Int_V03_cu4x%s.png" % runner_suffix(mode), "Sample02_Gallery_Int_V03_cu4x%s_2.png" % runner_suffix(mode)]
    want = service_writes(root / "taken", [("Sample02_Gallery_Int_V03.jpg", 4, mode, "png8")], taken)[0]
    assert logic("resultName", "Sample02_Gallery_Int_V03.jpg", 4, mode, "png8", {t.lower(): True for t in taken}) == want


@pytest.mark.xfail(strict=True, reason="logic.js:409 strips the last extension only; service/images.py safe_stem also trims "
                   "spaces and dots, cuts the stem at 150 characters and keeps a leading dot. The Upscale dialog passes the "
                   "service's stem (UpscaleDialog.serviceStem), so its names hold; resultName's other callers (FileTable's "
                   "fallback) do not")
def test_logic_result_name_trims_the_stem_as_the_service_does(logic, tmp_path_factory):
    root = tmp_path_factory.mktemp("e")
    for k, name in enumerate(EDGE_NAMES):
        assert logic("resultName", name, 2, "standard", "png8", {}) == service_writes(root / str(k), [(name, 2, "standard", "png8")])[0], name


# ================================================================== Save copies: the host's (host/workspace_qt.py)
def _s15(v):
    return struct.pack(">i", int(round(v * 65536)))


def matrix_profile(r, g, b, gamma=2.2, desc=b"Wide gamut test RGB"):
    """A minimal ICC v2 matrix/TRC display profile (a non-sRGB source profile for the colour test)."""
    def tag_xyz(xyz):
        return b"XYZ " + b"\0" * 4 + b"".join(_s15(c) for c in xyz)
    curv = b"curv" + b"\0" * 4 + struct.pack(">IH", 1, int(round(gamma * 256))) + b"\0\0"
    text = b"desc" + b"\0" * 4 + struct.pack(">I", len(desc) + 1) + desc + b"\0" + b"\0" * 8 + b"\0" * 3 + b"\0" * 67
    tags = [(b"desc", text), (b"wtpt", tag_xyz((0.9642, 1.0, 0.8249))), (b"rXYZ", tag_xyz(r)), (b"gXYZ", tag_xyz(g)),
            (b"bXYZ", tag_xyz(b)), (b"rTRC", curv), (b"gTRC", curv), (b"bTRC", curv)]
    offset = 128 + 4 + 12 * len(tags)
    table, data = b"", b""
    for sig, body in tags:
        while len(body) % 4:
            body += b"\0"
        table += sig + struct.pack(">II", offset + len(data), len(body))
        data += body
    size = offset + len(data)
    header = (struct.pack(">I", size) + b"\0" * 4 + struct.pack(">I", 0x02100000) + b"mntrRGB XYZ " + b"\0" * 12 + b"acsp"
              + b"\0" * 24 + b"\0" * 4 + _s15(0.9642) + _s15(1.0) + _s15(0.8249) + b"\0" * 48)
    assert len(header) == 128
    return header + struct.pack(">I", len(tags)) + table + data


# Adobe RGB (1998)'s primaries, adapted to D50 as ICC profiles carry them
WIDE = matrix_profile((0.60974, 0.31111, 0.01947), (0.20528, 0.62567, 0.06087), (0.14919, 0.06322, 0.74457))


def test_a_copy_of_a_wide_gamut_result_is_converted_to_srgb(tmp_path):
    """The host's colour fact (SaveCopiesDialog: "Copies are saved in sRGB. A result with another profile is converted."):
    a result carrying a non-sRGB profile is converted, pixel for pixel as LittleCMS converts it, and the copy carries
    no other profile."""
    pytest.importorskip("PIL")
    from PIL import Image, ImageCms
    from host.workspace_qt import save_copy
    src = tmp_path / "wide_cu2x.png"
    Image.new("RGB", (48, 24), (40, 190, 70)).save(src, icc_profile=WIDE)
    out = tmp_path / "copies"
    out.mkdir()
    copy, notes = save_copy(src, out, "wide_cu2x_client", "png8", 92, 0)
    assert notes == ["converted to sRGB"]
    with Image.open(src) as im:
        want = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(WIDE)), ImageCms.createProfile("sRGB"),
                                         outputMode="RGB").getpixel((5, 5))
    with Image.open(copy) as c:
        got = c.convert("RGB").getpixel((5, 5))
        icc = c.info.get("icc_profile")
    assert got != (40, 190, 70)                                # not left as it was
    assert all(abs(a - b) <= 1 for a, b in zip(got, want)), (got, want)
    if icc:                                                    # an embedded profile, if any, is sRGB's
        assert "srgb" in ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(io.BytesIO(icc))).lower()


def test_a_copy_is_never_larger_never_over_a_file_and_has_no_settings_file(tmp_path):
    pytest.importorskip("PIL")
    from PIL import Image
    from host.workspace_qt import save_copy
    src = tmp_path / "master_cu2x.png"
    Image.new("RGB", (400, 200), (120, 140, 160)).save(src)
    out = tmp_path / "copies"
    out.mkdir()
    (out / "master_cu2x_client.jpg").write_bytes(b"a file already there")
    a, _ = save_copy(src, out, "master_cu2x_client", "jpeg", 92, 4000)       # asked larger: kept at its own size
    b, _ = save_copy(src, out, "master_cu2x_client", "tiff16", 92, 100)
    assert (out / "master_cu2x_client.jpg").read_bytes() == b"a file already there"
    assert a.name == "master_cu2x_client_2.jpg" and Image.open(a).size == (400, 200)
    assert b.name == "master_cu2x_client.tif" and Image.open(b).size == (100, 50)
    assert sorted(p.name for p in out.iterdir()) == ["master_cu2x_client.jpg", "master_cu2x_client.tif", "master_cu2x_client_2.jpg"]


@pytest.mark.xfail(strict=True, reason="host/workspace_qt.py:86 converts every copy to 8-bit RGB before saving, so a "
                   "'PNG 16-bit' or 'TIFF 16-bit' copy is an 8-bit file; SaveCopiesDialog's format names and its line "
                   "\"a 16-bit copy holds 8-bit detail\" overstate it")
@pytest.mark.parametrize("fmt", ["png16", "tiff16"])
def test_a_16_bit_copy_is_a_16_bit_file(tmp_path, fmt):
    pytest.importorskip("PIL")
    import numpy as np
    from PIL import Image
    from host.workspace_qt import save_copy
    from service import images
    src = tmp_path / "master_cu2x.png"
    images.write_png16(src, (np.arange(48 * 24 * 3).reshape(24, 48, 3) * 37 % 65536).astype("uint16"))
    copy, _ = save_copy(src, tmp_path, "master_cu2x_client", fmt, 92, 0)
    if copy.suffix == ".png":
        assert copy.read_bytes()[24] == 16                     # the PNG header's bit depth
    else:
        with Image.open(copy) as c:
            assert tuple(c.tag_v2.get(258)) == (16, 16, 16)


def test_save_copies_says_the_results_bit_depth_from_the_service(qapp):
    """SaveCopiesDialog's "The results are 8-bit" is the service's processing_bits; the rest of its facts are the host's."""
    def copies(output):
        q = [("render.jpg", {})]
        fx = fixture(q, output=output)
        fx["jobs"]["jobs"].append({"id": "j0000000000ab", "created": "2026-11-20T11:00:00", "state": "done", "summary": {},
                                   "items": [{"id": "i001", "media_id": mid(0), "name": "render.jpg", "state": "done", "progress": 1,
                                              "output": OUT_DIR + "\\render_cu2x.png",
                                              "effective": {"mode": "standard", "scale": 2, "preset": "Default", "output_format": "png8"},
                                              "run": {"mode": "standard", "cards": []}, "timings": {}}]})
        d = dialog(qapp, fx, which="SaveCopiesDialog")
        js(d, "d.format = 'png16'")
        return d
    d = copies(OUTPUT)
    assert js(d, "d.results.length") == 1
    assert js(d, "d.bitDepthLine") == "The results are 8-bit, so a 16-bit copy holds 8-bit detail."
    assert js(copies(None), "d.bitDepthLine") == ""
    assert js(copies(dict(OUTPUT, processing_bits=16)), "d.bitDepthLine") == ""


# ================================================================== the literal scan of WP4's six files
# Output facts a person reads: a colour space, a bit depth, the settings file, a scale or size figure, a limit, the
# name rule's fixed part. A match is allowed only by a ruling below.
FACTS = [
    ("colour", re.compile(r"\bsRGB\b|Adobe RGB|\bP3\b")),
    ("bit depth", re.compile(r"\d+-bit")),
    ("settings file", re.compile(r"^Beside each result$|(?i:no settings file)|have none")),
    ("scale figure", re.compile(r"\d\s*\u00d7|\u00d7\s*\d|\bfrom \d")),
    ("size or time figure", re.compile(r"\d[\d,.]*\s*(MP|GB|MB|px|min)\b")),
    ("name rule", re.compile(r"_cu\b|_cu\d|^_cu$")),
]
# (file, words, a pattern the same line must hold, the reason). A guard proves the words are said only when the
# service's field says so; None marks the host's own facts (Save copies is the host's code: plan 1.1).
RULINGS = [
    ("UpscaleDialog.qml", "sRGB", r'colour === "srgb"', "said only when /health output.colour is srgb (colourValue)"),
    ("UpscaleDialog.qml", "Adobe RGB and P3 sources are converted.", r"converts_profiles === true",
     "said only when /health output.converts_profiles is true (colourLine)"),
    ("UpscaleDialog.qml", "Beside each result", r"sidecarShown", "said only when /health output.sidecar is true (sidecarValue)"),
    ("UpscaleDialog.qml", "Copies made with Save copies have none.", r"sidecarShown",
     "the host's fact (Save copies writes no settings file), said only beside the service's settings-file line"),
    ("SaveCopiesDialog.qml", "PNG 8-bit", None, "the host's copy formats' names (host/workspace_qt.py FORMATS)"),
    ("SaveCopiesDialog.qml", "PNG 16-bit", None, "the host's copy formats' names (host/workspace_qt.py FORMATS)"),
    ("SaveCopiesDialog.qml", "TIFF 16-bit", None, "the host's copy formats' names (host/workspace_qt.py FORMATS)"),
    ("SaveCopiesDialog.qml", "-bit, so a 16-bit copy holds ", r"processingBits",
     "the copy format's own depth; the results' depth beside it is /health output.processing_bits"),
    ("SaveCopiesDialog.qml", "sRGB", None, "the host's fact: save_copy converts every copy to sRGB"),
    ("SaveCopiesDialog.qml", "Copies are saved in sRGB. A result with another profile is converted. The masters stay as they are.",
     None, "the host's fact: save_copy converts every copy to sRGB and never touches the master"),
    ("SaveCopiesDialog.qml", "A taken name gets the next free number. No settings file is written.", None,
     "the host's fact: save_copy's free_name, and no settings file"),
]


def literals(text):
    """(line, string) for every double-quoted string in QML/JS code, comments left out."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        i, cur, in_str = 0, [], False
        while i < len(line):
            ch = line[i]
            if in_str:
                if ch == "\\" and i + 1 < len(line):
                    cur.append(line[i:i + 2])
                    i += 2
                    continue
                if ch == '"':
                    out.append((n, "".join(cur)))
                    cur, in_str = [], False
                else:
                    cur.append(ch)
            elif ch == '"':
                in_str = True
            elif line.startswith("//", i) and (i == 0 or line[i - 1] in " \t;{}),"):
                break
            i += 1
    return out


def scan(name, text):
    lines = text.splitlines()
    rows = []
    for n, s in literals(text):
        s = s.replace("\\u00d7", "\u00d7")
        for kind, pat in FACTS:
            if pat.search(s):
                ruling = next((r for r in RULINGS if r[0] == name and r[1] == s
                               and (r[2] is None or re.search(r[2], lines[n - 1]))), None)
                if ruling is None:
                    rows.append((name, n, kind, s))
                break
    return rows


def test_no_output_fact_is_hard_coded_in_wp4s_files():
    rows = []
    for f in WP4_FILES:
        rows += scan(f, (SCREENS / f).read_text(encoding="utf-8"))
    assert rows == [], "\n".join("%s:%d %s: %r" % r for r in rows)


def test_the_scan_finds_each_kind_of_fact():
    """
    SaveCopiesDialog.qml :78) are each found."""
    ref_lines = "\n".join([
        '        : (queue.some(function (im) { return im.settings.scale >= 4 }) ? "May lighten thin dark lines from 4×." : "Softens light and dark outlines at edges."))',
        '        queue.forEach(function (im) { var s = "_cu" + im.settings.scale + "x" + (L.MODE_SUFFIX[im.settings.mode] || ""); if (seen.indexOf(s) < 0) seen.push(s) })',
        '                text: dlg.format === "png16" || dlg.format === "tiff16" ? "16-bit file, processed in 8-bit." : (dlg.format === "jpeg" ? "Transparency is filled in a JPEG." : "")',
        '            AeWell { fact: true; width: parent.width; onFloat: true; label: "Colour"; value: "sRGB" }',
        '                text: "Adobe RGB and P3 sources are converted."',
        '            AeWell { fact: true; width: parent.width; onFloat: true; label: "Settings file"; value: "Beside each result" }',
        '        AeText { width: 1 // "comment 8-bit"',
        '                 text: "The results are 8-bit, so a 16-bit copy holds 8-bit detail." }',
        '    readonly property string x: "Results up to 150 MP."',
    ])
    kinds = [(n, k) for _f, n, k, _s in scan("UpscaleDialog.qml", ref_lines)]
    assert kinds == [(1, "scale figure"), (2, "name rule"), (3, "bit depth"), (4, "colour"), (5, "colour"), (6, "settings file"),
                     (8, "bit depth"), (9, "size or time figure")], kinds


def test_every_ruling_still_names_a_line():
    """A ruling with nothing left to allow is removed, so the list says what the files hold."""
    for f, words, guard, _why in RULINGS:
        text = (SCREENS / f).read_text(encoding="utf-8")
        lines = text.splitlines()
        assert any(s == words and (guard is None or re.search(guard, lines[n - 1])) for n, s in literals(text)), (f, words)


# ================================================================== the viewer's pictures carry the session token
def test_every_picture_address_in_wp4s_files_carries_the_token():
    """A picture the engine serves (thumb, proxy, region, live canvas, mask) needs the session token, which
    Service.mediaUrl adds (Service.qml:29-51) and Service.url does not (:23-27): 5.0.2-beta.2 fixed a zoomed viewer whose
    full-detail tiles were refused (401) because they were built with url(). No WP4 file builds an address with url()."""
    rows = []
    for f in WP4_FILES:
        for n, line in enumerate((SCREENS / f).read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\bservice\.url\(", line):
                rows.append("%s:%d %s" % (f, n, line.strip()))
    assert rows == [], "\n".join(rows)
    canvas = (SCREENS / "CanvasView.qml").read_text(encoding="utf-8")
    assert canvas.count("service.mediaUrl(") >= 5, "CanvasView builds its source, result, region and live addresses with mediaUrl"
