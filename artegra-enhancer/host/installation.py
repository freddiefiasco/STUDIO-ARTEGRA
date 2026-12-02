"""One installation lifecycle shared by the Windows installer and desktop recovery UI."""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
import uuid

from host.config import read_choices, service_configuration, write_json
from host.model_setup import ModelSetup, SetupError, _file_lock
from runtime import setup_runtime
from runtime.compatibility import require_supported_platform, evaluate_nvidia_driver

GIB = 1024 ** 3

# Setup's memory floor (engine design section 8.2). 5.0.1 needs a 64 GB PC (Windows reports about 61.6 GiB of it). 5.0.2
# (27 Nov 2026): R6 passed (the 48 GB plans at the 45.2 GB cap), so the 48 GB floor (44 GiB; a 48 GB PC
# reports about 46-47.7 GiB) is on; and the planner admits useful upscales at a 32 GB PC's cap (29.2 GB of the 31.7 GiB
# Windows reports; 28.5 at this floor), so the 32 GB floor (31 GiB, which leaves 0.7 GiB for memory the hardware reserves)
# is on too. No 32 GB cap is loosened: a 32 GB PC makes only what the planner admits at its own cap (tests/test_installation).
FLOOR_GIB = 60
FLOOR_48_GIB = 44
FLOOR_48_ON = True
FLOOR_32_GIB = 31
FLOOR_32_ON = True
MEMORY_64 = ("Artegra Enhancer (Beta) needs 64 GB of system memory for normal enhancement. Setup stopped before the large "
             "downloads. A larger pagefile does not replace this.")
MEMORY_48 = ("Artegra Enhancer (Beta) needs 48 GB of system memory or more. A 48 GB PC makes 2× of 3500 × 2188 and "
             "2800 × 3500 renders and 4× of a 1280 × 1600 image, at the lighter setting their size needs; larger "
             "upscales need more memory. Setup stopped before the large downloads. A larger pagefile does not replace this.")
MEMORY_32 = ("Artegra Enhancer (Beta) needs 32 GB of system memory or more. A 32 GB PC makes 2× of a 1920 × 1080 image "
             "and 4× of a 960 × 540 image, at the lighter setting their size needs; larger upscales need more memory. "
             "Setup stopped before the large downloads. A larger pagefile does not replace this.")
# The output folder is the person's, not part of the installation. The installer's updates and reinstalls keep
# it as it is, even when its drive is not connected; setup and Repair in the app move it to Pictures only when it can't
# be used, because the app can't start without one, and say so in words that outlast setup's progress line.
OUTPUT_MOVED = ("The output folder you chose isn't available. Results now save to Pictures\\Artegra Enhancer. "
                "You can choose another folder in Preferences.")
OUTPUT_KEPT = ("Your output folder isn't available now. Setup kept it as your choice. "
               "Reconnect its drive before you upscale.")
OUTPUT_MOVED_RECORD = "output-moved.json"


def memory_floor_gib(on=None, on32=None) -> int:
    """The least system memory (GiB, as Windows reports it) Setup accepts: 31 while the 32 GB switch is on, else 44 while
    the 48 GB switch is on, else 60. on / on32: the 48 GB and 32 GB switches (default: FLOOR_48_ON, FLOOR_32_ON)."""
    if FLOOR_32_ON if on32 is None else on32:
        return FLOOR_32_GIB
    return FLOOR_48_GIB if (FLOOR_48_ON if on is None else on) else FLOOR_GIB


def memory_refusal(total_bytes: int, on=None, on32=None):
    """Setup's words when a computer has less system memory than the floor, else None."""
    on = FLOOR_48_ON if on is None else on
    on32 = FLOOR_32_ON if on32 is None else on32
    if total_bytes >= memory_floor_gib(on, on32) * GIB:
        return None
    return MEMORY_32 if on32 else MEMORY_48 if on else MEMORY_64


def known_folder(kind: str) -> Path:
    if os.name == "nt":
        buffer = ctypes.create_unicode_buffer(32768)
        code = {"local": 0x1c, "pictures": 0x27}[kind]
        if ctypes.windll.shell32.SHGetFolderPathW(None, code, None, 0, buffer) == 0:
            return Path(buffer.value)
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local/share")) if kind == "local" else Path.home() / "Pictures"


