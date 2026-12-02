"""WP6 of the v6 early interface lane: Preferences, setup, repair and the host.

Nothing here starts the service, an engine, a worker or a host process. QML runs in an engine in this process with no
window; the demo installation serves its stand-in files from 127.0.0.1 in this process and writes only under pytest's
own folder.

- Preferences: every limit a person reads on its pages comes from the service (the scale and Look reasons from
  L.modeRules("fast", health), the memory radio's figure from engine.memory.auto_balanced_max_gb), and with the field
  absent the words name no figure (the plan's rule 2.1.3). A literal scan of the six WP6 interface files fails on a
  figure written into a person's words.
- Graphics: each machine's own cards and memory profile, from /api/settings and /health (the 64 GB PC, the 32 GB PC
- Setup and Repair as modal flows from the host's bridges: the real InstallationBridge running the demo installation
  (host/demo_setup.py: the real steps of host/installation.py and the real transfer of host/model_setup.py), with the
  setup card and the Repair card bound to it. A repair keeps the installation usable while it runs, so the window shows
  the Repair card and not first-run setup; the Repair card closes when the repair ends.
- The host contract, unchanged: the token file, ports 18950-18969, the owned process in a Windows Job, demo never
  writing production, one instance per state folder, and --setup-walk refused outside demo and smoke runs.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCREENS = ROOT / "ui" / "qml" / "screens"
WP6_QML = [SCREENS / "PreferencesDialog.qml", SCREENS / "Prefs.qml", SCREENS / "PageRow.qml", SCREENS / "SetupFlow.qml",
           SCREENS / "RepairCard.qml", ROOT / "ui" / "qml" / "SetupView.qml"]

pytest.importorskip("PySide6")
sys.path.insert(0, str(ROOT / "tools"))


# ---------------------------------------------------------------------------------------------- the literal scan
# A figure with a unit inside a string literal is a limit, a size or a time a person reads. Each one left in the six
# files must be built from a service field; none may be written in.
FIGURE = re.compile(r"\d[\d,.]*\s*(?:×|x\b|GB|MB|MP|px|min\b|s\b|%|GiB|MiB|K\b)")
STRING = re.compile(r'"((?:[^"\\\n]|\\.)*)"')


def literal_figures(path):
    rows = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        code = line.split("//", 1)[0] if not line.lstrip().startswith("//") else ""
        for m in STRING.finditer(code):
            if FIGURE.search(m.group(1)):
                rows.append(f"{path.name}:{n}: {m.group(1)}")
    return rows


def test_no_limit_figure_is_written_into_a_persons_words_in_the_wp6_files():
    rows = [r for p in WP6_QML for r in literal_figures(p)]
    assert rows == [], rows


def test_the_scan_finds_what_it_is_for(tmp_path):
    probe = tmp_path / "probe.qml"
    probe.write_text('Item { property string a: "4× and above are Redux only."\n'
                     '    property string b: "For 16 GB cards and very large images. Slower."\n'
                     '    property string c: "Shown " + n + " GB"   // a figure built from a field is not a literal\n}\n',
                     encoding="utf-8")
    assert [r.split(": ", 1)[1] for r in literal_figures(probe)] == ["4× and above are Redux only.",
                                                                     "For 16 GB cards and very large images. Slower."]


# ---------------------------------------------------------------------------------------------- Preferences in QML
@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([sys.argv[0]])


def spin(qapp, ms=60):
    from PySide6.QtCore import QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
    qapp.processEvents()


@pytest.fixture(scope="module")
def machines():
    import early_wp6_screens as w
    return w


def prefs_words(qapp, w, fixture, page, draft=None):
    """The words the Preferences dialog shows on one page for a fixture (drawn and in its tips), from the probe."""
    probe = w.PrefsProbe(ROOT / "ui" / "qml", fixture)
    try:
        got = probe.page(page, draft=draft, spin=lambda: spin(qapp))
    finally:
        probe.close()
    assert got["warnings"] == [], got["warnings"]          # a capture shot fails on any QML warning; so does this
    return got


@pytest.mark.parametrize("machine", ["128gb", "64gb", "32gb", "12gbcard"])
def test_the_scale_and_look_reasons_come_from_the_engines_answer(qapp, machines, machine):
    f = machines.machine_fixture(machine)
    got = prefs_words(qapp, machines, f, "New images", draft={"nMode": "fast"})
    assert got["cells"]["Scale"] == {"2×": "", "4×": "4× and above are Redux only.", "6×": "4× and above are Redux only.",
                                     "8×": "4× and above are Redux only."}, got["cells"]
    assert got["cells"]["Look"]["Strong"] == "Strong, Heavy and Extreme are Redux only.", got["cells"]
    assert got["cells"]["Look"]["Default"] == ""


def test_a_new_bolt_figure_moves_the_reason_with_it(qapp, machines):
    f = machines.machine_fixture("64gb")
    f["health"]["engine"]["fast"].update(max_factor=4, looks=["Light", "Default", "Strong"])
    got = prefs_words(qapp, machines, f, "New images", draft={"nMode": "fast"})
    assert got["cells"]["Scale"] == {"2×": "", "4×": "", "6×": "6× and above are Redux only.", "8×": "6× and above are Redux only."}
    assert got["cells"]["Look"]["Strong"] == "" and got["cells"]["Look"]["Heavy"] == "Heavy and Extreme are Redux only."


def test_with_no_figure_from_the_engine_no_figure_is_said(qapp, machines):
    f = machines.machine_fixture("64gb")
    f["health"]["engine"]["fast"].pop("max_factor")
    f["health"]["engine"]["fast"].pop("looks")
    f["health"]["engine"]["memory"].pop("auto_balanced_max_gb")
    got = prefs_words(qapp, machines, f, "New images", draft={"nMode": "fast"})
    scale_tips = [t for t in got["cells"]["Scale"].values() if t]
    assert all(not re.search(r"\d", t) for t in scale_tips), scale_tips
    graphics = prefs_words(qapp, machines, f, "Graphics")
    assert "For smaller cards and very large images. Slower." in graphics["drawn"], graphics["drawn"]
    assert not any("GB cards" in t for t in graphics["drawn"])


@pytest.mark.parametrize("machine", ["128gb", "64gb", "32gb", "12gbcard"])
def test_the_memory_radio_says_the_services_own_rule(qapp, machines, machine):
    got = prefs_words(qapp, machines, machines.machine_fixture(machine), "Graphics")
    assert "For cards up to 24 GB and very large images. Slower." in got["drawn"], got["drawn"]
    assert not any("16 GB cards" in t for t in got["drawn"])


@pytest.mark.parametrize("machine,cards,auto,split_reason", [
    ("128gb", ["GPU 1", "NVIDIA GeForce RTX 5090, 32 GB", "GPU 2", "NVIDIA GeForce RTX 5090, 32 GB"],
     "Uses the original settings on both GPUs now.", ""),
    ("64gb", ["GPU 1", "NVIDIA GeForce RTX 5090, 32 GB"], "Uses the original settings now.", "This computer has one graphics card."),
    ("32gb", ["GPU 1", "NVIDIA GeForce RTX 4070 Ti SUPER, 16 GB"], "Uses less memory now.", "This computer has one graphics card."),
    ("12gbcard", ["GPU 1", "NVIDIA GeForce RTX 3060, 12 GB"], "Uses less memory now.", "This computer has one graphics card."),
])
def test_the_graphics_page_shows_each_machines_own_figures(qapp, machines, machine, cards, auto, split_reason):
    got = prefs_words(qapp, machines, machines.machine_fixture(machine), "Graphics")
    drawn = got["drawn"]
    assert [t for t in drawn if t.startswith("GPU ") or t.startswith("NVIDIA ")] == cards, drawn
    assert auto in drawn, drawn
    assert (split_reason in got["tips"]) == bool(split_reason), got["tips"]
    # one card: the switch can't act, so it is off and its sentence is why (AeSwitchRow: a disabled row says why in its
    split = got["switches"]["Use both GPUs for one image"]
    if split_reason:
        assert split == {"chosen": False, "disabled": True, "sentence": split_reason}, split
    else:
        assert split == {"chosen": True, "disabled": False, "sentence": "A single image uses both GPUs when both are free."}, split
    lim = got["machine"]
    m = machines.MACHINES[machine]
    assert (lim["ramGb"], lim["capGb"], lim["classGb"], lim["measured"]) == (m["ram_gb"], m["ram_cap_gb"], m["ram_class_gb"], False)


def test_without_limits_the_dialog_holds_no_memory_figure(qapp, machines):
    f = machines.machine_fixture("32gb")
    f["health"].pop("limits")
    assert prefs_words(qapp, machines, f, "Graphics")["machine"] is None


# ---------------------------------------------------------------------------------------------- the demo installation
@pytest.fixture
def demo(tmp_path, monkeypatch):
    """The demo installation on a demo state under tmp_path. Every reach for the real computer fails the test: the
    graphics card read, the CUDA check, the runtime installer and the Pictures folder."""
    from host import demo_setup, installation

    def never(*a, **k):
        raise AssertionError("the demo installation reached the real computer")
    monkeypatch.setattr(installation, "check_hardware", never)
    monkeypatch.setattr(installation.setup_runtime, "install", never)
    monkeypatch.setattr(installation.Installation, "_verify_graphics", never)
    monkeypatch.setattr(installation, "known_folder", never)
    monkeypatch.setenv("CU_DEMO_SETUP_BYTES_PER_S", "0")            # as fast as the loopback goes
    state = tmp_path / "root" / "demo"
    state.mkdir(parents=True)
    return demo_setup, state


def files_under(folder):
    return {str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file()}


def test_the_demo_installation_runs_the_real_steps_on_the_demo_state(demo, tmp_path):
    demo_setup, state = demo
    events = []
    app = demo_setup.DemoInstallation(ROOT, state, progress=events.append)
    assert not app.is_complete() and not app.terms_accepted()
    assert [t["id"] for t in app.terms] == [m[0] for m in demo_setup.DEMO_MODELS]
    choices = app.run(accept_terms=True)
    assert app.is_complete()
    reopened = demo_setup.DemoInstallation(ROOT, state)
    assert reopened.is_complete() and reopened.terms_accepted(), "a second start of the window finds it installed"
    stages = [e["stage"] for e in events]
    assert stages[0] == "checking" and "models" in stages and stages[-1] == "complete"
    fr = [e["fraction"] for e in events]
    assert fr == sorted(fr) and fr[-1] == 1 and any(0.4 < x < 0.94 for x in fr), "a real fraction, never backwards"
    assert any("Downloading enhancement files 1 of 3" in e["message"] for e in events)
    # every file is the served one, checked by SHA-256, and everything it wrote is under the demo state folder
    for ident, _name, size in demo_setup.DEMO_MODELS:
        path = Path(choices["models_dir"]) / "demo" / (ident + ".bin")
        assert path.stat().st_size == size
        assert hashlib.sha256(path.read_bytes()).hexdigest() == demo_setup.demo_bytes_sha256(ident, size)
    for key in ("models_dir", "runtime_dir", "output_dir"):
        assert Path(choices[key]).resolve().is_relative_to(state.resolve()), (key, choices[key])
    outside = [p for p in files_under(tmp_path / "root") if not (tmp_path / "root" / p).resolve().is_relative_to(state.resolve())]
    assert outside == [], outside
    receipt = json.loads((Path(choices["runtime_dir"]) / "runtime-receipt.json").read_text(encoding="utf-8"))
    assert receipt["demo"] is True, "the runtime receipt says it is the demo's, never an engine"


def test_a_paused_download_keeps_its_part_and_resumes(demo, monkeypatch):
    demo_setup, state = demo
    monkeypatch.setenv("CU_DEMO_SETUP_BYTES_PER_S", str(2 * 1024 * 1024))
    cancel = threading.Event()
    seen = []

    def progress(e):
        seen.append(e)
        if e["stage"] == "models" and e["fraction"] > 0.5:
            cancel.set()
    app = demo_setup.DemoInstallation(ROOT, state, progress=progress, cancel=cancel)
    from host.model_setup import SetupError
    with pytest.raises(SetupError) as stop:
        app.run(accept_terms=True)
    assert stop.value.code == "cancelled" and not app.is_complete()
    parts = list(Path(app.choices["models_dir"]).rglob("*.part"))
    assert parts and parts[0].stat().st_size > 0, "the transfer so far is kept"
    monkeypatch.setenv("CU_DEMO_SETUP_BYTES_PER_S", "0")
    again = demo_setup.DemoInstallation(ROOT, state)
    again.run()
    assert again.is_complete() and not list(Path(again.choices["models_dir"]).rglob("*.part"))


def test_repair_restores_a_missing_file(demo):
    demo_setup, state = demo
    app = demo_setup.DemoInstallation(ROOT, state)
    choices = app.run(accept_terms=True)
    gone = Path(choices["models_dir"]) / "demo" / (demo_setup.DEMO_MODELS[1][0] + ".bin")
    gone.unlink()
    assert not demo_setup.DemoInstallation(ROOT, state).is_complete()
    events = []
    demo_setup.DemoInstallation(ROOT, state, progress=events.append).run()
    assert gone.is_file() and demo_setup.DemoInstallation(ROOT, state).is_complete()
    assert any(e["message"].startswith("Downloading enhancement files 2 of 3") for e in events)


def test_the_demo_server_answers_only_on_the_loopback(demo):
    demo_setup, _state = demo
    url = demo_setup.server().url(demo_setup.DEMO_MODELS[0][0])
    assert url.startswith("http://127.0.0.1:")
    from host.model_setup import _safe_url
    assert _safe_url(url, allow_http_loopback=True) and not _safe_url(url)


# ---------------------------------------------------------------------------------------------- the bridge
def until(qapp, condition, timeout=20):
    deadline = time.monotonic() + timeout
    while not condition() and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.005)
    qapp.processEvents()
    assert condition()


def bridge_for(demo_setup, state):
    from host.installation_qt import InstallationBridge
    return InstallationBridge(ROOT, state, enabled=True, factory=demo_setup.DemoInstallation)


def test_first_run_setup_through_the_bridge_has_a_real_fraction(qapp, demo):
    demo_setup, state = demo
    bridge = bridge_for(demo_setup, state)
    try:
        assert bridge.available and not bridge.complete and bridge.needsConsent and bridge.stage == "welcome"
        fractions, done = [], []
        bridge.changed.connect(lambda: fractions.append(bridge.fraction))
        bridge.completed.connect(done.append)
        bridge.setAccepted(True)
        bridge.start()
        assert bridge.busy and not bridge.repairing
        until(qapp, lambda: bool(done))
        assert bridge.complete and bridge.stage == "ready" and bridge.fraction == 1
        assert fractions == sorted(fractions) and len(set(fractions)) > 3
        assert Path(done[0]["output_dir"]).resolve().is_relative_to(state.resolve())
    finally:
        assert bridge.close()


def test_a_repair_keeps_the_installation_usable_while_it_runs(qapp, demo):
    """The window's first-run setup shows while installationBridge.complete is false (Main.qml setupShown). A repair of
    a complete installation keeps it true, so the Repair card stays the one thing over the workspace."""
    demo_setup, state = demo
    demo_setup.DemoInstallation(ROOT, state).run(accept_terms=True)
    bridge = bridge_for(demo_setup, state)
    try:
        assert bridge.complete and not bridge.needsConsent
        completes, done = [], []
        bridge.changed.connect(lambda: completes.append(bridge.complete))
        bridge.completed.connect(done.append)
        bridge.start()
        assert bridge.busy and bridge.repairing and bridge.complete
        until(qapp, lambda: bool(done))
        assert all(completes), "complete never dropped during the repair"
        assert not bridge.repairing and bridge.complete
    finally:
        assert bridge.close()


def test_a_repair_that_cannot_finish_hands_missing_files_to_setup(qapp, demo, monkeypatch):
    demo_setup, state = demo
    choices = demo_setup.DemoInstallation(ROOT, state).run(accept_terms=True)
    bridge = bridge_for(demo_setup, state)
    try:
        (Path(choices["models_dir"]) / "demo" / (demo_setup.DEMO_MODELS[0][0] + ".bin")).unlink()
        from host.model_setup import ModelSetup, SetupError

        def offline(*a, **k):
            raise SetupError("The download connection was interrupted. Check your connection, then download again to resume.", "network")
        monkeypatch.setattr(ModelSetup, "download", offline)
        bridge.start()
        assert bridge.repairing and bridge.complete
        until(qapp, lambda: not bridge.busy)
        assert bridge.stage == "error" and "connection" in bridge.status
        assert not bridge.complete and not bridge.repairing, "files are missing: first-run setup takes over"
    finally:
        assert bridge.close()


# ---------------------------------------------------------------------------------------------- the cards in QML
CARDS = r'''
import QtQuick
import "screens"
Item {
    id: root
    width: 1280; height: 800
    property bool repairShown: false
    property Item flow: flow
    property Item repairCard: repairCard
    SetupFlow { id: flow; anchors.fill: parent; app: root; scene: null }
    RepairCard { id: repairCard; visible: root.repairShown; app: root; scene: null }
}
'''


def cards(qapp, bridge):
    from PySide6 import QtQuick  # noqa: F401
    from PySide6.QtCore import QByteArray, QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    engine = QQmlEngine()
    warnings = []
    engine.warnings.connect(lambda items: warnings.extend(i.toString() for i in items))
    engine.rootContext().setContextProperty("installationBridge", bridge)
    comp = QQmlComponent(engine)
    comp.setData(QByteArray(CARDS.encode()), QUrl.fromLocalFile(str(ROOT / "ui" / "qml" / "wp6-cards-probe.qml")))
    root = comp.create()
    assert root is not None, comp.errorString()
    return engine, comp, root, warnings


def prop(item, name):
    v = item.property(name)
    return v.toVariant() if hasattr(v, "toVariant") else v


def test_the_setup_card_follows_the_bridges_steps_and_fraction(qapp, demo, monkeypatch):
    demo_setup, state = demo
    monkeypatch.setenv("CU_DEMO_SETUP_BYTES_PER_S", str(4 * 1024 * 1024))
    bridge = bridge_for(demo_setup, state)
    engine, comp, root, warnings = cards(qapp, bridge)
    try:
        flow = root.property("flow")
        assert prop(flow, "stage") == 0 and not prop(flow, "accepted")
        bridge.setAccepted(True)
        spin(qapp)
        assert prop(flow, "accepted")
        stages, progress, words = [], [], []

        def seen():
            stages.append(prop(flow, "stage"))
            progress.append(prop(flow, "progress"))
            words.append(prop(flow, "words"))
        bridge.changed.connect(seen)
        bridge.start()
        until(qapp, lambda: bridge.complete)
        spin(qapp)
        seen()
        assert stages[-1] == 3 and 1 in stages, stages
        assert progress == sorted(progress) and progress[-1] == 1
        # the installer's own words: its sentences, and the whole download's amount while it downloads
        assert any(re.fullmatch(r"\d+\.\d of 12\.0 MB", w) for w in words), words
        assert "Checking your installation…" in words and not any("·" in w for w in words), words
        assert warnings == [], warnings
    finally:
        bridge.close()
        root.deleteLater()
        spin(qapp)


def test_pause_on_the_setup_card_pauses_and_its_resume_resumes(qapp, demo, monkeypatch):
    """The download step's one button reads Pause, then Resume (AeSetupStep), and sends the same request both times
    nothing)."""
    demo_setup, state = demo
    monkeypatch.setenv("CU_DEMO_SETUP_BYTES_PER_S", str(512 * 1024))
    bridge = bridge_for(demo_setup, state)
    engine, comp, root, warnings = cards(qapp, bridge)
    try:
        from PySide6.QtCore import QMetaObject, QObject
        flow = root.property("flow")              # held: the item and its card live while the test uses them
        card = flow.findChild(QObject, "dialogFrame")          # the setup card (AeSetupCard)
        assert card is not None and prop(card, "frameName") == "First-run setup"
        bridge.setAccepted(True)
        QMetaObject.invokeMethod(card, "startRequested")
        until(qapp, lambda: 0.45 < bridge.fraction < 0.9)
        QMetaObject.invokeMethod(card, "pauseRequested")
        until(qapp, lambda: bridge.stage == "paused")
        spin(qapp)
        assert prop(flow, "stage") == 1 and prop(card, "paused") is True
        # the step says where it paused, in the download's own amount ("Paused at 6.2 of 14.1 GB" in S09's words), never
        # the pause's sentence glued after "Paused at"
        assert re.fullmatch(r"\d+\.\d of 12\.0 MB", prop(card, "fraction")), prop(card, "fraction")
        at = bridge.fraction
        after = []
        bridge.changed.connect(lambda: after.append(bridge.fraction))
        monkeypatch.setenv("CU_DEMO_SETUP_BYTES_PER_S", "0")
        QMetaObject.invokeMethod(card, "pauseRequested")          # the same button, now reading Resume
        assert bridge.busy, "Resume started the paused setup again"
        until(qapp, lambda: bridge.complete)
        assert bridge.fraction == 1 and at > 0.45
        assert min(after) >= at and after == sorted(after), "the bar never goes back on Resume"
        assert warnings == [], warnings
    finally:
        bridge.close()
        root.deleteLater()
        spin(qapp)


def test_the_repair_card_shows_the_bridges_fraction_and_closes_when_the_repair_ends(qapp, demo, monkeypatch):
    demo_setup, state = demo
    demo_setup.DemoInstallation(ROOT, state).run(accept_terms=True)
    monkeypatch.setenv("CU_DEMO_SETUP_BYTES_PER_S", str(4 * 1024 * 1024))
    bridge = bridge_for(demo_setup, state)
    engine, comp, root, warnings = cards(qapp, bridge)
    try:
        card = root.property("repairCard")
        gone = Path(bridge.choices["models_dir"]) / "demo" / (demo_setup.DEMO_MODELS[0][0] + ".bin")
        gone.unlink()
        shown = []
        bridge.changed.connect(lambda: shown.append((prop(card, "fraction"), bridge.fraction, root.property("repairShown"))))
        root.setProperty("repairShown", True)             # as Main.askRepair: the card first, then the host's repair
        bridge.start()
        until(qapp, lambda: not bridge.busy)
        spin(qapp)
        assert any(0 < a < 1 and a == b and s for a, b, s in shown), shown
        assert gone.is_file()
        assert root.property("repairShown") is False, "the card closes when the repair is done"
        assert warnings == [], warnings
    finally:
        bridge.close()
        root.deleteLater()
        spin(qapp)


def test_a_repair_that_does_not_start_closes_its_card(qapp, demo):
    """Main.askRepair shows the card and then asks the host; a host that refuses (busy, or a copy run from its folder)
    starts nothing, so the card does not stay over the workspace with nothing to show."""
    demo_setup, state = demo
    from host.installation_qt import InstallationBridge
    bridge = InstallationBridge(ROOT, state, enabled=False)
    engine, comp, root, warnings = cards(qapp, bridge)
    try:
        root.setProperty("repairShown", True)
        spin(qapp, 200)
        assert root.property("repairShown") is False
    finally:
        root.deleteLater()
        spin(qapp)


def test_cancel_pauses_the_repair_and_closes_the_card(qapp, demo, monkeypatch):
    demo_setup, state = demo
    demo_setup.DemoInstallation(ROOT, state).run(accept_terms=True)
    monkeypatch.setenv("CU_DEMO_SETUP_BYTES_PER_S", str(256 * 1024))
    bridge = bridge_for(demo_setup, state)
    engine, comp, root, warnings = cards(qapp, bridge)
    try:
        (Path(bridge.choices["models_dir"]) / "demo" / (demo_setup.DEMO_MODELS[0][0] + ".bin")).unlink()
        root.setProperty("repairShown", True)
        bridge.start()
        until(qapp, lambda: 0.4 < bridge.fraction < 0.9)
        spin(qapp)
        assert root.property("repairShown") is True
        from PySide6.QtCore import QMetaObject
        QMetaObject.invokeMethod(root.property("repairCard"), "cancel")
        until(qapp, lambda: not bridge.busy)
        assert bridge.stage == "paused" and root.property("repairShown") is False
    finally:
        bridge.close()
        root.deleteLater()
        spin(qapp)


# ---------------------------------------------------------------------------------------------- the host contract
def test_the_host_accepts_only_its_own_ports():
    from host.config import PORTS, validate_handshake
    assert list(PORTS) == list(range(18950, 18970))
    assert validate_handshake({"pid": 7, "port": 18969}, 7) == 18969
    for bad in ({"pid": 7, "port": 18970}, {"pid": 7, "port": 18949}, {"pid": 7, "port": 18765}, {"pid": 8, "port": 18950},
                {"pid": 7, "port": True}, {"pid": 7, "port": "18950"}):
        with pytest.raises(ValueError):
            validate_handshake(bad, 7)


@pytest.mark.skipif(os.name != "nt", reason="the owned process is a Windows Job")
def test_the_owned_service_has_a_token_its_own_job_and_the_fake_engine_only_in_demo(tmp_path, monkeypatch):
    from host import app
    started = []

    class Job:
        def __init__(self, args, **kw):
            started.append((args, kw))
            self.pid = 4242

        def close(self, timeout=5):
            started.append("closed")
    import service.windows_job as wj
    monkeypatch.setattr(wj, "WindowsJobProcess", Job)
    monkeypatch.setenv("CU_FAST_TEST", "1")
    monkeypatch.setenv("CU_SPLIT_FORCE", "1")
    for demo in (True, False):
        started.clear()
        state = tmp_path / ("demo" if demo else "production")
        svc = app.OwnedService(state, {"default_output_dir": str(tmp_path)}, demo)
        args, kw = started[0]
        token_file = Path(args[args.index("--token-file") + 1])
        assert token_file.read_text(encoding="utf-8") == svc.token and len(svc.token) == 64
        assert token_file.parent == state and args[args.index("--port") + 1] == "18950"
        assert args[args.index("--host-pid") + 1] == str(os.getpid())
        assert ("--fake-engine" in args) is demo
        assert kw["memory_limit_bytes"] == 192 * 1024 ** 3 and kw["log_path"] == state / "host-service.log"
        assert not any(k.startswith(("CU_FAST", "CU_SPLIT")) for k in kw["env"])
        svc.close()
        assert started[-1] == "closed" and not token_file.exists()


def test_demo_and_production_never_share_a_state_folder_or_an_instance(tmp_path):
    # the single-instance name is the host's own line in main() (pinned verbatim by tests/test_run_record.py) and
    # run_record.server_name says the same rule; one window per state folder, so a demo never stands in for production
    from host import app, run_record
    demo, prod = app.state_folder(tmp_path, demo=True), app.state_folder(tmp_path, demo=False)
    assert demo == tmp_path.resolve() / "demo" and prod == tmp_path.resolve() / "production"
    assert run_record.server_name(demo) != run_record.server_name(prod)
    assert re.fullmatch(r"artegra-enhancer-[0-9a-f]{24}", run_record.server_name(demo))
    source = (ROOT / "host" / "app.py").read_text(encoding="utf-8")
    assert "    state = state_folder(state, demo)\n" in source
    assert 'server_name = "artegra-enhancer-" + hashlib.sha256(str(state).encode()).hexdigest()[:24]' in source


def test_switches_for_walks_and_pictures_are_refused_outside_demo_and_smoke(tmp_path):
    from host import app
    for argv in (["--setup-walk"], ["--state-fixture", str(tmp_path / "x.json")], ["--capture", str(tmp_path / "x.json")]):
        with pytest.raises(SystemExit) as stop:
            app.main(argv + ["--state", str(tmp_path)])
        assert stop.value.code == 2, argv
    assert not (tmp_path / "production").exists()


# ---------------------------------------------------------------------------------------------- what the host keeps
def test_disk_use_counts_the_models_and_the_apps_own_folder_never_results(tmp_path, qapp):
    from host.workspace_qt import WorkspaceBridge
    state, models, results = tmp_path / "state", tmp_path / "models", tmp_path / "Enhanced"
    for d, n in ((state, 3000), (models, 7000), (results, 5000)):
        d.mkdir(parents=True)
        (d / "f.bin").write_bytes(b"x" * n)
    bridge = WorkspaceBridge(state, ROOT, demo=True)
    got = bridge.diskUse(str(models))
    assert got["models_bytes"] == 7000 and got["models_folder"] == str(models)
    assert got["state_bytes"] >= 3000 and got["state_bytes"] < 3000 + 5000, "results are not counted"
    assert bridge.diskUse(str(tmp_path / "gone"))["models_bytes"] == -1, "a folder that can't be read is not known"


def test_the_chosen_presets_folder_is_kept_with_the_state_folder(tmp_path, qapp):
    """Preferences > Output says to put the presets folder on the studio's network drive to share them; the folder chosen
    """
    from host.workspace_qt import WorkspaceBridge
    state, shared = tmp_path / "state", tmp_path / "Studio" / "Presets"
    shared.mkdir(parents=True)
    (shared / "Hotel lobby.json").write_text(json.dumps({"name": "Hotel lobby", "settings": {"scale": 4}}), encoding="utf-8")
    first = WorkspaceBridge(state, ROOT, demo=True)
    assert Path(first.presetsFolder) == state / "presets"
    first.setPresetsFolder(str(shared))
    assert "Hotel lobby" in [p["name"] for p in first.presets]
    again = WorkspaceBridge(state, ROOT, demo=True)
    assert Path(again.presetsFolder) == shared and "Hotel lobby" in [p["name"] for p in again.presets]
    other = WorkspaceBridge(tmp_path / "another state", ROOT, demo=True)
    assert Path(other.presetsFolder) == tmp_path / "another state" / "presets", "kept per state folder"
    first.setPresetsFolder(str(tmp_path / "not there"))
    assert Path(first.presetsFolder) == shared, "a folder that does not exist is not taken"


def test_a_presets_folder_that_is_away_stays_chosen_and_says_so(tmp_path, qapp):
    from host.workspace_qt import WorkspaceBridge
    state, shared = tmp_path / "state", tmp_path / "Studio" / "Presets"
    shared.mkdir(parents=True)
    WorkspaceBridge(state, ROOT, demo=True).setPresetsFolder(str(shared))
    shared.rmdir()                                                    # the network drive is away
    again = WorkspaceBridge(state, ROOT, demo=True)
    assert Path(again.presetsFolder) == shared
    assert any(str(shared) in p for p in again.presetProblems), again.presetProblems


def test_the_tray_stand_in_shows_and_hides(qapp):
    from host.tray_qt import TrayBridge
    tray = TrayBridge(ROOT / "installer" / "ArtegraEnhancer.ico", enabled=True, stub=True)
    assert tray.available and not tray.shown
    assert tray.show("Artegra Enhancer: 4 of 12 done") and tray.shown and tray.text == "Artegra Enhancer: 4 of 12 done"
    tray.hide()
    assert not tray.shown


def test_whats_new_shows_once_after_an_update_and_never_on_a_first_run(tmp_path):
    from host import whats_new
    state = tmp_path / "demo"
    state.mkdir()
    assert whats_new.due(state, "6.0.0") is False, "a first run is not an update"
    assert whats_new.due(state, "6.0.0") is False, "the same version again"
    assert whats_new.due(state, "6.0.1") is True, "after an update"
    assert whats_new.due(state, "6.0.1") is True, "until it has been seen"
    whats_new.seen(state, "6.0.1")
    assert whats_new.due(state, "6.0.1") is False


def test_whats_new_shows_after_the_beta_which_kept_no_record(tmp_path):
    """A state folder the engine has run in (the Beta's: its service.json, settings.json, jobs) with no version kept is
    an update, not a first run."""
    from host import whats_new
    for marker in ("service.json", "settings.json", "jobs"):
        state = tmp_path / marker / "production"
        state.mkdir(parents=True)
        (state / marker).mkdir() if marker == "jobs" else (state / marker).write_text("{}", encoding="utf-8")
        assert whats_new.due(state, "6.0.0") is True, marker
        whats_new.seen(state, "6.0.0")
        assert whats_new.due(state, "6.0.0") is False, marker


def test_the_host_adds_no_file_the_uninstaller_would_leave(tmp_path, qapp):
    """host/uninstall_cleanup.py removes only what it knows a state folder holds (and is unchanged here): the host's own
    records (the presets folder, the version What's new last saw) live in preferences.ini, which it owns."""
    from host import uninstall_cleanup, whats_new
    from host.workspace_qt import WorkspaceBridge
    state, shared = tmp_path / "production", tmp_path / "Studio" / "Presets"
    shared.mkdir(parents=True)
    whats_new.due(state, "6.0.0")
    WorkspaceBridge(state, ROOT, demo=False).setPresetsFolder(str(shared))
    whats_new.seen(state, "6.0.0")
    names = sorted(p.name for p in state.iterdir())
    assert names and all(n in uninstall_cleanup.OWNED_FILES or n in uninstall_cleanup.OWNED_DIRS for n in names), names


def test_whats_new_is_asked_after_the_registry_preferences_have_moved():
    """migrate_tab_preferences moves the registry's preferences only into a preferences.ini that does not exist yet, and
    What's new keeps its version in that file: host/app.py must ask after the move, or an upgrade loses the choices."""
    src = (ROOT / "host" / "app.py").read_text(encoding="utf-8")
    assert src.index("migrate_tab_preferences(prefs_file)") < src.index("bridge.ask_whats_new()")
    assert "whats_new.due" not in src[:src.index("def ask_whats_new")], "nothing asks before the move"


def test_the_window_and_the_host_keep_each_others_values_in_preferences_ini(tmp_path, qapp):
    """The window (Prefs.qml, group v6, its Settings open for the whole session) and the host (host/host_prefs.py, group
    host) share the state folder's preferences.ini: a write by either keeps the other's values, in either order."""
    from PySide6.QtCore import QByteArray, QSettings, QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from host import host_prefs
    state = tmp_path / "production"
    state.mkdir()
    ini = state / "preferences.ini"
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("cuPrefsLocation", QUrl.fromLocalFile(str(ini)).toString())
    comp = QQmlComponent(engine)
    comp.setData(QByteArray(b'import QtQuick\nimport "screens"\nPrefs {}\n'), QUrl.fromLocalFile(str(ROOT / "ui" / "qml" / "wp6-prefs-file.qml")))
    prefs = comp.create()
    assert prefs is not None, comp.errorString()
    try:
        from PySide6.QtCore import QMetaObject, Q_ARG
        def window_writes(key, value):
            QMetaObject.invokeMethod(prefs, "setValue", Q_ARG("QVariant", key), Q_ARG("QVariant", value))
            spin(qapp, 20)
        window_writes("settings", '{"scale":4}')                   # the window first, then the host
        host_prefs.write(state, "presetsFolder", str(tmp_path / "Presets"))
        window_writes("tableShown", "true")                        # the window again, its Settings still open
        host_prefs.write(state, "lastVersion", "6.0.0")
        on_disk = QSettings(str(ini), QSettings.Format.IniFormat)
        assert on_disk.value("v6/settings") == '{"scale":4}' and on_disk.value("v6/tableShown") == "true"
        assert host_prefs.read(state, "presetsFolder") == str(tmp_path / "Presets")
        assert host_prefs.read(state, "lastVersion") == "6.0.0"
    finally:
        prefs.deleteLater()
        spin(qapp)
