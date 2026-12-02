"""The v6 UI gates that need the real window and the demo engine ("this run").

Each test runs one scenario of tests/qa/drive_v6.py in its own process (the real v6 window and service, the fake
engine, offscreen) and checks the gate's pass condition. With V6_GATES_OUT set, each writes its proof into
<V6_GATES_OUT>/<gate>/ (the run's key log, the job store's records, the timings), so a judge opens what was measured:
- G4  scope and per-image settings: the scripted 9-image scenario against the job store;
- G5  modal integrity: the key log with every dialog, Repair and setup open; the engine ended mid-batch;
- G8  keyboard: the walk of the live bindings, single keys outside the picture, the four corners at 100 %, Esc;
"""
import json
import os
import re
from pathlib import Path

import pytest

from tests.test_host_states import drive

pytest.importorskip("PySide6")
pytest.importorskip("PIL")


def proof(gate, data, summary):
    out = os.environ.get("V6_GATES_OUT")
    if not out:
        return
    d = Path(out) / gate
    d.mkdir(parents=True, exist_ok=True)
    (d / "proof.json").write_text(json.dumps(data, indent=1, default=str), encoding="utf-8")
    (d / "RESULT.md").write_text(summary, encoding="utf-8")


def test_g4_the_scripted_scenario_matches_the_job_store(tmp_path):
    found = drive("gate_g4", tmp_path, CU_FAKE_GPUS="2")
    ok = (found["store_equals_plan"] and found["only_the_three_changed"] and found["apply_made_one_undo"]
          and found["apply_took_the_viewed_settings"] and found["undo_restored"] and found["queued_untouched_by_apply"])
    proof("G4", found, "# G4 Scope and per-image settings (fake engine)\n\n"
          f"Result: {'PASS' if ok else 'FAIL'}\n\n"
          "Scenario: add 9 (6 interiors, 3 exteriors); check the interiors, Light and Protect; check the exteriors,\n"
          "Strong at 4x; Upscale (the service paused so the queue stays queued); change 3 queued (Default); add two\n"
          "images; Apply to all ready; Undo.\n\n"
          f"- the job store's item settings equal each image's plan after Upscale: {found['store_equals_plan']}\n"
          f"- changing three queued images changed exactly those three in the store: {found['only_the_three_changed']} ({found['changed_ids']})\n"
          f"- Apply to all ready: one Undo step {found['apply_made_one_undo']}, took the viewed image's settings {found['apply_took_the_viewed_settings']}, "
          f"Undo restored {found['undo_restored']}, the queued images untouched {found['queued_untouched_by_apply']}\n\n"
          "proof.json holds the plan and the store's records after each step. The people part (three colleagues, under\n"
          "2 min each) is pending (P).\n")
    assert ok, found


def test_g5_no_key_reaches_behind_any_dialog_and_the_workspace_survives_the_engine(tmp_path):
    found = drive("gate_g5", tmp_path, CU_FAKE_STAGE_SECONDS="6")      # a batch long enough to hold the confirmations open
    rows = found["dialogs"]
    # Repair and first-run setup are full-window states with their own doors (Repair's Cancel; setup is the first run),
    # not dialogs Esc dismisses
    full_window = ("Repair", "First-run setup")
    ok_dialogs = all(r["opened"] and not r["changed_behind"] and r["tab_40_stayed_inside"] and (r["esc_closed"] or r["dialog"] in full_window)
                     for r in rows)
    ok_engine = (found["workspace_at_0_3_s"]["mounted"] and found["workspace_at_6_s"]["mounted"] and not found["setup_after_kill"]
                 and found["running_after_the_confirmations"])
    lines = "\n".join(f"| {r['dialog']} | {r['opened']} | {r['changed_behind'] or 'nothing'} | {r['tab_40_stayed_inside']} | {r['esc_closed']} | {r['focus_returned_to_workspace']} |" for r in rows)
    proof("G5", found, "# G5 Modal integrity (real window, demo engine)\n\n"
          f"Result: {'PASS' if ok_dialogs and ok_engine else 'FAIL'}\n\n"
          "Keys pressed with each one open: Delete, Ctrl+Enter, Ctrl+A, B, M, 0, 1, Ctrl+L, F11, Right; then Tab 40 times; Esc.\n\n"
          "| Open | Opened | Changed behind | 40 Tabs stayed inside | Esc closed it | Focus back in the workspace |\n|---|---|---|---|---|---|\n"
          + lines + "\n\n"
          f"The engine ended mid-batch: workspace mounted at {found['workspace_at_0_3_s']['t']} s: {found['workspace_at_0_3_s']['mounted']}; "
          f"at {found['workspace_at_6_s']['t']} s: {found['workspace_at_6_s']['mounted']}; setup shown: {found['setup_after_kill']}.\n"
          "Repair and first-run setup are full-window states (no Esc door by design: Repair is cancelled from its card, setup\n"
          "is the first run); their row records whether Esc closed them.\n")
    assert ok_engine, found
    assert all(r["opened"] and not r["changed_behind"] and r["tab_40_stayed_inside"] for r in rows), rows


