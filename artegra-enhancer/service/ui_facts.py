"""The facts the v6 window reads from the service (the early interface lane's contract).

The window takes every limit, estimate, time, warning and refusal from the service, so the engine and memory port (5.0.1's
memory fix and the 5.0.2 core engine) change these numbers, never the screens. Each fact is a function of plain data (the
computer's RAM, the memory cap, the cards' memory profiles, a plan), so the runner's hooks are one line each and the port
carries them over by calling the same functions. A figure that is not measured on this build says so: `measured` False
and a `note` (rule 2.1.4); a sentence a person may read names no figure that was not measured.

Nothing here changes a plan, a graph or a prompt: the facts are reported beside what the service already does."""

import math
import os
import threading
import time
from pathlib import Path

from engine import controls, planner
from service import engine_options
from service.util import atomic_write_json, now_iso

# The contract's sentences, verbatim: every capture wrapper and fixture builder uses them as they are,
# with only the card number and size changed, so the packages' pictures agree.
LIMITS_NOTE = 'Planner estimates; limits on 32 GB PCs are not measured yet.'
START_NOTE = "The Beta's stated first start; not measured on this build."
SMALL_CARD_MESSAGE = ('GPU {n} has {gb} GB of graphics memory, so it works in smaller pieces. Results can differ slightly '
                      'and take longer. The time is not measured on such cards yet.')
# A card above Auto's limit that the person set to the memory-saving profile (Preferences > Graphics, Balanced): the card's
# size is not the reason, so the sentence says what is.
CHOSEN_PROFILE_MESSAGE = ('GPU {n} is set to save graphics memory, so it works in smaller pieces. Results can differ slightly '
                          'and take longer. The time is not measured with this setting yet.')

FIRST_START_S = 180          # the Beta's stated first start ("The first start takes about 3 min."), not measured on this build
RAM_CLASSES_GB = (16, 32, 48, 64, 96, 128)
# memory_policy.choose_profile: Auto runs the Balanced profile on cards of up to 24 GiB (tests pin the two together)
AUTO_BALANCED_MAX_GB = 24
# The cards the shipped time factors (engine_options ETA_STACK and the split factors, the Fast recipe's eta_factor) were
# measured on: the Beta's runs on the 128 GB PC and the test PCs, with the original memory settings ('reference').
MEASURED_CARDS = ('NVIDIA GeForce RTX 5090',)
CLASSIC_ENGINE = {'id': 'classic', 'label': 'Classic engine'}
LARGE_IMAGE_ENGINE = {'id': 'large-image', 'label': 'Large-image engine'}       # 5.0.2's second engine (service/naming.py)
# The names results are written under (service/images.py output_candidates; runner._encode_publish's suffix for Bolt)
NAME_RULE = {'stem_suffix': '_cu{F}x', 'mode_suffix': {'standard': '', 'fast': '_bolt', 'turbo': '_turbo'}, 'taken': '_{n}'}
# chooses its short cell word and its recoveries by this code and shows the service's own sentence, never a rule of its own
# over the sentence's words. A closed set, one per kind of recovery:
#   gpu_oom            the graphics card ran out of memory (less memory, one card, a smaller upscale)
#   ram_oom            the computer's memory (system RAM) ran out (a smaller upscale, close other programs)
#   disk_full          the app's work folder has too little free space for the work files
#   output_unwritable  the result could not be written in the output folder
#   work_folder        the app's work folder could not be read or checked, or its work files are missing
#   too_large          a pass is larger than the engine can take (a smaller upscale)
#   mode_unavailable   the mode the image asked for cannot make it (Bolt not available, or the image too large for Bolt)
#   engine             the engine stopped, closed, stalled, ran too long or gave a wrong result
#   internal           an unexpected error inside the service
FAILURE_CODES = ('gpu_oom', 'ram_oom', 'disk_full', 'output_unwritable', 'work_folder', 'too_large', 'mode_unavailable',
                 'engine', 'internal')
