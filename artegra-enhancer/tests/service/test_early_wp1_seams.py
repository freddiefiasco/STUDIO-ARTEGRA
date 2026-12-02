"""The v6 early interface lane's service seams (package WP1), with no service started.

The window takes every limit, estimate, time, warning and refusal from the service, so the engine and memory port change
numbers, never screens. These tests pin each field the contract adds: its value, its source, its `measured` flag and its
card; the 64 GB PC with a 12 GB card). They call the pure functions of service/ui_facts.py, the planner, Runner.estimate on
stub runners (as tests/test_v6_screens.py does) and Runner.health on a runner object built without its __init__, so nothing
starts: no service, no worker, no engine."""
import inspect
import json
import os
import threading
import types
from unittest import mock

import pytest

from engine import controls, planner
from service import build_channel, engine_options, images, media, memory_policy, naming, ui_facts
from service.errors import ApiError
from service.runner import Runner, plain_control_error
from service.settings import default_ram_cap_gb

# ------------------------------------------------------------------------------------------------ the four machines
FIVE = 'NVIDIA GeForce RTX 5090'
MACHINES = {
    '128gb': {'ram': 127.37, 'cards': [(FIVE, 31.84), (FIVE, 31.84)]},
    '64gb': {'ram': 61.56, 'cards': [(FIVE, 31.84)]},
    '32gb': {'ram': 31.8, 'cards': [('NVIDIA GeForce RTX 4070 Ti SUPER', 16.0)]},
    '12gbcard': {'ram': 61.56, 'cards': [('NVIDIA GeForce RTX 3060', 12.0)]},
}
CAPS = {'128gb': 122.2, '64gb': 59.0, '32gb': 29.3, '12gbcard': 59.0}
CLASSES = {'128gb': 128, '64gb': 64, '32gb': 32, '12gbcard': 64}
SIZES_32GB = [(1200, 800), (1200, 1500), (1280, 1600), (2048, 2048), (3500, 2188), (2800, 3500), (3840, 2400)]
LIGHTER = "Uses a lighter setting to fit this computer's memory."


def profiles_of(machine, requested='auto'):
    """memory_info()['profiles'] of a machine, as Runner.memory_info builds them."""
    return [dict(gpu=g, gpu_name=name, total_vram_gb=total, driver_version=None, warnings=[],
                 **memory_policy.choose_profile(total, requested).to_dict())
            for g, (name, total) in enumerate(MACHINES[machine]['cards'])]


def finish_for(machine):
    n = len(MACHINES[machine]['cards'])
    return lambda m, p: engine_options.finish_info(m, False, True, plan=p, cards={'standard': n, 'fast': 1})


# ------------------------------------------------------------------------------------------------ 2.2 /health limits
@pytest.mark.parametrize('machine', list(MACHINES))
def test_limits_follow_the_machine_and_the_planner_and_say_they_are_not_measured(machine):
    ram = MACHINES[machine]['ram']
    cap = default_ram_cap_gb(ram)
    assert cap == CAPS[machine]
    got = ui_facts.limits(ram, cap, ui_facts.NO_TABLE)
    # The largest output the planner accepts on this computer now,
    # floored to a whole MP, with its witness; with no finish table (a PC whose processor is not measured yet, and every
    # fixture) that is what the Classic engine and the Large-image engine's whole finish take. The Large-image engine's
    # longest side on a machine class it serves, else the Classic engine's
    from engine import banded_plan
    mc = banded_plan.machine_class(cap)
    mp, witness = ui_facts.largest_output(cap, ui_facts.NO_TABLE)
    want_side = int(banded_plan.BANDED_MAX_SIDE) if mc else int(planner.MAX_SIDE)
    assert got == {'max_output_mp': float(int(mp)), 'max_side_px': want_side, 'ram_gb': ram,
                   'ram_cap_gb': CAPS[machine], 'ram_class_gb': CLASSES[machine], 'measured': False,
                   'note': 'Planner estimates; limits on 32 GB PCs are not measured yet.', 'witness': list(witness),
                   'finish_table': 'none', 'figure_pending': False}
    want = {'128gb': 175.0, '64gb': 70.0, '32gb': 11.0, '12gbcard': 70.0}[machine]
    assert (got['max_output_mp'], got['max_side_px']) == (want, 16384 if machine == '32gb' else 32000)


def test_the_ram_class_is_the_nominal_one_at_or_above():
    assert [ui_facts.ram_class_gb(v) for v in (8, 15.9, 16, 16.1, 31.8, 47.9, 61.56, 95.7, 127.37)] == \
        [16, 16, 16, 32, 32, 48, 64, 96, 128]
    assert ui_facts.ram_class_gb(192) is None and ui_facts.ram_class_gb(None) is None and ui_facts.ram_class_gb(0) is None


# ------------------------------------------------------------------------------------------------ 2.2 /health engine
def test_redux_reads_its_looks_and_scales_from_the_controls():
    assert ui_facts.standard_info() == {'available': True, 'reason': None, 'looks': controls.PRESET_ORDER,
                                        'max_factor': max(controls.SCALES), 'scales': controls.SCALES}
    assert ui_facts.standard_info()['looks'] == ['Light', 'Default', 'Strong', 'Heavy', 'Extreme']
    assert ui_facts.standard_info()['max_factor'] == 8


