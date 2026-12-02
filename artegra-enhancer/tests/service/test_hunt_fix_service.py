"""

It starts no service: every runner here is a real Runner over real stores in a temp folder that is never started (no
scheduler thread, no engine, no port). An image's run is stood in for by its store states and its item context, the way
"""
import os
import threading
import time
import types
from pathlib import Path
from unittest import mock

import pytest
from PIL import Image

from service import config, lifecycle, runner as runner_mod
from service.api import ROUTES
from service.errors import ApiError
from service.logs import Logger
from service.media import MediaLibrary
from service.runner import ItemContext, ItemFailure, Paused, Runner
from service.settings import Settings
from service.store import JobStore
from tests.service.helpers import gradient

DAY = 86400.0


class Bare:
    """The service's own objects (InProc's) over one state folder, with the runner never started."""

    def __init__(self, root, out=None):
        self.root = Path(root)
        self.state = self.root / 'state'
        self.out = Path(out) if out is not None else self.root / 'out'
        self.state.mkdir(parents=True, exist_ok=True)
        self.out.mkdir(parents=True, exist_ok=True)
        cfg = config.load(self.state, fake_engine=True)
        cfg.two_card_proof = False
        config.ensure_state_dirs(cfg)
        self.cfg = cfg
        self.log = Logger(cfg.logs_dir, cfg.jobs_dir, echo=False)
        self.settings = Settings(self.state / 'settings.json', self.out, self.log)
        self.store = JobStore(cfg.jobs_dir, self.log)
        self.store.load_all()
        self.media = MediaLibrary(cfg.media_dir, self.log)
        self.runner = Runner(cfg, self.settings, self.store, self.media, self.log)
        self.lifecycle = lifecycle.Lifecycle(self.runner, self.log, watch=None, exit_when_closed=False)
        self.runner.lifecycle = self.lifecycle

    def close(self):
        self.runner.shutdown(timeout=5)

    def inputs(self, n=1, size=(96, 72), start=0, names=None):
        d = self.root / 'in'
        d.mkdir(exist_ok=True)
        paths = []
        for k, i in enumerate(range(start, start + n)):
            p = d / (names[k] if names else f'pic{i}.png')
            Image.fromarray(gradient(size[0], size[1], i)).save(p)
            paths.append(str(p))
        items, rejected = self.media.add_paths(paths)
        assert not rejected, rejected
        return [it['id'] for it in items]

    def job(self, mids, settings=None, output_dir=None):
        body = {'client_request_id': os.urandom(16).hex(), 'media_ids': mids, 'settings': settings or {}}
        if output_dir is not None:
            body['output_dir'] = str(output_dir)
        job, _ = self.runner.create_job(body)
        return job['id']

    def item(self, jid, iid='i001'):
        return self.store.item(jid, iid)

    def on_card(self, jid, iid='i001', stage=0):
        """The image as a card holds it: preparing, then running in pass `stage`, with its item context."""
        self.store.update_item(jid, iid, state='preparing', gpu=0, cards=[0])
        self.store.update_item(jid, iid, state='running', stage=stage, stage_index=stage)
        w = types.SimpleNamespace(gpu=0, gpus=(0,), busy=True, last_used=0.0, input_dir=self.root / 'wi',
                                  output_dir=self.root / 'wo', where=lambda: 'GPU 1')
        ctx = ItemContext(jid, iid, w)
        self.runner.ctx[(jid, iid)] = ctx
        return ctx, w

    def paused_after_pass(self, jid, iid='i001', release=None):
        """Pause the batch with the image in pass 1 of 2 and let its thread end as the pause ends it (Paused(1)). With
        `release` (an Event) the thread holds where it frees the card, after the pause has recorded the image; returns
        (the thread, an Event set once it holds there)."""
        r = self.runner
        ctx, w = self.on_card(jid, iid)
        r.pause()
        assert ctx.pause_after_pass
        holding = threading.Event()

        def fake_run(_w, _ctx):
            raise Paused(1)
        r._run_item = fake_run
        if release is not None:
            plain = r._release_large_engines

            def held(c):
                holding.set()
                release.wait(20)
                return plain(c)
            r._release_large_engines = held
        t = threading.Thread(target=r._run_item_safe, args=(w, ctx), daemon=True)
        t.start()
        if release is None:
            t.join(20)
            assert not t.is_alive()
        else:
            assert holding.wait(20), 'the item thread never reached the release'
        return t, holding


