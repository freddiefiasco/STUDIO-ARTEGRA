"""The window's host services for the v6 workspace: file pickers, presets as files, Save copies and the clipboard.

- Presets: a person's presets are JSON files in a folder they choose (Preferences > Output).
  The three studio presets ship read-only and can only be
  duplicated.
- Save copies: client copies made from finished results with no graphics-card work. A copy
  can be smaller than its master, never larger (it never enlarges a picture), it is never written over an existing
  file (the next free name is taken), it is saved in sRGB, and no settings file is written beside it.
"""
from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

STUDIO_PRESETS = [
    # Values from engine/controls.py. Read-only in the app.
    {"name": "Interior", "studio": True, "settings": {"mode": "standard", "look": "Default", "custom": False, "creativity": 50,
     "resemblance": 60, "restoration": 35, "scale": 2, "protect": ["people", "furniture", "vehicles", "windows"],
     "outputFormat": "png16", "haloReduction": False}},
    {"name": "Exterior with planting", "studio": True, "settings": {"mode": "standard", "look": "Light", "custom": False,
     "creativity": 10, "resemblance": 80, "restoration": 15, "scale": 2, "protect": ["people", "furniture", "vehicles", "windows"],
     "outputFormat": "png16", "haloReduction": False}},
    {"name": "Print master", "studio": True, "settings": {"mode": "standard", "look": "Default", "custom": False, "creativity": 50,
     "resemblance": 60, "restoration": 35, "scale": 4, "protect": ["people", "furniture", "vehicles", "windows"],
     "outputFormat": "tiff16", "haloReduction": False}},
]
# haloReduction: Halo Reduction (beta), kept with a preset like the mode; off in
# every studio preset (an optional switch, off by default);
# protectOn: Protect on or off, apart from the areas kept for it (a preset could not keep Protect off)
PRESET_KEYS = {"mode", "look", "custom", "creativity", "resemblance", "restoration", "scale", "protect", "protectOn", "outputFormat",
               "haloReduction"}
FORMATS = {"jpeg": (".jpg", "JPEG"), "png8": (".png", "PNG"), "png16": (".png", "PNG"), "tiff16": (".tif", "TIFF")}
SAFE_NAME = re.compile(r"[^A-Za-z0-9 _().,'+-]")


def preset_file_name(name: str) -> str:
    cleaned = SAFE_NAME.sub("", name).strip()[:80]
    return (cleaned or "Preset") + ".json"


def read_presets(folder: Path) -> list:
    """The person's presets from the folder, by name; a file that can't be read is left out and named."""
    out, problems = [], []
    if folder and folder.is_dir():
        for path in sorted(folder.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                settings = {k: v for k, v in data.get("settings", {}).items() if k in PRESET_KEYS}
                out.append({"name": str(data.get("name") or path.stem), "studio": False, "settings": settings,
                            "file": path.name})
            except (OSError, ValueError, AttributeError):
                problems.append(path.name)
    return out, problems


def free_name(folder: Path, stem: str, ext: str) -> Path:
    """Never overwrite: the name itself, then _2, _3 ..."""
    candidate = folder / (stem + ext)
    n = 2
    while candidate.exists():
        candidate = folder / f"{stem}_{n}{ext}"
        n += 1
    return candidate


# the note for a copy whose colour profile could not be read: its pixels are saved as they are, and the person is told
UNREAD_PROFILE = "its colour profile could not be read, so it is saved as it is"
# The app's own results reach 213 MP on 64 GB and 128 GB PCs (engine/banded_plan.py class_limit_mp), past Pillow's guard
# against decompression bombs (it refuses about 179 MP), which the service lifts in its own process to this figure
# (service/images.py). The host lifts it the same way for the results it copies (Save copies of a 192 MP
# result said "could be decompression bomb DOS attack" and made nothing).
RESULT_MAX_PIXELS = 300_000_000


def allow_result_sizes():
    from PIL import Image
    if Image.MAX_IMAGE_PIXELS is not None and Image.MAX_IMAGE_PIXELS < RESULT_MAX_PIXELS:
        Image.MAX_IMAGE_PIXELS = RESULT_MAX_PIXELS


def save_copy(src: Path, folder: Path, stem: str, fmt: str, quality: int, long_edge: int) -> tuple[Path, list]:
    """One client copy. Returns (path, notes). Never enlarges, never overwrites, saves sRGB, writes no settings file."""
    from PIL import Image, ImageCms

    notes = []
    ext, kind = FORMATS[fmt]
    allow_result_sizes()
    # (the window says this one: Main.copiesWords, from the saved item's profile_unread)
    with Image.open(src) as im:
        im.load()
        icc = im.info.get("icc_profile")
        if icc:
            try:
                srgb = ImageCms.createProfile("sRGB")
                source = ImageCms.ImageCmsProfile(__import__("io").BytesIO(icc))
                im = ImageCms.profileToProfile(im, source, srgb, outputMode="RGBA" if "A" in im.getbands() else "RGB")
                notes.append("converted to sRGB")
            except Exception:                    # an unreadable profile: the pixels are kept as they are, and said
                notes.append(UNREAD_PROFILE)
        keep_alpha = "A" in im.getbands() and kind != "JPEG"
        im = im.convert("RGBA" if keep_alpha else "RGB")
        w, h = im.size
        if long_edge and long_edge < max(w, h):
            scale = long_edge / max(w, h)
            im = im.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.Resampling.LANCZOS)
        params = {}
        if kind == "JPEG":
            params = {"quality": int(quality), "subsampling": 0, "optimize": True}
        elif kind == "TIFF":
            params = {"compression": "tiff_lzw"}
        # written under a working name and given the client name only when whole (a copy cut off by the app
        # closing was left under the clean name), and never over a file that took the name meanwhile
        target = free_name(folder, stem, ext)
        part = target.with_name(target.name + ".part")
        try:
            im.save(part, kind, **params)
            while True:
                try:
                    os.rename(part, target)
                    break
                except FileExistsError:
                    target = free_name(folder, stem, ext)
        except BaseException:
            try:
                part.unlink()
            except OSError:
                pass
            raise
    return target, notes