# each ItemFailure event the runner raises, by its code (tests/test_early_fix.py test_every_failure_the_runner_raises_has_a_code reads every raise site against it)
FAILURE_EVENT_CODES = {
    'fast_unavailable': 'mode_unavailable', 'turbo_unavailable': 'mode_unavailable', 'disk_full': 'disk_full', 'disk_check_failed': 'work_folder',
    'work_missing': 'work_folder', 'output_name': 'output_unwritable', 'prompt_too_large': 'too_large',
    'prompt_rejected': 'engine', 'worker_crashed': 'engine', 'worker_unreachable': 'engine', 'engine_error': 'engine',
    'stall': 'engine', 'deadline': 'engine', 'output_missing': 'engine', 'final_missing': 'engine', 'final_size': 'engine',
    'stage_input_size': 'engine', 'stage_output_size': 'engine', 'graph_size_mismatch': 'engine',
    'halo_plan_invalid': 'engine',
    # 5.0.2's Large-image failures (service/runner.py, service/banded_runner.py; v6b:memory-port, 28 Nov 2026)
    'vram_refused': 'too_large', 'banded_restart_memory': 'ram_oom', 'banded_pack_invalid': 'engine',
    'banded_classes_missing': 'engine', 'banded_restart_failed': 'engine', 'bxf_table_gone': 'engine',
    'stage_output_plane': 'engine', 'banded_plan_unbuildable': 'engine',
}


def crash_at_memory_limit(limit_bytes, peak_at_start, peak_bytes):
    """Whether an engine that closed during a pass closed at its memory limit (v6b:integrate-fix), from the facts of
    its own Windows Job: its JobMemoryLimit, and its PeakJobMemoryUsed when the pass began and when the engine closed. True
    when this pass raised the peak (the peak counts the engine's whole life, so a peak an earlier image reached is not
    this pass's) to within the limit's headroom (1 GiB, or 5 % of the limit when that is more) or past it. On a 32 GB PC's
    cap, the integration's W5 walk (29.3 GiB, a Redux 2x of 1920 x 1080) closed with exit code 3221225477 in its first
    pass after a peak of 33,928,286,208 bytes over a limit of 31,460,635,443: the window said an engine failure with that
    code, whose only recovery, Try again, repeats it. Unknown facts are never a memory failure."""
    if not limit_bytes or peak_bytes is None:
        return False
    limit, peak = float(limit_bytes), float(peak_bytes)
    if peak_at_start is not None and peak <= float(peak_at_start):
        return False
    return peak >= limit - max(float(1 << 30), 0.05 * limit)


def failure_code(event, code=None):
    """The error.code of a failure raised with `event` (an explicit `code` wins: the engine's own error is classified by its
    message, runner._engine_error)."""
    if code in FAILURE_CODES:
        return code
    return FAILURE_EVENT_CODES.get(event, 'engine')


# A successful engine start is recorded here, in the state's workers folder (the uninstaller removes that folder whole)
START_MARKER = 'engine-started.json'
HALO_LABEL = 'Halo Reduction (beta)'

# state folder -> when its earlier records were last read in this process and held no engine start: they are read again
# only after START_RECHECK_S, so a /health poll never reads the job records and logs each time
_START_CHECKED = {}
START_RECHECK_S = 30.0


# ------------------------------------------------------------------------------------------------ /health limits
def ram_class_gb(ram_gb):
    """The nominal RAM class (16, 32, 48, 64, 96 or 128 GB) nearest at or above `ram_gb`; None when it is unknown or above
    128 GB."""
    try:
        v = float(ram_gb)
    except (TypeError, ValueError):
        return None
    if not v > 0:
        return None
    return next((c for c in RAM_CLASSES_GB if v <= c + 1e-9), None)