@pytest.fixture
def bare(tmp_path):
    b = Bare(tmp_path)
    yield b
    b.close()


def is_paused_row(it):
    """The window's own test for a row Resume carries on (ui/qml/screens/logic.js isPausedRun)."""
    return it['state'] == 'stopped' and str(it.get('message') or '').startswith('Paused after pass')


def test_sc1_resume_while_the_paused_image_still_frees_its_card_carries_it_on(bare):
    """Resume pressed while the thread of an image the pause stopped still frees its card (a Large-image engine's
    stop and commit settle take up to about 75 s) was refused with "still releasing", and the image stayed Paused with
    no Resume left. It is taken over now and starts once the card is free."""
    r = bare.runner
    jid = bare.job(bare.inputs(1), {'scale': 4})
    release = threading.Event()
    t, _ = bare.paused_after_pass(jid, release=release)
    assert is_paused_row(bare.item(jid)) and r.pause_info()['images'] == [{'job_id': jid, 'item_id': 'i001'}]
    try:
        reply = r.resume()
        assert reply['paused'] is False
        assert bare.item(jid)['state'] == 'queued', bare.item(jid)['message']
        assert reply.get('not_resumed') == []
    finally:
        release.set()
        t.join(20)
    assert not (jid, 'i001') in r.ctx
    assert bare.item(jid)['state'] == 'queued'          # the ended thread did not write over the new run


def test_sc1_resume_between_the_pass_check_and_the_pause_record_still_carries_the_image_on(bare):
    """Resume landing after the image's last pass check and before the pause recorded it found nothing to carry
    on; the image was then recorded "Paused after pass 1 of 2" with the batch no longer paused, so no Resume was offered
    again. It goes back to the queue once its card is free."""
    r = bare.runner
    jid = bare.job(bare.inputs(1), {'scale': 4})
    ctx, w = bare.on_card(jid)
    r.pause()

    def fake_run(_w, _ctx):
        assert _ctx.pause_after_pass       # the check passed ...
        r.resume()                         # ... then Resume came, before the pause's record
        raise Paused(1)
    r._run_item = fake_run
    r._run_item_safe(w, ctx)
    it = bare.item(jid)
    assert r.pause_info()['paused'] is False
    assert it['state'] == 'queued', it['message']
    assert not is_paused_row(it)


def test_sc1_an_image_resume_cannot_queue_again_leaves_the_pause_as_a_plain_stopped_row(bare):
    """An image the pause stopped that Resume cannot queue again (here: removed from the list meanwhile) was only
    logged; its row stayed "Paused" with no way out. It becomes a plain stopped row with the reason, which the reply
    lists."""
    r = bare.runner
    mid = bare.inputs(1)[0]
    jid = bare.job([mid], {'scale': 4})
    bare.paused_after_pass(jid)
    bare.media.delete(mid)
    reply = r.resume()
    it = bare.item(jid)
    assert reply['paused'] is False
    assert it['state'] == 'stopped' and not is_paused_row(it), it['message']
    assert 'no longer in the list' in it['message']
    assert [(x['job_id'], x['item_id']) for x in reply['not_resumed']] == [(jid, 'i001')]
    assert 'no longer in the list' in reply['not_resumed'][0]['reason']


def test_sc1_resume_while_the_app_closes_keeps_the_pause(bare):
    """Resume while the service closes cleared the pause and then could queue nothing again, so after the restart
    the paused images read Paused with the batch not paused. The pause is kept now (503), for the next start."""
    r = bare.runner
    jid = bare.job(bare.inputs(1), {'scale': 4})
    bare.paused_after_pass(jid)
    r.accepting = False
    with pytest.raises(ApiError) as e:
        r.resume()
    assert e.value.status == 503
    assert r.pause_info()['paused'] is True and r.pause_info()['images'] == [{'job_id': jid, 'item_id': 'i001'}]
    assert is_paused_row(bare.item(jid))


