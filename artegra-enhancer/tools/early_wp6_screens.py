"""WP6's captures for the v6 early interface lane: Preferences, setup, repair and the host.

    python tools/early_wp6_screens.py OUT --renders R0,R1,R2,R3 [--scales 1.0,1.25] [--sizes 1920x1080,1280x800]
                                      [--states S08-preferences,...]
    python tools/early_wp6_screens.py --fixture MACHINE OUT.json  (a machine's fixture for a walk's dry run)

The capture run is tools/v6_screens.py's own (read-only here): this file patches its health() so every state carries the
lane's contract fields (plan 2.2, with the plan's `message` and `note` sentences verbatim), sets its states() to WP6's,
and calls its main(). No engine runs and no graphics card is used: the window plays recorded service answers.

X-manage-presets and X-save-preset; new, X-early-graphics-64gb, X-early-graphics-32gb and X-early-graphics-12gbcard,
Preferences > Graphics on the plan's consumer machines (3.4), each with its own cards, memory profile and limits, and

The machine fixtures and the Preferences probe below are also what tests/test_early_wp6_prefs_host.py uses.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
for p in (str(APP), str(APP / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import v6_screens  # noqa: E402  (read-only: its builders and its capture run)

# ---------------------------------------------------------------------------------------------- the contract (plan 2.2)
LIMITS_NOTE = "Planner estimates; limits on 32 GB PCs are not measured yet."
START_NOTE = "The Beta's stated first start; not measured on this build."
CARD_MESSAGE = ("GPU {n} has {gb} GB of graphics memory, so it works in smaller pieces. Results can differ slightly and take "
                "longer. The time is not measured on such cards yet.")
AUTO_BALANCED_MAX_GB = 24          # service/memory_policy.py choose_profile: sequential windows on cards up to 24 GiB

# The plan's machines (3.4). "128gb" is the base fixtures' workstation; the others are the consumer machines. Cards are
# (name, total GB) as /api/settings available_gpus and nvidia-smi give them.
MACHINES = {
    "128gb": {"ram_gb": 127.37, "ram_cap_gb": 122.2, "ram_class_gb": 128,
           "cards": [("NVIDIA GeForce RTX 5090", 32.0), ("NVIDIA GeForce RTX 5090", 32.0)]},
    "64gb": {"ram_gb": 61.56, "ram_cap_gb": 59.0, "ram_class_gb": 64, "cards": [("NVIDIA GeForce RTX 5090", 31.84)]},
    "32gb": {"ram_gb": 31.8, "ram_cap_gb": 29.3, "ram_class_gb": 32, "cards": [("NVIDIA GeForce RTX 4070 Ti SUPER", 16.0)]},
    "12gbcard": {"ram_gb": 61.56, "ram_cap_gb": 59.0, "ram_class_gb": 64, "cards": [("NVIDIA GeForce RTX 3060", 12.0)]},
}


def profiles(cards):
    """/health engine.memory.profiles as the service builds them (runner.memory_info with memory_policy), plus the
    contract's time_factor, measured and, for a card whose profile changes the output, its message."""
    from service import memory_policy
    out = []
    for i, (name, gb) in enumerate(cards):
        p = dict(gpu=i, gpu_name=name, total_vram_gb=gb, driver_version=None, warnings=[],
                 **memory_policy.choose_profile(gb, "auto").to_dict())
        p.update(time_factor=None, measured=False)
        if p["changes_output"]:
            p["message"] = CARD_MESSAGE.format(n=i + 1, gb=int(round(gb)))
        out.append(p)
    return out