def limits(ram_gb, ram_cap_gb, state=None, wait=True):
    """/health limits: the largest output and the longest side this computer can be asked for, this computer's RAM, the
    memory cap in force and its class. The output is the largest one the planner accepts on this computer now
    (largest_output: the Redux plan /api/inputs answers, at this memory cap, with the Large-image finish table the runner
    has, `state` in banded_plan.table_state()'s form; None reads it now), floored to a whole MP so the import page's
    rounded figure is never more than a plan it accepts. Once a finish table applies on a 48, 64 or 128 GB PC that is the
    machine class's proven size (banded_plan.class_limit_mp, never less than a class with less memory);
    before it (a PC whose processor the app has not measured yet), what the Classic engine and the
    Large-image engine's whole finish take there (v6b:integrate-check: the class figure was said beside a 4x the same
    PC refused). `witness` is that accepted image ([width, height, scale]); `finish_table` the table the figure counts
    ('none' while none applies). wait False (the service's /health, read every second): a figure not worked out yet for this
    cap and table is worked out in the background, and until then the figure without a table stands (worked out at once;
    a table only adds sizes), with `figure_pending` True. Each image's own answer (/api/inputs scales[s].ok) still
    decides. The longest side is the Large-image engine's on a machine class it serves, else the Classic engine's. The
    planner's memory figures are upper bounds of peaks measured on 64 GB and 128 GB computers: not measured on 32 GB PCs
    (`measured` False)."""
    from engine import banded_plan
    ram = None if ram_gb is None else round(float(ram_gb), 2)
    cap = None if ram_cap_gb is None else float(ram_cap_gb)
    mclass = banded_plan.machine_class(cap)
    side = int(banded_plan.BANDED_MAX_SIDE) if mclass is not None else int(planner.MAX_SIDE)
    state = banded_plan.table_state() if state is None else tuple(state)
    pending = False
    if cap is None:                      # no memory cap: 5.0.1's plan alone, up to its stage cap
        out_mp, witness = float(planner.STAGE_OUTPUT_CAP_MP), None
    else:
        # with no table the figure is worked out at once (well under a second); with one, in the background
        got = largest_output(cap, state) if wait or state[0] != 'bxf' else largest_output_soon(cap, state)
        if got is None:                  # being worked out: the figure without a table meanwhile
            pending, state = True, NO_TABLE
            got = largest_output(cap, state)
        mp, witness = got
        out_mp = float(math.floor(mp + 1e-9))
    return {'max_output_mp': out_mp, 'max_side_px': side, 'ram_gb': ram,
            'ram_cap_gb': cap, 'ram_class_gb': ram_class_gb(ram), 'measured': False, 'note': LIMITS_NOTE,
            'witness': list(witness) if witness else None, 'finish_table': finish_table_word(state), 'figure_pending': pending}


def finish_table_word(state):
    """The finish table a plan made with `state` counts: its source ('committed', 'local', 'committed+local', 'override'
    for the tests' and the proof's override, 'probe' for the processor check's best case), or 'none' at tier 3."""
    tier, _table, source = state
    return str(source or 'override') if tier == 'bxf' else 'none'


# (v6b:integrate-fix): the largest output the planner accepts at a memory cap and a finish-table state. Each shape
# (width:height, both ways) and scale is searched from the class's ceiling down in LIMIT_STEP steps, then halved to the
# whole pixel; every figure is an image the planner accepted, so it is never more than one (a lower bound where a shape
# the search does not try would take more). The Large-image engine's proven sizes are all 4:5 portraits (13,056 x 16,320
# at 8x on the 64 GB PC, 11,200 x 14,000 at 4x on the 48 GB PC, 10,240 x 12,800 at 8x on the 128 GB PC), so the 4:5
# lattice reaches each class's figure exactly. Cached per cap and table: /health is read every second.
LIMIT_SHAPES = ((4, 5), (5, 4), (1, 1), (4, 3), (3, 4), (3, 2), (2, 3), (8, 5), (5, 8), (16, 9), (9, 16), (2, 1), (1, 2))
LIMIT_STEP = 0.96
NO_TABLE = ('tier3', None, None)
_LARGEST = {}
_LARGEST_LOCK = threading.Lock()
_LARGEST_WORK = {}                      # key -> the thread working it out (largest_output_soon)


