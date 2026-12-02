"""The demo installation: first-run setup and Repair walked on the demo state (demo and smoke runs only).

``host.app --demo --setup-walk`` gives the window's InstallationBridge this installation instead of none, so first-run
host/installation.py: the licence consent, the free-space check, the saved folders, the model downloads through
host/model_setup.py's own transfer (its resume from a .part file, its size and SHA-256 checks, its atomic finish), the
output folder's write check and the receipt that marks the installation complete. Its bridge reports the real stages,
the installer's own sentences and a fraction counted in bytes.

What it never does:
- read or use a graphics card (no nvidia-smi, no CUDA check: the demo engine needs none);
- install the engine runtime (a demo receipt stands for it);
- reach the network: its files come from a server on 127.0.0.1 in this process;
- write outside the demo state folder: its models, its runtime receipt and its results all live there.

Its "models" are generated stand-in files of a few megabytes, named as stand-ins, served at a set rate so the fraction
can be watched (CU_DEMO_SETUP_BYTES_PER_S, 0 for as fast as the loopback goes).
"""
from __future__ import annotations

import hashlib
import http.server
import json
import os
import re
import socketserver
import threading
import time
from pathlib import Path

from host.config import service_configuration, write_json
from host.installation import Installation
from host.model_setup import ModelSetup

MIB = 1024 ** 2
# (id, the name the licence step shows, size in bytes): three stand-ins, 12 MiB in all
DEMO_MODELS = [("demo-image-model", "Stand-in image model (demo)", 6 * MIB),
               ("demo-upscale-model", "Stand-in upscale model (demo)", 4 * MIB),
               ("demo-mask-model", "Stand-in mask model (demo)", 2 * MIB)]
DEMO_FOLDER = "setup-walk"
RATE_ENV = "CU_DEMO_SETUP_BYTES_PER_S"
DEFAULT_RATE = 2 * MIB
BLOCK = 64 * 1024


def demo_bytes(ident: str, size: int) -> bytes:
    """A stand-in file's bytes: a SHA-256 counter stream seeded by its id, so every run serves the same file."""
    out = bytearray()
    seed = ident.encode()
    n = 0
    while len(out) < size:
        out += hashlib.sha256(seed + n.to_bytes(8, "big")).digest() * 64
        n += 1
    return bytes(out[:size])


_SHA = {}


def demo_bytes_sha256(ident: str, size: int) -> str:
    if (ident, size) not in _SHA:
        _SHA[(ident, size)] = hashlib.sha256(demo_bytes(ident, size)).hexdigest()
    return _SHA[(ident, size)]


def rate() -> float:
    try:
        value = float(os.environ.get(RATE_ENV, DEFAULT_RATE))
    except ValueError:
        value = DEFAULT_RATE
    return max(0.0, value)


class _Handler(http.server.BaseHTTPRequestHandler):
    """GET /<id>: the stand-in's bytes, with a Range answer for a resumed transfer, at the set rate."""
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):                    # nothing to the console
        pass

    def do_GET(self):
        ident = self.path.strip("/")
        model = next((m for m in DEMO_MODELS if m[0] == ident), None)
        if model is None:
            self.send_error(404)
            return
        data = self.server.files.setdefault(ident, demo_bytes(ident, model[2]))
        start = 0
        match = re.fullmatch(r"bytes=(\d+)-", self.headers.get("Range", ""))
        if match and int(match[1]) < len(data):
            start = int(match[1])
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
        else:
            self.send_response(200)
        self.send_header("Content-Length", str(len(data) - start))
        self.send_header("Content-Type", "application/octet-stream")
        self.end_headers()
        speed = rate()
        try:
            for at in range(start, len(data), BLOCK):
                self.wfile.write(data[at:at + BLOCK])
                if speed > 0:
                    time.sleep(BLOCK / speed)
        except OSError:                              # the client paused (model_setup closes its socket on cancel)
            pass


class _Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Handler)
        self.files = {}
        self.thread = threading.Thread(target=self.serve_forever, name="demo-setup-files", daemon=True)
        self.thread.start()

    def url(self, ident: str) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/{ident}"


_server = None
_server_lock = threading.Lock()


def server() -> _Server:
    """The one loopback file server of this process, started on first use."""
    global _server
    with _server_lock:
        if _server is None:
            _server = _Server()
        return _server


def catalogue(urls: bool) -> dict:
    """The demo's model catalogue in host/model_setup.py's schema. Without urls it is the stable text the consent's
    fingerprint is taken from, so the loopback port of a later run does not ask for the licences again."""
    models = []
    for ident, name, size in DEMO_MODELS:
        models.append({"id": ident, "display_name": name, "folder": "demo", "filename": ident + ".bin",
                       "sha256": demo_bytes_sha256(ident, size), "size_bytes": size, "required_for_standard": True,
                       "license": "Demo stand-in", "download_enabled": True,
                       "acceptance_notice": "A stand-in file for walking setup on the demo engine. It holds no model.",
                       # not https: the licence step's Read licence opens nothing for a stand-in
                       "license_url": "demo:stand-in", "model_card_url": "demo:stand-in",
                       "download_url": server().url(ident) if urls else "http://127.0.0.1/" + ident})
    return {"schema_version": 1, "models": models}


class DemoInstallation(Installation):
    """host/installation.py's Installation on the demo state, with the demo's catalogue and nothing from the computer."""

    def __init__(self, root: Path, state: Path, *, progress=None, cancel=None, data_directory=None):
        state = Path(state).resolve()
        self.walk = state / DEMO_FOLDER
        self.walk.mkdir(parents=True, exist_ok=True)
        write_json(self.walk / "models.manifest.json", catalogue(urls=True))
        super().__init__(root, state, progress=progress, cancel=cancel, data_directory=self.walk)

    def _model_store(self):
        return ModelSetup(self.walk / "models.manifest.json", self.state / "model-licence-acceptance.json",
                          allow_http_loopback=True)

    def _catalogue_bytes(self) -> bytes:
        return json.dumps(catalogue(urls=False), sort_keys=True).encode()

    def _fallback_output(self) -> Path:
        return self.state / "outputs"            # the demo's own results folder (host/app.py)

    def _check_hardware(self) -> None:
        """The demo engine uses no graphics card, so nothing is read from one."""

    def _install_runtime(self, runtime: Path) -> None:
        # the runtime installer's stages, in its order, and a receipt that says it is the demo's (never an engine)
        for stage in ("download", "extract", "packages", "verify", "complete"):
            self._runtime_progress({"stage": stage})
        runtime.mkdir(parents=True, exist_ok=True)
        write_json(runtime / "runtime-receipt.json", {"schema": 1, "installed": True, "demo": True})

    def _runtime_space(self, needed: bool) -> int:
        return MIB                                # a receipt, not an engine

    def _verify_graphics(self) -> None:
        """No graphics check: the demo engine runs on no card."""

    def _configuration(self) -> dict:
        return service_configuration(self.choices, demo=True)

    def _amount(self, done: int, size: int) -> str:
        return f"{done / MIB:.1f} of {size / MIB:.1f} MB"

    def _retry_wait(self, attempt: int) -> float:
        return 0.2
