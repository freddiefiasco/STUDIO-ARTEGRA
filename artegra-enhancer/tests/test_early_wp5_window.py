"""WP5 of the v6 early interface lane: the window's words take every limit, time and fact from
the service, and leave a figure out when the service does not send it.

- A literal scan of the five files WP5 owns (ui/qml/Main.qml, screens/Workspace.qml, MenuLayer.qml, ImportPage.qml,
  ScreenDialog.qml): no limit, time or fact figure in a person's words unless it is built from a service field. Each
  literal the scan allows carries its reason.
- Main's word functions in the real window (host.app --demo --state-fixture, offscreen: the host plays the recordings
  one RTX 5090, a 32 GB PC with a 16 GB card, a 64 GB PC with a 12 GB card), each with the contract's fields present
  and absent: the engine start line (/health engine.start; the last answer's figure before the service answers, else
  none), the cost band's small-card sentence (engine.memory.profiles[i].changes_output and message, scales[s].warnings,
  in the band's tooltip), the 32 GB PC whose every image the planner refuses, the guides (L.modeRules, health.limits and
  health.output), the import page's result cap (health.limits.max_output_mp) and Reconnecting.
The fixtures come from tools/early_wp5_screens.py, built with the real planner (service/media.py scales_for).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIVE = ["ui/qml/Main.qml", "ui/qml/screens/Workspace.qml", "ui/qml/screens/MenuLayer.qml", "ui/qml/screens/ImportPage.qml",
        "ui/qml/screens/ScreenDialog.qml"]


# ------------------------------------------------------------------ the literal scan
def literals(src: str):
    """(line, text) of every string literal in QML/JS source, comments left out."""
    out, i, n, line = [], 0, len(src), 1
    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
            i += 1
        elif src.startswith("//", i):
            while i < n and src[i] != "\n":
                i += 1
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            line += src.count("\n", i, j)
            i = j
        elif c in "\"'`":
            j, buf = i + 1, []
            while j < n and src[j] != c:
                if src[j] == "\\" and j + 1 < n:
                    buf.append(src[j:j + 2])
                    j += 2
                    continue
                buf.append(src[j])
                j += 1
            out.append((line, "".join(buf)))
            line += src.count("\n", i, j)
            i = j + 1
        else:
            i += 1
    return out


# a figure with a unit a person reads as a limit, a time or a fact: scales, megapixels, gigabytes, minutes, hours,
# seconds, ppi, bit depth, and the colour space by name
FIGURE = re.compile(r"\d+(?:[.,]\d+)?\s*(?:×|\\u00d7|MP\b|GB\b|MB\b|min\b|h\b|s\b|ppi\b|px\b|-bit\b)|\bsRGB\b|\bAdobe RGB\b|\bDisplay P3\b", re.I)
# the literals the scan allows, each with its reason
ALLOWED = {
    "Zoom to 100 %": "a zoom level of the picture, not an engine figure",
    "Zoom in, out, Fit, 100 % (picture)": "the picture's keys, a zoom level",
    "Try again at 2× (smaller result)": "the recovery Session.retry(id, \"two\") runs: the planner's smallest scale, the act's own words",
    "This image is already at 2×.": "the same recovery's reason, beside it",
    "Use 2×": "the too-large row's act, s.setScale(2): the planner's smallest scale",
    "-bit copy holds ": "the copy's format, Save copies' own PNG 16-bit and TIFF 16-bit (the host's formats), joined to the service's figures",
    # Main.outputWords: the display names of /health output.colour's values (the name alone; the sentence is built)
    "sRGB": "the display name of output.colour \"srgb\"",
    "Display P3": "the display name of output.colour \"display-p3\"",
    "Adobe RGB": "the display name of output.colour \"adobe-rgb\"",
}


def test_no_limit_time_or_fact_figure_is_written_into_the_windows_words():
    found = []
    for rel in FIVE:
        src = (ROOT / rel).read_text(encoding="utf-8")
        for line, text in literals(src):
            if FIGURE.search(text) and text not in ALLOWED:
                found.append(f"{rel}:{line}: {text!r}")
    assert found == [], found


def test_the_old_constants_are_gone_from_the_five_files():
    """Version 7's figures, each now from the service: the guides' limits, the colour and bit
    depth, and the first start's three minutes."""
    text = "\n".join(t for rel in FIVE for _l, t in literals((ROOT / rel).read_text(encoding="utf-8")))
    for old in ("about 3 min", "2× to 8×", "about 9 MP", "up to 8×", "saved in sRGB", "are 8-bit", "2× only"):
        assert old not in text, old