def contract_health(h, machine="128gb"):
    """Add the lane's /health fields (plan 2.2) to a health answer, with a machine's own figures."""
    m = MACHINES[machine]
    h = json.loads(json.dumps(h))
    from service import ui_facts         # the service's own answer (L1, v6b:integrate)
    h["limits"] = ui_facts.limits(m["ram_gb"], m["ram_cap_gb"])
    e = h["engine"]
    e["standard"] = {"available": True, "reason": None, "looks": ["Light", "Default", "Strong", "Heavy", "Extreme"],
                     "max_factor": 8, "scales": [2, 4, 6, 8]}
    if isinstance(e.get("fast"), dict):
        e["fast"]["max_mp"] = 9.4
    if isinstance(e.get("turbo"), dict):
        e["turbo"]["max_mp"] = None
    e["start"] = {"first_start": False, "first_start_s": 180, "measured": False, "note": START_NOTE}
    e["memory"] = dict(e.get("memory") or {}, requested="auto", auto_balanced_max_gb=AUTO_BALANCED_MAX_GB,
                       profiles=profiles(m["cards"]))
    e["arrangement"] = {"kind": "two", "default_engine": "classic",
                        "engines": [{"id": "classic", "label": "Classic engine"}, {"id": "large-image", "label": "Large-image engine"}], "measured": False}
    h["output"] = {"colour": "srgb", "converts_profiles": True, "processing_bits": 8, "sidecar": True,
                   "name": {"stem_suffix": "_cu{F}x", "mode_suffix": {"standard": "", "fast": "_bolt", "turbo": "_turbo"},
                            "taken": "_{n}"}}
    return h


_ORIGINAL_HEALTH = v6_screens.health


def health_with_contract(*a, **kw):
    return contract_health(_ORIGINAL_HEALTH(*a, **kw), "128gb")


# ---------------------------------------------------------------------------------------------- the consumer machines
_PLANS = {}


def machine_scales(w, h, cap, cards):
    """/api/inputs scales[s] for an image on a machine: the real planner at that machine's cap (plan 3.4)."""
    key = (w, h, cap, cards)
    if key not in _PLANS:
        from service import engine_options, media
        per = {"standard": cards, "fast": 1}
        _PLANS[key] = media.scales_for(w, h, cap, lambda mins, p: engine_options.finish_info(mins, False, True, plan=p, cards=per))
    return json.loads(json.dumps(_PLANS[key]))


def machine_fixture(name):
    """v6_screens.base() on one of the plan's machines: its health (cards, workers, memory profiles, split, limits), its
    """
    m = MACHINES[name]
    f = v6_screens.base()
    f["health"] = contract_health(_ORIGINAL_HEALTH(), name)
    if name == "128gb":
        return f
    from service import engine_options
    cards = m["cards"]
    e = f["health"]["engine"]
    e["workers"] = [{"gpu": i, "name": n, "state": "idle", "vram_free_gb": round(gb - 0.9, 1), "cards": [i], "starts": 1}
                    for i, (n, gb) in enumerate(cards)]
    e["split"] = engine_options.split_info(True, list(range(len(cards))),
                                           [{"index": i, "mem_free_gb": gb - 0.9} for i, (_n, gb) in enumerate(cards)], proven=True)
    e["ram_cap_gb"] = m["ram_cap_gb"]
    f["settings"]["available_gpus"] = [{"index": i, "name": n, "mem_total_gb": gb} for i, (n, gb) in enumerate(cards)]
    f["settings"]["ram_cap_gb"] = m["ram_cap_gb"]
    for rec in f["inputs"]["items"]:
        rec["scales"] = machine_scales(rec["width"], rec["height"], m["ram_cap_gb"], len(cards))
    return f


# ---------------------------------------------------------------------------------------------- WP6's states
PREFS_PAGES = ["General", "New images", "Output", "Upscaling", "Graphics", "Shortcuts", "Maintenance", "About"]
V7_STATES = ["S08-preferences", "S09-setup-licence", "S09-setup", "S09-setup-check", "X-repair", "X-whats-new",
             "X-manage-presets", "X-save-preset"]
NEW_MACHINES = ["64gb", "32gb", "12gbcard"]


def states():
    every = v6_screens_states()
    out = {k: every[k] for k in V7_STATES}
    for m in NEW_MACHINES:
        f = machine_fixture(m)
        out[f"X-early-graphics-{m}"] = (f, [{"input": [{"key": "Comma", "mods": ["Ctrl"]}, {"wait": 0.6},
                                                       {"click": "pageRow:%d" % PREFS_PAGES.index("Graphics")},
                                                       {"rest": True}, {"wait": 0.4}]}],
                                        f"Preferences > Graphics on the {m} machine (plan 3.4): its own cards, memory profile "
                                        "and limits; its images planned at its own memory cap")
    return out