CORNERS = {"top left": (True, True), "bottom right": (False, False), "bottom left": (True, False), "top right": (False, True)}


def corners_ok(found):
    """Each corner's view touches its own two edges of the result at 100 %, with the picture itself focused (v6 screens
    v5, C4-02: v4's walk logged bottom left equal to bottom right and passed; the hidden Split seam held the focus and
    took the horizontal arrows), and every arrow and Shift+arrow pressed once from the centre moves the view its way."""
    reached = {c["corner"]: c for c in found["corners"]}
    def touches(v, left, top):
        x, y, w, h = v
        return (abs(x) < 1e-6 if left else abs(x + w - 1) < 1e-6) and (abs(y) < 1e-6 if top else abs(y + h - 1) < 1e-6)
    ok = all(k in reached and touches(reached[k]["view"], *edges) for k, edges in CORNERS.items())
    ok = ok and all(c["zoom"] == 1 for c in found["corners"]) and reached["bottom right"]["view"][2] < 0.5 and found["inspected_result_width"] >= 7680
    ok = ok and all(c.get("focus_is_picture", False) for c in found["corners"])
    want = {"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1)}
    arrows = found.get("arrows_from_centre") or []
    ok = ok and len(arrows) == 8 and all(
        a["focus_is_picture"] and (a["after"][0] - a["before"][0]) * want[a["key"].split("+")[-1]][0] >= 0
        and (a["after"][1] - a["before"][1]) * want[a["key"].split("+")[-1]][1] >= 0 and a["after"] != a["before"] for a in arrows)
    return ok


def test_g8_every_binding_acts_and_the_picture_is_inspected_by_keyboard(tmp_path):
    found = drive("gate_g8", tmp_path)
    inert = [w for w in found["shortcuts"] if not w["did"]]
    corners = found["corners"]
    ok_corners = corners_ok(found)
    fd = found["full_detail"]
    ok_detail = fd["loaded_and_drawn"] >= 1 and all(st == 1 for st in fd["status"]) and not fd["chip_says_preview"]
    sp = found["split"]
    ok_split = all(x["view"] == "split" and len(x["panes"]) == 2 and all(p["bare_share"] <= 0.05 and p["chip"] for p in x["panes"])
                   for x in (sp, found["split_by_s"]))
    view_keys = {w["what"]: bool(w["did"]) for w in found["shortcuts"] if w["what"] in ("Single", "Split", "Side by side")}
    # v4: each single key acts with the picture focused, none does with the preference off, and every drag has a
    # keyboard way (WCAG 2.5.7)
    on, off, da = found["single_keys_in_picture"], found["single_keys_switched_off"], found["drag_alternatives"]
    ok_single = (all(k["picture_focused"] and k["changed"] for k in on) and found["single_keys_preference"] is False
                 and all(k["picture_focused"] and not k["changed"] for k in off))
    ok_drag = (da["seam"]["focused"] and da["seam"]["after"] != da["seam"]["before"] and da["navigator"]["focused"]
               and da["navigator"]["after"] != da["navigator"]["before"] and da["table_divider"]["taller"] > da["table_divider"]["before"]
               and da["table_divider"]["shorter"] < da["table_divider"]["taller"])
    ok = (not found["single_keys_outside_picture_changed"] and ok_corners and found["running_after_escape"] and ok_detail and ok_split
          and found["walk_state"]["result"] and view_keys.get("Split") and view_keys.get("Side by side") and ok_single and ok_drag)
    keys_on = "\n".join(f"| {k['key']} | {k['picture_focused']} | {json.dumps(k['changed']) or 'nothing'} |" for k in on)
    keys_off = "\n".join(f"| {k['key']} | {k['picture_focused']} | {json.dumps(k['changed']) if k['changed'] else 'nothing'} |" for k in off)
    walk = "\n".join(f"| {w['what']} | {w['keys']} | {', '.join(sorted(w['did'])) or 'no change on this state'} |" for w in found["shortcuts"])
    proof("G8", found, "# G8 Keyboard (real window, demo engine)\n\n"
          f"Result: {'PASS' if ok else 'FAIL'}\n\n"
          "Every binding of window.keyMap (the list the Shortcuts page is generated from), pressed once on a workspace\n"
          "with two images; what changed is logged. A binding that changes nothing here acts on a state this one does not\n"
          "have (Undo with nothing to undo, Delete outside the table).\n\n| Command | Keys | What it did |\n|---|---|---|\n" + walk + "\n\n"
          f"Single keys with the table focused changed: {found['single_keys_outside_picture_changed'] or 'nothing'}\n"
          f"Corners at 100 % by keyboard (each view's rect must touch its own two edges, the picture itself focused): {json.dumps(corners)}\n"
          f"Each arrow and Shift+arrow once from the centre: {json.dumps(found.get('arrows_from_centre'))}\nEsc while running stopped nothing: {found['running_after_escape']}\n"
          f"Full detail at 100 % from the demo service's region answer: {json.dumps(fd)}\n"
          f"The walk ran with a finished result viewed and a change to undo: {json.dumps(found['walk_state'])}\n"
          f"Split by Ctrl+Alt+2 on that result, each pane's bare-canvas share read from the window's pixels (at most 0.05): {json.dumps(sp)}; by S with the picture focused: {json.dumps(found['split_by_s'])}\n\n"
          "Single keys with the picture focused, each from a state it changes (Single at 50 %, Before off):\n\n| Key | Picture focused | What changed |\n|---|---|---|\n"
          + keys_on + "\n\nThe same keys after Preferences > Shortcuts' switch was turned off (window.singleKeys = "
          + str(found["single_keys_preference"]) + "):\n\n| Key | Picture focused | What changed |\n|---|---|---|\n" + keys_off + "\n\n"
          f"Every drag has a keyboard way (WCAG 2.5.7): {json.dumps(da)}\n")
    assert ok, found
    assert len(inert) < len(found["shortcuts"]) / 2, inert


def test_g11_files_written_equal_the_dialogs_names_and_copies_need_no_gpu(tmp_path):
    """G11 on the fake engine: three images with their own settings run as one job per settings group; each file is
    named as the Upscale dialog said; the Bolt result is in Drafts; Stop batch reaches every job. Save copies is the
    host's own (no engine, no graphics card): a copy never enlarges, never overwrites, writes no settings file."""
    found = drive("batch_groups", tmp_path, CU_FAKE_GPUS="2")
    named = [Path(r["output"]).name == p["name"] for r, p in zip(found["ran"], found["planned"])]
    drafts = [("Drafts" in Path(r["output"]).parts) == (r["mode"] == "fast") for r in found["ran"]]
    from host.workspace_qt import save_copy
    from PIL import Image
    src = tmp_path / "master.png"
    Image.new("RGB", (800, 500), (90, 90, 90)).save(src)
    out = tmp_path / "copies"
    out.mkdir()
    first, _ = save_copy(src, out, "master_client", "jpeg", 92, 400)
    second, _ = save_copy(src, out, "master_client", "jpeg", 92, 4000)
    with Image.open(first) as a, Image.open(second) as b:
        sizes = [a.size, b.size]
    listing = sorted(p.name for p in out.iterdir())
    cs = found["compare_sync"]
    ok_sync = (cs["panes"] >= 4 and len({tuple(a) for a in cs["after"]}) == 1 and cs["after"][0] != cs["before"][0]
               and all(z == 1 for z in cs["zoom"]))
    # Pause and the engine's restart across those jobs
    bs = found["beside"]
    want = {r["path"]: str(Path(r["path"]).parent / "Enhanced" / ("Drafts" if r["mode"] != "standard" and found["drafts_on"] else ""))
            for r in bs["ran"]}
    beside_dirs = [str(Path(r["output"]).parent).rstrip("\\/") == want[r["path"]].rstrip("\\/") for r in bs["ran"]]
    beside_named = [Path(r["output"]).name == p["name"] for r, p in zip(sorted(bs["ran"], key=lambda r: r["path"]), sorted(bs["planned"], key=lambda p: p["path"]))]
    working = ("preparing", "running", "finishing")
    paused_ok = (not any(s in working for s in bs["paused_states"]) and bs["paused_states"] == bs["paused_after_2s"]
                 and any(s != "done" for s in bs["paused_states"]))
    # a third folder with an image named as one in the first (each named in its own folder, never
    # '_2'); the restart leg proven only with images still to do; Stop batch across the folders' jobs
    stopped_ok = (bs.get("stop_opens_beside") and bs.get("stop_jobs") == 4
                  and not any(s.split(" ")[0] in working + ("queued",) for s in bs.get("after_stop") or ["running"]))
    ok_beside = (bs["folders"] == 3 and bs["opens_beside"] and bs["start_enabled"] and bs["jobs"] == 4 and all(beside_dirs)
                 and all(beside_named) and paused_ok and len({r["job"] for r in bs["ran"]}) == 4
                 and bs["pending_at_engine_end"] > 0 and stopped_ok)
    ok = all(named) and all(drafts) and sizes == [(400, 250), (800, 500)] and listing == ["master_client.jpg", "master_client_2.jpg"] and ok_sync and ok_beside
    proof("G11", {"batch": found, "copies": {"listing": listing, "sizes": sizes}}, "# G11 Delivery (fake engine and the host)\n\n"
          f"Result: {'PASS' if ok else 'FAIL'}\n\n"
          f"- each file is named as the Upscale dialog said: {named}\n- the Bolt result is in Drafts and the finals are not: {drafts}\n"
          f"- jobs in the second batch (one per settings group): {found['jobs_in_second_batch']}; after Stop batch: {found['after_stop']}\n"
          f"- images from three folders, two of them with one file name: the dialog opens on Enhanced in each image's folder ({bs['opens_beside']}), Start live ({bs['start_enabled']}),\n"
          f"  its line: \"{bs['save_to']}\"; jobs: {bs['jobs']} (a group and folder each); while paused: {bs['paused_states']}, 2 s later:\n"
          f"  {bs['paused_after_2s']} (nothing starts); the engine ended with {bs['pending_at_engine_end']} not done (more than 0 required, v6 C5-06) and the restart carried every job on;\n"
          f"  each result in its own folder's Enhanced, the draft in Enhanced\\Drafts: {beside_dirs}; named as the dialog said: {beside_named}\n"
          f"  ({[Path(p['path']).parent.name + '/' + p['name'] for p in bs['planned']]})\n"
          f"- Stop batch across the folders' jobs (v6 C5-06): beside again {bs.get('stop_opens_beside')}, jobs running {bs.get('stop_jobs')}, after Stop batch {bs.get('after_stop')}\n"
          f"- Save copies (the host, no graphics card): files {listing}, sizes {sizes} (a long edge of 4000 never enlarges an\n"
          "  800 px master; a taken name gets the next free number; no settings file is written)\n"
          f"- Compare's four panes move together (Before and three versions): a drag in the Before pane at 100 % moved every pane's picture the same way: before {cs['before']}, after {cs['after']}, zoom {cs['zoom']}\n"
          "Colour and bit depth in real files against the dialog's lines wait for the real engine (B).\n")
    assert ok, found


def test_g16_a_tooltip_closes_with_its_menu_and_its_control(tmp_path):
    """
    beside it together, and a Look chosen by pointer leaves no hint up once the pointer moves on (v5 left the Look's
    hint 'More new detail, for soft renders.' over the status row)."""
    found = drive("tip_closes", tmp_path)
    up_open = [t for t in found["menu_tip_while_open"] if t["inMenu"]]
    left = found["menu_tip_200ms_after_esc"] + found["menu_tip_800ms_after_esc"]
    stale = [t for t in left if t["inMenu"] or not t["visible"]]
    look_left = [t for t in found["look_tip_200ms_after"] if t["inMenu"] or not t["visible"] or "look" in t["name"].lower()]
    ok = bool(up_open) and not found["menu_open_after_esc"] and not stale and not look_left and found["look_chosen"] == "Strong"
    proof("G16-tooltips-close", found, "# G16 A tooltip closes with what owns it (real window, demo engine)\n\n"
          f"Result: {'PASS' if ok else 'FAIL'}\n\n"
          f"- Edit's Undo, unavailable, hovered: its reason is up beside the menu ({[t['tip'] for t in up_open]})\n"
          f"- Esc: the menu closed ({not found['menu_open_after_esc']}); tooltips up 200 ms and 800 ms later: {left}\n"
          f"- the Look chosen by pointer ({'from its list' if found['look_is_a_list'] else 'by its cell'}, now {found['look_chosen']}); "
          f"its hint while it was hovered: {[t['tip'] for t in found['look_hint_while_open']]}; tooltips up 200 ms after the pointer left: {found['look_tip_200ms_after']}\n")
    assert ok, found


def test_g16_the_accessibility_tree_announcements_targets_tooltips_and_focus(tmp_path):
    """G16 on the real host: every reachable control named; the whole
    tree with roles, names and values, the table's rows and column headers (1.3.1, 4.1.2); a tooltip that stays while the
    pointer is on it and closes on Esc (1.4.13); every row action and icon button at least 32 px (2.5.8); no focused
    panel control under the pinned bands (2.4.11); add, start, finish, remove announced politely and a failure
    assertively (4.1.3; the failure from a second run with the fake engine's out-of-memory fault)."""
    found = drive("a11y", tmp_path, CU_FAKE_GPUS="2")
    failed = drive("a11y_failed", tmp_path / "f", CU_FAKE_FAULT="oom")
    walks = {k: found[k] for k in ("workspace", "preferences", "upscale_dialog")}
    ok_names = all(not v["unnamed"] for v in walks.values())
    t = found["table"]
    ok_tree = len(t["rows"]) >= 2 and all(r.strip() for r in t["rows"]) and len(t["column_headers"]) >= 5 and t["table"] and not found["unnamed_with_role"]
    tip = found["tooltip_hover"]
    ok_tip = tip.get("shown_on_hover") and tip.get("stays_with_pointer_on_it") and tip.get("esc_closes_it")
    ok_targets = bool(found["targets"]) and not found["targets_under_32"]
    fno = found["focus_not_obscured"]
    ok_focus = len(fno["focused_in_panel"]) >= 5 and not fno["under_the_band"]
    said = found["announced"] + failed["announced"]
    polite = [a for a in found["announced"] if not a["assertive"]]
    kinds = {"add": any("added" in a["text"] for a in polite), "start": any(a["text"].startswith("Upscaling") for a in polite),
             "finish": any(" done" in a["text"] for a in polite), "remove": any(a["text"].startswith("Removed") for a in polite),
             "failure (assertive)": any(a["assertive"] and "Failed" in a["text"] for a in failed["announced"])}
    ok_said = all(kinds.values())
    ok = ok_names and ok_tree and ok_tip and ok_targets and ok_focus and ok_said
    proof("G16", {"run": found, "failure_run": failed}, "# G16 Accessibility, the in-run part (real host, demo engine)\n\n"
          f"Result: {'PASS' if ok else 'FAIL'}\n\n"
          "4.1.2 Every visible control a person can reach with Tab has an accessible name (Qt Accessible):\n\n"
          + "\n".join(f"- {k}: {v['focusable']} focusable, unnamed {v['unnamed']}" for k, v in walks.items())
          + f"\n\n1.3.1 The whole tree (every visible item with a role; proof.json, run.tree): {len(found['tree'])} items, roles {found['tree_roles']};"
          f" the table {t['table']}, {len(t['rows'])} rows, column headers {t['column_headers']}, the Status filter {t['filter_header']};"
          f" items with a role and no name (outside graphics, panes and rows): {found['unnamed_with_role']}\n\n"
          f"1.4.13 The cost band's tooltip: shown on hover {tip.get('shown_on_hover')}, stays with the pointer on it {tip.get('stays_with_pointer_on_it')},"
          f" closes on Esc {tip.get('esc_closes_it')} ({tip.get('tooltip_rect')})\n\n"
          f"2.5.8 Row actions and icon buttons measured: {len(found['targets'])}; under 32 px: {found['targets_under_32']}\n\n"
          f"2.4.11 Tab through the panel's settings at 1280 x 800 (the body scrolls): focused {fno['focused_in_panel']}; under the pinned bands: {fno['under_the_band']}\n\n"
          "4.1.3 Announcements (the live region; assertive for a failure):\n\n| Said | Assertive |\n|---|---|\n"
          + "\n".join(f"| {a['text']} | {a['assertive']} |" for a in said) + f"\n\nKinds: {kinds}\n\n"
          "Contrast theme: X-contrast-theme pictures (an injected system palette, W9). A person's Narrator run is pending (P).\n")
    assert ok, {"names": ok_names, "tree": ok_tree, "tip": ok_tip, "targets": ok_targets, "focus": ok_focus, "said": kinds, "found": found}


def test_finish_in_the_background_keeps_the_engine_and_closes_when_the_batch_ends(tmp_path):
    """
    (v1). Now the window hides and the host stays open with the tray's progress (a stand-in icon offscreen), Open brings
    it back, and when the batch ends with the window hidden the app closes by itself (exit code 0, no FOUND line)."""
    import re
    import subprocess
    import sys
    import time
    from tests.test_host_states import DRIVER, ROOT
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic",
               CU_FAKE_STAGE_SECONDS="3", CU_FAKE_GPUS="1", CU_LIVE_PREVIEW="off", CU_TRAY_STUB="1")
    t0 = time.monotonic()
    done = subprocess.run([sys.executable, "-B", str(DRIVER), "tray_finish", str(tmp_path / "state")], cwd=ROOT, env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=400)
    took = round(time.monotonic() - t0, 1)
    m = re.search(r"^TRAY (.*)$", done.stdout, re.M)
    assert m, (done.stdout + done.stderr)[-3000:]
    found = json.loads(m.group(1))
    ok = (found["hidden"] and found["tray_shown"] and found["engine_answers_after_hide"] and found["batch_running_after_hide"]
          and found["engine_answers_5_s_later"] and found["reopened_visible"] and found["hidden_again"]
          and done.returncode == 0 and "FOUND" not in done.stdout)
    proof("finish-in-background", dict(found, exit_code=done.returncode, seconds=took),
          "# Finish in the background\n\n"
          f"Result: {'PASS' if ok else 'FAIL'}\n\nThe engine runs in the host's Windows Job and ends with it, so v1's 'Finish in the "
          "background' (the window closed, the host quit) ended the batch. Now:\n\n"
          f"- after Finish in the background the window is hidden: {found['hidden']}; the tray (a stand-in offscreen) shows: "
          f"{found['tray_shown']}, '{found['tray_text']}'\n- the engine answers and the batch runs after the hide: {found['engine_answers_after_hide']}, "
          f"{found['batch_running_after_hide']}; 5 s later: {found['engine_answers_5_s_later']}\n- Open brings the window back: {found['reopened_visible']}\n"
          f"- hidden again, the app closed by itself when the batch ended: exit code {done.returncode} after {took} s, no FOUND line: {'FOUND' not in done.stdout}\n"
          "The real tray icon on a Windows desktop is a person's check (P).\n")
    assert ok, found