def test_the_scan_finds_a_figure_written_in():
    """Not vacuous: the scan flags each kind of figure it is for."""
    for bad in ('"The first start takes about 3 min."', '"Bolt: up to 9 MP"', "'Results up to 150 MP.'", '"Saved in sRGB."',
                '"8-bit"', '"4× may fail"', '"12 GB free"'):
        assert [t for _l, t in literals(bad) if FIGURE.search(t) and t not in ALLOWED], bad
    assert literals('x // "about 3 min"\n/* "2×" */ y') == []


# ------------------------------------------------------------------ Main's words in the real window, on fixtures
PROBE = r'''
import json, os, sys, time
from pathlib import Path
ROOT = Path(sys.argv[1]); CASES = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")); STATE = Path(sys.argv[3])
FIRST = sys.argv[4]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtQml, QtWidgets
from PySide6.QtCore import QTimer
from PySide6.QtQml import QQmlExpression
from host import app as host
engines, results = [], {}

class CapturedEngine(QtQml.QQmlApplicationEngine):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        engines.append(self)

def js(code):
    w = engines[0].rootObjects()[0]
    expr = QQmlExpression(QtQml.QQmlEngine.contextForObject(w), w, code)
    v = expr.evaluate()
    if isinstance(v, tuple):
        v = None if v[1] else v[0]
    if hasattr(v, "toVariant"):
        v = v.toVariant()
    if expr.hasError():
        raise RuntimeError(code[:90] + ": " + expr.error().toString())
    return v

def steps():
    yield 0.8
    for case in CASES:
        if case.get("fixture") is not None:
            # each recording starts from an empty window: Session.loadFixture merges into what is there (it is made
            # for one load per launch), so a running batch of one case would carry into the next
            js("session.images = []; session.batchIds = []; session.batchStarted = 0; session.lastSummary = null; "
               "session.lostEngine = false; session.restartAttempt = 0; session.restoredCount = 0")
            yield 0.1
            js("service.fixture =JSON.parse(" + json.dumps(json.dumps(case["fixture"])) + "); session.loadFixture(service.fixture)")
            t0 = time.monotonic()
            while time.monotonic() - t0 < 4 and not js("session.readyChecked.length === 0 || (session.estimate !== null && session.estimate.known)"):
                yield 0.1
        for s in case.get("setup", []):
            js(s)
        yield 0.15
        got = {}
        for k, e in case["evals"].items():
            try:
                got[k] = json.loads(js("JSON.stringify(" + e + ")"))
            except Exception as exc:
                got[k] = {"__probe_error": str(exc)}
        results[case["name"]] = got

class App(QtWidgets.QApplication):
    def exec(self):
        gen = steps()
        def tick():
            try:
                QTimer.singleShot(int(next(gen) * 1000), tick)
            except StopIteration:
                print("CASES " + json.dumps(results), flush=True)
                js("window.closingAccepted = true")
                QtWidgets.QApplication.instance().exit(0)
            except Exception as exc:
                import traceback; traceback.print_exc()
                print("CASES " + json.dumps(results), flush=True)
                QtWidgets.QApplication.instance().exit(3)
        QTimer.singleShot(300, tick)
        return super().exec()

QtQml.QQmlApplicationEngine = CapturedEngine
QtWidgets.QApplication = App
raise SystemExit(host.main(["--demo", "--state", str(STATE), "--state-fixture", FIRST,
                            "--update-fixture", str(ROOT / "tests" / "fixtures" / "github-releases" / "with-beta-2.json")]))
'''

