"""WP2's captures for the v6 early interface lane: the panel and the mode rules.

    python tools/early_wp2_screens.py OUT --renders R0,R1,R2,R3 [--scales 1.0,1.25] [--sizes 1920x1080,1280x800]
                                      [--states S02-images-added,...]
    python tools/early_wp2_screens.py --fixture STATE OUT.json  (a state's fixture for a walk's dry run, no pictures)

The capture run is tools/v6_screens.py's own: WP2 owns its builders, which now carry every contract field of plan
2.2-2.3 and build the plan's consumer machines, so this file only sets its states() to WP2's and calls its main(). No
engine runs and no graphics card is used: the window plays recorded service answers (host.app --state-fixture).

X-mode-moved, X-refused, X-halo-on, X-halo-4x, X-halo-unavailable and X-turbo; new, on the plan's machines (3.4), each
with its images planned by the real planner at that machine's memory cap:
- X-early-bolt-memory-64gb: Bolt for four images on the 64 GB PC, one refused for memory and one for its size
  (the plan named 2800 x 3500 for the memory case; at the 64 GB cap of 59.0 the planner refuses that one for its size,
  not for memory, so the 3840 x 2400 render is the memory case, as the planner answers);
- X-early-lighter-64gb: the 3840 x 2400 render at 2x on the 64 GB PC, which the planner lightens to fit memory (the plan
  named 2800 x 3500 at s1.5: that one is lightened by the render cap on every machine, not for memory); then two more
  images checked;
- X-early-modes-32gb: every scale of every image refused on the 32 GB PC, in the planner's own words (plan 1.3 C);
- X-early-small-card-12gbcard: the 64 GB PC with a 12 GB card: the mode rows' tooltips carry the card's message.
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

import v6_screens  # noqa: E402

V7_STATES = ["S02-images-added", "S13-rows", "S13-mode-settings", "S13-mode-list-limit", "S13-redux-settings", "X-commit-bolt",
             "X-mode-moved", "X-refused", "X-halo-on", "X-halo-4x", "X-halo-unavailable", "X-turbo"]
NEW_STATES = ["X-early-bolt-memory-64gb", "X-early-lighter-64gb", "X-early-modes-32gb", "X-early-small-card-12gbcard"]

_V6_STATES = v6_screens.states


def early_states():
    """The four new states, each on its machine (plan 3.4), reached as a person reaches them where that can be done."""
    mid, S = v6_screens.mid, {}
    # Bolt chosen for four images: Sample01 View-01 (3840 x 2400; Bolt's refusal 'memory' at the 64 GB cap), two gallery
    # interiors Bolt makes, and the seated restaurant (4000 x 2500; refused for its size). The two it refuses stay in Redux
    # with the limit word the session stores for them, as S13's recording holds it (Session.limitWord with the service's
    # figure); the window says the memory case in its own words (L.statusOf).
    f = v6_screens.base(machine="64gb")
    chosen = [0, 4, 5, 9]
    f["item_settings"] = {mid(i): {"mode": "fast", "scale": 2, "look": "Default"} for i in (4, 5)}
    f["item_settings"].update({mid(i): {"mode": "standard", "scale": 2, "look": "Default", "limitMode": "fast",
                                        "limit": "Over %g MP: runs in Redux" % v6_screens.fast_max_mp(),
                                        "limitSentence": "Too large for Bolt, so it runs in Redux."} for i in (0, 9)})
    f["scene"] = {"checked": [mid(i) for i in chosen], "viewed": mid(0)}
    S["X-early-bolt-memory-64gb"] = (f, [{"suffix": ""}, {"suffix": "rows", "tableShare": 0.55},
                                         {"suffix": "tip", "input": [{"hover": "modeRow_fast"}, {"wait": 1.2}]}],
                                     "64 GB PC, one RTX 5090: Bolt for four images; the 3840 x 2400 render refused for this "
                                     "computer's memory (no size figure said), the 4000 x 2500 one for its size; the row's "
                                     "tooltip with the service's own sentence; the table's cells taller")
    # one image the planner lightens at 2x to fit the 64 GB PC's memory, then two more checked (Ctrl+clicks on rows)
    f = v6_screens.base(machine="64gb")
    f["scene"] = {"checked": [mid(0)], "viewed": mid(0)}
    S["X-early-lighter-64gb"] = (f, [{"suffix": ""},
                                     {"suffix": "settings", "input": [{"click": "modeRow_standard"}, {"rest": True}, {"wait": 0.5}]},
                                     {"suffix": "three", "input": [{"click": "row:4", "mods": ["Ctrl"]}, {"click": "row:5", "mods": ["Ctrl"]},
                                                                   {"rest": True}, {"wait": 0.6}]}],
                                 "64 GB PC: the 3840 x 2400 render at 2x, which the planner lightens to fit memory: the scale "
                                 "line says so before the run (the service's note), in the list and in Redux's settings; "
                                 "then three images checked, one of them lightened")
    # the 32 GB PC: every scale refused for every image (plan 1.3 C), all twelve checked; then one image alone, its 2x
    # cell hovered (the planner's own sentence), and the commit's reason hovered
    f = v6_screens.base(machine="32gb")
    f["scene"] = {"checked": [mid(i) for i in range(12)], "viewed": mid(0)}
    S["X-early-modes-32gb"] = (f, [{"suffix": ""}, {"suffix": "rows", "tableShare": 0.55},
                                   {"suffix": "commit-tip", "input": [{"hover": "commit"}, {"wait": 1.4}]},
                                   {"suffix": "one", "input": [{"click": "row:0"}, {"rest": True}, {"hover": "scaleCell:0"}, {"wait": 1.4}]}],
                               "32 GB PC, one 16 GB card: every scale of every image refused by the planner for memory, said "
                               "in its words (the scale line, each row, the 2x cell's reason); nothing can start, and the "
                               "commit says why")
    # the 12 GB card: three images that plan at 2x; each mode row's tooltip carries the service's card message
    f = v6_screens.base(machine="12gbcard")
    f["scene"] = {"checked": [mid(i) for i in (4, 5, 6)], "viewed": mid(4)}
    S["X-early-small-card-12gbcard"] = (f, [{"suffix": ""}, {"suffix": "tip", "input": [{"hover": "modeRow_standard"}, {"wait": 1.2}]},
                                            {"suffix": "tip-bolt", "input": [{"hover": "modeRow_fast"}, {"wait": 1.2}]}],
                                        "64 GB PC with a 12 GB card: the mode rows keep their times; each row's tooltip carries "
                                        "the service's message that the card works in smaller pieces and its time is not "
                                        "measured yet")
    return S


def states():
    every = _V6_STATES()
    out = {k: every[k] for k in V7_STATES}
    out.update(early_states())
    return out


SKIP_TOP = {"captured", "commit", "name", "input", "scene", "qml_warnings", "waited_s"}
# this package's copy changes (old, new, why); every other difference is unlisted
COPY_CHANGES = [
    ("over 9 MP", "over 9.4 MP",
     "Bolt's size figure is the service's (/health engine.fast.max_mp: the planner's render cap over (2 x 2)^2, 9.375 MP, "
     "said to one decimal); the reference wrote 9. In the mode row's stay line (Panel.qml, L.staysWords) and, through "
     "L.modeRules, in Main.qml's cost-band tooltip (WP5's file, unchanged)."),
    ("Over 9 MP", "Over 9.4 MP",
     "The same figure in the table's limit word (Session.limitWord through L.modeRules; the S13 recording's stored word "
     "follows it)."),
    ("Softens bright and dark outlines along edges. May lighten the sides of thin dark lines at 4×.",
     "Softens bright and dark outlines along edges.",
     "Halo Reduction (beta)'s tooltip when the service does not list the switch (X-halo-unavailable): the caveat's scale is "
     "the listing's (/api/controls halo_reduction.caveat_from_factor), so with no listing no caveat is said. Listed, the "
     "words are the reference's."),
]
NEW_COPY = [
    ("Runs in Redux", "The table's cell for an image Bolt refuses for this computer's memory (L.statusOf; plan 1.3 B): no "
                      "size figure, which a memory refusal is not about."),
    ("Too large for Bolt on this computer: runs in Redux.", "The status row's sentence for that image: 5.0.1's words "
                                                            "(the Beta's CuSettingsPanel.qml)."),
    ("N of M too large for Bolt stay in Redux.", "The mode row's stay line when any checked image is refused for memory: "
                                                 "the reference's own no-figure form of L.staysWords."),
    ("Uses a lighter setting to fit this computer's memory.",
     "The scale line for one checked image the service lightens (its own note, /api/inputs scales[s].text.notes[0]; plan 1.3 A)."),
    ("N of M use(s) a lighter setting to fit this computer's memory. / Both use ... / All N use ...",
     "The scale line for several checked images (L.lighterLine)."),
    ("Lighter setting: To fit this computer's memory", "The Made with record's row for a run the service lightened "
                                                       "(version.plan.ram_limited)."),
    ("Finals. / Drafts. (the purpose, then only what the service has said)",
     "A mode row's job line when the service has said only some of its figures, or none (\"Finals. 2x to 8x.\" with no "
     "Looks said, \"Finals.\" with nothing); with every figure, the reference's words."),
    ("Not recorded", "Made with's Scale and Output rows for a record that carries no scale (the reference said 2x, a default figure)."),
    ("It uses a lighter setting to fit this computer's memory.", "The scale line for one lightened image when the service "
                                                                  "sends the flag without its note."),
    ("JPEG / PNG (Before's Format row without its depth)", "Before's Format row when the service has not read the source's "
                                                           "bit depth (the reference said 8-bit, a default figure)."),
]


def _norm(t):
    return re.sub(r"\s+", " ", str(t).replace(" ", " ")).strip()


def strings(report):
    """Every string value of a capture report by its path, walked recursively (plan 3.4); the plan's left-out keys are
    left out at the report's top level."""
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


