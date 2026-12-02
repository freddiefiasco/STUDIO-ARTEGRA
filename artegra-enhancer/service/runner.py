"""Runner implementation."""


import copy
import ctypes
import errno
import hashlib
import json
import math
import os
import re
import shutil
import statistics
import threading
import time
import uuid
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from engine import controls, fast_recipe, graph_v5t, planner
from service import API_CONTRACT, SERVICE, VERSION, config, engine_options, gpu_policy, images, mask_graph, memory_policy, naming
from service import ui_facts
from service import banded_runner, build_channel, bxf_probe, card_factor
from engine import banded_plan, executor, vram_model
from service.comfy import ComfyError, ComfyUnavailable, ProgressTracker, PromptRejected, rejection_text
from service.errors import ApiError
from service.live import LiveBoard
from service.media import make_plan, ram_refusal
from service.notify import BatchWatch, Notifier
from service.settings import SettingsError, env_float, probe_writable
from service.store import ACTIVE, REQUEST_ID_RE, TERMINAL, WAITING, Conflict, NotFound, StateError
from service.util import (atomic_write_json, canonical_json, link_or_copy, new_id, now_iso, same_plan, same_record,
                          sha256_bytes, sha256_file)
from service.workers import MultiCardWorker, Worker, WorkerError, query_gpus

GB = 1 << 30
ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001


SILENT_NODES = {'ClaudeV4Finish': ('output', 15.0), 'ClaudeShadowToe': ('output', 1.0), 'VAEDecodeTiled': ('render', 4.0),
                'VAEEncodeTiled': ('render', 2.0), 'ImageUpscaleWithModel': ('render', 4.0), 'ClaudeUpscaleModelTiled': ('render', 6.0),
                'ClaudeProtectGate': ('input', 1.0), 'ClaudeCannyTiled': ('render', 1.0),
                'SAM3_Detect': ('input', 10.0), 'ImageScale': ('render', 0.5), 'ImageBlur': ('render', 0.5),
                'ClaudeSAM3DetectLean': ('input', 10.0),       # 5.0.2: SAM3_Detect's lean twin above the SAM ceiling
                # 5.0.2: the Large-image engine's nodes (classic graphs have none of them)
                'CUFinishBanded': ('output', 15.0), 'CUPlaneCheckpoint': ('output', 1.0), 'CUDecodePlane': ('render', 4.0),
                'CUEncodePlane': ('render', 2.0), 'CUUpscaleCanvas': ('render', 6.0), 'CUCannyPlane': ('render', 1.0),
                'CUSam3DetectLean': ('input', 10.0), 'CUBlurPlane': ('render', 0.5), 'CUMaskUnionPlane': ('input', 1.0),
                'CUPlaneInput': ('input', 1.0)}
FINISH_S_PER_MP = 0.6
# Halo Reduction (beta): a job setting (engine/controls.py) that the Large-image engine's last
# pass runs (engine/banded_plan.py, service/banded_runner.py). The Classic engine kept 5.0.1's finish in 5.0.2, so a Classic
# engine image that asked for it said so in its notes (HALO_CLASSIC_NOTE: kept for records 5.0.2 wrote, never made in v6).
# v6 ports it to the Classic engine's last pass (engine/planner.with_halo, engine/graph_v5t.apply_halo_reduction): the image
# says so only where the clamp does not fit this computer's memory and the image runs without it (HALO_MEMORY_NOTE).
HALO_CLASSIC_NOTE = ('Halo Reduction (beta) runs on the Large-image engine only in this version. This image uses the Classic '
                     "engine, so its finish is 5.0.1's.")
HALO_MEMORY_NOTE = ('Halo Reduction (beta) was not applied to this image: with it, the last pass needs about {gb:.0f} GB of '
                    "memory, more than this computer's limit. The image is upscaled without it.")
# v6 Turbo: the option on a Turbo image is its own proof row (PT3-H, engine_options.turbo_halo_on); until it passes the image
# runs Turbo's finish without it and says so
HALO_TURBO_NOTE = ('Halo Reduction (beta) was not applied to this image: it has not been tested with Turbo yet. Upscale it in '
                   'Redux or Bolt to use it.')
# Small cards. 5.0.1 refuses no plan for
# graphics memory, so 5.0.2 refuses no Classic plan for it either: on a card of 24 GB or less the SAM step takes the lean
# node wherever the stock step does not fit (engine/vram_model.card_sam_lean), and a plan that still needs more than the card
# has is accepted as 5.0.1 accepts it, with this note. The window draws it on the caption of a waiting image (from its plan
# card: vram_note of media.scales_for and of plan_check) and of a queued one (the item's notes), and the start writes it to
# the Activity feed (event vram_spill_expected). The note leads with the warning and has no ", " (the caption cuts its facts
# line there), so a caption cut short keeps the warning and the rest is elided, whole on hover. A pass
# that runs far over its time is stopped, as in 5.0.1 (card_factor.deadline_s), so the note does not promise a finish.
VRAM_SPILL_NOTE = ('May run slowly: this image needs about {gb} GB of graphics memory with the Classic engine; {who} {card} GB. '
                   'The part that does not fit may use shared memory. The image can then take longer than the time shown. A '
                   'pass that takes far longer than expected is stopped.')
VRAM_SPILL_HEAD = VRAM_SPILL_NOTE.split('{gb}', 1)[0]
VRAM_SPILL_TAIL = VRAM_SPILL_NOTE.split(' GB. ', 1)[1]


def sam_lean_graph(graph):
    """The stage graph with the lean SAM node (graph_v5t.SAM_LEAN_CLASS) in place of every SAM3_Detect: the graph
    graph_v5t builds for a SAM input above planner.SAM_STOCK_MAX_MP (the same inputs and node ids; only the class differs,
    tests/test_sam_lean_and_times.py), for a pass whose card cannot hold the stock step (engine/vram_model.card_sam_lean).
    The graph builders stay as they are; a graph without SAM3_Detect is returned as it is."""
    if not any(n.get('class_type') == 'SAM3_Detect' for n in graph.values()):
        return graph
    return {k: (dict(n, class_type=graph_v5t.SAM_LEAN_CLASS) if n.get('class_type') == 'SAM3_Detect' else n)
            for k, n in graph.items()}


def is_vram_note(note):
    """True for a VRAM_SPILL_NOTE (worked out again for a new card whenever an image is queued again)."""
    return isinstance(note, str) and note.startswith(VRAM_SPILL_HEAD) and note.endswith(VRAM_SPILL_TAIL)


def halo_notes(plan, params):
    """The notes a job's Halo Reduction (beta) setting adds to an image: none when its plan runs the clamp (a Large-image
    plan, or v6's classic plan with halo_fix); HALO_MEMORY_NOTE for a classic plan whose last pass runs without it because
    the clamp does not fit the memory cap (halo_withheld_gb)."""
    if not (params or {}).get('halo_reduction'):
        return []
    get = (lambda k: plan.get(k)) if isinstance(plan, dict) else (lambda k: getattr(plan, k, None))
    if get('halo_turbo_withheld'):                       # v6 Turbo: the option is not proven with Turbo (PT3-H)
        return [HALO_TURBO_NOTE]
    if (get('engine') or 'classic') == 'banded' or get('halo_fix') is not None:
        return []
    gb = get('halo_withheld_gb')
    return [HALO_MEMORY_NOTE.format(gb=float(gb))] if gb is not None else []          
HEALTH_INTERVAL_S = 15.0


FAST_CHECK_WAIT_S = 20.0
# 5.0.2 wave 3 (G1u, check S5): how long a request whose plan the Large-image table can change waits for it on a first start
# (the engine runtime's read; cached after it), below the app's own time limit for that request (CreativeUpscalerTab.qml and
# CuApi.qml). A plan 5.0.1 makes never waits. A plan made after the bound counts tier 3 and is planned again when it lands.
SUBMIT_TABLE_WAIT_S = 20.0      # POST /api/jobs (the app waits 30 s)
CHANGE_TABLE_WAIT_S = 10.0      # a requeue and POST /api/items/settings (15 s)
PLAN_TABLE_WAIT_S = 5.0         # POST /api/plan (8 s)
SWEEP_INTERVAL_S = 6 * 3600.0
FAILED_WORK_KEEP_S = 3 * 86400.0
JOB_LOG_KEEP_S = 14 * 86400.0
PARTIAL_RE = re.compile(r'^\..+_cu\d+x\.[0-9a-f]{8}\.partial\.(png|tif|jpg)$')
SIDECAR_TMP_RE = re.compile(r'^\..+\.json\.[0-9a-f]{6}\.tmp$')
WORKER_FILE_RE = re.compile(r'^cu_(j[0-9a-f]{12})_(i\d{3,4})_s\d+')

CONTROL_TEXT = [
    ('Slider values differ from the preset',
     'The slider values do not match the chosen preset. Choose Custom to use your own values.'),
    ('Protect must be a list of',
     'Choose protected areas from People, Furniture and objects, Vehicles, Windows and glass, Architecture.'),
    ('Unknown protect option', 'That protect option is not available. Choose the protected areas one by one.'),
    ('Upscale must be', 'Choose an upscale of 2×, 4×, 6× or 8×.'),
    ('Output format must be one of', 'Choose an output format: PNG 8-bit, PNG 16-bit, TIFF 16-bit or JPEG.'),
    ('Choose a mode', naming.CHOOSE_MODE),
]


RELEASING_TEXT = 'This image is still releasing its graphics card. Try again in a moment.'
# Without Windows' long-path setting a file path stops at 259 characters. A job checks the longest
# name it writes in the output folder before it is queued (the save's temp names are longer than the result's own), and a
# save that still meets the limit fails plainly instead of waiting for the folder (it is not the folder's fault)
MAX_PATH_CHARS = 259
NAME_ROOM = 3                    # room for the "_2" to "_99" a taken result name adds
NAME_TOO_LONG_ONE = ('{name} would be saved with a file path too long for Windows (over {limit} characters). Choose a '
                     'shorter output folder, or rename the image.')
NAME_TOO_LONG_MANY = ('{n} images would be saved with file paths too long for Windows (over {limit} characters): {names}. '
                      'Choose a shorter output folder, or rename the images.')
NAME_TOO_LONG_SAVE = ('The result could not be saved: its file path in {folder} is too long for Windows (over {limit} '
                      'characters). Choose a shorter output folder, or rename the image, and upscale it again.')


TURBO_MODE = 'turbo'
SAMPLER_CLASSES = ('KSampler', 'SamplerCustom')      # Redux's and Bolt's, and Turbo's (engine/turbo_recipe.py)


def timing_folds(graph):
    """Whether a finished prompt's spot timing records may be folded into its card's time factor (service/card_factor.py):
    not a Turbo prompt's (SamplerCustom at cfg 1, no PAG: each sampler window is cheaper than the product stack's that the
    factor is measured on, so folding it would make a small card read faster than it is for every other image)."""
    return not any((n or {}).get('class_type') == 'SamplerCustom' for n in (graph or {}).values())


def mode_suffix(mode):
    """A result's name after its scale: '_bolt' for Bolt, '_turbo' for Turbo, nothing for Redux (ui_facts.NAME_RULE, the
    window's rule: _cu2x, _cu2x_bolt, _cu2x_turbo)."""
    return ui_facts.NAME_RULE['mode_suffix'].get(mode or 'standard', '')


def longest_output_path(out_dir, name, factor, fmt, mode=None):
    """The length of the longest path an image's save writes in `out_dir` (service/images.py and the encode's temp name):
    the encoded temp file .<stem>_cu<F>x.<8 hex>.partial<ext>, the result <stem>_cu<F>x<suffix>[_N]<ext> and its recipe
    file's temp .<stem>_cu<F>x<suffix>[_N].json.<6 hex>.tmp, with NAME_ROOM characters for a taken name's _N."""
    stem = images.safe_stem(name)
    ext = images.OUTPUT_EXT[fmt]
    base = f'{stem}_cu{factor}x' + mode_suffix(mode) + '_' + '9' * (NAME_ROOM - 1)
    names = (f'.{stem}_cu{factor}x.{"0" * 8}.partial{ext}', base + ext, f'.{base}.json.{"0" * 6}.tmp')
    return len(str(Path(out_dir))) + 1 + max(len(n) for n in names)


def long_path_writable(folder, length):
    """True when a file whose path is `length` characters long can be written in `folder` (Windows' long-path setting
    is on, or the drive takes it); a probe file of that length is written and removed at once."""
    folder = Path(folder)
    head = f'.cu-write-test-{uuid.uuid4().hex[:8]}'
    pad = length - len(str(folder)) - 1 - len(head)
    if pad <= 0:
        return True
    p = folder / (head + 'x' * pad)
    if len(p.name) > 255:            # longer than any one name a Windows drive takes
        return False
    try:
        with open(p, 'wb') as f:
            f.write(b'ok')
    except OSError:
        return False
    try:
        p.unlink()
    except OSError:
        pass
    return True


def _lanes(rows, n_cards, cap):
    """(makespan, most images at once) of `rows` [(one-card minutes, planned peak GB)] started in order on `n_cards`
    cards, as Runner._dispatch_lanes and _admit start them: the next image takes a free card only when the planned peaks
    of the images running and its own fit `cap` (None: no memory limit); otherwise it waits for one to end, and the
    images after it wait too (5.0.1 starts the queue in order). An image that does not fit even alone runs alone."""
    free = [0.0] * max(1, n_cards)
    running = []                       # (end, peak)
    t = 0.0
    end = 0.0
    most = 0
    for minutes, peak in rows:
        while True:
            lane = min(range(len(free)), key=lambda k: free[k])
            t = max(t, free[lane])
            on = [(e, p) for e, p in running if e > t]
            if cap is None or not on or sum(p for _, p in on) + peak <= cap:
                break
            t = min(e for e, _ in on)
        on.append((t + minutes, peak))
        running = on
        free[lane] = t + minutes
        end = max(end, t + minutes)
        most = max(most, len(on))
    return end, most


def memory_spread(rows, n_cards, cap):
    """(minutes, most images at once) of a batch for /api/estimate. When the memory never holds an image back, the
    one-card minutes spread over the cards (the estimate's figure since v6 E7); when the cap holds any image back, the
    cards' schedule under the cap itself (_lanes), which is never shorter than the spread and, for images that never fit
    together, is their sum. The planned peaks are what admission counts; the warm-engine charge is not counted."""
    spread = sum(x for x, _ in rows) / max(1, n_cards)
    if n_cards <= 1 or not rows:
        return spread, min(1, len(rows))
    free, _ = _lanes(rows, n_cards, None)
    held, most = _lanes(rows, n_cards, cap)
    return (held if held > free else spread), most


def path_too_long(e, folder):
    """True when the OSError `e` met Windows' path limit in `folder`: a path it names is over MAX_PATH_CHARS (or
    Windows says the name is too long), while the folder itself is reachable and takes a short file. A folder that cannot
    be used is not this (finishing waits for it as before)."""
    names = [getattr(e, 'filename', None), getattr(e, 'filename2', None)]
    too = (any(n is not None and len(str(n)) > MAX_PATH_CHARS for n in names)
           or getattr(e, 'winerror', None) == 206 or getattr(e, 'errno', None) == errno.ENAMETOOLONG)
    if not too:
        return False
    try:
        probe_writable(folder, create=False)
    except SettingsError:
        return False
    return True


# 5.0.2: graphics-memory admission of the Large-image engine (engine/vram_model.py)
# 5.0.2 wave 3 (copy reviews of wave 2): the smallest card the Large-image engine runs on, as KNOWN-ISSUES says: 12 GB while
# the 8 GB class (8, 10 and 11 GB cards) is not measured (engine/vram_model.EIGHT_GB_PROVEN), then 8 GB
BANDED_SMALL_CARD = 'The Large-image engine runs only on graphics cards with {gb} GB of memory or more.'
BANDED_UNPROVEN = 'The Large-image engine has not yet been measured on {gb} GB graphics cards.'    # 8, 10 and 11 GB: the 8 GB class
BANDED_8GB = BANDED_UNPROVEN.format(gb=8)
# 5.0.2 (A10): every Large-image refusal names the size it refuses
LARGE_NEEDED = '{a} {w:,} × {h:,} px result needs the Large-image engine on this computer.'
LARGE_FORCED_SIZE = 'This developer comparison run makes {a} {w:,} × {h:,} px result with the Large-image engine.'
BANDED_RENDER_LIMIT = ('{a} {gb} GB graphics card can render up to {limit:,} MP with the Large-image engine; {a_size} {w:,} × {h:,} px '
                       'result needs {render:,.0f} MP.')
BANDED_VRAM_NEED = ('{a} {w:,} × {h:,} px result needs about {gb} GB of graphics memory with the Large-image engine; {who} '
                    '{card} GB.')
SMALLER_FITS = ' A smaller image fits this card at {f}× with the {engine} engine: up to a result of about {w:,} × {h:,} px.'
NO_SMALLER = ' No smaller image of this shape fits this card at {f}× with either engine.'
# 5.0.2 (small cards): after NO_SMALLER when the Classic engine accepts a smaller image anyway (with VRAM_SPILL_NOTE)
CLASSIC_ACCEPTS = (' The Classic engine accepts a smaller image, up to a result of about {w:,} × {h:,} px, but it may run '
                   "slowly: it does not fit the card's graphics memory.")
# 5.0.2: a Large-image result whose planes are gone gets no viewer copy (its saved file is never decoded whole)
LARGE_VIEWS_GONE = ('The viewer copy of a Large-image result could not be made again: its own picture files are gone from '
                    'the work folder and the viewer folder')


def a_or_an(n):
    """'An' before a number said with a vowel sound (8, 11, 18, 80-89, 800-899, 8,000, 11,200, 18,000 ...), else 'A'."""
    lead = f'{int(n):,}'.split(',')[0]
    return 'An' if lead.startswith('8') or lead in ('11', '18') else 'A'


HALO_SETTING = 'halo_reduction'
HALO_SETTING_ERROR = 'Halo Reduction (beta) is on or off: set halo_reduction to true or false.'


def resolve_settings(req, halo=True):
    """controls.resolve of a job's settings (5.0.1's, frozen: G0c) with the job setting Halo Reduction (beta) taken out first:
    true or false, absent is off. Off or absent gives exactly controls.resolve's params and
    effective record; on adds 'halo_reduction': True to the params, to the effective record and to its 'engine' copy of
    the params. The planner carries it to the Large-image engine's last pass (engine/banded_plan.py). v6: halo is whether
    the service lists the setting (ui_facts.halo_listed); while it is not listed, a request that carries it is refused as an
    unknown setting, so the window never says On for a job that runs without it.

    v6 Turbo: the mode 'turbo' (which the frozen controls do not know) resolves as Bolt's request does, the same params and
    effective record (Turbo's graph is Bolt's transformed: engine/turbo_recipe.py), with its effective mode 'turbo'. Whether
    Turbo may be asked for is the service's question, answered before this (Runner._refuse_turbo), so a stored Turbo image
    still reads after its switch went off (it then fails plainly at its start)."""
    if isinstance(req, dict) and req.get('mode') == TURBO_MODE:
        params, eff = resolve_settings(dict(req, mode='fast'), halo)
        eff['mode'] = TURBO_MODE
        return params, eff
    if not isinstance(req, dict) or HALO_SETTING not in req or not halo:
        return controls.resolve(req)
    rest = dict(req)
    halo = rest.pop(HALO_SETTING)
    if not isinstance(halo, bool):
        raise controls.ControlError(HALO_SETTING_ERROR)
    params, eff = controls.resolve(rest)
    if halo:
        params[HALO_SETTING] = True
        eff[HALO_SETTING] = True
        eff['engine'][HALO_SETTING] = True
    return params, eff


def plain_control_error(e):
    """Plain sentence for a controls.ControlError (see CONTROL_TEXT); slider names are capitalised."""
    text = str(e)
    for prefix, plain in CONTROL_TEXT:
        if text.startswith(prefix):
            return naming.choose_mode() if plain == naming.CHOOSE_MODE else plain
    m = re.match(r'(creativity|resemblance|restoration) (.*)$', text)
    if m:
        return f'{m.group(1).capitalize()} {m.group(2)}.'
    return text if text.endswith('.') else text + '.'


class ItemFailure(Exception):
    """A failed image: its sentence (`text`, what the window shows), its log event, and its kind (`code`, ui_facts
    FAILURE_CODES: the window's cell word and recoveries; from the event unless given)."""
    def __init__(self, text, event='item_failed', data=None, kill_worker=False, keep_work=False, code=None):
        super().__init__(text)
        self.text, self.event, self.data, self.kill_worker, self.keep_work = text, event, data or {}, kill_worker, keep_work
        self.code = ui_facts.failure_code(event, code)


class Cancelled(Exception):
    pass


class Interrupted(Exception):
    pass


class Paused(Exception):
    """The batch is paused (v6, E5): this image stops after the pass it finished; its finished passes are kept."""


class EngineNotReady(Exception):
    def __init__(self, message, ref=None):
        super().__init__(message)
        self.ref = ref


class _WaitOutput(Exception):
    """The output folder cannot be used right now (plain reason); finishing waits and tries again."""


class ItemContext:
    def __init__(self, jid, iid, worker):
        self.jid, self.iid, self.worker = jid, iid, worker
        self.cancel = threading.Event()
        self.shutdown = False
        self.prompt_id = None
        self.speed = None              
        self.pace = None               
        self.factor = 1.0              
        self.stage_factors = None
        self.worker_released = False
        self.stop = False
        self.card_factor = 1.0          # 5.0.2: the time factor of the card(s) this image runs on (service/card_factor.py)
        self.large_engines = []         # 5.0.2 wave 4: the engines this image sent a Large-image prompt to (banded_runner)
        self.restart_previous = None    # 5.0.2 wave 4: the fallback's restart before its first prompt


        self.superseded = False
        self.ending = False
        self.pause_after_pass = False  # v6 E5: stop after the current pass (the batch is paused); finished passes kept
        # The pause has recorded this image as stopped (_end_paused) while its thread still frees the
        # card, so Resume or Queue again may take it over; carry_on: Resume came before that record, so the image goes
        # back to the queue as soon as its card is free (_run_item_safe)
        self.paused_end = False
        self.carry_on = False


def _test_fast_recipe():
    """A stand-in Fast recipe for the fake engine (CU_FAST_TEST=1, tests only): the Standard graph with 8 steps and cfg 2, so
    the Mode plumbing (store, planner, runner, sidecar) can be proven before the ENGINE FAST role installs the real one. It is
    never installed with the real engine."""
    def build(input_name, w, h, params, prefix, f, s, live_preview):
        return graph_v5t.build_product(input_name, w, h, dict(params, steps=8, cfg=2.0), prefix, f=f, s=s, speed_stack=True,
                                       live_preview=live_preview)
    return {'name': 'test-fast', 'version': '0', 'proof': 'none: a stand-in for the fake engine', 'eta_factor': 0.3,
            'models': {}, 'looks': ('Light', 'Default'), 'max_factor': 2, 'speed_stack': True, 'split_ok': False,
            'build': build}


SAMPLER_TRUST_AT = 0.25      


def too_large(detail):
    """Runner implementation."""
    if not isinstance(detail, dict):
        return False
    return any(e.get('type') == 'value_bigger_than_max' for ne in (detail.get('node_errors') or {}).values()
               if isinstance(ne, dict) for e in (ne.get('errors') or []) if isinstance(e, dict))


def stage_left_s(elapsed, frac, expected_s, sampling_s=None, frac_at_sampling=None, sampler_done=None):
    """Seconds left in the running pass (the item's finish time; QA NEW A, 12 Nov 2026).

    Until the sampler has reported a step, the weighted node fraction says nothing about time: the nodes before it (loaders,
    SAM, the DAT2 upscale, the VAE encode) finish in a second or two on a warm engine, faster than their weight, so the old
    extrapolation `(1 - frac) / frac * elapsed` read about 17 s at 10 % of every image on the 128 GB PC, then grew with the
    wait for the sampler to about 1,090 s (showcase 9ebb555e, S4 2x on both cards: the pass took 690 s). So: before the
    sampler, the pass's expected time (`expected_s`: planned x the measured speed of the finished passes, else x the image's
    finish-time factor) minus the time so far, never under 5 % of it. Once the sampler reports steps, the rest is measured
    from the fraction gained since its first step (`sampling_s` seconds ago, at `frac_at_sampling`), blended in over the
    first SAMPLER_TRUST_AT of the sampling (`sampler_done`, 0-1 over the pass's samplers)."""
    planned_left = max(expected_s - elapsed, 0.05 * expected_s)
    if sampling_s is None or sampler_done is None or frac_at_sampling is None or frac <= frac_at_sampling + 1e-6:
        return planned_left
    measured_left = (1.0 - frac) * sampling_s / (frac - frac_at_sampling)
    w = min(1.0, max(0.0, sampler_done / SAMPLER_TRUST_AT))
    return w * measured_left + (1.0 - w) * planned_left


def _frac(v):
    """Planner floats -> exact numbers for graph_v5t (1.5 -> Fraction(3, 2), 2.0 -> 2)."""
    fr = Fraction(v).limit_denominator(8)
    return int(fr) if fr.denominator == 1 else fr


def free_ram_gb():
    """Free physical memory in GB (Windows GlobalMemoryStatusEx), or None when it cannot be read."""
    if os.name != 'nt':
        return None

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong), ('ullTotalPhys', ctypes.c_ulonglong),
                    ('ullAvailPhys', ctypes.c_ulonglong), ('ullTotalPageFile', ctypes.c_ulonglong),
                    ('ullAvailPageFile', ctypes.c_ulonglong), ('ullTotalVirtual', ctypes.c_ulonglong),
                    ('ullAvailVirtual', ctypes.c_ulonglong), ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
    st = MEMORYSTATUSEX()
    st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
        return None
    return st.ullAvailPhys / GB