def test_bolts_size_figure_is_the_boundary_of_its_own_size_refusal():
    """fast.max_mp is the figure Bolt's 'size' refusal uses: an image just under it plans at supersample 2 and Bolt takes
    it; one just over it renders at 1.5 and Bolt refuses it for its size (never for memory, with no cap)."""
    assert engine_options.fast_max_mp() == 9.4 == round(planner.RENDER_CAP_MP / 16, 1)
    under = media.make_plan(3750, 2500, 2)              # 9.375 MP: render 150.0 MP at supersample 2
    over = media.make_plan(3752, 2500, 2)               # 9.38 MP: over the render cap at 2, so 1.5
    assert engine_options.fast_plan_refusal(under) is None
    assert engine_options.fast_plan_refusal(over) == 'size'
    assert 'about 9 MP' in engine_options.FAST_REFUSALS['size']           # the sentence rounds the same figure


def test_turbo_has_its_tested_size_figure_while_offered_and_none_while_dormant():
    from tests.proof_grant import no_rulings
    assert engine_options.turbo_info()['available'] is True
    assert engine_options.turbo_max_mp() == 9.8
    with no_rulings():
        assert engine_options.turbo_info()['available'] is False
        assert engine_options.turbo_max_mp() is None


def test_the_start_is_the_betas_stated_figure_and_says_it_is_not_measured():
    assert ui_facts.start_info(True) == {'first_start': True, 'first_start_s': 180, 'measured': False,
                                         'note': "The Beta's stated first start; not measured on this build."}
    assert ui_facts.start_info(False)['first_start'] is False


def test_the_first_start_is_recorded_once_an_engine_is_ready(tmp_path):
    w = tmp_path / 'workers'
    assert ui_facts.first_start(w, []) is True
    assert ui_facts.first_start(w, [{'state': 'starting'}, {'state': 'failed'}]) is True
    assert not (w / ui_facts.START_MARKER).exists()
    assert ui_facts.first_start(w, [{'state': 'idle'}]) is False                       # ready now: recorded
    rec = json.loads((w / ui_facts.START_MARKER).read_text(encoding='utf-8'))
    assert rec['from'] == 'ready' and rec['first_ready']
    assert ui_facts.first_start(w, []) is False                                        # and stays so


def test_an_upgraded_state_with_earlier_records_is_not_a_first_start(tmp_path):
    """A Beta state has no record of its own: a finished image or a worker_ready line in its logs says the engine started
    before. They are read at most once every START_RECHECK_S per state (never on every /health poll), and a yes is
    written."""
    asked = []
    w = tmp_path / 'a' / 'workers'
    assert ui_facts.first_start(w, [], lambda: asked.append(1) or True) is False
    assert json.loads((w / ui_facts.START_MARKER).read_text(encoding='utf-8'))['from'] == 'earlier_records'
    w2 = tmp_path / 'b' / 'workers'
    assert ui_facts.first_start(w2, [], lambda: asked.append(2) or False) is True
    assert ui_facts.first_start(w2, [], lambda: asked.append(3) or True) is True       # not asked again so soon
    assert asked == [1, 2]
    key = str(w2 / ui_facts.START_MARKER).lower()
    ui_facts._START_CHECKED[key] -= ui_facts.START_RECHECK_S                          # the interval has passed
    assert ui_facts.first_start(w2, [], lambda: asked.append(4) or True) is False
    assert asked == [1, 2, 4]


def test_earlier_records_are_a_done_item_or_a_worker_ready_line(tmp_path):
    logs = tmp_path / 'logs'
    logs.mkdir()
    store = types.SimpleNamespace(items_where=lambda pred: [])
    r = types.SimpleNamespace(store=store, cfg=types.SimpleNamespace(logs_dir=logs), log=None)
    assert ui_facts._earlier_start(r) is False
    (logs / 'app-20261120.jsonl').write_text('{"event": "worker_starting"}\n{"event": "worker_ready", "message": "x"}\n',
                                             encoding='utf-8')
    assert ui_facts._earlier_start(r) is True
    done = types.SimpleNamespace(items_where=lambda pred: [x for x in [({}, {'state': 'done'})] if pred(*x)])
    assert ui_facts._earlier_start(types.SimpleNamespace(store=done, cfg=None, log=None)) is True


def test_a_record_that_cannot_be_written_is_logged_and_never_raised(tmp_path):
    blocker = tmp_path / 'workers'
    blocker.write_text('a file where the folder should be', encoding='utf-8')
    said = []
    log = types.SimpleNamespace(warn=lambda event, msg, **kw: said.append(event))
    assert ui_facts.first_start(blocker, [{'state': 'working'}], log=log) is False
    assert said == ['engine_start_record_failed']