EVALS = {
    "cost": "window.costState()",
    "status": "window.statusState().words || ''",
    "statusShort": "window.statusState().shortWords || ''",
    "importLine": "window.importEngineLine()",
    "commitReason": "window.commitReason()",
    "notes": "window.smallCardNotes(session.running ? session.activeImages : session.readyChecked)",
    "tight": "window.tightMemory() !== null",
}


def _screens():
    sys.path.insert(0, str(ROOT / "tools"))
    import early_wp5_screens as W
    return W


def _cases():
    W = _screens()
    V = W.V
    cases = []

    def add(name, fixture=None, setup=(), evals=None):
        cases.append({"name": name, "fixture": fixture, "setup": list(setup), "evals": evals or EVALS})

    def strip_warnings(f):
        for rec in f["inputs"]["items"]:
            for sc in rec["scales"].values():
                sc.pop("warnings", None)
                sc.pop("ram_limited", None)
        return f

    # --- the engine start line (WP5 item 1), on the four machines
    fresh = {"line": "window.importEngineLine()"}
    add("before-any-answer", setup=["session.healthSeen = false"], evals=fresh)       # the probe's state folder is new
    for m in ("128gb", "64gb", "32gb", "12gbcard"):
        f = W.machine_fixture(m, starting=True, first_start=True)
        f["scene"] = {"startingSeconds": 42, "viewed": V.mid(0)}
        add(f"start-first-{m}", f, setup=["session.healthSeen = true"])
    f = W.machine_fixture("64gb", starting=True, first_start=True)
    f["health"]["engine"]["start"]["first_start_s"] = 240
    f["scene"] = {"startingSeconds": 42}
    add("start-first-240s", f)
    f = W.machine_fixture("64gb", starting=True, first_start=False)
    f["scene"] = {"startingSeconds": 42}
    add("start-not-first", f)
    f = W.machine_fixture("64gb", starting=True, first_start=True)
    f["health"]["engine"].pop("start")
    f["scene"] = {"startingSeconds": 42, "firstStart": True}
    add("start-absent", f)
    add("remembered", setup=["window.rememberEngineStart({ engine: { start: { first_start: false, first_start_s: 300, measured: false } } })",
                             "session.healthSeen = false"], evals={"line": "window.importEngineLine()", "kept": "prefs.value('engineStart', null)"})
    add("answered-again", setup=["session.healthSeen = true"], evals={"line": "window.importEngineLine()"})
    # --- the cost band (WP5 item 2)
    for m in ("128gb", "64gb", "12gbcard"):
        add(f"band-{m}", W.machine_fixture(m))
    f = strip_warnings(W.machine_fixture("12gbcard"))
    add("band-12gbcard-no-plan-warnings", f)
    f = W.machine_fixture("12gbcard")
    for p in f["health"]["engine"]["memory"]["profiles"]:
        p.pop("message", None)
    add("band-12gbcard-no-profile-message", f)
    f = strip_warnings(W.machine_fixture("12gbcard"))
    for p in f["health"]["engine"]["memory"]["profiles"]:
        p.pop("message", None)
    add("band-12gbcard-nothing-sent", f)
    f = W.machine_fixture("12gbcard", starting=True)
    f["scene"] = {"startingSeconds": 42}
    add("band-12gbcard-starting", f)
    f = W.machine_fixture("12gbcard")
    items = [V.item(i, n, w, h, "running" if i == 0 else "queued", progress=0.4 if i == 0 else 0, cards=[0] if i == 0 else None,
                    eta=900 if i == 0 else None, started="2026-11-20T22:31:00") for i, (n, w, h) in enumerate(V.IMAGES[:3])]
    f["jobs"]["jobs"] = [V.job("j0000000009a", "2026-11-20T22:30:00", items)]
    f["health"]["engine"]["workers"][0].update(state="working", job_id="j0000000009a", item_id="i001", media_id=V.mid(0))
    f["scene"] = {"viewed": V.mid(0), "batch": {"ids": [V.mid(i) for i in range(3)], "started": "2026-11-20T22:30:00"}}
    add("band-12gbcard-running", f)
    ft = V.base(vram=(30.8, 6.2))
    add("band-128gb-tight", ft)
    ft2 = V.base(vram=(30.8, 6.2))
    ft2["health"]["engine"]["memory"]["profiles"][1].update(name="balanced", changes_output=True, message=W.card_message(1, 12))
    for rec in ft2["inputs"]["items"]:                               # its plans say so, as the service's would
        for sc in rec["scales"].values():
            if sc["ok"]:
                sc["warnings"] = sc["warnings"] + [{"code": "small_card", "gpus": [1], "measured": False, "message": W.card_message(1, 12)}]
    add("band-128gb-second-card-small", ft2)
    # --- the band's Redux count on the 64 GB PC (WP2's finding): Bolt refuses some images for memory, not
    keep = ("session.checkAll(true); session.images = session.images.map(function (im) { var o = Object.assign({}, im);"
            " var fr = im.scales['2'] && im.scales['2'].finish ? im.scales['2'].finish.fast_refusal : null;"
            " if (fr && (fr.reason === 'size' || fr.reason === 'memory') && __WHICH__) o.limit = 'x';"
            " else if (!fr) o.settings = Object.assign({}, im.settings, { mode: 'fast' }); return o })")
    # re-based (tests/integrate_premises.py): Bolt's memory refusal is the 32 GB PC's (2x of 2048 x 1280 and 1920 x 1080;
    # 1200 x 750 runs in Bolt)
    f = W.machine_fixture("32gb", [(V.IMAGES[0][0], 2048, 1280), (V.IMAGES[1][0], 1920, 1080), (V.IMAGES[2][0], 1200, 750),
                                   (V.IMAGES[3][0], 1200, 750)])
    add("band-32gb-bolt-memory", f, setup=[keep.replace("__WHICH__", "true")], evals={"cost": "window.costState()"})
    f = W.machine_fixture("64gb")
    add("band-64gb-bolt-size", f, setup=[keep.replace("__WHICH__", "fr.reason === 'size'")], evals={"cost": "window.costState()"})
    # --- the 32 GB PC: every image refused (1.3 C)
    add("refused-32gb", W.machine_fixture("32gb"))
    f = W.machine_fixture("32gb", starting=True)
    f["scene"] = {"restored": 12, "startingSeconds": 42}
    add("refused-32gb-launch", f)
    f = W.machine_fixture("32gb", V.IMAGES[:1])
    add("refused-32gb-one", f)
    # --- the guides (WP5 item 3) and the import page's cap (item 4)
    G = {"guides": "window.guides()", "cap": "(function () { var t = window.findNamed(window.contentItem, 'importTarget', 0); return t ? t.formatsLine : null })()"}
    add("guides-128gb", W.machine_fixture("128gb", []), evals=G)
    add("guides-injected", evals={"g": "window.guideList({ looks: ['Light', 'Default', 'Strong', 'Heavy', 'Extreme'], maxScale: 6, shown: true }, "
                                       "{ looks: ['Light', 'Default'], maxScale: 2, maxMp: 9.4, shown: true }, "
                                       "{ looks: ['Default', 'Light'], maxScale: 4, shown: true }, "
                                       "{ engine: { standard: { scales: [2, 4, 6] } }, output: { colour: 'srgb', processing_bits: 16 } })"})
    add("guides-absent", evals={"g": "window.guideList({ looks: [], maxScale: 0, shown: true }, { looks: [], maxScale: 0, maxMp: 0, shown: true }, "
                                     "{ shown: false }, {})"})
    f = W.machine_fixture("64gb", [])
    f["health"]["limits"]["max_output_mp"] = 212.4
    add("cap-212", f, evals=G)
    f = W.machine_fixture("64gb", [])
    f["health"].pop("limits")
    f["health"].pop("output")
    add("cap-absent", f, evals=G)
    # --- Reconnecting: the service still held by the host, its answers stopped
    f = W.machine_fixture("64gb")
    add("reconnecting-live", f, setup=["session.lostEngine = true", "session.lostSince = session.nowMs - 9000", "window.engineHeld = true"],
        evals={"status": "window.statusState()"})
    add("reconnecting-past-patience", setup=["session.lostSince = session.nowMs - 61000"], evals={"status": "window.statusState()"})
    add("engine-gone", setup=["window.engineHeld = false"], evals={"status": "window.statusState()"})
    host = "{ engineStarted: true, busy: false, ready: false, crashed: %s, status: %s }"
    missing = json.dumps("Some model files are missing from the models folder: 4x-UltraSharp.pth.")
    add("start-blocked", evals={"blocked": "window.startFailure(%s, false, true)" % (host % ("false", missing)),
                                "blockedDemo": "window.startFailure(%s, false, false)" % (host % ("false", missing)),
                                "crashed": "window.startFailure(%s, false, true)" % (host % ("true", json.dumps("The image engine stopped unexpectedly. Choose Try again to start it."))),
                                "notStarted": "window.startFailure({ engineStarted: false, busy: false, ready: false, crashed: false, status: '' }, false, true)",
                                "underSetup": "window.startFailure(%s, true, true)" % (host % ("false", missing))})
    return cases