def test_uf3_a_cancelled_paused_image_leaves_the_pause_record_and_resume_then_ends_the_pause(bare):
    """Stop batch on a paused batch cancels the jobs of the images the pause holds too (the window's side); the
    service drops them from the pause record, so /health lists none, and the window's Resume after the cancels ends the
    pause without starting anything."""
    r = bare.runner
    jid = bare.job(bare.inputs(1), {'scale': 4})
    bare.paused_after_pass(jid)
    r.cancel_job(jid)
    assert bare.item(jid)['state'] == 'cancelled'
    assert r.pause_info()['images'] == []
    assert r.resume()['paused'] is False
    assert bare.item(jid)['state'] == 'cancelled'


def test_uf3_a_cancel_after_the_last_pass_check_wins_over_the_pause(bare):
    """an image cancelled by Stop batch while it was pausing after its pass ended as paused (stopped, in the pause
    record), so Stop batch left it held. A cancel wins over the pause."""
    r = bare.runner
    jid = bare.job(bare.inputs(1), {'scale': 4})
    ctx, w = bare.on_card(jid)
    r.pause()

    def fake_run(_w, _ctx):
        r.cancel_item(jid, 'i001')        # Stop batch lands after the pass, before the pause ends the image
        raise Paused(1)
    r._run_item = fake_run
    r._run_item_safe(w, ctx)
    assert bare.item(jid)['state'] == 'cancelled'
    assert r.pause_info()['images'] == []


def test_sc3_a_paused_batch_lets_the_pc_sleep_and_resume_holds_it_again(bare):
    """A paused batch with images still queued held sleep off for the whole pause (and after a restart)."""
    r = bare.runner
    bare.job(bare.inputs(1), {'scale': 2})
    other = bare.job(bare.inputs(1, start=3), {'scale': 4})
    r._sleep_check()
    assert r._sleep_held is True                 # queued work holds it, as before
    r.pause()
    r._sleep_check()
    assert r._sleep_held is False                # nothing is on a card: the PC may sleep
    bare.on_card(other)
    r._sleep_check()
    assert r._sleep_held is True                 # an image still on a card holds it until its pass ends
    r.ctx.pop((other, 'i001'))
    r._sleep_check()
    assert r._sleep_held is False
    r.resume()
    r._sleep_check()
    assert r._sleep_held is True


def test_sc3_finish_in_the_background_on_a_paused_batch_carries_the_batch_on(bare):
    """
    nothing running. The close carries the batch on and says so in its reply."""
    r = bare.runner
    jid = bare.job(bare.inputs(1), {'scale': 4})
    bare.paused_after_pass(jid)
    reply = bare.lifecycle.close_request('finish')
    assert reply['resumed'] is True and reply['finish_in_background'] is True
    assert r.pause_info()['paused'] is False
    assert bare.item(jid)['state'] == 'queued'


def test_sc3_stop_and_close_keeps_the_pause(bare):
    r = bare.runner
    jid = bare.job(bare.inputs(1), {'scale': 4})
    bare.paused_after_pass(jid)
    assert bare.lifecycle.close_request('stop')['resumed'] is False
    assert r.pause_info()['paused'] is True


def test_sc3_the_app_closing_on_a_paused_batch_frees_the_cards_and_lets_the_service_end(bare):
    """With the window gone and the batch paused, the queued images held the cards' release for ever, so the
    engines stayed up with nothing to do. They are freed once no image is on a card; the pause and the queue stay in the
    records for the next start."""
    r, lc = bare.runner, bare.lifecycle
    jid = bare.job(bare.inputs(1), {'scale': 2})
    r.pause()
    lc.watch = types.SimpleNamespace(gone=lambda: True, pids=set(), info=lambda: {}, poll=lambda: None, close=lambda: None)
    assert lc.release_reason() == 'app_closed'
    r._lifecycle_release()
    assert lc.release_reason() is None           # released for the closed app
    assert r.quiet() is True
    assert bare.item(jid)['state'] == 'queued' and r.pause_info()['paused'] is True