@pytest.mark.parametrize('machine', list(MACHINES))
def test_each_cards_profile_says_its_time_and_why_its_output_may_differ(machine):
    got = ui_facts.memory_facts({'requested': 'auto', 'profiles': profiles_of(machine), 'system': None})
    assert got['auto_balanced_max_gb'] == 24
    for p in got['profiles']:
        if p['total_vram_gb'] > 24:
            assert (p['name'], p['changes_output'], p['time_factor'], p['measured'], p['message']) == \
                ('reference', False, 1.0, True, None)
        else:
            assert (p['name'], p['changes_output'], p['time_factor'], p['measured']) == ('balanced', True, None, False)
    msgs = [p['message'] for p in got['profiles'] if p['message']]
    if machine == '32gb':
        assert msgs == ['GPU 1 has 16 GB of graphics memory, so it works in smaller pieces. Results can differ slightly '
                        'and take longer. The time is not measured on such cards yet.']
    elif machine == '12gbcard':
        assert msgs == ['GPU 1 has 12 GB of graphics memory, so it works in smaller pieces. Results can differ slightly '
                        'and take longer. The time is not measured on such cards yet.']
    else:
        assert msgs == []


def test_the_message_rides_on_the_existing_changes_output_flag_and_names_the_card():
    p = dict(profiles_of('12gbcard')[0], gpu=1)
    assert ui_facts.profile_facts(p)['message'].startswith('GPU 2 has 12 GB of graphics memory')   # the plan's example
    assert ui_facts.profile_facts(dict(p, changes_output=False))['message'] is None
    assert set(ui_facts.profile_facts(p)) == {'time_factor', 'measured', 'message'}               # no second flag
    # a big card set to the memory-saving profile: its size is not the reason
    chosen = profiles_of('64gb', 'balanced')[0]
    assert chosen['changes_output'] and ui_facts.profile_facts(chosen)['message'] == (
        'GPU 1 is set to save graphics memory, so it works in smaller pieces. Results can differ slightly and take longer. '
        'The time is not measured with this setting yet.')
    # an unmeasured card with the original settings: no message, but its time is not measured
    other = dict(profiles_of('128gb')[0], gpu_name='NVIDIA RTX 6000 Ada Generation', total_vram_gb=48.0)
    assert ui_facts.profile_facts(other) == {'time_factor': None, 'measured': False, 'message': None}


def test_autos_card_limit_is_the_memory_policys_own():
    assert memory_policy.choose_profile(ui_facts.AUTO_BALANCED_MAX_GB).name == 'balanced'
    assert memory_policy.choose_profile(ui_facts.AUTO_BALANCED_MAX_GB + 0.01).name == 'reference'


def test_one_classic_engine_until_the_ruling():
    """v6b:memory-port (28 Nov 2026): with 5.0.2's engine the arrangement is 5.0.2's two engines until v6's proof turns the
    REPLACE switch on; each item names the engine its plan runs on."""
    classic, large = {'id': 'classic', 'label': 'Classic engine'}, {'id': 'large-image', 'label': 'Large-image engine'}
    with mock.patch.object(engine_options, 'bes_every_plan_on', lambda: False):
        assert ui_facts.arrangement() == {'kind': 'two', 'default_engine': 'classic', 'engines': [classic, large],
                                          'measured': False}
    with mock.patch.object(engine_options, 'bes_every_plan_on', lambda: True):
        assert ui_facts.arrangement() == {'kind': 'replace', 'default_engine': 'large-image', 'fallback_engine': 'classic',
                                          'engines': [large, classic], 'measured': False}
    assert ui_facts.item_engine() == classic
    assert ui_facts.item_engine() is not ui_facts.item_engine()                          # a fresh copy each time
    assert ui_facts.item_engine({'engine': 'banded'}) == large
    assert ui_facts.item_engine({'fallback': 'no_class'})['fallback']['code'] == 'no_class'


def test_the_output_facts_are_the_services_own(tmp_path):
    out = ui_facts.output_info()
    assert out == {'colour': 'srgb', 'converts_profiles': True, 'processing_bits': 8, 'sidecar': True,
                   'name': {'stem_suffix': '_cu{F}x', 'mode_suffix': {'standard': '', 'fast': '_bolt', 'turbo': '_turbo'},
                            'taken': '_{n}'}}
    # the name rule is images.output_candidates' own, for every mode, and a taken name gets _2
    for mode, sfx in out['name']['mode_suffix'].items():
        first = next(images.output_candidates(tmp_path, 'Sample01 view', 4, '.png', suffix=sfx))[0].name
        assert first == 'Sample01 view' + out['name']['stem_suffix'].replace('{F}', '4') + sfx + '.png'
    (tmp_path / 'a_cu2x_bolt.png').write_bytes(b'')
    assert next(images.output_candidates(tmp_path, 'a', 2, '.png', suffix='_bolt'))[0].name == 'a_cu2x_bolt_2.png'
    # sRGB and 8-bit processing, as the service says when it reads an image
    assert 'Upscaling works in 8-bit' in inspect.getsource(images)


