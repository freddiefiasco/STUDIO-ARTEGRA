"""

SERVICE-STARTING: the runner runs in process on the fake engine (InProc, as tests/service/test_qa_engine.py does), on the
12 GB card), injected through the fake engine's switches.

What it holds, beyond WP1's own InProc test (which checks each value against service/ui_facts.py):
- every field of plan 2.2-2.4 is sent with its type, whatever builds it;
- Service.qml's fixture estimator (the recordings' /api/estimate) gives what runner.estimate gives for the same images,
  including measured and warnings, and both read the speed port from the same place;
- the fixture builders every capture uses (tools/v6_screens.py) say what the service says on each machine: the limits,
  the start, the output, the mode facts, the cards' sentences and every image's per-scale answer.
"""
import json
import os
import sys
from pathlib import Path
from unittest import mock

import pytest

pytest.importorskip("PySide6")

from tests.service.helpers import rmtree, tmpdir  # noqa: E402
from tests.service.test_early_wp1_inproc import MACHINES as LIVE, machine_env  # noqa: E402
from tests.service.test_qa_engine import InProc, wait  # noqa: E402
from tests.test_early_wp3_session import js, make, qapp, spin  # noqa: F401,E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import v6_screens as V  # noqa: E402

SIZES = [(1600, 1000), (3840, 2400), (2800, 3500)]
CODES = {"small_card", "ram_limited", "spill", "small_pc"}
NUM = (int, float)


@pytest.fixture(params=list(LIVE))
def live(request):
    machine = request.param
    d = tmpdir("cu-early-contract-")
    env = mock.patch.dict(os.environ, machine_env(machine))
    env.start()
    os.environ.pop("CU_FAKE_HALO", None)
    s = InProc(d)
    try:
        mids = []
        for k, size in enumerate(SIZES):
            mids += s.inputs(1, size=size, start=k)
        yield machine, s, mids
    finally:
        try:
            s.stop()
        finally:
            env.stop()
            rmtree(d)


def by_id(s):
    return {it["id"]: it for it in s.media.list()}


# ------------------------------------------------------------------ 2.2-2.4: every field, with its type
def test_every_contract_field_is_sent_with_its_type(live):
    machine, s, mids = live
    r = s.runner
    h = r.health()
    lim = h["limits"]
    for k in ("max_output_mp", "ram_gb", "ram_cap_gb"):
        assert isinstance(lim[k], NUM), k
    assert isinstance(lim["max_side_px"], int) and lim["ram_class_gb"] in (16, 32, 48, 64, 96, 128)
    assert lim["measured"] is False and isinstance(lim["note"], str) and lim["note"]
    e = h["engine"]
    st = e["standard"]
    assert st["available"] is True and st["reason"] is None and isinstance(st["max_factor"], int)
    assert isinstance(st["looks"], list) and all(isinstance(x, str) for x in st["looks"]) and st["looks"]
    assert isinstance(st["scales"], list) and all(isinstance(x, int) for x in st["scales"]) and max(st["scales"]) == st["max_factor"]
    assert isinstance(e["fast"]["max_mp"], NUM)
    assert e["turbo"]["max_mp"] is None or isinstance(e["turbo"]["max_mp"], NUM)
    start = e["start"]
    assert isinstance(start["first_start"], bool) and isinstance(start["first_start_s"], NUM)
    assert start["measured"] is False and isinstance(start["note"], str)
    mem = e["memory"]
    assert isinstance(mem["auto_balanced_max_gb"], NUM) and mem["profiles"]
    for p in mem["profiles"]:
        assert isinstance(p["changes_output"], bool) and isinstance(p["measured"], bool)
        assert p["time_factor"] is None or isinstance(p["time_factor"], NUM)
        assert (isinstance(p["message"], str) and p["message"]) if p["changes_output"] else p["message"] is None
    arr = e["arrangement"]
    assert arr["kind"] in ("two", "replace") and isinstance(arr["default_engine"], str) and arr["measured"] is False
    assert all(set(x) == {"id", "label"} for x in arr["engines"])
    out = h["output"]
    assert isinstance(out["colour"], str) and isinstance(out["converts_profiles"], bool)
    assert isinstance(out["processing_bits"], int) and isinstance(out["sidecar"], bool)
    assert set(out["name"]) == {"stem_suffix", "mode_suffix", "taken"} and set(out["name"]["mode_suffix"]) == {"standard", "fast", "turbo"}
    # /api/inputs scales[s]
    for it in s.media.list():
        for f, sc in it["scales"].items():
            assert isinstance(sc["ram_limited"], bool) and isinstance(sc["warnings"], list), (it["width"], f)
            assert isinstance(sc["text"]["notes"], list)
            for w in sc["warnings"]:
                assert w["code"] in CODES and w["code"] != "spill", w          # spill is reserved, never sent yet
                assert isinstance(w["gpus"], list) and all(isinstance(g, int) for g in w["gpus"])
                assert w["measured"] is False and isinstance(w["message"], str) and w["message"]
    # /api/estimate modes[m]
    est = r.estimate({"media_ids": mids, "settings": {"scale": 2}})
    for m in ("standard", "fast", "turbo"):
        assert isinstance(est["modes"][m]["measured"], bool) and isinstance(est["modes"][m]["warnings"], list), m
    # Turbo is offered; its time is a paper factor, never measured
    assert est["modes"]["turbo"]["available"] is True and est["modes"]["turbo"]["measured"] is False