def test_sc3_finish_on_a_paused_batch_counts_the_images_it_carries_on(bare):
    """
    was still held by the pause, so they were all 0 and the batch it had just carried on was not in the background. The
    counts are read once the batch carries on."""
    r, lc = bare.runner, bare.lifecycle
    jid = bare.job(bare.inputs(1), {'scale': 4})
    bare.paused_after_pass(jid)
    reply = lc.close_request('finish')
    assert bare.item(jid)['state'] == 'queued'
    assert lc.in_background() is True
    assert reply['images_waiting'] == 1 and reply['images_running'] == 0 and reply['images_saving'] == 0
    assert reply['resumed'] is True and r.pause_info()['paused'] is False


def test_sc3_finish_on_a_paused_batch_sends_the_batch_end_notification(bare):
    """
    the last image reads done."""
    r, lc = bare.runner, bare.lifecycle
    jid = bare.job(bare.inputs(1), {'scale': 4})
    bare.paused_after_pass(jid)
    lc.close_request('finish')
    r.batch.started()                              # the scheduler starts the image the close carried on
    plan = bare.item(jid)['plan']
    n = len(plan['stages'])
    ctx, w = bare.on_card(jid, stage=n - 1)
    W, H = plan['output_size']
    Image.fromarray(gradient(W, H, 3)).save(bare.cfg.work_dir / jid / 'i001' / f'stage{n - 1}.png')
    seen = []
    plain = r.notifier.send

    def send(body, kind):
        seen.append((kind, bare.item(jid)['state']))
        return plain(body, kind)
    r.notifier.send = send
    r._release_worker(w, ctx)
    r._finish(ctx, bare.store.get(jid))
    assert bare.item(jid)['state'] == 'done'
    assert seen == [('batch_end', 'finishing')]
    r.ctx.pop((jid, 'i001'))
    r._batch_check()
    assert seen == [('batch_end', 'finishing')]          # once
    assert lc.in_background() is False


def test_sc3_finish_on_a_paused_batch_keeps_the_engines_for_the_batch_it_carries_on(bare):
    """
    a paused batch with nothing on a card, so it freed the engines and forgot the Finish; the batch then carried on from
    a cold engine start, and nothing freed the cards at its end. The check is run here on both sides of the Resume."""
    r, lc = bare.runner, bare.lifecycle
    jid = bare.job(bare.inputs(1), {'scale': 4})
    bare.paused_after_pass(jid)
    released = []
    plain_released, plain_resume = lc.released, r.resume

    def released_for(reason, stopped):
        released.append(reason)
        return plain_released(reason, stopped)

    def resume():
        r._lifecycle_release()                     # the scheduler thread, just before the batch carries on
        out = plain_resume()
        r._lifecycle_release()                     # and just after
        return out
    lc.released, r.resume = released_for, resume
    lc.close_request('finish')
    r._lifecycle_release()                         # the scheduler's next round: the image waits for a card
    assert released == []
    assert lc.release_reason() == 'finish'
    assert bare.item(jid)['state'] == 'queued'


def test_sc3_finish_on_a_paused_batch_with_nothing_to_carry_on_is_not_in_the_background(bare):
    """Guard for the above: a paused batch whose images were all stopped by Stop batch carries nothing on, so the close
    is not a batch in the background (no notification would ever end it: LIFECYCLE-3)."""
    r, lc = bare.runner, bare.lifecycle
    jid = bare.job(bare.inputs(1), {'scale': 4})
    bare.paused_after_pass(jid)
    r.cancel_job(jid)
    reply = lc.close_request('finish')
    assert lc.in_background() is False
    assert reply['images_waiting'] == 0 and reply['images_running'] == 0 and reply['images_saving'] == 0