_V6_STATES = v6_screens.states


def v6_screens_states():
    return _V6_STATES()


# ---------------------------------------------------------------------------------------------- the Preferences probe
# The dialog alone in a QML engine with no window, its app and session standing in for Main.qml's: the functions are
# Main.qml's own at 6274f65c (WP5's file), with what a demo window answers (no Repair, no Uninstall). The real window's
# words are in the captures' reports (dialogFit); this probe is for the unit tests and for words in tooltips.
PROBE = r'''
import QtQuick
import "screens"
import "screens/logic.js" as L
Item {
    id: root
    width: 1280; height: 800
    property var fx: FIX
    property Item dlg: dlg
    QtObject {
        id: stubSession
        property var health: root.fx.health || null
        property var serviceSettings: root.fx.settings || null
        readonly property var rulesFast: L.modeRules("fast", health)
        readonly property var rulesTurbo: L.modeRules("turbo", health)
        property bool running: false
    }
    QtObject {
        id: stubApp
        property string outputFolder: root.fx.output_dir || ""
        readonly property bool besideDefault: true
        property string presetsFolder: root.fx.presets_folder || ""
        property string updateState: "idle"
        function cards() { var s = stubSession.serviceSettings; return s && s.available_gpus ? s.available_gpus : [] }
        function autoMemoryWords() {
            var h = stubSession.health
            var p = h && h.engine && h.engine.memory ? h.engine.memory.profiles || [] : []
            if (!p.length) return "Chooses for each card when the engine starts."
            var same = p.every(function (x) { return x.name === p[0].name })
            var word = function (n) { return n === "reference" ? "the original settings" : "less memory" }
            return same ? "Uses " + word(p[0].name) + (p.length > 1 ? " on both GPUs now." : " now.") : p.map(function (x) { return "GPU " + (x.gpu + 1) + ": " + word(x.name) }).join(". ") + "."
        }
        function splitWords() {
            var h = stubSession.health
            var sp = h && h.engine ? h.engine.split : null
            if (sp && sp.proven === false) return "A single image uses both GPUs only where that has been proven on this hardware."
            return "A single image uses both GPUs when both are free."
        }
        function prefsValues() {
            var ss = stubSession.serviceSettings || {}
            return { notify: ss.notify !== false, holdSleep: ss.hold_sleep !== false, reduceMotion: "windows", nMode: "standard", nLook: "Default",
                     nScale: 2, nFormat: "png8", drafts: true, matchEarlier: !!ss.match_earlier, memoryProfile: ss.memory_profile || "auto",
                     split: ss.split !== false, singleKeys: true }
        }
        property var savedDraft: null
        function savePrefs(d) { savedDraft = d }
        function updateLine() { return "Not checked since the app started." }
        function repairAvailable() { return false }
        function repairReason() { return "Repair is for installed copies. This copy runs from its folder." }
        function diskUse() { return root.fx.disk_use || null }
        function gbWords(bytes) {
            if (!(bytes >= 0)) return "not known"
            var gb = bytes / 1e9
            return gb >= 10 ? Math.round(gb) + " GB" : (gb >= 0.1 ? (Math.round(gb * 10) / 10) + " GB" : Math.max(1, Math.round(bytes / 1e6)) + " MB")
        }
        function uninstallShown() { return false }
        function shortcutList() { return [] }
        function chooseOutputFolder() {}
        function choosePresetsFolder() {}
        function openPrefsLookMenu(a, b) {}
        function openPrefsFormatMenu(a, b) {}
        function checkForUpdates() {}
        function askRepair() {}
        function askUninstall() {}
        function showFolder(p) {}
        function openLogs() {}
        function openSupport() {}
        function openPage(w) {}
    }
    PreferencesDialog { id: dlg; anchors.fill: parent; app: stubApp; session: stubSession }
}
'''


def _plain(v):
    return v.toVariant() if hasattr(v, "toVariant") else v


def _norm(t):
    return re.sub(r"\s+", " ", str(t).replace(" ", " ")).strip()