@pytest.mark.parametrize('machine', list(MACHINES))
def test_health_facts_add_every_field_of_section_2_2(machine):
    base = {'ok': True, 'engine': {'ready': True, 'workers': [], 'fast': {'available': True}, 'turbo': {'available': False},
                                   'memory': {'requested': 'auto', 'profiles': profiles_of(machine)}}}
    keep = json.loads(json.dumps(base))
    h = ui_facts.health_facts(base, MACHINES[machine]['ram'], CAPS[machine], True)
    assert base == keep                                                                   # the answer given is not changed
    assert h['limits']['ram_class_gb'] == CLASSES[machine]
    assert h['output'] == ui_facts.output_info()
    e = h['engine']
    assert (e['standard'], e['start'], e['arrangement']) == (ui_facts.standard_info(), ui_facts.start_info(True),
                                                             ui_facts.arrangement())
    assert e['fast']['max_mp'] == 9.4 and e['turbo']['max_mp'] == 9.8            # Turbo offered
    assert e['memory']['auto_balanced_max_gb'] == 24
    assert all({'time_factor', 'measured', 'message', 'changes_output'} <= set(p) for p in e['memory']['profiles'])
    assert ui_facts.health_facts(dict(base, engine=dict(base['engine'], fast={'max_mp': 3.0})), 1, 1, False)[
        'engine']['fast']['max_mp'] == 3.0                                                 # a field already there stays


# ------------------------------------------------------------------------------------------------ Runner.health on a stub
class _Settings:
    def __init__(self, machine, out, profile='auto'):
        n = len(MACHINES[machine]['cards'])
        self.machine_ram_gb = MACHINES[machine]['ram']
        self.load_problem = None
        self.values = {'gpus': list(range(n)), 'gpus_chosen': False, 'split': n > 1, 'split_chosen': False,
                       'match_earlier': False, 'faster': False, 'memory_profile': profile, 'detailed_preview': True,
                       'ram_cap_gb': default_ram_cap_gb(self.machine_ram_gb), 'output_dir': str(out), 'notify': True}

    def get(self):
        return dict(self.values)


def health_runner(machine, tmp_path, profile='auto', real=False):
    """A Runner whose __init__ never ran: only what health() reads, with the machine's fake cards (no worker, no engine)."""
    r = Runner.__new__(Runner)
    r.cfg = types.SimpleNamespace(fake_engine=not real, two_card_proof=False, workers_dir=tmp_path / 'workers',
                                  logs_dir=tmp_path / 'logs', state_dir=tmp_path)
    r.mode = 'comfy' if real else 'fake'
    r.fake_gpus = len(MACHINES[machine]['cards'])
    r.fake_vram_free = None
    r.settings = _Settings(machine, tmp_path, profile)
    r.store = types.SimpleNamespace(load_problems=[], save_problem=None, items_where=lambda pred: [])
    r.log = types.SimpleNamespace(warn=lambda *a, **k: None, info=lambda *a, **k: None)
    r._snap_ready, r._snap_lock = threading.Event(), threading.Lock()
    r._snap_ready.set()
    r._snap = {'checked_at': '2026-11-26T19:00:00', 'problems': [], 'output_problem': None, 'output_dir': str(tmp_path)}
    r._lock = threading.RLock()
    r.workers, r.multi, r.ctx, r._held_vram = {}, {}, {}, {}
    r._topology = r.lifecycle = r.port = r.paused = r._fast_files_ok = r._decoder_ok = None
    r.accepting, r.node_pack, r._sleep_held, r._fast_test = True, {}, False, False
    names = '|'.join(name for name, _ in MACHINES[machine]['cards'])
    total = str(MACHINES[machine]['cards'][0][1])
    if real:
        r._gpu_cache = (1.0, [{'index': g, 'name': n, 'mem_total_gb': t, 'mem_free_gb': t}
                              for g, (n, t) in enumerate(MACHINES[machine]['cards'])], None)
    return r, {'CU_FAKE_GPU_NAME': names, 'CU_FAKE_GPU_MEM_GB': total}


@pytest.mark.parametrize('machine', list(MACHINES))
def test_runner_health_sends_the_contract_on_every_machine(machine, tmp_path):
    r, env = health_runner(machine, tmp_path)
    with mock.patch.dict(os.environ, env):
        h = r.health()
    # v6b:integrate-fix: the runner adds what its planner counts for the Large-image engine ('off' with the fake
    # engine and no stand-ins: the processor check is off)
    assert {k: v for k, v in h['limits'].items() if k != 'plans_key'} == ui_facts.limits(MACHINES[machine]['ram'], CAPS[machine])
    assert h['limits']['plans_key'] == 'off'
    assert h['output'] == ui_facts.output_info()
    e = h['engine']
    assert e['standard'] == ui_facts.standard_info() and e['arrangement'] == ui_facts.arrangement()
    assert e['start'] == ui_facts.start_info(True)                         # no engine has started on this state
    assert e['fast']['max_mp'] == 9.4 and e['turbo']['max_mp'] == 9.8            # Turbo offered
    assert e['memory']['auto_balanced_max_gb'] == 24
    assert [p['gpu_name'] for p in e['memory']['profiles']] == [n for n, _ in MACHINES[machine]['cards']]
    small = [p for p in e['memory']['profiles'] if p['changes_output']]
    assert [p['message'] for p in small] == [ui_facts.profile_facts(p)['message'] for p in small]
    assert bool(small) == (machine in ('32gb', '12gbcard'))
    assert h['engine']['ram_cap_gb'] == CAPS[machine]                       # what 5.0.1 already reports stays


