"""v6 Turbo in the window's session (ui/qml/screens/Session.qml; turbo:impl, 30 Nov 2026), on the demo fixtures of
tests/test_early_wp3_session.py: a start the service refuses for Turbo (400 turbo_unavailable with refused_ids) moves the
images it refuses for their size or memory to Redux as Bolt's refusal does, and a preset saved in Turbo goes on in Redux while
this build does not show Turbo's row (and in Turbo while it does)."""
from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from tests.test_early_wp3_session import V, js, qapp, session, spin  # noqa: E402,F401


def test_turbos_refusal_moves_its_refused_images_as_bolts_does(qapp):
    _, root, _, _ = session(qapp, V.base(turbo=True))
    ids = js(root, "s.images.map(function (im) { return im.id })")
    a, b = ids[0], ids[1]
    for code in ("fast_unavailable", "turbo_unavailable"):
        err = {"code": code, "data": {"refused_ids": [{"media_id": a, "reason": "size"}, {"media_id": b, "reason": "look"}]}}
        got = js(root, f"s.refusedForLimit({__import__('json').dumps(err)}, {__import__('json').dumps(ids)})")
        assert [r["media_id"] for r in got] == [a], code
    assert js(root, "s.refusedForLimit({ code: 'bad_settings', data: { refused_ids: [] } }, [])") == []


@pytest.mark.parametrize("turbo", [False, True])
def test_a_turbo_preset_goes_on_in_turbo_only_while_turbo_is_shown(qapp, turbo):
    _, root, _, _ = session(qapp, V.base(turbo=turbo))
    js(root, "s.checked = (function () { var c = {}; s.images.forEach(function (im) { c[im.id] = true }); return c })()")
    spin(qapp)
    js(root, "s.applyPreset({ mode: 'turbo', look: 'Default', scale: 2 })")
    spin(qapp)
    modes = js(root, "s.checkedImages.map(function (im) { return L.chosenMode(im) })")
    assert modes and set(modes) == {"turbo" if turbo else "standard"}, modes


FINISH = {"standard": {"minutes": 28.7}, "fast": {"minutes": 15.2}, "turbo": {"minutes": 10.0},
          "single": {"standard": {"minutes": 28.7, "cards": 1}, "fast": {"minutes": 15.2, "cards": 1},
                     "turbo": {"minutes": 10.0, "cards": 1}}}


def _image(mode, finish):
    return {"id": "probe", "settings": {"mode": mode, "scale": 2}, "scales": {"2": {"finish": finish}}}


@pytest.mark.parametrize("mode,want", [("standard", 28.7), ("fast", 15.2), ("turbo", 10.0)])
def test_each_image_takes_its_own_modes_time(qapp, mode, want):
    # The file table's Time cell, the Upscale dialog's queue rows and the finish schedule read
    # imageMinutes / aloneMinutes, which gave a Turbo image Redux's minutes (28.7 here) beside the mode row's 10.0
    import json
    _, root, _, _ = session(qapp, V.base(turbo=True))
    im = json.dumps(_image(mode, FINISH))
    assert js(root, f"s.imageMinutes({im})") == want
    assert js(root, f"s.aloneMinutes({im})") == want


def test_a_turbo_image_without_its_own_time_has_none_not_redux_s(qapp):
    import json
    _, root, _, _ = session(qapp, V.base(turbo=True))
    fin = {k: v for k, v in FINISH.items() if k != "turbo"}
    fin["single"] = {k: v for k, v in FINISH["single"].items() if k != "turbo"}
    im = json.dumps(_image("turbo", fin))
    assert js(root, f"s.imageMinutes({im})") is None
    assert js(root, f"s.aloneMinutes({im})") is None


def test_one_turbo_image_alone_on_fewer_working_cards_keeps_turbo_s_time(qapp):
    # onWorkingCards: one image alone on more cards than can take work takes its one-card minutes from its own plan, in
    # the estimate's mode (a Turbo row never takes Redux's)
    import json
    _, root, _, _ = session(qapp, V.base(turbo=True))
    if not js(root, "s.workers.length"):
        pytest.skip("the fixture has no cards")
    mid = js(root, "s.images[0].id")
    js(root, f"s.byId[{json.dumps(mid)}].scales = {json.dumps({'2': {'finish': FINISH}})}")
    n = js(root, "s.cardCount") + 1
    d = {"cards": n, "modes": {k: {"minutes": 99.0, "images": 1, "cards_per_image": n, "refused": []}
                               for k in ("standard", "fast", "turbo")}}
    got = js(root, f"s.onWorkingCards({json.dumps(d)}, [{json.dumps(mid)}], {{ scale: 2 }})")
    assert {k: got["modes"][k]["minutes"] for k in ("standard", "fast", "turbo")} == \
        {"standard": 28.7, "fast": 15.2, "turbo": 10.0}