def test_g15_reduced_motion_is_taken_and_logged(tmp_path):
    """G15's reduce-motion part, with its output (P7): with Windows' Animation effects off (injected,
    W9), the window takes its reduced path and every animated timing is zero or a cross-fade."""
    found = drive("motion_proof", tmp_path)
    t = found.get("timings", {})
    ok = found["reduce_motion"] is True and t.get("dialogRise", 1) == 0 and t.get("dialogIn", 999) <= 150
    proof("G15-reduce-motion", found, "# G15 Motion, the reduce-motion part (real window, demo engine)\n\n"
          f"Result: {'PASS' if ok else 'FAIL'}\n\nWith Windows' Animation effects off (injected; Windows is never changed), the\n"
          f"window reports reduceMotionNow = {found['reduce_motion']}, and its timings read {json.dumps(t)}: no dialog rises, the\n"
          "dialog and tooltip fades are short cross-fades. A person toggles Windows' setting to check it on a desktop (P).\n")
    assert ok, found


def motion_of(f):
    return (f.get("part") or {}).get("motion") or {}


def strip_counts(strips):
    """
    IM4-9: v4 logged the dialog's outer item, opacity 1 and y 0 in every frame, and claimed a rise caught part way)."""
    dialog = [f for f in strips["dialog"] if 0 < motion_of(f).get("opacity", 1) < 1 and motion_of(f).get("rise", 0) > 0]
    dialog_out = [f for f in strips["dialog-out"] if 0 < motion_of(f).get("opacity", 0) < 1]
    toast = [f for f in strips["toast"] if f["part"] and 0 < f["part"]["opacity"] < 1]
    menu = [f for f in strips["menu"] if 0 < motion_of(f).get("opacity", 1) < 1]
    swap = [f for f in strips["settings"] if 0 < motion_of(f).get("opacity", 1) < 1 and motion_of(f).get("travel", 0) > 0]
    ghost = [f for f in strips["settings"] if 0.01 < motion_of(f).get("ghost", 0) < 1]
    return {"dialog": len(dialog), "dialog-out": len(dialog_out), "toast": len(toast), "menu": len(menu), "settings": len(swap), "old view": len(ghost)}