def test_sc6_housekeeping_keeps_a_paused_images_passes_however_long_the_pause(bare):
    """The sweep removed a pause-stopped image's work folder 3 days after its last pass, so Resume after a long
    weekend started it again from pass 1 with no word. Images a person stopped still go after 3 days."""
    r = bare.runner
    paused = bare.job(bare.inputs(1), {'scale': 4})
    bare.paused_after_pass(paused)
    stopped = bare.job(bare.inputs(1, start=5), {'scale': 4})
    r.stop_item(stopped, 'i001')
    old = time.time() - 4 * DAY
    for jid in (paused, stopped):
        work = bare.cfg.work_dir / jid / 'i001'
        assert work.is_dir()
        os.utime(work, (old, old))
    r.sweep()
    assert (bare.cfg.work_dir / paused / 'i001').is_dir()
    assert not (bare.cfg.work_dir / stopped / 'i001').exists()


def test_uf1_adding_a_just_removed_file_again_brings_back_its_own_id(tmp_path):
    """Undo of a Remove adds the same paths again; the service gave each a new id, so the restored rows (old ids)
    could not be upscaled and their results were lost. An unchanged file removed in this session comes back under its
    own id, with its files."""
    log = Logger(tmp_path / 'logs', tmp_path / 'jobs', echo=False)
    lib = MediaLibrary(tmp_path / 'media', log)
    src = tmp_path / 'in' / 'Smith Residence (final).png'
    src.parent.mkdir()
    Image.fromarray(gradient(96, 72, 1)).save(src)
    (first,), _ = lib.add_paths([str(src)])
    mid = first['id']
    lib.delete(mid)
    with pytest.raises(KeyError):
        lib.get(mid)
    assert not (tmp_path / 'media' / mid).exists()
    (again,), _ = lib.add_paths([str(src)])
    assert again['id'] == mid
    assert (tmp_path / 'media' / mid / 'source.png').is_file()
    assert lib.get(mid)['sha256'] == first['sha256']


def test_uf1_a_changed_file_or_a_restart_adds_a_new_image(tmp_path):
    log = Logger(tmp_path / 'logs', tmp_path / 'jobs', echo=False)
    lib = MediaLibrary(tmp_path / 'media', log)
    src = tmp_path / 'in' / 'a.png'
    src.parent.mkdir()
    Image.fromarray(gradient(96, 72, 1)).save(src)
    (one,), _ = lib.add_paths([str(src)])
    lib.delete(one['id'])
    Image.fromarray(gradient(96, 72, 2)).save(src)        # changed on disk since: a new image
    (two,), _ = lib.add_paths([str(src)])
    assert two['id'] != one['id']
    lib.delete(two['id'])
    lib = MediaLibrary(tmp_path / 'media', log)           # the next start: Undo is over, the held files are deleted
    assert not any((tmp_path / 'media' / 'removed').iterdir())
    (three,), _ = lib.add_paths([str(src)])
    assert three['id'] != two['id']


def test_uf1_a_remove_that_cannot_hold_the_files_deletes_them_as_before(tmp_path):
    log = Logger(tmp_path / 'logs', tmp_path / 'jobs', echo=False)
    lib = MediaLibrary(tmp_path / 'media', log)
    src = tmp_path / 'a.png'
    Image.fromarray(gradient(96, 72, 1)).save(src)
    (one,), _ = lib.add_paths([str(src)])
    with mock.patch.object(Path, 'replace', side_effect=OSError('held elsewhere')):
        lib.delete(one['id'])
    assert not (tmp_path / 'media' / one['id']).exists()
    (two,), _ = lib.add_paths([str(src)])
    assert two['id'] != one['id']