def test_job_items_name_their_engine_and_live_items_their_pass_starts():
    d = tmpdir("cu-early-contract-job-")
    env = mock.patch.dict(os.environ, machine_env("64gb", CU_FAKE_STAGE_SECONDS="1.5"))
    env.start()
    s = InProc(d)
    try:
        mid = s.inputs(1, size=(1600, 1000))[0]
        jid = s.job([mid], {"scale": 4})
        it = s.item(jid)
        assert set(it["engine"]) == {"id", "label"} and all(isinstance(v, str) for v in it["engine"].values())
        assert s.runner.store.list()[0]["items"][0]["engine"] == it["engine"]          # GET /api/jobs
        li = wait(lambda: next((x for x in s.runner.live_summary()["items"] if x["job_id"] == jid), None), 60, "the live item")
        ps = li["pass_starts"]
        assert isinstance(ps, list) and ps and ps[0] == 0.0 and all(isinstance(x, float) for x in ps)
        assert ps == sorted(ps) and ps[-1] < 1.0
        wait(lambda: s.item(jid)["state"] == "done", 120, "done")
    finally:
        try:
            s.stop()
        finally:
            env.stop()
            rmtree(d)


@pytest.mark.parametrize("halo", [None, "1", "0"])
def test_halo_is_listed_only_where_the_engine_can_apply_it(halo):
    """
    1 Dec 2026), with no variable set; CU_FAKE_HALO=0 makes the fake engine answer as a service without
    the option."""
    from engine import controls
    from service import naming, ui_facts
    d = tmpdir("cu-early-contract-halo-")
    extra = {"CU_FAKE_HALO": halo} if halo else {}
    env = mock.patch.dict(os.environ, machine_env("64gb", **extra))
    env.start()
    if not halo:
        os.environ.pop("CU_FAKE_HALO", None)
    s = InProc(d)
    try:
        doc = ui_facts.controls_answer(naming.controls_doc(controls.describe()), s.runner)
        if halo != "0":
            assert doc["halo_reduction"] == {"key": "halo_reduction", "label": "Halo Reduction (beta)", "default": False,
                                             "caveat_from_factor": 4}
        else:
            assert "halo_reduction" not in doc
    finally:
        try:
            s.stop()
        finally:
            env.stop()
            rmtree(d)


# ------------------------------------------------------------------ the fixture estimator is the service's own
def estimator(qapp, fixture):
    src = ('import QtQuick\nQtObject {\nproperty var svc: Service { fixture: __FX__ }\n}').replace("__FX__", json.dumps(fixture))
    engine, root = make(qapp, src)
    spin(qapp)
    return engine, root


