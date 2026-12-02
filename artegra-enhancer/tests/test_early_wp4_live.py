"""WP4's live walks: results, delivery, versions and the viewer, on the real window and the demo

Each test runs one scenario of tests/qa/early_wp4_drive.py in its own process, as tests/test_host_states.py's drive()
does. Nothing uses a graphics card. V6_EARLY_SHOTS=<dir> saves each walk's pictures and reports; V6_EARLY_SCALE sets the
process scale (QT_SCALE_FACTOR).
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "tests" / "qa" / "early_wp4_drive.py"

pytest.importorskip("PySide6")
pytest.importorskip("PIL")


def drive(scenario, tmp_path, **env_extra):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic",
               CU_FAKE_STAGE_SECONDS="1.5", CU_FAKE_GPUS="1", CU_LIVE_PREVIEW="off")
    for name in [k for k in env if k.startswith(("CU_FAST", "CU_SPLIT", "CU_FAKE_FAULT", "V6_EARLY_FIXTURE"))]:
        env.pop(name)
    if os.environ.get("V6_EARLY_SCALE"):
        env["QT_SCALE_FACTOR"] = os.environ["V6_EARLY_SCALE"]
    if os.name == "nt":
        env["QT_QPA_FONTDIR"] = str(Path(os.environ["SystemRoot"]) / "Fonts")
    env.update(env_extra)
    result = subprocess.run([sys.executable, "-B", str(DRIVER), scenario, str(tmp_path / "state")], cwd=ROOT, env=env,
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    out = result.stdout + result.stderr
    match = re.search(r"^FOUND (.*)$", result.stdout, re.M)
    assert match and result.returncode == 0, out[-4000:]
    return json.loads(match.group(1))


def test_the_names_written_are_the_names_the_dialog_promised(tmp_path):
    """G11 on the fake engine: every result is written under the name and in the folder the Upscale dialog said, a stem
    ending in a space included; then three files of the same names as JPEG, made as JPEG into the same folder: the PNG
    results' settings files take those names, so each takes the next free number, as the dialog said."""
    found = drive("names_written", tmp_path)
    assert found["queued"] == 3
    assert found["first_failed"] == [], found
    assert found["first_jobs_go_where_promised"] is True, found["first_jobs"]
    assert found["first_written_equal_promised"] is True, found["first_rows"]
    assert any(r["promised"].endswith("Kitchen view_cu2x.png") for r in found["first_rows"]), found["first_rows"]
    assert found["again_queued"] == 3 and found["again_format"] == "jpeg"
    assert all(re.search(r"_cu2x_2\.jpg$", p["name"]) for p in found["again_promised"]), found["again_promised"]
    assert found["again_jobs_go_where_promised"] is True, found["again_jobs"]
    assert found["again_written_equal_promised"] is True, found["again_rows"]


def test_drafts_and_beside_each_folder_land_where_the_dialog_said(tmp_path):
    """Images from two folders, one file name in both, two in Bolt with Drafts on: the dialog opens on Enhanced in
    each image's folder, and every result is written there, the drafts in Enhanced\\Drafts."""
    found = drive("drafts_beside", tmp_path)
    assert found["bolt_available"] is True, found
    assert found["bolt_set"] == ["fast", "fast"], found
    assert found["drafts_on"] is True and found["save_beside"] is True, found
    assert found["drafts_said_in_drafts"] is True, found["promised"]
    assert len({r["promised"].lower() for r in found["beside_rows"]}) == 4, found["beside_rows"]
    assert found["beside_jobs_go_where_promised"] is True, found["beside_jobs"]
    assert found["beside_written_equal_promised"] is True, found["beside_rows"]


def test_compare_shows_two_real_versions_and_save_copies_takes_the_chosen(tmp_path):
    found = drive("compare_versions", tmp_path)
    assert [v["look"] for v in found["versions"]] == ["Default", "Light"], found["versions"]
    assert found["view_mode"] == "compare"
    assert found["pane_count"] == 3, found["panes"]                    # Before and the two versions
    assert all(p["loaded"] and not p["failed"] for p in found["panes"]), found["panes"]
    assert sum("/proxy?kind=result" in s for s in found["pane_sources"]) == 2, found["pane_sources"]
    assert found["chosen_is_first"] is True, found
    assert any(c.endswith("Default, chosen") for c in found["chips_after"]), found["chips_after"]
    assert found["copies_take_the_chosen"] is True, found


@pytest.fixture(scope="module")
def region(tmp_path_factory):
    """One region_full walk for both of its tests."""
    return drive("region_full", tmp_path_factory.mktemp("region"))


def test_a_full_detail_region_at_100_percent_comes_from_the_service(region):
    found = region
    assert found["result_width"] == 3200 and found["zoom"] == 1
    r = found["result_100"]
    assert r["drawn"] >= 1 and not r["failed_chip"], r
    assert all("/region?kind=result&job=" in s for s in r["sources"]) and all(r["token"]), r
    b = found["before_100"]
    assert b["drawn"] >= 1 and all("/region?kind=source" in s for s in b["sources"]) and all(b["token"]), b


# that holds fewer pixels than the box, else regions of at most 4096 px a side (PictureView.boxesFor)
def test_full_detail_at_25_percent_on_a_large_result_does_not_say_it_failed(region):
    low = region["low_zoom"]
    if "skipped" in low:
        pytest.skip("this computer's planner refuses 4x of the walk's image: " + low["skipped"])
    assert low["width"] == 9600 and low["zoom"] == 0.25, low
    # at a larger process scale the 25 % view draws fewer pixels than its display copy holds, so no region is asked
    # and there is nothing to refuse (at 125 %: 9,600 x 0.25 / 1.25 = 1,920 px, under the 2,048 px copy)
    if not low["wanted"] or low["asked_side"] <= 4096:
        pytest.skip(f"no region wider than the service's limit is asked here (wanted {low['wanted']}, side {low['asked_side']})")
    assert not low["failed_chip"], low


def test_the_protect_tint_is_the_engines_mask(tmp_path):
    found = drive("mask_tint", tmp_path)
    assert found["protect_tint_on"] is True
    assert re.search(r"/api/media/[^/]+/mask/[0-9a-f]+", found["mask_url"]), found["mask_url"]
    assert found["mask_url_has_token"] is True
    assert found["tint_painted"] and all(found["tint_painted"]), found


def test_a_failed_region_says_so_with_try_again_and_draws_once_it_can(tmp_path):
    found = drive("region_failed", tmp_path)
    assert found["viewer_copy_found"] is True
    assert found["failed_chip"] is True, found
    assert any("Full detail did not load" in (c or "") for c in found["chips"]), found["chips"]
    assert found["failed_after_retry_while_damaged"] is True
    assert found["failed_after_repair"] is False and found["drawn_after_repair"] >= 1, found