def listed(old, new):
    o, n = _norm(old), _norm(new)
    for a, b, _why in COPY_CHANGES:
        if a in o and o.replace(a, b) == n:
            return a
    return None


def compare(out: Path, refdir: Path) -> int:
    lines = ["# WORDS: WP2's captures against the reference's (the design of record, `6274f65c`)", "",
             "For every capture here that also exists in the reference (the same state, size and scale), every string value of its "
             "report is compared with the reference's, walked recursively; the plan's left-out keys (captured, commit, name, input, "
             "scene, qml_warnings, waited_s) are left out at the report's top level. A difference is one of this package's "
             "listed copy changes or an unlisted one. New states have no reference twin; their words are listed under New copy.", "",
             "Listed copy changes:", ""]
    for a, b, why in COPY_CHANGES:
        lines.append(f"- \"{a}\" -> \"{b}\": {why}")
    lines += ["", "New copy (new states only):", ""]
    for a, why in NEW_COPY:
        lines.append(f"- \"{a}\": {why}")
    lines.append("")
    unlisted, compared, rows = 0, 0, []
    for rep in sorted(out.glob("*.json")):
        if not re.search(r"-\d+x\d+-\d+\.json$", rep.name):
            continue
        twin = refdir / rep.name
        if not twin.exists():
            rows.append((rep.stem, ["new state (no reference twin)"]))
            continue
        compared += 1
        a = strings(json.loads(twin.read_text(encoding="utf-8")))
        b = strings(json.loads(rep.read_text(encoding="utf-8")))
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
        rows.append((rep.stem, diffs or ["equal"]))
    for name, notes in rows:
        lines += [f"## {name}", ""] + [f"- {n}" for n in notes] + [""]
    lines[2:2] = [f"Result: {unlisted} unlisted difference(s) over {compared} compared captures.", ""]
    (out / "WORDS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"WORDS.md: {unlisted} unlisted difference(s) over {compared} compared captures")
    return 1 if unlisted else 0


def write_fixture(state: str, path: Path) -> Path:
    """A state's fixture as host.app --state-fixture reads it (no pictures), for the walks' dry runs."""
    fx = json.loads(json.dumps(states()[state][0]))
    fx["media"] = {}
    for k in ("media_alias", "version_results", "region_error"):
        fx.pop(k, None)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(fx), encoding="utf-8")
    return path


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--fixture":
        ap = argparse.ArgumentParser()
        ap.add_argument("state")
        ap.add_argument("out", type=Path)
        a = ap.parse_args(argv[1:])
        print(write_fixture(a.state, a.out))
        return 0
    if argv and argv[0] == "--compare":
        ap = argparse.ArgumentParser()
        ap.add_argument("out", type=Path)
        ap.add_argument("refdir", type=Path)
        a = ap.parse_args(argv[1:])
        return compare(a.out, a.refdir)
    v6_screens.states = states
    return v6_screens.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