def default_state() -> Path:
    return known_folder("local") / "Studio Artegra" / "Artegra Enhancer" / "production"


def check_hardware() -> None:
    """Read driver and memory information before downloading gigabytes."""
    require_supported_platform()
    executable = shutil.which("nvidia-smi")
    if not executable:
        system = ctypes.create_unicode_buffer(32768)
        if os.name == "nt" and ctypes.windll.kernel32.GetSystemDirectoryW(system, len(system)):
            candidate = Path(system.value) / "nvidia-smi.exe"
            executable = str(candidate) if candidate.is_file() else None
    if not executable:
        raise SetupError("An NVIDIA graphics card and driver are required. Install the NVIDIA Studio driver, restart Windows, then choose Retry.", "hardware")
    try:
        result = subprocess.run([executable, "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader,nounits"],
                                capture_output=True, text=True, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True)
        rows = [line.rsplit(",", 2) for line in result.stdout.splitlines() if line.strip()]
        usable = []
        for name, driver, memory in rows:
            if "RTX" in name.upper() and float(memory.strip()) >= 8000:
                report = evaluate_nvidia_driver(driver.strip())
                if not report["errors"]:
                    usable.append(name)
        if not usable:
            raise SetupError("Artegra Enhancer needs an NVIDIA RTX card with at least 8 GB of graphics memory and a compatible driver. Install a current NVIDIA Studio driver, then choose Retry.", "hardware")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise SetupError("Windows could not read your NVIDIA graphics card. Update its driver and restart Windows, then choose Retry.", "hardware") from exc
    class MemoryStatus(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(key, ctypes.c_ulonglong) for key in
                    ("total", "available", "page_total", "page_available", "virtual_total", "virtual_available", "extended")]
    if os.name == "nt":
        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        refusal = memory_refusal(status.total) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) else None
        if refusal:
            raise SetupError(refusal, "hardware")


