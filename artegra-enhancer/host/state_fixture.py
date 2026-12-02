"""Demo-only state fixtures: recorded service answers that the window plays instead of a live engine.

Judges must see every state, but a design run has no real engine and no graphics card. A fixture is a JSON file of
answers in the service's own shapes (``/health``, ``/api/inputs``, ``/api/jobs``, ``/api/live``, ``/api/settings``,
``/api/controls``, ``/api/estimate``), plus the picture files those answers point at and the injected platform settings
(the clock, the 12- or 24-hour format, Reduce motion and a contrast theme's system palette). The window's
service client answers from the fixture instead of the network, so a fixture goes through the same model a live
answer does.

Production never reads one: ``host.app`` refuses ``--state-fixture`` outside ``--demo`` and ``--smoke``, exactly as it
refuses ``--update-fixture``, and the window then never starts the engine (nothing runs on a GPU).
"""
from __future__ import annotations

import json
from pathlib import Path

# The answers a fixture may hold, by the request they stand for.
ANSWERS = ("health", "inputs", "jobs", "live", "settings", "controls", "estimate", "plans")
# Everything else a fixture may carry: the pictures, the per-image settings a person had chosen, the platform
# settings, the clock, Recent folders, presets, and the activity entries.
EXTRAS = ("media", "item_settings", "platform", "clock", "recent", "presets", "activity", "note", "engine_events",
          "restored", "output_dir", "scene",
          # the service failing a full-detail region (the address of an answer that does not load), the
          # host's disk-use answer, the person's presets folder and the versions chosen in Compare
          "region_error", "disk_use", "presets_folder", "chosen_versions")
PLATFORM = ("clock24", "reduce_motion", "system_colours")


class FixtureError(ValueError):
    pass


def load(path: Path) -> dict:
    """Read and check a fixture. Unknown keys are refused, so a fixture cannot carry something no screen reads."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise FixtureError(f"The state fixture could not be read: {exc}") from exc
    if not isinstance(data, dict):
        raise FixtureError("A state fixture is a JSON object.")
    unknown = sorted(set(data) - set(ANSWERS) - set(EXTRAS))
    if unknown:
        raise FixtureError("The state fixture has keys no screen reads: " + ", ".join(unknown))
    health = data.get("health")
    if health is not None and not (isinstance(health, dict) and isinstance(health.get("engine", {}), dict)):
        raise FixtureError("The fixture's health answer is not in the service's shape.")
    platform = data.get("platform", {})
    if not isinstance(platform, dict) or set(platform) - set(PLATFORM):
        raise FixtureError("The fixture's platform settings are " + ", ".join(PLATFORM) + ".")
    media = data.get("media", {})
    if not isinstance(media, dict):
        raise FixtureError("The fixture's media is a map from image id to its picture files.")
    base = Path(path).resolve().parent
    resolved = {}
    for mid, files in media.items():
        if not isinstance(files, dict):
            raise FixtureError(f"The fixture's media entry {mid} is not a map.")
        out = {}
        for kind, name in files.items():
            p = Path(name)
            if not p.is_absolute():
                p = base / p
            out[kind] = p.resolve().as_uri()
        resolved[mid] = out
    data["media"] = resolved
    if isinstance(data.get("region_error"), str) and data["region_error"] and "://" not in data["region_error"]:
        p = Path(data["region_error"])
        data["region_error"] = (p if p.is_absolute() else base / p).resolve().as_uri()
    return data