class PrefsProbe:
    """PreferencesDialog.qml under qml_root (ui/qml) with a fixture's /health and /api/settings, read page by page."""

    def __init__(self, qml_root: Path, fixture: dict):
        from PySide6 import QtQuick  # noqa: F401  (items come back as QQuickItem)
        from PySide6.QtCore import QByteArray, QUrl
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        self.engine = QQmlEngine()
        self.warnings = []
        self.engine.warnings.connect(lambda items: self.warnings.extend(i.toString() for i in items))
        fx = {k: fixture.get(k) for k in ("health", "settings", "output_dir", "presets_folder", "disk_use")}
        self.comp = QQmlComponent(self.engine)
        self.comp.setData(QByteArray(PROBE.replace("FIX", json.dumps(fx)).encode()), QUrl.fromLocalFile(str(Path(qml_root) / "wp6-prefs-probe.qml")))
        self.root = self.comp.create()
        if self.root is None:
            raise RuntimeError(self.comp.errorString())
        self.dlg = self.root.property("dlg")

    def js(self, code):
        from PySide6.QtQml import QQmlEngine, QQmlExpression
        expr = QQmlExpression(QQmlEngine.contextForObject(self.root), self.root, code)
        value = expr.evaluate()
        if isinstance(value, tuple):
            value = None if value[1] else value[0]
        if expr.hasError():
            raise RuntimeError(expr.error().toString())
        return _plain(value)

    def page(self, name, draft=None, spin=lambda: None):
        self.dlg.setProperty("open", True)
        spin()
        for k, v in (draft or {}).items():
            self.js(f"dlg.set({json.dumps(k)}, {json.dumps(v)})")
        self.dlg.setProperty("page", name)
        spin()
        drawn, tips, cells, switches = [], [], {}, {}
        stack = [self.dlg]
        while stack:
            item = stack.pop(0)
            stack[0:0] = list(item.childItems())
            if not item.isVisible():
                continue
            if item.inherits("QQuickText"):
                t = _norm(item.property("text") or "")
                if t:
                    drawn.append(t)
            cs = _plain(item.property("cells"))
            label = item.property("label")
            if isinstance(cs, list) and label:
                cells[str(label)] = {str(c.get("text")): str(c.get("reason") or "") for c in cs}
                tips.extend(str(c.get("reason")) for c in cs if c.get("reason"))
            if item.property("disabled") is True and item.property("disabledReason"):
                tips.append(_norm(item.property("disabledReason")))
            if item.property("shownSentence") is not None and item.property("text"):
                switches[str(item.property("text"))] = {"chosen": item.property("chosen") is True, "disabled": item.property("disabled") is True,
                                                        "sentence": _norm(item.property("shownSentence"))}
        machine = _plain(self.dlg.property("machine"))
        return {"drawn": drawn, "tips": tips, "cells": cells, "switches": switches, "machine": machine, "warnings": list(self.warnings)}

    def close(self):
        if self.root is not None:
            self.root.deleteLater()
            self.root = None


SKIP_TOP = {"captured", "commit", "name", "input", "scene", "qml_warnings", "waited_s"}


def strings(report):
    """Every string value in a capture report, by its path, walked recursively (plan 3.4); the plan's left-out keys are
    left out at the report's top level only, so the dialog's drawn words (dialogFit[].items[].name) are compared."""
    out = {}

    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items():
                if path == "" and k in SKIP_TOP:
                    continue
                walk(v, f"{path}.{k}" if path else k)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")
        elif isinstance(o, str):
            out[path] = o
    walk(report, "")
    return out


# the copy changes this package makes (old, new, why); every other difference is unlisted
COPY_CHANGES = [
    ("For 16 GB cards and very large images. Slower.", "For cards up to 24 GB and very large images. Slower.",
     "Preferences > Graphics, the Use less memory radio's line: the figure is the service's own rule for Auto "
     "(/health engine.memory.auto_balanced_max_gb, service/memory_policy.py choose_profile: cards up to 24 GB); 16 GB "
     "was not the service's rule. With the field absent the line says \"For smaller cards and very large images. Slower.\""),
]


def listed(old, new):
    o, n = _norm(old), _norm(new)
    for a, b, _why in COPY_CHANGES:
        if o.replace(_norm(a), _norm(b)) == n:
            return a
    return None