class Installation:
    def __init__(self, root: Path, state: Path, *, progress=None, cancel=None, data_directory=None):
        self.root, self.state = Path(root).resolve(), Path(state).resolve()
        self.progress = progress or (lambda event: None)
        self.cancel = cancel or threading.Event()
        try:
            saved_location = json.loads((self.state / "installation-location.json").read_text()).get("data_directory")
        except (OSError, ValueError, AttributeError):
            saved_location = None
        self.data = Path(data_directory or saved_location).expanduser().resolve() if (data_directory or saved_location) else self.state.parent / "data"
        self._fraction = 0.0
        self.notice = ""                    # what the last run changed or left for the person to do, in their words
        self.store = self._model_store()
        self.required = [key for key, model in self.store.models.items()
                         if model.get("required_for_standard") or model.get("required_for_fast") or model.get("required_for_turbo")]
        self.fingerprint = hashlib.sha256(self._catalogue_bytes() + (self.root / "LICENSE.txt").read_bytes()).hexdigest()
        try:
            self.choices = read_choices(self.state / "folders.json")
        except (OSError, ValueError):
            self.choices = {}
        defaults = self._default_choices()
        for key, value in defaults.items():
            if not self.choices.get(key):
                self.choices[key] = str(value)
        previous_data = Path(saved_location).resolve() if saved_location else self.state.parent / "data"
        if data_directory and self.data != previous_data:
            # A deliberate storage change in the wizard takes effect even after
            # interruption. Old files remain untouched on their original drive.
            for key in ("runtime_dir", "models_dir"):
                self.choices[key] = str(defaults[key])
        self.terms = [dict(id=key, name=self.store.models[key].get("display_name", key), notice=self.store.models[key].get("acceptance_notice", ""),
                           license_url=self.store.models[key]["license_url"], model_card_url=self.store.models[key]["model_card_url"]) for key in self.required]

    def _emit(self, stage, message, fraction, **extra):
        self._check_cancel()
        self._fraction = max(self._fraction, min(1.0, fraction))
        self.progress(dict(stage=stage, message=message, fraction=self._fraction, **extra))

    def _check_cancel(self):
        if self.cancel.is_set():
            raise SetupError("Setup is paused. Open Artegra Enhancer or run the installer again to resume.", "cancelled")

    # The parts a demo installation (host/demo_setup.py, demo and smoke runs only) replaces. Each default is exactly what
    # the installation did before these were methods, so a real installation is unchanged.
    def _model_store(self):
        return ModelSetup(self.root / "models.manifest.json", self.state / "model-licence-acceptance.json")

    def _catalogue_bytes(self) -> bytes:
        return (self.root / "models.manifest.json").read_bytes()

    def _default_choices(self) -> dict:
        return {"runtime_dir": self.data / "engine-v1", "models_dir": self.data / "models", "output_dir": self._fallback_output()}

    def _fallback_output(self) -> Path:
        return known_folder("pictures") / "Artegra Enhancer"

    def _check_hardware(self) -> None:
        check_hardware()

    def _install_runtime(self, runtime: Path) -> None:
        setup_runtime.install(runtime, progress=self._runtime_progress, cancel=self.cancel)

    def _runtime_space(self, needed: bool) -> int:
        return 20 * GIB if needed else 512 * 1024**2

    def _configuration(self) -> dict:
        return service_configuration(self.choices)

    def _installed_configuration(self) -> dict:
        """The engine's files and the models as setup left them, whatever the output folder is doing now.

        service_configuration checks the output folder first, so a drive that is not connected would hide
        every other answer. The check runs with the state folder in its place (setup has made it): the installation
        itself is still checked in full, through _configuration, which a demo installation replaces."""
        choices = self.choices
        self.choices = dict(choices, output_dir=str(self.state))
        try:
            return self._configuration()
        finally:
            self.choices = choices

    def _restore_output(self) -> None:
        """A deleted output folder is made again where its drive is connected, as setup did when a deleted folder sent
        the window to it. On a drive that is not connected nothing is made, and the window says the folder isn't
        available."""
        output = Path(self.choices.get("output_dir") or "")
        if not self.choices.get("output_dir") or output.is_dir():
            return
        try:
            output.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

    def _settle_move_record(self, moved_from=None) -> None:
        """output-moved.json says a move once, when the window next opens. It is written only for a real move, and a
        run that leaves the output folder somewhere else than the record says removes it."""
        record = self.state / OUTPUT_MOVED_RECORD
        output = self.choices["output_dir"]
        if moved_from is not None and moved_from != output:
            write_json(record, {"from": moved_from, "to": output, "message": OUTPUT_MOVED, "at": time.time()})
            return
        try:
            stale = json.loads(record.read_text(encoding="utf-8")).get("to") != output
        except FileNotFoundError:
            return
        except (OSError, ValueError, AttributeError):
            stale = True
        if stale:
            record.unlink(missing_ok=True)

    def _output_usable(self, output: Path) -> bool:
        try:
            output.mkdir(parents=True, exist_ok=True)
            probe = output / (".artegra-write-check-" + uuid.uuid4().hex)
            with probe.open("xb"):
                pass
            probe.unlink()
            return True
        except OSError:
            return False

    def _amount(self, done: int, size: int) -> str:
        return f"{done/GIB:.1f} of {size/GIB:.1f} GB"

    def _retry_wait(self, attempt: int) -> float:
        return 2 * (attempt + 1)

    def terms_accepted(self) -> bool:
        try:
            value = json.loads((self.state / "installation-consent.json").read_text())
            return value.get("fingerprint") == self.fingerprint and all(self.store.accepted(key) for key in self.required)
        except (OSError, ValueError, AttributeError):
            return False

    def _inventory(self):
        inventory = {}
        for key in self.required:
            model = self.store.models[key]
            path = Path(self.choices["models_dir"]) / model["folder"] / model["filename"]
            info = path.stat()
            inventory[key] = {"size": info.st_size, "modified_ns": info.st_mtime_ns}
        return inventory

    def is_complete(self) -> bool:
        try:
            receipt = json.loads((self.state / "installation.json").read_text())
            saved = receipt.get("choices", {}) if isinstance(receipt, dict) else {}
            if not isinstance(receipt, dict) or receipt.get("fingerprint") != self.fingerprint or any(saved.get(key) != self.choices[key] for key in ("runtime_dir", "models_dir")) or not self.terms_accepted():
                return False
            # an output folder that is away (its drive not connected) leaves the installation complete: the window
            # says the folder isn't available when it starts the engine, and setup is never shown for it
            self._restore_output()
            self._installed_configuration()
            return receipt.get("models") == self._inventory() and receipt.get("ready") is True
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def _check_space(self):
        # Account for separate volumes. Engine installation + cache needs headroom;
        # model files are streamed directly to their final volume, not system temp.
        self._check_cancel()
        unavailable = "The selected storage drive is unavailable. Reconnect it or choose another location, then Retry."
        requirements = {}
        runtime = Path(self.choices["runtime_dir"])
        runtime_needed = not (runtime / "runtime-receipt.json").is_file()
        values = [(runtime, self._runtime_space(runtime_needed))]
        model_bytes = 0
        for key in self.required:
            model = self.store.models[key]
            target = Path(self.choices["models_dir"]) / model["folder"] / model["filename"]
            if not target.is_file():
                part = target.with_name(target.name + "." + model["sha256"][:16] + ".part")
                model_bytes += max(0, model["size_bytes"] - (part.stat().st_size if part.is_file() else 0))
        values.append((Path(self.choices["models_dir"]), model_bytes + GIB))
        for path, needed in values:
            ancestor = path
            try:
                while not ancestor.exists():
                    self._check_cancel()
                    parent = ancestor.parent
                    if parent == ancestor:
                        raise SetupError(unavailable, "storage")
                    ancestor = parent
                device = ancestor.stat().st_dev
            except OSError as exc:
                raise SetupError(unavailable, "storage") from exc
            saved = requirements.setdefault(device, [ancestor, 0])
            saved[1] += needed
        for path, needed in requirements.values():
            self._check_cancel()
            try:
                available = shutil.disk_usage(path).free
            except OSError as exc:
                raise SetupError(unavailable, "storage") from exc
            if available < needed:
                raise SetupError(f"Setup needs about {needed / GIB:.0f} GB of free space on the selected drive. Free some space, or choose another storage location, then retry.", "space")

    def _runtime_progress(self, event):
        stage = event.get("stage", "installing")
        position = {"download": .08, "extract": .15, "packages": .25, "verify": .36, "complete": .4}.get(stage, .2)
        self._emit("installing", event.get("message") or "Preparing image processing…", position)

    def _verify_graphics(self):
        self._emit("checking", "Checking image processing on your graphics card…", .97)
        from service.windows_job import WindowsJobProcess
        python = Path(self._installed_configuration()["runtime_python"])
        support = self.root / "runtime" / "windows_dlls.py"
        code = (f"import runpy; _dll_search_support=runpy.run_path({str(support)!r}); "
                "import torch; assert torch.cuda.is_available(), 'NVIDIA graphics processing is unavailable'; x=torch.ones((8,8),device='cuda'); assert float((x@x).sum().item())==512.; torch.cuda.synchronize(); print('GRAPHICS_OK')")
        env = {key: value for key, value in os.environ.items() if not key.upper().startswith(("PYTHON", "CUDA_VISIBLE", "CU_"))}
        log = self.state / "installation-graphics.log"
        child = WindowsJobProcess([str(python), "-I", "-c", code], cwd=str(python.parent), env=env, log_path=log, memory_limit_bytes=8*GIB)
        try:
            deadline = time.monotonic() + 120
            while child.poll_root() is None:
                self._check_cancel()
                if time.monotonic() > deadline:
                    raise SetupError("The graphics-card check took too long. Close other graphics-heavy apps, then choose Retry.", "graphics")
                self.cancel.wait(.15)
            if child.poll_root() != 0 or "GRAPHICS_OK" not in log.read_text(errors="replace"):
                raise SetupError("The graphics-card check did not pass. Install a current NVIDIA Studio driver and restart Windows, then choose Retry. Your downloaded files are saved.", "graphics")
        finally:
            child.close(timeout=3)

    def run(self, accept_terms=False, keep_output=False) -> dict:
        """Set up or repair. keep_output: the installer's run (host/setup_cli.py), which never changes the output
        folder the person chose, even one that isn't available now; setup and Repair in the app move one that can't
        be used to Pictures, so the app can start."""
        self.state.mkdir(parents=True, exist_ok=True)
        with _file_lock(self.state / "installation.lock"):
            try:
                return self._run(accept_terms, keep_output)
            except Exception:
                self._check_cancel()
                raise

    def _run(self, accept_terms, keep_output=False):
        self._fraction = 0.0
        self.notice = ""
        self._emit("checking", "Checking your computer…", .01)
        if accept_terms:
            for key in self.required:
                self.store.accept(key, True)
            write_json(self.state / "installation-consent.json", {"fingerprint": self.fingerprint, "accepted_at": time.time()})
        if not self.terms_accepted():
            raise SetupError("Review and accept the application and model terms to continue.", "acceptance")
        self._check_hardware()
        self._check_space()
        # Save automatically chosen paths so a restart resumes the same transfer.
        write_json(self.state / "folders.json", self.choices)
        write_json(self.state / "installation-location.json", {"data_directory": str(self.data)})
        self._emit("installing", "Preparing image processing. This may take a few minutes…", .04)
        runtime = Path(self.choices["runtime_dir"])
        try:
            self._install_runtime(runtime)
        except (FileExistsError, ValueError):
            # Upgrade from an old manually configured environment: preserve a
            # damaged external copy and prepare a managed replacement automatically.
            managed = self.data / "engine-v1"
            if runtime.resolve() == managed.resolve():
                raise
            self._check_cancel()
            self.choices["runtime_dir"] = str(managed)
            self._check_space()
            write_json(self.state / "folders.json", self.choices)
            self._install_runtime(managed)
        directory = Path(self.choices["models_dir"])
        directory.mkdir(parents=True, exist_ok=True)
        total = sum(self.store.models[key]["size_bytes"] for key in self.required)
        completed = 0
        for index, key in enumerate(self.required):
            model = self.store.models[key]
            def progress(event):
                done = min(model["size_bytes"], event.get("completed", 0))
                action = "Downloading" if event.get("stage") == "downloading" else "Checking"
                amount = self._amount(done, model["size_bytes"])
                # while it downloads, the whole download's amount too ("6.2 of 14.1 GB"), which the setup card's step says
                extra = {"amount": self._amount(completed + done, total)} if action == "Downloading" else {}
                self._emit("models", f"{action} enhancement files {index+1} of {len(self.required)} · {amount}", .4 + .54 * (completed + done) / total, **extra)
            # A damaged app-managed file is retained separately for safe recovery.
            # Never rename a user's manually selected model file.
            checked = self.store.verify(key, directory, cancel=self.cancel, progress=progress)
            if checked["status"] == "different" and directory.resolve() == (self.data / "models").resolve():
                target = directory / model["folder"] / model["filename"]
                if target.is_symlink() or not target.resolve().is_relative_to(directory.resolve()):
                    raise SetupError("A saved enhancement file points outside its installation. Choose a different storage location.", "path")
                target.rename(target.with_name(target.name + ".damaged-" + uuid.uuid4().hex[:8]))
            for attempt in range(3):
                try:
                    self.store.download(key, directory, cancel=self.cancel, progress=progress)
                    break
                except SetupError as exc:
                    if exc.code != "network" or attempt == 2:
                        raise
                    self._emit("models", "The connection was interrupted. Reconnecting…", .4 + .54 * completed / total)
                    if self.cancel.wait(self._retry_wait(attempt)):
                        self._check_cancel()
            completed += model["size_bytes"]
        self._emit("checking", "Checking your installation…", .95)
        chosen = Path(self.choices["output_dir"])
        moved_from = None
        if not self._output_usable(chosen):
            if keep_output:
                self.notice = OUTPUT_KEPT
            else:
                output = self._fallback_output()
                output.mkdir(parents=True, exist_ok=True)
                self.choices["output_dir"] = str(output)
                write_json(self.state / "folders.json", self.choices)
                moved_from = str(chosen)
                self.notice = OUTPUT_MOVED
            self._emit("checking", self.notice, .95)
        # the window reads the record once and says it (the progress line above is soon replaced)
        self._settle_move_record(moved_from)
        self._installed_configuration()
        self._verify_graphics()
        self._check_cancel()
        write_json(self.state / "installation.json", {"schema": 1, "ready": True, "fingerprint": self.fingerprint,
                    "choices": self.choices, "models": self._inventory(), "verified_at": time.time()})
        self._emit("complete", " ".join(filter(None, ("Artegra Enhancer is ready.", self.notice))), 1)
        return dict(self.choices)