def test_runner_health_says_the_first_start_is_over_once_a_card_is_ready(tmp_path):
    r, env = health_runner('64gb', tmp_path)
    worker = types.SimpleNamespace(state='ready', busy=False, gpu=0, problem=None, problem_ref=None,
                                   info=lambda: {'gpu': 0, 'name': FIVE, 'state': 'ready', 'cards': [0]})
    with mock.patch.dict(os.environ, env):
        assert r.health()['engine']['start']['first_start'] is True
        r.workers = {0: worker}
        assert r.health()['engine']['start']['first_start'] is False
        r.workers = {}
        assert r.health()['engine']['start']['first_start'] is False
    assert (tmp_path / 'workers' / ui_facts.START_MARKER).is_file()


# ------------------------------------------------------------------------------------------------ 2.3 /api/inputs scales
def test_scales_for_keeps_its_positional_signature_and_takes_cards_only_by_keyword():
    params = list(inspect.signature(media.scales_for).parameters.values())
    # v6b:memory-port (28 Nov 2026): 5.0.1's memory model and 5.0.2's engine are merged; the figures follow them.
    # v6b:integrate-fix: probe_fn, keyword-only, a size only 5.0.2's processor check could lift (Runner.scale_probe)
    assert [p.name for p in params] == ['w', 'h', 'ram_cap_gb', 'finish_fn', 'vram_note_fn', 'cards', 'probe_fn']
    assert [p.default for p in params[2:]] == [None, None, None, None, None]
    assert params[5].kind is inspect.Parameter.KEYWORD_ONLY and params[6].kind is inspect.Parameter.KEYWORD_ONLY


def test_without_cards_the_answer_is_todays_plus_the_flag_and_warnings():
    """
    other field is what the service sent before."""
    for w, h in [(3840, 2400), (3598, 2399), (4096, 2816), (3000, 2000), (2400, 3000), (3500, 2188), (4000, 2500),
                 (3840, 2160), (2800, 3500)]:
        got = media.scales_for(w, h, 122.2, finish_for('128gb'))
        for f, sc in got.items():
            assert sc['ram_limited'] is False and sc['warnings'] == [], (w, h, f)
            p = media.make_plan(w, h, int(f), 122.2)
            refused = media.ram_refusal(p, 122.2)
            assert sc['ok'] == (p.ok and not refused) and sc['text'] == media.plan_text(
                p, 122.2, media.said_minutes(p.minutes, sc['finish']))
            assert set(sc) == {'ok', 'output_size', 'minutes', 'passes', 'reason', 'suggestions', 'text', 'finish',
                               'ram_limited', 'warnings', 'executor',   # 5.0.2: the engine that runs it
                               'peak_ram_gb'}   # v6b:integrate: the planned peak the estimate spreads by


def test_a_lighter_supersample_is_flagged_and_its_note_is_the_warning():
    """On the 64 GB PC (cap 59.0) 3860 x 2412 at 2x plans a lighter supersample (5.0.1's model: 59.3 GB at supersample 2):
    """
    # v6b:memory-port (28 Nov 2026): 5.0.1's memory model and 5.0.2's engine are merged; the figures follow them.
    sc = media.scales_for(3860, 2412, 59.0, finish_for('64gb'))
    assert sc['2']['ok'] and sc['2']['ram_limited'] is True
    assert sc['2']['text']['notes'] == [LIGHTER]
    assert sc['2']['warnings'] == [{'code': 'ram_limited', 'gpus': [], 'measured': False, 'message': LIGHTER}]
    pc128 = media.scales_for(3860, 2412, 122.2, finish_for('128gb'))
    assert pc128['2']['ok'] and pc128['2']['ram_limited'] is False and pc128['2']['warnings'] == []


def test_a_small_card_warns_on_every_scale_that_runs():
    cards = profiles_of('12gbcard')
    sc = media.scales_for(2048, 2048, 59.0, finish_for('12gbcard'), cards=cards)
    msg = ui_facts.profile_facts(cards[0])['message']
    for f, s in sc.items():
        small = [w for w in s['warnings'] if w['code'] == 'small_card']
        assert small == ([{'code': 'small_card', 'gpus': [0], 'measured': False, 'message': msg}] if s['ok'] else []), f
    assert media.scales_for(2048, 2048, 59.0, cards=profiles_of('64gb'))['2']['warnings'] == []      # a 5090: none


def test_a_32gb_pc_is_refused_every_scale_in_the_planners_words_today():
    """
    (2x of 1200 x 800 at 27.1 GB; 2x of 1200 x 1500 at the lighter setting); every other scale is refused in the planner's
    words with its real figure, and a refused scale carries no warning (4x of a 1.2k image needs about 31 GB
    on the registered model, over the 29.3 GB cap)."""
    # v6b:memory-port (28 Nov 2026): 5.0.1's memory model and 5.0.2's engine are merged; the figures follow them.
    runs = 0
    for w, h in SIZES_32GB:
        for f, s in media.scales_for(w, h, 29.3, finish_for('32gb'), cards=profiles_of('32gb')).items():
            p = media.make_plan(w, h, int(f), 29.3)
            assert s['ok'] == (p.ok and p.peak_ram_gb <= 29.3), (w, h, f)
            runs += s['ok']
            if not s['ok']:
                assert s['reason'] and s['ram_limited'] is False and s['warnings'] == []
    assert runs >= 2
    assert media.scales_for(1200, 800, 29.3)['2']['ok']
    assert media.scales_for(1200, 800, 29.3)['4']['reason'].startswith('This upscale would need about 31 GB of memory')