def png_diff(a: Path, b: Path):
    from PIL import Image, ImageChops
    with Image.open(a) as x, Image.open(b) as y:
        if x.size != y.size:
            return {"size": [list(x.size), list(y.size)]}
        d = ImageChops.difference(x.convert("RGB"), y.convert("RGB")).convert("L").point(lambda v: 255 if v > 8 else 0)
        box = d.getbbox()
        n = sum(d.histogram()[255:])
        return {"pixels": n, "share": round(n / (x.size[0] * x.size[1]), 6), "box": list(box) if box else None}


def compare(out: Path, refdir: Path) -> int:
    lines = ["# WORDS: WP6's captures against the reference's (the design of record, `6274f65c`)", "",
             "For every capture here that also exists in the reference (same state, size and scale), every string value of its report "
             "is compared with the reference's report, walked recursively. The plan's left-out keys (captured, commit, name, input, "
             "scene, qml_warnings, waited_s) are left out at the report's top level only, so the dialog's drawn words "
             "(`dialogFit[].items[].name`) are compared too. A difference is either one of this package's listed copy "
             "changes or an unlisted one. Each picture is also compared with the reference's picture, pixel by pixel (a channel "
             "difference over 8), and the share of pixels that differ and their bounding box are given.", "",
             "Listed copy changes:", ""]
    for a, b, why in COPY_CHANGES:
        lines.append(f"- \"{a}\" -> \"{b}\": {why}")
    lines.append("")
    unlisted = 0
    rows = []
    for rep in sorted(out.glob("*.json")):
        if not re.search(r"-\d+x\d+-\d+\.json$", rep.name):
            continue
        twin = refdir / rep.name
        if not twin.exists():
            rows.append((rep.stem, ["new state (no reference twin)"]))
            continue
        a, b = strings(json.loads(twin.read_text(encoding="utf-8"))), strings(json.loads(rep.read_text(encoding="utf-8")))
        diffs = []
        for k in sorted(set(a) | set(b)):
            if a.get(k) == b.get(k):
                continue
            which = listed(a.get(k) or "", b.get(k) or "") if k in a and k in b else None
            if which:
                diffs.append(f"`{k}`: listed change (\"{_norm(a[k])}\" -> \"{_norm(b[k])}\")")
            else:
                unlisted += 1
                diffs.append(f"`{k}`: UNLISTED: reference {json.dumps(a.get(k), ensure_ascii=False)} / now {json.dumps(b.get(k), ensure_ascii=False)}")
        png, twin_png = rep.with_suffix(".png"), twin.with_suffix(".png")
        pd = png_diff(twin_png, png) if png.exists() and twin_png.exists() else None
        rows.append((rep.stem, (diffs or ["equal"]) + ([f"picture: {pd}"] if pd is not None else [])))
    for name, notes in rows:
        lines.append(f"## {name}")
        lines.append("")
        lines.extend(f"- {n}" for n in notes)
        lines.append("")
    lines.insert(2, f"Result: {unlisted} unlisted difference(s) over {sum(1 for r in rows if r[1] != ['new state (no reference twin)'])} "
                    "compared captures.")
    lines.insert(3, "")
    (out / "WORDS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"WORDS.md: {unlisted} unlisted difference(s)")
    return 1 if unlisted else 0


def write_fixture(machine: str, path: Path) -> Path:
    """A machine's fixture as host.app --state-fixture reads it (no pictures), for the walks' dry runs."""
    f = machine_fixture(machine)
    f["media"] = {}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(f), encoding="utf-8")
    return path


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--fixture":
        ap = argparse.ArgumentParser()
        ap.add_argument("machine", choices=sorted(MACHINES))
        ap.add_argument("out", type=Path)
        a = ap.parse_args(argv[1:])
        print(write_fixture(a.machine, a.out))
        return 0
    if argv and argv[0] == "--compare":
        ap = argparse.ArgumentParser()
        ap.add_argument("out", type=Path)
        ap.add_argument("refdir", type=Path)
        a = ap.parse_args(argv[1:])
        return compare(a.out, a.refdir)
    v6_screens.health = health_with_contract
    v6_screens.states = states
    return v6_screens.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
