"""

WP4 found by reading (its open issues): Upscale again sets the image's run to null so its settings can be edited, but
the next job refresh (every 5 s) merged the finished job back as the image's run, which undid it. These tests drive
Session.qml with the job answers the refresh gives, through WP3's harness (tests/test_early_wp3_session.py).
"""
import json

import pytest

pytest.importorskip("PySide6")

from tests.test_early_wp3_session import V, js, machine_fixture, mid, qapp, session, spin  # noqa: F401,E402


def item(iid, media, state, created_extra=None):
    it = {"id": iid, "media_id": media, "state": state, "progress": 1 if state == "done" else 0.2,
          "effective": V.effective(), "run": {"mode": "standard", "cards": [0]},
          "timings": {"started": "2026-11-20T21:00:00", "finished": "2026-11-20T21:20:00"} if state == "done" else {}}
    it.update(created_extra or {})
    return it


def merge(root, job_id, created, items):
    js(root, "s.mergeJob(%s)" % json.dumps({"id": job_id, "created": created, "items": items}))


def test_upscale_again_stays_editable_through_the_next_refresh(qapp):
    fx = machine_fixture("64gb")
    engine, root, s, svc = session(qapp, fx)
    m = mid(0)
    merge(root, "j1", "2026-11-20T21:00:00", [item("i001", m, "done")])
    assert js(root, f's.byId["{m}"].run.state') == "done"
    js(root, f's.upscaleAgain("{m}", false)')
    spin(qapp)
    assert js(root, f's.byId["{m}"].run') is None
    js(root, 's.setLook("Light")')
    # the refresh gives the same finished job again: the image stays a new, editable version with the chosen Look
    merge(root, "j1", "2026-11-20T21:00:00", [item("i001", m, "done")])
    spin(qapp)
    assert js(root, f's.byId["{m}"].run') is None, "the refresh undid Upscale again"
    assert js(root, f's.byId["{m}"].settings.look') == "Light"
    assert len(js(root, f's.byId["{m}"].versions')) == 1, "the finished result stays a version"
    # a job made after it (the new version's run) is the image's run again
    merge(root, "j2", "2026-11-20T22:00:00", [item("i001", m, "queued")])
    assert js(root, f's.byId["{m}"].run.jobId') == "j2"


def test_upscale_again_in_redux_stays_in_redux_through_the_refresh(qapp):
    fx = machine_fixture("64gb")
    engine, root, s, svc = session(qapp, fx)
    m = mid(1)
    done = item("i002", m, "done")
    done["effective"] = dict(done["effective"], mode="fast")
    merge(root, "j1", "2026-11-20T21:00:00", [done])
    js(root, f's.upscaleAgain("{m}", true)')
    merge(root, "j1", "2026-11-20T21:00:00", [done])
    spin(qapp)
    assert js(root, f's.byId["{m}"].run') is None
    assert js(root, f's.byId["{m}"].settings.mode') == "standard"