@pytest.fixture(scope="module")
def probe(tmp_path_factory):
    pytest.importorskip("PySide6")
    tmp = tmp_path_factory.mktemp("wp5probe")
    cases = _cases()
    (tmp / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    W = _screens()
    first = tmp / "first.json"
    W.fixture_file("X-early-import-nofigure", first)         # an answer with no engine.start, so nothing is kept yet
    script = tmp / "probe.py"
    script.write_text(PROBE, encoding="utf-8")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic", PYTHONIOENCODING="utf-8")
    done = subprocess.run([sys.executable, "-B", str(script), str(ROOT), str(tmp / "cases.json"), str(tmp / "state"), str(first)],
                          cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    line = [x for x in done.stdout.splitlines() if x.startswith("CASES ")]
    assert line and done.returncode == 0, (done.stdout + done.stderr)[-4000:]
    got = json.loads(line[0][6:])
    errors = {n: {k: v for k, v in r.items() if isinstance(v, dict) and "__probe_error" in v} for n, r in got.items()}
    assert not any(errors.values()), errors
    return got


def test_before_any_answer_the_line_names_no_figure(probe):
    assert probe["before-any-answer"]["line"] == "The engine is starting. You can add images now."


@pytest.mark.parametrize("machine", ["128gb", "64gb", "32gb", "12gbcard"])
def test_a_first_start_says_the_services_figure_on_every_machine(probe, machine):
    r = probe[f"start-first-{machine}"]
    assert re.fullmatch(r"Starting the engine… \d+ s\. The first start takes about 3 min\.", r["status"]), r
    assert re.fullmatch(r"Starting the engine… \d+ s of about 3 min", r["statusShort"]), r
    assert r["importLine"] == "The engine is starting. The first start takes about 3 min. You can add images now."


def test_the_figure_is_the_services_not_a_constant(probe):
    r = probe["start-first-240s"]
    assert r["status"].endswith(". The first start takes about 4 min."), r
    assert "about 4 min" in r["importLine"]


def test_a_start_that_is_not_the_first_says_no_first_start(probe):
    r = probe["start-not-first"]
    assert re.fullmatch(r"Starting the engine… \d+ s", r["status"]), r


def test_an_answer_with_no_engine_start_names_no_figure(probe):
    r = probe["start-absent"]
    assert re.fullmatch(r"Starting the engine… \d+ s", r["status"]), r          # first start, but no figure sent
    assert r["importLine"] == "The engine is starting. You can add images now."


def test_the_last_answers_figure_is_kept_for_the_next_launch(probe):
    r = probe["remembered"]
    assert r["kept"] == {"first_start_s": 300, "measured": False}
    assert r["line"] == "The engine is starting. The first start takes about 5 min. You can add images now."
    # once the service answers, its own answer rules (here the recording sends no engine.start)
    assert probe["answered-again"]["line"] == "The engine is starting. You can add images now."


CARD12 = ("GPU 1 has 12 GB of graphics memory, so it works in smaller pieces. Results can differ slightly and take longer. "
          "The time is not measured on such cards yet.")


@pytest.fixture(scope="module")
def host_probe(tmp_path_factory):
    """The 12 GB card's recording handed over by the host (--state-fixture), as captures and dry runs load it: its lists
    reach QML from Python, not from JSON.parse, so they are not JS arrays (Array.isArray says false)."""
    pytest.importorskip("PySide6")
    tmp = tmp_path_factory.mktemp("wp5host")
    W = _screens()
    first = tmp / "first.json"
    W.fixture_file("X-early-band-12gbcard", first)
    cases = [{"name": "band", "fixture": None, "setup": [], "evals": dict(EVALS, scaleSpan="window.scaleSpan({ maxScale: 8 }, session.health, false)",
                                                                          seq="window.seq(session.health.engine.workers).length")}]
    (tmp / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    (tmp / "probe.py").write_text(PROBE, encoding="utf-8")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QSG_RENDER_LOOP="basic", PYTHONIOENCODING="utf-8")
    done = subprocess.run([sys.executable, "-B", str(tmp / "probe.py"), str(ROOT), str(tmp / "cases.json"), str(tmp / "state"), str(first)],
                          cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    line = [x for x in done.stdout.splitlines() if x.startswith("CASES ")]
    assert line and done.returncode == 0, (done.stdout + done.stderr)[-4000:]
    return json.loads(line[0][6:])["band"]


def test_a_recording_from_the_host_reads_as_a_live_answer_does(host_probe):
    r = host_probe
    assert not any(isinstance(v, dict) and "__probe_error" in v for v in r.values()), r
    assert r["seq"] == 1
    assert r["tight"] is False and r["cost"].get("batchState", "") != "tightMemory", r
    assert r["notes"] == [CARD12] and r["cost"]["tip"] == "If the batch starts now. " + CARD12, r
    assert r["scaleSpan"] == "2× to 8×", r


def test_a_12_gb_card_is_not_low_memory_and_the_band_says_the_services_sentence(probe):
    r = probe["band-12gbcard"]
    assert r["tight"] is False and r["cost"].get("batchState", "") != "tightMemory", r
    assert r["cost"]["line1"].startswith("About ") and r["cost"]["line1"].endswith(" for 12 images"), r
    assert r["cost"]["tip"] == "If the batch starts now. " + CARD12, r
    assert r["notes"] == [CARD12]


def test_the_sentence_comes_from_either_service_field_and_never_from_the_window(probe):
    assert probe["band-12gbcard-no-plan-warnings"]["notes"] == [CARD12]          # the profiles alone
    assert probe["band-12gbcard-no-profile-message"]["notes"] == [CARD12]        # the plans' warnings alone
    r = probe["band-12gbcard-nothing-sent"]
    assert r["notes"] == [] and r["cost"]["tip"] == "If the batch starts now.", r


def test_the_sentence_follows_the_band_while_it_starts_and_runs(probe):
    assert probe["band-12gbcard-starting"]["cost"]["tip"] == "A batch started now begins when the engine is ready. " + CARD12
    r = probe["band-12gbcard-running"]
    assert r["cost"]["busy"] is True and r["cost"]["tip"] == CARD12, r


@pytest.mark.parametrize("machine", ["128gb", "64gb"])
def test_large_cards_have_no_card_sentence(probe, machine):
    r = probe[f"band-{machine}"]
    assert r["notes"] == [] and r["tight"] is False and r["cost"]["tip"] == "If the batch starts now.", r


def test_low_free_memory_on_a_large_card_still_warns(probe):
    r = probe["band-128gb-tight"]
    assert r["cost"]["batchState"] == "tightMemory" and r["cost"]["tightLine"] == "2× may fail on GPU 2", r
    r2 = probe["band-128gb-second-card-small"]                      # the same free memory on a card the service runs small
    assert r2["tight"] is False and r2["notes"] == [("GPU 2 has 12 GB of graphics memory, so it works in smaller pieces. "
                                                      "Results can differ slightly and take longer. The time is not measured on such cards yet.")], r2


def test_a_32_gb_pc_says_why_nothing_can_start(probe):
    for name in ("refused-32gb", "refused-32gb-launch"):
        r = probe[name]
        c = r["cost"]
        assert c["line1"] == "No image is ready to upscale" and c["line2"] == "Every image is too large for 2×", r
        assert c["line2Short"] == "Too large for 2×" and c["disabled"] is True
        # the planner's own sentence, with its figures (the 32 GB PC's 29.3 GB cap), in the tooltip and the commit
        assert "29.3 GB" in c["tip"] and c["tip"].startswith("This upscale would need about "), c
        assert r["commitReason"] == "No image is ready to upscale. Every image is too large for 2×. " + c["tip"], r
    assert probe["refused-32gb-one"]["cost"]["line2"] == "The image is too large for 2×"


V7_GUIDES = [
    ["A Look sets how much new detail the engine invents. Every Look keeps the image's layout. The Looks differ in how far surfaces are redrawn.",
     "Light adds the least. Planting keeps its species, so it suits exteriors with planting and images close to final.",
     "Default adds new texture to plain surfaces and holds shapes. It is the usual choice for finals.",
     "Strong, Heavy and Extreme each add more, for soft or low-detail renders. Look closely at people, text and small objects before you deliver.",
     "Fine-tuning's three sliders change a Look's values, and the Look then reads Custom. Protect keeps the checked areas' shape and features at every Look."],
    ["Redux makes finals: every Look, 2× to 8×, the results you deliver.",
     "Bolt makes drafts faster: Light and Default, 2× only, for images up to about 9 MP. Its results go to a Drafts folder.",
     "Each mode's row says its time for the checked images. A draft's record has Upscale again in Redux, which makes the final with the same settings."],
    ["The line under Output gives the result's size in pixels and the largest paper it prints at, with its ppi.",
     "Choose the scale that reaches the paper you need. Redux goes up to 8×; the engine says which sizes each image can take.",
     "For a client, Save copies in the File menu makes JPEG, PNG or TIFF copies at a long edge you choose, with nothing upscaled again. The masters stay as they are.",
     "Results are saved in sRGB. The results are 8-bit, so a 16-bit copy holds 8-bit detail."],
    []]


def test_the_guides_keep_v7s_words_when_the_services_figures_are_v7s(probe):
    g = probe["guides-128gb"]["guides"]
    assert [x["title"] for x in g] == ["Choosing a Look", "Redux and Bolt", "Delivering for print", "Keyboard shortcuts"]
    assert [[p["text"] for p in x["paras"]] for x in g] == V7_GUIDES


def test_the_guides_take_other_figures_from_the_service(probe):
    g = probe["guides-injected"]["g"]
    modes, prt = [p["text"] for p in g[1]["paras"]], [p["text"] for p in g[2]["paras"]]
    assert g[1]["title"] == "Redux, Bolt and Turbo"
    assert modes[0] == "Redux makes finals: every Look, 2× to 6×, the results you deliver."
    assert modes[1] == "Bolt makes drafts faster: Light and Default, 2× only, for images up to about 9 MP. Its results go to a Drafts folder."
    assert modes[2] == "Turbo is for large batches of drafts: 2× to 4× and the Default and Light Looks, with small texture and colour differences."
    assert prt[1] == "Choose the scale that reaches the paper you need. Redux goes up to 6×; the engine says which sizes each image can take."
    assert prt[3] == "Results are saved in sRGB. The results are 16-bit."


def test_the_guides_leave_out_what_the_service_does_not_send(probe):
    g = probe["guides-absent"]["g"]
    modes, prt = [p["text"] for p in g[1]["paras"]], [p["text"] for p in g[2]["paras"]]
    assert g[1]["title"] == "Redux and Bolt"
    assert modes[0] == "Redux makes finals: the results you deliver."
    assert modes[1] == "Bolt makes drafts faster. Its results go to a Drafts folder."
    assert prt[1] == "Choose the scale that reaches the paper you need. The engine says which sizes each image can take."
    assert len(prt) == 3                                         # no colour or bit-depth sentence without /health output
    assert not any(re.search(r"\d", t) for t in modes + prt), modes + prt


def test_the_import_pages_cap_is_the_services(probe):
    # (v6b:integrate-fix: ui_facts.largest_output at cap 122.2, 175.23 MP floored; 213 once a table
    # applies)
    assert probe["guides-128gb"]["cap"] == "PNG, JPEG, TIFF, WebP or BMP. Results up to 175 MP."
    assert probe["cap-212"]["cap"] == "PNG, JPEG, TIFF, WebP or BMP. Results up to 212 MP."
    assert probe["cap-absent"]["cap"] == "PNG, JPEG, TIFF, WebP or BMP."


def test_a_pause_in_the_answers_is_reconnecting_then_restart_after_the_patience(probe):
    st = probe["reconnecting-live"]["status"]
    assert st["middle"] == "engine" and re.fullmatch(r"Reconnecting to the engine… \d+ s", st["words"]), st
    assert not st.get("actions"), st                             # no Restart engine while it reconnects
    late = probe["reconnecting-past-patience"]["status"]
    assert late["middle"] == "failure" and [a["text"] for a in late["actions"]] == ["Restart engine"], late
    gone = probe["engine-gone"]["status"]
    assert gone["middle"] == "failure" and [a["text"] for a in gone["actions"]] == ["Restart engine"], gone


def test_a_start_the_service_refused_says_its_sentence_with_try_again_and_repair(probe):
    r = probe["start-blocked"]
    b = r["blocked"]
    assert b["middle"] == "failure" and b["words"] == "Some model files are missing from the models folder: 4x-UltraSharp.pth.", b
    assert [a["text"] for a in b["actions"]] == ["Try again"] and [m["text"] for m in b["more"]] == ["Repair installation…"], b
    assert r["blockedDemo"]["more"] == []                        # a copy that runs from its folder has no Repair
    assert r["crashed"]["words"] == "The engine stopped." and [a["text"] for a in r["crashed"]["actions"]] == ["Restart engine"]
    assert r["notStarted"] is None and r["underSetup"] is None


def test_the_bands_redux_count_names_bolts_figure_only_for_size_refusals(probe):
    """Merge role (WP2's finding), re-based on the merged planner (tests/integrate_premises.py): on the 32 GB PC Bolt refuses
    small images for memory (under the figure), so the band's tooltip must not call them "over 9.4 MP"; with size
    refusals only (the 64 GB PC) it says Bolt's figure as the mode row and the cell do."""
    mem = probe["band-32gb-bolt-memory"]["cost"]
    assert " in Bolt, " in mem["line1"] and " in Redux" in mem["line1"], mem
    assert "too large for Bolt and run" in mem["tip"] and " over 9" not in mem["tip"], mem
    size = probe["band-64gb-bolt-size"]["cost"]
    assert " in Bolt, " in size["line1"], size
    assert " over 9.4 MP and run" in size["tip"], size