def test_sc7_viewer_copies_go_once_their_image_has_left_the_list_for_good(tmp_path):
    """Media/results/<job>_<item> (a Large-image result's whole plane among them) was kept for ever: jobs are never
    deleted, and removing the image freed only its own folder. Housekeeping removes a result's viewer copies once its
    image has left the list for good; while Undo can still bring the image back they stay, and a listed image keeps
    them."""
    b = Bare(tmp_path)
    try:
        gone, kept = b.inputs(2)
        jobs = {m: b.job([m], {'scale': 2}) for m in (gone, kept)}
        views = {m: b.media.result_dir(jobs[m], 'i001') for m in (gone, kept)}
        for d in views.values():
            d.mkdir(parents=True)
            (d / 'result.plane').write_bytes(b'\0' * 1024)
        b.media.delete(gone)
        b.runner.sweep()
        assert views[gone].is_dir()              # Undo may still bring it back
    finally:
        b.close()
    b = Bare(tmp_path)                           # the next start: the removal is final
    try:
        b.runner.sweep()
        assert not views[gone].exists()
        assert views[kept].is_dir()
    finally:
        b.close()


def test_sc4_the_window_coming_back_ends_finish_in_the_background(bare):
    """The window brought back from the tray (or by a second launch) never told the service, so it still counted
    the batch as in the background (notifications with the window open, every engine stopped at the batch's end)."""
    lc = bare.lifecycle
    bare.job(bare.inputs(1), {'scale': 2})
    lc.close_request('finish')
    assert lc.in_background() and lc.release_reason() == 'finish'
    out = lc.reopened()
    assert out['finish_in_background'] is False and out['in_background'] is False
    assert lc.in_background() is False and lc.release_reason() is None
    assert out['was'] == {'finish_in_background': True, 'in_background': True}


def test_sc4_the_service_has_a_route_for_it():
    assert any(m == 'POST' and rx.pattern == '/api/lifecycle/reopen' for m, rx, _ in ROUTES)


def test_sc5_the_batch_end_notification_is_shown_before_the_last_image_reads_done(bare):
    """In the tray the window closes the app the moment the last image reads done, and that close ends the toast
    helper; the notification was only sent afterwards, so it was often never shown. It is sent before."""
    r, lc = bare.runner, bare.lifecycle
    jid = bare.job(bare.inputs(1), {'scale': 2})
    ctx, w = bare.on_card(jid)
    r.batch.started()
    lc.close_request('finish')
    assert lc.in_background()
    W, H = bare.item(jid)['plan']['output_size']
    Image.fromarray(gradient(W, H, 3)).save(bare.cfg.work_dir / jid / 'i001' / 'stage0.png')
    seen = []
    plain = r.notifier.send

    def send(body, kind):
        seen.append((kind, bare.item(jid)['state']))
        return plain(body, kind)
    r.notifier.send = send
    r._release_worker(w, ctx)
    r._finish(ctx, bare.store.get(jid))
    assert bare.item(jid)['state'] == 'done'
    assert seen == [('batch_end', 'finishing')]
    r.ctx.pop((jid, 'i001'))
    r._batch_check()
    assert seen == [('batch_end', 'finishing')]          # once
    assert lc.in_background() is False


def test_sc5_an_image_that_ends_with_others_left_sends_nothing_early(bare):
    r, lc = bare.runner, bare.lifecycle
    jid = bare.job(bare.inputs(2), {'scale': 2})
    ctx, w = bare.on_card(jid)
    r.batch.started()
    lc.close_request('finish')
    assert r._end_batch_first(jid, 'i001', 'done') is False        # i002 is still queued
    assert r.notifier.sent == []


def long_named(tmp_path):
    """An output folder long enough that a 60-character render name's save passes 259 characters (about 276), whatever
    the temp folder's own length; the folder itself stays under Windows' 248 for a folder."""
    name = 'Example Tower, Level 3 ' + 'L' * 37 + '.png'
    base = tmp_path / 'out'
    out = base / ('o' * max(8, 275 - len(str(base)) - 1 - 60 - 26))
    out.mkdir(parents=True)
    return out, name


