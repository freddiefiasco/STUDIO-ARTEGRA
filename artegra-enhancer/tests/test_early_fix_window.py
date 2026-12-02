"""

The window runs offscreen as WP5's probe runs it (tests/test_early_wp5_window.py PROBE: host.app --demo --state-fixture;
the host plays the recordings and starts no service and no engine). Each case loads a recording built with the real
planner and the service's own failure sentences (tools/v6_screens.py service_error), then reads Main's functions:

- the status row of a failed image says the service's sentence, and its first action is the first recovery that changes
  something (less memory on a large card, the smaller upscale for the computer's memory, plain Try again when nothing
  else is left), with the rest under More, each disabled one with its reason;
- the row menu holds the same recoveries; a row too large at the smallest scale offers Use 2x disabled, with why;
- a card that failed to start: the status row and the cost band read one fact, the service's (retrying), and name no
  count of tries the service does not send.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

pytest.importorskip("PySide6")

from tests.test_early_wp5_window import PROBE  # noqa: E402

X = "×"


class _KeepV6Screens:
    """Puts back what the WP3 and WP5 builders patch in tools/v6_screens (install(): health, media_record, item, states)."""
    NAMES = ("health", "media_record", "item", "states")

    def __enter__(self):
        import v6_screens as V
        self.V, self.saved = V, {k: getattr(V, k) for k in self.NAMES}
        return V

    def __exit__(self, *exc):
        for k, v in self.saved.items():
            setattr(self.V, k, v)
        return False


def _fixtures():
    import early_wp3_screens as E
    import early_wp5_screens as W
    V = W.V
    mid = V.mid

    def failed(machine, kind, scale=2, cards=(1,)):
        n, w, h = V.IMAGES[4]
        f = E.machine_base(machine, [(4, n, w, h)])
        err = V.service_error(kind, scale=scale, machine=machine, parts=1 if scale == 2 else 2)
        it = V.item(4, n, w, h, "failed", scale=scale, cards=list(cards), error=err, message=err["text"],
                    started="2026-11-27T22:00:00", finished="2026-11-27T22:05:00")
        f["jobs"] = {"jobs": [V.job("j1", "2026-11-27T21:59:00", [it], state="done")]}
        f["scene"] = {"viewed": mid(4), "checked": [mid(4)]}
        return f, err

    out = {}
    out["oom-128gb-4x"] = failed("128gb", "gpu_oom", scale=4)
    out["oom-128gb-4x-two-cards"] = failed("128gb", "gpu_oom", scale=4, cards=(0, 1))
    out["oom-12gb-2x"] = failed("12gbcard", "gpu_oom", cards=(0,))
    out["ram-128gb-4x"] = failed("128gb", "ram_oom", scale=4)
    out["ram-128gb-2x"] = failed("128gb", "ram_oom")
    # a row the 32 GB PC's planner refuses at 2x
    n, w, h = V.IMAGES[4]
    f = E.machine_base("32gb", [(4, n, w, h)])
    f["scene"] = {"viewed": mid(4), "checked": [mid(4)]}
    out["too-large-32gb"] = (f, None)
    # one card that could not start, while the other runs the batch: as the service says it, and as an older answer did
    f = V.states()["X-one-card-failed"][0]
    out["card-retrying"] = (V.copy(f), None)
    old = V.copy(f)
    for wk in old["health"]["engine"]["workers"]:
        for k in ("retrying", "start_failures", "retry_limit", "retry_in_s"):
            wk.pop(k, None)
    out["card-older-answer"] = (old, None)
    return out


EVALS = {
    "status": "window.statusState()",
    "more": "(window.statusState().more || []).map(function (x) { return { text: x.text, disabled: !!x.disabled, reason: x.reason || '' } })",
    "menu": "window.rowItems({ kind: 'image', id: session.viewedId, im: session.byId[session.viewedId] })"
            ".filter(function (x) { return !x.separator }).map(function (x) { return { text: x.text, disabled: !!x.disabled, reason: x.reason || '' } })",
    "cost": "window.costState()",
    "cell": "L.statusOf(session.byId[session.viewedId], null)",
}


@pytest.fixture(scope="module")
def probe(tmp_path_factory):
    import early_wp5_screens as W
    tmp = tmp_path_factory.mktemp("fixprobe")
    with _KeepV6Screens():
        fx = _fixtures()
    cases = [{"name": k, "fixture": f, "setup": [], "evals": EVALS} for k, (f, _e) in fx.items()]
    # Save copies' end: no recording, Main's own words for the host's answers
    cases.append({"name": "copies", "fixture": None, "setup": [], "evals": {
        "plain": "window.copiesWords({ saved: [{ path: 'a', notes: [] }, { path: 'b', notes: [] }], failed: [] })",
        "one": "window.copiesWords({ saved: [{ path: 'a', notes: ['x'], profile_unread: true }, { path: 'b', notes: [] }], failed: [] })",
        "two": "window.copiesWords({ saved: [{ path: 'a', profile_unread: true }, { path: 'b', profile_unread: true }], failed: [{ path: 'c', reason: 'Access is denied.' }] })"}})
    (tmp / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    first = tmp / "first.json"
    with _KeepV6Screens():
        W.fixture_file("X-early-import-nofigure", first)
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
    out = {k: (got[k], fx[k][1]) for k in fx}
    out["copies"] = (got["copies"], None)
    return out


def texts(items):
    return [x["text"] for x in items]


def test_out_of_memory_on_a_large_card_says_the_services_sentence_and_offers_less_memory_first(probe):
    got, err = probe["oom-128gb-4x"]
    assert got["status"]["words"] == err["text"] and got["status"]["shortWords"] == "Out of memory"
    assert texts(got["status"]["actions"]) == ["Try again using less memory"]
    assert texts(got["more"]) == ["Try again at 2" + X + " (smaller result)"]
    assert texts(got["menu"])[:2] == ["Try again using less memory", "Try again at 2" + X + " (smaller result)"]
    assert "Try again on one card" not in texts(got["menu"]), "the image ran on one card"
    assert got["cell"]["word"] == "Failed: out of memory"


def test_one_card_is_offered_for_an_image_two_cards_shared(probe):
    got, _ = probe["oom-128gb-4x-two-cards"]
    assert texts(got["menu"])[:3] == ["Try again using less memory", "Try again on one card", "Try again at 2" + X + " (smaller result)"]


def test_a_small_card_at_2x_offers_plain_try_again_and_says_why_2x_is_not(probe):
    got, err = probe["oom-12gb-2x"]
    assert got["status"]["words"] == err["text"]
    assert texts(got["status"]["actions"]) == ["Try again"]
    assert got["more"] == [{"text": "Try again at 2" + X + " (smaller result)", "disabled": True, "reason": "This image is already at 2" + X + "."}]
    assert "Try again using less memory" not in texts(got["menu"]) and "Try again on one card" not in texts(got["menu"])
    assert texts(got["menu"])[:2] == ["Try again at 2" + X + " (smaller result)", "Try again"]


def test_system_memory_offers_the_smaller_upscale_never_the_graphics_profile(probe):
    got, err = probe["ram-128gb-4x"]
    assert "system memory" in got["status"]["words"] and got["status"]["words"] == err["text"]
    assert texts(got["status"]["actions"]) == ["Try again at 2" + X + " (smaller result)"]
    assert "Try again using less memory" not in texts(got["menu"])
    got2, _ = probe["ram-128gb-2x"]
    assert texts(got2["status"]["actions"]) == ["Try again"]
    assert "Try again using less memory" not in texts(got2["menu"])


def test_use_2x_on_a_row_already_at_2x_is_disabled_with_its_reason(probe):
    got, _ = probe["too-large-32gb"]
    assert got["cell"]["status"] == "tooLarge"
    use = [x for x in got["menu"] if x["text"].startswith("Use ")]
    assert use == [{"text": "Use 2" + X, "disabled": True, "reason": "This image is already at 2" + X + "."}]


def test_a_card_the_service_still_tries_is_said_one_way_in_the_status_row_and_the_band(probe):
    got, _ = probe["card-retrying"]
    assert got["status"]["words"] == "GPU 1 could not start. Trying again."
    assert " of " not in got["status"]["words"], "the service sends no limit, so no count of tries is said"
    tip = got["cost"].get("tip") or ""
    assert "being tried again" in tip and "is off" not in tip and "is off" not in (got["cost"].get("line1") or "")
    old, _ = probe["card-older-answer"]
    assert old["status"]["words"].startswith("GPU 1 is off") and "is off for this batch" in (old["cost"].get("tip") or "")


def test_save_copies_says_a_copy_saved_as_it_was(probe):
    got, _ = probe["copies"]
    assert got["plain"] == "Saved 2 copies."
    assert got["one"] == "Saved 2 copies. 1 is saved as it is: its colour profile could not be read."
    assert got["two"] == ("Saved 2. 1 copy was not saved: Access is denied. 2 are saved as they are: their colour profiles "
                          "could not be read.")
