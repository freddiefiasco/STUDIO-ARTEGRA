"""Qt Quick desktop host. Start with python -m host.app [--demo | --smoke]."""
from __future__ import annotations

import argparse
import atexit
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import signal
import subprocess
import sys
import sysconfig
import tempfile
import threading
import time
import urllib.request

from host.config import (APP_ID, APP_NAME, DISPLAY_NAME, ORGANIZATION, VERSION, read_choices, service_configuration,
                         validate_handshake, write_json)

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))


def startup_health(health):
    """A live HTTP service is not necessarily ready to accept images."""
    if not isinstance(health, dict) or not isinstance(health.get("engine"), dict):
        return "checking", "Opening Artegra Enhancer…"
    if health["engine"].get("ready") is True:
        # Historical job/recovery warnings can make top-level ok false while the
        # engine is usable; those belong in the workspace, not a startup loop.
        return "ready", "Ready to enhance your images."
    if health.get("checking") is True:
        return "checking", "Checking your graphics card and image tools…"
    problems = health.get("problems")
    if isinstance(problems, list) and problems and isinstance(problems[0], str):
        return "blocked", problems[0]
    return "checking", "Preparing your image workspace…"


def service_command():
    """Launch the service with the app's interpreter and explicit text settings."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--service"]
    python = Path(getattr(sys, "_base_executable", sys.executable))
    if python.name.lower() == "pythonw.exe":
        console = python.with_name("python.exe")
        if console.is_file():
            python = console
    # The owned Windows Job hides the console. cu_service.py adds only the
    # application root and explicitly selected site-packages to the import path.
    return [str(python), "-I", "-X", "utf8", "-S", "-B", "-u", str(ROOT / "cu_service.py")]


class OwnedService:
    def __init__(self, state: Path, configuration: dict, demo: bool):
        self.state = state
        self.process = None
        self.log_stream = None
        self.token = secrets.token_hex(32)
        self.token_path = state / ("session-" + secrets.token_hex(8) + ".token")
        state.mkdir(parents=True, exist_ok=True)
        write_json(state / "config.json", configuration)
        fd = os.open(self.token_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as token_file:
            token_file.write(self.token)
        args = service_command() + ["--state", str(state), "--config", str(state / "config.json"),
                "--host-pid", str(os.getpid()), "--token-file", str(self.token_path), "--port", "18950"]
        if demo:
            args.append("--fake-engine")
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)
        env.pop("PYTHONHOME", None)
        for name in list(env):
            if name.startswith(("CU_FAST", "CU_SPLIT")) or name in {"CU_TWO_CARD_PROOF", "CU_RUNTIME_PROOF"}:
                env.pop(name, None)
        if not getattr(sys, "frozen", False):
            env["CU_SITE_PACKAGES"] = sysconfig.get_path("purelib")
        try:
            if os.name == "nt":
                from service.windows_job import WindowsJobProcess
                self.process = WindowsJobProcess(args, cwd=str(ROOT), env=env,
                                                 log_path=state / "host-service.log", memory_limit_bytes=192 * 1024**3)
            else:
                self.log_stream = (state / "host-service.log").open("ab")
                self.process = subprocess.Popen(args, cwd=ROOT, env=env, stdout=self.log_stream,
                                                stderr=subprocess.STDOUT, start_new_session=True)
        except BaseException:
            self.close()
            raise

    @property
    def pid(self):
        return self.process.pid if self.process else 0

    def exited(self):
        if not self.process:
            return True
        return (self.process.poll_root() if os.name == "nt" else self.process.poll()) is not None

    def close(self):
        process, self.process = self.process, None
        if process:
            if os.name == "nt":
                process.close(timeout=5)
            else:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                    process.wait(timeout=5)
                except ProcessLookupError:
                    pass
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=5)
        if self.log_stream:
            self.log_stream.close()
            self.log_stream = None
        self.token_path.unlink(missing_ok=True)


RELEASES_PAGE = "https://github.com/freddiefiasco/STUDIO-ARTEGRA/releases/tag/artegra-enhancer-v" + VERSION
SOURCE_PAGE = "https://github.com/freddiefiasco/STUDIO-ARTEGRA/tree/main/artegra-enhancer"
OPENABLE = ("https://github.com/freddiefiasco/STUDIO-ARTEGRA/",)


def windows_reduces_motion():
    """True when Windows' Animation effects setting is off (Settings > Accessibility > Visual effects). The tab's
    motion then follows its reduced-motion path. Any failure reads as motion allowed."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        enabled = ctypes.c_int(1)
        # SPI_GETCLIENTAREAANIMATION = 0x1042
        if not ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0):
            return False
        return enabled.value == 0
    except (AttributeError, OSError, ValueError):
        return False