def test_the_media_library_passes_its_cards_to_the_scales(tmp_path):
    from service.logs import Logger
    lib = media.MediaLibrary(tmp_path / 'media', Logger(tmp_path / 'logs', tmp_path / 'jobs', echo=False))
    assert lib.cards_fn is None
    rec = {'id': 'm000000000001', 'name': 'a.png', 'path': 'x', 'width': 2048, 'height': 2048, 'format': 'PNG',
           'bit_depth': 8, 'alpha': False, 'icc': 'srgb', 'exif': False, 'notes': [], 'sha256': 'ab', 'added': 'now'}
    assert lib.preview(rec)['scales']['2']['warnings'] == []
    lib.cards_fn = lambda: profiles_of('12gbcard')
    assert [w['code'] for w in lib.preview(rec)['scales']['2']['warnings']] == ['small_card']


def test_the_runner_wires_the_cards_hook_beside_the_other_media_hooks():
    src = inspect.getsource(Runner.__init__)
    assert "self.media.cards_fn = lambda: self.memory_info()['profiles']" in src


# ------------------------------------------------------------------------------------------------ 2.3 /api/estimate
class _V6Stub:
    """tests/test_v6_screens.py's _Stub, as it is (2.1 rule 5 pins that Runner.estimate still runs on it): only media.get,
    settings.get(), fast_info() and finish_info()."""
    def __init__(self, sizes):
        self._eo = engine_options
        self.sizes = {"m%012d" % i: s for i, s in enumerate(sizes)}
        self.media = self
        self.settings = self

    def get(self, key=None):
        if key is None:
            return {"ram_cap_gb": 122.2, "gpus": [0, 1]}
        w, h = self.sizes[key]
        return {"width": w, "height": h}

    def fast_info(self):
        return {"available": True, "reason": None, "message": None}

    def turbo_info(self):
        # Turbo is offered, so the estimate has its row too; the service's own answer, file read
        return engine_options.turbo_info(True)

    def finish_info(self, minutes, plan=None):
        return self._eo.finish_info(minutes, False, True, plan=plan, cards={"standard": 2, "fast": 1})

    def estimate(self, body):
        return Runner.estimate(self, body)


class _MachineStub(_V6Stub):
    """The same with a machine: its cap, its cards and their memory profiles (memory_info)."""
    def __init__(self, sizes, machine, profile='auto'):
        super().__init__(sizes)
        self.machine, self.profile = machine, profile

    def get(self, key=None):
        if key is None:
            return {"ram_cap_gb": CAPS[self.machine], "gpus": list(range(len(MACHINES[self.machine]['cards'])))}
        return super().get(key)

    def finish_info(self, minutes, plan=None):
        return finish_for(self.machine)(minutes, plan)

    def memory_info(self):
        return {'requested': self.profile, 'profiles': profiles_of(self.machine, self.profile), 'system': None}


def ask(stub, n, scale=2, **settings):
    return stub.estimate({'media_ids': ['m%012d' % i for i in range(n)], 'settings': dict(scale=scale, **settings)})


SIZES = [(3840, 2400), (3000, 2000), (2800, 3500), (2048, 2048)]


def test_the_estimate_still_runs_on_the_v6_screens_stub_and_says_it_is_not_measured_there():
    got = ask(_V6Stub(SIZES), 4)
    for m in ('standard', 'fast', 'turbo'):
        assert got['modes'][m]['measured'] is False and got['modes'][m]['warnings'] == [], m
    # Turbo is offered, so its row is available with its own time
    assert got['modes']['standard']['minutes'] is not None and got['modes']['turbo']['available'] is True
    assert set(got) == {'scale', 'images', 'cards', 'modes', 'basis'}                       # the request and top level as before


def test_the_estimates_times_rest_on_measured_factors_only_on_the_measured_cards():
    assert ask(_MachineStub(SIZES, '128gb'), 4)['modes']['standard']['measured'] is True
    assert ask(_MachineStub(SIZES, '128gb'), 4)['modes']['fast']['measured'] is True
    assert ask(_MachineStub(SIZES, '64gb'), 2)['modes']['standard']['measured'] is True
    assert ask(_MachineStub(SIZES, '12gbcard'), 4)['modes']['standard']['measured'] is False
    assert ask(_MachineStub(SIZES, '64gb', 'balanced'), 2)['modes']['standard']['measured'] is False
    assert ask(_MachineStub(SIZES, '128gb'), 4)['modes']['turbo']['measured'] is False
    with mock.patch.object(build_channel, 'CHANNEL', 'dev'), mock.patch.dict(os.environ, {'CU_SPEED_PORT': '1'}):  # not shipped
        assert ask(_MachineStub(SIZES, '128gb'), 4)['modes']['standard']['measured'] is False