def test_g15_motion_frames_show_what_moves(tmp_path):
    """G15's frames (P2-3): with Windows' Animation effects on, a dialog opening and closing, a
    toast, a menu and a panel swap to a mode's settings on the real window, grabbed every few frames; each frame is kept
    with its time and the moving part's own animated values, and a strip of them is written beside the proof. The
    dialog fades in with its 8 px rise and fades out; the toast and the menu fade in; the swap cross-fades, the new view
    moving 12 px from the right while the old one fades out. Each settles at rest."""
    found = drive("motion_strip", tmp_path)
    strips = found["strips"]
    t = found["timings"]
    n = strip_counts(strips)
    last = {k: motion_of(v[-1]) for k, v in strips.items()}
    ok = (found["reduce_motion"] is False and all(v >= 2 for k, v in n.items() if k != "old view") and n["old view"] >= 1
          and last["dialog"].get("opacity") == 1 and last["dialog"].get("rise") == 0 and last["dialog-out"].get("opacity") == 0
          and strips["toast"][-1]["part"]["opacity"] == 1 and last["menu"].get("opacity") == 1
          and last["settings"].get("opacity") == 1 and last["settings"].get("travel") == 0 and last["settings"].get("ghost", 1) < 0.01)
    out = os.environ.get("V6_GATES_OUT")
    if out:
        from PIL import Image
        d = Path(out) / "G15-motion-strip"
        d.mkdir(parents=True, exist_ok=True)
        for label, frames in strips.items():
            tiles = []
            for f in frames:
                with Image.open(f["file"]) as im:
                    im = im.convert("RGB")
                    im.thumbnail((480, 300))
                    tiles.append(im.copy())
            sheet = Image.new("RGB", (sum(x.width for x in tiles) + 8 * (len(tiles) - 1), max(x.height for x in tiles)), (255, 0, 255))
            x = 0
            for tile in tiles:
                sheet.paste(tile, (x, 0))
                x += tile.width + 8
            sheet.save(d / f"strip-{label}.png")
    proof("G15-motion-strip", found, "# G15 Motion, frames (real window, demo engine, Animation effects on)\n\n"
          f"Result: {'PASS' if ok else 'FAIL'}\n\nThe window's timings, slowed ten times for this recording only (Ae.motionSlow;\n"
          f"a grab takes about 85 ms, the motion 80 to 180 ms): {json.dumps(t)}. Each strip is the window grabbed about every\n"
          "150 ms after the act, left to right (strip-dialog.png, strip-dialog-out.png, strip-toast.png, strip-menu.png,\n"
          "strip-settings.png), the last frame after it settled. Each frame logs the moving part's own values: the dialog's\n"
          "fade and rise (ScreenDialog.motion), the menu layer's fade (MenuLayer.motion), the panel's new view's fade and\n"
          "move and the old view's fade (Panel.motion), the toast's opacity. Frames caught part way:\n"
          f"{json.dumps(n)}\n\n"
          + "\n".join(f"- {label}: " + ", ".join(f"{f['ms']} ms {json.dumps(f['part'])}" for f in frames) for label, frames in strips.items())
          + "\n\nNo slide and no glow beyond these: the dialog's 8 px rise, the swap's 12 px move and the fades. G15's\n"
          "reduce-motion part is G15-reduce-motion.\n")
    assert ok, (n, last)