def _largest_key(cap, state):
    """The cache key of a figure: the cap, the table (its tier, source and object) and the proven sizes it is planned with
    (banded_plan.BANDED_PROVEN_MP, which the release step sets and tests patch)."""
    from engine import banded_plan
    return (round(float(cap), 3), state[0], state[2], id(state[1]), tuple(sorted(banded_plan.BANDED_PROVEN_MP.items())))


def accepts(width, height, factor, cap, state):
    """True when the planner takes this image at this scale here: 5.0.1's plan within the memory cap, else the Large-image
    engine's plan with the finish-table state `state` (planner.plan_502's rule; REPLACE and the speed port never refuse a
    plan it accepts: engine/executor.replace falls back, planner.mark_speed marks only what fits), within the cap
    (media.ram_refusal). The Redux plan, without Halo Reduction (beta), as /api/inputs scales answer it."""
    from engine import banded_plan
    cap = float(cap)
    p = planner.with_times(planner.plan_501(int(width), int(height), int(factor), ram_cap_gb=cap))
    if p.ok and p.peak_ram_gb <= cap:
        return True
    q = banded_plan.plan_banded(int(width), int(height), int(factor), cap, classic=p, _state=tuple(state))
    return bool(q.ok) and q.peak_ram_gb <= cap


def largest_output(cap, state=None):
    """(MP, (width, height, scale)) of the largest output the planner accepts at memory cap `cap` with finish-table state
    `state` (banded_plan.table_state()'s form; None: now), or (0.0, None) when it accepts none."""
    from engine import banded_plan
    cap = float(cap)
    state = banded_plan.table_state() if state is None else tuple(state)
    key = _largest_key(cap, state)
    with _LARGEST_LOCK:
        hit = _LARGEST.get(key)
        if hit is not None and hit[0] is state[1]:
            return hit[1]
    mclass = banded_plan.machine_class(cap)
    top = max(float(planner.STAGE_OUTPUT_CAP_MP), float(banded_plan.class_limit_mp(mclass)) if mclass else 0.0)
    best = (0.0, None)
    for a, b in LIMIT_SHAPES:
        for f in sorted(controls.SCALES, reverse=True):
            if math.floor(best[0] + 1e-9) >= math.floor(top + 1e-9):
                break                                 # the ceiling's whole MP: no larger figure is said on this computer
            k_top = int(math.floor(math.sqrt(top * 1e6 / (a * b)) / f))
            k_top = min(k_top, int(banded_plan.BANDED_MAX_SIDE // (max(a, b) * f)))
            k_min = int(math.ceil(planner.MIN_SIDE / min(a, b)))
            if best[1] is not None:                   # only a size that says a larger whole MP is worth the search
                k_min = max(k_min, int(math.ceil(math.sqrt((math.floor(best[0] + 1e-9) + 1) * 1e6 / (a * b)) / f)))
                if k_min > k_top or not accepts(a * k_min, b * k_min, f, cap, state):
                    continue
            if k_top < k_min:
                continue
            lo, hi, k = None, k_top + 1, k_top
            while k >= k_min:                         # down from the ceiling to the first size it takes
                if accepts(a * k, b * k, f, cap, state):
                    lo = k
                    break
                hi, k = k, max(k_min, min(k - 1, int(math.floor(k * LIMIT_STEP))))
                if hi == k_min:
                    break
            if lo is None:
                if best[1] is None or hi != k_min:
                    continue
                lo = k_min                            # k_min itself was accepted above
            while hi - lo > 1:                        # then up to the whole pixel
                mid = (lo + hi) // 2
                if accepts(a * mid, b * mid, f, cap, state):
                    lo = mid
                else:
                    hi = mid
            mp = (a * lo) * (b * lo) * f * f / 1e6
            if mp > best[0]:
                best = (mp, (a * lo, b * lo, f))
    with _LARGEST_LOCK:
        _LARGEST[key] = (state[1], best)
    return best


def largest_output_soon(cap, state):
    """largest_output's answer when it is known for this cap and table, else None, with it being worked out in a thread of
    its own (one per cap and table; with a finish table that applies it can take seconds, and /health never waits)."""
    key = _largest_key(cap, state)
    with _LARGEST_LOCK:
        hit = _LARGEST.get(key)
        if hit is not None and hit[0] is state[1]:
            return hit[1]
        t = _LARGEST_WORK.get(key)
        if t is None or not t.is_alive():
            def work():
                try:
                    largest_output(cap, state)
                finally:
                    with _LARGEST_LOCK:
                        _LARGEST_WORK.pop(key, None)
            t = threading.Thread(target=work, name='largest-output', daemon=True)
            _LARGEST_WORK[key] = t
            t.start()
    return None


# ------------------------------------------------------------------------------------------------ /health engine
def standard_info():
    """/health engine.standard: Redux's Looks and scales (engine/controls.py)."""
    return {'available': True, 'reason': None, 'looks': list(controls.PRESET_ORDER), 'max_factor': max(controls.SCALES),
            'scales': list(controls.SCALES)}


def start_info(first_start):
    """/health engine.start: whether the engine has never started on this state, and the Beta's stated first start."""
    return {'first_start': bool(first_start), 'first_start_s': FIRST_START_S, 'measured': False, 'note': START_NOTE}


def arrangement():
    """/health engine.arrangement (v6 with 5.0.2's engine). 'two' while v6 keeps 5.0.2's arrangement:
    the Classic engine runs every plan 5.0.1 makes and the Large-image engine only what it refuses on this computer.
    'replace' once v6's proof turns engine_options.bes_every_plan_on on: the
    Large-image engine runs every plan it can run here and the classic executor the rest. Each job item names the engine
    that runs it (item_engine)."""
    from service import engine_options
    if engine_options.bes_every_plan_on():
        return {'kind': 'replace', 'default_engine': LARGE_IMAGE_ENGINE['id'], 'fallback_engine': CLASSIC_ENGINE['id'],
                'engines': [dict(LARGE_IMAGE_ENGINE), dict(CLASSIC_ENGINE)], 'measured': False}
    return {'kind': 'two', 'default_engine': CLASSIC_ENGINE['id'], 'engines': [dict(CLASSIC_ENGINE), dict(LARGE_IMAGE_ENGINE)],
            'measured': False}


def item_engine(plan=None):
    """`engine` of a job's item: the engine its plan runs on (service/naming.engine_of; a plan without `engine` is the
    Classic engine's), with the reason when the classic executor runs a plan the Large-image engine could not take
    (engine/executor.py `fallback`)."""
    from service import naming
    if plan is not None and naming.engine_of(plan) == naming.LARGE_IMAGE:
        return dict(LARGE_IMAGE_ENGINE)
    out = dict(CLASSIC_ENGINE)
    why = (plan.get('fallback') if isinstance(plan, dict) else getattr(plan, 'fallback', None)) if plan is not None else None
    if why:
        from engine import executor
        out['fallback'] = {'code': why, 'text': executor.FALLBACKS.get(why, '')}
    return out


def output_info():
    """/health output: results are sRGB (an embedded profile is converted, service/images.py _to_srgb), the engine works in
    8-bit (16-bit sources are reduced; 16-bit files keep the 8-bit result), each result has its recipe file beside it, and
    the names follow NAME_RULE."""
    return {'colour': 'srgb', 'converts_profiles': True, 'processing_bits': 8, 'sidecar': True,
            'name': {'stem_suffix': NAME_RULE['stem_suffix'], 'mode_suffix': dict(NAME_RULE['mode_suffix']),
                     'taken': NAME_RULE['taken']}}


def _gb_words(total):
    return f'{float(total):.0f}'


def profile_facts(profile):
    """What /health adds to one card's memory profile (engine.memory.profiles[i]): `time_factor` (its time against the
    measured cards: 1.0 on a measured card with the original settings, else None, not measured), `measured`, and
    `message`, set only when the profile's own `changes_output` is true (the one flag: no second one is added)."""
    p = profile or {}
    measured = p.get('name') == 'reference' and str(p.get('gpu_name') or '').strip() in MEASURED_CARDS
    message = None
    if p.get('changes_output'):
        n = int(p.get('gpu') or 0) + 1
        total = p.get('total_vram_gb')
        try:
            small = total is not None and 0 < float(total) <= AUTO_BALANCED_MAX_GB
        except (TypeError, ValueError):
            small = False
        message = (SMALL_CARD_MESSAGE.format(n=n, gb=_gb_words(total)) if small else CHOSEN_PROFILE_MESSAGE.format(n=n))
    return {'time_factor': 1.0 if measured else None, 'measured': bool(measured), 'message': message}


def memory_facts(memory):
    """/health engine.memory with Auto's card limit and each profile's facts (profile_facts)."""
    m = dict(memory or {})
    m['auto_balanced_max_gb'] = AUTO_BALANCED_MAX_GB
    m['profiles'] = [dict(p, **profile_facts(p)) for p in (m.get('profiles') or [])]
    return m


def health_facts(health, ram_gb, ram_cap_gb, first_start):
    """A copy of a /health answer with the contract's additions (2.2): limits, output, and under engine the standard mode,
    the start, the arrangement, the memory facts and the Bolt and Turbo size figures. Fields already present stay as they
    are."""
    h = dict(health)
    h['limits'] = limits(ram_gb, ram_cap_gb, wait=False)
    h['output'] = output_info()
    e = dict(h.get('engine') or {})
    e['standard'] = standard_info()
    e['start'] = start_info(first_start)
    e['arrangement'] = arrangement()
    e['memory'] = memory_facts(e.get('memory'))
    if isinstance(e.get('fast'), dict):
        e['fast'] = dict(e['fast'])
        e['fast'].setdefault('max_mp', engine_options.fast_max_mp())
        if engine_options.fast_max_mp_4x() is not None:           # v6 Bolt 4x, only while it runs (no key before)
            e['fast'].setdefault('max_mp_4x', engine_options.fast_max_mp_4x())
    if isinstance(e.get('turbo'), dict):
        e['turbo'] = dict(e['turbo'])
        e['turbo'].setdefault('max_mp', engine_options.turbo_max_mp())
    h['engine'] = e
    return h


def with_health_facts(runner, health):
    """runner.health's hook: health_facts with the runner's RAM, cap and engine-start record."""
    settings = getattr(runner, 'settings', None)
    ram = getattr(settings, 'machine_ram_gb', None)
    if callable(ram):
        ram = ram()
    try:
        cap = settings.get()['ram_cap_gb']
    except (AttributeError, KeyError, TypeError):
        cap = None
    workers = ((health or {}).get('engine') or {}).get('workers') or []
    h = health_facts(health, ram, cap, first_start_of(runner, workers))
    # what the planner counts for the Large-image engine now: the window reads /api/inputs again when it changes
    key = getattr(runner, 'plans_key', None)
    if callable(key):
        h['limits'] = dict(h['limits'], plans_key=key())
    return h


# ------------------------------------------------------------------------------------------------ the first start
def first_start(workers_dir, workers, earlier_start=None, log=None):
    """True while this state has no successful engine start recorded. A card whose engine is ready (idle or working) now
    is one: the record is written then (START_MARKER in the state's workers folder). With no record, earlier_start() is
    asked (a Beta state upgraded to this build: a finished image, or a worker_ready line in the app's logs), at most once
    every START_RECHECK_S per state folder, and a yes is written too. A record that cannot be written is logged and never
    raised."""
    marker = Path(workers_dir) / START_MARKER
    if marker.is_file():
        return False
    ready = any((w or {}).get('state') in ('idle', 'working') for w in workers or [])
    how = 'ready' if ready else None
    key = str(marker).lower()
    last = _START_CHECKED.get(key)
    if how is None and earlier_start is not None and (last is None or time.monotonic() - last >= START_RECHECK_S):
        _START_CHECKED[key] = time.monotonic()
        if earlier_start():
            how = 'earlier_records'
    if how is None:
        return True
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(marker, {'first_ready': now_iso(), 'from': how})
    except OSError as e:
        if log is not None:
            log.warn('engine_start_record_failed', f'The record of the engine\'s first start could not be written: {e}',
                     data={'path': str(marker)})
    return False


def _earlier_start(runner):
    """Whether this state's records show an engine start from before the record existed: a finished image in the job
    records, or a worker_ready line in the app's logs (kept 14 days)."""
    log = getattr(runner, 'log', None)
    store = getattr(runner, 'store', None)
    try:
        if store is not None and store.items_where(lambda job, it: it.get('state') == 'done'):
            return True
    except (AttributeError, TypeError) as e:
        if log is not None:
            log.warn('engine_start_records_unreadable', f'The job records could not be read for the first start: {e}')
    logs_dir = getattr(getattr(runner, 'cfg', None), 'logs_dir', None)
    if logs_dir is None:
        return False
    for p in sorted(Path(logs_dir).glob('app-*.jsonl')):
        try:
            with open(p, encoding='utf-8', errors='replace') as f:
                if any('"worker_ready"' in line for line in f):
                    return True
        except OSError as e:
            if log is not None:
                log.warn('engine_start_records_unreadable', f'{p.name} could not be read for the first start: {e}')
    return False


def first_start_of(runner, workers):
    """first_start for a runner (its state's workers folder, its job records and logs)."""
    cfg = getattr(runner, 'cfg', None)
    workers_dir = getattr(cfg, 'workers_dir', None)
    if workers_dir is None:
        return not any((w or {}).get('state') in ('idle', 'working') for w in workers or [])
    return first_start(workers_dir, workers, lambda: _earlier_start(runner), getattr(runner, 'log', None))


# ------------------------------------------------------------------------------------------------ per image and estimate
def small_card_profiles(profiles):
    """The cards whose memory profile changes the output (changes_output), each with its profile message."""
    return [dict(p, **profile_facts(p)) for p in (profiles or []) if p.get('changes_output')]


def scale_facts(ok, ram_limited, notes, profiles=None, ram_cap_gb=None):
    """/api/inputs scales[s] additions: `ram_limited` (always present) and `warnings` [{code, gpus, measured, message}]:
    `ram_limited` (a lighter supersample so the image fits this computer's memory; its message is the plan's own note),
    `small_pc` on a computer whose memory cap is under the measured small-job peak while that is not measured
    (engine_options.small_pc_note, v6) and one `small_card` per card whose profile changes the output (its profile
    message). A scale the planner refuses runs nothing, so it carries none. `spill` is reserved and never sent: the
    spill warning is 5.0.2's per-plan graphics-memory note, the scale's `vram_note` ({on, off}: with and without
    protected areas, media.scales_for), which one protect-blind warning here could not say; the window reads it there
    before a run and from the job item's notes once queued (v6b:integrate)."""
    limited = bool(ok and ram_limited)
    warnings = []
    if limited:
        warnings.append({'code': 'ram_limited', 'gpus': [], 'measured': False,
                         'message': (notes or [None])[0]})
    small_pc = engine_options.small_pc_note(ok, ram_cap_gb) if ram_cap_gb is not None else None
    if small_pc:
        warnings.append({'code': 'small_pc', 'gpus': [], 'measured': False, 'message': small_pc})
    if ok:
        for p in small_card_profiles(profiles):
            warnings.append({'code': 'small_card', 'gpus': [int(p.get('gpu') or 0)], 'measured': False,
                             'message': p['message']})
    return {'ram_limited': limited, 'warnings': warnings}


def plan_warnings(plan, ram_cap_gb, profiles=None):
    """scale_facts' warnings for a planner.Plan (as /api/inputs gives them for its scale)."""
    from service import media
    ok = bool(plan.ok) and not media.ram_refusal(plan, ram_cap_gb)
    return scale_facts(ok, getattr(plan, 'ram_limited', False), media.plan_text(plan, ram_cap_gb)['notes'],
                       profiles, ram_cap_gb)['warnings']


def merge_warnings(lists):
    """The union of warning lists, in first-seen order, each warning once."""
    out, seen = [], set()
    for ws in lists:
        for w in ws or []:
            key = (w.get('code'), tuple(w.get('gpus') or []), w.get('message'))
            if key not in seen:
                seen.add(key)
                out.append(dict(w))
    return out


def runner_profiles(runner):
    """The enabled cards' memory profiles of a runner (memory_info), or None when the runner cannot say (the estimate's
    stub of tests/test_v6_screens.py has no memory_info: then `measured` is False and no card warning is sent)."""
    fn = getattr(runner, 'memory_info', None)
    if not callable(fn):
        return None
    try:
        return list((fn() or {}).get('profiles') or [])
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def mode_facts(available, minutes, warning_lists, profiles):
    """/api/estimate modes[m] additions: `measured` (the minutes rest on factors measured for these cards: every card in
    use is one the factors were measured on, with the original memory settings, and the speed port, whose factors are not
    the shipped ones, is off) and `warnings` (the union of the asked images' scales[s].warnings for that mode)."""
    measured = bool(available and minutes is not None and profiles
                    and all(profile_facts(p)['measured'] for p in profiles)
                    and not engine_options.speed_port_on())
    return {'measured': measured, 'warnings': merge_warnings(warning_lists)}


# ------------------------------------------------------------------------------------------------ /api/live
def pass_starts(plan):
    """Where each pass of an image starts, as a share of its whole progress: the runner counts progress as (the passes
    done + this pass's share) of the plan's minutes, times 0.99 (runner._wait_prompt)."""
    stages = (plan or {}).get('stages') if isinstance(plan, dict) else getattr(plan, 'stages', None)
    mins = []
    for st in stages or []:
        m = st.get('minutes') if isinstance(st, dict) else getattr(st, 'minutes', None)
        mins.append(float(m or 0))
    total = sum(mins) or 1.0
    return [round(sum(mins[:k]) / total * 0.99, 4) for k in range(len(mins))]


# ------------------------------------------------------------------------------------------------ Halo Reduction (beta)
def halo_listed(runner=None):
    """Whether the service lists and accepts Halo Reduction (beta): only once the engine applies it
    off by default). Never on the real engine before the finish node applies it: listing it early would make the window say
    On for a job that runs without it. The fake engine (tests and walks only) follows CU_FAKE_HALO when it is set:
    1 lists it, 0 answers as a service without the option, so the window's unlisted state stays walked; the real engine
    never reads it."""
    cfg = getattr(runner, 'cfg', None)
    if bool(getattr(cfg, 'fake_engine', False)):
        env = os.environ.get('CU_FAKE_HALO', '').strip()
        if env in ('0', '1'):
            return env == '1'
    return engine_options.halo_ported()


def halo_control():
    """/api/controls halo_reduction while it is listed."""
    return {'key': 'halo_reduction', 'label': HALO_LABEL, 'default': False,
            'caveat_from_factor': engine_options.HALO_CAVEAT_FROM_FACTOR}


def controls_answer(doc, runner=None):
    """/api/controls: the controls' document, with halo_reduction only while it is listed, and Turbo among the modes only
    while it is offered (engine_options.turbo_proven; v6 Turbo)."""
    out = dict(doc)
    if halo_listed(runner):
        out['halo_reduction'] = halo_control()
    if engine_options.turbo_proven() and not any(m.get('key') == 'turbo' for m in out.get('modes') or []):
        from service import naming
        out['modes'] = list(out.get('modes') or []) + [{'key': 'turbo', 'label': naming.MODE_LABELS['turbo'],
                                                         'text': naming.MODE_TEXT['turbo']}]
    return out