def test_each_modes_warnings_are_the_union_of_its_images_scale_warnings():
    stub = _MachineStub(SIZES, '64gb')
    got = ask(stub, 4)['modes']
    # v6b:memory-port (28 Nov 2026): 5.0.1's memory model and 5.0.2's engine are merged; the figures follow them.
    # on 5.0.1's model 3840 x 2400 runs at supersample 2 on 64 GB (58.7 GB), so Bolt takes it; 2800 x 3500 renders at 1.5
    # for the render cap (not for memory: no flag), so Bolt refuses it for its size
    assert got['standard']['warnings'] == []
    assert got['fast']['warnings'] == []
    assert [r['media_id'] for r in got['fast']['refused']] == ['m000000000002']
    assert [r['reason'] for r in got['fast']['refused']] == [engine_options.FAST_REFUSALS['size']]
    per_image = [media.scales_for(w, h, 59.0, cards=profiles_of('64gb'))['2']['warnings'] for w, h in SIZES]
    assert got['standard']['warnings'] == ui_facts.merge_warnings(per_image)
    small = ask(_MachineStub(SIZES, '12gbcard'), 4)['modes']
    msg = ui_facts.profile_facts(profiles_of('12gbcard')[0])['message']
    for m in ('standard', 'fast'):
        assert {'code': 'small_card', 'gpus': [0], 'measured': False, 'message': msg} in small[m]['warnings'], m
        assert sum(1 for w in small[m]['warnings'] if w['code'] == 'small_card') == 1         # once, not per image


def test_on_a_32gb_pc_every_image_is_refused_with_no_figure():
    # v6b:memory-port (28 Nov 2026): 5.0.1's memory model and 5.0.2's engine are merged; the figures follow them.
    # at 4x every image of the list is refused on a 32 GB PC, with the planner's real figure
    got = ask(_MachineStub(SIZES_32GB, '32gb'), len(SIZES_32GB), 4)['modes']
    for m in ('standard', 'fast'):
        assert got[m]['minutes'] is None and got[m]['images'] == 0 and got[m]['measured'] is False
        assert got[m]['warnings'] == [] and len(got[m]['refused']) == len(SIZES_32GB)
    assert got['standard']['refused'][0]['reason'].startswith('This upscale would need about 31 GB of memory')


# ------------------------------------------------------------------------------------------------ 2.3 job items and live
def test_job_items_name_the_engine_and_keep_the_plans_flag():
    assert "'engine': ui_facts.item_engine(plan)" in inspect.getsource(Runner.create_job)    # the engine its plan runs on
    d = media.make_plan(3860, 2412, 2, 59.0).to_dict()
    assert d['ram_limited'] is True                                         # the stored plan keeps it when true
    assert media.make_plan(3860, 2412, 2, 122.2).to_dict()['ram_limited'] is False   # 5.0.1's dict: always stored


def test_pass_starts_are_where_the_runner_counts_each_pass_from():
    one = media.make_plan(3000, 2000, 2).to_dict()
    assert ui_facts.pass_starts(one) == [0.0]
    two = media.make_plan(3000, 2000, 4).to_dict()
    m = [s['minutes'] for s in two['stages']]
    assert ui_facts.pass_starts(two) == [0.0, round(m[0] / sum(m) * 0.99, 4)]
    assert ui_facts.pass_starts(media.make_plan(3000, 2000, 8)) == ui_facts.pass_starts(
        media.make_plan(3000, 2000, 8).to_dict())
    assert ui_facts.pass_starts(None) == []
    assert "'pass_starts': ui_facts.pass_starts(it.get('plan'))" in inspect.getsource(Runner.live_summary)


# ------------------------------------------------------------------------------------------------ 2.4 Halo Reduction (beta)
REQS = [{}, {'preset': 'Strong', 'scale': 4}, {'preset': 'Light', 'custom': True, 'creativity': 20, 'seed': '7',
                                              'protect': ['people'], 'output_format': 'tiff16', 'prompt': 'stone'},
        {'mode': 'fast', 'quick_protect': 'architecture_only_people_vegetation'}]


def test_not_listed_the_setting_is_refused_by_name_as_today():
    with pytest.raises(controls.ControlError) as e:
        controls.resolve({'halo_reduction': True})
    assert str(e.value) == 'These settings are not recognised: halo_reduction.'
    assert plain_control_error(e.value) == 'These settings are not recognised: halo_reduction.'
    with pytest.raises(controls.ControlError):
        controls.resolve({'halo_reduction': False})


def test_listed_it_is_echoed_when_on_and_absent_when_off_and_no_parameter_changes():
    """v6b:memory-port (28 Nov 2026): the setting is 5.0.2's (service/runner.resolve_settings; controls.resolve is 5.0.1's,
    frozen). Off or absent gives 5.0.1's params and record exactly; on adds halo_reduction to the params and the record,
    which the planner carries to the last pass. Not listed, it is refused by name (the test above)."""
    from service.runner import HALO_SETTING_ERROR, resolve_settings
    for req in REQS:
        p0, e0 = controls.resolve(req)
        p_off, e_off = resolve_settings(dict(req, halo_reduction=False), halo=True)
        p_on, e_on = resolve_settings(dict(req, halo_reduction=True), halo=True)
        p_none, e_none = resolve_settings(req, halo=True)
        same = lambda a, b: json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
        assert same(e_off, e0) and same(e_none, e0) and 'halo_reduction' not in e_off
        assert e_on['halo_reduction'] is True and e_on['engine']['halo_reduction'] is True
        assert same({k: v for k, v in e_on.items() if k not in ('halo_reduction', 'engine')},
                    {k: v for k, v in e0.items() if k != 'engine'})
        assert same(p_off, p0) and same(p_none, p0) and same(p_on, dict(p0, halo_reduction=True))
        with pytest.raises(controls.ControlError):
            resolve_settings(dict(req, halo_reduction=True), halo=False)          # not listed: refused by name
    with pytest.raises(controls.ControlError) as e:
        resolve_settings({'halo_reduction': 'yes'}, halo=True)
    assert plain_control_error(e.value) == HALO_SETTING_ERROR


