"""


same state, size and scale), every string value is compared, walked recursively, leaving out the top-level keys
captured, commit, name, input, scene, qml_warnings and waited_s. A difference is one of the lane's listed copy changes
(docs/STRINGS.md, "v6 early interface lane") or an unlisted one.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from early_wp2_screens import _norm, strings  # noqa: E402
from early_wp5_screens import COUNTER, NEW_KEYS  # noqa: E402

OUT_4X = ("integrate: the merged planner's outcome, not a word change: the 128 GB PC makes 4x of 2800 x 3500 (157 MP) on the Large-image engine (its class's 213 MP), where the reference's planner capped every output at 150 MP")
COPY_CHANGES = [
    ("over 9 MP", "over 9.4 MP", "WP2: Bolt's size figure is the service's (/health engine.fast.max_mp)"),
    ("Over 9 MP", "Over 9.4 MP", "WP2: the same figure in the table's limit word"),
    ("Softens bright and dark outlines along edges. May lighten the sides of thin dark lines at 4×.",
     "Softens bright and dark outlines along edges.",
     "WP2: Halo Reduction (beta)'s tooltip while the service does not list it (the caveat's scale is the listing's)"),
    ("PNG, JPEG, TIFF, WebP or BMP.", "PNG, JPEG, TIFF, WebP or BMP. Results up to 150 MP.",
     "WP5: the import page's cap from /health limits.max_output_mp"),
    ("For 16 GB cards and very large images. Slower.", "For cards up to 24 GB and very large images. Slower.",
     "WP6: Auto's rule is the service's (engine.memory.auto_balanced_max_gb)"),
    ("images are over 9 MP and run in Redux.", "images are too large for Bolt and run in Redux.",
     "merge: Bolt's figure only when every image kept in Redux is refused for its size"),
    # A failure's sentence is the service's own (error.text), as service_error makes it
    # for the recordings with the runner's classifier; the deck's sentence named a pass the service never sends
    ("GPU 2 ran out of graphics memory during the detail pass.",
     "The graphics card ran out of memory. Close other programs that use it, then try again.",
     "fix: the service's own sentence for the graphics card's memory at 2x"),
    ("GPU 2 ran out of graphics memory during the detail pass.",
     "The graphics card ran out of memory in pass 1 of 2. Try a smaller upscale, or close other programs that use it.",
     "fix: the service's own sentence for the graphics card's memory at 4x, in its first part"),
    ("The graphics card ran out of graphics memory during the detail pass.",
     "The graphics card ran out of memory. Close other programs that use it, then try again.",
     "fix: the service's own sentence (a recording with no card)"),
    # a card that failed to start: the service tries it again by itself with no limit (workers.retry_info)
    ("GPU 1 is off. Every image runs on GPU 2.", "GPU 1 could not start. Trying again.",
     "fix: the service says it is still trying the card, and sends no count"),
    ("GPU 1 is off for this batch. GPU 2 carries on.", "GPU 1 could not start. Trying again.",
     "fix: the same, during a batch"),
    ("GPU 1 is off for this batch. GPU 2 carries on alone.", "GPU 1 could not start and is being tried again. GPU 2 carries on alone until it starts.",
     "fix: the band's tooltip says what the status row says"),
    # The machine class's largest output (/health limits.max_output_mp)
    ("PNG, JPEG, TIFF, WebP or BMP.", "PNG, JPEG, TIFF, WebP or BMP. Results up to 213 MP.",
     "integrate L1: the 64 and 128 GB PCs' Large-image size (banded_plan.class_limit_mp)"),
    ("PNG, JPEG, TIFF, WebP or BMP.", "PNG, JPEG, TIFF, WebP or BMP. Results up to 157 MP.",
     "integrate L1: the 48 GB PC's Large-image size"),
    ("Results up to 150 MP.", "Results up to 213 MP.", "integrate L1: as above, against the merge's 150"),
    # the integration fix (v6b:integrate-fix): the largest output the planner accepts on this computer now; the
    # 64 GB PC's 70 MP and the 32 GB PC's 11 MP (213 MP once a table applies)
    ("PNG, JPEG, TIFF, WebP or BMP.", "PNG, JPEG, TIFF, WebP or BMP. Results up to 175 MP.",
     "integrate-fix: the 128 GB PC's largest accepted output with no finish table"),
    ("PNG, JPEG, TIFF, WebP or BMP.", "PNG, JPEG, TIFF, WebP or BMP. Results up to 70 MP.",
     "integrate-fix: the 64 GB PC's largest accepted output before its processor check"),
    ("PNG, JPEG, TIFF, WebP or BMP.", "PNG, JPEG, TIFF, WebP or BMP. Results up to 11 MP.",
     "integrate-fix: the 32 GB PC's largest accepted output"),
    ("Results up to 150 MP.", "Results up to 175 MP.", "integrate-fix: as above, against the merge's 150"),
    ("Results up to 150 MP.", "Results up to 70 MP.", "integrate-fix: as above, against the merge's 150"),
    ("Results up to 150 MP.", "Results up to 11 MP.", "integrate-fix: as above, against the merge's 150"),
    ("4\u00d7 would be too large for 1 of 4. ", "", OUT_4X),
    ("4\u00d7 would be too large for 2 of 8. ", "", OUT_4X),
    ("4\u00d7, 6\u00d7 and 8\u00d7 would be too large for this image.", "6\u00d7 and 8\u00d7 would be too large for this image.", OUT_4X),
    # attempt")
    ("4\u00d7 and above are Redux only.", "4\u00d7 would be too large for 1 of 9. 6\u00d7 and 8\u00d7 would be too large for all 9.",
     "hunt2: with Redux and Bolt images checked together the panel's limits follow the widest mode (Panel.limitsMode), "
     "so the scale line says the planner's refusals for the checked images, not Bolt's own limit"),
    ("Changes apply to the next image a card starts.",
     "Graphics memory changes when no image is upscaling. Other changes apply to the next image a card starts.",
     "hunt: a Graphics memory change made during a batch is held until no image runs"),
    ("The app's logs and records 0.2 GB. Your results are not counted.",
     "Logs, records and the app's copies of your images 0.2 GB.",
     "integrate, attempt 2: the state folder holds the copies of the images"),
    ("You can keep or remove the downloaded models and your settings.",
     "You can keep or remove the downloaded models, your settings and the app's copies of your images.",
     "integrate, attempt 2: the uninstaller's own option names the copies"),
]
NEW_ROW_LABELS = ("Engine",)
# (capture name's state, key, now, why): one key's change in one state, where a substring rule would be too wide
TOAST_UNDO_FOCUS = ("qa-fix-1 H2-4: Delete on the focused fourth row now leaves the focus on the row in its place (the table keeps its rows by key), not on the first row, so the first row's cut name no longer shows its tooltip and the list scrolls to the focused row at 1280 x 800")
KEY_CHANGES = [
    # v6b:integrate, attempt 2: the uninstall prompt names the app's copies of your images; the
    # zone report keeps a dialog item's first 160 characters, so the listed new text is cut where the report cuts it (the
    # picture shows the whole sentence)
    ("X-uninstall", "dialogFit[0].items[1].name",
     "The app closes and Windows removes it. You can keep or remove the downloaded models and your settings. Your results are never removed.",
     "The app closes and Windows removes it. You can keep or remove the downloaded models, your settings and the app's copies of your images. Your results are never r",
     "integrate, attempt 2: the uninstaller's own option names the copies"),
    ("S11-row-menu", "menuItems[1]", "Try again on one card", "Try again at 2\u00d7 (smaller result)",
     "fix: the image ran on one card, so Try again on one card is not offered; the later items move up"),
    ("S11-row-menu", "menuItems[2]", "Try again at 2\u00d7 (smaller result)", "-", "fix: moved up"),
    # (v6b:qa-fix-1, a failed row's menu has Save support details... and Open logs after its recoveries, so the items after
    ("S11-row-menu", "menuItems[3]", "-", "Save support details\u2026", "qa-fix-1 (G12): the failure's details from its own row menu"),
    ("S11-row-menu", "menuItems[4]", "Copy file name", "Open logs", "qa-fix-1 (G12): the failure's details from its own row menu"),
    ("S11-row-menu", "menuItems[5]", "Remove", "-", "qa-fix-1: the separator before Copy file name and Remove"),
    ("S11-row-menu", "menuItems[6]", "", "Copy file name", "qa-fix-1: moved down"),
    ("S11-row-menu", "menuItems[7]", "", "Remove", "qa-fix-1: moved down"),
    # v6b:qa-fix-1: the other cards' images still run, and the service takes no memory change while any image runs
    ("S11-row-menu", "menuItems[0]", "Try again using less memory",
     "Try again using less memory (disabled: Use less memory can be turned on once the other images in this batch finish.)",
     "qa-fix-1 HUNT3-1: offered disabled with its reason while the batch's other images run (the service refuses the change)"),
    ("X-refused", "commitText", "Upscale 10 images at 2\u00d7", "Upscale 11 images", OUT_4X),
    ("X-refused", "tableRows[11].status", "tooLarge", "ready", OUT_4X),
    ("X-refused", "tableRows[11].statusWord", "Too large for 4\u00d7", "", OUT_4X),
    ("X-refused", "tableRows[11].statusSentence", "4\u00d7 would make a 11,200 \u00d7 14,000 px image (157 MP). The largest supported output is about 150 MP.", "", OUT_4X),
    ("X-refused", "tableRows[11].time", "", "about 1 h 54 min", OUT_4X),
    ("X-refused", "tableRows[11].timeDrawn", "", "about 1 h 54 min", OUT_4X),
    ("X-refused", "halo.ready[10]", "", "ma1b2c3d4000b", OUT_4X),
    ("X-refused", "halo.rows[11].status", "tooLarge", "ready", OUT_4X),
    ("X-refused-menu", "commitText", "Upscale 10 images at 2\u00d7", "Upscale 11 images", OUT_4X),
    ("X-refused-menu", "tableRows[11].status", "tooLarge", "ready", OUT_4X),
    ("X-refused-menu", "tableRows[11].statusWord", "Too large for 4\u00d7", "", OUT_4X),
    ("X-refused-menu", "tableRows[11].statusSentence", "4\u00d7 would make a 11,200 \u00d7 14,000 px image (157 MP). The largest supported output is about 150 MP.", "", OUT_4X),
    ("X-refused-menu", "tableRows[11].time", "", "about 1 h 54 min", OUT_4X),
    ("X-refused-menu", "tableRows[11].timeDrawn", "", "about 1 h 54 min", OUT_4X),
    ("X-refused-menu", "halo.ready[10]", "", "ma1b2c3d4000b", OUT_4X),
    ("X-refused-menu", "halo.rows[11].status", "tooLarge", "ready", OUT_4X),
    ("X-one-card-failed", "costShown", "About 5 h left on GPU 2 / Done around 3:41\u00a0am tomorrow", "About 5 h 35 min left / Done around 4:13\u00a0am tomorrow", "integrate: the band draws its short form (line1Short) once the merged planner's longer figure no longer fits its room; line1 still says \"left on GPU 2\""),
    # v6b:integrate-fix, second round: one rule for every Remove door; the row menu of a queued row offered Remove,
    # which did nothing (Session.removeChecked kept queued images), and now says why it stays
    ("S11-row-menu-right", "menuItems[3]", "Remove", "Remove (disabled: A queued image stays until you take it out of the batch.)",
     "integrate-fix: a queued image stays until it is taken out of the batch; Remove did nothing there"),
    # v6b:qa-fix-1: the focus after Delete on a focused row
    ("X-toast-undo", "cut[0].text", "Sample01_2026_\u2026VIS_View-01_REV-D.jpg", "Sample01_2026_\u2026View-02_REV-D.jpg", TOAST_UNDO_FOCUS),
    ("X-toast-undo", "cut[1].text", "Sample01_2026_\u2026View-02_REV-D.jpg", "Sample01_2026_\u2026VIS_Aerial-01_REV-D.jpg", TOAST_UNDO_FOCUS),
    ("X-toast-undo", "cut[1].whole", "Sample01_2026_House_VIS_View-02_REV-D.jpg", "Sample01_2026_House_VIS_Aerial-01_REV-D.jpg", TOAST_UNDO_FOCUS),
    ("X-toast-undo", "cut[2].kind", "name", "", TOAST_UNDO_FOCUS),
    ("X-toast-undo", "cut[2].text", "Sample01_2026_\u2026VIS_Aerial-01_REV-D.jpg", "", TOAST_UNDO_FOCUS),
    ("X-toast-undo", "cut[2].whole", "Sample01_2026_House_VIS_Aerial-01_REV-D.jpg", "", TOAST_UNDO_FOCUS),
    ("X-toast-undo", "tipsShown[0].name", "Sample01_2026_House_VIS_View-01_REV-D.jpg, Ready", "", TOAST_UNDO_FOCUS),
    ("X-toast-undo", "tipsShown[0].tip", "Sample01_2026_House_VIS_View-01_REV-D.jpg", "", TOAST_UNDO_FOCUS),
]


def key_listed(stem, key, old, new):
    for state, k, a, b, _why in KEY_CHANGES:
        if re.fullmatch(re.escape(state) + r"-\d+x\d+-\d+", stem) and k == key and _norm(old) == _norm(a) and _norm(new) == _norm(b):
            return True
    return False


def listed(old, new):
    o, n = _norm(old), _norm(new)
    for a, b, _why in COPY_CHANGES:
        if a in o and o.replace(a, b) == n:
            return a
    return None


# the planner's figures (v6b:integrate): since 5.0.1's memory model and 5.0.2's routing were merged (v6b:memory-port), the
# only figures (durations, clock times, numbers) is the service's figure, not a word change, and is counted apart
_DUR = re.compile(r"\d+(?:[.,]\d+)? ?(?:h|min|s|MB|GB|MP|px|%)\b(?: \d+ ?min)?")
_CLOCK = re.compile(r"\d{1,2}:\d{2}(?:\s|\u00a0)?(?:am|pm)?(?: tomorrow)?")
_NUM = re.compile(r"\d+(?:[.,]\d+)*")


def figure_shape(text):
    t = _CLOCK.sub("<clock>", _norm(text or ""))
    t = _DUR.sub("<fig>", t)
    return _NUM.sub("#", t)


def drop_new_rows(obj, seen):
    """obj without the list items that are rows NEW_ROW_LABELS names ({label, value}); their words go into seen."""
    if isinstance(obj, dict):
        return {k: drop_new_rows(v, seen) for k, v in obj.items()}
    if isinstance(obj, list):
        keep = []
        for v in obj:
            if isinstance(v, dict) and v.get("label") in NEW_ROW_LABELS:
                seen.append(f"{v.get('label')}: {v.get('value')}")
                continue
            if isinstance(v, list) and any(isinstance(x, str) and x in [f"recordRow:{n}" for n in NEW_ROW_LABELS] for x in v):
                continue
            keep.append(drop_new_rows(v, seen))
        return keep
    return obj


def compare(out: Path, refdir: Path) -> int:
    lines = ["# WORDS: the merged v6's regression captures against the reference's (the design of record, `6274f65c`)", "",
             "Every string value of each report with a reference twin (same state, size and scale) is compared, walked "
             "recursively, leaving out the top-level keys captured, commit, name, input, scene, qml_warnings and "
             "waited_s. Written by tools/early_merge_words.py (v6b:ui-merge).", "", "Listed copy changes:", ""]
    lines += [f"- \"{a}\" -> \"{b}\": {why}" for a, b, why in COPY_CHANGES] + [""]
    lines += ["One key's changes in one state:", ""]
    lines += [f"- {st} `{k}`: \"{a}\" -> \"{b}\": {why}" for st, k, a, b, why in KEY_CHANGES] + [""]
    unlisted, compared, equal, rows, new_keys, figures = 0, 0, 0, [], {}, 0
    for rep in sorted(out.glob("*.json")):
        if not re.search(r"-\d+x\d+-\d+\.json$", rep.name):
            continue
        twin = refdir / rep.name
        if not twin.exists():
            rows.append((rep.stem, ["no reference twin"]))
            continue
        compared += 1
        a = strings(json.loads(twin.read_text(encoding="utf-8")))
        added_rows = []
        b = strings(drop_new_rows(json.loads(rep.read_text(encoding="utf-8")), added_rows))
        for w in added_rows:
            new_keys.setdefault(w, []).append(rep.stem)
        # words are listed apart, as WP5's comparison does
        for k in [k for k in b if k.split(".")[0].split("[")[0] in NEW_KEYS]:
            if b[k]:
                new_keys.setdefault(b[k], []).append(rep.stem)
        a = {k: v for k, v in a.items() if k.split(".")[0].split("[")[0] not in NEW_KEYS}
        b = {k: v for k, v in b.items() if k.split(".")[0].split("[")[0] not in NEW_KEYS}
        diffs = []
        for k in sorted(set(a) | set(b)):
            # a key one side has as "" and the other lacks is the same nothing (WP5: the band's forms carry an empty tip)
            if (a.get(k) or "") == (b.get(k) or ""):
                continue
            old, new = a.get(k) or "", b.get(k) or ""
            if COUNTER.match(old) and COUNTER.match(new) and re.sub(r"\d+ s", "# s", old) == re.sub(r"\d+ s", "# s", new):
                diffs.append(f"`{k}`: timing (the starting engine's seconds: \"{old}\" / \"{new}\")")
                continue
            which = listed(a.get(k) or "", b.get(k) or "") if k in a and k in b else None
            if not which and k in a and k in b and figure_shape(old) == figure_shape(new):
                figures += 1
                diffs.append(f"`{k}`: figure (the planner's: \"{_norm(old)}\" / \"{_norm(new)}\")")
                continue
            if which:
                diffs.append(f"`{k}`: listed (\"{_norm(a[k])}\" -> \"{_norm(b[k])}\")")
            elif key_listed(rep.stem, k, old, new):
                diffs.append(f"`{k}`: listed for this state (\"{_norm(old)}\" -> \"{_norm(new)}\")")
            else:
                unlisted += 1
                diffs.append(f"`{k}`: UNLISTED: reference {json.dumps(a.get(k), ensure_ascii=False)} / now "
                             f"{json.dumps(b.get(k), ensure_ascii=False)}")
        if not diffs or all(x.startswith("`") and (": timing (" in x or ": figure (" in x) for x in diffs):
            equal += 1
        rows.append((rep.stem, diffs or ["equal"]))
    lines[2:2] = [f"Result: {compared} compared, {equal} equal in words, {unlisted} unlisted difference(s), {figures} "
                  "difference(s) of the planner's figures only (counted as equal in words).", ""]
    lines += ["Words in WP5's new report keys (not in the reference's reports), with the captures that draw them:", ""]
    lines += [f"- \"{w}\": {len(st)} capture(s), e.g. {st[0]}" for w, st in sorted(new_keys.items())] + [""]
    for name, notes in rows:
        lines += [f"## {name}", ""] + [f"- {n}" for n in notes] + [""]
    (out / "WORDS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"WORDS.md: {compared} compared, {equal} equal (timing and figures counted equal), {unlisted} unlisted, "
          f"{figures} figure-only")
    return unlisted


if __name__ == "__main__":
    raise SystemExit(1 if compare(Path(sys.argv[1]), Path(sys.argv[2])) else 0)