def test_sc2_a_job_whose_save_would_meet_the_windows_path_limit_is_refused_before_it_runs(tmp_path):
    """With Windows' long-path setting off, a long output folder and a long render name made the save's temp name
    too long; the job was accepted, the whole render ran, and the image then waited for ever, blaming the folder. The
    job is refused at once with a plain sentence (the probe is stubbed: the result must not depend on this PC's setting)."""
    out, name = long_named(tmp_path)
    b = Bare(tmp_path)
    try:
        mid = b.inputs(1, names=[name])[0]
        with mock.patch.object(runner_mod, 'long_path_writable', return_value=False, create=True):
            with pytest.raises(ApiError) as e:
                b.job([mid], {'scale': 2}, output_dir=out)
        assert runner_mod.longest_output_path(out, name, 2, 'png8') > runner_mod.MAX_PATH_CHARS
        assert e.value.code == 'name_too_long'
        assert name in e.value.message and 'too long for Windows' in e.value.message
        assert e.value.data['refused_ids'][0]['media_id'] == mid
        assert list(b.store.job_ids()) == []
        with mock.patch.object(runner_mod, 'long_path_writable', return_value=True):     # long paths on: it runs
            assert b.job([mid], {'scale': 2}, output_dir=out)
        assert b.job([mid], {'scale': 2})                    # a short folder is never probed
    finally:
        b.close()


def test_sc2_queue_again_in_the_same_folder_is_refused_before_a_finished_pass_is_touched(tmp_path):
    """Queue again (and Resume) reuse the job's output folder, so the save would meet the same limit; the requeue is
    refused with the plain sentence and the image's finished passes stay."""
    out, name = long_named(tmp_path)
    b = Bare(tmp_path)
    try:
        mid = b.inputs(1, names=[name])[0]
        with mock.patch.object(runner_mod, 'long_path_writable', return_value=True, create=True):
            jid = b.job([mid], {'scale': 4}, output_dir=out)
        b.runner.stop_item(jid, 'i001')
        kept = b.cfg.work_dir / jid / 'i001' / 'stage0.png'
        kept.write_bytes(b'kept')
        with mock.patch.object(runner_mod, 'long_path_writable', return_value=False, create=True):
            with pytest.raises(ApiError) as e:
                b.runner.requeue_item(jid, 'i001')
        assert e.value.code == 'name_too_long' and 'too long for Windows' in e.value.message
        assert b.item(jid)['state'] == 'stopped' and kept.read_bytes() == b'kept'
    finally:
        b.close()


def test_sc2_the_long_path_probe_answers_for_short_paths_without_writing(tmp_path):
    assert runner_mod.long_path_writable(tmp_path, 20) is True
    assert list(tmp_path.iterdir()) == []


def test_sc2_a_save_that_meets_the_limit_fails_plainly_instead_of_waiting_for_the_folder(bare):
    """
    finished passes; it no longer waits for the folder for ever (here the save is stubbed to raise as Windows does)."""
    r = bare.runner
    r.output_wait_s = 1.0
    jid = bare.job(bare.inputs(1), {'scale': 2})
    ctx, w = bare.on_card(jid)
    W, H = bare.item(jid)['plan']['output_size']
    Image.fromarray(gradient(W, H, 3)).save(bare.cfg.work_dir / jid / 'i001' / 'stage0.png')
    long = str(bare.out / ('.' + 'x' * 300 + '.partial.png'))

    def too_long(*a, **k):
        raise FileNotFoundError(2, 'No such file or directory', long)
    r._encode_publish = too_long
    r._release_worker(w, ctx)
    got = {}

    def finish():
        try:
            r._finish(ctx, bare.store.get(jid))
        except BaseException as e:      # noqa: BLE001 - the outcome is what the test reads
            got['e'] = e
    t = threading.Thread(target=finish, daemon=True)
    t.start()
    t.join(8)
    try:
        assert not t.is_alive(), 'the save is still waiting for the folder'
        e = got.get('e')
        assert isinstance(e, ItemFailure) and e.code == 'output_unwritable' and e.keep_work
        assert 'too long for Windows' in e.text
    finally:
        ctx.cancel.set()
        t.join(10)