def test_the_controls_document_is_unchanged():
    d = controls.describe()
    assert 'halo_reduction' not in d and 'halo_reduction' not in json.dumps(d)


def test_the_real_engine_never_lists_it_and_the_fake_only_with_its_switch():
    """
    CU_FAKE_HALO when it is set (0: a service without the option) and the ruling when it is not."""
    from tests.proof_grant import no_rulings
    real = types.SimpleNamespace(cfg=types.SimpleNamespace(fake_engine=False))
    fake = types.SimpleNamespace(cfg=types.SimpleNamespace(fake_engine=True))
    doc = naming.controls_doc(controls.describe())
    listed = dict(doc, halo_reduction={'key': 'halo_reduction', 'label': 'Halo Reduction (beta)', 'default': False,
                                       'caveat_from_factor': 4})
    with no_rulings():
        with mock.patch.dict(os.environ, {'CU_FAKE_HALO': '1'}):
            assert ui_facts.halo_listed(real) is False and ui_facts.halo_listed(None) is False
            assert ui_facts.controls_answer(doc, real) == doc
            assert ui_facts.halo_listed(fake) is True
            assert ui_facts.controls_answer(doc, fake) == listed
        with mock.patch.dict(os.environ, {'CU_FAKE_HALO': ''}):
            assert ui_facts.halo_listed(fake) is False and ui_facts.controls_answer(doc, fake) == doc
    assert engine_options.HALO_REDUCTION_PORTED is True
    with mock.patch.object(build_channel, 'CHANNEL', 'release'):
        for env in ('', '0', '1'):
            with mock.patch.dict(os.environ, {'CU_FAKE_HALO': env}):
                assert ui_facts.halo_listed(real) is True and ui_facts.halo_listed(None) is True
                assert ui_facts.controls_answer(doc, real)['halo_reduction'] == listed['halo_reduction']
                assert ui_facts.halo_listed(fake) is (env != '0')
        with mock.patch.dict(os.environ, {'CU_FAKE_HALO': '0'}):
            assert 'halo_reduction' not in ui_facts.controls_answer(doc, fake)


def test_the_estimate_accepts_it_only_where_it_is_listed():
    from tests.proof_grant import no_rulings
    stub = _V6Stub(SIZES)
    body = {'media_ids': ['m%012d' % 0], 'settings': {'scale': 2, 'halo_reduction': True}}
    with mock.patch.dict(os.environ, {'CU_FAKE_HALO': '1'}), no_rulings():
        with pytest.raises(ApiError) as e:
            stub.estimate(json.loads(json.dumps(body)))                       # the stub is no fake engine
        assert (e.value.code, e.value.message) == ('bad_settings', 'These settings are not recognised: halo_reduction.')
        stub.cfg = types.SimpleNamespace(fake_engine=False)                 # a real engine with the switch set
        with pytest.raises(ApiError):
            stub.estimate(json.loads(json.dumps(body)))
        stub.cfg = types.SimpleNamespace(fake_engine=True)
        got = stub.estimate(json.loads(json.dumps(body)))
        # v6 (v6b:memory-port): the Classic engine's last pass runs the clamp too, so its time is said (planner.with_halo)
        assert got['modes']['standard']['minutes'] > ask(_V6Stub(SIZES), 1)['modes']['standard']['minutes']


def test_every_resolve_of_a_request_follows_the_listing():
    """The service resolves a request where it is accepted (a new job, new settings, a requeue, an estimate) and again where
    the stored request runs (_run_item) and where its recipe file is written (_sidecar): every one of them follows the same
    listing, so a request accepted while listed never runs while its record says something else."""
    # v6b:memory-port (28 Nov 2026): a request is resolved by 5.0.2's resolve_settings (Halo Reduction taken out of
    # 5.0.1's frozen controls.resolve), and every call follows the listing. controls.resolve itself is called only for the
    # protected-area preview's request (protect areas only) and for fixed settings dicts that never carry the option.
    src = inspect.getsource(Runner)
    calls = [ln.strip() for ln in src.splitlines() if 'resolve_settings(' in ln]
    user = [c for c in calls if 'halo=ui_facts.halo_listed(self)' in c]
    assert len(user) >= 7 and user == calls, calls
    bare = [ln.strip() for ln in src.splitlines() if 'controls.resolve(' in ln]
    assert 'params, eff = controls.resolve(req)' in bare, bare               # mask_preview: protect areas only
    assert all(c == 'params, eff = controls.resolve(req)' or 'controls.resolve({' in c for c in bare), bare