def migrate_tab_preferences(target: Path, source=None):
    """Earlier copies kept the tab's remembered choices (scale, Look, protected areas, notices) in the registry under the
    app's Qt settings, shared by every copy. Move them once into the state folder's preferences.ini, so an upgrade keeps
    them, and remove them from the registry so no other state folder picks them up. `source` is for tests."""
    from PySide6.QtCore import QSettings
    if target.exists():
        return 0
    old = source if source is not None else QSettings(ORGANIZATION, APP_NAME)
    old.beginGroup("CreativeUpscalerTab")
    keys = old.allKeys()
    if not keys:
        old.endGroup()
        return 0
    new = QSettings(str(target), QSettings.Format.IniFormat)
    new.beginGroup("CreativeUpscalerTab")
    for key in keys:
        new.setValue(key, old.value(key))
    new.endGroup()
    new.sync()
    if new.status() != QSettings.Status.NoError:
        old.endGroup()
        raise OSError("the preferences file could not be written")
    old.remove("")
    old.endGroup()
    old.sync()
    return len(keys)


def installed_uninstaller():
    """The registered uninstaller of this installed copy, or "" (portable zip, source runs, another copy)."""
    if os.name != "nt":
        return ""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + APP_ID + "_is1") as key:
            command = str(winreg.QueryValueEx(key, "UninstallString")[0])
    except OSError:
        return ""
    target = Path(command.strip().strip('"'))
    if not target.name.lower().startswith("unins") or target.suffix.lower() != ".exe" or not target.is_file():
        return ""
    if os.path.normcase(str(target.parent.resolve())) != os.path.normcase(str(ROOT.resolve())):
        return ""
    return str(target)


# v6b:integrate: the host's own sentences, said where the person acted
BUNDLE_SAVED = "Support details saved. Review them before you share them."
BUNDLE_FAILED = "The support details could not be saved. Choose a folder you can write to and try again."
UNINSTALL_DEMO = "Uninstall works in an installed copy. Use Installed apps in Windows Settings."
UNINSTALL_FAILED = "The uninstaller could not start. Use Installed apps in Windows Settings to remove the app."


def bundle_target(documents: str, now: float | None = None) -> str:
    """Where Save support details starts: the person's Documents folder, with a dated name."""
    stamp = time.strftime("%Y%m%d-%H%M", time.localtime(time.time() if now is None else now))
    return str(Path(documents) / f"artegra-support-{stamp}.zip") if documents else f"artegra-support-{stamp}.zip"


def save_bundle(state: Path, path: str) -> str:
    """The support bundle at `path`; returns the sentence to say (never written over the engine's status)."""
    if not path:
        return ""
    try:
        from support_bundle import create_bundle
        create_bundle(state, Path(path))
        return BUNDLE_SAVED
    except Exception:
        return BUNDLE_FAILED


def may_remember_output(value: str, ready: bool, busy: bool) -> bool:
    """A chosen output folder is kept while the engine runs, and also while it is stopped and not starting (an
    engine that could not start because the folder was away can be given another one)."""
    return bool(value) and (ready or not busy) and Path(value).is_dir()


def take_output_notice(state: Path) -> str:
    """The message of <state>/output-moved.json (host/installation.py OUTPUT_MOVED), once: the record is marked seen
    when it is read, so the window says it when it next opens and never again."""
    from host import installation
    record = Path(state) / installation.OUTPUT_MOVED_RECORD
    try:
        doc = json.loads(record.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(doc, dict) or doc.get("seen") or not doc.get("message"):
        return ""
    try:
        tmp = record.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(dict(doc, seen=True)), encoding="utf-8")
        os.replace(tmp, record)
    except OSError:
        return ""                         # said only once it can be marked, so a read-only folder never repeats it
    return str(doc["message"])