def test_g17_proxy_timings_are_logged_and_labelled(tmp_path):
    found = drive("gate_g17", tmp_path)
    t = found["timings"]
    proof("G17", found, "# G17 Performance: the in-run PROXY (labelled)\n\n"
          "Offscreen, software rendering, CPU only, while other work ran. These flag regressions; they are\n"
          "never reported as the targets being met. The targets are measured by the build script on a two-card PC and\n"
          "the laptop (B).\n\n" + "\n".join(f"- {k}: {v}" for k, v in t.items()) + "\n")
    assert t["first_frame_s"] is not None and t["ctrl_enter_to_dialog_frame_ms"] > 0


def test_halo_reduction_is_one_rule_from_the_switch_to_the_request(tmp_path):
    """Halo Reduction (beta) operated as a person does it, on the real window and
    the demo service, with the request each image would send read after every step: on and off by the switch, Undo and
    Redo, saved in a preset and applied from it, the service's listing taken away and given back, a batch started on
    each, and the window started again on the same state folder. Version 6 merged two toggles into one Undo that
    changed nothing, dropped the setting from a saved and an applied preset, and said 'On' in the Upscale dialog and the
    band's tooltip for images whose request could not carry it."""
    # gives and takes the listing in the window, and the service refuses the setting by name
    found = drive("halo_switch", tmp_path, CU_FAKE_HALO="0")
    again = drive("halo_restart", tmp_path, CU_FAKE_HALO="0")
    uw, rw = found["unlisted_words"], again["restored_words"]

    def no_on(w):
        return not re.search(r"\bOn\b", w["dialogLine"]) and "Halo Reduction" not in w["costTip"]

    checks = {
        "today's service (unlisted): no request carries it": not any(found["unlisted_at_start"]["requests"]),
        "listed: the window takes it": found["advertised"],
        "the switch on: every request carries it": len(found["after_on"]) == 3 and all(found["after_on"]),
        "off again at once: none does": not any(found["after_off"]),
        "one Undo: back on (two toggles are two steps)": all(found["after_undo"]),
        "Redo: off": not any(found["after_redo"]),
        "Save as preset keeps it": bool(found["preset_saved"]) and found["preset_saved"][0].get("haloReduction") is True,
        "the preset applied: on again": not any(found["before_apply"]) and all(found["after_apply"]),
        "unlisted: no request carries it (all three stored on)": all(found["stored_before_unlisting"]) and not any(found["unlisted_requests"]),
        "unlisted: neither the dialog nor the band's tooltip says it is on": no_on(uw),
        "unlisted: the job store holds no halo_reduction": len(found["store_unlisted"]) >= 1 and all("halo_reduction" not in s for s in found["store_unlisted"]),
        "listed again: every request carries it": all(found["listed_requests"]),
        "listed: the request reached the service (which refuses it by name today)": "halo_reduction" in found["listed_toast"] and found["listed_new_jobs"] == 0,
        "restart: each image's setting kept": len(again["restored_stored"]) == 3 and all(again["restored_stored"]),
        "restart: the two not started are ready, so the dialog reads them": again["restored_ready"] >= 2,
        "restart, unlisted: no request carries it": not any(again["restored_requests"]),
        "restart, unlisted: nothing says it is on": no_on(rw),
        "restart, listed: every request carries it": all(again["restored_listed_requests"]),
    }
    ok = all(checks.values())
    proof("G-halo-switch", {"checks": checks, "first_run": found, "restart": again},
          "# Halo Reduction (beta), operated (real window, demo engine)\n\n"
          f"Result: {'PASS' if ok else 'FAIL'}\n\n" + "\n".join(f"- {k}: {'yes' if v else 'NO'}" for k, v in checks.items())
          + f"\n\nUnlisted, the Upscale dialog's line: {uw['dialogLine']!r}; the band's tooltip: {uw['costTip']!r}.\n"
          f"Listed, the service's answer to the window's request: {found['listed_toast']!r}.\n")
    assert ok, checks