def test_sc2_an_unreachable_folder_still_waits(bare):
    """The backstop only answers a path that is too long in a folder that works: a folder that cannot be reached still
    waits, as before."""
    folder = bare.root / 'gone'
    e = FileNotFoundError(2, 'No such file or directory', str(folder / ('x' * 300)))
    assert runner_mod.path_too_long(e, folder) is False
    assert runner_mod.path_too_long(FileNotFoundError(2, 'x', str(bare.out / 'short.png')), bare.out) is False
    assert runner_mod.path_too_long(e, bare.out) is True


# ------------------------------------------------------------------------------------------------ CL-3
class _TwoCards:

    def __init__(self, sizes, cap=122.2):
        from service import engine_options
        self._eo = engine_options
        self.cap = cap
        self.sizes = {'m%012d' % i: s for i, s in enumerate(sizes)}
        self.media = self
        self.settings = self

    def get(self, key=None):
        if key is None:
            return {'ram_cap_gb': self.cap, 'gpus': [0, 1]}
        w, h = self.sizes[key]
        return {'width': w, 'height': h}

    def fast_info(self):
        return {'available': True, 'reason': None, 'message': None}

    def turbo_info(self):
        # Turbo is offered, so the estimate has its row too; the service's own answer, file read
        return self._eo.turbo_info(True)

    def finish_info(self, minutes, plan=None):
        return self._eo.finish_info(minutes, False, True, plan=plan, cards={'standard': 2, 'fast': 1})

    def estimate(self, body):
        return Runner.estimate(self, body)


def ask(stub, scale):
    return stub.estimate({'media_ids': list(stub.sizes), 'settings': {'scale': scale}})['modes']['standard']


def one_card(stub, scale):
    """The one-card minutes of each image, as the estimate takes them (the plan's Standard finish time)."""
    from service.media import make_plan
    out = []
    for w, h in stub.sizes.values():
        p = make_plan(w, h, scale, stub.cap)
        assert p.ok
        out.append(stub.finish_info(p.minutes, p)['standard']['minutes'])
    return out


def test_cl3_two_cards_run_one_image_at_a_time_when_two_do_not_fit_the_memory_together():
    """
    but the estimate halved the one-card minutes over the two cards (about half the real time)."""
    stub = _TwoCards([(3500, 2188)] * 10)
    got = ask(stub, 4)
    assert got['minutes'] == pytest.approx(sum(one_card(stub, 4)), rel=0.01)
    assert got['at_once'] == 1


def test_cl3_two_unequal_images_that_cannot_pair_take_their_sum():
    """a 4x of 3840 x 2400 (98.1 GB) and a 4x of 1920 x 1080 (55.2 GB) never run together under 122.2 GB, so the
    batch takes their sum. Scaling the halved figure by the schedules' ratio gave less than the longer image alone."""
    stub = _TwoCards([(3840, 2400), (1920, 1080)])
    got = ask(stub, 4)
    each = one_card(stub, 4)
    assert got['minutes'] == pytest.approx(sum(each), abs=0.11)
    assert got['minutes'] >= max(each)
    assert got['at_once'] == 1


def test_cl3_images_that_fit_together_keep_the_spread_over_the_cards():
    stub = _TwoCards([(3840, 2400), (3840, 2399), (3000, 2000), (4000, 2500)])      # tests/test_v6_screens.py's sizes
    got = ask(stub, 2)
    assert got['minutes'] == pytest.approx(sum(one_card(stub, 2)) / 2, abs=0.11)
    assert got['at_once'] == 2


def test_cl3_a_64gb_pc_with_two_cards_runs_everyday_images_one_at_a_time():
    """on a two-card 64 GB PC (cap 59 GB) two 2x of 1920 x 1080 (31.3 GB each) never run together."""
    stub = _TwoCards([(1920, 1080)] * 4, cap=59.0)
    got = ask(stub, 2)
    assert got['minutes'] == pytest.approx(sum(one_card(stub, 2)), rel=0.01)
    assert got['at_once'] == 1