def state_folder(root: Path, demo: bool) -> Path:
    """The state folder a run uses: demo and smoke runs never share production's."""
    return Path(root).resolve() / ("demo" if demo else "production")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--service":
        from service.app import main as service_main
        return service_main(argv[1:])
    if argv and argv[0] == "--quit-running":
        from host.run_record import main as quit_main
        return quit_main(argv[1:])
    if argv and argv[0] == "--uninstall-cleanup":
        from host.uninstall_cleanup import main as cleanup_main
        return cleanup_main(argv[1:])
    parser = argparse.ArgumentParser(description=DISPLAY_NAME)
    parser.add_argument("--demo", action="store_true", help="Use a separate fake-engine workspace; never use a GPU")
    parser.add_argument("--smoke", action="store_true", help="Offscreen fake-engine load check, then exit")
    parser.add_argument("--software-rendering", action="store_true", help="Draw the interface with the CPU; image processing still uses the NVIDIA GPU")
    parser.add_argument("--state", type=Path, help="Use an isolated application state folder")
    parser.add_argument("--update-fixture", type=Path, help=argparse.SUPPRESS)
    # Demo-only state fixtures and captures: recorded service answers for the screens, and pictures
    # of the real window. Both are refused outside demo and smoke runs; production never reads either.
    parser.add_argument("--state-fixture", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--capture", type=Path, help=argparse.SUPPRESS)
    # (host/demo_setup.py: the real steps, stand-in files from 127.0.0.1, no graphics card). Refused outside demo and smoke.
    parser.add_argument("--setup-walk", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.setup_walk and not (args.smoke or args.demo):
        parser.error("--setup-walk is only for demo and smoke runs")
    if args.update_fixture and not (args.smoke or args.demo):
        parser.error("--update-fixture is only for demo and smoke runs")
    if args.state_fixture and not (args.smoke or args.demo):
        parser.error("--state-fixture is only for demo and smoke runs")
    if args.capture and not (args.smoke or args.demo):
        parser.error("--capture is only for demo and smoke runs")
    if not (args.smoke or args.demo):
        from runtime.compatibility import require_supported_platform
        try:
            require_supported_platform()
        except ValueError as exc:
            if os.name == "nt":
                import ctypes
                ctypes.windll.user32.MessageBoxW(None, str(exc), APP_NAME, 0x10)
            print(str(exc), file=sys.stderr)
            return 1
    if args.software_rendering:
        os.environ["QT_QUICK_BACKEND"] = "software"
        os.environ["QSG_RENDER_LOOP"] = "basic"
    if args.smoke:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        os.environ["QT_QUICK_BACKEND"] = "software"
        os.environ["QSG_RHI_BACKEND"] = "software"
        os.environ["QSG_RENDER_LOOP"] = "basic"
        if os.name == "nt":
            os.environ["QT_QPA_FONTDIR"] = str(Path(os.environ["SystemRoot"]) / "Fonts")
    from PySide6.QtCore import QObject, Property, QTimer, QUrl, Signal, Slot, QCoreApplication, QStandardPaths, qInstallMessageHandler
    from PySide6.QtGui import QFontDatabase, QGuiApplication
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6 import QtQuick  # noqa: F401  (the root window is then wrapped as the QQuickWindow it is)
    from PySide6.QtWidgets import QApplication, QFileDialog
    from host.installation_qt import InstallationBridge
    from host.updates_qt import UpdateBridge      # Check for updates: only when the person clicks it

    QCoreApplication.setOrganizationName(ORGANIZATION)
    QCoreApplication.setApplicationName(APP_NAME)
    demo = args.demo or args.smoke
    reduce_motion = windows_reduces_motion()
    temporary = tempfile.TemporaryDirectory(prefix="artegra-smoke-") if args.smoke else None
    state = args.state or (Path(temporary.name) if temporary else Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)))
    state = state_folder(state, demo)
    state.mkdir(parents=True, exist_ok=True)
    # Qt keeps compiled QML in the organisation's and application's cache folder (%LOCALAPPDATA%/<organisation>/<app>/cache/
    # qmlcache), which is the installed app's: a demo, smoke, capture, fixture or setup-walk run compiles into its own state
    # folder instead, as it keeps every other file there (every test and capture run wrote into the installed app's folder,
    # which Qt never prunes). Set before the application and its engine exist; production keeps Qt's own.
    if demo:
        os.environ["QML_DISK_CACHE_PATH"] = str(state / "qmlcache")
    app = QApplication([sys.argv[0]])
    app.setQuitOnLastWindowClosed(True)
    # the brandmark for the window and the tray icon, which falls back to it
    icon_file = ROOT / "installer" / "ArtegraEnhancer.ico"
    if icon_file.is_file():
        from PySide6.QtGui import QIcon
        app.setWindowIcon(QIcon(str(icon_file)))
    # Load font bytes synchronously: Qt's file font loader can lose Unicode path characters.
    from host import fonts
    font_families = fonts.register(ROOT / "ui" / "qml" / "creative" / "fonts")
    setup_walk = demo and args.setup_walk
    log_path = state / "host.log"
    warnings = []

    def qt_log(kind, context, message):
        message = re.sub(r"([?&]token=)[^&\s\"']+", r"\1[redacted]", message)
        message = re.sub(r"Bearer\s+[A-Za-z0-9_-]+", "Bearer [redacted]", message)
        with log_path.open("a", encoding="utf-8") as log:
            log.write(f"{kind}: {message}\n")
        if int(kind) in (1, 2, 3):
            warnings.append(message)

    qInstallMessageHandler(qt_log)
    server_name = "artegra-enhancer-" + hashlib.sha256(str(state).encode()).hexdigest()[:24]
    socket = QLocalSocket()
    socket.connectToServer(server_name)
    if socket.waitForConnected(400):
        socket.write(b"activate")
        socket.waitForBytesWritten(400)
        socket.disconnectFromServer()
        return 0
    QLocalServer.removeServer(server_name)
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.UserAccessOption)
    if not server.listen(server_name):
        print("The application is already opening. Try again in a moment.", file=sys.stderr)
        return 1

    class Bridge(QObject):
        changed = Signal()
        healthResult = Signal(object, str, int)

        def __init__(self):
            super().__init__()
            self.service = None
            self._endpoint = ""
            self._status = "Welcome to Artegra Enhancer (Beta)."
            self._ready = False
            self._busy = False
            self._engine_started = False      # set by the first start(); before it the window is opening, not stopped
            self._crashed = False             # the engine ended on its own (not a stop the app asked for): the window restarts it
            self.started = 0.0
            self.checking = False
            self.generation = 0
            try:
                self.choices = read_choices(state / "folders.json")
            except (OSError, ValueError) as exc:
                self.choices = {"models_dir": "", "output_dir": "", "runtime_dir": ""}
                self._status = str(exc)
            if demo:
                output = state / "outputs"
                output.mkdir(exist_ok=True)
                self.choices["output_dir"] = str(output)
            self.uninstaller = "" if demo else installed_uninstaller()
            self._uninstall_problem = ""
            if setup_walk:
                from host.demo_setup import DemoInstallation
                self.installation = InstallationBridge(ROOT, state, self, enabled=True, factory=DemoInstallation)
            else:
                self.installation = InstallationBridge(ROOT, state, self, enabled=not demo)
            if (not demo or setup_walk) and self.installation.choices:
                self.choices = self.installation.choices
            self.installation.completed.connect(self.setup_finished)
            # What's new, once after an update (host/whats_new.py): asked after the registry's preferences have moved
            # into preferences.ini (below), which keeps the version that last opened this state folder
            self._whats_new = False
            self.timer = QTimer(self)
            self.timer.setInterval(250)
            self.timer.timeout.connect(self.poll)
            self.healthResult.connect(self.finish_health)

        @Property(str, notify=changed)
        def endpoint(self): return self._endpoint
        @Property(str, notify=changed)
        def token(self): return self.service.token if self.service else ""
        @Property(str, notify=changed)
        def status(self): return self._status
        # why the uninstaller did not start, said by the window (not the engine's status line)
        @Property(str, notify=changed)
        def uninstallProblem(self): return self._uninstall_problem
        @Property(bool, notify=changed)
        def ready(self): return self._ready
        @Property(bool, notify=changed)
        def busy(self): return self._busy
        @Property(bool, notify=changed)
        def engineStarted(self): return self._engine_started
        @Property(bool, notify=changed)
        def crashed(self): return self._crashed
        @Property(bool, constant=True)
        def reduceMotion(self): return reduce_motion
        @Property(bool, constant=True)
        def demo(self): return demo
        @Property(str, notify=changed)
        def modelsDir(self): return self.choices["models_dir"]
        @Property(str, notify=changed)
        def runtimeDir(self): return self.choices["runtime_dir"]
        @Property(str, notify=changed)
        def outputDir(self): return self.choices["output_dir"]
        @Property(str, constant=True)
        def logFolder(self): return str(state)
        @Property(str, constant=True)
        def displayName(self): return DISPLAY_NAME
        @Property(str, constant=True)
        def version(self): return VERSION
        @Property(str, constant=True)
        def versionText(self):
            from host.updates import display_version
            return display_version(VERSION)
        @Property(bool, notify=changed)
        def uninstallAvailable(self): return bool(self.uninstaller)
        @Property(bool, notify=changed)
        def whatsNewDue(self): return self._whats_new

        def ask_whats_new(self):
            from host import whats_new
            try:
                self._whats_new = whats_new.due(state, VERSION)
            except Exception as exc:          # What's new is a courtesy: the window opens without it, and says why in the log
                self._whats_new = False
                with log_path.open("a", encoding="utf-8") as log:
                    log.write(f"What's new could not be checked: {exc}" + "\n")
            self.changed.emit()

        @Slot()
        def whatsNewSeen(self):
            from host import whats_new
            try:
                whats_new.seen(state, VERSION)
            except OSError as exc:
                with log_path.open("a", encoding="utf-8") as log:
                    log.write(f"What's new could not be marked as seen: {exc}" + "\n")
            self._whats_new = False
            self.changed.emit()

        @Slot(str)
        def openPage(self, which):
            from PySide6.QtGui import QDesktopServices
            url = {"release": RELEASES_PAGE, "source": SOURCE_PAGE}.get(which)
            if url:
                QDesktopServices.openUrl(QUrl(url))
            elif which == "licences":
                folder = ROOT / "licenses"
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder if folder.is_dir() else ROOT)))

        @Slot(result=bool)
        def startUninstall(self):
            """Start this copy's registered uninstaller (it asks the person itself); the window then closes."""
            target = installed_uninstaller()
            if not target or demo:
                self._uninstall_problem = UNINSTALL_DEMO
                self.changed.emit()
                return False
            try:
                flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                # The person confirmed in the app, so the uninstaller asks only for the options (installer/ArtegraEnhancer.iss).
                subprocess.Popen([target, "/SILENT", "/ASKOPTIONS=1"], cwd=str(Path(target).parent), close_fds=True,
                                 creationflags=flags)
            except OSError:
                self._uninstall_problem = UNINSTALL_FAILED
                self.changed.emit()
                return False
            self._uninstall_problem = ""
            return True

        def remember_folders(self):
            try:
                write_json(state / "folders.json", self.choices)
            except OSError:
                self._status = "The folder works for this session, but the selection could not be saved. Check the application settings folder."

        @Slot(str)
        def rememberOutput(self, value):
            if may_remember_output(value, self._ready, self._busy):
                self.choices["output_dir"] = value
                self.remember_folders()
                self.changed.emit()

        @Slot(object)
        def setup_finished(self, choices):
            self.choices = dict(choices)
            # a fixture plays the engine's answers, so a setup walk on one starts no engine (as at launch, below)
            if fixture is None:
                self.start()

        @Slot()
        def repair(self):
            if (demo and not setup_walk) or self.installation.busy or self._busy:
                return
            self.stop()
            self.installation.start()

        @Slot()
        def start(self):
            if self._busy or self._ready or self.installation.busy:
                return
            self._engine_started = True
            self._crashed = False
            try:
                configuration = service_configuration(self.choices, demo=demo)
                write_json(state / "folders.json", self.choices)
                if self.service:
                    self.service.close()
                self.service = OwnedService(state, configuration, demo)
                self.generation += 1
                self.checking = False
                self._busy = True
                self._status = "Starting the image engine…"
                self.started = time.monotonic()
                self.timer.start()
            except Exception as exc:
                self._status = str(exc)
                with log_path.open("a", encoding="utf-8") as log:
                    log.write(f"Start failed: {exc}\n")
            self.changed.emit()

        def poll(self):
            if not self.service:
                return
            if self.service.exited():
                # Invalidate any in-flight health probe before Retry can replace
                # this service; its late result must not strand the next startup.
                # The app is still open; only its engine stopped. Marked before stop() says so, so the
                # window can restart it; a restart started meanwhile keeps its own status.
                self._crashed = True
                self.stop()
                if not self._busy:
                    self._status = "The image engine stopped unexpectedly. Choose Try again to start it."
                    self.changed.emit()
                return
            if self._ready or self.checking:
                return
            if time.monotonic() - self.started > 180:
                self.stop()
                self._status = "Opening the workspace took too long. Try again, or choose Repair installation."
                self.changed.emit()
                return
            try:
                data = json.loads((state / "service.json").read_text(encoding="utf-8"))
                port = validate_handshake(data, self.service.pid)
                if os.name == "nt" and not self.service.process.assert_listener_owned(port, root_only=True):
                    return
            except (OSError, ValueError):
                return
            endpoint, token = f"http://127.0.0.1:{port}", self.service.token
            generation = self.generation
            self.checking = True

            def check_health():
                try:
                    request = urllib.request.Request(endpoint + "/health", headers={"Authorization": "Bearer " + token})
                    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                    with opener.open(request, timeout=5) as response:
                        health = json.loads(response.read())
                except (OSError, ValueError):
                    health = None
                self.healthResult.emit(health, endpoint, generation)

            threading.Thread(target=check_health, daemon=True).start()

        @Slot(object, str, int)
        def finish_health(self, health, endpoint, generation):
            if generation != self.generation:
                return
            self.checking = False
            result, message = startup_health(health)
            if result == "ready" and self.service and not self.service.exited():
                self._endpoint = endpoint
                self._ready, self._busy = True, False
                self._status = "Demo: no graphics card is used." if demo else message
                self.changed.emit()
            elif result == "blocked":
                self.stop()
                self._status = message
                self.changed.emit()
            elif self._busy and self._status != message:
                self._status = message
                self.changed.emit()

        @Slot()
        def stop(self):
            self.timer.stop()
            self.generation += 1
            self.checking = False
            self._endpoint = ""
            self._ready = self._busy = False
            if self.service:
                self.service.close()
                self.service = None
            self.changed.emit()

        @Slot()
        def openSetupGuide(self):
            from PySide6.QtGui import QDesktopServices
            guide = ROOT / "INSTALL.md"
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(guide))):
                self._status = "Open INSTALL.md in the application folder for setup instructions."
                self.changed.emit()

        @Slot()
        def openLogs(self):
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(state)))

        @Slot(result=str)
        def saveDiagnosticBundle(self):
            # Documents, with a dated name; the sentence goes back to the window, which says it where the person
            # asked, so the engine's own failure reason in the status line stays
            from PySide6.QtCore import QStandardPaths
            start = bundle_target(QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation))
            path, _ = QFileDialog.getSaveFileName(None, "Save support details", start, "ZIP archive (*.zip)")
            return save_bundle(state, path)

        @Slot(result=str)
        def takeOutputNotice(self):
            return "" if demo else take_output_notice(state)

    bridge = Bridge()
    updater = UpdateBridge(args.update_fixture, openable=OPENABLE)
    fixture = None
    if args.state_fixture:
        from host import state_fixture
        try:
            fixture = state_fixture.load(args.state_fixture)
        except state_fixture.FixtureError as exc:
            print(str(exc), file=sys.stderr)
            return 2
    from host.workspace_qt import WorkspaceBridge
    workspace = WorkspaceBridge(state, ROOT, demo=demo)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("hostBridge", bridge)
    engine.rootContext().setContextProperty("stateFixture", fixture)
    engine.rootContext().setContextProperty("workspaceBridge", workspace)
    # the tray icon while a batch finishes in the background; never in a capture or a smoke run
    from host.tray_qt import TrayBridge
    tray = TrayBridge(ROOT / "installer" / "ArtegraEnhancer.ico", enabled=not args.smoke and fixture is None,
                      stub=demo and not args.smoke and os.environ.get("CU_TRAY_STUB") == "1")
    engine.rootContext().setContextProperty("trayBridge", tray)
    engine.rootContext().setContextProperty("aeFontFamilies", font_families)
    from host import keyboard
    keyboard.install(app, engine.rootContext())   # Ae.keyboardMode: the focus ring shows for keyboard focus only
    from host import platform_settings
    motion = platform_settings.reduce_motion(allow_injection=demo)
    if fixture is not None and isinstance(fixture.get("platform", {}).get("reduce_motion"), bool):
        motion = fixture["platform"]["reduce_motion"]        # W9: injected for captures, never a Windows setting
    engine.rootContext().setContextProperty("aeReduceMotion", motion)
    engine.rootContext().setContextProperty("updateBridge", updater)
    engine.rootContext().setContextProperty("installationBridge", bridge.installation)
    prefs_file = state / "preferences.ini"
    if not demo:
        try:
            migrate_tab_preferences(prefs_file)
        except Exception as exc:          # remembered choices only; the app opens with its defaults
            with log_path.open("a", encoding="utf-8") as log:
                log.write(f"Preferences were not moved from the registry: {exc}\n")
    engine.rootContext().setContextProperty("cuPrefsLocation", QUrl.fromLocalFile(str(prefs_file)).toString())
    bridge.ask_whats_new()
    engine.load(QUrl.fromLocalFile(str(ROOT / "ui" / "qml" / "Main.qml")))
    if not engine.rootObjects():
        bridge.stop()
        print(f"The application window could not load. Details: {log_path}", file=sys.stderr)
        return 1
    window = engine.rootObjects()[0]
    # The first window and its frame inside the screen's own work area: Main sizes the area inside the
    # frame, so with the native title bar the commit band fell under the taskbar at 1280 x 800 and at 1080p at 125 % and
    # 150 %. Only on Windows' own platform: captures and probes size their offscreen window themselves.
    if QGuiApplication.platformName() == "windows" and not args.smoke and not args.capture and fixture is None:
        from host import window_fit

        def fit_first_window():
            try:
                m, g, a = window.frameMargins(), window.geometry(), window.screen().availableGeometry()
                act = window_fit.place((g.x(), g.y(), g.width(), g.height()), (m.left(), m.top(), m.right(), m.bottom()),
                                       (a.x(), a.y(), a.width(), a.height()))
                if act[0] == "maximize":
                    window.showMaximized()
                elif act[0] == "move":
                    window.setPosition(act[1], act[2])
            except Exception:              # the window keeps Main's size
                pass
        QTimer.singleShot(0, fit_first_window)
    from host import run_record
    try:
        run_record.write(state, ROOT, os.environ.get("ENHANCER_LAUNCHER_PID"))
    except OSError:
        pass

    def activate():
        quit_asked = False
        while server.hasPendingConnections():
            client = server.nextPendingConnection()
            if client.bytesAvailable() or client.waitForReadyRead(300):
                quit_asked = quit_asked or bytes(client.readAll()).strip() == run_record.QUIT_MESSAGE
            client.disconnectFromServer()
            client.deleteLater()
        if quit_asked:
            # The uninstaller asked: stop and close. The engine ends with the window; unfinished images resume later.
            from PySide6.QtCore import QMetaObject
            QTimer.singleShot(0, lambda: QMetaObject.invokeMethod(window, "quitForUninstall"))
            return
        window.showNormal()
        window.raise_()
        window.requestActivate()

    server.newConnection.connect(activate)
    app.aboutToQuit.connect(bridge.stop)
    app.aboutToQuit.connect(bridge.installation.close)
    atexit.register(bridge.stop)
    # A fixture plays the engine's answers, so no engine is started for it (nothing can run on a graphics card).
    if fixture is None and ((demo and not setup_walk) or bridge.installation.complete):
        QTimer.singleShot(0, bridge.start)
    if args.capture:
        from host import capture

        def capture_now():
            try:
                code = capture.run(app, window, args.capture, warnings)
            except Exception as exc:          # a capture that cannot finish says why and ends the run
                print(f"Capture failed: {exc!r}", file=sys.stderr)
                code = 1
            app.exit(code)

        QTimer.singleShot(0, capture_now)
    elif args.smoke:
        deadline = time.monotonic() + 35

        def smoke_check():
            if (bridge.ready or fixture is not None) and window.property("tabConnected"):
                errors = list(warnings)
                if errors:
                    print("QML warnings: " + " | ".join(errors), file=sys.stderr)
                print(json.dumps({"smoke": not errors, "tab_loaded": True, "engine_connected": True,
                                  "fast_available": bool(window.property("fastAvailable")), "gpu_used": False}))
                app.exit(1 if errors else 0)
            elif time.monotonic() > deadline:
                print(f"Smoke check failed: {bridge.status}; details: {log_path}", file=sys.stderr)
                app.exit(1)
            else:
                QTimer.singleShot(250, smoke_check)

        QTimer.singleShot(1500, smoke_check)
    try:
        return app.exec()
    finally:
        bridge.installation.close()
        bridge.stop()
        server.close()
        atexit.unregister(bridge.stop)
        try:
            run_record.remove(state)
        except Exception:
            pass
        qInstallMessageHandler(None)
        if temporary:
            temporary.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