class WorkspaceBridge(QObject):
    changed = Signal()
    copiesProgress = Signal(int, int, str)
    # the answer is a dict the window reads (Main.onCopiesFinished): declared QVariant so it reaches QML as an object with
    # its lists and fields (as Signal(object) it arrived opaque, r.saved was undefined, and the
    # toast said "Saved 0 copies." whatever was saved or failed); a receiver in Python still gets the dict
    copiesFinished = Signal("QVariant")

    def __init__(self, state: Path, root: Path, *, demo: bool):
        super().__init__()
        self.state = Path(state)
        self.root = Path(root)
        self.demo = demo
        self._folder = self.state / "presets"
        # the folder the person chose (Preferences > Output, Presets folder), kept in this state folder's preferences.ini
        # so the next start reads the same presets; a chosen folder that is away stays chosen
        # and says so
        self._away = ""
        self._unsaved = ""
        from host import host_prefs
        chosen = host_prefs.read(self.state, "presetsFolder")
        if chosen:
            self._folder = Path(chosen)
            if not self._folder.is_dir():
                self._away = f"The presets folder {chosen} can't be reached. Your own presets show again when it is back."
        self._presets, self._problems = [], []
        self._copying = False
        self._queued = []            # Save copies asked while copies are being made: made next, in order
        self._left = 0               # copies not made yet, the queued requests' included
        self._lock = threading.Lock()
        self.reload()

    # ------------------------------------------------------------------ files
    @Slot(result="QVariantList")
    def pickImages(self):
        from PySide6.QtWidgets import QFileDialog
        paths, _ = QFileDialog.getOpenFileNames(None, "Add images", "", "Images (*.png *.jpg *.jpeg *.tif *.tiff *.webp *.bmp)")
        return list(paths)

    @Slot(str, result=str)
    def pickFolder(self, title):
        from PySide6.QtWidgets import QFileDialog
        return QFileDialog.getExistingDirectory(None, title or "Choose a folder") or ""

    @Slot(str)
    def copyText(self, text):
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.clipboard().setText(text)

    @Slot(str, result=bool)
    def folderExists(self, path):
        return bool(path) and Path(path).is_dir()

    @Slot(str, result=bool)
    def ensureFolder(self, path):
        """Make a results folder inside an image's own folder before its job is sent: Save to's "a folder named Enhanced
        in each image's folder" sends a Bolt draft to <folder>\\Enhanced\\Drafts, and the service creates only a
        folder's last level, so a folder with drafts and no final had its draft job refused.
        At most two levels are made, under a folder that exists; True when the folder exists afterwards."""
        try:
            p = Path(path)
            if not path or not p.is_absolute() or not p.parent.parent.is_dir():
                return False
            p.mkdir(parents=True, exist_ok=True)
            return p.is_dir()
        except OSError:
            return False

    @Slot(str)
    def showFolder(self, path):
        """Opens a folder in Explorer (Preferences > Maintenance, Show folder); a missing folder does nothing."""
        if not self.demo and path and Path(path).is_dir():
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    @Slot(str, result="QVariant")
    def diskUse(self, models_dir):
        """What the app keeps on this computer (Preferences > Maintenance): the downloaded models' folder and the
        app's own state folder (logs, settings, the engine's records), in bytes. Results are the person's own and are
        not counted. A folder that can't be read is reported as not known (-1)."""
        def size(p):
            if not p or not Path(p).is_dir():
                return -1
            total = 0
            for base, _dirs, files in os.walk(p):
                for f in files:
                    try:
                        total += os.path.getsize(os.path.join(base, f))
                    except OSError:
                        pass
            return total
        return {"models_folder": str(models_dir or ""), "models_bytes": size(models_dir),
                "state_folder": str(self.state), "state_bytes": size(self.state)}

    # ------------------------------------------------------------------ presets
    @Property("QVariantList", notify=changed)
    def presets(self):
        return [dict(p) for p in STUDIO_PRESETS] + [dict(p) for p in self._presets]

    @Property(str, notify=changed)
    def presetsFolder(self):
        return str(self._folder)

    @Property("QVariantList", notify=changed)
    def presetProblems(self):
        return list(self._problems)

    @Slot()
    def reload(self):
        self._presets, self._problems = read_presets(self._folder)
        notes = [self._away] if self._away and not self._folder.is_dir() else []
        self._problems = notes + ([self._unsaved] if self._unsaved else []) + self._problems
        self.changed.emit()

    @Slot(str)
    def setPresetsFolder(self, folder):
        if folder and Path(folder).is_dir():
            self._folder = Path(folder)
            self._away = self._unsaved = ""
            from host import host_prefs
            try:
                host_prefs.write(self.state, "presetsFolder", str(self._folder))
            except OSError:
                self._unsaved = "The presets folder could not be remembered. Choose it again after a restart."
            self.reload()

    @Slot(str, "QVariant", result=str)
    def savePreset(self, name, settings):
        """Writes the preset; returns "" or the reason it could not be written."""
        name = str(name).strip()
        if not name:
            return "Give the preset a name."
        if any(p["name"].lower() == name.lower() for p in STUDIO_PRESETS):
            return "A studio preset has this name. Choose another name."
        data = {"name": name, "settings": {k: v for k, v in dict(settings or {}).items() if k in PRESET_KEYS}}
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            (self._folder / preset_file_name(name)).write_text(json.dumps(data, indent=1), encoding="utf-8")
        except OSError:
            return "The preset could not be saved. Check that the presets folder can be written."
        self.reload()
        return ""

    @Slot(str, result=str)
    def deletePreset(self, name):
        for p in self._presets:
            if p["name"] == name:
                try:
                    (self._folder / p["file"]).unlink()
                except OSError:
                    return "The preset file could not be removed."
                self.reload()
                return ""
        return "Studio presets can't be removed."

    # ------------------------------------------------------------------ Save copies
    @Property(bool, notify=changed)
    def copying(self):
        return self._copying

    @Property(int, notify=changed)
    def copiesLeft(self):
        """The copies not made yet, those of requests waiting their turn included (the close prompt says it)."""
        return self._left

    @Slot("QVariant")
    def saveCopies(self, request):
        """request: {items: [{path, stem, folder?}], format, quality, long_edge, folder}. Runs on a thread; no GPU work. An
        item's own folder (a folder named Copies beside its result) takes the place of the request's.
        A request made while copies are being made waits its turn and ends with its own copiesFinished (it
        was dropped with no word)."""
        request = dict(request or {})
        items = list(request.get("items") or [])
        fmt = str(request.get("format") or "jpeg")
        if fmt not in FORMATS or not items:
            self.copiesFinished.emit({"saved": [], "failed": [], "message": "Nothing to copy yet."})
            return
        with self._lock:
            self._left += len(items)
            if self._copying:
                self._queued.append(request)
                start = False
            else:
                self._copying = True
                start = True
        self.changed.emit()
        if start:
            self._start(request)

    def _start(self, request):
        items = list(request.get("items") or [])
        folder = Path(str(request.get("folder") or ""))
        fmt = str(request.get("format") or "jpeg")
        tried = [0]

        def work():
            saved, failed = [], []
            try:
                if str(request.get("folder") or "") or not all(item.get("folder") for item in items):
                    folder.mkdir(parents=True, exist_ok=True)
                for i, item in enumerate(items):
                    src = Path(str(item.get("path") or ""))
                    self.copiesProgress.emit(i, len(items), src.name)
                    try:
                        dest = Path(str(item["folder"])) if item.get("folder") else folder
                        dest.mkdir(parents=True, exist_ok=True)
                        target, notes = save_copy(src, dest, str(item.get("stem") or src.stem), fmt,
                                                  int(request.get("quality") or 92), int(request.get("long_edge") or 0))
                        # profile_unread: the copy kept its pixels as they were (the window's toast dropped it)
                        saved.append({"path": str(target), "notes": notes, "profile_unread": UNREAD_PROFILE in notes})
                    except Exception as exc:     # said per file, never silent (AGENTS invariant 3)
                        failed.append({"path": str(src), "reason": str(exc) or exc.__class__.__name__})
                    tried[0] += 1
                    with self._lock:
                        self._left = max(0, self._left - 1)
                    self.changed.emit()
            except OSError as exc:
                failed.append({"path": str(folder), "reason": str(exc)})
            with self._lock:
                # the copies of this request that were never tried (its folder could not be made) are not left either
                self._left = max(0, self._left - (len(items) - tried[0]))
                nxt = self._queued.pop(0) if self._queued else None
                self._copying = nxt is not None
            self.copiesFinished.emit({"saved": saved, "failed": failed, "folder": str(folder)})
            self.changed.emit()
            if nxt is not None:
                self._start(nxt)

        threading.Thread(target=work, daemon=True).start()
