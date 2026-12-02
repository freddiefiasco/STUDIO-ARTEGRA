"""The 6.0 known issues say what the test runs and the code show, plainly (v6final:check C-1, C-2, C-3).

- 32 GB PCs: in the run held to a 32 GB PC's memory limit, none of the three images finished (two Turbo, one Redux), so the
  notes say that, not that a Redux image "once stopped" or that a Turbo image "near the limit" can stop there. The app
  still offers Turbo there up to about 1855 x 1159 with its small-PC note: tied to the service's own admission rule.
- Turbo's quality: the notes name the marks Turbo failed (stronger dark edge halos than Redux and Bolt on some images,
  stronger tile seams than Redux on one), not only small texture and colour differences.
- Halo Reduction (beta) near the memory limit: the service plans Redux or Bolt 2x of 1920 x 1080 at a 32 GB PC's limit
  without the clamp, with its note, while the window's one rule (logic.js haloRuns) still says On for the image before it
  runs; the notes say so. Once the window learns the plan's withheld fact, this test fails and the sentence goes.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.test_v6_turbo_qa_fix import logic, qapp  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
X = "×"
SECTION = "## Turbo, Halo Reduction (beta) and Bolt (6.0)"
CAP_32 = 29.2          # the 32 GB PC's memory limit the notes and the test runs name


def section():
    text = (ROOT / "KNOWN-ISSUES.md").read_text(encoding="utf-8")
    i = text.index(SECTION)
    j = text.find("\n## ", i + len(SECTION))
    return text[i + len(SECTION):j if j >= 0 else len(text)]


def bullets():
    return [b.strip() for b in re.split(r"\n- ", section()) if b.strip()]


def bullet(*words):
    hits = [b for b in bullets() if all(w in b for w in words)]
    assert len(hits) == 1, (words, hits)
    return hits[0]


def sentences(text):
    return [s for s in re.split(r"(?<=[.:;])\s+", text) if s]


def test_the_32_gb_result_is_said_plainly_none_of_the_three_images_finished():
    b = bullet("On a PC with 32 GB of memory")
    for words in ("none of the three images finished", "two Turbo 2" + X, "a Redux 2" + X, f"1200 {X} 800",
                  f"1855 {X} 1159", f"({CAP_32} GB)", "graphics memory capped to 12 GB"):
        assert words in b, words
    assert "once" not in b.split()
    whole = section()
    assert "once stopped" not in whole
    # "near the limit can stop" is the 48 GB wording only: no sentence that says it names 32 GB PCs
    for s in sentences(whole):
        if "near the limit" in s:
            assert "48 GB" in s and "32 GB" not in s, s
    # the 5.0.2 line on what a 32 GB PC makes points to the 6.0 run, so the two do not read as a contradiction
    head = (ROOT / "KNOWN-ISSUES.md").read_text(encoding="utf-8").split(SECTION)[0]
    line = next(ln for ln in head.splitlines() if "A 32 GB PC makes small upscales only" in ln)
    assert "even small images stopped" in line and "Turbo, Halo Reduction (beta) and Bolt below" in line


def test_turbo_is_still_offered_on_a_32_gb_pc_up_to_the_size_the_notes_name_with_its_note():
    from engine import planner
    from service import engine_options as E
    info = E.turbo_info(True)
    turbo = {"mode": "turbo", "scale": 2, "preset": "Default"}

    def refusal(w, h):
        return E.turbo_refusal(turbo, info, planner.plan(w, h, 2, ram_cap_gb=CAP_32), CAP_32)

    assert info["available"] is True
    assert refusal(1200, 800) is None and refusal(1855, 1159) is None          # the two Turbo images of the 32 GB run
    assert refusal(1856, 1160) is not None                                     # the 16:10 edge the notes name
    note = E.small_pc_note(True, CAP_32)
    assert note and "may run short of memory" in note
    b = bullet("On a PC with 32 GB of memory")
    assert f"offers Turbo on a 32 GB PC for images up to about 1855 {X} 1159" in b
    assert "may run short of memory" in b


def test_turbos_failed_quality_marks_are_named_with_what_to_do():
    b = bullet("On some test images Turbo")
    for words in ("slightly stronger dark halos at edges than Redux and Bolt", "stronger tile seams than Redux",
                  "at 100 %", "use Redux for finals"):
        assert words in b, words
    # the 16 GB card's result failed the same halo mark, so its line says so, not only that it can differ
    assert "the same slightly stronger dark halos" in bullet("capped to 16 GB")
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    turbo = next(ln for ln in log.splitlines() if ln.startswith("- **Turbo**"))
    assert "slightly stronger dark halos at edges on some images" in turbo and "KNOWN-ISSUES.md" in turbo
    # "slightly" is the halos' word only: the seams were far above Redux's on that image, so no line calls them slight
    assert "stronger tile seams on one test image" in turbo and turbo.count("slightly") == 1
    assert "slightly stronger tile seams" not in log and "slightly stronger tile seams" not in section()


def test_the_halo_line_says_the_window_shows_on_for_an_image_the_service_runs_without_it(logic):
    from engine import planner
    from service import runner
    b = bullet("Halo Reduction (beta) is an optional switch")
    assert f"Redux or Bolt 2{X} of a 1920 {X} 1080 image on a 32 GB PC" in b
    assert "the switch and the Upscale dialog still show it on" in b
    assert "After it has run, its Made with record says Not applied." in b and "only once" not in b
    for mode in ("standard", "fast"):
        plan = planner.plan(1920, 1080, 2, ram_cap_gb=CAP_32, halo_reduction=True, mode=mode)
        assert plan.ok and plan.halo_withheld_gb is not None and plan.halo_fix is None, mode       # runs without it
        notes = runner.halo_notes(plan, {"halo_reduction": True})
        assert notes and notes[0].startswith("Halo Reduction (beta) was not applied to this image"), mode
        settings = logic("defaultSettings", {"mode": mode, "haloReduction": True})
        assert logic("haloRuns", settings, True) is True, mode          # the switch and the Upscale dialog: On
        # after the run, Made with reads the plan it ran with: Not applied
        row = logic("haloRecordRow", {"halo_reduction": True}, plan.to_dict(), notes)
        assert row["value"] == "Not applied", mode
    # a smaller image keeps the clamp: the line is about the memory limit only
    small = planner.plan(1200, 800, 2, ram_cap_gb=CAP_32, halo_reduction=True, mode="standard")
    assert small.halo_withheld_gb is None and small.halo_fix is not None