class Runner:
    def __init__(self, cfg, settings, store, media, log):
        self.cfg, self.settings, self.store, self.media, self.log = cfg, settings, store, media, log
        if cfg.fake_engine:
            self.mode = 'fake-process' if os.environ.get('CU_FAKE_PROCESS') == '1' else 'fake'
        else:
            self.mode = 'comfy'
        self.stall_s = env_float('CU_STALL_SECONDS', 600.0)
        self.deadline_override = env_float('CU_DEADLINE_SECONDS', 0.0) or None
        self.cancel_grace_s = env_float('CU_CANCEL_GRACE_SECONDS', 20.0)
        
        
        self.shutdown_grace_s = env_float('CU_SHUTDOWN_GRACE_SECONDS', 5.0)
        self.output_wait_s = env_float('CU_OUTPUT_WAIT_SECONDS', 1800.0)
        self.unreachable_s = env_float('CU_UNREACHABLE_SECONDS', 30.0)
        self.mask_claim_s = env_float('CU_MASK_CLAIM_SECONDS', 20.0)
        self.test_crash = os.environ.get('CU_TEST_CRASH') if cfg.fake_engine else None
        if self.test_crash not in (None, '', 'finish'):
            raise SettingsError(f'CU_TEST_CRASH must be "finish" (got {self.test_crash!r})')
        self.open_dryrun = os.environ.get('CU_OPEN_DRYRUN') == '1'
        self.fake_gpus = int(env_float('CU_FAKE_GPUS', 2.0)) if cfg.fake_engine else 0
        if cfg.fake_engine and not 1 <= self.fake_gpus <= 8:
            raise SettingsError(f'CU_FAKE_GPUS must be 1 to 8 (got {self.fake_gpus})')
        self.workers = {}
        self.ctx = {}
        self.threads = {}
        self._lock = threading.RLock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = None
        self._health_thread = None
        self.accepting = True
        self.port = None
        self.shared_job = None
        self._gpu_cache = (0.0, None, None)       
        self._gpu_lock = threading.Lock()
        self._snap = None                         
        self._snap_lock = threading.Lock()
        self._snap_ready = threading.Event()
        self._snap_wake = threading.Event()
        self._refresh_lock = threading.Lock()
        self._finish_slots = threading.BoundedSemaphore(1)
        self._mask_inflight = {}
        self._mask_waiting = 0
        self._views_inflight = {}
        self._held = {}                           
        self.__dict__.setdefault('_warm_charge', {})       # v6: (job, item) -> GiB charged for an image started in a warm engine
        self._last_sweep = None                   
        self.lifecycle = None                     
        self._release_waiting = None              
        self.live = LiveBoard(log)                
        self.notifier = Notifier(log, cfg.state_dir, dry_run=True if cfg.fake_engine else None)
        self.batch = BatchWatch(self.notifier, enabled=lambda: bool(self.settings.get().get('notify', True)),
                                background=lambda: bool(self.lifecycle is not None and self.lifecycle.in_background()))
        self._notifying = False
        self._sleep_held = False
        self._decoder_ok = None                   
        self._front_seq = 0.0
        self.paused = self._load_paused()         # v6 E5: {'since', 'images'} while the batch is paused, else None
        self.multi = {}                           
        self._topology = None
        self._fast_files_ok = None                
        self._fast_hashes = {}                    
        self._turbo_files_ok = None               # v6 Turbo: its LoRA's check, in its own cache (_turbo_files_check)
        self._turbo_hashes = {}
        self._split_said = {}                     
        self._held_vram = {}                      
        self.fake_vram_free = None                
        if cfg.fake_engine and os.environ.get('CU_FAKE_VRAM_FREE'):
            try:
                self.fake_vram_free = [float(x) for x in os.environ['CU_FAKE_VRAM_FREE'].split(',')]
            except ValueError:
                raise SettingsError('CU_FAKE_VRAM_FREE must be numbers separated by commas, for example 32,14')
        self.fake_memory = None                   # 5.0.2, fake engine only (tests): the physical memory admission reads
        if cfg.fake_engine and os.environ.get('CU_FAKE_MEMORY'):
            try:
                total, avail = (float(x) for x in os.environ['CU_FAKE_MEMORY'].split(','))
            except ValueError:
                raise SettingsError('CU_FAKE_MEMORY must be two numbers, total and available GB, for example 64,50')
            self.fake_memory = {'total_phys_gb': total, 'avail_phys_gb': avail}

        self._fast_test = bool(cfg.fake_engine and os.environ.get('CU_FAST_TEST') == '1')
        if self._fast_test:
            fast_recipe.RECIPE = _test_fast_recipe()
        self.settings.split_default_fn = self._split_proven
        self.store.run_fn = self._run_would
        self.media.finish_fn = self.finish_info
        self.media.ram_cap_fn = self._media_ram_cap        # 5.0.2 wave 3: plan cards wait for the G1u table (bounded)
        self.media.vram_note_fn = self.plan_vram_notes      # 5.0.2: plan cards carry the small-card time warning
        self.media.cards_fn = lambda: self.memory_info()['profiles']      # v6 early lane: scales[s] small-card warnings
        self.media.probe_fn = self.scale_probe              # v6b:integrate-fix: a size only the processor check lifts
        self.settings.gpus_fn = self.available_gpus   
        self.node_pack = config.verify_node_pack(cfg.node_pack_dir, cfg.manifest_path)
        self.banded_pack = config.verify_banded_pack(cfg.node_pack_dir)      # 5.0.2: the Large-image engine's own pack
        self.card_factors = card_factor.CardFactors(cfg.state_dir / 'card_factors.json', log)   # 5.0.2: per-card time factors
        if build_channel.apply_dev_proven():
            log.warn('dev_build', 'Developer build: the Large-image engine is admitted up to the developer sizes',
                     data={'proven_mp': build_channel.DEV_PROVEN_MP})
        # 5.0.2 wave 3 (G1u, contracts.g1u): the engine runtime's environment and the table the planner counts, assigned to
        # engine/banded_plan before any Large-image plan (an image's plan waits for it, bounded); the probe thread
        self.g1u = bxf_probe.G1u(cfg, log, fake=cfg.fake_engine)
        self.g1u.on_change = self._bxf_table_changed
        self._probe_thread = None
        self._recovered = False                  # the start re-plan waits for recover() (check S2)
        self.g1u.start(background=True)
        self.log.info('runner_init', f'Engine mode {self.mode}', data={
            'mode': self.mode, 'stall_s': self.stall_s, 'deadline_override_s': self.deadline_override,
            'cancel_grace_s': self.cancel_grace_s, 'shutdown_grace_s': self.shutdown_grace_s,
            'output_wait_s': self.output_wait_s, 'unreachable_s': self.unreachable_s,
            'node_pack': self.node_pack, 'two_card_proof': bool(getattr(cfg, 'two_card_proof', False)),
            'split_proven': self._split_proven(), 'split_earlier_proven': self._split_earlier_proven()})

    
    def gpu_list(self, max_age=None):
        """(gpus, problem) from the last nvidia-smi run. Never runs nvidia-smi itself (that is the health-probe thread's job,
        or _refresh_gpus on a worker thread), so it is safe on HTTP threads."""
        if self.mode != 'comfy':
            free = self.fake_vram_free or []
            names = [n.strip() for n in os.environ.get('CU_FAKE_GPU_NAME', '').split('|')]
            total = env_float('CU_FAKE_GPU_MEM_GB', 32.0)
            return [{'index': g, 'uuid': f'FAKE-{g}',
                     'name': (names[g] if g < len(names) else names[-1]) or f'Test graphics card {g + 1}',
                     'mem_total_gb': total, 'mem_free_gb': free[g] if g < len(free) else total}
                    for g in range(self.fake_gpus)], None
        _, gpus, problem = self._gpu_cache
        return list(gpus or []), problem

    def _refresh_gpus(self):
        """Run nvidia-smi (contained, up to 20 s). One at a time; callers that arrive meanwhile get the fresh result."""
        if self.mode != 'comfy':
            return self.gpu_list()
        started = time.monotonic()
        with self._gpu_lock:
            if self._gpu_cache[0] >= started:
                return self.gpu_list()
            try:
                gpus, problem = query_gpus(self.log, self.cfg.workers_dir / 'probe'), None
            except (WorkerError, OSError) as e:
                gpus, problem = [], str(e)
                self.log.warn('gpu_query_failed', str(e), data={'detail': getattr(e, 'detail', None)})
            self._gpu_cache = (time.monotonic(), gpus, problem)
        return self.gpu_list()

    def available_gpus(self):
        return [g['index'] for g in self.gpu_list()[0]]

    def gpu_probe_pending(self):
        """True until the health-probe thread has run nvidia-smi once (the first seconds after start, real engine only)."""
        return self.mode == 'comfy' and self._gpu_cache[0] == 0.0

    def _gpu_lookup(self):
        """GPU table for a worker start (item thread): refreshed when it is missing or the last query failed."""
        gpus, problem = self.gpu_list()
        if not gpus or problem:
            gpus, problem = self._refresh_gpus()
        return {g['index']: g for g in gpus}

    
    def recover(self):
        n = self.store.recover(self._stage_file_ok, self._published_check)
        if n:
            self.log.info('recovery_done', f'{n} image(s) recovered after a restart')
        for jid, iid in getattr(self.store, 'recovered_done', []):
            threading.Thread(target=self._views_safe, args=(jid, iid), name=f'views-{jid}-{iid}', daemon=True).start()
        # was assigned before this, the G1u thread's start call did nothing, so it runs here; otherwise that call runs it.
        self._recovered = True
        g = getattr(self, 'g1u', None)
        if g is not None and g.enabled and g.ready.is_set():
            try:
                self._bxf_table_changed('start')
            except Exception as e:           # as on the G1u thread: the re-plan never stops the service from starting
                self.log.warn('bxf_replan_failed', 'The queued Large-image images could not be planned again',
                              data={'error': str(e)})
        return n

    def start(self):
        self._thread = threading.Thread(target=self._loop, name='scheduler', daemon=True)
        self._thread.start()
        self._health_thread = threading.Thread(target=self._health_loop, name='health-probe', daemon=True)
        self._health_thread.start()

    def wake(self):
        self._wake.set()

    def _loop(self):
        while not self._stop.is_set():
            self._wake.wait(0.5)
            self._wake.clear()
            if self._stop.is_set():
                break
            try:
                self._sync_workers()
                self._dispatch()
                self._idle_check()
            except Exception as e:   
                self.log.exception('scheduler_error', 'The scheduler hit an error and carries on', e)
                self._stop.wait(1.0)

    def _ensure_shared_job(self):
        """One parent Job for every contained worker (its JobMemoryLimit = ram_cap_gb caps all workers together)."""
        if self.shared_job is not None or self.mode == 'fake' or os.name != 'nt':
            return self.shared_job
        from service.windows_job import SharedJob
        cap = float(self.settings.get()['ram_cap_gb'])
        self.shared_job = SharedJob(memory_limit_bytes=int(cap * GB))
        self.log.info('shared_job_created', f'All engine processes share one memory cap of {cap:g} GB',
                      data={'ram_cap_gb': cap})
        return self.shared_job

    def _sync_workers(self):
        with self._lock:
            gpus = self.settings.get()['gpus']
            cards = {c['index']: c for c in self.gpu_list()[0]}
            requested = self.settings.get().get('memory_profile', 'auto')
            self.store.parallelism = max(1, len(gpus))
            for g in gpus:
                if g not in self.workers:
                    self.workers[g] = Worker(g, self.cfg, self.settings, self.log, self.mode, shared_job=self._ensure_shared_job())
            for g, worker in self.workers.items():
                if not worker.busy:
                    profile = memory_policy.choose_profile(cards.get(g, {}).get('mem_total_gb'), requested)
                    if worker.memory_profile != profile:
                        worker.stop('memory profile changed')
                        worker.memory_profile = profile
            for worker in self.multi.values():
                if not worker.busy:
                    smallest = min((cards.get(g, {}).get('mem_total_gb') or 0 for g in worker.gpus), default=0)
                    profile = memory_policy.choose_profile(smallest, requested)
                    if worker.memory_profile != profile:
                        worker.stop('memory profile changed')
                        worker.memory_profile = profile
            for g in list(self.workers):
                if g not in gpus and not self.workers[g].busy:
                    self.workers[g].stop(f'GPU {g + 1} was turned off in Settings')
                    del self.workers[g]

    def _idle_engines(self, worker):
        """[(engine, its committed GiB now)] for the started engines other than `worker` that no image is using."""
        out = []
        for w in list(self.workers.values()) + list(self.multi.values()):
            if w is worker or w.busy or w.proc is None or w.state != 'ready':
                continue
            out.append((w, memory_policy.process_private_gb(w.proc.pid)))
        return out

    def _admit(self, jid, iid, worker=None):
        """Check the first and concurrent images against RAM, commit and application limits."""
        plan = self.store.item(jid, iid)['plan']
        need = float(plan.get('peak_ram_gb') or 0.0)       # a Large-image plan's is already 1.05 x its upper bound
        banded = banded_plan.is_banded(plan)
        running = []
        running_phys = []          # 5.0.2: (worst GiB, most planes GiB) of every image on an engine now (check S1)
        for (j, i), c in self.ctx.items():
            if not c.worker_released:
                try:
                    rit = self.store.item(j, i)
                    planned = peak = max(float(rit['plan'].get('peak_ram_gb') or 0.0), self._charges().get((j, i), 0.0))
                except NotFound:
                    continue
                if banded and self.mode == 'comfy':      # 5.0.2: a live engine's commit when it is above its plan
                    proc = getattr(c.worker, 'proc', None)
                    peak = max(peak, memory_policy.process_private_gb(proc.pid) if proc is not None else 0.0)
                running.append(peak)
                planes_r, worst_r = self._physical_gb(j, rit)
                running_phys.append((worst_r + max(0.0, peak - planned), planes_r))
        running += self._finishing_gb(include_classic=banded)        # 5.0.2: images still writing their result
        probe_gb = self.g1u.probe_commit_gb() if getattr(self, 'g1u', None) is not None else 0.0
        if probe_gb > 0:                     # 5.0.2 wave 3: a running processor check's commit (its Job cap) is counted
            running.append(probe_gb)
        cap = float(self.settings.get()['ram_cap_gb'])
        memory = memory_policy.system_memory() if self.mode == 'comfy' else None
        reusable = memory_policy.process_private_gb(worker.proc.pid) if worker is not None and worker.proc else 0.0
        # v6: a warm engine's first pass peaks higher than any plan counts (engine_options.WARM_STAGE_PEAK_GB). The
        # image is charged that when it fits the cap with the images running now; otherwise, or when the charge alone would
        # hold an image 5.0.1 admits, its engine is started fresh for it. The rule only ever adds an engine start: an image
        # 5.0.1 admits is admitted (the 5.0.1 answer, from the readings before the stop, stands when a reading lags it).
        base_need, before = need, None
        warm = self._warm_need(worker, plan, need)
        if warm is not None:
            if engine_options.warm_charge_fits(sum(running), cap, warm):       # the batch estimate's rule too
                need = warm
                self._charges()[(jid, iid)] = warm
            else:
                before = self._fresh_engine(worker, jid, iid, need, warm, running, cap, memory, reusable)
                memory, reusable = (memory_policy.system_memory() if self.mode == 'comfy' else None), 0.0
        if self.mode == 'comfy':
            running += self._kept_gb(worker)         # 5.0.2 wave 4: a marked engine that could not be stopped
            # An idle engine on another card still holds memory in the shared Job (its models and last results), which no
            # plan counts. When it would push this image over the cap, stop it first: it starts again when it is needed.
            idle = self._idle_engines(worker)
            stop = memory_policy.idle_engines_to_stop(need, running, cap, idle)
            for w in stop:
                w.stop('its memory is needed for an image on another card')
            reason = memory_policy.admission_problem(need, running, cap, memory, reusable)
            if reason is not None and need > base_need and \
                    memory_policy.admission_problem(base_need, running, cap, memory, reusable) is None:
                self._charges().pop((jid, iid), None)         # the charge alone holds it: a fresh engine instead
                need = base_need
                before = self._fresh_engine(worker, jid, iid, need, warm, running, cap, memory, reusable)
                memory, reusable = memory_policy.system_memory(), 0.0
                reason = memory_policy.admission_problem(need, running, cap, memory, reusable)
            if reason is not None and before is not None and \
                    memory_policy.admission_problem(need, running, cap, before[0], before[1]) is None:
                reason = None             # the stopped engine's memory was counted as reusable before its stop
        else:
            reason = None if sum(running) + need <= cap else 'Waiting for memory: another image is using the application memory budget.'
        planes = worst = None
        if reason is None and (banded or any(p > 0 for _, p in running_phys)):
            # 5.0.2 (A5): the physical memory a Large-image image's planes take in the file cache,
            # as 5.0.1
            phys = memory if self.mode == 'comfy' else getattr(self, 'fake_memory', None)
            if phys is not None:
                planes, worst = self._physical_gb(jid, self.store.item(jid, iid))
                reason = banded_runner.physical_problem(plan, base_need, planes, running_phys, phys, worst)   # v6: the plan's own
                # need: a warm engine's charge is commit it already holds, resident and read as used
                memory = phys
        if reason is None:
            self._held.pop((jid, iid), None)
            return True
        self._charges().pop((jid, iid), None)
        if self._held.get((jid, iid)) != reason:
            self._held[(jid, iid)] = reason
            data = {'need_gb': need, 'running_gb': running, 'cap_gb': cap, 'memory': memory, 'reusable_commit_gb': reusable}
            if planes is not None:
                data.update(planes_gb=round(planes, 2), worst_gb=round(worst, 2),
                            running_planes_gb=[round(p, 2) for _, p in running_phys],
                            running_worst_gb=[round(x, 2) for x, _ in running_phys])
            self.log.info('item_held_memory', reason, job=jid, item=iid, data=data)
            self.store.update_item(jid, iid, message=reason, if_state={'queued'})
        return False

    def _charges(self):
        """v6: (job, item) -> GiB charged for an image started in a warm engine (_admit); kept on the runner
        itself, so a runner built without __init__ (the admission tests' bare runners) has one too."""
        return self.__dict__.setdefault('_warm_charge', {})

    def _warm_need(self, worker, plan, need):
        """v6: what a classic image needs when it starts in `worker` while that engine is warm (it has run a
        classic image since it started, Worker.warm_classic): at least engine_options.WARM_STAGE_PEAK_GB. None when the rule
        does not apply (no worker, a fresh engine, a Large-image plan, or a plan that already counts as much)."""
        if worker is None or not getattr(worker, 'warm_classic', False) or banded_plan.is_banded(plan):
            return None
        if worker.proc is None and getattr(worker, 'fake', None) is None:
            return None
        warm = float(engine_options.WARM_STAGE_PEAK_GB)
        return warm if warm > float(need) else None

    def _fresh_engine(self, worker, jid, iid, need, warm, running, cap, memory=None, reusable=0.0):
        """v6: stop a warm engine so this image starts in a fresh one (its time left counts the start: Worker.
        stopped_for_memory, _start_eta). Called by _admit with self._lock held, as its idle-engine stops are. Returns the
        readings made before the stop, (memory, reusable)."""
        self.log.info('engine_fresh_for_memory', f'Starting a fresh engine on {worker.where()} for this image: a warm '
                      'engine would need more memory than this computer allows', job=jid, item=iid,
                      data={'need_gb': need, 'warm_gb': warm, 'running_gb': list(running), 'cap_gb': cap})
        worker.stop(engine_options.FRESH_ENGINE_REASON)
        worker.stopped_for_memory = True
        return memory, reusable

    def _kept_gb(self, worker):
        """5.0.2 wave 4: the commit now of each engine other than `worker` that was sent a Large-image prompt
        and could not be stopped after its image (Worker.banded_kept): its process may still hold that image's memory in
        the shared Job, which no plan counts. `worker`'s own is not counted here: its start closes it first or refuses
        (Worker._close_marked), and _admit counts it as reusable. Its own Job's commit (its process and every child), else
        its process's private bytes, as restart_worker reads an engine (banded_runner.JobCounters); real engine only; []
        while every stop worked, so a session without one is admitted as before."""
        out = []
        counters = banded_runner.JobCounters(self)
        for w in list(self.workers.values()) + list(self.multi.values()):
            if w is worker or getattr(w, 'banded_kept', None) is None or w.proc is None:
                continue
            out.append(counters.process_gb(w) or 0.0)
        return out

    def _kept_waiting(self, engines):
        """5.0.2 wave 4: True while one of `engines` is a marked engine that could not be stopped
        (Worker.banded_kept) and waits out its back-off: it is not stopped again meanwhile, and nothing starts on its cards
        beside it."""
        now = time.monotonic()
        return any(getattr(w, 'banded_kept', None) is not None and not w.busy and now < w.next_start_after
                   for w in engines)

    def _finishing_gb(self, include_classic=False):
        """5.0.2: the service memory of the images that have released their engine and are still
        writing their result: a Large-image result's row buffers and, for JPEG, Pillow's whole-image encode (the 4 B/px
        transient, plane_io.jpeg_transient_bytes); a classic result's 13 B per output px, counted only when a Large-image
        image is admitted (a machine that runs classic images only is admitted as 5.0.1)."""
        out = []
        for (j, i), c in list(self.ctx.items()):
            if not c.worker_released:
                continue
            try:
                p = self.store.item(j, i)['plan']
                fmt = self.store.get(j).get('output_format')
            except NotFound:
                continue
            if banded_plan.is_banded(p) or include_classic:
                out.append(banded_runner.finishing_gb(p, fmt))
        return out

    def _split_proven(self):
        """The two-card proof has passed (engine_options.SPLIT_PROVEN, True since 12 Nov), or this process is the proof run
        itself (service/app.py --two-card-proof, real engine or fake). Fake engine only, for tests: CU_SPLIT_TEST=1 says the
        proof passed, CU_SPLIT_TEST=0 that it did not (a build with SPLIT_PROVEN False), whatever the constant says."""
        if getattr(self.cfg, 'two_card_proof', False):
            return True
        test = os.environ.get('CU_SPLIT_TEST', '').strip() if self.cfg.fake_engine else ''
        if test in ('0', '1'):
            return test == '1'
        return bool(engine_options.SPLIT_PROVEN)

    def _split_earlier_proven(self):
        """An image that matches earlier results may be shared too (engine_options.SPLIT_EARLIER_PROVEN, True since 12 Nov),
        or this process is the proof run that decides it (--two-card-proof). Fake engine only, for tests:
        CU_SPLIT_EARLIER_TEST=0 / 1 says it as that constant would (0: such an image stays on one card, the state of a build
        whose SPLIT_EARLIER_PROVEN is False). CU_SPLIT_TEST does not say it."""
        if getattr(self.cfg, 'two_card_proof', False):
            return True
        test = os.environ.get('CU_SPLIT_EARLIER_TEST', '').strip() if self.cfg.fake_engine else ''
        if test in ('0', '1'):
            return test == '1'
        return bool(engine_options.SPLIT_EARLIER_PROVEN)

    def _split_on(self):
        """One image may be shared: proven, Settings `split` on (its default once proven) and two or more cards in use."""
        if not self._split_proven():
            return False
        st = self.settings.get()
        return bool(st['split']) and len(st['gpus']) > 1

    def _split_cards(self):
        """nvidia-smi's rows with the free memory a shared image would find on each card: what the driver reported plus what
        this app's own engines held there at that moment (they are idle and are stopped before a shared image starts, or the
        card is busy and no split is planned). Never runs nvidia-smi (health-probe thread)."""
        out = []
        for c in self.gpu_list()[0]:
            free = c.get('mem_free_gb')
            held = float(self._held_vram.get(c['index'], 0.0))
            out.append(dict(c, mem_free_gb=None if free is None else round(float(free) + held, 2),
                            held_by_this_app_gb=round(held, 2)))
        return out

    def _say_split_skipped(self, key, name, short):
        """Activity, once per image and set of cards: a card is under the floor, so this image runs on one GPU (preview design)."""
        short = [(g, v) for g, v in short]
        if not short or self._split_said.get(key) == tuple(g for g, _ in short):
            return
        self._split_said[key] = tuple(g for g, _ in short)
        if len(self._split_said) > 2000:
            self._split_said.pop(next(iter(self._split_said)))
        self.log.info('split_skipped', engine_options.under_floor_text(short, gpu_policy.MIN_SPLIT_FREE_VRAM_GB,
                                                                       tail=f'{name} runs on one GPU'),
                      job=key[0], item=key[1], data={'under_floor': [{'gpu': g, 'vram_free_gb': v} for g, v in short],
                                                     'floor_gb': gpu_policy.MIN_SPLIT_FREE_VRAM_GB})

    def _dispatch_split(self):
        """One image on several cards (gpu_policy). Returns True when the lanes must not dispatch now (an image was started
        on a split worker, or the cards are being kept for one). Called with self._lock held."""
        gpus = sorted(self.settings.get()['gpus'])
        order = [k for k in self.store.queue_order() if k not in self.ctx]
        running = sum(1 for c in self.ctx.values() if not c.worker_released)
        cards = [dict(c, mem_free_gb=32.0 if c.get('mem_free_gb') is None else c['mem_free_gb']) for c in self._split_cards()]
        mp, first, shareable, mode = 0.0, None, True, 'standard'
        if order:
            try:
                first = self.store.item(*order[0])
                
                
                mp = sum(float(s.get('render_mp') or 0.0) for s in (first['plan'].get('stages') or []))
                
                
                mode, match, _ = self._run_choice(self.store.get(order[0][0]), first)
                shareable = engine_options.split_allowed(mode, match, earlier_proven=self._split_earlier_proven())                     and (mode != 'fast' or self._fast_share_ok())
            except NotFound:
                order, first = [], None
        warm = [tuple(getattr(w, 'gpus', (w.gpu,))) for w in list(self.workers.values()) + list(self.multi.values())
                if w.state in ('ready', 'starting')]             
        topo = gpu_policy.plan_topology(cards, gpus, len(order), running, self._topology, split_enabled=shareable,
                                        ram_cap_gb=float(self.settings.get()['ram_cap_gb']), waiting_mp=mp, warm=warm,
                                        mode=mode)
        if not shareable and len(gpus) > 1 and topo.mode == 'lanes':      
            topo.reason = 'the next image runs on one card: ' + ('Bolt' if mode == 'fast' else 'Turbo' if mode == TURBO_MODE
                                                                 else 'it matches earlier results')
        if first is not None and topo.under_floor and topo.mode == 'lanes':
            self._say_split_skipped(order[0], first['name'], topo.under_floor)
        if topo is not self._topology and (self._topology is None or topo.workers != self._topology.workers):
            self.log.info('topology', f'Graphics cards: {topo.mode} ({topo.reason})',
                          data={'mode': topo.mode, 'workers': [list(w) for w in topo.workers], 'saving_s': round(topo.saving_s)})
        self._topology = topo
        if topo.mode != 'split' or not order:
            if topo.mode != 'split' and order:
                if self._kept_waiting(self.multi.values()):        # 5.0.2 wave 4: never beside it
                    return True


                for key, mw in list(self.multi.items()):
                    if not mw.busy:
                        mw.stop('one image per card again')
                        del self.multi[key]
            return any(mw.busy for mw in self.multi.values())
        group = tuple(topo.workers[0])
        if not self._fits_worker(order[0][0], order[0][1], SimpleNamespace(gpu=group[0], gpus=group)):
            return False                 # 5.0.2: an image every card of the group cannot hold runs on a card it fits
        if any(self.workers.get(g) is not None and self.workers[g].busy for g in group):
            return True
        mw = self.multi.get(group)
        if mw is not None and mw.busy:
            return True
        if self._kept_waiting([self.workers[g] for g in group if g in self.workers] + ([mw] if mw is not None else [])):
            return True                  # 5.0.2 wave 4: a kept engine of these cards waits out its back-off
        for g in group:                                          
            w = self.workers.get(g)
            if w is not None and (w.proc is not None or w.fake is not None or w.state in ('ready', 'starting')):
                w.stop('the cards work on one image together')
        if mw is None:
            mw = self.multi[group] = MultiCardWorker(list(group), self.cfg, self.settings, self.log, self.mode,
                                                     shared_job=self._ensure_shared_job())
        jid, iid = order[0]
        if not self._admit(jid, iid, mw):
            return True
        name = self.store.item(jid, iid)['name']
        ctx = ItemContext(jid, iid, mw)
        self.ctx[(jid, iid)] = ctx
        mw.busy = True
        for g in group:
            if g in self.workers:
                self.workers[g].busy = True                      
        try:
            rec = self.store.update_item(jid, iid, state='preparing', message='Preparing', message_log_ref=None,
                                         gpu=group[0], cards=list(group), run=self._frozen_run(jid, iid, mw),
                                         if_state={'queued'}, event='item_dispatched',
                                         msg=f'{mw.name} started {name}', data={'gpu': group[0], 'cards': list(group)})
            if rec is None:
                raise StateError('the image left the queue before it could start')
            self.batch.started()
            t = threading.Thread(target=self._run_item_safe, args=(mw, ctx), name=f'item-{jid}-{iid}', daemon=True)
            self.threads[(jid, iid)] = t
            t.start()
        except BaseException:
            self.ctx.pop((jid, iid), None)
            self.threads.pop((jid, iid), None)
            self._charges().pop((jid, iid), None)
            mw.busy = False
            for g in group:
                if g in self.workers:
                    self.workers[g].busy = False
            raise
        return True

    def _paused_path(self):
        return Path(self.cfg.state_dir) / 'paused.json'

    def _load_paused(self):
        """The pause survives a restart (v6 E5): read back from the state folder; a file that cannot be read is logged and
        counts as not paused (nothing waits forever on an unreadable file)."""
        p = self._paused_path()
        if not p.exists():
            return None
        try:
            v = json.loads(p.read_text(encoding='utf8'))
            if not isinstance(v, dict) or not isinstance(v.get('images', []), list):
                raise ValueError('not a pause record')
            self.log.info('batch_paused_restored', 'The batch was paused when the app closed; it stays paused',
                          data={'paused': v})
            return v
        except (OSError, ValueError) as e:
            self.log.warn('pause_unreadable', f'The pause record could not be read, so the batch carries on: {e}',
                          data={'path': str(p)})
            return None

    def pause(self):
        """POST /api/pause (v6, UX direction E5): no new image starts, and each image on a card stops after the pass it is in
        (an image in its last pass finishes and saves as usual); finished passes are kept, so Resume (also after a
        restart) carries on from the next pass. Returns /health's `paused`."""
        with self._lock:
            if self.paused is None:
                self.paused = {'since': now_iso(), 'images': []}
            for (jid, iid), c in self.ctx.items():
                if c.worker_released:
                    continue
                c.pause_after_pass = True
                try:
                    it = self.store.item(jid, iid)
                except NotFound:
                    continue
                if it['state'] == 'running' and int(it.get('stage') or 0) + 1 < int(it.get('stages') or 1):
                    self.store.update_item(jid, iid, message='Pausing after this pass', if_state={'running'},
                                           event='pause_requested', msg=f'{it["name"]} pauses after this pass')
            atomic_write_json(self._paused_path(), self.paused)
        self.log.info('batch_paused', 'Paused: no new image starts; images on a card stop after their current pass',
                      data={'running': sum(1 for c in self.ctx.values() if not c.worker_released)})
        return self.pause_info()

    def resume(self):
        """POST /api/resume (v6 E5): the images the pause stopped go back to the front of the queue with their own settings
        and carry on from their next pass; images that were waiting start as before.
        An image whose thread is still freeing its card is taken over (requeue_item), and one the
        pause records only after this call carries on by itself (_end_paused). An image that cannot be queued again (its
        plan is refused now, or it is no longer in the list) leaves the pause as a plain stopped image with the reason, so
        its row can be queued again, changed or removed, and the reply lists it in `not_resumed`. While the app is closing
        the pause is kept (503), so it is still there at the next start."""
        if not self.accepting:
            raise ApiError(503, 'shutting_down', 'The app is closing. Try again in a moment.')
        with self._lock:
            was = self.paused or {'images': []}
            self.paused = None
            for c in self.ctx.values():
                c.pause_after_pass = False
            try:
                self._paused_path().unlink()
            except FileNotFoundError:
                pass
        back, skipped = [], []
        for ref in reversed(was.get('images') or []):
            jid, iid = ref.get('job_id'), ref.get('item_id')
            try:
                if self.store.item(jid, iid)['state'] != 'stopped':
                    continue
            except NotFound:
                continue
            try:
                self.requeue_item(jid, iid, front=True)
                back.append(ref)
            except (NotFound, ApiError) as e:
                reason = self._not_carried_on(jid, iid, e)
                if reason is not None:
                    skipped.append(dict(ref, reason=reason))
        self.log.info('batch_resumed', f'Resumed: {len(back)} paused image(s) carry on', data={'images': back,
                                                                                               'not_resumed': skipped})
        self.wake()
        return dict(self.pause_info(), not_resumed=skipped)

    def _not_carried_on(self, jid, iid, e):
        """An image the pause stopped that Resume cannot queue again becomes a plain stopped image: its message no
        longer reads "Paused after pass" (the window's mark of an image Resume carries on), so its row is not left held
        with no way out; its finished passes stay, and its work folder's date is now, so housekeeping keeps them as long
        as any image a person stopped. Returns the reason, or None when the image is gone."""
        reason = getattr(e, 'message', None) or str(e)
        try:
            name = self.store.item(jid, iid)['name']
        except NotFound:
            return None
        self.log.warn('resume_skipped', f'An image the pause stopped could not be queued again: {reason}', job=jid,
                      item=iid)
        try:
            if self.store.update_item(jid, iid, message=f'Resume could not carry this image on. {reason}',
                                      if_state={'stopped'}, event='item_stopped', level='warn',
                                      msg=f'{name} could not carry on after the pause: {reason}',
                                      data={'reason': reason}) is None:
                return None                      # queued again or cancelled meanwhile
        except (NotFound, StateError):
            return None
        try:
            os.utime(self.cfg.work_dir / jid / iid)
        except OSError:
            pass
        return reason

    def _drop_from_pause(self, jid, iid):
        """a cancelled image leaves the pause record, so /health's paused images are only the ones Resume carries on.
        The pause itself stays until Resume: the window's Stop batch cancels the batch's jobs, those held by the pause
        included, and then resumes, so the next batch does not wait for a Resume. Called with self._lock held."""
        p = getattr(self, 'paused', None)
        ref = {'job_id': jid, 'item_id': iid}
        if p is None or ref not in (p.get('images') or []):
            return
        p['images'] = [r for r in p['images'] if r != ref]
        try:
            atomic_write_json(self._paused_path(), p)
        except OSError as e:
            self.log.warn('pause_save_failed', f'The pause record could not be saved: {e}', job=jid, item=iid)

    def media_in_use(self, mid):
        """Why the image `mid` cannot leave the list now, or None (v6b:integrate-fix): a job holds it while it waits
        in the batch, is on a card or saving, waits to carry on after a restart ('batch'), or is held by Pause after a pass
        ('paused': Resume carries it on, and an image removed from under it was said as lost, its job left stopped)."""
        p = getattr(self, 'paused', None)
        held = {(r.get('job_id'), r.get('item_id')) for r in ((p or {}).get('images') or []) if isinstance(r, dict)}
        why = None
        for jid, iid, state in self.store.items_of_media(mid):
            if (jid, iid) in held:
                return 'paused'
            if state in ACTIVE or state in WAITING:
                why = 'batch'
        return why

    def pause_info(self):
        """/health engine.paused: whether the batch is paused, since when, and the images it stopped."""
        p = self.paused
        return {'paused': p is not None, 'since': None if p is None else p.get('since'),
                'images': [] if p is None else list(p.get('images') or []), 'after': 'pass'}

    def _end_paused(self, w, ctx, done, n):
        """An image stopped by the pause after its pass `done` of n: state stopped, finished passes kept for Resume."""
        jid, iid = ctx.jid, ctx.iid
        self.live.freeze(jid, iid, 'stopped')
        try:
            job = self.store.get(jid)
            it = next(x for x in job['items'] if x['id'] == iid)
        except (NotFound, StopIteration):
            return
        self._record(jid, iid, state='stopped', message=f'Paused after pass {done} of {n}', eta_s=None, gpu=None, cards=[],
                     stop_requested=False, ran_with=self._item_effective(job, it), ran_with_request=self._item_request(job, it),
                     event='item_paused', msg=f'Paused {it["name"]} after pass {done} of {n}', data={'passes_kept': done})
        with self._lock:
            ctx.paused_end = True              # Resume or Queue again may now take this image over
            if self.paused is not None:
                ref = {'job_id': jid, 'item_id': iid}
                if ref not in self.paused['images']:
                    self.paused['images'].append(ref)
                try:
                    atomic_write_json(self._paused_path(), self.paused)
                except OSError as e:
                    self.log.warn('pause_save_failed', f'The pause record could not be saved: {e}', job=jid, item=iid)
            else:
                # Resume came after this image's last pass check and before this record, so it found nothing of
                # this image to carry on; the image goes back to the queue once its card is free (_run_item_safe)
                ctx.carry_on = True
        if not ctx.worker_released:
            self._cleanup_item_worker_files(w, jid, iid)

    def _dispatch(self):
        with self._lock:
            if not self.accepting or self._mask_waiting or getattr(self, 'paused', None) is not None:   # v6 E5
                return
            if self._g1u_hold():             # 5.0.2 wave 3: the processor check runs alone, before its Large-image image
                return
            if self._split_on():
                if self._dispatch_split():
                    return
            else:
                if self._kept_waiting(self.multi.values()):        # 5.0.2 wave 4: never beside it
                    return
                
                
                for key, mw in list(self.multi.items()):
                    if not mw.busy:
                        mw.stop('each image runs on one card again')
                        del self.multi[key]
            while self._dispatch_lanes():
                pass                           # 5.0.2: an image a small card left for a free card it fits, then the rest

    def _dispatch_lanes(self):
        """One pass of the one-card engines over the queue (_dispatch, with self._lock held). True when an image started
        in this pass after another was left for a free card it fits (_fits_worker), so the cards passed over before it
        get the next pass; on cards over 24 GB nothing is left, and the pass is 5.0.1's loop.
        An engine that leaves a Classic image for a free card takes no later image in this pass: 5.0.1 starts the queue's
        first images, in order, and stops at the first one it cannot admit, so a later image taken first could hold the
        memory the left image needs, or end the pass before that card's turn. A Large-image image waits for a card it
        fits, busy or not, and the engine goes on to the next image."""
        left = started = False
        for g in sorted(self.workers):
            w = self.workers[g]
            if w.busy or (w.state == 'failed' and time.monotonic() < w.next_start_after):
                continue
            skip = set(self.ctx)
            nxt = self.store.next_queued(exclude=skip)
            while nxt is not None and not self._fits_worker(nxt[0], nxt[1], w):
                skip.add(nxt)              # 5.0.2: it waits for a free card whose graphics memory it fits
                left = True
                nxt = self.store.next_queued(exclude=skip) if self._large_image(*nxt) else None
            if nxt is None:
                if len(skip) > len(self.ctx):
                    continue
                return False
            jid, iid = nxt
            if not self._admit(jid, iid, w):
                return False
            name = self.store.item(jid, iid)['name']
            ctx = ItemContext(jid, iid, w)
            self.ctx[nxt] = ctx
            w.busy = True
            try:
                self._rebalance_caps()
                rec = self.store.update_item(jid, iid, state='preparing', message='Preparing', message_log_ref=None,
                                             gpu=g, cards=[g], run=self._frozen_run(jid, iid, w),
                                             if_state={'queued'}, event='item_dispatched',
                                             msg=f'GPU {g + 1} started {name}', data={'gpu': g})
                self.batch.started()
                if rec is None:
                    raise StateError('the image left the queue before it could start')
                t = threading.Thread(target=self._run_item_safe, args=(w, ctx), name=f'item-{jid}-{iid}', daemon=True)
                self.threads[nxt] = t
                t.start()
            except BaseException:
                
                self.ctx.pop(nxt, None)
                self.threads.pop(nxt, None)
                self._charges().pop(nxt, None)
                w.busy = False
                self._rebalance_caps()
                raise
            started = True
        return started and left

    
    def _rebalance_caps(self):
        """Each worker's own Job cap = the total cap minus the planned peaks of the images the OTHER workers are working on
        (see the module docstring). Called with self._lock held, whenever an image takes or frees a worker."""
        total = float(self.settings.get()['ram_cap_gb'])
        peaks = {}
        for (j, i), c in self.ctx.items():
            if c.worker_released:
                continue
            try:
                need = max(float(self.store.item(j, i)['plan'].get('peak_ram_gb') or 0.0), self._charges().get((j, i), 0.0))
            except NotFound:
                continue
            peaks[c.worker.gpu] = peaks.get(c.worker.gpu, 0.0) + need
        for g, w in self.workers.items():
            w.set_memory_cap(max(1.0, total - sum(p for gg, p in peaks.items() if gg != g)), total)

    
    def work_summary(self):
        """Counts of the images not finished yet, for the lifecycle log and the close reply."""
        counts = {'queued': 0, 'preparing': 0, 'running': 0, 'finishing': 0, 'interrupted': 0}
        for jid, iid in self.store.active_items():
            try:
                st = self.store.item(jid, iid)['state']
            except NotFound:
                continue
            counts[st] = counts.get(st, 0) + 1
        queued = 0
        for job in self.store.list(limit=200):
            if job.get('state') in TERMINAL:
                continue
            queued += sum(1 for it in job.get('items', []) if it.get('state') in ('queued', 'interrupted'))
        return {'images_running': counts['preparing'] + counts['running'], 'images_saving': counts['finishing'],
                'images_waiting': queued}

    def work_summary_busy(self):
        w = self.work_summary()
        return bool(w['images_running'] or w['images_saving'] or w['images_waiting'])

    def quiet(self):
        """Nothing to do and no engine running: the service may exit (lifecycle thread)."""
        with self._lock:
            if self.ctx or self._mask_inflight or self._mask_waiting or self._views_inflight or self._notifying:
                return False
            if any(w.busy or w.state in ('ready', 'starting', 'stopping') or w.proc is not None or w.fake is not None
                   for w in list(self.workers.values()) + list(self.multi.values())):
                return False
            if getattr(self, 'paused', None) is not None:
                return True        # Queued images wait for Resume, which the pause record keeps for the next start
        return self.store.next_queued() is None

    def _lifecycle_release(self):
        """Stop every worker at once when the app has closed (or "Finish in the background" was chosen) and no image needs a
        graphics card any more. Runs on the scheduler thread, which an image wakes when it frees its card."""
        lc = self.lifecycle
        reason = lc.release_reason() if lc is not None else None
        if reason is None:
            self._release_waiting = None
            return
        with self._lock:
            gpu_items = sum(1 for c in self.ctx.values() if not c.worker_released)
            # While the batch is paused its queued images wait for Resume, so they hold no card; the cards are freed
            # once no image is on one (Finish in the background resumes a paused batch: lifecycle.close_request)
            queued = getattr(self, 'paused', None) is None and self.store.next_queued(exclude=set(self.ctx)) is not None
            busy = sorted({g for w in list(self.workers.values()) + list(self.multi.values()) if w.busy
                           for g in getattr(w, 'gpus', (w.gpu,))})
            if gpu_items or queued or busy:
                waiting = (reason, gpu_items, queued, tuple(busy))
                if self._release_waiting != waiting:
                    self._release_waiting = waiting
                    self.log.info('release_waiting', 'The graphics cards are freed when the images still upscaling are done',
                                  data={'reason': reason, 'images_on_cards': gpu_items, 'images_queued': queued,
                                        'busy_cards': busy})
                return
            self._release_waiting = None
            stopped = []
            for w in list(self.workers.values()) + list(self.multi.values()):
                if w.proc is not None or w.fake is not None or w.state in ('ready', 'starting'):
                    w.stop('the app closed' if reason == 'app_closed' else 'the batch finished in the background')
                    stopped += list(getattr(w, 'gpus', (w.gpu,)))     
            stopped = sorted(set(stopped))
        lc.released(reason, stopped)

    def _work_left(self, exclude=None):
        with self._lock:
            if any(k != exclude for k in self.ctx):
                return True
        return self.store.next_queued(exclude={exclude} if exclude else ()) is not None

    def _work_running(self):
        """Work that keeps the PC busy now: _work_left, except that while the batch is paused only the images still on a card
        or still saving count (the queued images wait for Resume, so a paused batch lets the PC sleep)."""
        if getattr(self, 'paused', None) is not None:
            with self._lock:
                return bool(self.ctx)
        return self._work_left()

    def _sleep_check(self):
        """Hold off sleep while a batch runs (Settings hold_sleep); called on the scheduler thread, which keeps the request.
        A paused batch holds it only while an image is still on a card or saving."""
        want = bool(self.settings.get().get('hold_sleep', True)) and self._work_running()
        if want == self._sleep_held:
            return
        ok = True
        if self.mode == 'comfy' and os.name == 'nt':
            flags = ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if want else 0)
            ok = bool(ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint(flags)))
        self._sleep_held = want if ok else False
        self.log.info('sleep_held' if want else 'sleep_released', 'Sleep is held off while images upscale' if want else
                      'Sleep is allowed again', data={'ok': ok, 'applied': self.mode == 'comfy' and os.name == 'nt'})

    def _others_left(self, jid, iid):
        """Images other than (jid, iid) still to finish: on a card or saving (their thread may still be ending after
        their image is done, so a done one does not count) or queued."""
        with self._lock:
            for (j, i) in list(self.ctx):
                if (j, i) == (jid, iid):
                    continue
                try:
                    if self.store.item(j, i)['state'] not in TERMINAL:
                        return True
                except NotFound:
                    continue
        return self.store.next_queued(exclude={(jid, iid)}) is not None

    def _end_batch_first(self, jid, iid, state):
        """The image whose end ends a batch running in the background. The batch-end notification
        is shown before the image reads done (or failed): the window waiting in the tray closes the app the moment it reads
        that state, and the app's close ends the notification helper with it. True when this image was counted here, so
        the caller does not count it again. Never raises."""
        try:
            lc, batch = getattr(self, 'lifecycle', None), getattr(self, 'batch', None)
            if lc is None or batch is None or not lc.in_background() or batch.started_at is None                     or self._others_left(jid, iid):
                return False
            self._notifying = True
            try:
                batch.finished(state, False)
                batch.idle()
            finally:
                self._notifying = False
            lc.batch_ended()
            return True
        except Exception as e:    # the image's own end is written whatever happens here
            self.log.exception('notify_failed', 'The batch-end notification could not be sent', e, job=jid, item=iid)
            return False

    def _batch_check(self):
        """The batch's end: the Windows notification when the window is gone (service/notify.py)."""
        if self.batch.started_at is None or self._work_left():
            return
        self._notifying = True
        try:
            self.batch.idle()
        finally:
            self._notifying = False
        if self.lifecycle is not None:     
            self.lifecycle.batch_ended()

    def _idle_check(self):
        self._sleep_check()
        self._batch_check()
        self._lifecycle_release()
        idle = self.settings.get()['idle_minutes'] * 60
        with self._lock:
            queued = self.store.next_queued(exclude=set(self.ctx)) is not None
            for w in list(self.workers.values()) + list(self.multi.values()):
                if w.state == 'ready' and not w.busy and time.monotonic() - w.last_used > idle:
                    w.stop(f'idle for {idle / 60:.0f} min')
                elif w.state == 'failed' and not w.busy:
                    clean = w.preflight_failed and not self.problems(engine_only=True)
                    if clean or (not queued and time.monotonic() >= w.next_start_after):
                        self._reset_worker(w, 'the problem has cleared' if clean else 'nothing is waiting for it')

    def _reset_worker(self, w, why):
        self.log.info('worker_reset', f'The engine on GPU {w.gpu + 1} is ready to try again ({why})',
                      data={'gpu': w.gpu, 'problem': w.problem, 'why': why})
        w.state, w.problem, w.problem_ref, w.preflight_failed = 'stopped', None, None, False
        w.next_start_after = 0.0

    def retry_engine(self):
        """POST /api/engine/retry: forget start failures and their back-off, re-check paths now, wake the scheduler."""
        with self._lock:
            n = 0
            for w in self.workers.values():
                if w.state == 'failed' and not w.busy:
                    w.start_failures = 0
                    self._reset_worker(w, 'asked to try again')
                    n += 1
        started = time.monotonic()
        self.invalidate_problems()                
        while time.monotonic() - started < 5.0:
            snap = self._snapshot()
            if snap is not None and snap['t'] >= started:
                break
            time.sleep(0.05)
        self.wake()
        self.log.info('engine_retry', 'Trying the engine again' if n else 'Checked the engine again', data={'reset': n})
        return self.health()

    def shutdown(self, timeout=30.0):
        with self._lock:
            self.accepting = False
            ctxs = list(self.ctx.values())
            threads = list(self.threads.values())
            for c in ctxs:
                c.shutdown = True
        if getattr(self, 'g1u', None) is not None:
            self.g1u.stop()                 # 5.0.2 wave 3: a running processor check stops now (its table is never read)
        self.log.info('runner_shutdown', 'Stopping: running images will continue next time')
        deadline = time.monotonic() + timeout


        with self._lock:
            on_card = [t for (k, t) in list(self.threads.items()) if k in self.ctx and not self.ctx[k].worker_released]
        for t in on_card:
            t.join(max(0.0, deadline - time.monotonic()))
        with self._lock:
            workers = list(self.workers.values()) + list(self.multi.values())
        for w in workers:
            w.stop('service shutdown', kill=False)
        for t in threads:
            t.join(max(0.0, deadline - time.monotonic()))
        self._stop.set()
        self._wake.set()
        self._snap_wake.set()
        if self._thread is not None:
            self._thread.join(5.0)
        if self._sleep_held:            
            self._sleep_held = False
            self.log.info('sleep_released', 'Sleep is allowed again', data={'why': 'service shutdown'})
        with self._lock:
            workers = list(self.workers.values()) + list(self.multi.values())
        for w in workers:               
            w.stop('service shutdown', kill=False)
        if self.shared_job is not None:
            self.shared_job.close()
        try:
            self.store.flush()
        except OSError as e:
            self.log.error('shutdown_flush_failed', f'Progress could not be saved at exit: {e}')
        still = [t.name for t in threads if t.is_alive()]
        if still:
            self.log.warn('shutdown_threads_left', 'Some images were still saving at exit; they are recovered next start',
                          data={'threads': still})

    
    def create_job(self, body):
        if not self.accepting:
            raise ApiError(503, 'shutting_down', 'The app is closing. Try again in a moment.')
        if not isinstance(body, dict):
            raise ApiError(400, 'bad_request', 'The request must be a JSON object.')
        unknown = set(body) - {'client_request_id', 'media_ids', 'settings', 'output_dir', 'dev_force_engine',
                               'dev_keep_planes'}
        if unknown:
            raise ApiError(400, 'bad_request', 'Unsupported fields: ' + ', '.join(sorted(unknown)))
        force = self._dev_force(body)
        keep_planes = self._dev_keep_planes(body)
        rid = body.get('client_request_id')
        if not isinstance(rid, str) or not REQUEST_ID_RE.match(rid):
            raise ApiError(400, 'bad_request', 'client_request_id must be 32 lowercase hexadecimal characters.')
        body_hash = sha256_bytes(canonical_json(body))
        try:
            existing = self.store.find_request(rid, body_hash)
        except Conflict as e:
            raise ApiError(409, 'request_conflict', 'This request id was already used for a different upscale.',
                           data={'job_id': str(e)})
        if existing is not None:
            self.log.info('job_request_repeat', 'Repeated request returned the existing job', job=existing['id'])
            return existing, False
        mids = body.get('media_ids')
        if not isinstance(mids, list) or not mids or not all(isinstance(m, str) for m in mids):
            raise ApiError(400, 'bad_request', 'Choose at least one image (media_ids must be a list of image ids).')
        if len(mids) > 1000:
            raise ApiError(400, 'bad_request', 'A batch can hold at most 1000 images.')
        recs = []
        for m in mids:
            try:
                recs.append(self.media.get(m))
            except KeyError:
                raise ApiError(400, 'unknown_image', 'One of the images is no longer in the list. Add it again.',
                               data={'media_id': m})
        settings = body.get('settings', {})
        if not isinstance(settings, dict):
            raise ApiError(400, 'bad_settings', 'Settings must be a JSON object.')
        self._refuse_turbo(settings)
        try:
            params, effective = resolve_settings(settings, halo=ui_facts.halo_listed(self))
        except controls.ControlError as e:
            raise ApiError(400, 'bad_settings', plain_control_error(e), data={'detail': str(e)})
        self._check_mode(effective)
        if force and effective.get('mode') == TURBO_MODE:      # Turbo has no Large-image graph (engine/executor.py 'mode')
            raise ApiError(400, 'turbo_unavailable', engine_options.TURBO_REFUSALS['classic_only'],
                           data={'reason': 'classic_only'})
        out_dir = body.get('output_dir') or self.settings.get()['output_dir']
        if not isinstance(out_dir, str) or not Path(out_dir).is_absolute():
            raise ApiError(400, 'bad_output_dir', 'The output folder must be a full folder path.')
        try:
            probe_writable(out_dir)
        except SettingsError as e:
            raise ApiError(400, 'bad_output_dir', str(e))
        scale, fmt = effective['scale'], effective['output_format']
        ram_cap = float(self.settings.get()['ram_cap_gb'])
        items, refusals, out_bytes, work_bytes = [], [], 0, 0
        fast_now = self.fast_info() if effective.get('mode') == 'fast' else None
        turbo_now = self.turbo_info() if effective.get('mode') == TURBO_MODE else None
        fast_refused = []
        self._g1u_settle([(r['width'], r['height']) for r in recs], scale, ram_cap, force, SUBMIT_TABLE_WAIT_S)
        for i, rec in enumerate(recs):
            plan = self._planned(rec, scale, ram_cap, force, mode=effective.get('mode', 'standard'),
                                 halo=bool(params.get('halo_reduction')), params=params)
            if turbo_now is not None:    # Turbo's own limits first, in its words (its memory figure, its tested size)
                bad = engine_options.turbo_refusal(effective, turbo_now, plan, ram_cap)
                if bad is not None:
                    fast_refused.append((rec['name'], bad, rec['id']))
                    continue
            reason = plan.reason if not plan.ok else ram_refusal(plan, ram_cap)
            by_plan = bool(reason)               # the planner's or the memory cap's: only these can the table lift (S4)
            if not reason:                       # 5.0.2: graphics memory, before the start
                reason = self._vram_refusal(plan, protect=bool(params.get('protect_terms')), mode=effective.get('mode'))
            if not reason:                       # 5.0.2: physical memory beside commit (a Large-image plan's planes)
                reason = self._physical_refusal(plan, params)
            if reason:
                if by_plan:
                    reason += self._probe_note(rec, scale, ram_cap, effective.get('mode', 'standard'), plan, params)
                refusals.append(f'{rec["name"]} ({reason})')
                continue
            if fast_now is not None:
                bad = engine_options.fast_refusal(effective, fast_now, plan)
                if bad is not None:
                    fast_refused.append((rec['name'], bad, rec['id']))
                    continue
            ow, oh = plan.output_size
            ch = 4 if rec['alpha'] and fmt != 'jpeg' else 3
            out_bytes += ow * oh * ch * (2 if fmt in ('png16', 'tiff16') else 1)
            work_bytes = max(work_bytes, sum(s.output_size[0] * s.output_size[1] * 3 for s in plan.stages))
            if plan.engine == 'banded':          # the live planes of its largest stage (engine design section 2.3)
                work_bytes = max(work_bytes, int(max(s.disk_gb for s in plan.stages) * 1e9 * 1.1))
                if keep_planes:                  # 5.0.2 wave 3, developer builds: every stage's planes are kept
                    work_bytes = max(work_bytes, int(sum(s.disk_gb for s in plan.stages) * 1e9 * 1.1))
            notes = list(rec.get('notes') or []) + halo_notes(plan, params)
            vram_note = self._vram_note(plan, protect=bool(params.get('protect_terms')))
            if vram_note:                        # 5.0.2: runs as in 5.0.1, partly in shared memory (VRAM_SPILL_NOTE)
                notes.append(vram_note)
            if rec['alpha'] and fmt == 'jpeg':
                notes.append('JPEG has no transparency: the transparent areas are filled. Choose PNG or TIFF to keep them.')
            if rec.get('duplicate_of'):
                notes.append('This file is identical to another image in the list.')
            n = len(plan.stages)
            mid = rec['id']
            items.append({'id': f'i{i + 1:03d}', 'media_id': mid, 'source': rec['path'], 'name': rec['name'],
                          'size': [rec['width'], rec['height']], 'alpha': rec['alpha'], 'sha256': rec['sha256'],
                          'format': rec['format'], 'bit_depth': rec['bit_depth'], 'plan': plan.to_dict(),
                          'engine': ui_facts.item_engine(plan), 'state': 'queued', 'stage_index': 0, 'stage': 0, 'stages': n, 'stages_done': 0,
                          'stage_progress': 0.0, 'progress': 0.0, 'progress_estimated': False, 'eta_s': None,
                          'message': 'Waiting', 'message_log_ref': None, 'output': None, 'sidecar': None, 'error': None,
                          'notes': notes, 'cancel_requested': False, 'publishing': None, 'result_ready': False,
                          'thumb_url': f'/api/media/{mid}/thumb', 'proxy_url': f'/api/media/{mid}/proxy',
                          'timings': {'queued': now_iso(), 'stages': []}, 'history': [{'ts': now_iso(), 'state': 'queued'}]})
        if refusals:
            raise ApiError(400, 'plan_refused', f'These images cannot be upscaled {scale}×: ' + '; '.join(refusals),
                           data={'refused': refusals})
        if fast_refused:
            
            (reason, message) = fast_refused[0][1]
            # ones refused for their size or this computer's memory to Redux and starts the rest; names alone can repeat.
            # Turbo's refusals are said the same way, as turbo_unavailable
            raise ApiError(400, 'turbo_unavailable' if turbo_now is not None else 'fast_unavailable', message,
                           data={'reason': reason, 'refused': [name for name, _, _ in fast_refused],
                                 'refused_ids': [{'media_id': mid, 'reason': bad[0]} for _, bad, mid in fast_refused]})
        self._check_names(out_dir, items, fmt, effective.get('mode'))
        self._check_free(out_dir, out_bytes * 1.05 + 0.25 * GB, 'the output folder')
        self._check_free(self.cfg.work_dir, work_bytes * 1.2 + 1 * GB, 'the app work folder')
        jid = new_id('j')
        job = {'id': jid, 'created': now_iso(), 'client_request_id': rid, 'body_hash': body_hash, 'settings': settings,
               'effective': effective, 'output_dir': str(Path(out_dir)), 'output_format': fmt, 'items': items,
               'app_version': VERSION, 'node_pack_sha256': self.node_pack.get('tree_sha256'), 'engine_mode': self.mode,
               'eta_factor': self._run_would(None, None, effective.get('mode', 'standard'))['factor']}
        if force:
            job['dev_force_engine'] = force
        if keep_planes:
            job['dev_keep_planes'] = True
        work = self.cfg.work_dir / jid
        try:
            for it in items:
                self.media.copy_for_job(it['media_id'], work / it['id'])
            rec, created = self.store.create(job)
        except Conflict as e:
            shutil.rmtree(work, ignore_errors=True)
            raise ApiError(409, 'request_conflict', 'This request id was already used for a different upscale.',
                           data={'job_id': str(e)})
        except BaseException:
            shutil.rmtree(work, ignore_errors=True)
            raise
        if not created:
            shutil.rmtree(work, ignore_errors=True)
        self.wake()
        return rec, created

    def _check_names(self, out_dir, items, fmt, mode):
        """Refuse, before anything runs, a job whose save would meet Windows' path limit in its output folder (the
        whole render would run first, then wait for the folder for ever). Only paths over MAX_PATH_CHARS are probed, with
        a file of that length, so a PC or drive that takes long paths is not refused."""
        over = []
        for it in items:
            n = longest_output_path(out_dir, it['name'], (it.get('plan') or {}).get('factor'), fmt, mode)
            if n > MAX_PATH_CHARS:
                over.append((it, n))
        if not over or long_path_writable(out_dir, max(n for _, n in over)):
            return
        names = [it['name'] for it, _ in over]
        text = (NAME_TOO_LONG_ONE.format(name=names[0], limit=MAX_PATH_CHARS) if len(names) == 1 else
                NAME_TOO_LONG_MANY.format(n=len(names), names=', '.join(names), limit=MAX_PATH_CHARS))
        self.log.warn('name_too_long', text, data={'output_dir': str(out_dir), 'longest': max(n for _, n in over)})
        raise ApiError(400, 'name_too_long', text,
                       data={'limit': MAX_PATH_CHARS,
                             'refused_ids': [{'media_id': it['media_id'], 'reason': 'name_too_long', 'chars': n}
                                             for it, n in over]})

    def estimate(self, body):
        """POST /api/estimate (v6, UX direction E7, B-E7): about how long each mode would take for these images with these
        settings, on the cards in use now, before a run. Per mode: the planner's minutes times the mode's factor (the same
        figures as each plan's `finish`); one image alone takes the cards the split policy would give it (`finish.single`),
        a batch runs one image per card (the one-card minutes spread over the cards), as far as the memory cap lets the
        images run together (memory_spread; `at_once` says how many run together at most). Images a mode cannot make
        are listed with the service's own sentence. Turbo has its own row while it is on (one card per image, its Look
        Default, its time not measured); off, it reads unavailable, as before Turbo existed. Nothing is started or stored.
        v6b:engine-fix: the engine starts the batch will make are counted (engine_options.with_engine_starts): on
        32 GB and 48 GB PCs every classic image after the first in its engine starts the engine again (finish
        `engine_start_s`), spread over the cards."""
        if not isinstance(body, dict):
            raise ApiError(400, 'bad_request', 'Send {media_ids: [...], settings: {...}}.')
        unknown = set(body) - {'media_ids', 'settings'}
        if unknown:
            raise ApiError(400, 'bad_request', 'Unsupported fields: ' + ', '.join(sorted(unknown)))
        mids = body.get('media_ids')
        if not isinstance(mids, list) or not mids or not all(isinstance(m, str) for m in mids) or len(mids) > 1000:
            raise ApiError(400, 'bad_request', 'Choose 1 to 1000 images (media_ids must be a list of image ids).')
        settings = body.get('settings', {})
        if not isinstance(settings, dict):
            raise ApiError(400, 'bad_settings', 'Settings must be a JSON object.')
        req = {k: v for k, v in settings.items() if k != 'mode'}
        try:
            params, eff = resolve_settings(req, halo=ui_facts.halo_listed(self))
        except controls.ControlError as e:
            raise ApiError(400, 'bad_settings', plain_control_error(e), data={'detail': str(e)})
        scale, cap = eff['scale'], float(self.settings.get()['ram_cap_gb'])
        fast_now = self.fast_info()
        # v6 Turbo, while it is on: its own row, at Turbo's Look (Default) and on one card (engine_options.turbo_refusal)
        turbo_now = self.turbo_info() if engine_options.turbo_proven() else None
        n_cards = max(1, len(self.settings.get()['gpus'] or [0]))
        keys = ('standard', 'fast') + (('turbo',) if turbo_now is not None else ())
        rows = {k: [] for k in keys}
        fresh = {k: 0 for k in keys}             # v6: images that start a fresh engine after another in theirs
        refused = {k: [] for k in keys}
        profiles, warns = ui_facts.runner_profiles(self), {k: [] for k in keys}     # v6 early lane (plan 2.3)
        for m in mids:
            try:
                rec = self.media.get(m)
            except KeyError:
                for k in refused:
                    refused[k].append({'media_id': m, 'reason': 'This image is no longer in the list. Add it again.'})
                continue
            # as a job plans it (5.0.2: the Large-image engine, Halo Reduction); unbound, so a stub runner can estimate
            plan = Runner._planned(self, rec, scale, cap, None, halo=bool(params.get('halo_reduction')), params=params)
            reason = plan.reason if not plan.ok else ram_refusal(plan, cap)
            if not reason and isinstance(self, Runner):    # 5.0.2: the graphics and physical memory checks of a start
                reason = (self._vram_refusal(plan, protect=bool(params.get('protect_terms')), mode='standard')
                          or self._physical_refusal(plan, params))
            if reason:
                for k in refused:
                    refused[k].append({'media_id': m, 'reason': reason})
                continue
            fin = self.finish_info(plan.minutes, plan)
            peak = float(getattr(plan, 'peak_ram_gb', 0.0) or 0.0)       # what _admit counts for it
            rows['standard'].append((fin['standard']['minutes'], fin['single']['standard'], peak))
            fresh['standard'] += bool(fin.get('engine_start_s'))
            warns['standard'].append(ui_facts.plan_warnings(plan, cap, profiles))
            bad = engine_options.fast_refusal(dict(eff, mode='fast'), fast_now, plan)
            if bad is not None or fin.get('fast') is None:
                refused['fast'].append({'media_id': m, 'reason': bad[1] if bad else engine_options.FAST_REFUSAL})
            else:
                rows['fast'].append((fin['fast']['minutes'], fin['single']['fast'], peak))
                fresh['fast'] += bool(fin.get('engine_start_s'))
                warns['fast'].append(warns['standard'][-1])
            if turbo_now is not None:
                bad = engine_options.turbo_refusal(dict(eff, mode=TURBO_MODE, scale=scale), turbo_now, plan, cap)
                if bad is not None or fin.get('turbo') is None:
                    refused['turbo'].append({'media_id': m, 'reason': bad[1] if bad else
                                             engine_options.TURBO_REFUSALS['no_recipe']})
                else:
                    # Turbo's own plan (its peak, its engine starts, its warnings), not Redux's (turbo:impl-fix)
                    own = Runner._planned(self, rec, scale, cap, None, mode=TURBO_MODE,
                                          halo=bool(params.get('halo_reduction')), params=params)
                    rows['turbo'].append((fin['turbo']['minutes'], fin['single']['turbo'],
                                          float(getattr(own, 'peak_ram_gb', 0.0) or 0.0)))
                    fresh['turbo'] += bool(engine_options.starts_fresh(own, cap))
                    warns['turbo'].append(ui_facts.plan_warnings(own, cap, profiles))

        def total(rs):
            if not rs:
                return None, 0, 0
            if len(rs) == 1:
                return rs[0][1]['minutes'], int(rs[0][1].get('cards') or 1), 1
            # the one-card minutes spread over the cards only as far as the memory cap lets the images run together
            # (Runner._admit holds an image while the planned peaks running and its own exceed the cap)
            spread, at_once = memory_spread([(x, p) for x, _, p in rs], n_cards, cap)
            return round(spread, 1), 1, at_once
        modes = {}
        warm_now = any(getattr(w, 'warm_classic', False) for w in (getattr(self, 'workers', None) or {}).values())
        for key in keys:
            minutes, cards, at_once = total(rows[key])
            # engine-fix's rule, unchanged by the memory spread: the first image on each card starts no fresh
            # engine, and the starts are spread over the cards (a batch the cap holds to fewer images at once on a
            # multi-card 32 or 48 GB PC is the one case where this is approximate; v6b:integrate, open)
            minutes = engine_options.with_engine_starts(minutes, fresh[key], len(rows[key]), n_cards, warm_now)
            now = {'standard': None, 'fast': fast_now, 'turbo': turbo_now}[key]
            modes[key] = {'available': key == 'standard' or bool(now['available']), 'minutes': minutes,
                          'images': len(rows[key]), 'cards_per_image': cards or None, 'at_once': at_once or None,
                          'refused': refused[key],
                          'reason': None if key == 'standard' else now.get('reason'),
                          'message': None if key == 'standard' else now.get('message')}
            modes[key].update(ui_facts.mode_facts(modes[key]['available'], minutes, warns[key], profiles))
            if key == 'turbo':                   # a paper factor until PT1 measures Turbo's own time
                modes[key]['measured'] = False
        if turbo_now is None:
            t = engine_options.turbo_info()
            modes['turbo'] = {'available': False, 'minutes': None, 'images': 0, 'cards_per_image': None, 'at_once': None,
                              'refused': [],
                              'reason': t['reason'], 'message': t['message'], **ui_facts.mode_facts(False, None, [], profiles)}
        return {'scale': scale, 'images': len(mids), 'cards': n_cards, 'modes': modes,
                'basis': "the planner's minutes times each mode's factor; times are about"}
    def _dev_force(self, body):
        """The developer-only force switch (engine design section 3, G0g): None, or 'banded' in a developer build. A release
        build refuses a job that carries the field."""
        if 'dev_force_engine' not in body:
            return None
        if not build_channel.is_dev():
            self.log.warn('dev_setting_refused', 'A job asked for a developer setting this build does not have',
                          data={'field': 'dev_force_engine'})
            raise ApiError(400, 'dev_setting', build_channel.DEV_SETTING_REFUSED)
        force = body.get('dev_force_engine')
        if force not in build_channel.FORCE_VALUES:
            raise ApiError(400, 'bad_request', "dev_force_engine must be 'banded'.")
        return force

    def _planned(self, rec, scale, ram_cap, force=None, mode='standard', halo=False, params=None):
        """planner.plan for an image; in a developer build with the force switch, the Classic engine's own plan run through
        the Large-image engine (banded_plan.plan_forced) in the job's run mode ('standard' Redux or 'fast' Bolt; contract
        bolt). halo: the job's Halo Reduction (beta) setting (a Large-image plan counts it on its last pass). v6: with
        engine_options.bes_every_plan_on (off until v6's proof), the Large-image engine runs the plan 5.0.1 makes; when it
        cannot run it here, for the planner's reasons (engine/executor.py) or the service's own (_replace_problem: graphics
        memory, physical memory, the work drive, the processor check), the classic plan runs and says why, so a plan 5.0.1
        runs is never refused because of the executor. params: the job's resolved parameters (protect), for those checks.
        v6b:engine-fix: the run mode also reaches a plan with Halo Reduction (beta), whose clamp may move a classic
        plan to the Large-image engine (executor.halo_route, Redux only); such a plan meets the same checks and falls back to
        the classic plan, the option withheld."""
        withheld = bool(halo) and mode == TURBO_MODE and not engine_options.turbo_halo_on()
        if withheld:                                 # v6 Turbo: the option is its own row (PT3-H); the plan runs without it
            halo = False
        if mode == TURBO_MODE and force != 'banded' and int(scale) == 2:
            # v6 Turbo: its own plan, never Redux's or Bolt's (one 2x stage at supersample 2 within
            # its render cap, its own memory term, never the Large-image engine, which has no Turbo graph); a plan over the
            # cap keeps its supersample and is refused for memory with its own figure (engine_options.turbo_plan_reason)
            plan = engine_options.turbo_plan(rec['width'], rec['height'], scale, ram_cap, halo=halo)
            if engine_options.bes_every_plan_on():   # REPLACE: the classic executor runs it and says why (executor 'mode')
                plan = executor.replace(plan, float(ram_cap), TURBO_MODE)
            if withheld:
                plan.halo_turbo_withheld = True
            return plan
        speed = engine_options.speed_port_on()       # v6: the speed port's memory term while the port may run (make_plan)
        replace = force != 'banded' and engine_options.bes_every_plan_on()
        kw = dict(speed_port=speed, **({'replace': True, 'mode': mode or 'standard', 'fuller': engine_options.fuller_plan_on()}
                                       if replace else {'mode': mode or 'standard'} if halo and force != 'banded' else {}))
        if not halo:
            plan = planner.plan(rec['width'], rec['height'], scale, ram_cap_gb=ram_cap, **kw)
        else:
            plan = planner.plan(rec['width'], rec['height'], scale, ram_cap_gb=ram_cap, halo_reduction=True, **kw)
        if force == 'banded' and (getattr(plan, 'banded', None) or {}).get('replace_plan') == 'halo':
            plan = plan.classic_plan       # a forced developer job runs 5.0.2's forced plan in its own mode, not the route
        if executor.is_replace(plan) and isinstance(self, Runner):     # REPLACE's plans and the halo route's
            why = self._replace_problem(plan, params, mode)
            if why:
                plan = executor.fallback(plan.classic_plan, why)
                if speed:
                    planner.mark_speed(plan, ram_cap)
        if force == 'banded' and build_channel.is_dev() and plan.ok and plan.engine == 'classic':
            plan = (banded_plan.plan_forced(plan, ram_cap, mode=mode or 'standard') if not halo else
                    banded_plan.plan_forced(plan, ram_cap, mode=mode or 'standard', halo=True))
        if withheld:
            plan.halo_turbo_withheld = True
        return plan

    def _replace_problem(self, plan, params=None, mode=None):
        """The service's reason a Large-image plan made in place of the classic executor cannot run here (an
        engine/executor.FALLBACKS key), or None: the graphics-memory and physical-memory checks a Large-image plan meets at
        the start, the work drive's free space for its planes, and the processor check of the finish's tables (a first
        start never waits for it: the classic plan runs at once)."""
        params = params or {}
        if self._vram_refusal(plan, protect=bool(params.get('protect_terms', True)), mode=mode):
            return 'graphics_memory'
        if self._physical_refusal(plan, params):
            return 'physical_memory'
        need = int(max((getattr(s, 'disk_gb', 0) or 0) for s in plan.stages) * 1e9 * 1.1)
        try:
            if shutil.disk_usage(self.cfg.work_dir).free < need * 1.2 + 1 * GB:
                return 'work_disk'
        except OSError:
            return 'work_disk'
        g = getattr(self, 'g1u', None)
        if g is not None and g.enabled and not g.ready.is_set():
            return 'processor_check'
        return None

    def _dev_keep_planes(self, body):
        """The developer-only keep-planes switch: False, or True in a developer build
        (each Large-image stage's planes and stage file are kept under the item's work folder, kept/, until the item is
        cleared). A release build refuses a job that carries the field, at submit, in plain words (as G0g)."""
        if 'dev_keep_planes' not in body:
            return False
        if not build_channel.is_dev():
            self.log.warn('dev_setting_refused', 'A job asked for a developer setting this build does not have',
                          data={'field': 'dev_keep_planes'})
            raise ApiError(400, 'dev_setting', build_channel.DEV_SETTING_REFUSED)
        keep = body.get('dev_keep_planes')
        if not isinstance(keep, bool):
            raise ApiError(400, 'bad_request', 'dev_keep_planes must be true or false.')
        return keep

    # --- 5.0.2 wave 3: the start-up probe of the banded exact finish (G1u; contracts.g1u; service/bxf_probe.py) -------------
    def _media_ram_cap(self):
        """The memory cap a plan card is planned at (service/media.py scales_for). It never waits for the Large-image table
        a first start, counts tier 3."""
        return self.settings.get()['ram_cap_gb']

    def _table_matters(self, width, height, scale, ram_cap, force=None):
        """True when the Large-image table can change this image's plan: planner.plan asks the Large-image engine (5.0.1
        does not accept the image on this computer as it stands) and that engine takes the size on this machine class
        (class_limit_mp: the release sizes, by the RAM rule), or a developer build forces it. A plan 5.0.1 makes never depends
        on the table."""
        if force == 'banded' and build_channel.is_dev():
            return True
        mc = banded_plan.machine_class(float(ram_cap))
        if mc is None:
            return False
        if int(width) * int(height) * int(scale) ** 2 / 1e6 > banded_plan.class_limit_mp(mc):
            return False
        try:
            p = planner.plan_501(int(width), int(height), int(scale), ram_cap_gb=float(ram_cap))
        except (TypeError, ValueError):
            return True
        return not (p.ok and p.peak_ram_gb <= float(ram_cap))

    def _g1u_settle(self, sizes, scale, ram_cap, force=None, timeout=None):
        """Before images are planned, never under Runner._lock: while the engine runtime's table is still being read (a first
        start), wait for it (bounded: timeout, else SUBMIT_TABLE_WAIT_S) only when one of these (width, height) plans can
        depend on it (_table_matters). A plan made after the bound counts tier 3, and its queued image is planned again
        when the table lands."""
        g = getattr(self, 'g1u', None)
        if g is None or not g.enabled or g.ready.is_set():
            return True
        if any(self._table_matters(w, h, scale, ram_cap, force) for w, h in sizes):
            return g.wait_ready(SUBMIT_TABLE_WAIT_S if timeout is None else timeout)
        return True

    def _g1u_settle_refs(self, refs, settings=None, as_before=False, timeout=None):
        """_g1u_settle for a requeue or a settings change, before it takes Runner._lock (which it plans under): the images'
        sizes and scales as that change will plan them (bounded: timeout, else CHANGE_TABLE_WAIT_S). Unreadable references
        are skipped (the change itself refuses them)."""
        g = getattr(self, 'g1u', None)
        if g is None or not g.enabled or g.ready.is_set():
            return True
        timeout = CHANGE_TABLE_WAIT_S if timeout is None else timeout
        ram_cap = float(self.settings.get()['ram_cap_gb'])
        for jid, iid in refs:
            try:
                job = self.store.get(jid)
                it = next(x for x in job['items'] if x['id'] == iid)
                rec = self.media.get(it['media_id'])
                if settings is not None:
                    req = settings
                elif as_before:
                    req = it.get('ran_with_request') or self._item_request(job, it)
                else:
                    req = self._item_request(job, it)
                _, eff = resolve_settings(req, halo=ui_facts.halo_listed(self))
                if self._table_matters(rec['width'], rec['height'], eff['scale'], ram_cap, job.get('dev_force_engine')):
                    return g.wait_ready(timeout)
            except Exception:
                continue
        return True

    def _probe_band(self, plan):
        """The band budget a Large-image plan's finish runs at (its constant, else its machine class's)."""
        c = (plan or {}).get('banded') or {}
        if c.get('bxf_band_gb') is not None:
            return float(c['bxf_band_gb'])
        mc = c.get('machine_class') or banded_plan.machine_class(float(self.settings.get()['ram_cap_gb']))
        return float(banded_plan.MACHINE_CLASSES[mc]['band_gb']) if mc in banded_plan.MACHINE_CLASSES else None

    def _probe_widths_of(self, job, it):
        """The finish widths a queued Large-image image needs probed: banded_plan.probe_widths for its size (contracts.g1u)
        and its stored stages' own finish widths (a forced developer plan's stages are the classic plan's)."""
        plan = it.get('plan') or {}
        widths = set()
        fn = getattr(banded_plan, 'probe_widths', None)
        if fn is not None and it.get('size'):
            try:
                w, h = (int(v) for v in it['size'])
                widths |= {int(x) for x in fn(w, h, int(plan['factor']), float(self.settings.get()['ram_cap_gb']),
                                              mode=self._item_mode(job, it))}
            except (TypeError, ValueError, KeyError):
                pass
        for st in plan.get('stages') or []:
            try:
                widths.add(int(banded_plan.finish_size(st)[0]))
            except (TypeError, ValueError, KeyError):
                pass
        return sorted(widths)

    def _probe_wanted(self, job, it):
        """(widths, band_gb) when this queued image is a Large-image plan made without a table (tier 3) that the probe could
        move to the banded finish, else None."""
        g = getattr(self, 'g1u', None)
        plan = it.get('plan') or {}
        if g is None or not g.enabled or not banded_plan.is_banded(plan):
            return None
        if banded_runner.finish_tier_of(plan) == 'bxf':
            return None
        band = self._probe_band(plan)
        widths = self._probe_widths_of(job, it)
        if band is None or not g.probe_needed(widths, band):
            return None
        return widths, band

    @staticmethod
    def _banded_class_admits(nominal, cls):
        """True when the Large-image engine takes a card of this nominal GB in this memory class (8 GB or more; the 8 GB
        class, 10 and 11 GB cards included, once its emulation passes)."""
        return cls is not None and nominal >= vram_model.BANDED_MIN_CARD_GB and (cls != 8 or vram_model.EIGHT_GB_PROVEN)

    def _cards_refuse_large(self, out_w, out_h):
        """True when every card in use refuses a Large-image plan of this result whatever its stages: by the card's memory
        class, or by the class's render limit, which the result alone passes (a stage renders at least its output, its
        supersample being 1 or more). False when no card was read (as _vram_refusal: nothing is refused then)."""
        rows = self._enabled_cards()
        if not rows:
            return False
        mp = int(out_w) * int(out_h) / 1e6
        for c in rows:
            nominal = vram_model.nominal_gb(c.get('mem_total_gb'))
            if nominal is None:
                return False
            cls = vram_model.banded_class_gb(nominal)
            if self._banded_class_admits(nominal, cls) and mp <= vram_model.render_limit_mp(cls):
                return False
        return True

    def _probe_note(self, rec, scale, ram_cap, mode, plan, params=None):
        """A planner or memory-cap refusal's extra sentence when the only thing between this image and a Large-image plan
        is the processor check (_probe_lift), and the check is asked for: it runs when the app is free. Planned before the
        engine runtime's table landed (the bounded wait ran out on a first start), it says so instead. '' otherwise (every
        refusal 5.0.1 gives stays as it is)."""
        lift = self._probe_lift(rec, scale, ram_cap, mode, params)
        if lift is None:
            return ''
        if lift['code'] == 'probe_reading':
            return bxf_probe.say(bxf_probe.READING_REFUSED, lift['minutes'])
        g = self.g1u
        g.request(lift['widths'], lift['band'])
        self.wake()
        return bxf_probe.say(bxf_probe.PROBE_REQUESTED, bxf_probe.probe_minutes(g.probe_widths(lift['widths'], lift['band']),
                                                                                [lift['band']]))

    def _probe_lift(self, rec, scale, ram_cap, mode, params=None):
        """Whether the processor check could lift a planner or memory-cap refusal of this image at this scale, asking for
        nothing (v6b:integrate-fix, /api/inputs scales say it, and the window asks for the check for a size the person
        chose). It could when no committed table applies here, banded_plan.probe_widths names the stages a banded-finish
        banded-finish plan itself (banded_plan.plan_banded with the probe's best-case table, as probe_widths plans it) must
        exist and pass this computer's graphics-memory and physical-memory checks (_vram_refusal with the image's protected
        areas, _physical_refusal with its controls, `params`; without them the heavier case is counted).
        None, or {'code': 'probe_reading', 'minutes'} while the engine runtime's table is still being read, or
        {'code': 'probe_needed', 'minutes', 'widths', 'band'} when the check is needed and has not failed this session."""
        g = getattr(self, 'g1u', None)
        fn = getattr(banded_plan, 'probe_widths', None)
        if g is None or not g.enabled or fn is None:
            return None
        reading = not g.ready.is_set()
        if not reading and g.committed_applies():
            return None
        mc = banded_plan.machine_class(ram_cap)
        if mc is None:
            return None
        out_w, out_h = int(rec['width']) * int(scale), int(rec['height']) * int(scale)
        out_mp = out_w * out_h / 1e6
        if out_mp > banded_plan.class_limit_mp(mc):
            return None                      # the Large-image engine does not take this size here: no check helps it
        if self._cards_refuse_large(out_w, out_h):
            return None                      # no card in use takes a Large-image result of this size (check S4)
        band = self._probe_plan_band(rec, scale, ram_cap, mode, mc)
        try:
            widths = sorted({int(x) for x in fn(int(rec['width']), int(rec['height']), int(scale), float(ram_cap),
                                                mode=mode or 'standard')})
        except (TypeError, ValueError, KeyError):
            return None
        if widths and not self._probe_plan_fits(rec, scale, ram_cap, mode, params):
            return None                      # the banded-finish plan would be refused here anyway (check S4)
        if widths and reading:
            return {'code': 'probe_reading', 'minutes': bxf_probe.reading_minutes()}
        if not widths or not g.probe_needed(widths, band):
            return None
        return {'code': 'probe_needed', 'minutes': bxf_probe.probe_minutes(g.probe_widths(widths, band), [band]),
                'widths': widths, 'band': band}

    def scale_probe(self, width, height, scale):
        """media.scales_for's hook: a refused scale of a (width x height) image the processor check could lift, as
        {'code', 'minutes'} (_probe_lift with the memory cap plan cards use, Redux, the heavier protect case), else None.
        Never raises: a card answer that cannot be read says nothing."""
        try:
            lift = self._probe_lift({'width': int(width), 'height': int(height)}, int(scale), float(self._media_ram_cap()),
                                    'standard')
        except Exception as e:           # the plan card is drawn without it
            self.log.warn('scale_probe_failed', 'Whether the processor check could lift a size could not be read',
                          data={'error': str(e)})
            return None
        return None if lift is None else {'code': lift['code'], 'minutes': lift['minutes']}

    def request_processor_check(self, body):
        """POST /api/engine/processor-check {media_ids, scale}: for each image whose size at this scale only the
        processor check could lift (_probe_lift), the check is asked for; it runs when the app is free (nothing queued
        and nothing running: _g1u_hold), never beside an image. The window asks for it for a size the person chose. Returns
        {'requested': [media ids], 'minutes': the check's upper bound or None}."""
        if not isinstance(body, dict):
            raise ApiError(400, 'bad_request', 'Send {media_ids: [...], scale: n}.')
        mids, scale = body.get('media_ids'), body.get('scale')
        if not isinstance(mids, list) or not mids or not all(isinstance(m, str) for m in mids) or len(mids) > 1000:
            raise ApiError(400, 'bad_request', 'media_ids must be a list of image ids.')
        if not isinstance(scale, int) or isinstance(scale, bool) or scale not in controls.SCALES:
            raise ApiError(400, 'bad_request', 'scale must be one of the scales the app offers.')
        ram_cap = float(self._media_ram_cap())
        asked, minutes = [], None
        g = getattr(self, 'g1u', None)
        for m in mids:
            try:
                rec = self.media.get(m)
            except KeyError:
                continue
            lift = self._probe_lift(rec, scale, ram_cap, 'standard')
            if lift is None or lift['code'] != 'probe_needed':
                continue
            g.request(lift['widths'], lift['band'])
            asked.append(m)
            minutes = bxf_probe.probe_minutes(g.probe_widths(lift['widths'], lift['band']), [lift['band']])
        if asked:
            self.log.info('bxf_probe_asked', 'The processor check was asked for a size the window chose',
                          data={'media': asked, 'scale': scale})
            self.wake()
        return {'requested': asked, 'minutes': minutes}

    def plans_key(self):
        """What the planner counts for the Large-image engine now, as one short string (/health limits.plans_key): the
        table that applies, whether the runtime is still being read, whether a check is running, and the checks asked for
        or failed. The window reads /api/inputs again when it changes, so a size the check lifted becomes choosable."""
        g = getattr(self, 'g1u', None)
        if g is None or not g.enabled:
            return 'off'
        with g.lock:
            parts = [str(g.ready.is_set()), str(g.source), str(g.loaded), str(getattr(self, '_probe_thread', None) is not None),
                     repr(sorted((b, sorted(w)) for b, w in g.requested.items())), repr(sorted(g.failed))]
        return hashlib.sha256('|'.join(parts).encode('utf-8')).hexdigest()[:16]

    def _probe_plan_band(self, rec, scale, ram_cap, mode, mc):
        """The finish band budget (GiB) the check measures for this image: that of the plan it would have once the check has
        run (banded_plan.plan_banded with the probe's best-case table, as _probe_plan_fits plans it), whose constants may be a
        class's with less memory (the RAM rule, banded_plan.plan_classes); else this machine class's own."""
        try:
            p = banded_plan.plan_banded(int(rec['width']), int(rec['height']), int(scale), float(ram_cap),
                                        mode=mode or 'standard', _state=('bxf', banded_plan.PROBE_TABLE, 'probe'))
            if getattr(p, 'ok', False) and (p.banded or {}).get('bxf_band_gb') is not None:
                return float(p.banded['bxf_band_gb'])
        except (TypeError, ValueError, KeyError, AttributeError):
            pass
        return float(banded_plan.MACHINE_CLASSES[mc]['band_gb'])

    def _probe_plan_fits(self, rec, scale, ram_cap, mode, params):
        """5.0.2 wave 4 (check S4): True when the plan this image would have once the check has run (banded_plan.plan_banded
        planned with the probe's best-case table, the existing call and _state) exists and passes _vram_refusal and
        _physical_refusal here. Without the image's controls the heavier case is counted (protected areas on)."""
        try:
            p = banded_plan.plan_banded(int(rec['width']), int(rec['height']), int(scale), float(ram_cap),
                                        mode=mode or 'standard', _state=('bxf', banded_plan.PROBE_TABLE, 'probe'))
        except (TypeError, ValueError, KeyError, AttributeError):
            return False
        if not getattr(p, 'ok', False):
            return False
        if params is None:
            try:
                params, _ = controls.resolve({'protect': list(controls.PROTECT_ORDER)})
            except Exception:              # no controls to count with: the plan cannot be judged, so no sentence
                return False
        if self._vram_refusal(p, protect=bool(params.get('protect_terms'))):
            return False
        return not self._physical_refusal(p, params)

    def _probe_cap_gib(self):
        """--cap-gib: the commit free for the check (the cap less what idle engines hold, and what Windows can still grant),
        less PROBE_SPARE_GB."""
        cap = float(self.settings.get()['ram_cap_gb'])
        held = sum(gb for _, gb in self._idle_engines(None)) if self.mode == 'comfy' else 0.0
        free = cap - held
        mem = memory_policy.system_memory() if self.mode == 'comfy' else None
        if mem and mem.get('commit_available_gb') is not None:
            free = min(free, float(mem['commit_available_gb']) + float(mem.get('commit_growth_gb') or 0.0))
        return round(max(1.0, free - bxf_probe.PROBE_SPARE_GB), 1)

    def _probe_say(self, keys, text):
        for jid, iid in keys:
            try:
                if self.store.item(jid, iid).get('message') != text:
                    self.store.update_item(jid, iid, message=text, if_state={'queued'})
            except NotFound:
                continue

    def _g1u_hold(self):
        """Called with self._lock held at each dispatch. True when no image may start now:
        - the processor check is running (nothing runs beside it, and its commit is counted);
        - the next image is a Large-image plan and the engine runtime's table is still being read;
        - the next image is a Large-image plan made without a table that the check could move to the banded finish: the
          check starts now when nothing else runs, else the queue waits for the images before it.
        With nothing queued and nothing running, a check a refused image asked for starts."""
        g = getattr(self, 'g1u', None)
        if g is None or not g.enabled:
            return False
        if self._probe_thread is not None:
            self._probe_hold_say()
            return True
        order = [k for k in self.store.queue_order() if k not in self.ctx]
        idle = not self.ctx and not self._mask_inflight
        if not order:
            req = g.pending_request() if idle else None
            if req is not None:
                self._start_probe(req[0], req[1], [])
                return True
            return False
        jid, iid = order[0]
        try:
            job = self.store.get(jid)
            it = self.store.item(jid, iid)
        except NotFound:
            return False
        if not banded_plan.is_banded(it.get('plan') or {}):
            return False
        if not g.ready.is_set():
            self._probe_say([(jid, iid)], bxf_probe.PROBE_READING)
            return True
        want = self._probe_wanted(job, it)
        if want is None:
            return False
        widths, band = want
        if not idle:                         # the check waits for the images before it (no planning of the rest meanwhile)
            self._probe_say([(jid, iid)], bxf_probe.say(
                bxf_probe.PROBE_WAITING_OTHERS, bxf_probe.probe_minutes(g.probe_widths(widths, band), [band])))
            return True
        waiting = []
        for key in order:                    # every queued Large-image image the same check serves
            try:
                j2, i2 = self.store.get(key[0]), self.store.item(*key)
            except NotFound:
                continue
            w2 = self._probe_wanted(j2, i2)
            if w2 is not None and w2[1] == band:
                waiting.append(key)
                widths = sorted(set(widths) | set(w2[0]))
        self._start_probe(g.probe_widths(widths, band), band, waiting)
        return True

    def _probe_minutes_left(self):
        """The running check's remaining upper bound, whole minutes (at least 1): its deadline, at which the service stops
        it, less the time it has run."""
        left = float(getattr(self, '_probe_total_s', 0.0)) - (time.monotonic() - getattr(self, '_probe_t0', time.monotonic()))
        return max(1, int(math.ceil(left / 60.0)))

    def _probe_hold_say(self):
        """While the processor check runs nothing starts (check S3): every queued image says so, with the check's remaining
        upper bound: PROBE_WAITING for the images it serves, PROBE_HELD for every other one (Classic ones, and those queued
        during it). The rows are read and written only when the minutes or the queued images change, not at every tick."""
        keys = [k for k in self.store.queue_order() if k not in self.ctx]
        m = self._probe_minutes_left()
        said = (m, frozenset(keys))
        if said == getattr(self, '_probe_said', None):
            return
        self._probe_said = said
        served = getattr(self, '_probe_served', set())
        self._probe_say([k for k in keys if k in served], bxf_probe.say(bxf_probe.PROBE_WAITING, m))
        self._probe_say([k for k in keys if k not in served], bxf_probe.say(bxf_probe.PROBE_HELD, m))

    def _start_probe(self, widths, band, waiting):
        g = self.g1u
        minutes = bxf_probe.probe_minutes(widths, [band])
        self._probe_total_s = bxf_probe.probe_seconds(widths, [band]) + bxf_probe.PROBE_KILL_GRACE_S
        self._probe_t0 = time.monotonic()
        self._probe_served = set(waiting)
        self._probe_said = None
        self._probe_say(waiting, bxf_probe.say(bxf_probe.PROBE_WAITING, minutes))
        cap_gib = self._probe_cap_gib()
        t = threading.Thread(target=self._probe_body, args=(widths, band, cap_gib, list(waiting)), name='bxf-probe',
                             daemon=True)
        self._probe_thread = t
        t.start()

    def _probe_body(self, widths, band, cap_gib, waiting):
        try:
            rec = self.g1u.run_probe(widths, band, cap_gib, parent_job=self._ensure_shared_job(),
                                     abort=lambda: not self.accepting)
            if rec.get('exit') == 0:
                self.g1u.refresh(reason='probe')
                if self.g1u.probe_needed(widths, band):
                    # the table it wrote does not apply here, or does not cover these widths (a stale environment
                    # reading?): read the environment again once; if it still does not, the images go on at tier 3 and
                    # the check is not run again this session (never a loop of checks)
                    self.g1u.forget_environment()
                    self.g1u.refresh(reason='probe')
                    if self.g1u.probe_needed(widths, band):
                        self.g1u.not_applied(widths, band, rec)
        except Exception as e:          # the check is for the Large-image engine only; the images go on at tier 3
            self.log.exception('bxf_probe_error', 'The processor check for the Large-image engine could not run', e)
            self.g1u.mark_failed(widths, band, bxf_probe.PROBE_FAILED)
        finally:
            with self._lock:
                self._probe_thread = None
                self._probe_said = None
                for jid, iid in self.store.queue_order():    # every row the check held, not only those it served (S3)
                    try:
                        if str(self.store.item(jid, iid).get('message', '')).startswith(bxf_probe.PROBE_PREFIX):
                            self.store.update_item(jid, iid, message='Waiting', if_state={'queued'})
                    except NotFound:
                        continue
            self.wake()

    def _bxf_table_changed(self, reason):
        """The table the planner counts changed (at start, or the check landed): every queued Large-image image that is not
        running is planned again (contracts.g1u). The new plan replaces the stored one only when it makes the same pixels
        (service/util.same_plan: finish_tier, bxf_table, bxf_whole_passes and fresh_worker are not pixel keys, and the
        sub-stage checkpoint ignores them), so the image's finished passes, its checkpoint and its work folder are kept; a
        plan that is refused now, or would make other pixels, keeps the stored one (logged).
        earlier session may count a table that no longer applies (an update, a failed read, a removed local table, the
        state folder on another computer), and is planned again for the one that does; it waits for recover()."""
        if reason == 'start' and not getattr(self, '_recovered', True):
            return                               # recover() runs it once the interrupted images are queued again
        with self._lock:
            for jid in list(self.store.job_ids()):
                try:
                    job = self.store.get(jid)
                except NotFound:
                    continue
                for it in job['items']:
                    if it.get('state') != 'queued' or (jid, it['id']) in self.ctx:
                        continue
                    old = it.get('plan') or {}
                    if not banded_plan.is_banded(old):
                        continue
                    try:
                        rec = self.media.get(it['media_id'])
                        _, plan, _ = self._plan_for(rec, self._item_request(job, it), job.get('dev_force_engine'))
                    except (KeyError, ApiError) as e:
                        self.log.info('bxf_replan_kept', 'A queued Large-image image keeps its plan', job=jid,
                                      item=it['id'], data={'reason': reason, 'why': str(e)})
                        continue
                    if not same_plan(plan, old):
                        self.log.info('bxf_replan_kept', 'A queued Large-image image keeps its plan', job=jid,
                                      item=it['id'], data={'reason': reason, 'why': 'the new plan makes other pixels'})
                        continue
                    if same_record(plan, old):
                        continue
                    self.store.update_item(jid, it['id'], plan=plan, if_state={'queued'}, event='item_replanned',
                                           msg=f'{it["name"]}: planned again for this computer\'s Large-image finish',
                                           data={'reason': reason, 'finish_tier': banded_runner.finish_tier_of(plan),
                                                 'bxf_table': (plan.get('banded') or {}).get('bxf_table'),
                                                 'minutes': plan.get('minutes'), 'peak_ram_gb': plan.get('peak_ram_gb')})
        self.wake()

    def _check_free(self, path, need, label):
        try:
            free = shutil.disk_usage(path).free
        except OSError as e:
            raise ApiError(400, 'disk_unavailable', f'The free space of {label} could not be read ({e.strerror or e}).')
        if free < need:
            raise ApiError(400, 'disk_full', f'Not enough free space in {label}: needs about {need / GB:.1f} GB, '
                                             f'{free / GB:.1f} GB free.')

    def memory_info(self):
        requested = self.settings.get().get('memory_profile', 'auto')
        enabled = self.settings.get()['gpus']
        profiles = [dict(gpu=c['index'], gpu_name=c['name'], total_vram_gb=c.get('mem_total_gb'), driver_version=c.get('driver_version'),
                         warnings=c.get('compatibility_warnings', []),
                         **memory_policy.choose_profile(c.get('mem_total_gb'), requested).to_dict())
                    for c in self.gpu_list()[0] if c['index'] in enabled]
        return {'requested': requested, 'profiles': profiles, 'system': memory_policy.system_memory()}

    def plan_check(self, plan, protect=None):
        """The original size/RAM plan plus explicit effective memory profiles. 5.0.2: a Large-image plan the graphics cards
        in use cannot hold is refused here in plain words (ok false, `vram_refused`), as at queue time. A Classic plan is
        never refused for graphics memory: one the cards cannot hold carries VRAM_SPILL_NOTE in its notes and, for the
        window, `vram_note` (plan_vram_notes: with and without protected areas). protect: whether the image runs with
        protected areas (None: the default settings, which protect)."""
        from service.media import plan_dict
        result = plan_dict(plan, self.settings.get()['ram_cap_gb'], self.finish_info)
        if result.get('ok'):
            refused = self._vram_refusal(plan, protect=True if protect is None else bool(protect))
            if refused:
                result.update(ok=False, reason=refused, suggestions=['Choose a smaller upscale'], vram_refused=True,
                              text={'summary': refused, 'notes': []})
            else:                            # 5.0.2: physical memory beside commit, with the default protected areas
                refused = self._physical_refusal(plan, controls.resolve({})[0] if protect is None or protect else {})
                if refused:
                    result.update(ok=False, reason=refused, suggestions=['Choose a smaller upscale'], ram_refused=True,
                                  text={'summary': refused, 'notes': []})
                else:                        # 5.0.2: a Classic plan the card cannot hold runs, as in 5.0.1: the note
                    note = self._vram_note(plan, protect=True if protect is None else bool(protect))
                    if note:
                        result.setdefault('text', {}).setdefault('notes', []).append(note)
                    notes = self.plan_vram_notes(plan)
                    if notes:                    # only then: an answer on a card over 24 GB is 2f9c244f's
                        result['vram_note'] = notes
        result['memory'] = self.memory_info()
        if any(p['changes_output'] for p in result['memory']['profiles']):
            result['text'].setdefault('notes', []).append(
                'A compatibility memory profile uses smaller tiles or sequential processing; output and speed may differ.')
        return result

    @staticmethod
    def _item_mode(job, it):
        return ((it or {}).get('effective') or (job or {}).get('effective') or {}).get('mode', 'standard')

    def _fast_check_due(self):
        """The health probe reads the Fast recipe's files (real engine, a recipe installed, Fast offerable): only then can
        their check be pending."""
        return bool(self.mode == 'comfy' and fast_recipe.describe()['installed']
                    and (engine_options.fast_proven() or self._fast_test))

    def _fast_files_pending(self):
        """True until the probe has read the recipe's files once since the service started (FCK3)."""
        return self._fast_files_ok is None and self._fast_check_due()

    def _fast_info_to_start(self):
        """fast_info() for a Fast image about to start (item threads only, never an HTTP thread). FCK3 (13 Nov 2026): while
        the probe has not yet read the LoRA once (an image recovered after a restart can reach its start first), the files
        are read here first, so a Fast image starts only on a checked file. Old: it started on an unchecked one."""
        if self._fast_files_pending():
            self._refresh_health()
        return self.fast_info()

    def fast_info(self):
        """/health engine.fast (contract part 2, section 3; fast-contract section 1.1). 13 Nov 2026 (FAST FIX, the
        is never offered on a file nobody has hashed (the 12-step Hyper-SD LoRA beside it has the same size). Old: a file
        not yet checked counted as present (`self._fast_files_ok is not False`)."""
        files_ok = self._fast_files_ok if self._fast_check_due() else True
        info = engine_options.fast_info(files_ok, proven=True if self._fast_test else None)
        info['split'] = bool(info['split']) and self._fast_share_ok()
        return info

    def _turbo_check_due(self):
        """The health probe reads Turbo's LoRA (real engine, Turbo on, the Bolt recipe it transforms installed): only then can
        its check be pending."""
        return bool(self.mode == 'comfy' and engine_options.turbo_proven() and engine_options.turbo_recipe_ok())

    def _turbo_files_pending(self):
        """True until the probe has read Turbo's LoRA once since the service started."""
        return getattr(self, '_turbo_files_ok', None) is None and self._turbo_check_due()

    def turbo_info(self):
        """/health engine.turbo (engine_options.turbo_info with this service's file check: Turbo reads `checking`, and is
        not offered, until the probe has read its LoRA once; the fake engine reads no file)."""
        files_ok = getattr(self, '_turbo_files_ok', None) if self._turbo_check_due() else True
        return engine_options.turbo_info(files_ok)

    def _turbo_info_to_start(self):
        """turbo_info() for a Turbo image about to start (item threads only): its LoRA is read first if the probe has not
        read it yet, so a Turbo image starts only on a checked file (as Bolt's, FCK3)."""
        if self._turbo_files_pending():
            self._refresh_health()
        return self.turbo_info()

    def _turbo_files_check(self):
        """Turbo's LoRA can be read in the product models folder with the size and sha256 its proof rendered (the first one
        the engine would find: models_dir, then claude_models_dir), hashed once per change of its size or time in this
        background probe, in its own cache (Bolt's LoRA has the same size: only the sha256 tells them apart). True while
        the check is not due (Turbo off, or the fake engine). A missing or wrong file is logged once per change."""
        if not self._turbo_check_due():
            return True
        from engine import turbo_recipe
        lora = turbo_recipe.LORA
        bases = (self.cfg.models_dir, self.cfg.claude_models_dir)
        found = next((Path(b) / 'loras' / lora['file'] for b in bases if (Path(b) / 'loras' / lora['file']).is_file()), None)
        why = 'missing' if found is None else self._turbo_file_mismatch(found, lora)
        ok = why is None
        if ok != getattr(self, '_turbo_files_ok', None):
            self.log.log('info' if ok else 'warn', 'turbo_files', 'Turbo can be used' if ok else
                         'Turbo cannot be used: a file it needs cannot be read',
                         data={'file': 'loras/' + lora['file'], 'path': None if found is None else str(found),
                               'problem': why})
        return ok

    def _turbo_file_mismatch(self, path, want):
        """None when `path` has the size and sha256 `want` names, else the developer reason (its own cache, kept per size and
        modification time, so an unchanged file is read once per process)."""
        cache = getattr(self, '_turbo_hashes', None)
        if cache is None:
            cache = self._turbo_hashes = {}
        try:
            st = path.stat()
        except OSError as e:
            return f'cannot be read ({e})'
        if st.st_size != int(want['bytes']):
            return f"{st.st_size} bytes, the recipe names {want['bytes']}"
        key = (str(path), st.st_size, st.st_mtime_ns)
        if key not in cache:
            try:
                got = sha256_file(path)
            except OSError as e:
                return f'cannot be read ({e})'
            cache.clear()
            cache[key] = got
        got = cache[key]
        return None if got == want['sha256'] else f"sha256 {got}, the recipe names {want['sha256']}"

    def _fast_share_ok(self):
        """A lone Bolt image may share cards only on the hardware two-card Bolt was proven on (memory_policy)."""
        settings = getattr(self, 'settings', None)
        if settings is None:
            return False
        st = settings.get()
        return memory_policy.fast_share_hardware(self.gpu_list()[0], st.get('gpus') or [], st.get('memory_profile', 'auto'))

    def faster_info(self):
        """/health engine.faster (fast-contract section 1.2): offered (FASTER_PROVEN), and on with Settings `faster`."""
        st = self.settings.get()
        return engine_options.faster_info(bool(st.get('faster')), bool(st.get('match_earlier')))

    def _faster_wanted(self):
        """A Standard image that starts from its source now runs Faster (offered, on, "Match earlier results" off)."""
        return bool(self.faster_info()['on'])

    @staticmethod
    def _refuse_turbo(request):
        """ApiError 400 turbo_unavailable for a request that asks for Turbo while it is off (engine_options.turbo_proven
        False: TURBO_PROVEN without its gate's rows, and no CU_TURBO in a developer build), in plain words before the
        controls read the mode (which know Redux and Bolt only). While Turbo is on, its own limits are _check_mode's."""
        if not isinstance(request, dict) or request.get('mode') != TURBO_MODE or engine_options.turbo_proven():
            return
        bad = engine_options.turbo_refusal(request)
        if bad is not None:
            raise ApiError(400, 'turbo_unavailable', bad[1], data={'reason': bad[0]})

    def _wait_mode_files(self, effective):
        """A request for Bolt (or Turbo) in the first seconds after the service started waits up to FAST_CHECK_WAIT_S for
        the probe's first round (no file is read on this thread). Callers that hold the runner's
        lock never wait here; they wait once, before the lock, and then check without waiting (_check_mode wait=False)."""
        mode = (effective or {}).get('mode')
        if (mode == 'fast' and self._fast_files_pending()) or (mode == TURBO_MODE and self._turbo_files_pending()):
            self._snap_ready.wait(FAST_CHECK_WAIT_S)

    def _check_mode(self, effective, plan=None, wait=True):
        """ApiError 400 fast_unavailable when the settings ask for Fast and Fast cannot make them: not available, a scale
        above the recipe's largest factor, a Look it does not offer, or (with the image's plan) an image too large for it
        (fast-contract section 3; `data.reason` says which). wait: first wait for the files' first check
        (_wait_mode_files); False for a caller holding the runner's lock, which waited before taking it. A request whose
        files are still unchecked is refused with `checking` (FCK3)."""
        if wait:
            self._wait_mode_files(effective)
        if (effective or {}).get('mode') == TURBO_MODE:      # v6 Turbo: its own limits, in its own words
            try:
                cap = float(self.settings.get()['ram_cap_gb'])
            except (AttributeError, KeyError, TypeError, ValueError):
                cap = None
            bad = engine_options.turbo_refusal(effective, self.turbo_info(), plan, cap)
            if bad is not None:
                raise ApiError(400, 'turbo_unavailable', bad[1], data={'reason': bad[0]})
            return
        bad = engine_options.fast_refusal(effective, self.fast_info(), plan)
        if bad is not None:
            raise ApiError(400, 'fast_unavailable', bad[1], data={'reason': bad[0]})

    def finish_info(self, minutes, plan=None):
        """`finish` of a plan object: the finish time per mode with Settings as they are now (`fast` only for a plan Fast
        can make, with `fast_refusal` saying why not; `faster` while it is offered), one card's, and `single`: one image of
        this plan started now on its own, on the cards the split policy would give it (FC3)."""
        match = bool(self.settings.get().get('match_earlier'))
        fast = self.fast_info()
        cards = {'standard': self._cards_if_started('standard', match, plan),
                 'fast': self._cards_if_started('fast', False, plan) if fast['available'] else 1}
        out = engine_options.finish_info(minutes, match, fast['available'], plan=plan,
                                         faster_available=self.faster_info()['available'], fast_reason=fast['reason'],
                                         cards=cards, ram_cap_gb=self.settings.get().get('ram_cap_gb'),
                                         turbo=self.turbo_info() if engine_options.turbo_proven() else None)
        return self._finish_x_cf(out, minutes, self._enabled_card_factor())

    @staticmethod
    def _finish_x_cf(out, minutes, cf):
        """5.0.2: the finish times said before an image starts at this computer's card factor (the
        slowest card in use; service/card_factor.py). At 1.0 (every card over 24 GiB) the object is returned as it is."""
        if cf == 1.0:
            return out

        def fix(pair):
            if not isinstance(pair, dict) or pair.get('factor') is None:
                return pair
            f = round(float(pair['factor']) * cf, 3)
            m = pair.get('plan_minutes', minutes)       # v6 Turbo: its own plan's minutes (engine_options.with_turbo)
            return dict(pair, factor=f, minutes=round(float(m) * f, 1), card_factor=cf)
        out = dict(out)
        for k in ('standard', 'fast', 'faster', 'turbo'):
            if k in out:
                out[k] = fix(out[k])
        if isinstance(out.get('single'), dict):
            out['single'] = {k: fix(v) for k, v in out['single'].items()}
        return out

    # --- 5.0.2: card factors (service/card_factor.py) ---------------------------------------------------------------
    def _cards_of(self, w):
        """The gpu_list rows of the card(s) an engine holds."""
        rows = {c.get('index'): c for c in self.gpu_list()[0]}
        return [rows[g] for g in getattr(w, 'gpus', (w.gpu,)) if g in rows]

    def card_factor_of(self, w):
        """cf of the card(s) an engine holds: the slowest; 1.0 for cards over 24 GiB (as 5.0.1)."""
        return card_factor.cards_factor(getattr(self, 'card_factors', None), self._cards_of(w))

    def _enabled_card_factor(self):
        """cf of the slowest card in use (Settings `gpus`), for the times said before an image is given a card."""
        settings = getattr(self, 'settings', None)
        try:
            enabled = set(settings.get().get('gpus') or []) if settings is not None else None
        except (AttributeError, TypeError):
            enabled = None
        rows = [c for c in self.gpu_list()[0] if enabled is None or c.get('index') in enabled]
        return card_factor.cards_factor(getattr(self, 'card_factors', None), rows)

    @staticmethod
    def _with_card_factor(run, cf):
        """A `run` record whose finish-time factor (and per-stage factors) carry the card factor. Unchanged at 1.0."""
        if cf == 1.0 or run.get('factor') is None:
            return run
        run = dict(run, factor=round(float(run['factor']) * cf, 3), card_factor=cf)
        if isinstance(run.get('stage_factors'), list):
            run['stage_factors'] = [round(float(x) * cf, 4) for x in run['stage_factors']]
        return run

    # --- 5.0.2: graphics-memory admission (engine/vram_model.py) -------------------------------
    def _enabled_cards(self):
        """gpu_list rows of the cards in use (Settings `gpus`); [] before the cards are read (then nothing is checked)."""
        settings = getattr(self, 'settings', None)
        try:
            enabled = set(settings.get().get('gpus') or []) if settings is not None else None
        except (AttributeError, TypeError):
            enabled = None
        return [c for c in self.gpu_list()[0] if enabled is None or c.get('index') in enabled]

    def _card_profile(self, card):
        requested = 'auto'
        try:
            requested = self.settings.get().get('memory_profile', 'auto')
        except AttributeError:
            pass
        return memory_policy.choose_profile(card.get('mem_total_gb'), requested)

    def _card_vram_problem(self, plan, card, protect=True):
        """None when `plan` (a Plan or its dict) fits this card's graphics memory, else (need GiB or None, plain reason).
        Classic plans are checked only on cards of 24 GiB or less (a larger card behaves as 5.0.1), with the SAM choice this
        card's engine makes (vram_model.card_sam_lean), and a Classic plan that does not fit is never refused for it: it
        runs as in 5.0.1 (_vram_note). Large-image plans on every card, by its memory class (vram_model.banded_class_gb: a
        10 or 11 GB card is in the 8 GB class, refused until the 8 GB emulation passes and then held to its 537 MP)."""
        total = card.get('mem_total_gb')
        nominal = vram_model.nominal_gb(total)
        if nominal is None:
            return None
        profile = self._card_profile(card)
        if banded_plan.is_banded(plan):
            cls = vram_model.banded_class_gb(nominal)
            said = self._banded_class_refusal(plan, nominal, cls)
            if said is not None:
                return None, said
            stages = plan.get('stages') if isinstance(plan, dict) else plan.stages
            render = max(vram_model._mp(vram_model._get(s, 'render_size')) for s in stages)
            limit = vram_model.render_limit_mp(cls)
            if render > limit:
                w, h = self._result_size(plan)
                return None, BANDED_RENDER_LIMIT.format(a=a_or_an(nominal), gb=nominal, limit=limit, render=render,
                                                        a_size=a_or_an(w).lower(), w=w, h=h)
            need = max(vram_model.banded_vram_gb(s, profile) for s in stages)
            if need > vram_model.usable_gb(total):
                return need, None
            return None
        if not vram_model.checked(total):
            return None
        need = vram_model.classic_plan_vram_gb(plan, profile, protect, total_gb=total)[0]
        return (need, None) if need > vram_model.usable_gb(total) else None

    def _vram_problems(self, plan, protect=True, cards=None):
        """[(card, problem)] for every card in use when `plan` fits none of them (_card_vram_problem), else None (it fits
        one, no card was read, or the plan is not ok)."""
        rows = self._enabled_cards() if cards is None else list(cards)
        ok = getattr(plan, 'ok', None) if not isinstance(plan, dict) else plan.get('ok')
        if not rows or not ok:
            return None
        problems = []
        for c in rows:
            p = self._card_vram_problem(plan, c, protect)
            if p is None:
                return None
            problems.append((c, p))
        return problems

    def _vram_refusal(self, plan, protect=True, cards=None, mode=None):
        """The plain reason a Large-image plan cannot run on any card in use (graphics memory), or None. A plan that fits
        one card in use is accepted; the scheduler gives it only to a card it fits (_fits_worker). A Classic plan is never
        refused for graphics memory: 5.0.1 runs it, and so does 5.0.2, with _vram_note when it does not fit the card.
        mode: the request's run mode ('fast' is Bolt), when the caller knows it: a Bolt request is told of a smaller Classic
        image only when Bolt accepts it too (_largest_fit)."""
        if not banded_plan.is_banded(plan):
            return None
        problems = self._vram_problems(plan, protect, cards)
        if problems is None:
            return None
        card, (need, text) = max(problems, key=lambda cp: float(cp[0].get('mem_total_gb') or 0))
        nominal = vram_model.nominal_gb(card.get('mem_total_gb'))
        # 5.0.2 (A10): every Large-image refusal names the size it refuses
        return self._banded_vram_refusal(plan, card, protect, need, text, nominal, len(problems), mode=mode)

    def _vram_note(self, plan, protect=True, cards=None):
        """VRAM_SPILL_NOTE for a Classic plan that fits no card in use (cards of 24 GB or less, with each card's SAM
        choice), or None. The plan runs as 5.0.1 runs it; the note says it can take longer than the time shown."""
        if banded_plan.is_banded(plan):
            return None
        problems = self._vram_problems(plan, protect, cards)
        if problems is None:
            return None
        card, (need, _) = max(problems, key=lambda cp: float(cp[0].get('mem_total_gb') or 0))
        nominal = vram_model.nominal_gb(card.get('mem_total_gb'))
        said = max(math.ceil(need + vram_model.DESKTOP_SHARE_GB + vram_model.SPARE_GB), nominal + 1)
        who = 'this card has' if len(problems) == 1 else 'the largest graphics card in use has'
        return VRAM_SPILL_NOTE.format(gb=said, who=who, card=nominal)

    def _spill_at_start(self, w, jid, iid, it, protect):
        """At an image's start: VRAM_SPILL_NOTE for the card(s) it starts on, or None (_vram_note with those cards). The
        image's notes are made again for those cards (a queued image's note was worked out for every card in use, and the
        card it gets can be smaller than one it fits), written only when they change, so a record on cards over 24 GB is
        untouched. The Activity line (vram_spill_expected, after the image's name) is written once per image and note, so
        an engine that is not ready and is tried again does not repeat it."""
        spill = self._vram_note(it['plan'], protect=protect, cards=self._cards_of(w))
        notes = list(it.get('notes') or [])
        want = [n for n in notes if not is_vram_note(n)] + ([spill] if spill else [])
        if want != notes:
            self._active_update(jid, iid, notes=want)
        if spill:                                # a Classic plan this card cannot hold runs as in 5.0.1 (Activity)
            said = getattr(self, '_spill_said', None)
            if said is None:
                said = self._spill_said = set()
            if (jid, iid, spill) not in said:
                said.add((jid, iid, spill))
                self.log.warn('vram_spill_expected', f'{it["name"]}: {spill}', job=jid, item=iid, data={'gpu': w.gpu})
        return spill

    def plan_vram_notes(self, plan):
        """{'on': note or None, 'off': note or None}: _vram_note for the plan with and without protected areas (a plan card
        is drawn before the window says which), or None when neither has one (always on cards over 24 GB, and before the
        cards are read). media.scales_for and plan_check give it to the window as `vram_note`."""
        on, off = self._vram_note(plan, protect=True), self._vram_note(plan, protect=False)
        return {'on': on, 'off': off} if (on or off) else None

    def _sam_lean_for(self, w, width, height):
        """The SAM choice of an engine's card(s) for a SAM input of width x height px (vram_model.card_sam_lean under the
        engine's memory profile; one image on two cards takes the lean node when either card needs it), or None when no card
        of the engine is of 24 GB or less, or none was read: the graph is then the planner rule's (planner.sam_lean), as on
        an RTX 5090."""
        cards = self._cards_of(w)
        if not cards or not any(vram_model.checked(c.get('mem_total_gb')) for c in cards):
            return None
        profile = getattr(w, 'memory_profile', None) or 'reference'
        return any(vram_model.card_sam_lean(width, height, c.get('mem_total_gb'), profile) for c in cards)

    @staticmethod
    def _result_size(plan):
        w, h = (plan.get('output_size') if isinstance(plan, dict) else plan.output_size) or (0, 0)
        return int(w), int(h)

    def _banded_class_refusal(self, plan, nominal, cls):
        """A Large-image plan refused by the card's memory class (under 8 GB; the 8 GB class until its emulation passes),
        naming the result's size; None when the class is admitted."""
        if self._banded_class_admits(nominal, cls):
            return None
        small = cls is None or nominal < vram_model.BANDED_MIN_CARD_GB
        least = vram_model.BANDED_MIN_CARD_GB if vram_model.EIGHT_GB_PROVEN else 12
        first = BANDED_SMALL_CARD.format(gb=least) if small else BANDED_UNPROVEN.format(gb=nominal)
        w, h = self._result_size(plan)
        consts = (plan.get('banded') if isinstance(plan, dict) else getattr(plan, 'banded', None)) or {}
        if consts.get('forced'):
            return f'{first} {LARGE_FORCED_SIZE.format(a=a_or_an(w).lower(), w=w, h=h)}'
        return f'{first} {LARGE_NEEDED.format(a=a_or_an(w), w=w, h=h)}'

    def _banded_vram_refusal(self, plan, card, protect, need, text, nominal, n_cards, mode=None):
        """The plain refusal of a Large-image plan by graphics memory, naming the result's size and, past the card's render
        limit or its memory, the largest result of the same shape and factor a smaller image makes on this card."""
        w, h = self._result_size(plan)
        if text is None:
            said = max(math.ceil(need + vram_model.DESKTOP_SHARE_GB + vram_model.SPARE_GB), nominal + 1)
            who = 'this card has' if n_cards == 1 else 'the largest graphics card in use has'
            text = BANDED_VRAM_NEED.format(a=a_or_an(w), w=w, h=h, gb=said, who=who, card=nominal)
        elif self._banded_class_refusal(plan, nominal, vram_model.banded_class_gb(nominal)) is not None:
            return text
        f = plan.get('factor') if isinstance(plan, dict) else plan.factor
        largest = self._largest_fit(plan, card, protect)
        if largest:
            return text + SMALLER_FITS.format(f=f, engine=largest[2], w=largest[0], h=largest[1])
        accepted = self._largest_fit(plan, card, protect, accepted=True, mode=mode)
        return text + NO_SMALLER.format(f=f) + (CLASSIC_ACCEPTS.format(w=accepted[0], h=accepted[1]) if accepted else '')

    def _largest_fit(self, plan, card, protect=True, accepted=False, mode=None):
        """(w, h, engine name) of an output of the same aspect at the same factor, from a smaller image, whose plan (with
        whichever engine the planner gives it) fits this card, or None (the bisection of _largest_classic, for a
        Large-image refusal). accepted: a smaller image whose Classic plan is accepted although it does not fit the card
        (5.0.2 refuses no Classic plan for graphics memory; it gets VRAM_SPILL_NOTE); for a Bolt request (mode 'fast'),
        one Bolt accepts too (engine_options.fast_plan_refusal None)."""
        get = (lambda k: plan[k]) if isinstance(plan, dict) else (lambda k: getattr(plan, k))
        w0, h0 = get('input_size')
        f = get('factor')
        try:
            cap = float(self.settings.get()['ram_cap_gb'])
        except (AttributeError, KeyError, TypeError):
            cap = None
        best, lo, hi = None, 0.0, 1.0
        for _ in range(24):
            t = (lo + hi) / 2
            w, h = int(w0 * t), int(h0 * t)
            p = (None if min(w, h) < planner.MIN_SIDE else engine_options.turbo_plan(w, h, f, cap)
                 if accepted and mode == TURBO_MODE else planner.plan(w, h, f, ram_cap_gb=cap))
            if p is not None and p.ok and ((p.engine == 'classic' and (mode != 'fast' or engine_options.fast_plan_refusal(p) is None)
                                            and (mode != TURBO_MODE or engine_options.turbo_plan_reason(p, cap) is None))
                                           if accepted else self._card_vram_problem(p, card, protect) is None):
                best, lo = (*p.output_size, 'Large-image' if p.engine == 'banded' else 'Classic'), t
            else:
                hi = t
        return best

    # --- 5.0.2: physical memory beside commit (A5; banded_runner.physical_problem) ------------------------------------
    PLANES_UNREAD_MASKS = 16          # an image whose request cannot be read counts as the heavier case

    def _physical_gb(self, jid, it):
        """(most planes GiB, worst GiB) of an image (check S1): banded_runner.plan_planes_gb and plan_worst_gb with its SAM
        masks, the machine class of the plan's own constants or else of the memory cap now; (0.0, its planned need) for a
        classic image."""
        plan = (it or {}).get('plan') or {}
        if not banded_plan.is_banded(plan):
            return 0.0, float(plan.get('peak_ram_gb') or 0.0)
        try:
            params, _ = resolve_settings(self._item_request(self.store.get(jid), it), halo=ui_facts.halo_listed(self))
            masks = banded_runner.sam_planes(params)
        except Exception:
            masks = self.PLANES_UNREAD_MASKS
        try:
            mclass = banded_plan.machine_class(float(self.settings.get()['ram_cap_gb']))
        except Exception:
            mclass = None
        return banded_runner.plan_planes_gb(plan, masks), banded_runner.plan_worst_gb(plan, masks, mclass)

    def _physical_memory(self):
        """memory_policy.system_memory() on the real engine; the fake engine's CU_FAKE_MEMORY (tests), else None."""
        if getattr(self, 'mode', None) == 'comfy':
            return memory_policy.system_memory()
        return getattr(self, 'fake_memory', None)

    def _physical_refusal(self, plan, params):
        """The plain refusal of a Large-image plan this computer's physical memory can never hold beside its planes, or
        None (a classic plan, or the memory not read)."""
        if not banded_plan.is_banded(plan if isinstance(plan, dict) else {'engine': getattr(plan, 'engine', 'classic')}):
            return None
        memory = self._physical_memory()
        planes = banded_runner.plan_planes_gb(plan, banded_runner.sam_planes(params))
        need = plan.get('peak_ram_gb') if isinstance(plan, dict) else plan.peak_ram_gb
        return banded_runner.physical_refusal(plan, float(need or 0.0), planes, (memory or {}).get('total_phys_gb'))

    def _item_protect(self, jid, it):
        try:
            params, _ = resolve_settings(self._item_request(self.store.get(jid), it), halo=ui_facts.halo_listed(self))
            return bool(params.get('protect_terms'))
        except Exception:        # an unreadable request counts as the heavier case
            return True

    @staticmethod
    def _lane_free(w):
        """True when the dispatch can give an engine an image now: not busy and not waiting out a failed start's back-off
        (the test of the lane loop in _dispatch_lanes)."""
        return not getattr(w, 'busy', False) and not (getattr(w, 'state', None) == 'failed'
                                                       and time.monotonic() < getattr(w, 'next_start_after', 0.0))

    def _large_image(self, jid, iid):
        """True when the queued image's plan is a Large-image plan (the lane loop in _dispatch_lanes)."""
        try:
            return banded_plan.is_banded(self.store.item(jid, iid).get('plan') or {})
        except NotFound:
            return False

    def _fits_worker(self, jid, iid, w):
        """False only when the image's plan does not fit this engine's card(s) but fits another card, which it then waits
        for. A Classic image waits only for a one-card engine it fits that is free now (_lane_free; _dispatch gives it that
        card in the same call): when every card it fits is busy, or its engine cannot start, or the card is off, this engine
        runs it as 5.0.1 would (partly in shared memory, with VRAM_SPILL_NOTE at its start). One image on several cards
        (_dispatch_split) keeps the rule of 5.0.2's first build: it waits while another card in use fits it. A Large-image
        image that fits no card in use is given to the engine, whose start refuses it plainly."""
        cards = self._cards_of(w)
        if not cards:
            return True
        try:
            it = self.store.item(jid, iid)
        except NotFound:
            return True
        plan = it.get('plan') or {}
        if not banded_plan.is_banded(plan) and not any(vram_model.checked(c.get('mem_total_gb')) for c in cards):
            return True                   # a classic plan on cards over 24 GiB: 5.0.1's scheduling, unchanged
        protect = self._item_protect(jid, it)
        if all(self._card_vram_problem(plan, c, protect) is None for c in cards):
            return True
        if not banded_plan.is_banded(plan):
            if len(cards) > 1:
                return self._vram_problems(plan, protect) is not None  # one image on several cards: as before
            for o in list((getattr(self, 'workers', None) or {}).values()):
                if o is w or getattr(o, 'gpu', None) == w.gpu or not self._lane_free(o):
                    continue
                theirs = self._cards_of(o)
                if theirs and all(self._card_vram_problem(plan, c, protect) is None for c in theirs):
                    return False               # a free card it fits takes it in this dispatch
            return True                        # 5.0.1: the free card takes the next image
        return self._vram_refusal(plan, protect) is not None

    def _deadline_s(self, ctx, st):
        """A prompt's deadline: CU_DEADLINE_SECONDS, else (3 x the stage's planned minutes x cf + 10) min. At cf 1.0 it is
        5.0.1's `(3 * st['minutes'] + 10) * 60` exactly."""
        return card_factor.deadline_s(st['minutes'], getattr(ctx, 'card_factor', 1.0), self.deadline_override)

    def _measure_card(self, w, ctx):
        """5.0.2 (A4): a card of 24 GiB or less that has never been measured is timed once, right after
        its engine started and before its first image's prompt, by the measurement prompt of service/card_factor.py (a
        synthetic picture through the product's sampler stack; no classic graph changes). True when it was measured. A
        card over 24 GiB, a shared engine or a card already measured sends no prompt. A failed measurement never fails the
        image: the class table x 2 stays the factor, and an engine that closed meanwhile is started again."""
        cards = self._cards_of(w)
        store = getattr(self, 'card_factors', None)
        if not card_factor.needs_measuring(store, cards):
            return False
        card = cards[0]
        tried = getattr(self, '_cards_timed', None)
        if tried is None:
            tried = self._cards_timed = set()
        if card_factor.card_key(card) in tried:     # once per card while the app runs: a card it could not time keeps
            return False                            # the class table x 2 until the app starts again
        tried.add(card_factor.card_key(card))
        prefix = f'{card_factor.CAL_PREFIX}_{uuid.uuid4().hex[:12]}'
        name = prefix + '.png'
        pid = None
        t0 = time.monotonic()
        try:
            self._active_update(ctx.jid, ctx.iid, message=card_factor.CAL_MESSAGE)
            images.save_atomic(card_factor.calibration_picture(), w.input_dir / name, 'PNG')
            params = controls.stage_params(controls.resolve({'protect': []})[0], 0)
            graph, _ = card_factor.calibration_graph(name, prefix, params, w.memory_profile)
            pid = w.client.prompt(graph, w.client_id, prompt_id=str(uuid.uuid4()))
            self.log.info('card_timing_start', f'{card.get("name")}: measuring its speed before its first image',
                          job=ctx.jid, item=ctx.iid, data={'gpu': card.get('index'), 'prompt_id': pid})
            self._measure_wait(w, ctx, pid, card_factor.calibration_limit_s(card))
            self._take_timing(w, pid)
        except (Cancelled, Interrupted):
            if pid is not None:
                self._interrupt_quiet(w, pid)
            raise
        except Exception as e:      # the measurement is a convenience: it never fails an image
            self.log.warn('card_timing_failed', f'The graphics card could not be timed before its first image: {e}',
                          job=ctx.jid, item=ctx.iid, data={'gpu': card.get('index'), 'prompt_id': pid,
                                                           'seconds': round(time.monotonic() - t0, 1)})
            stuck = isinstance(e, ItemFailure) and e.event == 'deadline'
            if stuck:                  # a measurement that did not end: the engine is started again, as the preview does
                w.stop('the graphics card measurement took too long', kill=True)
            elif pid is not None and w.alive():
                self._interrupt_quiet(w, pid)
            if not w.alive():
                try:
                    w.ensure_started(self._gpu_lookup() if self.mode == 'comfy' else None,
                                     abort=lambda: ctx.shutdown or not self.accepting)
                except WorkerError as e2:      # as the image's own start: it waits for the engine
                    raise EngineNotReady(str(e2), ref=(e2.detail or {}).get('log_ref') if isinstance(e2.detail, dict)
                                         else None)
        finally:
            self._cleanup_worker_files(w, prefix, name)
        return store.measured(card) is not None

    def _measure_wait(self, w, ctx, pid, limit_s):
        """Wait for the measurement prompt (its history), as _wait_simple does, and stop it when the image is cancelled or
        the app stops."""
        t0 = time.monotonic()
        while time.monotonic() - t0 < limit_s:
            if ctx.cancel.is_set():
                self._interrupt_quiet(w, pid)
                raise Cancelled()
            if ctx.shutdown or not self.accepting:
                self._interrupt_quiet(w, pid)
                raise Interrupted()
            if not w.alive():
                raise ItemFailure('The engine closed during the graphics card measurement.', event='worker_crashed')
            h = w.client.history(pid, timeout=10.0)
            status = (h or {}).get('status') or {}
            if status.get('completed') and status.get('status_str') == 'success':
                return h
            if status.get('status_str') == 'error':
                raise ItemFailure('The engine stopped with an error during the graphics card measurement.',
                                  event='engine_error', data={'messages': status.get('messages')})
            time.sleep(0.25)
        raise ItemFailure('The graphics card measurement took too long and was stopped.', event='deadline')

    def _run_at_card_factor(self, jid, iid, run, ctx):
        """After a measurement: the image's deadlines, stall limits and the time it says, at the card's measured factor
        (its frozen run record, stage factors and the context)."""
        old = ctx.card_factor
        ctx.card_factor = self.card_factor_of(ctx.worker)
        if ctx.card_factor == old or not isinstance(run, dict) or run.get('factor') is None:
            return run
        run = card_factor.rescale_run(run, run.get('card_factor', 1.0), ctx.card_factor)     # it was frozen at that factor
        ctx.factor = float(run.get('factor') or 1.0)
        sf = run.get('stage_factors')
        if ctx.stage_factors is not None and isinstance(sf, list) and len(sf) == len(ctx.stage_factors):
            ctx.stage_factors = [float(x) for x in sf]
        self.store.update_item(jid, iid, run=run)
        return run

    def _take_timing(self, w, pid, fold=True):
        """After a prompt: fold spot's timing records of a measured card (24 GiB or less, on its own) into its factor. fold
        False (a Turbo prompt, timing_folds): the records are read and dropped, so the card's factor stays the product stack's
        (v6 Turbo)."""
        try:
            cards = self._cards_of(w)
            if len(cards) != 1 or not card_factor.measures(cards[0]):
                return
            secs = card_factor.read_records(w.output_dir, pid)
            if not fold:
                if secs:
                    self.log.info('card_timing_not_folded', f'{cards[0].get("name")}: the window time of a Turbo pass is not '
                                  "the card's factor", data={'gpu': cards[0].get('index'),
                                                              'seconds_per_window': [round(x, 4) for x in secs]})
                return
            for s in secs:
                self.card_factors.record(cards[0], s)
            if secs:
                self.log.info('card_timing', f'{cards[0].get("name")}: {statistics.median(secs):.3f} s per window',
                              data={'gpu': cards[0].get('index'), 'seconds_per_window': [round(x, 4) for x in secs],
                                    'card_factor': self.card_factors.factor(cards[0])})
        except Exception as e:      # timing is a convenience: it never fails an image
            self.log.warn('card_timing_failed', f'The card timing could not be read: {e}')

    def _running_count(self):
        return sum(1 for c in list(self.ctx.values()) if not c.worker_released)

    def _cards_if_started(self, mode, match_earlier, plan, queued=1, running=0):
        """How many cards an image of `plan` would run on if it started now (13 Nov 2026, FAST PORT FIX, the independent
        it, with the cards' free memory, the warm engines and the switch cost), for `queued` images waiting and `running`
        rendering. The defaults (1, 0) are an image on its own: the plan objects' `finish.single`. Never runs nvidia-smi,
        never changes the topology in use (the policy is asked about a copy)."""
        if not self._split_on():
            return 1
        if not engine_options.split_allowed(mode, match_earlier, earlier_proven=self._split_earlier_proven()):
            return 1
        if mode == 'fast' and not self._fast_share_ok():
            return 1
        st = self.settings.get()
        gpus = sorted(st['gpus'])
        cards = [dict(c, mem_free_gb=32.0 if c.get('mem_free_gb') is None else c['mem_free_gb']) for c in self._split_cards()]
        warm = [tuple(getattr(w, 'gpus', (w.gpu,))) for w in list(self.workers.values()) + list(self.multi.values())
                if w.state in ('ready', 'starting')]
        cur = copy.copy(self._topology) if self._topology is not None else None
        topo = gpu_policy.plan_topology(cards, gpus, max(1, int(queued)), int(running), cur, split_enabled=True,
                                        ram_cap_gb=float(st['ram_cap_gb']), waiting_mp=engine_options.plan_render_mp(plan),
                                        warm=warm, mode=mode)
        return len(topo.workers[0]) if topo.mode == 'split' and topo.workers else 1

    def _run_would(self, job, it, mode, waiting=None):
        """store.run_fn: the `run` an image would get if it started from its source now (it follows Settings), on the cards
        as Standard when Faster is on, as it will). waiting: the number of images in the queue (the store counts them once
        per view; counted here when not given). `cards` stays [] until the image is dispatched."""
        match = bool(self.settings.get().get('match_earlier'))
        plan = (it or {}).get('plan')
        cards = 1
        if it is not None:
            if waiting is None:
                waiting = len(self.store.queue_order())
            queued = int(waiting) + (0 if it.get('state') == 'queued' else 1)
            # The provisional run of a batch's images is planned with the whole batch counted as
            # waiting, and not behind the topology in use, so only a lone image is planned as shared (the job's first
            # answer once gave every image of a three-image Bolt batch the shared figure).
            batch = sum(1 for x in ((job or {}).get('items') or []) if x.get('state') in WAITING)
            queued = max(queued, batch)
            running = 0 if batch > 1 else self._running_count()
            cards = self._cards_if_started(mode, match and mode not in ('fast', TURBO_MODE), plan, queued, running)
        run = engine_options.run_info(mode, match_earlier=match, split=cards > 1, cards=cards, faster=self._faster_wanted(),
                                      plan=plan)
        return dict(self._with_card_factor(run, self._enabled_card_factor()), cards=[])

    def _run_choice(self, job, it):
        """(mode, match_earlier, faster) an image will run with if it starts now: from finished passes it keeps the numbers
        it started with; from its source it takes Settings' "Match earlier results" and "Speed up upscaling" as they are."""
        mode = self._item_mode(job, it)
        prev = it.get('run') if isinstance(it.get('run'), dict) and it['run'].get('frozen') else None
        later = int(it.get('stage_index') or 0) > 0
        if prev is None and later and mode == 'standard':


            return mode, True, False
        resume = prev is not None and later and prev.get('mode') == mode
        match = bool(prev.get('match_earlier')) if resume else bool(self.settings.get().get('match_earlier'))
        faster = bool(prev.get('faster')) if resume else self._faster_wanted()
        match = match and mode not in ('fast', TURBO_MODE)     # neither has an earlier graph or a Faster one
        return mode, match, faster and mode not in ('fast', TURBO_MODE) and not match

    def _frozen_run(self, jid, iid, worker):
        """The image starts: what it runs with, fixed for every pass (stored on the item as `run`). An image that goes on
        from finished passes keeps the numbers it started with, so one image never mixes the two; from its source it takes
        Settings' "Match earlier results" and "Speed up upscaling" as they are now. An image shared by several cards does not
        run Faster until FASTER_SPLIT_PROVEN (engine_options.run_info). Called with self._lock held, at dispatch."""
        job, it = self.store.get(jid), self.store.item(jid, iid)
        mode, match, faster = self._run_choice(job, it)
        cards = list(getattr(worker, 'gpus', (worker.gpu,)))
        run = engine_options.run_info(mode, match_earlier=match, frozen=True, split=len(cards) > 1, cards=len(cards),
                                      faster=faster, plan=it.get('plan'))
        run = self._with_card_factor(run, self.card_factor_of(worker))       # 5.0.2: the time at this card's factor
        if faster and not run['faster'] and banded_plan.is_banded(it.get('plan') or {}):
            self.log.info('faster_not_large_image', f'{it["name"]} uses the Large-image engine, so Speed up upscaling is not '
                          'used for it', job=jid, item=iid, data={'cards': cards})
        elif faster and not run['faster']:
            self.log.info('faster_not_shared', f'{it["name"]} runs on {len(cards)} GPUs, so Speed up upscaling is not used '
                          'for it', job=jid, item=iid, data={'cards': cards, 'faster_split': engine_options.faster_split_on()})
        out = dict(run, cards=cards)
        if mode == TURBO_MODE and not getattr(worker, 'warm_classic', False):
            # v6 Turbo: its engine holds no classic image's models (it starts, or starts fresh for this image after
            # _admit), so its said minutes count the first-item cost (engine_options.TURBO_FIRST_ITEM_S; store.run_view)
            out['start_s'] = engine_options.TURBO_FIRST_ITEM_S
        return out

    
    def cancel_item(self, jid, iid):
        with self._lock:
            it = self.store.item(jid, iid)
            st = it['state']
            ctx = self.ctx.get((jid, iid))
            if st in ('queued', 'interrupted', 'stopped'):
                self.store.update_item(jid, iid, state='cancelled', message='Cancelled', eta_s=None, event='item_cancelled',
                                       msg=f'Cancelled {it["name"]}' + (' before it started' if st != 'stopped' else ''),
                                       if_state={'queued', 'interrupted', 'stopped'})
                self._cleanup_work(jid, iid)
                self.live.drop(jid, iid)
                self._drop_from_pause(jid, iid)
            elif st == 'preparing':
                
                
                if ctx is not None:
                    ctx.stop = False          
                    ctx.cancel.set()
                self.store.update_item(jid, iid, state='cancelled', message='Cancelled', eta_s=None, cancel_requested=True,
                                       if_state={'preparing'}, event='item_cancelled',
                                       msg=f'Cancelled {it["name"]} while the engine was starting')
                if ctx is None:
                    self._cleanup_work(jid, iid)
            elif st in ('running', 'finishing'):
                if ctx is not None:
                    ctx.stop = False          
                    ctx.cancel.set()
                else:
                    self.log.warn('cancel_no_context', 'Active item without a worker context', job=jid, item=iid)
                self.store.update_item(jid, iid, message='Cancelling', cancel_requested=True, if_state={'running', 'finishing'},
                                       event='cancel_requested', msg=f'Cancelling {it["name"]}')
        self.wake()

    
    @staticmethod
    def _item_request(job, it):
        """The settings request an image runs with: its own (even {} = every default) or, when it has none, the job's.
        rendered with the job's Look, seed and protect while its record and sidecar said Default."""
        own = it.get('settings')
        return own if own is not None else job['settings']

    @staticmethod
    def _item_effective(job, it):
        return it.get('effective') or job['effective']

    def _plan_for(self, rec, request, force=None, wait=True):
        """(effective, plan dict, extra notes) for an image and a settings request; ApiError when they cannot run. wait:
        False under the runner's lock (the caller waited for the files' first check before it). It never
        waits for the Large-image table: its callers hold Runner._lock, and wait before they take it (_g1u_settle_refs)."""
        if not isinstance(request, dict):
            raise ApiError(400, 'bad_settings', 'Settings must be a JSON object.')
        self._refuse_turbo(request)
        try:
            params, eff = resolve_settings(request, halo=ui_facts.halo_listed(self))
        except controls.ControlError as e:
            raise ApiError(400, 'bad_settings', plain_control_error(e), data={'detail': str(e)})
        self._check_mode(eff, wait=wait)
        if force and eff.get('mode') == TURBO_MODE:       # Turbo has no Large-image graph (engine/executor.py 'mode')
            raise ApiError(400, 'turbo_unavailable', engine_options.TURBO_REFUSALS['classic_only'],
                           data={'reason': 'classic_only'})
        scale = eff['scale']
        ram_cap = float(self.settings.get()['ram_cap_gb'])
        plan = self._planned(rec, scale, ram_cap, force, mode=eff.get('mode', 'standard'),
                             halo=bool(params.get('halo_reduction')), params=params)
        if eff.get('mode') == TURBO_MODE:        # Turbo's own limits first, in its words (its memory figure, its tested size)
            self._check_mode(eff, plan, wait=False)
        reason = plan.reason if not plan.ok else ram_refusal(plan, ram_cap)
        by_plan = bool(reason)                   # the planner's or the memory cap's: only these can the table lift (S4)
        if not reason:                           # 5.0.2: graphics memory, before the start
            reason = self._vram_refusal(plan, protect=bool(params.get('protect_terms')), mode=eff.get('mode'))
        if not reason:                           # 5.0.2: physical memory beside commit (a Large-image plan's planes)
            reason = self._physical_refusal(plan, params)
        if reason:
            if by_plan:
                reason += self._probe_note(rec, scale, ram_cap, eff.get('mode', 'standard'), plan, params)
            raise ApiError(400, 'plan_refused', f'{rec["name"]} cannot be upscaled {scale}×: {reason}', data={'reason': reason})
        self._check_mode(eff, plan, wait=False)          
        notes = []
        if rec['alpha'] and eff['output_format'] == 'jpeg':
            notes.append('JPEG has no transparency: the transparent areas are filled. Choose PNG or TIFF to keep them.')
        notes += halo_notes(plan, params)
        vram_note = self._vram_note(plan, protect=bool(params.get('protect_terms')))
        if vram_note:
            notes.append(vram_note)
        return eff, plan.to_dict(), notes

    def _base_notes(self, it):
        return [n for n in (it.get('notes') or []) if not n.startswith('JPEG has no transparency') and n != HALO_CLASSIC_NOTE
                and n != HALO_TURBO_NOTE and not n.startswith(HALO_MEMORY_NOTE.split('{')[0]) and not is_vram_note(n)]

    def _reset_stage_files(self, jid, iid, n, keep):
        """Keep the finished stage files when `keep` (same plan and settings), else remove them. Returns the stage to start."""
        work = self.cfg.work_dir / jid / iid
        if keep:
            return next((i for i in range(n) if not self._stage_file_ok(jid, iid, i)), n)
        for f in list(work.glob('stage*')) if work.is_dir() else []:
            try:
                f.unlink()
            except OSError as e:
                self.log.warn('work_cleanup_failed', f'A finished pass could not be removed: {e}', job=jid, item=iid)
        if (work / 'planes').is_dir():         # 5.0.2: a Large-image pass's planes and its saved first part go too
            shutil.rmtree(work / 'planes', ignore_errors=True)
        return 0


    def _kept_dir(self, jid, iid):
        return self.cfg.work_dir / jid / iid / 'kept'

    @staticmethod
    def _kept_matches(kept, eff, plan):
        return bool(kept) and same_record(kept.get('effective'), eff) and same_plan(kept.get('plan'), plan)

    def _set_passes_aside(self, jid, iid, it, eff_now):
        """The settings change: move this image's finished passes (made with `eff_now` and its plan) to the kept folder.
        Returns the kept record for the item (an earlier one stays when there were no finished passes)."""
        work = self.cfg.work_dir / jid / iid
        kept_rec = it.get('kept_passes')
        k = int(it.get('stage_index') or 0)
        files = sorted(work.glob('stage*')) if work.is_dir() else []
        if self._keeps_planes(jid):          # 5.0.2 wave 3: kept/ is the developer keep-planes folder; passes are not set aside
            self._reset_stage_files(jid, iid, len(it['plan']['stages']), keep=False)
            return None
        if k <= 0 or not files:
            self._reset_stage_files(jid, iid, len(it['plan']['stages']), keep=False)   
            return kept_rec
        d = self._kept_dir(jid, iid)
        try:
            if d.exists():
                shutil.rmtree(d)                     
            d.mkdir(parents=True)
            for f in files:
                os.replace(f, d / f.name)
        except OSError as e:
            self.log.warn('passes_aside_failed', f'The finished passes could not be set aside, so they are removed: {e}',
                          job=jid, item=iid)
            self._reset_stage_files(jid, iid, len(it['plan']['stages']), keep=False)
            shutil.rmtree(d, ignore_errors=True)
            return None
        self.log.info('passes_kept', f'{k} finished pass{"es" if k > 1 else ""} kept aside while the settings differ',
                      job=jid, item=iid, data={'stage_index': k})
        return {'effective': eff_now, 'plan': it['plan'], 'stage_index': k}

    def _restore_passes(self, jid, iid, kept_rec):
        """Settings match the kept passes again: put them back. Returns the stage to start (the first one not finished)."""
        work = self.cfg.work_dir / jid / iid
        d = self._kept_dir(jid, iid)
        n = len(kept_rec['plan']['stages'])
        self._reset_stage_files(jid, iid, n, keep=False)     
        try:
            for f in sorted(d.iterdir()) if d.is_dir() else []:
                os.replace(f, work / f.name)
            if d.is_dir():
                d.rmdir()
        except OSError as e:
            self.log.warn('passes_restore_failed', f'The kept passes could not all be put back; the image starts from its '
                          f'source: {e}', job=jid, item=iid)
            self._reset_stage_files(jid, iid, n, keep=False)
            self._drop_kept(jid, iid)
            return 0
        k = min(int(kept_rec.get('stage_index') or 0), self._reset_stage_files(jid, iid, n, keep=True))
        self.log.info('passes_restored', f'The settings match the finished passes again: it goes on from pass {k + 1}'
                      if k < n else 'The settings match the finished passes again', job=jid, item=iid,
                      data={'stage_index': k})
        return k

    def _drop_kept(self, jid, iid):
        if self._keeps_planes(jid):          # 5.0.2 wave 3, developer keep-planes: kept/ holds the kept planes instead
            return
        d = self._kept_dir(jid, iid)
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
            if d.exists():
                self.log.warn('work_cleanup_failed', f'Kept passes could not all be removed: {d}', job=jid, item=iid)

    def stop_image(self, media_id, jid=None, iid=None):
        """POST /api/cancel?image=: the open item of that image (or the one named) -> stop_item. Returns (job, item)."""
        if jid or iid:
            if not (jid and iid):
                raise ApiError(400, 'bad_request', 'Give both job and item.')
            try:
                it = self.store.item(jid, iid)
            except NotFound:
                raise ApiError(404, 'not_found', 'Unknown job or item.')
            if media_id and it['media_id'] != media_id:
                raise ApiError(400, 'bad_request', 'That item is not this image.')
        else:
            open_ = self.store.items_where(lambda j, x: x.get('media_id') == media_id
                                           and x['state'] in ('queued', 'preparing', 'running', 'interrupted', 'finishing'))
            if not open_:
                raise ApiError(404, 'unknown_image', 'This image is not being upscaled or waiting.')
            order = {k: i for i, k in enumerate(self.store.queue_order())}
            open_.sort(key=lambda r: (r[1]['state'] not in ACTIVE, order.get((r[0], r[1]['id']), 1 << 30)))
            jid, iid = open_[0][0], open_[0][1]['id']
        self.stop_item(jid, iid)
        return jid, iid

    def stop_item(self, jid, iid):
        with self._lock:
            job = self.store.get(jid)
            it = next((x for x in job['items'] if x['id'] == iid), None)
            if it is None:
                raise NotFound(f'{jid}/{iid}')
            st, ctx = it['state'], self.ctx.get((jid, iid))
            eff = self._item_effective(job, it)
            if st in WAITING:
                self.store.update_item(jid, iid, state='stopped', message='Stopped', eta_s=None, gpu=None, cards=[],
                                       ran_with=eff, ran_with_request=self._item_request(job, it), at=None, queue_front=None,
                                       if_state=WAITING, event='item_stopped', msg=f'Stopped {it["name"]} before it started')
            elif st == 'running' and ctx is not None and ctx.worker_released:


                raise ApiError(409, 'not_stoppable', 'This image is being saved and cannot be stopped now.')
            elif st in ('preparing', 'running') and ctx is not None:
                ctx.stop = True
                ctx.cancel.set()
                at = self.live.at(jid, iid)
                if st == 'preparing':     
                    self.store.update_item(jid, iid, state='stopped', message='Stopped', eta_s=None, gpu=None, cards=[],
                                           ran_with=eff, ran_with_request=self._item_request(job, it), at=at,
                                           if_state={'preparing'}, event='item_stopped',
                                           msg=f'Stopped {it["name"]} while it was being prepared')
                else:
                    self.store.update_item(jid, iid, message='Stopping', stop_requested=True, ran_with=eff,
                                           ran_with_request=self._item_request(job, it), if_state={'running'},
                                           event='stop_requested', msg=f'Stopping {it["name"]}')
            elif st == 'finishing':
                raise ApiError(409, 'not_stoppable', 'This image is being saved and cannot be stopped now.')
            else:
                raise ApiError(409, 'not_stoppable', f'This image is {st} and cannot be stopped.', data={'state': st})
        self.wake()

    def _end_stopped(self, w, ctx):
        jid, iid = ctx.jid, ctx.iid
        at = self.live.freeze(jid, iid, 'stopped')
        try:
            job = self.store.get(jid)
            it = next(x for x in job['items'] if x['id'] == iid)
        except (NotFound, StopIteration):
            return
        if it['state'] != 'stopped':
            where = ''
            if at and at.get('pass') and at.get('step'):
                where = f' at the {at["pass"]} pass, step {at["step"]}'
            self._record(jid, iid, state='stopped', message='Stopped', eta_s=None, gpu=None, cards=[], stop_requested=False,
                         at=at, ran_with=self._item_effective(job, it), ran_with_request=self._item_request(job, it),
                         event='item_stopped', msg=f'Stopped {it["name"]}{where}', data={'at': at})
        elif at:
            self._record(jid, iid, at=at, stop_requested=False)
        if not ctx.worker_released:
            self._cleanup_item_worker_files(w, jid, iid)

    def requeue_item(self, jid, iid, settings=None, front=True, as_before=False):
        """POST /api/jobs/<job>/items/<item>/requeue: a stopped, failed or cancelled image -> queued (contract section 4).
        settings: these settings; as_before: the settings it last ran with ("Queue again as before"); neither: its own."""
        if not self.accepting:
            raise ApiError(503, 'shutting_down', 'The app is closing. Try again in a moment.')
        if settings is not None and not isinstance(settings, dict):
            raise ApiError(400, 'bad_settings', 'Settings must be a JSON object.')
        self._wait_mode_files(self._requeue_effective(jid, iid, settings, as_before))   # once, before the lock
        self._g1u_settle_refs([(jid, iid)], settings, as_before)    # 5.0.2 wave 3: any wait for the table, outside the lock
        with self._lock:
            job = self.store.get(jid)
            it = next((x for x in job['items'] if x['id'] == iid), None)
            if it is None:
                raise NotFound(f'{jid}/{iid}')
            if it['state'] not in ('stopped', 'failed', 'cancelled'):
                raise ApiError(409, 'not_requeueable', f'This image is {it["state"]} and cannot be queued again.',
                               data={'state': it['state']})
            unwinding = self.ctx.get((jid, iid))
            if unwinding is not None and not self._may_supersede(unwinding, it['state'], ('stopped', 'cancelled')) \
                    and not (getattr(unwinding, 'paused_end', False) and it['state'] == 'stopped'):
                # An image the pause has recorded as stopped is taken over while its thread frees the card (a
                # Large-image engine's stop and commit settle can take a minute); it starts once the card is free
                raise ApiError(409, 'not_requeueable', RELEASING_TEXT, data={'state': it['state']})
            try:
                rec = self.media.get(it['media_id'])
            except KeyError:
                raise ApiError(400, 'unknown_image', 'This image is no longer in the list. Add it again.')
            kept_rec = self.store.item(jid, iid).get('kept_passes')
            ran = it.get('ran_with') or self._item_effective(job, it)
            if as_before:
                req = it.get('ran_with_request') or self._item_request(job, it)
            else:
                req = self._item_request(job, it) if settings is None else settings
            eff, plan, extra_notes = self._plan_for(rec, req, job.get('dev_force_engine'), wait=False)
            # The job's output folder is reused, so a save that would pass the path limit is refused here, before
            # any finished pass is touched (also a change to Bolt, whose results' names are longer)
            self._check_names(job['output_dir'], [dict(it, plan=plan)], eff['output_format'], eff.get('mode'))
            work = self.cfg.work_dir / jid / iid
            if not (work / 'input.png').is_file():
                shutil.rmtree(work, ignore_errors=True)
                self.media.copy_for_job(it['media_id'], work)
            n = len(plan['stages'])
            changed = not same_record(eff, ran)      
            same = not changed and same_plan(plan, it['plan'])
            if it['state'] == 'stopped' and self._kept_matches(kept_rec, eff, plan):
                k = self._restore_passes(jid, iid, kept_rec)       
            else:
                k = self._reset_stage_files(jid, iid, n, keep=same and it['state'] == 'stopped')
                self._drop_kept(jid, iid)
            self._front_seq = max(time.time(), self._front_seq + 0.001)
            own = settings is not None or as_before or it.get('settings') is not None
            timings = {'queued': now_iso(), 'stages': [x for x in (it.get('timings') or {}).get('stages', [])
                                                       if x.get('index', n) < k and x.get('finished')]}
            text = f'Queued {it["name"]} again' + (' with new settings' if changed else '')
            self.store.update_item(jid, iid, state='queued', settings=req if own else None, effective=eff if own else None,
                                   plan=plan, stage_index=k, stage=min(k, n - 1), stages=n, stages_done=k, stage_progress=0.0,
                                   progress=0.0, progress_estimated=False, eta_s=None, message='Waiting', message_log_ref=None,
                                   output=None, sidecar=None, error=None, cancel_requested=False, stop_requested=False,
                                   publishing=None, result_ready=False, gpu=None, cards=[], at=None, ran_with=None,
                                   ran_with_request=None, kept_passes=None,
                                   queue_front=self._front_seq if front else None, timings=timings,
                                   notes=self._base_notes(it) + extra_notes, if_state={'stopped', 'failed', 'cancelled'},
                                   event='item_requeued_by_user', msg=text,
                                   data={'front': bool(front), 'stage_index': k, 'settings_changed': changed,
                                         'effective': eff})
            if unwinding is not None:


                unwinding.superseded = True
                unwinding.carry_on = False
            self.live.drop(jid, iid)
        self.wake()
        return self.store.get(jid)

    def _requeue_effective(self, jid, iid, settings, as_before):
        """The effective settings a requeue of this image would ask for (None when they cannot be read now: the locked
        path then answers as before). Read without the runner's lock, only to know whether to wait for Bolt's files."""
        try:
            job = self.store.get(jid)
            it = next((x for x in job['items'] if x['id'] == iid), None)
            if it is None:
                return None
            if as_before:
                req = it.get('ran_with_request') or self._item_request(job, it)
            else:
                req = self._item_request(job, it) if settings is None else settings
            return resolve_settings(req, halo=ui_facts.halo_listed(self))[1] if isinstance(req, dict) else None
        except (NotFound, controls.ControlError, KeyError, TypeError):
            return None

    def set_item_settings(self, refs, settings):
        """POST /api/items/settings (contract section 5): each listed waiting or stopped image takes these settings."""
        if not isinstance(refs, list) or not refs or len(refs) > 1000:
            raise ApiError(400, 'bad_request', 'Send {items: [{job_id, item_id}, ...], settings: {...}}.')
        if not isinstance(settings, dict):
            raise ApiError(400, 'bad_settings', 'Settings must be a JSON object.')
        self._refuse_turbo(settings)
        try:
            _, eff_req = resolve_settings(settings, halo=ui_facts.halo_listed(self))
        except controls.ControlError as e:
            raise ApiError(400, 'bad_settings', plain_control_error(e), data={'detail': str(e)})
        if self._any_plannable(refs):        # Wait once, before the lock, never per image
            self._wait_mode_files(eff_req)
        self._g1u_settle_refs([(r.get('job_id'), r.get('item_id')) for r in refs if isinstance(r, dict)], settings)
        applied, refused = [], []
        for ref in refs:
            jid = ref.get('job_id') if isinstance(ref, dict) else None
            iid = ref.get('item_id') if isinstance(ref, dict) else None
            if not isinstance(jid, str) or not isinstance(iid, str):
                raise ApiError(400, 'bad_request', 'Each item needs job_id and item_id.')
            with self._lock:
                try:
                    job = self.store.get(jid)
                except NotFound:
                    refused.append({'job_id': jid, 'item_id': iid, 'code': 'not_found', 'reason': 'Unknown job.'})
                    continue
                it = next((x for x in job['items'] if x['id'] == iid), None)
                if it is None:
                    refused.append({'job_id': jid, 'item_id': iid, 'code': 'not_found', 'reason': 'Unknown image in this job.'})
                    continue
                if it['state'] in ACTIVE:
                    refused.append({'job_id': jid, 'item_id': iid, 'code': 'started', 'reason': 'This image has started.'})
                    continue
                unwinding = self.ctx.get((jid, iid))
                if unwinding is not None and not self._may_supersede(unwinding, it['state'], ('stopped',)):
                    
                    refused.append({'job_id': jid, 'item_id': iid, 'code': 'started', 'reason': RELEASING_TEXT})
                    continue
                if it['state'] not in ('queued', 'interrupted', 'stopped'):
                    refused.append({'job_id': jid, 'item_id': iid, 'code': 'bad_state',
                                    'reason': f'This image is {it["state"]}.'})
                    continue
                try:
                    rec = self.media.get(it['media_id'])
                    eff, plan, extra_notes = self._plan_for(rec, settings, job.get('dev_force_engine'), wait=False)
                except KeyError:
                    refused.append({'job_id': jid, 'item_id': iid, 'code': 'unknown_image',
                                    'reason': 'This image is no longer in the list.'})
                    continue
                except ApiError as e:
                    refused.append({'job_id': jid, 'item_id': iid, 'code': e.code, 'reason': e.message})
                    continue
                n = len(plan['stages'])
                eff_now = self._item_effective(job, it)
                same = same_record(eff, eff_now) and same_plan(plan, it['plan'])
                raw = self.store.item(jid, iid)
                kept_rec = raw.get('kept_passes')
                if same:
                    k = it['stage_index']
                elif self._kept_matches(kept_rec, eff, plan):
                    k, kept_rec = self._restore_passes(jid, iid, kept_rec), None   
                else:
                    kept_rec, k = self._set_passes_aside(jid, iid, raw, eff_now), 0
                rec2 = self.store.update_item(jid, iid, settings=settings, effective=eff, plan=plan, stages=n,
                                              stage_index=k, stage=min(k, n - 1), stages_done=k, kept_passes=kept_rec,
                                              notes=self._base_notes(it) + extra_notes,
                                              if_state={'queued', 'interrupted', 'stopped'}, event='item_settings_changed',
                                              msg=f'New settings for {it["name"]}', data={'effective': eff})
                if rec2 is None:
                    refused.append({'job_id': jid, 'item_id': iid, 'code': 'started', 'reason': 'This image has started.'})
                    continue
                applied.append({'job_id': jid, 'item_id': iid, 'effective': eff, 'plan': plan})
        self.wake()
        return {'applied': applied, 'refused': refused}

    def _any_plannable(self, refs):
        """Whether any listed image is one set_item_settings would plan (waiting or stopped, not started), read without the
        runner's lock: only then may a Bolt request wait for the files' first check (a request for started images never
        waits)."""
        for ref in refs:
            if not isinstance(ref, dict):
                continue
            try:
                job = self.store.get(ref.get('job_id'))
            except (NotFound, TypeError):
                continue
            it = next((x for x in job['items'] if x['id'] == ref.get('item_id')), None)
            if it is not None and it['state'] in ('queued', 'interrupted', 'stopped'):
                return True
        return False

    def cancel_job(self, jid):
        """Queued images first (so the other GPU cannot pick the next one meanwhile), then the running ones."""
        with self._lock:
            job = self.store.get(jid)
            open_items = [it for it in job['items'] if it['state'] not in TERMINAL]
            for it in sorted(open_items, key=lambda x: x['state'] in ACTIVE):
                self.cancel_item(jid, it['id'])

    def _keeps_planes(self, jid):
        """5.0.2 wave 3 (contracts.keep_planes): this job keeps its Large-image planes and stage files under kept/ (a job of a
        developer build that asked for dev_keep_planes; a release build ignores the field)."""
        try:
            return bool(build_channel.is_dev() and self.store.get(jid).get('dev_keep_planes'))
        except (NotFound, AttributeError, KeyError):
            return False

    def _keep_stage_files(self, jid, iid, classic=False):
        """Developer keep-planes: move the item's Large-image stage files stage<k>.u8 to kept/ before the work folder goes,
        and record them (the item's timings 'kept' and the log). classic (v6b:engine-fix, engine-check): a classic
        plan's pass pictures stage<k>.png instead, so a proof row can read every pass's output (Bolt 4x's first pass against
        Bolt 2x's output). Never raises."""
        work = self.cfg.work_dir / jid / iid
        kept = self._kept_dir(jid, iid)
        moved = []
        try:
            kept.mkdir(parents=True, exist_ok=True)
            for f in sorted(work.glob('stage*.png' if classic else 'stage*.u8')) if work.is_dir() else []:
                os.replace(f, kept / f.name)
                moved.append(str(kept / f.name))
        except OSError as e:
            self.log.warn('dev_keep_failed', f'A stage file could not be kept: {e}', job=jid, item=iid)
        if moved:
            try:
                it = self.store.item(jid, iid)
                timings = dict(it.get('timings') or {})
                timings['kept'] = sorted(set(timings.get('kept') or []) | set(moved))
                self.store.update_item(jid, iid, timings=timings)
            except NotFound:
                pass
            self.log.info('dev_planes_kept', 'Developer build: the stage files were kept', job=jid, item=iid,
                          data={'kept': moved})
        return moved

    def _keep_before_done(self, jid, iid, plan):
        """5.0.2 wave-4 merge (contracts.keep_planes), developer keep-planes only: the item's stage files are in kept/ and in
        its timings' 'kept' list before the image reads done, so a reader that reads the record when the image is done (the
        proof's service driver) finds every pass's stage file; _cleanup_work's own call then finds nothing left to move. A
        job without the setting and a release build do nothing here. v6: a Classic plan's pass pictures
        are kept the same way (stage<k>.png), after the result is saved."""
        if self._keeps_planes(jid):
            self._keep_stage_files(jid, iid, classic=not banded_plan.is_banded(plan or {}))

    def _cleanup_work(self, jid, iid):
        d = self.cfg.work_dir / jid / iid
        try:
            banded = banded_plan.is_banded(self.store.item(jid, iid).get('plan') or {})
        except NotFound:
            banded = False
        if self._keeps_planes(jid):              # 5.0.2 wave 3, developer builds: kept/ stays until the item is cleared
            self._keep_stage_files(jid, iid, classic=not banded)      # v6: a classic plan's pass pictures
            try:
                for p in list(d.iterdir()) if d.is_dir() else []:
                    if p.name == 'kept':
                        continue
                    shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink()
            except OSError as e:
                self.log.warn('work_cleanup_failed', f'Work files could not all be removed: {e}', job=jid, item=iid)
            return
        try:
            if d.exists():
                shutil.rmtree(d, ignore_errors=True)
                if d.exists():
                    self.log.warn('work_cleanup_failed', f'Work files could not all be removed: {d}', job=jid, item=iid)
            parent = self.cfg.work_dir / jid
            if parent.exists() and not any(parent.iterdir()):
                parent.rmdir()
        except OSError as e:
            self.log.warn('work_cleanup_failed', f'Work files could not all be removed: {e}', job=jid, item=iid)

    def _classic_halo(self, plan, st, k, n, w, work, prefix):
        """v6 Halo Reduction (beta) on a classic pass: (dehalo, anchor file name, anchor_factor), all None unless the plan
        carries the clamp (planner.with_halo: halo_fix, and dehalo_f on its last stage) and k is that stage. A later last
        pass first writes its anchor beside its input in the worker's input folder (images.halo_anchor: the original resampled
        to the pass input and padded as it is; removed with the pass's other files, and written again when the pass runs
        again), with anchor_factor = the stage's dehalo_f."""
        fix = plan.get('halo_fix') if isinstance(plan, dict) else None
        if fix is None or k != n - 1:
            return None, None, None
        f = st.get('dehalo_f')
        if f is None:
            raise ItemFailure('This image was stopped because its plan names Halo Reduction (beta) without its last pass. '
                              'Details are in the log.', event='halo_plan_invalid', data={'stage': st})
        if k == 0:
            return fix, None, None
        orig = images.load_rgb(work / 'input.png')
        aname = prefix + '_anchor.png'
        images.save_png_atomic(images.halo_anchor(orig, st['input_size'], st['padded_size']), w.input_dir / aname,
                               compress_level=1)
        return fix, aname, float(f)

    def _cleanup_worker_files(self, w, prefix, input_name=None):
        """Remove a prompt's input and output files from the worker folders. Never raises: a file the engine still holds
        (Windows sharing violation) is logged and removed by the next housekeeping sweep."""
        paths = [w.input_dir / input_name] if input_name else []
        try:
            paths += list(w.input_dir.glob(prefix + '*')) + list(w.output_dir.glob(prefix + '_*'))
        except OSError as e:
            self.log.warn('worker_cleanup_failed', f'Worker files could not be listed: {e}', data={'gpu': w.gpu})
            return
        for p in paths:
            try:
                if p.exists():
                    p.unlink()
            except OSError as e:
                self.log.warn('worker_cleanup_failed', f'Worker file {p.name} could not be removed: {e}',
                              data={'gpu': w.gpu, 'path': str(p)})

    def _cleanup_item_worker_files(self, w, jid, iid):
        """Every input/output file of this item's passes in the worker folders (cu_<job>_<item>_s<k>...)."""
        rx = re.compile(rf'^cu_{jid}_{iid}_s\d+([._]|$)')
        for d in (w.input_dir, w.output_dir):
            try:
                names = [p for p in d.iterdir() if rx.match(p.name)] if d.is_dir() else []
            except OSError as e:
                self.log.warn('worker_cleanup_failed', f'Worker files could not be listed: {e}', data={'gpu': w.gpu})
                continue
            for p in names:
                try:
                    p.unlink()
                except OSError as e:
                    self.log.warn('worker_cleanup_failed', f'Worker file {p.name} could not be removed: {e}',
                                  data={'gpu': w.gpu, 'path': str(p)})

    
    def _stage_file_ok(self, jid, iid, k):
        """A stage file counts as finished only when it exists and its PNG structure is intact (a crash can leave a file
        whose data never reached the disk); a damaged one is logged and rendered again. 5.0.2: a Large-image stage's file is
        its output plane stage{k}.u8, finished only when complete, of the stage's output size and of its recorded hash."""
        try:
            plan = self.store.item(jid, iid).get('plan') or {}
        except (NotFound, AttributeError, KeyError):
            plan = {}
        if banded_plan.is_banded(plan):
            return self._stage_plane_ok(jid, iid, k, plan)
        p = self.cfg.work_dir / jid / iid / f'stage{k}.png'
        if not p.is_file():
            return False
        from PIL import Image
        try:
            with Image.open(p) as im:
                im.verify()
            return True
        except (OSError, ValueError, SyntaxError) as e:
            self.log.warn('stage_file_damaged', f'Pass {k + 1} of this image is damaged and is made again', job=jid,
                          item=iid, stage=k, data={'path': str(p), 'error': str(e)})
            return False

    def _stage_plane_ok(self, jid, iid, k, plan):
        from engine import planes
        p = self.cfg.work_dir / jid / iid / banded_runner.stage_plane_name(k)
        if not p.is_file():
            return False
        try:
            ow, oh = plan['stages'][k]['output_size']
            planes.validate(p, shape=(oh, ow, 3), dtype='u8', check_sha=True)
            return True
        except (planes.PlaneError, IndexError, KeyError, TypeError, ValueError) as e:
            self.log.warn('stage_file_damaged', f'Pass {k + 1} of this image is damaged and is made again', job=jid,
                          item=iid, stage=k, data={'path': str(p), 'error': str(e)})
            return False

    def _published_check(self, job, it, raise_errors=False):
        """(output, sidecar) when this item's output is already in its output folder, else None. Looks at the item's own
        `publishing` record first (the output was being renamed into place), then at the sidecars named after the image
        (glob-free match, so names such as 'photo [1]' work). A missing sidecar of a published output is written. Every
        outcome is logged. With raise_errors an unreachable folder raises OSError instead of answering None."""
        jid, iid = job['id'], it['id']
        out_dir = Path(job['output_dir'])
        stem = images.safe_stem(it['name'])
        prefix = f'{stem}_cu{self._item_effective(job, it)["scale"]}x'
        try:
            pub = it.get('publishing')
            if pub and Path(pub['output']).is_file() and Path(pub['output']).stat().st_size == pub.get('bytes'):
                out = Path(pub['output'])
                side = next((s for s in images.sidecar_candidates(out) if s.is_file() and self._sidecar_matches(s, jid, iid)),
                            None)
                if side is None:
                    side = images.write_sidecar(out, pub['sidecar_json'].encode('utf8'))
                    self.log.info('sidecar_rewritten', f'The recipe file of {out.name} was written after a restart',
                                  job=jid, item=iid, data={'output': str(out), 'sidecar': str(side)})
                self.log.info('published_check', f'{out.name} was already saved', job=jid, item=iid,
                              data={'output': str(out), 'sidecar': str(side), 'via': 'publishing record'})
                return str(out), str(side)
            if pub and Path(pub['output']).is_file():
                self.log.warn('published_check_mismatch', f'{Path(pub["output"]).name} is incomplete; the result is saved '
                              'again under a new name', job=jid, item=iid, data={'publishing': {k: v for k, v in pub.items()
                                                                                                 if k != 'sidecar_json'}})
            names = sorted(e.name for e in os.scandir(out_dir) if e.is_file()) if out_dir.is_dir() else []
            for name in names:
                if not (name.startswith(prefix) and name.endswith('.json')):
                    continue
                side = out_dir / name
                meta = self._read_sidecar(side)
                if meta is None or meta.get('job') != jid or meta.get('item') != iid:
                    continue
                out = Path((meta.get('output') or {}).get('path') or '')
                want = (meta.get('output') or {}).get('bytes')
                if out.is_file() and (want is None or out.stat().st_size == want):
                    self.log.info('published_check', f'{out.name} was already saved', job=jid, item=iid,
                                  data={'output': str(out), 'sidecar': str(side), 'via': 'sidecar'})
                    return str(out), str(side)
                self.log.warn('published_check_mismatch', f'{name} names this image but its output is missing or '
                              'incomplete; the result is saved again', job=jid, item=iid, data={'sidecar': str(side)})
        except (OSError, images.OutputError) as e:
            self.log.warn('published_check_failed', f'The output folder {out_dir} could not be checked: {e}', job=jid,
                          item=iid, data={'error': str(e), 'raise': raise_errors})
            if raise_errors:
                raise OSError(str(e)) if not isinstance(e, OSError) else e
            return None
        self.log.debug('published_check', 'No saved result found for this image', job=jid, item=iid,
                       data={'output_dir': str(out_dir), 'prefix': prefix})
        return None

    def _read_sidecar(self, path):
        try:
            meta = json.loads(Path(path).read_text(encoding='utf8'))
            return meta if isinstance(meta, dict) else None
        except ValueError as e:
            self.log.warn('sidecar_unreadable', f'The recipe file {Path(path).name} could not be read: {e}',
                          data={'path': str(path)})
            return None

    def _sidecar_matches(self, path, jid, iid):
        meta = self._read_sidecar(path)
        return meta is not None and meta.get('job') == jid and meta.get('item') == iid

    
    def _user_cancelled(self, ctx):
        if ctx.cancel.is_set():
            return True
        try:
            return self.store.item(ctx.jid, ctx.iid)['state'] in ('cancelled', 'stopped')
        except NotFound:
            return False

    def _fail_fields(self, jid, iid):
        """Where a failed image stopped and what it ran with (its last live frame is kept)."""
        at = self.live.freeze(jid, iid, 'failed')
        try:
            job = self.store.get(jid)
            it = next(x for x in job['items'] if x['id'] == iid)
            return {'at': at, 'ran_with': self._item_effective(job, it), 'ran_with_request': self._item_request(job, it),
                    'gpu': None, 'cards': []}
        except (NotFound, StopIteration):
            return {'at': at}

    def _run_item_safe(self, w, ctx):
        jid, iid = ctx.jid, ctx.iid
        try:
            self._run_item(w, ctx)
        except Paused as e:
            if ctx.cancel.is_set():            # a Cancel or a Stop came after the pass: it wins over the pause
                self._end_cancelled(w, ctx)
            else:
                n = len((self.store.item(jid, iid).get('plan') or {}).get('stages') or [])
                self._end_paused(w, ctx, int(e.args[0]), n)
        except Cancelled:
            self._end_cancelled(w, ctx)
        except Interrupted:
            if self._user_cancelled(ctx):
                self._end_cancelled(w, ctx)
            else:
                self._end_interrupted(ctx)
        except EngineNotReady as e:
            if self._user_cancelled(ctx):
                self._end_cancelled(w, ctx)
            elif ctx.shutdown or not self.accepting:
                self._end_interrupted(ctx)
            else:
                self._record(jid, iid, state='queued', message=f'Waiting for the engine: {e}', message_log_ref=e.ref,
                             event='item_waiting', level='warn', msg=f'Waiting for the engine: {e}',
                             data={'log_ref': e.ref})
        except ItemFailure as e:
            ref = self.log.error(e.event, e.text, job=jid, item=iid, stage=self._stage_of(jid, iid), data=e.data)
            if e.kill_worker:
                try:
                    w.stop(f'{e.event} (ref {ref})', kill=True)
                except Exception as e2:
                    if not banded_runner.marked(w):
                        raise                     # an engine no Large-image prompt was sent to: as in 5.0.1
                    # 5.0.2 wave 4: a Large-image engine that cannot be killed either is kept out of use
                    # (Worker.stop), and the image still ends plainly instead of being left active with no thread
                    self.log.error('banded_engine_release_failed', banded_runner.RELEASE_FAILED_TEXT.format(
                        where=w.where(), error=e2), job=jid, item=iid, data={'error': str(e2), 'kill': True})
            if self._user_cancelled(ctx):
                self._end_cancelled(w, ctx)
            else:
                counted = self._end_batch_first(jid, iid, 'failed')    # Before the window reads failed
                self._record(jid, iid, state='failed', message=e.text, eta_s=None,
                             error={'text': e.text, 'log_ref': ref, 'code': e.code}, event='item_state', msg=f'Failed: {e.text}', level='warn', data={'log_ref': ref},
                             **self._fail_fields(jid, iid))
                if not e.keep_work:
                    self._cleanup_work(jid, iid)
                self._cleanup_item_worker_files(w, jid, iid)
                if not counted:
                    self.batch.finished('failed', self._work_left(exclude=(jid, iid)))
        except StateError as e:
            if self._user_cancelled(ctx):   
                self.log.info('item_cancel_race', 'The image was cancelled while it was being started', job=jid, item=iid,
                              data={'detail': str(e)})
                self._end_cancelled(w, ctx)
            else:
                ref = self.log.exception('item_crashed', 'Unexpected state change while processing an image', e, job=jid,
                                         item=iid)
                text = f'Something went wrong while processing this image. Details are in the log (ref {ref}).'
                counted = self._end_batch_first(jid, iid, 'failed')    # Before the window reads failed
                self._record(jid, iid, state='failed', message=text, eta_s=None,
                             error={'text': text, 'log_ref': ref, 'code': 'internal'},
                             **self._fail_fields(jid, iid))
                self._cleanup_item_worker_files(w, jid, iid)
                if not counted:
                    self.batch.finished('failed', self._work_left(exclude=(jid, iid)))
        except Exception as e:   
            ref = self.log.exception('item_crashed', 'Unexpected error while processing an image', e, job=jid, item=iid)
            if self._user_cancelled(ctx):
                self._end_cancelled(w, ctx)
            else:
                text = f'Something went wrong while processing this image. Details are in the log (ref {ref}).'
                counted = self._end_batch_first(jid, iid, 'failed')    # Before the window reads failed
                self._record(jid, iid, state='failed', message=text, eta_s=None,
                             error={'text': text, 'log_ref': ref, 'code': 'internal'},
                             **self._fail_fields(jid, iid))
                self._cleanup_item_worker_files(w, jid, iid)
                if not counted:
                    self.batch.finished('failed', self._work_left(exclude=(jid, iid)))
        finally:
            self._release_large_engines(ctx)          # 5.0.2 wave 4: every outcome but success, before the release
            self._release_worker(w, ctx)
            with self._lock:
                self.ctx.pop((jid, iid), None)
                self.threads.pop((jid, iid), None)
                self._charges().pop((jid, iid), None)
                carry_on = getattr(ctx, 'carry_on', False) and not getattr(ctx, 'superseded', False)
            if carry_on:
                self._carry_on_after_pause(jid, iid)
            self.wake()

    def _carry_on_after_pause(self, jid, iid):
        """An image the pause stopped after Resume had already run carries on now that its card is free, as Resume
        would have carried it on; one that cannot is said plainly (_not_carried_on). Never raises."""
        try:
            if self.store.item(jid, iid)['state'] != 'stopped':
                return                            # queued again, changed or cancelled by a person meanwhile
            with self._lock:
                if self.paused is not None:       # paused again meanwhile: the new pause keeps it for its Resume
                    ref = {'job_id': jid, 'item_id': iid}
                    if ref not in self.paused['images']:
                        self.paused['images'].append(ref)
                        atomic_write_json(self._paused_path(), self.paused)
                    return
            self.requeue_item(jid, iid, front=True)
            self.log.info('batch_resumed', 'Resumed: an image that stopped as Resume came carries on',
                          job=jid, item=iid)
        except (NotFound, ApiError) as e:
            self._not_carried_on(jid, iid, e)
        except Exception as e:      # the item thread's last step: logged, never raised over its outcome
            self.log.exception('resume_failed', 'An image could not be queued again after the pause', e, job=jid, item=iid)

    def _record(self, jid, iid, **kw):
        """Final state write of an item thread; a failure here is logged, never raised over the original outcome. A state
        the item cannot go to from where it is, while it is still preparing, running or finishing, would leave it there with
        plain sentence and the log reference; its work files are kept."""
        try:
            return self.store.update_item(jid, iid, **kw)
        except StateError as e:
            ref = self.log.exception('item_state_failed', 'Could not record the outcome of an image', e, job=jid, item=iid,
                                     data={'wanted': kw.get('state')})
            try:
                cur = self.store.item(jid, iid)['state']
            except NotFound:
                return None
            if cur not in ACTIVE:
                return None
            text = f'Something went wrong while this image was stopping. Queue it again. Details are in the log (ref {ref}).'
            try:
                return self.store.update_item(jid, iid, state='failed', message=text, eta_s=None, gpu=None, cards=[],
                                              error={'text': text, 'log_ref': ref, 'code': 'internal'}, stop_requested=False,
                                              event='item_state', level='warn', msg=f'Failed: {text}',
                                              data={'log_ref': ref, 'wanted': kw.get('state'), 'was': cur})
            except Exception as e2:   
                self.log.exception('item_state_failed', 'Could not record the outcome of an image', e2, job=jid, item=iid,
                                   data={'wanted': 'failed'})
                return None
        except Exception as e:   
            self.log.exception('item_state_failed', 'Could not record the outcome of an image', e, job=jid, item=iid,
                               data={'wanted': kw.get('state')})
            return None

    @staticmethod
    def _may_supersede(ctx, state, states):
        """A requeue or a settings change may take over an image whose thread is still unwinding: its stop or cancel is
        recorded (`state` in `states`) and the thread has not begun its own end writes (only waiting for its engine start).
        Called with self._lock held."""
        return ctx.cancel.is_set() and not ctx.ending and not ctx.worker_released and state in states

    def _claim_end(self, ctx):
        """The item thread is about to write how its image ended: False when a requeue took the image over meanwhile."""
        with self._lock:
            if ctx.superseded:
                return False
            ctx.ending = True
            return True

    def _end_cancelled(self, w, ctx):
        jid, iid = ctx.jid, ctx.iid
        if not self._claim_end(ctx):
            self.log.info('item_end_superseded', 'The image was queued again while its engine was starting; the new run '
                          'takes over', job=jid, item=iid)
            if not ctx.worker_released:
                self._cleanup_item_worker_files(w, jid, iid)
            return
        if ctx.stop:
            try:
                cur = self.store.item(jid, iid)
            except NotFound:
                cur = {}
            if cur.get('state') != 'cancelled' and not cur.get('cancel_requested'):   
                return self._end_stopped(w, ctx)
        self.live.drop(jid, iid)
        try:
            already = self.store.item(jid, iid)['state'] == 'cancelled'
        except NotFound:
            already = True


        self._cleanup_work(jid, iid)
        if not already:
            self._record(jid, iid, state='cancelled', message='Cancelled', eta_s=None, event='item_cancelled',
                         msg='Cancelled; unfinished files removed')
        if not ctx.worker_released:
            self._cleanup_item_worker_files(w, jid, iid)

    def _end_interrupted(self, ctx):
        self._record(ctx.jid, ctx.iid, state='interrupted', eta_s=None,
                     message='Paused because the app closed; it continues next time', event='item_interrupted',
                     level='warn', msg='Paused because the app closed; finished passes are kept')

    def _release_large_engines(self, ctx):
        """5.0.2 wave 4 (service item 1, admission safety): when a Large-image image's
        thread ends, whatever the outcome (done, failed, stopped, cancelled, interrupted or superseded), every engine it sent
        a Large-image prompt to (ctx.large_engines, still carrying its mark) is stopped before the engine is released
        (banded_runner.release_engine), the cards of a shared image included (one process holds them all). So no other
        image and no protected-area preview starts in an engine that holds this image's Large-image memory, which no plan of
        another image counts; the next one starts the engine as after any stopped engine. The engine stays busy through the
        stop, and every claim of an engine (_dispatch, _dispatch_split, _claim_worker, _sync_workers, _idle_check,
        _admit's idle engines) skips a busy one, so nothing can take it meanwhile. Called outside self._lock: on the success
        path before the release (the result is saved after it), and in _run_item_safe's finally for every other outcome,
        where it does nothing once the engine has been released (it may be another image's by then). A session that never
        sends a Large-image prompt never stops an engine here. Never raises."""
        if ctx.worker_released:
            return
        for w in list(getattr(ctx, 'large_engines', None) or ()):
            try:
                if banded_runner.sent_by(w, ctx):
                    banded_runner.release_engine(self, w, ctx)
            except Exception as e:     # release_engine never raises; this guard keeps the release that follows
                self.log.exception('banded_engine_release_failed', banded_runner.RELEASE_FAILED_TEXT.format(
                    where=w.where(), error=e), e, job=ctx.jid, item=ctx.iid)

    def _start_eta(self, w, it, k0, ctx):
        """5.0.2 wave 4: an engine stopped after another image's Large-image work (Worker.stopped_after_large) is started
        again for this image, which no plan counts, so its time left while the engine starts counts that start
        (engine_options.start_eta_s); {} otherwise, so every other start writes what 5.0.1 writes."""
        first = (it.get('run') or {}).get('start_s')                                    # v6 Turbo
        if first is None and not (getattr(w, 'stopped_after_large', False) or banded_runner.marked(w)
                                  or getattr(w, 'stopped_for_memory', False)):           # v6: a fresh engine
            return {}
        try:
            left = sum(float(st.get('minutes') or 0.0) for st in it['plan']['stages'][k0:])
            return {'eta_s': engine_options.start_eta_s(left, getattr(ctx, 'factor', 1.0), start_s=first)}
        except Exception:               # a time that cannot be worked out is left as it was
            return {}

    def _release_worker(self, w, ctx):
        with self._lock:
            if ctx.worker_released:
                return
            ctx.worker_released = True
            w.busy = False
            for g in getattr(w, 'gpus', ()):
                if g in self.workers:
                    self.workers[g].busy = False
            w.last_used = time.monotonic()
            self._rebalance_caps()
        self.wake()

    def _stage_of(self, jid, iid):
        try:
            return self.store.item(jid, iid).get('stage_index')
        except NotFound:
            return None

    def _check_cancel(self, ctx):
        if ctx.cancel.is_set():
            raise Cancelled()
        if ctx.shutdown or not self.accepting:
            raise Interrupted()

    def _check_finish_cancel(self, ctx):
        """While the result is saved: a Cancel or the app closing still ends the save, a per-image stop never does (stop_item
        refuses once the card is released; one that raced in anyway is answered by the save completing, never by an image
        left in 'finishing' with no thread: 12 Nov, QA CONTRACT-1)."""
        if ctx.cancel.is_set() and not ctx.stop:
            raise Cancelled()
        if ctx.shutdown or not self.accepting:
            raise Interrupted()

    def _active_update(self, jid, iid, **fields):
        """Field update that only applies while the item is still being worked on (never overwrites 'Cancelled')."""
        return self.store.update_item(jid, iid, if_state=ACTIVE, **fields)

    def _preflight(self, w, refresh=True):
        """Real engine only: refuse to start a worker while paths/models are missing (the item waits, health says why).
        Uses the health snapshot; a stale snapshot with problems is refreshed first when `refresh` (item threads only,
        never an HTTP thread)."""
        if self.mode != 'comfy':
            return
        probs = self.problems(engine_only=True)
        if refresh and probs and time.monotonic() - (self._snapshot() or {}).get('t', 0.0) > 5.0:
            self._refresh_health()
            probs = self.problems(engine_only=True)
        if probs:
            if w.problem != probs[0] or not w.problem_ref:      
                w.problem_ref = self.log.error('engine_not_ready', probs[0], data={
                    'gpu': w.gpu, 'problems': probs, 'details': (self._snapshot() or {}).get('details')})
            w.state, w.problem, w.preflight_failed = 'failed', probs[0], True
            w.next_start_after = time.monotonic() + 30.0
            raise EngineNotReady(probs[0], ref=w.problem_ref)

    def _run_item(self, w, ctx):
        jid, iid = ctx.jid, ctx.iid
        job = self.store.get(jid)
        it = next(x for x in job['items'] if x['id'] == iid)
        stages = it['plan']['stages']
        n = len(stages)
        params, _ = resolve_settings(self._item_request(job, it), halo=ui_facts.halo_listed(self))
        work = self.cfg.work_dir / jid / iid
        k0 = int(it['stage_index'])
        run = it.get('run') or {}
        ctx.factor = float(run.get('factor') or 1.0)
        ctx.card_factor = self.card_factor_of(w)          # 5.0.2: deadlines and stall limits at this card's factor
        
        
        sf = run.get('stage_factors')
        ctx.stage_factors = [float(x) for x in sf] if isinstance(sf, list) and len(sf) == n and len(set(sf)) > 1 else None
        self._check_cancel(ctx)
        if k0 < n and run.get('mode') == 'fast' and not self._fast_info_to_start()['available']:
            raise ItemFailure('Bolt is not available, so this image was not upscaled. Queue it again in Redux.',
                              event='fast_unavailable', data={'fast': self.fast_info()}, keep_work=True)
        if k0 < n and run.get('mode') == TURBO_MODE and not self._turbo_info_to_start()['available']:
            raise ItemFailure(engine_options.TURBO_UNAVAILABLE_FAILURE, event='turbo_unavailable',
                              data={'turbo': self.turbo_info()}, keep_work=True)
        if k0 < n and run.get('mode') == TURBO_MODE and engine_options.turbo_plan_refusal(it['plan']) is not None:
            raise ItemFailure(engine_options.TURBO_SIZE_FAILURE, event='turbo_unavailable',
                              data={'reason': engine_options.turbo_plan_refusal(it['plan'])}, keep_work=True)
        if k0 < n and run.get('mode') == 'fast' and engine_options.fast_plan_refusal(it['plan']) == 'size':
            
            raise ItemFailure(engine_options.FAST_SIZE_FAILURE, event='fast_unavailable', data={'reason': 'size'},
                              keep_work=True)
        if k0 < n:
            src = (banded_runner.stage_source(work, k0) if it['plan'].get('engine') == 'banded'
                   else work / ('input.png' if k0 == 0 else f'stage{k0 - 1}.png'))
            if not src.is_file():
                raise ItemFailure('The work files for this image are missing. Add the image again and start a new upscale.',
                                  event='work_missing', data={'missing': str(src)})
            refused = next((t for t in (self._vram_refusal(it['plan'], protect=bool(params.get('protect_terms')), cards=[c])
                                        for c in self._cards_of(w)) if t), None)     # every card of a shared image must fit
            if refused:                          # 5.0.2: the cards changed since it was queued
                raise ItemFailure(refused, event='vram_refused', data={'cards': self._cards_of(w)}, keep_work=True)
            self._spill_at_start(w, jid, iid, it, bool(params.get('protect_terms')))     # 5.0.2: small cards
            if w.state != 'ready' or not w.alive() or banded_runner.marked(w):
                self._active_update(jid, iid, message='Starting the engine', **self._start_eta(w, it, k0, ctx))
            self._preflight(w)
            if banded_runner.marked(w):
                # 5.0.2 wave 4, the fallback: an engine that still carries a Large-image mark from an earlier
                # image thread (its stop failed) is started again before this image's first prompt, or the image fails
                ctx.restart_previous = banded_runner.restart_previous(self, w, ctx, k0, n)
            try:
                w.ensure_started(self._gpu_lookup() if self.mode == 'comfy' else None,
                                 abort=lambda: ctx.shutdown or not self.accepting)
            except WorkerError as e:
                self._check_cancel(ctx)
                raise EngineNotReady(str(e), ref=(e.detail or {}).get('log_ref') if isinstance(e.detail, dict) else None)
            self._check_cancel(ctx)
            if self._measure_card(w, ctx):          # 5.0.2 (A4): a new small card is timed before its first image's prompt
                run = self._run_at_card_factor(jid, iid, run, ctx)
            timings = dict(it['timings'])
            timings.setdefault('started', now_iso())
            if getattr(ctx, 'restart_previous', None) is not None and it['plan'].get('engine') != 'banded':
                # the fallback's record (a Large-image image's is on its first prompt's entry, banded_runner.run_stage)
                timings['restart_before'] = banded_runner.previous_fields(self, w, ctx.restart_previous, k0)
                ctx.restart_previous = None
            how = (', Bolt' if run.get('mode') == 'fast' else ', Turbo' if run.get('mode') == TURBO_MODE
                   else ', matching earlier results' if run.get('match_earlier')
                   else ', sped up' if run.get('faster') else '')
            self._drop_kept(jid, iid)        
            self._active_update(jid, iid, timings=timings, kept_passes=None, event='item_started',
                                msg=f'Started {it["name"]} ({n} pass{"es" if n > 1 else ""}'
                                    + (f', from pass {k0 + 1})' if k0 else ')') + how,
                                data={'gpu': w.gpu, 'plan_minutes': it['plan']['minutes'], 'stage_index': k0,
                                      'run': {k: v for k, v in run.items() if k != 'minutes'},
                                      **({'card_factor': ctx.card_factor} if ctx.card_factor != 1.0 else {})})
            if it['plan'].get('engine') != 'banded':
                w.warm_classic = True          # v6: this engine now holds a classic image's models
            for k in range(k0, n):
                self._check_cancel(ctx)
                self._run_stage(w, ctx, job, params, k, n)
                if ctx.pause_after_pass and k + 1 < n:      # v6 E5: the batch is paused; this pass is kept
                    raise Paused(k + 1)
        self._release_large_engines(ctx)  # 5.0.2 wave 4: before the release, outside the lock (the result is saved after)
        with self._lock:
            self._check_cancel(ctx)
            self._release_worker(w, ctx)
        self._finish(ctx, job)

    def _run_stage(self, w, ctx, job, params, k, n):
        jid, iid = ctx.jid, ctx.iid
        it = self.store.item(jid, iid)
        if it['plan'].get('engine') == 'banded':
            return banded_runner.run_stage(self, w, ctx, job, params, k, n, it)
        st = it['plan']['stages'][k]
        f, s = _frac(st['factor']), _frac(st['supersample'])
        work = self.cfg.work_dir / jid / iid
        src = work / ('input.png' if k == 0 else f'stage{k - 1}.png')
        ow, oh = st['output_size']
        rw, rh = st['render_size']
        self._stage_disk_check(jid, iid, work, ow * oh * 3 + rw * rh * 3 // 4)
        arr = images.load_rgb(src)
        if [arr.shape[1], arr.shape[0]] != list(st['input_size']):
            raise ItemFailure('An intermediate result has an unexpected size, so this image was stopped.',
                              event='stage_input_size', data={'expected': st['input_size'], 'got': [arr.shape[1], arr.shape[0]]})
        pw, ph = st['padded_size']
        padded = images.pad_reflect(arr, (pw, ph))
        prefix = f'cu_{jid}_{iid}_s{k}'
        name = prefix + '.png'
        self._cleanup_worker_files(w, prefix, name)
        images.save_png_atomic(padded, w.input_dir / name, compress_level=1)
        pk = controls.stage_params(params, k)
        run = it.get('run') or self._run_would(None, it, self._item_mode(job, it))
        live_mode = engine_options.live_mode(self.detailed_info()['on'])
        lean = self._sam_lean_for(w, pw, ph)     # 5.0.2: the SAM step this engine's card holds (None: the planner rule)
        if run.get('mode') == TURBO_MODE:  # v6 Turbo: Bolt's graph transformed (engine/turbo_recipe.py), classic only
            from engine import turbo_recipe
            try:
                graph, info = turbo_recipe.build(name, pw, ph, pk, prefix, f=f, s=s, live_preview=live_mode)
            except turbo_recipe.TurboRefused as e:
                raise ItemFailure(engine_options.TURBO_SIZE_FAILURE, event='turbo_unavailable', data={'reason': e.reason},
                                  keep_work=True)
        elif run.get('mode') == 'fast':      
            try:
                graph, info = fast_recipe.build(name, pw, ph, pk, prefix, f=f, s=s, live_preview=live_mode)
            except fast_recipe.FastTooLarge:
                raise ItemFailure(engine_options.FAST_SIZE_FAILURE, event='fast_unavailable', data={'reason': 'size'},
                                  keep_work=True)
            except fast_recipe.FastUnavailable:
                raise ItemFailure('Bolt is not available, so this image was not upscaled. Queue it again in Redux.',
                                  event='fast_unavailable', keep_work=True)
        else:                              


            stack = bool(run.get('speed_stack', True))
            graph, info = graph_v5t.build_product(name, pw, ph, pk, prefix, f=f, s=s,
                                                  speed_stack=stack, live_preview=live_mode,
                                                  faster=bool(run.get('faster')) and stack
                                                  and k in engine_options.faster_stages(it['plan']),
                                                  creative_first=engine_options.creative_first_on(
                                                      shared=isinstance(w, MultiCardWorker)))
        if lean:                           # 5.0.2: the card's SAM choice (sam_lean_graph; same masks, same node ids)
            graph = sam_lean_graph(graph)
        graph, info = memory_policy.apply_graph(graph, info, w.memory_profile)
        threads, fast, speed_rec = self._speed_port(w, st)
        graph = graph_v5t.apply_speed_port(graph, threads, fast)     # unchanged, byte for byte, while the port is off
        if speed_rec is not None:
            self.log.info('speed_port', f'Pass {k + 1} of {n}: finish threads {threads}, DAT2 masks '
                          f'{speed_rec["dat2_masks"] or "stock"}', job=jid, item=iid, stage=k, data=speed_rec)
        dehalo, anchor, anchor_f = self._classic_halo(it['plan'], st, k, n, w, work, prefix)
        graph = graph_v5t.apply_halo_reduction(graph, dehalo, anchor, anchor_f)   # unchanged, byte for byte, without it
        if dehalo is not None:
            self.log.info('halo_reduction', f'Pass {k + 1} of {n}: Halo Reduction (beta) {dehalo}, f {st["dehalo_f"]:g}'
                          + (', the anchor from the original' if anchor else ''), job=jid, item=iid, stage=k,
                          data={'dehalo': dehalo, 'f': st['dehalo_f'], 'anchor': anchor, 'anchor_factor': anchor_f})
        opts = dict(info['spot_options'])
        if isinstance(w, MultiCardWorker):
            cards = [g for g in self.gpu_list()[0] if g['index'] in w.gpus]
            graph = graph_v5t.add_multigpu(graph, len(w.gpus), balance=gpu_policy.balance_mode(cards) if cards else 'auto')
            opts = dict(opts, window_split=True)
        expected = (int(round(pw * f)), int(round(ph * f)))
        if tuple(info['output']) != expected or tuple(info['render']) != (rw, rh):
            raise ItemFailure('This image was stopped because of an internal size mismatch. Details are in the log.',
                              event='graph_size_mismatch', data={'info': str(info), 'stage': st})
        atomic_write_json(work / f'stage{k}.graph.json', graph)
        timings = dict(it['timings'])
        timings['stages'] = [x for x in timings.get('stages', []) if x.get('index') != k]
        timings['stages'].append({'index': k, 'started': now_iso(), 'planned_minutes': st['minutes'], 'spot_options': opts,
                                  'memory_profile': w.memory_profile.to_dict(),
                                  'fast': info.get('fast'), 'faster': info.get('faster'), 'run_order': info.get('run_order'),
                                  **({'turbo': info['turbo']} if info.get('turbo') else {}),
                                  'live_groups': bool(getattr(w, 'live_groups', False)),
                                  **({'speed_port': speed_rec} if speed_rec is not None else {}),
                                  **({'sam_lean_card': True} if lean and pk['protect_terms'] and not planner.sam_lean(pw, ph)
                                     else {})})
        self.store.update_item(jid, iid, state='running', stage_index=k, stage=k, stages=n, stages_done=k, stage_progress=0.0,
                               progress_estimated=False, message=f'Pass {k + 1} of {n}' + ('' if w.memory_profile.name == 'reference' else
                                   f' · {w.memory_profile.name.title()} memory'), timings=timings,
                               event='stage_start', msg=f'Pass {k + 1} of {n} started',
                               data={'factor': float(f), 'supersample': float(s), 'input': st['input_size'],
                                     'padded': [pw, ph], 'render': [rw, rh], 'output': [ow, oh], 'denoise': pk['denoise'],
                                     'structure': pk['structure'], 'seed': str(pk['seed']), 'nodes': len(graph),
                                     'protect_terms': pk['protect_terms'], 'graph': str(work / f'stage{k}.graph.json'),
                                     'engine_options': opts, 'run_order': info.get('run_order'),
                                     'live_groups': bool(getattr(w, 'live_groups', False))})
        canvas = self._live_begin(ctx, it, k, n, st, info, opts, arr)
        t0 = time.monotonic()
        pid = str(uuid.uuid4())
        tracker = ProgressTracker(graph, pid)

        def on_msg(obj, tracker=tracker, canvas=canvas):
            if obj.get('type') == 'claude.live':
                tracker.touch()
                data = obj.get('data') or {}
                if data.get('kind') == 'group':
                    tracker.on_group(data)     
                if canvas is not None:
                    canvas.on_frame(data, obj.get('jpeg') or b'')
            else:
                tracker.on_message(obj)
        ws = w.ws
        if ws is not None:
            ws.subscribe(pid, on_msg)      
        try:
            try:
                got = w.client.prompt(graph, w.client_id, prompt_id=pid)
            except PromptRejected as e:
                if too_large(e.detail):
                    
                    
                    raise ItemFailure(f'Pass {k + 1} of {n} is larger than the engine can take, so this image was not '
                                      'finished. Choose a smaller upscale for it.', event='prompt_too_large',
                                      data={'detail': e.detail, 'summary': rejection_text(e.detail)}, keep_work=True)
                raise ItemFailure(f'The engine could not accept pass {k + 1} of {n}: it is missing a part it needs (model or '
                                  'plug-in). Details are in the log.', event='prompt_rejected',
                                  data={'detail': e.detail, 'summary': rejection_text(e.detail)})
            except ComfyUnavailable as e:
                raise ItemFailure(f'The engine stopped answering at the start of pass {k + 1} of {n}.',
                                  event='worker_unreachable', data={'detail': e.detail}, kill_worker=True)
            if got != pid:     
                self.log.warn('prompt_id_replaced', 'The engine chose its own prompt id', job=jid, item=iid, stage=k,
                              data={'sent': pid, 'got': got})
                if ws is not None:
                    ws.unsubscribe(pid)
                    ws.subscribe(got, on_msg)
                pid = tracker.prompt_id = got
            ctx.prompt_id = pid
            self.log.info('prompt_queued', f'Pass {k + 1} of {n} sent to the engine', job=jid, item=iid, stage=k,
                          data={'prompt_id': pid, 'gpu': w.gpu})
            deadline = self._deadline_s(ctx, st)
            hist = self._wait_prompt(w, ctx, graph, pid, k, n, it['plan'], deadline, prefix, name, st, tracker)
        finally:
            if ws is not None:
                ws.unsubscribe(pid)
        out_file = self._output_file(w, hist)
        img = images.load_rgb(out_file)
        if (img.shape[1], img.shape[0]) != expected:
            raise ItemFailure(f'The engine result for pass {k + 1} of {n} has the wrong size, so this image was stopped.',
                              event='stage_output_size', data={'expected': expected, 'got': [img.shape[1], img.shape[0]]})
        images.save_png_atomic(images.crop(img, (ow, oh)), work / f'stage{k}.png', compress_level=1)
        self._cleanup_worker_files(w, prefix, name)
        secs = time.monotonic() - t0
        ratio = secs / max(1.0, st['minutes'] * 60)
        ctx.speed = ratio if ctx.speed is None else (ctx.speed + ratio) / 2
        sfs = getattr(ctx, 'stage_factors', None)
        pace = ratio / max(0.01, sfs[k] if sfs else getattr(ctx, 'factor', 1.0))   
        ctx.pace = pace if ctx.pace is None else (ctx.pace + pace) / 2
        it = self.store.item(jid, iid)
        timings = dict(it['timings'])
        for x in timings['stages']:
            if x['index'] == k:
                x.update(finished=now_iso(), seconds=round(secs, 1))
        self.store.set_job_fields(jid, speed_factor=round(ctx.speed, 4), pace=round(ctx.pace, 4))
        self.store.update_item(jid, iid, stage_index=k + 1, stage=k, stages_done=k + 1, stage_progress=0.0, timings=timings,
                               if_state=ACTIVE, event='stage_done',
                               msg=(f'Pass {k + 1} of {n} finished in {secs:.0f} s' if n > 1 else f'Upscaled {it["name"]} in {secs:.0f} s'),
                               data={'seconds': round(secs, 1), 'planned_minutes': st['minutes'], 'prompt_id': pid})

    def _speed_port(self, w, st):
        """(finish threads, DAT2 fast, record or None) for one stage on this worker (engine_options.speed_port_for: proven,
        planned to fit memory with it, and proven for this worker's profile and topology). The record (the stage's timings
        and the sidecar) is written only while the port may run at all, so a build with it off records what the Beta did."""
        shared = isinstance(w, MultiCardWorker)
        procs = 1 if shared else max(1, len(self.settings.get().get('gpus') or [0]))
        threads, fast, why = engine_options.speed_port_for(st, w.memory_profile.name, procs, shared)
        if not engine_options.speed_port_on():
            return threads, fast, None
        return threads, fast, {'finish_threads': threads, 'dat2_masks': self._dat2_masks() if fast else None,
                               'off_because': why}

    def _dat2_masks(self):
        """'gpu' when D1 builds DAT2's masks on the card (the engine's spandrel DAT.py is the audited file), 'cpu' when the
        file differs or cannot be read (a spandrel upgrade turns D1 off safely; the node then runs the stock code), 'fake' on
        the fake engine. Read once per service."""
        if getattr(self, '_dat2_masks_said', None) is None:
            if self.mode != 'comfy':
                said = 'fake'
            else:
                path = Path(self.cfg.site_packages) / 'spandrel' / 'architectures' / 'DAT' / '__arch' / 'DAT.py'
                try:
                    said = 'gpu' if sha256_file(path) in engine_options.DAT2_AUDITED_SHA256 else 'cpu'
                except OSError:
                    said = 'cpu'
                self.log.info('dat2_masks', f'DAT2 masks for the speed port: {said}', data={'path': str(path), 'masks': said})
            self._dat2_masks_said = said
        return self._dat2_masks_said

    def _spot_options(self):
        """ClaudeSpotTiles engine options a new Standard image would get now (service/engine_options.py); an image that has
        started uses its own frozen `run` (see _run_stage)."""
        st = self.settings.get()
        on = engine_options.detailed_state(st.get('detailed_preview', True), self._decoder_ok is not False)['on']
        return engine_options.spot_options(on, speed_stack=not st.get('match_earlier'))

    def detailed_info(self):
        st = self.settings.get()
        return engine_options.detailed_state(st.get('detailed_preview', True), self._decoder_ok is not False)

    def _live_begin(self, ctx, it, k, n, st, info, opts, arr, source=None, full=True):
        """The item's live canvas for stage k (None when the graph has the preview off). Never raises. 5.0.2: a Large-image
        stage passes `source` (its banded proxy of the stage input, at most 2048 px, in place of the whole-image copy of
        `arr`) and full=False (no full-size live picture)."""
        mode = opts.get('live_preview')
        if mode not in ('rough', 'detailed'):
            return None
        try:
            from PIL import Image
            ow, oh = st['output_size']
            pw, ph = st['padded_size']
            iw, ih = st['input_size']
            src = source if source is not None else (Image.fromarray(arr[:ih, :iw]) if arr is not None else None)


            full_scale = None
            if full and mode == 'detailed' and engine_options.live_regions_on():
                full_scale = engine_options.live_tile_scale(getattr(ctx.worker, 'live_max_side', None), st['render_size'],
                                                            st['supersample'])
            c = self.live.begin(ctx.jid, ctx.iid, media_id=it['media_id'], stage=k, stages=n, out_size=(ow, oh),
                                supersample=float(st['supersample']), frame=it['plan']['output_size'],
                                samplers=info.get('samplers'), mode=mode, cards=list(getattr(ctx.worker, 'gpus', [ctx.worker.gpu])),
                                alpha=bool(it.get('alpha')),
                                source=src, full_scale=full_scale,
                                
                                
                                run_order=info.get('run_order'), groups=bool(getattr(ctx.worker, 'live_groups', False)))
            return c
        except Exception as e:   
            self.log.exception('live_begin_failed', 'The live preview could not be set up for this pass', e, job=ctx.jid,
                               item=ctx.iid, stage=k)
            return None

    def live_summary(self):
        """GET /api/live (contract section 2)."""
        def extra(jid, iid):
            try:
                it = self.store.item(jid, iid)
            except NotFound:
                return {}
            t = it.get('timings') or {}
            return {'eta_s': it.get('eta_s'), 'timing_elapsed_since': t.get('started'),
                    'pass_starts': ui_facts.pass_starts(it.get('plan'))}
        out = self.live.summary(extra)
        for it in out['items']:
            since = it.pop('timing_elapsed_since', None)
            if since:
                try:
                    from datetime import datetime
                    it['timing']['elapsed_s'] = round(time.time() - datetime.fromisoformat(since).timestamp(), 1)
                except (TypeError, ValueError):
                    it['timing']['elapsed_s'] = None
            else:
                it['timing']['elapsed_s'] = None
        out['detailed'] = self.detailed_info()
        return out

    def _stage_disk_check(self, jid, iid, work, need):
        try:
            free = shutil.disk_usage(work).free
        except OSError as e:
            raise ItemFailure(f'The app work folder could not be checked ({e.strerror or e}).', event='disk_check_failed')
        if free < need + 1 * GB:
            raise ItemFailure(f'Not enough free disk space for the work files: needs about {(need + GB) / GB:.1f} GB, '
                              f'{free / GB:.1f} GB free. Free some space and start again.', event='disk_full')

    def _output_file(self, w, hist):
        for node in (hist.get('outputs') or {}).values():
            for im in node.get('images') or []:
                if im.get('type') == 'output':
                    p = w.output_dir / (im.get('subfolder') or '') / im['filename']
                    if p.is_file():
                        return p
        raise ItemFailure('The engine finished but its result file is missing.', event='output_missing',
                          data={'outputs': hist.get('outputs')})

    def stall_limit(self, graph, node, st, cf=1.0):
        """Seconds of silence allowed while `node` runs (see SILENT_NODES), times the card factor cf (5.0.2; 1.0 on cards
        over 24 GiB, where the limit is 5.0.1's)."""
        cls = graph.get(node, {}).get('class_type') if node is not None else None
        if cls not in SILENT_NODES:
            return card_factor.stall_s(self.stall_s, cf)
        basis, s_per_mp = SILENT_NODES[cls]
        size = {'output': st['output_size'], 'render': st['render_size'], 'input': st['padded_size']}[basis]
        return card_factor.stall_s(max(self.stall_s, 3.0 * s_per_mp * size[0] * size[1] / 1e6), cf)

    def _wait_prompt(self, w, ctx, graph, pid, k, n, plan, deadline_s, prefix, input_name, st, tracker):
        jid, iid = ctx.jid, ctx.iid
        ws = w.ws
        start = time.monotonic()
        last_poll, last_store, unreachable_since, paused_logged = 0.0, 0.0, None, False
        ws_down_since = None
        gen = ws.generation if ws is not None else 0
        mins = [s_['minutes'] for s_ in plan['stages']]
        total = sum(mins) or 1.0
        shown = 0.0
        samplers = [nid for nid, nd in graph.items() if nd.get('class_type') in SAMPLER_CLASSES]
        sampling_from = None           
        peak_at_start = self._engine_job_memory(w)[1]       # whether this pass took the engine to its memory limit
        while True:
            if ctx.cancel.is_set() or ctx.shutdown or not self.accepting:
                self._interrupt_prompt(w, ctx, pid, 'cancel' if ctx.cancel.is_set() else 'shutdown')
                self._cleanup_worker_files(w, prefix, input_name)
                if ctx.cancel.is_set():
                    raise Cancelled()
                raise Interrupted()
            if not w.alive():
                raise self._crash_failure(w, k, n, plan, pid, peak_at_start)
            now = time.monotonic()
            ws_ok = ws is not None and ws.connected
            every = 0.25 if tracker.finished else (10.0 if ws_ok else 2.0)
            if now - last_poll >= every:
                last_poll = now
                try:
                    h = w.client.history(pid, timeout=10.0)
                    unreachable_since = None
                    if not ws_ok:
                        tracker.touch()        
                except ComfyUnavailable as e:
                    h = None
                    unreachable_since = unreachable_since or now
                    if now - unreachable_since > self.unreachable_s:
                        raise ItemFailure(f'The engine stopped answering during pass {k + 1} of {n}. It is restarted '
                                          'for the next image.', event='worker_unreachable', data={'detail': e.detail},
                                          kill_worker=True)
                except ComfyError as e:
                    h = None
                    self.log.warn('history_error', f'History read failed: {e}', job=jid, item=iid, stage=k,
                                  data={'detail': e.detail})
                if h:
                    status = h.get('status') or {}
                    if status.get('completed') and status.get('status_str') == 'success':
                        self._take_timing(w, pid, fold=timing_folds(graph))    # 5.0.2: a measured card's window time
                        return h
                    if status.get('status_str') == 'error':
                        code, text = self._engine_error(status, k, n, plan.get('factor'), cards=list(getattr(w, 'gpus', ())),
                                                        large=banded_plan.is_banded(plan))
                        raise ItemFailure(text, event='engine_error', code=code,
                                          data={'messages': status.get('messages'), 'prompt_id': pid})
                    
            if ws_ok:
                if ws_down_since is not None or ws.generation != gen:
                    tracker.touch()            
                    gen = ws.generation
                    if paused_logged:
                        self.log.info('stall_watch_resumed', 'Progress feed back: stall watchdog running again', job=jid,
                                      item=iid, stage=k)
                paused_logged, ws_down_since = False, None
                limit = self.stall_limit(graph, tracker.current, st, cf=getattr(ctx, 'card_factor', 1.0))
                if tracker.idle_seconds() > limit:
                    node = tracker.current
                    raise ItemFailure(f'The engine stopped making progress during pass {k + 1} of {n} (nothing for '
                                      f'{limit / 60:.0f} min). It is restarted for the next image.', event='stall',
                                      data={'idle_s': round(tracker.idle_seconds()), 'limit_s': round(limit),
                                            'node': node, 'class': graph.get(node, {}).get('class_type'),
                                            'prompt_id': pid}, kill_worker=True)
            else:
                ws_down_since = ws_down_since or now
                if not paused_logged and now - ws_down_since > 5.0:
                    self.log.warn('stall_watch_paused', 'Progress feed down: stall watchdog paused, deadline still '
                                  'applies; polling every 2 s', job=jid, item=iid, stage=k)
                    paused_logged = True
            if now - start > deadline_s:
                raise ItemFailure(f'Pass {k + 1} of {n} took far longer than expected (over {deadline_s / 60:.0f} min) '
                                  'and was stopped. The engine is restarted for the next image.', event='deadline',
                                  data={'deadline_s': deadline_s, 'prompt_id': pid}, kill_worker=True)
            if now - last_store >= 0.5:
                last_store = now
                elapsed = now - start
                frac = tracker.fraction()
                cls = graph.get(tracker.current, {}).get('class_type') if tracker.current is not None else None
                estimated = not ws_ok or cls in SILENT_NODES
                
                sfs = getattr(ctx, 'stage_factors', None)
                if sfs:            
                    planned_s = max(1.0, mins[k] * 60 * sfs[k] * (ctx.pace if ctx.pace is not None else 1.0))
                else:
                    planned_s = max(1.0, mins[k] * 60 * (ctx.speed if ctx.speed is not None else ctx.factor))
                if estimated:          
                    frac = max(frac, min(0.95, elapsed / planned_s))
                frac = shown = max(shown, frac)
                done_m = sum(mins[:k])
                overall = (done_m + frac * mins[k]) / total
                sp = tracker.node_progress(samplers)
                if sp is not None and sampling_from is None:
                    sampling_from = (now, frac)                     
                left = stage_left_s(elapsed, frac, planned_s, None if sampling_from is None else now - sampling_from[0],
                                    None if sampling_from is None else sampling_from[1], sp)
                if sfs:            
                    pace = ctx.pace if ctx.pace is not None else min(20.0, max(0.001, (elapsed + left)
                                                                              / max(1.0, mins[k] * 60 * sfs[k])))
                    eta = left + sum(m * x for m, x in zip(mins[k + 1:], sfs[k + 1:])) * 60 * pace
                else:
                    if ctx.speed is not None:
                        later = ctx.speed
                    else:          
                        later = min(20.0, max(0.001, (elapsed + left) / max(1.0, mins[k] * 60)))
                    eta = left + sum(mins[k + 1:]) * 60 * later
                self._active_update(jid, iid, stage_progress=round(frac, 4), progress=round(overall * 0.99, 4),
                                    progress_estimated=estimated, eta_s=round(eta),
                                    message=f'Pass {k + 1} of {n} · {frac * 100:.0f}%')
            tracker.changed.wait(0.25)
            tracker.changed.clear()

    @staticmethod
    def _engine_job_memory(w):
        """(limit, peak) in bytes of the engine's own Windows Job (its JobMemoryLimit and PeakJobMemoryUsed), each None when
        it is not known (no Job, the fake engine, a counter that cannot be read). Never raises."""
        proc = getattr(w, 'proc', None)
        try:
            lim = proc.limits() if proc is not None else None
        except Exception:
            lim = None
        lim = lim or {}
        return lim.get('job_memory_limit'), lim.get('peak_job_memory_used')

    def _crash_failure(self, w, k, n, plan, pid, peak_at_start):
        """The failure of an engine that closed during pass k of n, its kind from facts read before the engine is torn
        down, never from words: ram_oom when this pass took the engine's Job to its memory limit
        (ui_facts.crash_at_memory_limit), else engine. The exit code goes to the log, not into the sentence."""
        code = w.exit_code()
        limit, peak = self._engine_job_memory(w)
        data = {'exit_code': code, 'prompt_id': pid, 'log': str(w.log_file()), 'job_memory_limit': limit,
                'peak_job_memory_used': peak, 'peak_at_pass_start': peak_at_start}
        if ui_facts.crash_at_memory_limit(limit, peak_at_start, peak):
            where = f' in pass {k + 1} of {n}' if n > 1 else ''
            engine = 'The Large-image engine' if banded_plan.is_banded(plan) else 'The engine'
            factor = plan.get('factor')
            smaller = factor is None or float(factor) > min(controls.SCALES)
            return ItemFailure(f'{engine} closed when it reached its memory limit ({round(limit / GB, 1):g} GB){where}. '
                               + ('Try a smaller upscale.' if smaller else "This size may be too large for this computer's memory."),
                               event='worker_crashed', code='ram_oom', data=data, kill_worker=True)
        return ItemFailure(f'The engine closed unexpectedly during pass {k + 1} of {n}'
                           + (f' (exit code {code}).' if code is not None else '.')
                           + ' It is restarted for the next image.', event='worker_crashed', data=data, kill_worker=True)

    def _engine_error_text(self, status, k, n, factor=None, cards=None, large=False):
        """Plain sentence for an engine error (see _engine_error)."""
        return Runner._engine_error(self, status, k, n, factor, cards, large)[1]     # unbound: a stub runner may ask

    def _engine_error(self, status, k, n, factor=None, cards=None, large=False):
        """(code, sentence) for an engine error: one classifier gives both, so the window's cell word and recoveries
        is suggested only when there is one (2x is the smallest). cards: the GPU numbers of a worker that holds several (one
        image on two cards); an out-of-memory error then names the card: PyTorch says "GPU <n>"
        counting the worker's own cards, mapped here to the GPU's number. large: a Large-image pass, whose sentence names its
        engine (5.0.2 wave 3)."""
        err = next((m[1] for m in status.get('messages') or [] if isinstance(m, list) and m and m[0] == 'execution_error'), {})
        text = f"{err.get('exception_type', '')} {err.get('exception_message', '')}".lower()
        where = f' in pass {k + 1} of {n}' if n > 1 else ''   
        engine = 'The Large-image engine' if large else 'The engine'     # 5.0.2 wave 3: a Large-image pass names its engine
        smaller = factor is None or float(factor) > min(controls.SCALES)
        if 'out of memory' in text or 'outofmemory' in text:
            m = re.search(r'\bgpu (\d+)\b', text) if cards and len(cards) > 1 else None
            if m is not None and int(m.group(1)) < len(cards):
                return 'gpu_oom', (f'GPU {cards[int(m.group(1))] + 1} ran out of memory{where}. '
                                   + ('Try a smaller upscale, or close other programs that use it.' if smaller else
                                      'Close other programs that use it, then try again.'))
            return 'gpu_oom', (f'The graphics card ran out of memory{where}. '
                               + ('Try a smaller upscale, or close other programs that use it.' if smaller else
                                  'Close other programs that use it, then try again.'))
        if 'memoryerror' in text or 'not enough memory' in text or 'paging file' in text or 'cpuallocator' in text:
            ram = self.settings.get()['ram_cap_gb']
            return 'ram_oom', (f'{engine} ran out of system memory (limit {ram:g} GB){where}. '
                               + ('Try a smaller upscale.' if smaller else 'Close other programs, then try again.'))
        if any(m[0] == 'execution_interrupted' for m in status.get('messages') or [] if isinstance(m, list) and m):
            return 'engine', f'{engine} stopped{where} unexpectedly.'
        return 'engine', f'{engine} stopped with an error{where}. Details are in the log.'

    def _interrupt_prompt(self, w, ctx, pid, reason):
        self.log.info('interrupt_sent', f'Stopping the running pass ({reason})', job=ctx.jid, item=ctx.iid,
                      data={'prompt_id': pid, 'gpu': w.gpu})
        try:
            w.client.interrupt(timeout=5.0)
            w.client.delete_queued([pid], timeout=5.0)
        except ComfyError as e:
            self.log.warn('interrupt_failed', f'Interrupt could not be sent: {e}', job=ctx.jid, item=ctx.iid)
        grace = self.shutdown_grace_s if reason == 'shutdown' else self.cancel_grace_s
        deadline = time.monotonic() + grace
        while time.monotonic() < deadline:
            if not w.alive():
                return
            try:
                if w.client.history(pid, timeout=5.0):
                    return
                q = w.client.queue(timeout=5.0)
                ids = {x[1] for x in q.get('queue_running', []) + q.get('queue_pending', []) if len(x) > 1}
                if pid not in ids:
                    return
            except ComfyError as e:
                self.log.warn('interrupt_check_failed', f'Engine state could not be read: {e}', job=ctx.jid, item=ctx.iid)
                break
            time.sleep(0.25)
        self.log.warn('interrupt_timeout', f'The pass did not stop within {grace:.0f} s; stopping the engine',
                      job=ctx.jid, item=ctx.iid, data={'prompt_id': pid})
        w.stop(f'did not stop after {reason}', kill=True)

    
    def _take_test_crash(self, kind):
        """CU_TEST_CRASH hook (fake engine only): True once per marker file, like the fake engine's faults."""
        if self.test_crash != kind:
            return False
        d = self.cfg.workers_dir / 'fake-faults'
        d.mkdir(parents=True, exist_ok=True)
        try:
            with open(d / f'test-crash-{kind}.fired', 'x', encoding='utf8') as f:
                f.write(now_iso())
            return True
        except FileExistsError:
            return False

    def _output_folder_problem(self, out_dir, need):
        """Plain reason why the output folder cannot take the result right now, else None. Raises OSError when the folder
        cannot be reached at all."""
        out_dir = Path(out_dir)
        if not out_dir.is_dir():
            if not out_dir.parent.is_dir():
                return f'the folder {out_dir} is not reachable'
            out_dir.mkdir(exist_ok=True)
        free = shutil.disk_usage(out_dir).free
        if free < need * 1.05 + 0.1 * GB:
            return (f'there is not enough free space in {out_dir} ({free / GB:.1f} GB free, about {need / GB:.1f} GB '
                    'needed). Free some space')
        return None

    def _finish_slot(self, ctx, jid, iid):
        """Runner implementation."""
        waiting = False
        while not self._finish_slots.acquire(timeout=0.5):
            self._check_finish_cancel(ctx)
            if not waiting:
                waiting = True
                self._active_update(jid, iid, message='Waiting to save (another image is being saved)')
        if waiting:
            self._active_update(jid, iid, message='Saving the result')

    def _finish(self, ctx, job):
        jid, iid = ctx.jid, ctx.iid
        if self._take_test_crash('finish'):
            self.log.warn('test_crash', 'CU_TEST_CRASH=finish: exiting now (test hook)', job=jid, item=iid)
            os._exit(70)
        it = self.store.item(jid, iid)
        plan = it['plan']
        n = len(plan['stages'])
        work = self.cfg.work_dir / jid / iid
        W, H = plan['output_size']
        self.live.set_state(jid, iid, 'finishing')
        self.store.update_item(jid, iid, state='finishing', stage=n - 1, stages=n, stages_done=n, stage_index=n,
                               stage_progress=1.0, progress=0.99, progress_estimated=False,
                               eta_s=int(round(FINISH_S_PER_MP * W * H / 1e6)) + 1, message='Saving the result',
                               event='item_finishing', msg=f'Saving {it["name"]}')
        banded = plan.get('engine') == 'banded'
        last = work / (banded_runner.stage_plane_name(n - 1) if banded else f'stage{n - 1}.png')
        fmt = self._item_effective(job, it)['output_format']
        ext = images.OUTPUT_EXT[fmt]
        out_dir = Path(job['output_dir'])
        stem = images.safe_stem(it['name'])
        factor = plan['factor']
        need = W * H * 4 * (2 if fmt in ('png16', 'tiff16') else 1)
        waited_since, last_reason, logged_long = None, None, False
        out = side = info = out_sha = None
        result_ready = False
        while True:
            self._check_finish_cancel(ctx)
            try:
                found = self._published_check(job, self.store.item(jid, iid), raise_errors=True)
                if found:                 
                    out, side = Path(found[0]), Path(found[1])
                    meta = self._read_sidecar(side) or {}
                    info = {k: v for k, v in (meta.get('output') or {}).items() if k in ('format', 'icc', 'alpha', 'exif',
                                                                                          'bits')}
                    out_sha = (meta.get('output') or {}).get('sha256')
                    result_ready = (banded_runner.views_from_work(self, jid, iid, work, W, H, n) if banded
                                    else self._make_views_from_work(jid, iid, work, W, H))
                    break
                reason = self._output_folder_problem(out_dir, need)
                if reason:
                    raise _WaitOutput(reason)
                if not last.is_file():
                    raise ItemFailure('The finished image is missing from the work folder, so it could not be saved.',
                                      event='final_missing', data={'path': str(last)})
                self._finish_slot(ctx, jid, iid)
                try:
                    publish = banded_runner.encode_publish if banded else None
                    out, side, info, out_sha, result_ready = (
                        publish(self, ctx, job, it, work, last, out_dir, stem, factor, fmt, ext, W, H) if publish else
                        self._encode_publish(ctx, job, it, work, last, out_dir, stem, factor, fmt, ext, W, H))
                finally:
                    self._finish_slots.release()
                break
            except images.SidecarPending as e:
                out, info, out_sha = e.output, e.info, e.out_sha
                side, result_ready = self._wait_sidecar(ctx, e), e.result_ready
                break
            except (ItemFailure, Cancelled, Interrupted):
                raise
            except images.OutputError as e:
                raise ItemFailure(f'The result could not be named in {out_dir}: {e}.', event='output_name', keep_work=True)
            except (OSError, _WaitOutput) as e:
                if isinstance(e, OSError) and path_too_long(e, out_dir):
                    # The folder works and only the name is too long, so waiting can never help; the finished
                    # passes stay in the work folder (keep_work) and the sentence says what to change
                    raise ItemFailure(NAME_TOO_LONG_SAVE.format(folder=out_dir, limit=MAX_PATH_CHARS), event='output_name',
                                      keep_work=True, data={'error': str(e), 'output_dir': str(out_dir)})
                now = time.monotonic()
                waited_since = waited_since or now
                plain = str(e) if isinstance(e, _WaitOutput) else f'the folder {out_dir} cannot be written to ({getattr(e, "strerror", None) or e})'
                if plain != last_reason:
                    last_reason = plain
                    self.log.warn('output_write_waiting', f'Saving waits: {plain}', job=jid, item=iid,
                                  data={'error': str(e), 'waited_s': round(now - waited_since)})
                    self._active_update(jid, iid, message=f'Waiting for the output folder: {plain}. The finished image is '
                                                          'safe and is saved as soon as the folder can be used.')
                if not logged_long and now - waited_since > self.output_wait_s:
                    logged_long = True
                    self.log.error('output_wait_long', f'Still waiting for the output folder after '
                                   f'{(now - waited_since) / 60:.0f} min: {plain}', job=jid, item=iid,
                                   data={'output_dir': str(out_dir)})
                for _ in range(int(min(15.0, max(1.0, self.output_wait_s / 4)) * 4)):
                    self._check_finish_cancel(ctx)
                    time.sleep(0.25)
        self._keep_before_done(jid, iid, plan)
        it = self.store.item(jid, iid)
        timings = dict(it['timings'], finished=now_iso())
        q = f'kind=result&job={jid}&item={iid}'
        mid = it['media_id']
        urls = {k: f'/api/media/{mid}/{k}?{q}' for k in ('thumb', 'proxy', 'region')}
        extra = {'result_urls': urls, 'result_thumb_url': urls['thumb'], 'result_proxy_url': urls['proxy'],
                 'result_region_url': urls['region']} if result_ready else {'result_urls': None}
        try:                                    
            out_bytes = Path(out).stat().st_size
        except OSError as e:
            out_bytes = None
            self.log.warn('output_size_unread', f'The size of {Path(out).name} could not be read: {e}', job=jid, item=iid)
        counted = self._end_batch_first(jid, iid, 'done')        # The notification before the window reads done
        self.store.update_item(jid, iid, state='done', output=str(out), sidecar=str(side) if side else None, progress=1.0,
                               stage_progress=1.0, eta_s=0, message='Done' if side else 'Done (the recipe file could not '
                               'be written)', timings=timings,
                               output_info=dict(info or {}, sha256=out_sha, bytes=out_bytes, size=[W, H]),
                               result_ready=result_ready, publishing=None, stop_requested=False, **extra,
                               gpu=None, cards=[], event='item_done', msg=f'Saved {Path(out).name}',
                               data={'output': str(out), 'sidecar': str(side) if side else None, 'sha256': out_sha,
                                     **(info or {})})
        self._cleanup_work(jid, iid)
        self.live.drop(jid, iid)
        if not counted:
            self.batch.finished('done', self._work_left(exclude=(jid, iid)))

    def _encode_publish(self, ctx, job, it, work, last, out_dir, stem, factor, fmt, ext, W, H):
        """Encode to a dot-named temp file in the output folder, publish it (sidecar first) and write the viewer copies.
        Returns (output, sidecar, info, sha256, result_ready)."""
        jid, iid = ctx.jid, ctx.iid
        rgb = images.load_rgb(last)
        if (rgb.shape[1], rgb.shape[0]) != (W, H):
            raise ItemFailure('The finished image has an unexpected size, so it was not saved.', event='final_size',
                              data={'expected': [W, H], 'got': [rgb.shape[1], rgb.shape[0]]}, keep_work=True)
        alpha = self._final_alpha(work, W, H)
        exif = (work / 'exif.bin').read_bytes() if (work / 'exif.bin').is_file() else None
        tmp = out_dir / f'.{stem}_cu{factor}x.{new_id("", 8)}.partial{ext}'
        try:
            info = images.encode(tmp, rgb, alpha, fmt, exif, software=f'Creative Upscaler {VERSION}')
            out_sha = sha256_file(tmp)
            nbytes = tmp.stat().st_size
            sidecar = self._sidecar(job, it, info, out_sha, (W, H), nbytes)
            self._check_finish_cancel(ctx)            
            
            result_ready = self._write_views(jid, iid, rgb, alpha)

            def on_reserved(path, data):
                self.store.update_item(jid, iid, publishing={'output': str(path), 'bytes': nbytes, 'sha256': out_sha,
                                                             'sidecar_json': data.decode('utf8')}, if_state={'finishing'})

            
            suffix = mode_suffix((it.get('run') or {}).get('mode') or self._item_mode(job, it))
            try:
                out, side = images.reserve_and_publish(
                    tmp, out_dir, stem, factor, ext,
                    lambda p: json.dumps(dict(sidecar, output=dict(sidecar['output'], path=str(p), name=p.name)),
                                         indent=1, ensure_ascii=False).encode('utf8'),
                    on_reserved=on_reserved,
                    log_fn=lambda m: self.log.warn('temp_cleanup_failed', m, job=jid, item=iid), suffix=suffix)
            except images.SidecarPending as e:
                tmp = None
                e.info, e.out_sha, e.result_ready = info, out_sha, result_ready
                raise
            tmp = None
            return out, side, info, out_sha, result_ready
        finally:
            if tmp is not None:
                try:
                    if Path(tmp).exists():
                        Path(tmp).unlink()
                except OSError as e:
                    self.log.warn('temp_cleanup_failed', f'Temporary file {tmp} could not be removed: {e}', job=jid,
                                  item=iid)

    def _wait_sidecar(self, ctx, e):
        """The output is published but its sidecar is not: retry only the sidecar until it is written. A cancel now ends
        the image as done without the recipe file (the picture is already saved and is never deleted)."""
        jid, iid = ctx.jid, ctx.iid
        self.log.warn('sidecar_pending', f'{e.output.name} is saved but its recipe file is not yet: {e.cause}', job=jid,
                      item=iid, data={'output': str(e.output)})
        self._active_update(jid, iid, message='Saved; waiting for the output folder to write the recipe file')
        while True:
            try:
                side = images.write_sidecar(e.output, e.data,
                                            log_fn=lambda m: self.log.warn('temp_cleanup_failed', m, job=jid, item=iid))
                self.log.info('sidecar_written', f'Recipe file written for {e.output.name}', job=jid, item=iid,
                              data={'sidecar': str(side)})
                return side
            except (OSError, images.OutputError) as err:
                if isinstance(err, OSError) and path_too_long(err, e.output.parent):
                    # The picture is saved; its recipe file's name can never be written there, so the image ends
                    # as done without it instead of waiting for ever
                    self.log.warn('sidecar_skipped', f'{e.output.name} is saved, but its recipe file path is too long for '
                                  'Windows, so it was not written', job=jid, item=iid,
                                  data={'output': str(e.output), 'error': str(err)})
                    return None
                self.log.debug('sidecar_retry', f'Recipe file not written yet: {err}', job=jid, item=iid)
            for _ in range(60):
                if ctx.shutdown or not self.accepting:
                    raise Interrupted()
                if ctx.cancel.is_set() and not ctx.stop:
                    self.log.warn('sidecar_skipped', 'Cancelled while only the recipe file was missing; the image is kept',
                                  job=jid, item=iid, data={'output': str(e.output)})
                    return None
                time.sleep(0.25)

    def _final_alpha(self, work, W, H):
        if not (work / 'alpha.png').is_file():
            return None
        from PIL import Image
        return np.asarray(images.load_alpha(work / 'alpha.png').resize((W, H), Image.LANCZOS), dtype=np.uint8)

    def _write_views(self, jid, iid, rgb, alpha):
        try:
            self.media.write_result_views(jid, iid, rgb, alpha)
            return True
        except (OSError, ValueError) as e:
            self.log.warn('result_view_failed', f'The viewer copy of the result could not be made: {e}', job=jid, item=iid)
            return False

    def _make_views_from_work(self, jid, iid, work, W, H):
        """Viewer copies for a result found already saved (restart): from the last stage file while it is still there."""
        if self.media.result_views_ready(jid, iid):
            return True
        last = sorted(work.glob('stage*.png'))
        if not last:
            return False
        try:
            rgb = images.load_rgb(work / f'stage{len(last) - 1}.png')
            if (rgb.shape[1], rgb.shape[0]) != (W, H):
                return False
            return self._write_views(jid, iid, rgb, self._final_alpha(work, W, H))
        except OSError as e:
            self.log.warn('result_view_failed', f'The viewer copy could not be made: {e}', job=jid, item=iid)
            return False

    def ensure_result_views(self, jid, iid):
        """Viewer copies of a done item, rebuilt when missing (an item completed at a restart, or a failed copy). One build
        per item at a time; returns True when the files exist."""
        if self.media.result_views_ready(jid, iid):
            return True
        key = (jid, iid)
        with self._lock:
            ev = self._views_inflight.get(key)
            owner = ev is None
            if owner:
                ev = self._views_inflight[key] = threading.Event()
        if not owner:
            ev.wait(300.0)
            return self.media.result_views_ready(jid, iid)
        try:
            it = self.store.item(jid, iid)
            if it['state'] != 'done':
                return False
            W, H = it['plan']['output_size']
            work = self.cfg.work_dir / jid / iid
            if banded_plan.is_banded(it['plan']):
                ok = self._remake_large_views(jid, iid, it, work, W, H)       # never a whole decode of the saved file
            else:
                ok = self._make_views_from_work(jid, iid, work, W, H)
            if not ok and not banded_plan.is_banded(it['plan']) and it.get('output') and Path(it['output']).is_file():
                from PIL import Image
                with Image.open(it['output']) as im:
                    im.load()
                    alpha = np.asarray(im.getchannel('A'), dtype=np.uint8) if 'A' in im.getbands() else None
                    rgb = np.asarray(im.convert('RGB'), dtype=np.uint8)
                ok = self._write_views(jid, iid, rgb, alpha)
            if ok:
                q = f'kind=result&job={jid}&item={iid}'
                urls = {k: f'/api/media/{it["media_id"]}/{k}?{q}' for k in ('thumb', 'proxy', 'region')}
                self.store.update_item(jid, iid, result_ready=True, result_urls=urls, result_thumb_url=urls['thumb'],
                                       result_proxy_url=urls['proxy'], result_region_url=urls['region'], if_state={'done'},
                                       event='result_views_rebuilt', msg='Viewer copy of the result made again')
                if work.exists():
                    self._cleanup_work(jid, iid)
            return ok
        except (OSError, ValueError, NotFound) as e:
            self.log.warn('result_view_failed', f'The viewer copy of the result could not be made again: {e}', job=jid,
                          item=iid)
            return False
        finally:
            with self._lock:
                self._views_inflight.pop(key, None)
            ev.set()

    def _remake_large_views(self, jid, iid, it, work, W, H):
        """5.0.2 (engine design section 2.10; merge report item 15): the viewer copies of a Large-image result after a restart,
        from its planes only, never from a whole decode of the saved file (up to 1 GP, over Pillow's guard). The result plane
        in its viewer folder when it is there (media.remake_plane_views), else the last stage plane in the work folder
        (banded_runner.views_from_work). Without either, no viewer copy is made and the reason is logged."""
        from service import plane_views
        if plane_views.is_plane_result(self.media.result_dir(jid, iid)) and self.media.remake_plane_views(jid, iid):
            return True
        n = len(it['plan'].get('stages') or [])
        if n and banded_runner.views_from_work(self, jid, iid, work, int(W), int(H), n):
            return plane_views.views_ready(self.media.result_dir(jid, iid))
        self.log.warn('result_view_failed', LARGE_VIEWS_GONE, job=jid, item=iid)
        return False

    def _views_safe(self, jid, iid):
        try:
            self.ensure_result_views(jid, iid)
        except Exception as e:   
            self.log.exception('result_view_failed', 'The viewer copy of a recovered result could not be made', e, job=jid,
                               item=iid)

    def _sidecar(self, job, it, info, out_sha, size, nbytes=None):
        eff = dict(self._item_effective(job, it))
        eff.setdefault('mode', 'standard')
        params, _ = resolve_settings(self._item_request(job, it), halo=ui_facts.halo_listed(self))
        from service.store import run_view
        run = run_view(it, eff, self._run_would)          
        stages = sorted((it.get('timings') or {}).get('stages') or [], key=lambda x: x.get('index', 0))
        used = stages[-1].get('spot_options') if stages else None     
        fast = next((x.get('fast') for x in reversed(stages) if x.get('fast')), None)
        turbo = next((x.get('turbo') for x in reversed(stages) if x.get('turbo')), None)     # v6 Turbo's recipe record
        faster_stages = [x.get('index') for x in stages if x.get('faster')]
        faster = (dict(next(x['faster'] for x in stages if x.get('faster')), stages=faster_stages) if faster_stages
                  else None)
        return {
            'app': SERVICE, 'app_version': VERSION, 'service_contract': API_CONTRACT, 'contract': controls.CONTRACT,
            'job': job['id'], 'item': it['id'], 'created': now_iso(),
            'source': {'path': it['source'], 'name': it['name'], 'sha256': it['sha256'], 'size': it['size'],
                       'format': it['format'], 'bit_depth': it['bit_depth'], 'alpha': it['alpha']},
            'effective': eff, 'plan': it['plan'], 'seed': eff['seed'],
            'stage_seeds': [str(controls.stage_params(params, k)['seed']) for k in range(len(it['plan']['stages']))],
            'timings': it['timings'],
            'node_pack': {'sha256': self.node_pack.get('tree_sha256'), 'files': self.node_pack.get('files')},
            'run': run,
            'engine': {'mode': self.mode, 'graph': ('engine/turbo_recipe.py' if turbo else 'engine/fast_recipe.py' if fast
                                                    else 'engine/graph_v5t.py'),
                       'models': graph_v5t.MODELS, 'speed_stack': bool(run.get('speed_stack')), 'fast': fast,
                       **({'turbo': turbo} if turbo else {}),
                       'faster': faster, 'memory_profiles': [x.get('memory_profile') for x in stages],
                       'spot_options': used if used is not None else self._spot_options(),
                       **({'speed_port': [x.get('speed_port') for x in stages]}
                          if any(x.get('speed_port') for x in stages) else {}),
                       **({'halo_fix': it['plan']['halo_fix']} if it['plan'].get('halo_fix') else {})},
            'input_sha256': it['sha256'], 'output_sha256': out_sha,
            'output': {'path': None, 'name': None, 'sha256': out_sha, 'bytes': nbytes, 'size': list(size), **info},
            'notes': it.get('notes') or [],
        } if it['plan'].get('engine') != 'banded' else self._sidecar_banded(job, it, info, out_sha, size, nbytes, run, params,
                                                                            eff, stages, used, fast, faster)

    def _sidecar_banded(self, job, it, info, out_sha, size, nbytes, run, params, eff, stages, used, fast, faster):
        """A Large-image result's sidecar: the classic sidecar's fields, with the engine named and its versions."""
        return {
            'app': SERVICE, 'app_version': VERSION, 'service_contract': API_CONTRACT, 'contract': controls.CONTRACT,
            'job': job['id'], 'item': it['id'], 'created': now_iso(),
            'source': {'path': it['source'], 'name': it['name'], 'sha256': it['sha256'], 'size': it['size'],
                       'format': it['format'], 'bit_depth': it['bit_depth'], 'alpha': it['alpha']},
            'effective': eff, 'plan': it['plan'], 'seed': eff['seed'],
            'stage_seeds': [str(controls.stage_params(params, k)['seed']) for k in range(len(it['plan']['stages']))],
            'timings': it['timings'],
            'node_pack': {'sha256': self.node_pack.get('tree_sha256'), 'files': self.node_pack.get('files'),
                          'banded_sha256': self.banded_pack.get('tree_sha256')},
            'run': run,
            'engine': {'mode': self.mode, 'models': graph_v5t.MODELS, 'speed_stack': bool(run.get('speed_stack')),
                       'fast': fast, 'faster': faster, 'memory_profiles': [x.get('memory_profile') for x in stages],
                       'spot_options': used if used is not None else self._spot_options(),
                       **banded_runner.sidecar_fields(it['plan']), 'finish_tiers': banded_runner.finish_tiers(stages),
                       **banded_runner.bxf_sidecar(stages, getattr(self, 'g1u', None), it['plan'])},
            'input_sha256': it['sha256'], 'output_sha256': out_sha,
            'output': {'path': None, 'name': None, 'sha256': out_sha, 'bytes': nbytes, 'size': list(size), **info},
            'notes': it.get('notes') or [],
        }

    
    def mask_preview(self, media_id, protect=None, quick=None):
        if not self.accepting:
            raise ApiError(503, 'shutting_down', 'The app is closing. Try again in a moment.')
        try:
            rec = self.media.get(media_id)
        except KeyError:
            raise ApiError(404, 'unknown_image', 'This image is not in the list any more. Add it again.')
        req = {}
        if protect is not None:
            req['protect'] = protect
        if quick:
            req['quick_protect'] = quick
        try:
            params, eff = controls.resolve(req)
        except controls.ControlError as e:
            raise ApiError(400, 'bad_settings', plain_control_error(e), data={'detail': str(e)})
        terms = params['protect_terms']
        release = params.get('release_terms') or []
        key = sha256_bytes(canonical_json({'terms': terms, 'release': release, 'sam': params['protect'], 'gate': 'exact-v1',
                                           'image': rec['sha256']}))[:12]
        path = self.media.mask_file(media_id, key)
        result = {'mask_url': f'/api/media/{media_id}/mask/{key}', 'terms': terms, 'release_terms': release,
                  'categories': eff['protect'], 'quick_protect': eff['quick_protect']}
        if path.is_file():
            return dict(result, cached=True)
        from PIL import Image
        if not terms:
            with Image.open(self.media.path(media_id, 'proxy.jpg')) as im:
                size = im.size
            images.save_atomic(Image.new('L', size, 0), path, 'PNG')
            return dict(result, cached=False)
        flight_key = (media_id, key)
        with self._lock:
            # the check itself does not start while a preview is in flight (_g1u_hold: idle needs no _mask_inflight)
            if getattr(self, '_probe_thread', None) is not None:
                raise ApiError(503, 'processor_check', bxf_probe.say(bxf_probe.PREVIEW_DURING_CHECK, self._probe_minutes_left()))
            ev = self._mask_inflight.get(flight_key)
            owner = ev is None
            if owner:
                ev = self._mask_inflight[flight_key] = threading.Event()
        if not owner:     
            if not ev.wait(150.0):
                raise ApiError(503, 'mask_pending', 'The protected-area preview is still being made. Try again in a moment.')
            if path.is_file():
                return dict(result, cached=True)
            raise ApiError(503, 'mask_failed', 'The protected-area preview could not be made. Try again.')
        try:
            self._mask_preview_run(media_id, key, terms, params, path)
        finally:
            with self._lock:
                self._mask_inflight.pop(flight_key, None)
            ev.set()
        return dict(result, cached=False)

    def _claim_worker_wait(self):
        """A free worker for a mask preview. While it waits (up to CU_MASK_CLAIM_SECONDS) the scheduler holds the next image,
        so the preview gets the first worker that comes free."""
        deadline = time.monotonic() + self.mask_claim_s
        with self._lock:
            self._mask_waiting += 1
        try:
            while True:
                w = self._claim_worker()
                if w is not None or time.monotonic() >= deadline or not self.accepting:
                    return w
                time.sleep(0.25)
        finally:
            with self._lock:
                self._mask_waiting -= 1
            self.wake()

    def _mask_preview_run(self, media_id, key, terms, params, path):
        from PIL import Image
        w = self._claim_worker_wait()
        if w is None:
            kept = self._kept_text()
            if kept is not None:                 # 5.0.2 wave 4: an engine kept after its Large-image image
                raise ApiError(503, 'engine_not_ready', kept)
            raise ApiError(503, 'engine_busy', 'The protected-area preview cannot run while images are being upscaled. Try '
                                               'again when the queue has finished.')
        prefix = f'cu_mask_{media_id}_{key}'
        name = prefix + '.png'
        pid = None
        try:
            try:
                self._preflight(w, refresh=False)
                if banded_runner.marked(w):
                    # 5.0.2 wave 4, the fallback: never in an engine a Large-image prompt was sent to. It is
                    # stopped first; one that cannot be stopped stays kept and its start below refuses the preview
                    banded_runner.release_engine(self, w, SimpleNamespace(jid=None, iid=None, shutdown=False),
                                                 why='previous_job')
                w.ensure_started(self._gpu_lookup() if self.mode == 'comfy' else None, abort=lambda: not self.accepting)
                link_or_copy(self.media.path(media_id, 'source.png'), w.input_dir / name)
                with Image.open(w.input_dir / name) as im:     # 5.0.2: a source above the SAM ceiling takes the lean SAM node
                    size = im.size
                cards = self._cards_of(w)        # and on a card of 24 GB or less wherever the stock step does not fit it
                graph = mask_graph.build(name, terms, params['protect'], prefix, release_terms=params.get('release_terms') or [],
                                         size=size, card_totals=[c.get('mem_total_gb') for c in cards] or None,
                                         profile=getattr(w, 'memory_profile', None) or 'reference')
                pid = str(uuid.uuid4())
                pid = w.client.prompt(graph, w.client_id, prompt_id=pid)
                self.log.info('mask_preview_started', 'Finding protected areas', data={'media': media_id, 'terms': terms,
                                                                                       'prompt_id': pid})
                h = self._wait_simple(w, pid, timeout=self._mask_preview_limit_s(w))     # 5.0.2: at this card's factor
                out = self._output_file(w, h)
                with Image.open(out) as im:
                    m = im.convert('L')
                m = images.mask_proxy(m)   
                images.save_atomic(m, path, 'PNG')
                self.log.info('mask_preview_done', 'Protected-area preview ready', data={'media': media_id, 'key': key})
            except EngineNotReady as e:
                raise ApiError(503, 'engine_not_ready', str(e), ref=e.ref)
            except WorkerError as e:
                ref = (e.detail or {}).get('log_ref') if isinstance(e.detail, dict) else None
                raise ApiError(503, 'engine_not_ready', str(e), ref=ref)
            except ItemFailure as e:
                ref = self.log.error(e.event, e.text, data=dict(e.data, media=media_id, prompt_id=pid))
                if e.kill_worker:
                    w.stop(f'mask preview {e.event}', kill=True)
                elif pid is not None:
                    self._interrupt_quiet(w, pid)
                raise ApiError(502, 'engine_error', e.text, ref=ref)
            except PromptRejected as e:
                ref = self.log.error('mask_prompt_rejected', 'The engine refused the protected-area preview',
                                     data={'summary': rejection_text(e.detail), 'detail': e.detail})
                raise ApiError(502, 'engine_error', 'The engine is missing a part it needs (model or plug-in). Details are in '
                                                    'the log.', ref=ref)
            except ComfyError as e:
                ref = self.log.error('mask_engine_error', f'Protected-area preview: {e}', data={'detail': str(e.detail),
                                                                                                 'prompt_id': pid})
                if pid is not None:
                    self._interrupt_quiet(w, pid)   
                raise ApiError(502, 'engine_error', 'The engine stopped answering during the protected-area preview.',
                               ref=ref)
        finally:
            with self._lock:                  
                w.busy = False
                w.last_used = time.monotonic()
            self._cleanup_worker_files(w, prefix, name)
            self.wake()

    def _kept_text(self):
        """5.0.2 wave 4: the plain sentence of an engine kept after its Large-image image (Worker.banded_kept)
        when no engine is busy, so a preview that found no engine to claim says why; None otherwise."""
        with self._lock:
            engines = list(self.workers.values()) + list(self.multi.values())
            if any(w.busy for w in engines):
                return None
            return next((w.banded_kept for w in engines if getattr(w, 'banded_kept', None) is not None), None)

    MASK_PREVIEW_S = 600.0              # 5.0.1's limit of the protected-area preview, on a card over 24 GiB

    def _mask_preview_limit_s(self, w):
        """5.0.2 (A6): the protected-area preview's time limit at this card's factor, so a small
        card's SAM preview is not stopped by a limit sized for an RTX 5090: MASK_PREVIEW_S x cf, which is 5.0.1's 600 s
        exactly on a card over 24 GiB (cf 1.0)."""
        try:
            cf = self.card_factor_of(w)
        except Exception:               # a factor that cannot be read keeps 5.0.1's limit
            cf = 1.0
        return card_factor.stall_s(self.MASK_PREVIEW_S, cf)

    def _interrupt_quiet(self, w, pid):
        try:
            if w.client is not None:
                w.client.interrupt(timeout=5.0)
                w.client.delete_queued([pid], timeout=5.0)
        except ComfyError as e:
            self.log.warn('interrupt_failed', f'The preview could not be stopped: {e}', data={'prompt_id': pid})

    def _claim_worker(self):
        """A free one-card engine for a mask preview. A card a shared engine holds is never given a second engine: a card
        whose shared engine is idle is preferred last, and that engine is stopped first, as the lanes' dispatch does (12 Nov,
        warm shared engine still held it, two models on one card)."""
        with self._lock:
            self._sync_workers()
            held = {}                              
            for key, mw in self.multi.items():
                if mw.busy or mw.state in ('ready', 'starting', 'stopping') or mw.proc is not None or mw.fake is not None:
                    for g in mw.gpus:
                        held.setdefault(g, []).append(key)
            cands = sorted(self.workers.values(), key=lambda w: (w.gpu in held, w.state != 'ready', w.gpu))
            for w in cands:
                if w.busy or (w.state == 'failed' and time.monotonic() < w.next_start_after):
                    continue
                keys = held.get(w.gpu, [])
                # 5.0.2 wave 4: a kept shared engine is never popped and stopped here (a stop that raises
                # would lose its handle), and no lane engine starts on its cards beside it
                if any(self.multi[k].busy or getattr(self.multi[k], 'banded_kept', None) is not None for k in keys):
                    continue                       
                for key in keys:
                    mw = self.multi.pop(key)
                    mw.stop(f'the protected-area preview needs GPU {w.gpu + 1}')
                w.busy = True
                return w
        return None

    def _wait_simple(self, w, pid, timeout):
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            if not w.alive():
                raise ItemFailure('The engine closed unexpectedly during the protected-area preview.', event='worker_crashed',
                                  kill_worker=True)
            h = w.client.history(pid, timeout=10.0)
            if h:
                status = h.get('status') or {}
                if status.get('completed') and status.get('status_str') == 'success':
                    return h
                if status.get('status_str') == 'error':
                    raise ItemFailure('The engine stopped with an error during the protected-area preview.',
                                      event='engine_error', data={'messages': status.get('messages')})
            time.sleep(0.25)
        raise ItemFailure('The protected-area preview took too long and was stopped.', event='deadline', kill_worker=True)

    
    def _snapshot(self):
        with self._snap_lock:
            return self._snap

    def invalidate_problems(self):
        """Ask the health-probe thread for a fresh snapshot now (after a settings change)."""
        self._snap_wake.set()

    def _refresh_health(self):
        """Path checks (node pack hashes) -> snapshot. One refresh at a time; never on an HTTP thread."""
        started = time.monotonic()
        with self._refresh_lock:
            snap = self._snapshot()
            if snap is not None and snap['t'] >= started:
                return snap               
            details = []
            out_dir = self.settings.get()['output_dir']
            probs = config.problems(self.cfg, output_dir=None, details=details)
            out_problem = config.output_dir_problem(out_dir)
            if self.mode == 'comfy':
                ok = engine_options.decoder_path(self.cfg.vae_approx_dir).is_file()
                if ok != self._decoder_ok:
                    self.log.log('info' if ok else 'warn', 'live_decoder', 'The detailed live preview can be used' if ok else
                                 'The detailed live preview cannot be used: its decoder file cannot be read; the rough preview '
                                 'is used', data={'path': str(engine_options.decoder_path(self.cfg.vae_approx_dir))})
                self._decoder_ok = ok
            else:
                self._decoder_ok = True
            self._fast_files_ok = self._fast_files_check()
            self._turbo_files_ok = self._turbo_files_check()
            new = {'t': time.monotonic(), 'checked_at': now_iso(), 'problems': probs, 'output_dir': out_dir,
                   'output_problem': out_problem, 'details': details}
            old = snap or {}
            if old.get('problems') != probs or old.get('output_problem') != out_problem:
                level = 'warn' if probs or out_problem else 'info'
                self.log.log(level, 'health_changed', ('Problems found: ' + ' '.join(probs + ([out_problem] if out_problem
                                                                                              else [])))
                             if level == 'warn' else 'All checks passed', data={'problems': probs, 'details': details,
                                                                                 'output_problem': out_problem})
            with self._snap_lock:
                self._snap = new
            self._snap_ready.set()
            return new

    def _fast_files_check(self):
        """The installed Fast recipe's model files can be read in the product models folder (real engine), and its LoRA is
        the file the proof rendered: the first one the engine would find (models_dir, then claude_models_dir) has the
        recipe's size and sha256 (hashed once per change of its size or time, in this background probe).
        True when no recipe is installed, while Fast is not offered (its proof has not passed: nothing is read), or with the
        fake engine. A missing or wrong file is logged once per change."""
        if not self._fast_check_due():
            return True
        d = fast_recipe.describe()
        bases = (self.cfg.models_dir, self.cfg.claude_models_dir)      
        missing, wrong = [], []
        for folder, names in d['models'].items():
            for name in names:
                found = next((Path(b) / folder / name for b in bases if (Path(b) / folder / name).is_file()), None)
                if found is None:
                    missing.append(f'{folder}/{name}')
                    continue
                lora = d.get('lora')
                if lora and name == lora['file']:
                    why = self._fast_file_mismatch(found, lora)
                    if why:
                        wrong.append({'path': str(found), 'problem': why})
        ok = not missing and not wrong
        if ok != self._fast_files_ok:
            self.log.log('info' if ok else 'warn', 'fast_files', 'Bolt can be used' if ok else
                         'Bolt cannot be used: a file it needs cannot be read', data={'missing': missing, 'wrong': wrong})
        return ok

    def _fast_file_mismatch(self, path, want):
        """None when `path` has the size and sha256 `want` names, else the developer reason (the hash is kept per size and
        modification time, so an unchanged file is read once per process)."""
        try:
            st = path.stat()
        except OSError as e:
            return f'cannot be read ({e})'
        if st.st_size != int(want['bytes']):
            return f'{st.st_size} bytes, the recipe names {want["bytes"]}'
        key = (str(path), st.st_size, st.st_mtime_ns)
        if key not in self._fast_hashes:
            try:
                self._fast_hashes = {key: sha256_file(path)}
            except OSError as e:
                return f'cannot be read ({e})'
        got = self._fast_hashes[key]
        return None if got == want['sha256'] else f'sha256 {got}, the recipe names {want["sha256"]}'

    def _health_loop(self):
        next_gpu = 0.0
        threading.Thread(target=self.notifier.check, name='notify-check', daemon=True).start()
        while not self._stop.is_set():
            try:
                self._refresh_health()
                now = time.monotonic()
                if self.mode == 'comfy' and now >= next_gpu:
                    _, problem = self._refresh_gpus()
                    busy = any(w.state == 'ready' for w in list(self.workers.values()))
                    next_gpu = now + (HEALTH_INTERVAL_S if busy or problem or not self.gpu_list()[0] else 120.0)
                    self._vram_update()
                self.media.decoded.evict_idle()
                if self._last_sweep is None or now - self._last_sweep > SWEEP_INTERVAL_S:
                    self._last_sweep = now          
                    threading.Thread(target=self._sweep_safe, name='housekeeping', daemon=True).start()
            except Exception as e:   
                self.log.exception('health_probe_error', 'The health check hit an error and carries on', e)
            self._snap_wake.wait(HEALTH_INTERVAL_S)
            self._snap_wake.clear()

    def _vram_update(self):
        """After an nvidia-smi run (health-probe thread): each worker's free graphics memory, read for every card it holds (a
        multi-card worker holds several), and what this app's own engines hold on each card (their torch reservation from
        /system_stats), which the split's free-memory floor counts as free (_split_cards)."""
        by_index = {g['index']: g for g in self.gpu_list()[0]}
        held = {}
        for w in list(self.workers.values()) + list(self.multi.values()):
            cards = list(getattr(w, 'gpus', (w.gpu,)))
            rows = [by_index[c] for c in cards if c in by_index]
            if not rows:
                continue
            w.vram_free_gb = rows[0]['mem_free_gb']
            w.vram_free_by_card = {r['index']: r['mem_free_gb'] for r in rows}
            for r in rows:
                if w.busy and r['mem_free_gb'] < 1.0:
                    self.log.warn('vram_low', f'Graphics card {r["index"] + 1} has only {r["mem_free_gb"]:.1f} GB of its own '
                                  'memory free', data={'gpu': r['index'], 'worker': cards, **r})
            client = w.client
            if w.state != 'ready' or client is None:
                continue
            try:
                devices = client.system_stats(timeout=5.0).get('devices') or []
            except ComfyError:
                continue
            for c, dev in zip(cards, devices):
                held[c] = held.get(c, 0.0) + float(dev.get('torch_vram_total') or 0.0) / GB
        self._held_vram = {c: round(v, 2) for c, v in held.items()}

    def problems(self, engine_only=False):
        """Plain problems from the last snapshot (no file system access here)."""
        snap = self._snapshot()
        if snap is None:
            return []
        probs = list(snap['problems'])
        if not engine_only and snap['output_problem']:
            probs.append(snap['output_problem'])
        return probs

    def output_dir_status(self):
        """(writable, plain problem) of the configured output folder from the snapshot."""
        snap = self._snapshot()
        if snap is None or snap['output_dir'] != self.settings.get()['output_dir']:
            return None, None              
        return snap['output_problem'] is None, snap['output_problem']

    @staticmethod
    def _worker_state(w):
        if w.state == 'ready':
            return 'working' if w.busy else 'idle'
        if w.state == 'stopped' and w.busy:
            return 'starting'
        return w.state

    def health(self):
        if not self._snap_ready.is_set():
            self._snap_ready.wait(2.0)    
        snap = self._snapshot()
        probs = self.problems()
        probs += self.store.load_problems
        if self.store.save_problem:
            probs.append(self.store.save_problem)
        if self.settings.load_problem:
            probs.append(self.settings.load_problem)
        gpus, gpu_problem = self.gpu_list()
        if gpu_problem and gpu_problem not in probs:
            probs.append(gpu_problem)
        by_index = {g['index']: g for g in gpus}
        settings = self.settings.get()
        enabled = settings['gpus']
        with self._lock:
            workers = []
            for g in enabled:
                w = lane = self.workers.get(g)


                shared = next((m for m in self.multi.values() if g in m.gpus and m.state != 'stopped'), None)
                if shared is not None and (lane is None or lane.state == 'stopped'):
                    w = shared
                vram = by_index.get(g, {}).get('mem_free_gb')
                if w is None:
                    workers.append({'gpu': g, 'name': by_index.get(g, {}).get('name', f'Graphics card {g + 1}'), 'state': 'stopped',
                                    'vram_free_gb': vram, 'busy': False, 'port': None, 'pid': None, 'starts': 0,
                                    'start_failures': 0, 'retrying': False, 'retry_limit': None, 'retry_in_s': None,
                                    'problem': None, 'log_ref': None, 'mode': self.mode, 'memory_cap_gb': None,
                                    'job_id': None, 'item_id': None, 'media_id': None, 'cards': [g]})
                    continue
                i = w.info()
                i['state'] = self._worker_state(w)
                on = next(((j, x) for (j, x), c in self.ctx.items() if not c.worker_released
                           and (c.worker is w or w.gpu in getattr(c.worker, 'gpus', ()))), None)
                if on is not None:
                    try:
                        mid = self.store.item(*on)['media_id']
                    except NotFound:
                        mid = None
                    i.update(job_id=on[0], item_id=on[1], media_id=mid)
                else:
                    i.update(job_id=None, item_id=None, media_id=None)
                i['cards'] = [w.gpu]
                if w is shared:                   
                    i.pop('gpus', None)
                    i.update(gpu=g, cards=list(shared.gpus),
                             name=lane.name if lane is not None else by_index.get(g, {}).get('name', f'Graphics card {g + 1}'))
                if on is not None and isinstance(self.ctx[on].worker, MultiCardWorker):
                    i['cards'] = list(self.ctx[on].worker.gpus)
                    i['state'] = 'working'
                i['problem'] = w.problem if w.state == 'failed' else None
                i['log_ref'] = w.problem_ref if w.state == 'failed' else None
                if self.mode == 'comfy':
                    if g in by_index:
                        i['name'] = by_index[g]['name']
                    if vram is not None:
                        i['vram_free_gb'] = vram
                workers.append(i)
                if i['problem'] and i['problem'] not in probs:
                    probs.append(i['problem'])
            active = len(self.ctx)
        engine_problems = self.problems(engine_only=True) + ([gpu_problem] if gpu_problem else [])
        lc = self.lifecycle.info() if self.lifecycle is not None else None
        if lc is not None:
            lc['notify'] = self.notifier.info()
        proven = self._split_proven()
        split = engine_options.split_info(
            bool(settings['split']), list(enabled), self._split_cards(), proven=proven,
            match_earlier=bool(settings.get('match_earlier')), earlier_proven=self._split_earlier_proven(),
            floor_gb=gpu_policy.MIN_SPLIT_FREE_VRAM_GB, topology=None if self._topology is None else
            {'mode': self._topology.mode, 'workers': [list(x) for x in self._topology.workers]})
        fast = self.fast_info()
        faster = self.faster_info()
        turbo = self.turbo_info()
        turbo_on = engine_options.turbo_proven()          # v6 Turbo: its feature flag and factor only while it is on
        return ui_facts.with_health_facts(self, {  # v6 early lane: limits, output, engine.standard/start/arrangement (2.2)
                'ok': not probs and snap is not None, 'service': SERVICE, 'version': VERSION, 'contract': API_CONTRACT,
                'features': {'live': True, 'stop_image': True, 'requeue': True, 'item_settings': True, 'alpha_kept': True,
                             'notify': True, 'hold_sleep': True, 'split': proven, 'match_earlier': True,
                             'fast': fast['available'], 'faster': faster['available'],
                             **({'turbo': turbo['available']} if turbo_on else {}),
                             
                             
                             'sized_proxy': True, 'live_regions': engine_options.live_regions_on(),
                             
                             **engine_options.live_switches()},
                'controls_contract': controls.CONTRACT, 'pid': os.getpid(), 'port': self.port,
                'fake_engine': self.cfg.fake_engine, 'checked_at': snap['checked_at'] if snap else None,
                'checking': snap is None,
                'engine': {'ready': snap is not None and not engine_problems and self.accepting, 'mode': self.mode,
                           'workers': workers, 'active_items': active, 'memory': self.memory_info(),
                           'node_pack_sha256': self.node_pack.get('tree_sha256'),
                           'gpus_chosen': bool(settings['gpus_chosen']), 'ram_cap_gb': settings['ram_cap_gb'],
                           'sleep_held': self._sleep_held,
                           'speed': engine_options.speed_info(bool(settings.get('match_earlier')), split['on'],
                                                              fast_available=fast['available'], faster=faster,
                                                              turbo=turbo if turbo_on else None),
                           'live': dict(self.detailed_info(), **engine_options.live_switches()), 'split': split,
                           'fast': fast, 'faster': faster, 'turbo': turbo,
                           'paused': self.pause_info(),
                           'speed_port': {'on': engine_options.speed_port_on(), 'balanced': engine_options.speed_balanced_on(),
                                          'multi': engine_options.speed_multi_on()}},
                'lifecycle': lc,
                'problems': probs})

    
    def _sweep_safe(self):
        try:
            self.sweep()
        except Exception as e:   
            self.log.exception('sweep_failed', 'Housekeeping hit an error', e)

    def sweep(self):
        """Remove leftovers (see module docstring). Only files this service names are touched; every removal is logged."""
        removed = {'work': 0, 'worker_files': 0, 'partials': 0, 'views': 0, 'job_logs': 0}
        jobs = {jid: self.store.get(jid) for jid in self.store.job_ids()}
        with self._lock:
            busy = set(self.ctx)
            # The images a pause stopped keep their finished passes until Resume, however long the pause lasts
            held = {(r.get('job_id'), r.get('item_id')) for r in ((getattr(self, 'paused', None) or {}).get('images') or [])}
        now = time.time()

        def rm(path, kind):
            try:
                if Path(path).is_dir():
                    shutil.rmtree(path)
                else:
                    Path(path).unlink()
                removed[kind] += 1
            except OSError as e:
                self.log.warn('sweep_remove_failed', f'{path} could not be removed: {e}', data={'path': str(path)})

        try:
            for d in list(self.cfg.work_dir.iterdir()):
                job = jobs.get(d.name)
                if job is None:
                    if d.is_dir() and now - d.stat().st_mtime > 600:    
                        rm(d, 'work')
                    continue
                states = {it['id']: it['state'] for it in job['items']}
                keeps = bool(build_channel.is_dev() and job.get('dev_keep_planes'))
                for sub in list(d.iterdir()):
                    st = states.get(sub.name)
                    if (d.name, sub.name) in busy or (d.name, sub.name) in held:
                        continue
                    if keeps and st is not None and (sub / 'kept').is_dir():
                        continue             # 5.0.2 wave 3, developer keep-planes: kept until the item is cleared
                    if st is None or st in ('done', 'cancelled') or (st in ('failed', 'stopped')
                                                                       and now - sub.stat().st_mtime > FAILED_WORK_KEEP_S):
                        rm(sub, 'work')
                if d.exists() and not any(d.iterdir()):
                    rm(d, 'work')
            masks_busy = bool(self._mask_inflight)
            for wd in self.cfg.workers_dir.glob('gpu*'):
                for sub in ('input', 'output'):
                    for p in (wd / sub).glob('cu_*') if (wd / sub).is_dir() else []:
                        m = WORKER_FILE_RE.match(p.name)
                        if (m and (m.group(1), m.group(2)) in busy) or (p.name.startswith('cu_mask_') and masks_busy):
                            continue
                        if now - p.stat().st_mtime > 300:
                            rm(p, 'worker_files')
            results = self.cfg.media_dir / 'results'
            # A result's viewer copies (a Large-image result's whole plane among them) go with its job, and also once
            # its image has left the list for good (removed and past Undo), as nothing can show them then; the saved
            # result in the output folder is never touched
            listed = self.media.known_ids() if hasattr(self.media, 'known_ids') else None
            for d in list(results.iterdir()) if results.is_dir() else []:
                jid, _, iid = d.name.partition('_')
                job = jobs.get(jid)
                if job is None:
                    rm(d, 'views')
                    continue
                if listed is None or (jid, iid) in busy:
                    continue
                it = next((x for x in job['items'] if x['id'] == iid), None)
                if it is None or it.get('media_id') not in listed:
                    rm(d, 'views')
            for p in self.cfg.jobs_dir.glob('j*.jsonl'):
                job = jobs.get(p.stem)
                if (job is None or job['state'] in TERMINAL) and now - p.stat().st_mtime > JOB_LOG_KEEP_S:
                    rm(p, 'job_logs')
            folders = {str(Path(j['output_dir'])) for j in jobs.values()} | {self.settings.get()['output_dir']}
            for folder in folders:
                try:
                    names = [e for e in os.scandir(folder) if e.is_file()] if Path(folder).is_dir() else []
                except OSError as e:
                    self.log.debug('sweep_skip', f'Output folder {folder} not checked: {e}')
                    continue
                for e in names:
                    if (PARTIAL_RE.match(e.name) or SIDECAR_TMP_RE.match(e.name)) and now - e.stat().st_mtime > 3600:
                        rm(e.path, 'partials')
        except OSError as e:
            self.log.warn('sweep_failed', f'Housekeeping stopped early: {e}')
        if any(removed.values()):
            self.log.info('sweep_done', 'Old temporary files removed', data=removed)
        return removed

    
    def open_path(self, path):
        if not isinstance(path, str) or not path.strip():
            raise ApiError(400, 'bad_request', 'Send the path of an output file or folder.')
        p = Path(path)
        configured = Path(self.settings.get()['output_dir'])
        try:
            real = p.resolve(strict=True)
        except (OSError, RuntimeError):
            if str(p).rstrip('\\/').lower() == str(configured).rstrip('\\/').lower():
                raise ApiError(404, 'not_found', 'The output folder has not been created yet. It is created when the first '
                                                 'image is saved.')
            raise ApiError(404, 'not_found', 'That file or folder no longer exists.')
        files, folders = self.store.output_paths()
        folders.add(str(configured.resolve()).lower())   
        key = str(real).lower()
        if real.is_file():
            if key not in files:
                raise ApiError(403, 'not_allowed', 'Only results written by Artegra Enhancer can be opened from here.')
            how = 'select'
        else:
            if key not in folders:
                raise ApiError(403, 'not_allowed', 'Only output folders that Artegra Enhancer wrote to can be opened here.')
            how = 'folder'
        self.log.info('open_path', f'Opening {real} in Explorer ({how})', data={'path': str(real), 'dryrun': self.open_dryrun})
        if not self.open_dryrun:
            if how == 'select':
                os.startfile('explorer.exe', arguments=f'/select,"{real}"')
            else:
                os.startfile(str(real))
        return {'opened': str(real), 'how': how, 'dryrun': self.open_dryrun}
