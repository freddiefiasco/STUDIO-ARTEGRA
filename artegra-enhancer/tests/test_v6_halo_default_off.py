"""Halo Reduction (beta) ships off by default (engine/proof_gates.OWNER_RULINGS). With the service listing it, as v6 now
does, it is off on every image until the person turns it on: a new image, an image of a restored workspace whose settings do
not hold it, every studio preset, a new install's New images settings and the service's own control default. Turning it on
is the person's choice and is kept. In a QML engine with no window, on the in-process answers: no service, no port."""
from __future__ import annotations

import json

import pytest

from tests.test_v6_turbo_qa_fix import check, js, logic, mid, panel, qapp, spin, turbo_fixture  # noqa: F401
from tests.test_v6_turbo_qa_fix import service_turbo

PySide6 = pytest.importorskip("PySide6")


def listed_fixture(settings=None, checked=None):
    fx = turbo_fixture(service_turbo(), settings or {}, checked)
    assert fx["controls"].get("halo_reduction", {}).get("default") is False      # listed, as v6 ships it, default off
    return fx


def stored(root, i):
    return js(root, "s.byId['%s'].settings.haloReduction" % mid(i))


def request(root, i):
    return json.loads(js(root, "JSON.stringify(s.requestOf(s.byId['%s']))" % mid(i)))


def test_the_service_lists_it_with_its_default_off():
    from service import ui_facts
    assert ui_facts.halo_listed() is True
    assert ui_facts.halo_control()["default"] is False


def test_a_new_image_and_a_new_installs_new_images_settings_have_it_off(qapp, logic):
    assert logic("defaultSettings", {})["haloReduction"] is False
    assert logic("settingsFrom", {"mode": "standard", "look": "Light"})["haloReduction"] is False
    root = panel(qapp, listed_fixture(checked=[mid(0)]))
    check(root, [mid(0)])
    spin(qapp)
    assert js(root, "s.haloAdvertised") is True
    assert stored(root, 0) is False and "halo_reduction" not in request(root, 0)
    assert js(root, "panel.haloAll") is False and js(root, "panel.haloMixed") is False
    assert js(root, "panel.haloDisabled") is False                     # offered: the person can turn it on


def test_a_restored_workspace_whose_settings_do_not_hold_it_has_it_off_and_a_kept_choice_stays(qapp):
    ids = [mid(0), mid(1)]
    # an image saved before the option existed (no key) and one the person turned on
    root = panel(qapp, listed_fixture({mid(0): {"mode": "standard", "look": "Light"},
                                       mid(1): {"mode": "standard", "haloReduction": True}}, ids))
    check(root, ids)
    spin(qapp)
    assert stored(root, 0) is False and "halo_reduction" not in request(root, 0)
    assert stored(root, 1) is True and request(root, 1)["halo_reduction"] is True


def test_every_studio_preset_turns_it_off(qapp):
    from host.workspace_qt import STUDIO_PRESETS
    assert STUDIO_PRESETS and all(p["settings"].get("haloReduction") is False for p in STUDIO_PRESETS)
    for p in STUDIO_PRESETS:
        root = panel(qapp, listed_fixture({mid(0): {"mode": "standard", "haloReduction": True}}, [mid(0)]))
        check(root, [mid(0)])
        spin(qapp)
        assert stored(root, 0) is True
        js(root, "s.applyPreset(%s)" % json.dumps(p["settings"]))
        spin(qapp)
        assert stored(root, 0) is False, p["name"]
        assert "halo_reduction" not in request(root, 0), p["name"]


def test_a_preset_saved_with_it_on_turns_it_on_and_one_saved_off_turns_it_off(qapp):
    root = panel(qapp, listed_fixture({mid(0): {"mode": "standard"}}, [mid(0)]))
    check(root, [mid(0)])
    spin(qapp)
    js(root, "s.applyPreset({ mode: 'standard', look: 'Default', scale: 2, haloReduction: true })")
    spin(qapp)
    assert stored(root, 0) is True
    js(root, "s.applyPreset({ mode: 'standard', look: 'Default', scale: 2, haloReduction: false })")
    spin(qapp)
    assert stored(root, 0) is False