def test_the_fixture_estimator_equals_the_services_estimate(live, qapp):
    machine, s, mids = live
    r = s.runner
    from service import engine_options
    h = r.health()
    # both read the speed port from one place: the estimator from /health, the service from engine_options
    assert bool((h["engine"].get("speed_port") or {}).get("on", False)) is bool(engine_options.speed_port_on())
    fixture = {"health": h, "inputs": {"items": s.media.list()},
               "settings": dict(s.settings.get(), available_gpus=r.gpu_list()[0])}
    engine, root = estimator(qapp, json.loads(json.dumps(fixture)))
    for scale in (2, 4):
        for chosen in ([0], [0, 1], [0, 1, 2]):
            body = {"media_ids": [mids[i] for i in chosen], "settings": {"scale": scale}}
            got = js(root, "svc.estimateAnswer(svc.fixture, %s)" % json.dumps(body))
            want = r.estimate(body)
            where = (machine, scale, chosen)
            for m in ("standard", "fast"):
                g, w = got["modes"][m], want["modes"][m]
                assert g["available"] == w["available"] and g["minutes"] == w["minutes"] and g["images"] == w["images"], (where, m, g, w)
                assert [x["media_id"] for x in g["refused"]] == [x["media_id"] for x in w["refused"]], (where, m)
                assert g["measured"] == w["measured"] and g["warnings"] == w["warnings"], (where, m, g, w)
            # Turbo is offered; a recording that reports it reads it available, its time the
            # brief's placeholder, never measured
            assert got["modes"]["turbo"]["available"] is True and want["modes"]["turbo"]["available"] is True
            assert got["modes"]["turbo"]["measured"] is want["modes"]["turbo"]["measured"] is False


# ------------------------------------------------------------------ the captures' builders say what the service says
def contract_of(h):
    e = h["engine"]
    # the runner's plans_key (v6b:integrate-fix) is a fact of a running service, not of a recording
    return {"limits": {k: v for k, v in h["limits"].items() if k != "plans_key"}, "output": h["output"], "standard": e["standard"], "arrangement": e["arrangement"],
            "start": {k: e["start"][k] for k in ("first_start_s", "measured", "note")},
            "fast_max_mp": e["fast"]["max_mp"], "turbo_max_mp": e["turbo"]["max_mp"],
            "auto_balanced_max_gb": e["memory"]["auto_balanced_max_gb"],
            "profiles": [{k: p[k] for k in ("gpu", "name", "changes_output", "time_factor", "measured", "message")}
                         for p in e["memory"]["profiles"]]}


def test_the_fixture_builders_say_what_the_service_says(live):
    machine, s, mids = live
    live_h = contract_of(s.runner.health())
    built = contract_of(V.health(machine=machine))
    # The service offers Turbo with its tested size figure; the builders record a build without
    # Turbo by default (their Turbo screens are demo fixtures), so Turbo's figure is held to the service's own
    from service import engine_options
    assert live_h.pop("turbo_max_mp") == engine_options.turbo_max_mp() == 9.8
    assert built.pop("turbo_max_mp") is None
    # the machine's own figures: the builder's RAM is the plan's (3.4), the live one is injected with the same figure
    assert built == live_h, (machine, {k: (built[k], live_h[k]) for k in built if built[k] != live_h[k]})
    items = by_id(s)
    for mid, (w, hgt) in zip(mids, SIZES):
        got, want = items[mid]["scales"], V.scales(w, hgt, machine)
        assert sorted(got) == sorted(want), (machine, w, hgt)
        for f in want:
            a, b = got[f], want[f]
            fa = (a.get("finish") or {}).get("fast_refusal") or {}
            fb = (b.get("finish") or {}).get("fast_refusal") or {}
            assert (a["ok"], a.get("reason"), a["ram_limited"], a["warnings"], fa.get("reason")) == \
                   (b["ok"], b.get("reason"), b["ram_limited"], b["warnings"], fb.get("reason")), (machine, w, hgt, f)
