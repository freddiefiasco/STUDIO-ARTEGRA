"""Engine options implementation."""
import math
import os
from pathlib import Path

from engine import fast_recipe, graph_v5t, planner
from service.gpu_policy import MIN_SPLIT_FREE_VRAM_GB

DETAILED_DECODER = 'taesdxl_decoder.safetensors'


DETAILED_OVER_BUDGET = False


SPLIT_PROVEN = True


SPLIT_EARLIER_PROVEN = True


SPLIT_SAMPLING_FACTOR = 1.55
SPLIT_SAMPLING_FACTOR_EARLIER = 1.37


LIVE_REGIONS_PROVEN = True


LIVE_REGION_MAX_SIDE = 8192
LIVE_DEFAULT_MAX_SIDE = 2048


CREATIVE_FIRST_PROVEN = True
OUTLINE_GROUPS_PROVEN = True


V5_SPLIT_PROVEN = False


FAST_PROVEN = True
FAST_SPLIT_PROVEN = True
# (engine/fast_recipe.py, 5.0.1's and frozen: one 2x stage at supersample 2) on EACH 2x stage of a 4x plan, only where both
# stages run at supersample 2 (inputs up to about 2.3 MP: the second stage renders 8 x the input's sides, within
# B4-1 is withdrawn; CU_BOLT_4X for the proof runs, developer builds only); off, every answer is the one made before it
# existed. Its first stage is Bolt 2x's own graph for the same input, parameters and seed (tests/test_v6_bolt_4x.py); its
# later stage's time is not measured, so it is said at Redux's factor (ETA_STACK) until B4-2 measures it (fast_eta).
BOLT_4X_PROVEN = False
BOLT_4X_FACTOR = 4
FASTER_PROVEN = False
FASTER_SPLIT_PROVEN = False


FASTER_FACTOR = 0.87
FASTER_STAGES = (0,)
FASTER_SUPERSAMPLES = (2.0,)
ETA_STACK = 0.70
ETA_EARLIER = 0.947
BANDED_FACTOR = 1.0              # 5.0.2: a Large-image plan's minutes are wall minutes (engine/banded_plan.banded_minutes)
# 5.0.2 wave 4 (service item 1): an engine stopped after another image's Large-image work is started again for the next image,
# which no plan counts (the planner cannot see an engine's history), so that image's time left while its engine starts
# counts the start: an upper bound of the measured cold start, 135-183 s (eng:sam-501, its open issue 2)
ENGINE_START_S = 190.0
# v6 Turbo: a Turbo image whose engine holds no classic image's
# models when it starts (a fresh service's first image, an engine started fresh for it, or one stopped after Large-image work)
# first waits for the engine and its models, which no plan counts. Its said minutes (run.minutes, the record's `start_s`)
# count that first-item cost: an upper bound of the measured first-item cost of a classic engine on the test PCs, by
# ENGINE_START_S's rule (the next 10 s above the largest measured): Bolt 2x took 17.38 min end to end as a fresh
# service's first image and 14.0 min in a warm engine (203 s; v6 proof row Q-3), 2800 x 3500's engine start and queue took
# 144 s (RAM-MEASURE B4), cold starts 135-183 s (eng:sam-501). Redux and Bolt say what they said before.
TURBO_FIRST_ITEM_S = 210.0
# measured share of the planner's minutes on the product's classic engine, its passes and its save without the engine start,
# and Turbo's factor is that factor x turbo_recipe.OF_BOLT (turbo_factor). The engine start and the models' first load are the
# first-item cost above. (Kept here, not in engine/turbo_recipe.py, so the engine files Turbo's proof rows measure stay as
# they were registered.)
BOLT_SHARES_MEASURED = {
    'RAM-MEASURE B4: Bolt 2x of 2800 x 3500 at supersample 2, stage 1,144 s and save 6 s, planner 52.0 min': 1150 / 60 / 52.0,
    'v6 proof row Q-3: Bolt 2x in a warm engine, 14.0 min end to end, planner 41.8 min': 14.0 / 41.8,
}


def start_eta_s(minutes_left, factor=1.0, start_s=None):
    """Seconds left of an image whose engine starts again after another image's Large-image work: the engine start
    (ENGINE_START_S, or the image's own first-item cost `start_s`: a Turbo image's run.start_s) and its passes left at its
    run's factor. Only the time said while the engine starts (Runner._start_eta); no plan's minutes and no deadline change."""
    first = ENGINE_START_S if start_s is None else float(start_s)
    return int(round(first + max(0.0, float(minutes_left or 0.0)) * 60.0 * float(factor or 1.0)))


ETA_STACK_SAMPLING = round(632.9 / 1269.4, 3)
ETA_EARLIER_SAMPLING = round(939.6 / 1269.4, 3)


ETA_FAST_SAMPLING = {'H8-e8-s25-c5-p3-k+so16+stk': round(211.4 / 1269.4, 3)}
FAST_SPLIT_SAMPLING_FACTOR = 1.59


# v6 speed port: the threaded CPU finish (F1, ClaudeV4Finish `threads`, v4finish_par.py revision 3)
# and DAT2's shifted-window masks built on the GPU (D1, ClaudeUpscaleModelTiled `fast`, dat_fast.py). Both change no
# pixel by construction; each flag flips only on its own passing proof on the product (recorded with the run id).
# While SPEED_PORT_PROVEN is False every graph is the Beta's byte for byte.
SPEED_PORT_PROVEN = False          # flips on PE1 (identity and times, one card, Reference profile)
SPEED_BALANCED_PROVEN = False      # flips on PE3 (Balanced workers: every card of 24 GiB or less on Auto)
SPEED_MULTI_PROVEN = False         # flips on PWS1 and PWS2 (two workers, 'lanes'; one image shared, 'split')
F1_MAX_OUTPUT_MP = 36.86           # F1's memory was measured on outputs up to S2 at 2x; larger stages run at threads 0 until PE4
F1_MAX_THREADS = 8                 # the highest setting measured (the FIN step has 5 bands)
# Estimator factors measured on research builds (one 64 GB test PC): reported only, never used. The shipped
# factors (ETA_STACK, the Fast recipe's eta_factor) are replaced only from the product's own proof runs (PE1, PT1).
SPEED_PORT_FACTORS_RESEARCH = {'standard': (0.61, 0.62), 'fast': (0.28, 0.29)}
# spandrel 0.4.2's architectures/DAT/__arch/DAT.py, the file D1 was audited against (node_pack dat_fast.DAT_SHA256)
DAT2_AUDITED_SHA256 = frozenset({'9e7b8e8926fb905275a5d8a29fcc185210f85e38ba8e41f82d80f816d98bd121'})


# v6 Turbo (engine/turbo_recipe.py): the third
# mode, beside Redux and Bolt, never in place of either. The P2 recipe at 2x, Default, one card per
# image, on the classic executor. Off until its gate's rows PT1-PT6 pass (engine/proof_gates.py; CU_TURBO for the proof runs,
# developer builds only); off, every answer of the service is the one made before Turbo existed. It has its own plan
# (turbo_plan: engine/turbo_recipe.plan, one 2x stage at supersample 2 within its own 156.8 MP render cap, its peak Bolt's
# model less its measured term, never a lighter supersample), so it
# 2800 x 3500; no card class has a rule of its own (the Balanced profile is PT6's row of the same gate). Its time is its own
# plan's minutes x Bolt's factor x turbo_recipe.OF_BOLT, said as not measured until PT1.
# its rows read PT1 and PT2 PASS, PT3-PT6 FAIL, and no pass is recorded for any of them.
TURBO_PROVEN = True
TURBO_V1 = False                   # Turbo with the one-pass decode: never run
# Turbo with Halo Reduction (beta) (its row PT3-H): the option's clamp on Turbo's classic finish is its
# own switch, never TURBO_PROVEN's. Until it is granted a Turbo image withholds the option and says so (runner.halo_notes);
# CU_HALO_REDUCTION, the option's own proof switch, turns it on for Turbo too in a developer build (PT3-H's arm).
TURBO_HALO_PROVEN = False
V1_BOLT = V1_REDUX = V1_BALANCED = False   # the one-pass VAE decode: off (not ported)


# lane's. Until it applies the setting, the real engine never lists halo_reduction in /api/controls and refuses it by name
# (service/ui_facts.halo_listed; the fake engine lists it only with CU_FAKE_HALO=1, for tests and walks). Listing it early
# would make the window say On for a job that runs without it.
# off by default; its rows are not proven and no pass is recorded. The
# option stays off until a person turns it on (ui_facts.halo_control's default; the window's defaultSettings).
HALO_REDUCTION_PORTED = True       # and its gate or its ruling (engine/proof_gates.py): halo_ported()
HALO_CAVEAT_FROM_FACTOR = 4        # the window's caveat: it may lighten the sides of thin dark lines from 4x


# v6 (v6b:engine-fix): the classic peak model (engine/planner.py stage_peak_gb, 5.0.1's, kept verbatim) is the envelope of
# ten large measured jobs. Small jobs measured above it on RTX 5090 PCs: the service Job of a 2x of 800 x 600 peaked at
# 29.89-30.91 GiB against 25.2 planned, a 32.8 MP stage at 33.14 against 31.2 (the 32 GB PC research of 26-27 Nov 2026).
# So on a computer whose memory cap is under that measured peak (with the model's 3 % margin), a plan the
# planner admits may still stop for memory: it says so (small_pc_note) until SMALL_PC_MEASURED and its rows say otherwise.
# The 32 GB and 48 GB classes stay supported; nothing is refused for it.
SMALL_PC_MEASURED = False          # and its gate (engine/proof_gates.py): small_pc_measured()
SMALL_JOB_PEAK_GB = 34.1           # 1.03 x 33.14 GiB, the largest small-stage Job peak measured on a fresh engine
SMALL_PC_NOTE = ("This computer may run short of memory for this upscale: memory use on 32 GB PCs is not measured yet.")
# A classic image that starts in an engine which has already run a classic image (a warm engine) peaked higher in its first
# pass: 35.73, 36.12, 43.8 and 45.49 GiB of commit, against 31.6 in a fresh engine (four readings, RTX 5090 test PCs with
# 64 GB and no memory hold; final passes were not raised). So such an image is charged at least WARM_STAGE_PEAK_GB (1.03 x
# 45.49) when it starts in a warm engine, and where that does not fit the memory cap the engine is started fresh for it
# (Runner._admit): on 32 GB and 48 GB PCs every classic image gets a fresh engine. The time left counts the start.
WARM_STAGE_PEAK_GB = 46.9
FRESH_ENGINE_REASON = 'a fresh engine leaves this image the memory a warm one would hold'


def warm_charge_fits(running_gb, cap, warm=WARM_STAGE_PEAK_GB):
    """The warm-engine rule's test (Runner._admit): an image charged `warm` fits the memory cap beside the images running
    (`running_gb`, their sum). Where it does not, the image's engine is started fresh for it."""
    return float(running_gb) + float(warm) <= float(cap)


def starts_fresh(plan, cap):
    """True when a classic image of this plan that follows another classic image in its engine is given a fresh engine on
    a computer with this memory cap, even with nothing else running (v6b:engine-fix, engine-check): its plan counts
    less than WARM_STAGE_PEAK_GB and that charge never fits the cap. On 32 GB and 48 GB PCs every such image after the first
    in its engine starts the engine again (ENGINE_START_S), which the batch estimate counts. False for a Large-image plan, a
    refused plan, no cap, and every plan on a computer whose cap holds the warm charge (64 GB and up)."""
    if plan is None or cap is None:
        return False
    from engine import banded_plan
    ok = plan.get('ok', True) if isinstance(plan, dict) else getattr(plan, 'ok', True)
    if not ok or banded_plan.is_banded(plan):
        return False
    need = plan.get('peak_ram_gb') if isinstance(plan, dict) else getattr(plan, 'peak_ram_gb', None)
    if float(need or 0.0) >= WARM_STAGE_PEAK_GB:
        return False
    return not warm_charge_fits(0.0, cap)


def fast_max_mp():
    """Bolt's size figure in MP (/health engine.fast.max_mp): the largest image whose one stage the
    planner renders at a supersample Bolt's proof rendered (fast_plan_refusal's 'size'): planner.RENDER_CAP_MP over (the
    stage factor x the lightest proven supersample) squared, within the output cap, to one decimal. 9.4 today (9.375
    exactly; FAST_REFUSALS['size'] says it as about 9 MP). None without a recipe."""
    d = fast_recipe.describe()
    if not d['installed'] or not d['supersamples'] or not d['max_factor']:
        return None
    f = float(planner.STAGE_FACTORS[int(d['max_factor'])][0])
    s = min(float(x) for x in d['supersamples'])
    return round(min(planner.RENDER_CAP_MP / (f * s) ** 2, planner.STAGE_OUTPUT_CAP_MP / f ** 2), 1)


def turbo_max_mp():
    """Turbo's size figure in MP (/health engine.turbo.max_mp): the largest image its refusals let through, to one decimal:
    the tested padded area (turbo_recipe.PROVEN_MAX_PADDED_PX, 2800 x 3500's 9.8 MP, proof PT4). None while Turbo is off, as
    before it existed."""
    if not turbo_proven():
        return None
    from engine import turbo_recipe
    return round(turbo_recipe.PROVEN_MAX_PADDED_PX / 1e6, 1)


def turbo_proven():
    """Turbo may be offered (TURBO_PROVEN; CU_TURBO for its proof runs, read in a developer build only)."""
    return _proof_switch('CU_TURBO', _gated('TURBO_PROVEN', TURBO_PROVEN))


def turbo_halo_on():
    """Halo Reduction (beta) may run on a Turbo image's finish (TURBO_HALO_PROVEN with its row PT3-H passed; CU_HALO_REDUCTION
    for its proof run, developer builds only). Off, a Turbo image runs without it, with HALO_TURBO_NOTE."""
    return _proof_switch('CU_HALO_REDUCTION', _gated('TURBO_HALO_PROVEN', TURBO_HALO_PROVEN))


def turbo_recipe_ok():
    """Turbo can be built here: the installed Bolt recipe is the one Turbo transforms (turbo_recipe.BOLT_RECIPE, R-own)."""
    from engine import turbo_recipe
    d = fast_recipe.describe()
    return bool(d['installed']) and (d['recipe'], d['version']) == turbo_recipe.BOLT_RECIPE


def turbo_factor():
    """What the planner's minutes are multiplied by for a Turbo image: Bolt's measured factor x turbo_recipe.OF_BOLT (paper
    until PT1), or None without Bolt's recipe."""
    from engine import turbo_recipe
    d = fast_recipe.describe()
    if not d['installed'] or d['factor'] is None:
        return None
    return round(float(d['factor']) * turbo_recipe.OF_BOLT, 3)


TURBO_MESSAGES = {'not_proven': 'Turbo is not available in this build.',
                  'no_recipe': 'Turbo is not in this version.',
                  'files_missing': 'Turbo cannot be used: a file it needs cannot be read.',
                  'checking': 'Checking the files Turbo needs.'}


def _turbo_refusals():
    from engine import turbo_recipe
    r = turbo_recipe.REFUSALS
    # the size sentence names the tested size and the figure the window shows (turbo_max_mp), so the row's "Over 9.8 MP" and
    # the sentence beside it never disagree; with Turbo's own plan an image above its render cap is above the tested size
    return {'not_proven': r['not_proven'],
            'no_recipe': 'Turbo is not available. Choose Redux or Bolt.',
            'files_missing': 'Turbo cannot be used: a file it needs cannot be read. Choose Redux or Bolt.',
            'checking': 'Turbo is not ready yet: its files are still being checked. Try again in a moment.',
            'scale': r['scale'], 'look': r['look'],
            'size': r['size'],
            'proven_size': r['proven_size'],
            'memory': ('Turbo needs more memory for this image than this computer has. Choose Redux, which uses a '
                       'lighter setting to fit.'),
            'memory_all': 'Turbo needs more memory for this image than this computer has.',
            'classic_only': 'Turbo runs on the Classic engine only, so it cannot be used with the Large-image engine.'}


TURBO_REFUSALS = _turbo_refusals()
TURBO_SIZE_FAILURE = 'This image is too large for Turbo, so it was not upscaled. Queue it again in Redux.'
TURBO_UNAVAILABLE_FAILURE = 'Turbo is not available, so this image was not upscaled. Queue it again in Redux.'


def turbo_info(files_ok=True, proven=None):
    """/health engine.turbo. Off (turbo_proven False): unavailable with the reason 'not_proven', as before Turbo existed.
    On: available when the installed Bolt recipe is the one Turbo transforms ('no_recipe' otherwise) and its LoRA has been read
    with the right size and sha256 (files_ok: True, False = 'files_missing', None = 'checking': not yet read since the
    service started, so never offered on an unread file). proven: None = turbo_proven()."""
    from engine import turbo_recipe
    d = turbo_recipe.describe()
    on = turbo_proven() if proven is None else bool(proven)
    if not on:
        reason = 'not_proven'
        return {'available': False, 'reason': reason, 'message': turbo_recipe.REFUSALS[reason], 'recipe': d['recipe'],
                'version': d['version'], 'looks': d['looks'], 'max_factor': d['max_factor'], 'split': False,
                'factor': None}
    if not turbo_recipe_ok():
        reason = 'no_recipe'
    elif files_ok is None:
        reason = 'checking'
    elif not files_ok:
        reason = 'files_missing'
    else:
        reason = None
    ok = reason is None
    return {'available': ok, 'reason': reason, 'message': TURBO_MESSAGES.get(reason), 'recipe': d['recipe'],
            'version': d['version'], 'looks': d['looks'], 'max_factor': d['max_factor'], 'split': False,
            'factor': turbo_factor() if ok else None, 'measured': False}


def _turbo_plan(plan):
    """The plan a Turbo run of this image takes: for a plan the Large-image engine runs in place of the classic executor
    (REPLACE, or the halo route), the classic plan it stands in for (Turbo has no Large-image graph); else the plan."""
    c = (plan.get('banded') if isinstance(plan, dict) else getattr(plan, 'banded', None)) or {}
    if c.get('replace') and getattr(plan, 'classic_plan', None) is not None:
        return plan.classic_plan
    return plan


def turbo_plan(width, height, factor=2, ram_cap_gb=None, halo=False):
    """Turbo's own plan of an image (engine/turbo_recipe.plan): one 2x stage at supersample 2 within Turbo's render cap, its
    peak by Turbo's memory term, never a lighter supersample (a stage over ram_cap_gb keeps it, its peak above the cap, and
    the image is refused for memory with that figure). The speed port's mark while the port may run (speed_port_on); Halo
    Reduction (beta) only where it may run on Turbo (halo and turbo_halo_on())."""
    from engine import turbo_recipe
    return turbo_recipe.plan(int(width), int(height), int(factor), ram_cap_gb=ram_cap_gb,
                             halo_reduction=bool(halo) and turbo_halo_on(), speed_port=speed_port_on())


def _turbo_own(plan, ram_cap_gb=None, halo=False):
    """Turbo's own plan (turbo_plan) of the image a plan of any mode (a Plan or its dict) is made for, at its scale; None
    when it cannot be told. Without a cap and without Halo Reduction (beta) unless asked (with_turbo's minutes ask for the
    option the plan carries, on this computer's cap, so the clamp is counted only where it runs)."""
    plan = _turbo_plan(plan)
    get = (lambda k: plan.get(k)) if isinstance(plan, dict) else (lambda k: getattr(plan, k, None))
    size, factor = get('input_size'), get('factor')
    try:
        return turbo_plan(int(size[0]), int(size[1]), int(factor), ram_cap_gb=ram_cap_gb, halo=halo)
    except (TypeError, ValueError, IndexError):
        return None


def turbo_plan_refusal(plan):
    """Why Turbo cannot make this plan (the run-time check of a stored plan), or None: 'scale' (not one 2x stage: Turbo
    upscales 2x only), 'size' (a Large-image plan, which has no Turbo graph, or a stage at a supersample below 2: with Turbo's
    own plan, an image above its render cap), 'proven_size' (a padded input above the tested area,
    turbo_recipe.PROVEN_MAX_PADDED_PX). None without a plan and for a plan the planner refused (its own reason stands)."""
    from engine import turbo_recipe
    if plan is None:
        return None
    plan = _turbo_plan(plan)
    factor = plan.get('factor') if isinstance(plan, dict) else getattr(plan, 'factor', None)
    if factor is None or float(factor) != float(turbo_recipe.MAX_FACTOR):
        return 'scale'
    ok = plan.get('ok', True) if isinstance(plan, dict) else getattr(plan, 'ok', True)
    if not ok:
        return None
    if is_banded_plan(plan):
        return 'size'
    return turbo_recipe.refusal(turbo_recipe.LOOKS[0], factor, plan)


def turbo_plan_reason(plan, ram_cap_gb=None):
    """Why Turbo cannot make the image `plan` is made for (a plan of any mode, a Plan or its dict, at its scale) on a computer
    with this memory cap, in what the person reads, judged on Turbo's own plan (turbo_plan), never on Redux's or Bolt's:
    None when Turbo's plan runs it; 'scale' (not 2x); 'proven_size' (above the tested size, on every computer); 'memory' when
    Turbo's plan needs more than the cap and Redux's plan of the image fits it (Redux runs it here), 'memory_all' when nothing
    fits this computer at this scale. ram_cap_gb None: memory is not judged. When the planner refuses Turbo's plan (an image
    too small, or a 2x result over its output or side limits), its own reason stands (None), except for an image above the
    tested size, which Redux may still make on the Large-image engine: 'proven_size', so the person reads Turbo's limit."""
    if plan is None:
        return None
    base = _turbo_plan(plan)
    get = (lambda k, d=None: base.get(k, d)) if isinstance(base, dict) else (lambda k, d=None: getattr(base, k, d))
    factor = get('factor')
    if factor is None or float(factor) != 2.0:
        return 'scale'
    from engine import turbo_recipe
    # Turbo's own plan as the job makes it (Runner._planned: turbo_plan at this computer's cap), so the speed port's term counts
    # only where it fits, as it runs (turbo:qa-fix: judged without the cap, every stage counted the port and images the
    # job's plan fits were refused for memory once the port was on)
    own = _turbo_own(base, ram_cap_gb)
    if own is None:
        return None
    if not own.ok:
        w, h = own.input_size
        return 'proven_size' if int(w) * int(h) > turbo_recipe.PROVEN_MAX_PADDED_PX else None
    if turbo_recipe.refusal(turbo_recipe.LOOKS[0], 2, own) is not None:
        return 'proven_size'
    if ram_cap_gb is None or float(own.peak_ram_gb) <= float(ram_cap_gb):
        return None
    w, h = own.input_size
    redux = planner.plan(int(w), int(h), 2, ram_cap_gb=float(ram_cap_gb))
    return 'memory' if redux.ok and float(redux.peak_ram_gb) <= float(ram_cap_gb) else 'memory_all'


TURBO_MEMORY = ('Turbo needs about {gb:.0f} GB of memory for this image, more than this computer can give it. Choose Redux, '
                'which uses a lighter setting to fit.')
TURBO_MEMORY_ALL = 'Turbo needs about {gb:.0f} GB of memory for this image, more than this computer can give it.'


def turbo_need_gb(plan, ram_cap_gb=None):
    """The memory Turbo's own plan of this image needs (turbo_plan: its one stage at supersample 2, Turbo's memory term), made
    at this computer's cap as the job makes it: the figure its memory refusals say; None when it cannot be told."""
    if plan is None:
        return None
    own = _turbo_own(plan, ram_cap_gb)
    return float(own.peak_ram_gb) if own is not None and own.ok and turbo_plan_refusal(own) is None else None


def turbo_said(reason, plan=None, ram_cap_gb=None):
    """(the API's reason, the sentence) for a Turbo plan reason: the proven-size limit is a size limit to the window (its
    figure is turbo_max_mp), said in its own sentence; a memory reason names the memory Turbo's plan needs (turbo_need_gb),
    so a memory refusal is never the size sentence."""
    if reason == 'proven_size':
        return 'size', TURBO_REFUSALS['proven_size']
    if reason in ('memory', 'memory_all'):
        gb = turbo_need_gb(plan, ram_cap_gb)
        if gb is not None:
            return reason, (TURBO_MEMORY if reason == 'memory' else TURBO_MEMORY_ALL).format(gb=gb)
    return reason, TURBO_REFUSALS.get(reason, TURBO_REFUSALS['no_recipe'])


def turbo_refusal(effective, info=None, plan=None, ram_cap_gb=None):
    """(reason, message) when a request whose effective settings are `effective` asks for Turbo and Turbo cannot make it,
    else None. info: turbo_info() as the service has it now (None: read now); plan: the image's plan at this scale, once it is
    known, judged on Turbo's own plan on a computer with ram_cap_gb (turbo_plan_reason). The order: availability, the scale,
    the Look (Default only: Light, Strong and up and Custom are refused), the image's plan; one sentence is returned."""
    if (effective or {}).get('mode') != 'turbo':
        return None
    info = turbo_info() if info is None else info
    if not info.get('available'):
        reason = info.get('reason') or 'not_proven'
        return reason, TURBO_REFUSALS.get(reason, TURBO_REFUSALS['not_proven'])
    if int(effective.get('scale') or 2) > int(info.get('max_factor') or 2):
        return 'scale', TURBO_REFUSALS['scale']
    looks = info.get('looks') or []
    if looks and 'preset' in effective and effective.get('preset') not in looks:
        return 'look', TURBO_REFUSALS['look']
    if plan is not None:
        reason = turbo_plan_reason(plan, ram_cap_gb)
        if reason is not None:
            return turbo_said(reason, plan, ram_cap_gb)
    return None


def bes_every_plan_on():
    """v6's REPLACE arrangement (engine/executor.py): the Large-image engine runs every plan it can run here, the classic
    executor the rest. engine/executor.EVERY_PLAN_PROVEN, which flips only on v6's registered blind comparison; in a
    developer build only, CU_BES_EVERY_PLAN=1 or 0 for the proof runs (a release build never reads it, as G0g)."""
    from engine import executor
    return _proof_switch('CU_BES_EVERY_PLAN', executor.every_plan_proven())


def speed_port_on():
    """The speed port may run at all (SPEED_PORT_PROVEN; CU_SPEED_PORT for the proof runs, developer builds only)."""
    return _proof_switch('CU_SPEED_PORT', _gated('SPEED_PORT_PROVEN', SPEED_PORT_PROVEN))


def speed_balanced_on():
    """The speed port may run on a Balanced worker (SPEED_BALANCED_PROVEN; CU_SPEED_BALANCED, developer builds only)."""
    return _proof_switch('CU_SPEED_BALANCED', _gated('SPEED_BALANCED_PROVEN', SPEED_BALANCED_PROVEN))


def speed_multi_on():
    """The speed port may run beside another engine process of ours or on a shared engine (SPEED_MULTI_PROVEN;
    CU_SPEED_MULTI, developer builds only)."""
    return _proof_switch('CU_SPEED_MULTI', _gated('SPEED_MULTI_PROVEN', SPEED_MULTI_PROVEN))


def finish_threads(logical_cpus, engine_processes=1):
    """F1's worker threads for one engine process: max(2, min(8, logical CPUs // (2 x engine processes))). Half the CPUs,
    because each engine also has torch's and BLAS's own pools and, with two cards, the other card's sampler beside it."""
    try:
        cpus = max(1, int(logical_cpus or 1))
    except (TypeError, ValueError):
        cpus = 1
    procs = max(1, int(engine_processes or 1))
    return max(2, min(F1_MAX_THREADS, cpus // (2 * procs)))


def speed_port_for(stage, profile_name='reference', engine_processes=1, shared=False, logical_cpus=None):
    """(finish threads, DAT2 fast, why) for one stage of a plan on this worker. (0, False, why) unless the port is proven
    (speed_port_on), the planner gave the stage `speed` True (it fits the memory cap with the port's term), and the worker
    is one whose case is proven: Reference, or Balanced with SPEED_BALANCED_PROVEN; one engine process on one card, or
    SPEED_MULTI_PROVEN. Threads are 0 on a stage whose output is above F1's measured range (D1 has no size limit)."""
    if not speed_port_on():
        return 0, False, 'not_proven'
    if _stage_field(stage, 'dehalo_f') is not None or _stage_field(stage, 'halo_fix') is not None:
        return 0, False, 'halo'     # F1 (v4finish_par.py) has no Halo Reduction path: a stage with it runs 5.0.1's finish
    if _stage_field(stage, 'speed') is not True:
        return 0, False, 'memory' if _stage_field(stage, 'speed') is False else 'not_planned'
    if profile_name != 'reference' and not speed_balanced_on():
        return 0, False, 'balanced_not_proven'
    if (shared or int(engine_processes or 1) > 1) and not speed_multi_on():
        return 0, False, 'multi_not_proven'
    out = _stage_field(stage, 'output_size') or (0, 0)
    out_mp = float(out[0]) * float(out[1]) / 1e6
    threads = finish_threads(os.cpu_count() if logical_cpus is None else logical_cpus, 1 if shared else engine_processes)
    if out_mp > F1_MAX_OUTPUT_MP:
        threads = 0
    return threads, True, None


def decoder_path(vae_approx_dir):
    return Path(vae_approx_dir) / DETAILED_DECODER


def detailed_state(setting_on, decoder_ok):
    """{'available', 'on', 'reason'} for /api/live and /health (contract section 2)."""
    if not decoder_ok:
        return {'available': False, 'on': False, 'reason': 'decoder_missing'}
    if DETAILED_OVER_BUDGET:
        return {'available': True, 'on': False, 'reason': 'over_budget'}
    if not setting_on:
        return {'available': True, 'on': False, 'reason': 'turned_off'}
    return {'available': True, 'on': True, 'reason': None}


def live_mode(detailed_on):
    """The ClaudeSpotTiles live_preview of a product stage. CU_LIVE_PREVIEW=off (proof runs only: tools/e2e_real.py's
    reference render with no live feed at all, the yardstick of the feed's cost) gives 'off'; the product never sets it."""
    if os.environ.get('CU_LIVE_PREVIEW', '').strip().lower() == 'off':
        return 'off'
    return 'detailed' if detailed_on else 'rough'


def _switch(env_name, constant):
    env = os.environ.get(env_name, '').strip()
    if env in ('0', '1'):
        return env == '1'
    return bool(constant)


# v6's proof switches for pixel paths not yet proven on v6 (the speed port, Turbo): their environment variables are read in
# a developer build only (service/build_channel.is_dev, as G0g and bes_every_plan_on), so a release build runs exactly its
# shipped constants whatever its environment says. The proof runs use a developer build (tools/make_dev_build.py).
PROOF_SWITCHES = ('CU_SPEED_PORT', 'CU_SPEED_BALANCED', 'CU_SPEED_MULTI', 'CU_TURBO', 'CU_BES_EVERY_PLAN', 'CU_HALO_REDUCTION',
                  'CU_FULLER_PLAN', 'CU_BOLT_4X')


def _proof_switch(env_name, constant):
    from service import build_channel
    if build_channel.is_dev():
        return _switch(env_name, constant)
    return bool(constant)


def _gated(name, constant):
    """A proof constant counts only with every row of its gate passed, or with a ruling for that switch
    (engine/proof_gates.py: PASSED, OWNER_RULINGS), so setting it alone moves nothing, and neither does a ruling alone."""
    from engine import proof_gates
    return bool(constant) and (proof_gates.granted(name) or proof_gates.ruled(name))


def fuller_plan_on():
    """With REPLACE, the Large-image engine's own plan where it is fuller than 5.0.1's (engine/executor.FULLER_PLAN_PROVEN with
    its gate; CU_FULLER_PLAN for its proof rows, developer builds only)."""
    from engine import executor
    return _proof_switch('CU_FULLER_PLAN', executor.fuller_plan_on())


def halo_ported():
    """Halo Reduction (beta) may be listed and run (HALO_REDUCTION_PORTED with its gate's rows passed; CU_HALO_REDUCTION for
    its GPU proof rows, developer builds only)."""
    return _proof_switch('CU_HALO_REDUCTION', _gated('HALO_REDUCTION_PORTED', HALO_REDUCTION_PORTED))


def small_pc_measured():
    """The classic engine's memory figures are measured on 32 GB and 48 GB PCs (SMALL_PC_MEASURED with its gate's rows
    passed): until then a plan on a computer whose cap is under SMALL_JOB_PEAK_GB says so (small_pc_note)."""
    return _gated('SMALL_PC_MEASURED', SMALL_PC_MEASURED)


def small_pc_note(ok, ram_cap_gb):
    """SMALL_PC_NOTE for a plan the service accepts (`ok`) on a computer whose memory cap is under SMALL_JOB_PEAK_GB, while
    small_pc_measured() is False; else None. The plan itself is 5.0.1's: only the words change."""
    try:
        cap = float(ram_cap_gb)
    except (TypeError, ValueError):
        return None
    if not ok or small_pc_measured() or not cap < SMALL_JOB_PEAK_GB:
        return None
    return SMALL_PC_NOTE


def live_regions_on():
    """preview design: workers are started to send full-size detailed tiles, and /api/live offers 1:1 regions of the live picture."""
    return _switch('CU_LIVE_REGIONS', LIVE_REGIONS_PROVEN)


def v5_split_on():
    """The v5 live switches also reach an image shared by several cards (V5_SPLIT_PROVEN, CU_V5_SPLIT)."""
    return _switch('CU_V5_SPLIT', V5_SPLIT_PROVEN)


def creative_first_on(shared=False):
    """v5: a new stage samples the detail (creative) pass first (CREATIVE_FIRST_PROVEN, CU_CREATIVE_FIRST). shared: the stage
    runs on several cards (a MultiCardWorker), which also needs V5_SPLIT_PROVEN (CU_V5_SPLIT)."""
    return _switch('CU_CREATIVE_FIRST', CREATIVE_FIRST_PROVEN) and (not shared or v5_split_on())


def outline_groups_on(shared=False):
    """v5: engines are started to send one outline frame per window group (OUTLINE_GROUPS_PROVEN, CU_OUTLINE_GROUPS); read
    when an engine starts (the node pack reads CLAUDE_LIVE_GROUPS when ClaudeSpotTiles runs). shared: an engine on several
    cards, which also needs V5_SPLIT_PROVEN (CU_V5_SPLIT)."""
    return _switch('CU_OUTLINE_GROUPS', OUTLINE_GROUPS_PROVEN) and (not shared or v5_split_on())


def fast_proven():
    """Fast mode may be offered (FAST_PROVEN, CU_FAST)."""
    return _switch('CU_FAST', FAST_PROVEN)


def bolt_4x_on():
    """Bolt may run at 4x (BOLT_4X_PROVEN with its gate's rows B4-2 and B4-32 passed; CU_BOLT_4X for its proof runs,
    developer builds only)."""
    return _proof_switch('CU_BOLT_4X', _gated('BOLT_4X_PROVEN', BOLT_4X_PROVEN))


def bolt_max_factor(d=None):
    """Bolt's largest scale: the installed recipe's max_factor, or BOLT_4X_FACTOR for that recipe's 2x stage run on each
    stage of a 4x plan while bolt_4x_on(). d: fast_recipe.describe() (read now when None)."""
    d = fast_recipe.describe() if d is None else d
    mf = d['max_factor']
    if d['installed'] and mf == 2 and bolt_4x_on():
        return BOLT_4X_FACTOR
    return mf


BOLT_4X_REFUSALS = {'scale': 'Bolt upscales 2× and 4× only. Choose Redux for 6× and 8×.',
                    'size': ('Bolt works on images up to about 9 MP at 2× and about 2 MP at 4×. Choose Redux for '
                             'larger images.')}


def fast_refusal_text(reason):
    """The sentence for a Bolt refusal: FAST_REFUSALS', or for 'scale' and 'size' BOLT_4X_REFUSALS' while Bolt runs at 4x."""
    if reason in BOLT_4X_REFUSALS and bolt_max_factor() == BOLT_4X_FACTOR:
        return BOLT_4X_REFUSALS[reason]
    return FAST_REFUSALS.get(reason, FAST_REFUSAL)


def fast_max_mp_4x():
    """Bolt 4x's size figure in MP: the largest input whose second stage renders at supersample 2 within the render and
    output caps (2.3 today: 150 / 8^2 = 2.34375, to one decimal, rounded down); None while Bolt does not run at 4x."""
    if bolt_max_factor() != BOLT_4X_FACTOR:
        return None
    return math.floor(10 * min(planner.RENDER_CAP_MP / 8.0 ** 2, planner.STAGE_OUTPUT_CAP_MP / 4.0 ** 2)) / 10


def fast_eta(plan=None, cards=1, io_share=0.0):
    """Bolt's factor on a plan's minutes: eta_factor(mode='fast') for a one-stage plan (every Bolt plan before Bolt 4x, so
    the same figure as before); for Bolt 4x the first stage at that measured factor and the later stage at Redux's with
    the stack (ETA_STACK: no Bolt factor is measured for a later stage), weighted by the stages' minutes."""
    f = eta_factor(mode='fast', cards=cards, io_share=io_share)
    st = (_plan_stages(plan) or []) if plan is not None else []
    if f is None or len(st) < 2:
        return f
    mins = [float(_stage_field(x, 'minutes', 0) or 0) for x in st]
    if sum(mins) <= 0:
        return f
    later = eta_factor(True, cards, io_share=io_share)
    return round((f * mins[0] + later * sum(mins[1:])) / sum(mins), 3)


def fast_stage_factors(plan=None, cards=1, io_share=0.0):
    """Bolt 4x's factor per stage ([the measured Bolt factor, Redux's]) for the time left while it runs; None for a
    one-stage plan."""
    st = (_plan_stages(plan) or []) if plan is not None else []
    f = eta_factor(mode='fast', cards=cards, io_share=io_share)
    if f is None or len(st) < 2:
        return None
    return [f] + [eta_factor(True, cards, io_share=io_share)] * (len(st) - 1)


def fast_split_on():
    """A Fast image may be shared by several cards (FAST_SPLIT_PROVEN, CU_FAST_SPLIT; or the recipe's own split_ok)."""
    return _switch('CU_FAST_SPLIT', FAST_SPLIT_PROVEN) or bool(fast_recipe.describe()['split'])


def faster_proven():
    """"Speed up upscaling" (Faster) may be offered (FASTER_PROVEN, CU_FASTER)."""
    return _switch('CU_FASTER', FASTER_PROVEN)


def faster_split_on():
    """An image shared by several cards may run Faster (FASTER_SPLIT_PROVEN, CU_FASTER_SPLIT)."""
    return _switch('CU_FASTER_SPLIT', FASTER_SPLIT_PROVEN)


def live_switches():
    """The v5 live-preview switches as this process has them (/health.engine.live, /health.features): an image on one card,
    and an image shared by several cards (`_shared`)."""
    return {'creative_first': creative_first_on(), 'outline_groups': outline_groups_on(),
            'creative_first_shared': creative_first_on(shared=True), 'outline_groups_shared': outline_groups_on(shared=True)}


def live_tile_scale(max_side, render_size, supersample):
    """The worker's detailed tiles in pixels per pixel of the stage's output, for an emitter started with `max_side`
    (node_pack/claude_creative/live.py scales a tile by min(1, max_side / the render canvas's long side); the render canvas
    is `supersample` times the output). None when the tiles are at the emitter's default size (nothing to keep)."""
    if not max_side or int(max_side) <= LIVE_DEFAULT_MAX_SIDE:
        return None
    return min(1.0, int(max_side) / float(max(render_size))) * float(supersample)


def spot_options(detailed_on, speed_stack=True):
    """ClaudeSpotTiles inputs for one Standard stage of the product graph (= graph_v5t.product_options)."""
    return graph_v5t.product_options(bool(speed_stack), live_mode(detailed_on))


def plan_io_share(plan):
    """The share of a plan's minutes that is input and output work beyond a full-supersample 2x stage's
    (engine/planner.py stage_io_minutes: the x4 model and the hints on a larger input, the finish and the save on a larger
    output), which runs on one card however many share the image. Counted only where the stored minutes hold it (no more
    than the minutes above 5.0.1's stage_minutes), so it is 0.0 for a plan stored by 5.0.1, for a plan of full-supersample
    2x stages, and without a plan."""
    stages = _plan_stages(plan)
    if not stages:
        return 0.0
    total = io = 0.0
    for st in stages:
        m = float(_stage_field(st, 'minutes', 0) or 0)
        pad, out, ren = (_stage_field(st, k) for k in ('padded_size', 'output_size', 'render_size'))
        total += m
        if pad and out and ren:
            r = ren[0] * ren[1] / 1e6
            extra = planner.stage_io_minutes(r, pad[0] * pad[1] / 1e6, out[0] * out[1] / 1e6)
            io += max(0.0, min(extra, m - planner.stage_minutes(r)))
    return io / total if total > 0 else 0.0


def eta_factor(speed_stack=True, cards=1, mode='standard', io_share=0.0):
    """What the planner's minutes are multiplied by for one image: Standard with or without the stack, or Fast (None when no
    recipe is installed); `cards` > 1 = one image shared by that many cards: only the sampling share shrinks, by the
    two-card factor the 128 GB PC measured (no credit for Fast, whose recipe has no sampling share here). io_share
    (plan_io_share; 5.0.2): the share of the minutes that is input and output time, which the cards do not share, so the
    two-card saving applies to the rest only (0.0: 5.0.1's factor). Turbo: turbo_factor(), one card always."""
    if mode == 'turbo':
        return turbo_factor()
    if mode == 'fast':
        d = fast_recipe.describe()
        if not d['installed']:
            return None
        base, sampling, two = float(d['factor']), None, None
        if cards > 1 and fast_split_on():
            sampling, two = ETA_FAST_SAMPLING.get(d['recipe']), FAST_SPLIT_SAMPLING_FACTOR
    else:
        base, sampling = (ETA_STACK, ETA_STACK_SAMPLING) if speed_stack else (ETA_EARLIER, ETA_EARLIER_SAMPLING)
        two = SPLIT_SAMPLING_FACTOR if speed_stack else SPLIT_SAMPLING_FACTOR_EARLIER
    if cards > 1 and two and sampling is not None:
        gain = 1.0 + (float(two) - 1.0) * (cards - 1)
        base = base - sampling * (1.0 - 1.0 / gain) * (1.0 - min(1.0, max(0.0, float(io_share or 0.0))))
    return round(base, 3)


def is_banded_plan(plan):
    """True for a Large-image plan (a Plan or its dict); a plan without `engine` (5.0.1's records) is classic."""
    if plan is None:
        return False
    return (plan.get('engine') if isinstance(plan, dict) else getattr(plan, 'engine', 'classic')) == 'banded'


def _stage_field(st, key, default=None):
    return st.get(key, default) if isinstance(st, dict) else getattr(st, key, default)


def _plan_stages(plan):
    """The stages of a plan (a planner.Plan or its dict), or None."""
    if plan is None:
        return None
    stages = plan.get('stages') if isinstance(plan, dict) else getattr(plan, 'stages', None)
    return list(stages) if stages else None


def plan_render_mp(plan):
    """The render megapixels of a plan's stages together (the split policy's switch test; runner._dispatch_split)."""
    return sum(float(_stage_field(st, 'render_mp', 0) or 0) for st in _plan_stages(plan) or [])


def _stage_minutes(plan):
    """The planner's minutes of each stage of a plan (a planner.Plan or its dict), or None."""
    stages = _plan_stages(plan)
    if not stages:
        return None
    out = [float(_stage_field(st, 'minutes', 0) or 0) for st in stages]
    return out if sum(out) > 0 else None


def faster_stages(plan):
    """The stages of a plan that run Faster: those FASTER_STAGES names (the first, always a 2x stage; preview design) that run at a
    supersample 1.5 or 1 (a 2x stage above about 9.4 MP) runs no stage Faster. Without the plan's stages: FASTER_STAGES (a
    caller that has not said which image; the plan of a 2x at supersample 2)."""
    stages = _plan_stages(plan)
    if stages is None:
        return list(FASTER_STAGES)
    return [k for k in FASTER_STAGES if k < len(stages)
            and float(_stage_field(stages[k], 'supersample', 0) or 0) in FASTER_SUPERSAMPLES]


def faster_stage_factors(plan, base):
    """Per stage, the finish-time factor of an image that runs Faster: the stack's factor `base` x FASTER_FACTOR on the stages
    Faster runs on (faster_stages), `base` on the rest. None without the plan's stages."""
    mins = _stage_minutes(plan)
    if mins is None:
        return None
    on = faster_stages(plan)
    return [round(base * (FASTER_FACTOR if k in on else 1.0), 4) for k in range(len(mins))]


def faster_factor(plan, base=ETA_STACK):
    """One image's factor with Faster on: the stage factors weighted by the planner's minutes of each stage. 0.609 for a 2x
    image on one card; 0.654 for S4 at 4x; `base` itself for a plan none of whose stages runs Faster (faster_stages).
    Without the plan's stages: the first stage alone (a 2x at supersample 2)."""
    mins = _stage_minutes(plan)
    sf = faster_stage_factors(plan, base)
    if mins is None or sf is None:
        return round(base * FASTER_FACTOR, 3)
    return round(sum(m * f for m, f in zip(mins, sf)) / sum(mins), 3)


def split_allowed(mode='standard', match_earlier=False, earlier_proven=None):
    """Whether an image that runs like this may be shared by several cards at all: the proof flags here and the Fast
    recipe's own. Settings, the number of cards and their free memory are the policy's business (service/gpu_policy.py).
    earlier_proven: None = SPLIT_EARLIER_PROVEN; the runner passes True only in a two-card proof run (service/app.py
    --two-card-proof), the run that decides that constant. A Fast image needs FAST_SPLIT_PROVEN (or its recipe's split_ok).
    A Turbo image is never shared (its recipe's split_ok False: no two-card Turbo render was compared with a one-card one)."""
    if mode == 'turbo':
        return False
    if mode == 'fast':
        return fast_split_on()
    earlier = SPLIT_EARLIER_PROVEN if earlier_proven is None else bool(earlier_proven)
    return bool(earlier or not match_earlier)


def run_info(mode='standard', match_earlier=False, frozen=False, split=False, cards=1, faster=False, plan=None):
    """The `run` object of an item (contract part 2, section 1; fast-contract section 5), without `minutes`. faster: the
    image runs (or, waiting, would run) with "Speed up upscaling": Standard with the stack only, never on a shared image
    unless FASTER_SPLIT_PROVEN, and only when a stage of its plan runs Faster (faster_stages: none for an image whose 2x
    gives the factor of each stage for the finish time while it runs. split / cards: the cards the image runs on (frozen) or
    stack, never "Match earlier results" or Faster (neither has a Turbo graph), at turbo_factor()."""
    if mode == 'turbo':
        return {'mode': 'turbo', 'match_earlier': False, 'speed_stack': True, 'frozen': bool(frozen), 'split': False,
                'factor': turbo_factor(), 'faster': False}
    if mode == 'fast':
        stack = bool(fast_recipe.describe()['speed_stack'])
        match_earlier = False
    else:
        stack = not match_earlier
    faster = bool(faster) and mode != 'fast' and stack and not match_earlier
    if faster and split and not faster_split_on():
        faster = False
    if faster and plan is not None and not faster_stages(plan):
        faster = False
    out = {'mode': mode, 'match_earlier': bool(match_earlier), 'speed_stack': stack, 'frozen': bool(frozen),
           'split': bool(split), 'factor': eta_factor(stack, cards if split else 1, mode, io_share=plan_io_share(plan)),
           'faster': faster}
    if mode == 'fast' and not is_banded_plan(plan) and fast_stage_factors(plan) is not None:   # v6 Bolt 4x
        io = plan_io_share(plan)
        out['factor'] = fast_eta(plan, cards if split else 1, io)
        out['stage_factors'] = fast_stage_factors(plan, cards if split else 1, io)
    if is_banded_plan(plan):
        # 5.0.2: a Large-image plan's minutes are wall minutes (banded_plan.banded_minutes), and it runs no stage Faster:
        # Faster is neither proven nor timed for the Large-image engine, so the run, the plan card (finish_info's `faster`
        # stages []) and the time said all say the same. engine/graph_banded keeps the Faster path, unreached.
        out['factor'] = BANDED_FACTOR
        out['faster'] = False
        return out
    if faster:
        base = out['factor']
        out['factor'] = faster_factor(plan, base)
        sf = faster_stage_factors(plan, base)
        if sf is not None:
            out['stage_factors'] = sf
    return out


def speed_info(match_earlier=False, split_on=False, fast_available=None, faster=None, turbo=None):
    """/health engine.speed (the 10 Nov fields, and the port's). fast_available: Fast can be chosen now (None: installed and
    FAST_PROVEN; the runner passes its own answer, which also knows the files). faster: /health engine.faster (None: not
    offered). turbo: /health engine.turbo, while Turbo is on (its factor joins `factors`; absent while it is off)."""
    opts = graph_v5t.product_options(not match_earlier)
    if fast_available is None:
        fast_available = fast_recipe.installed() and fast_proven()
    faster = faster or {}
    out = {'noise_prefetch': bool(opts.get('noise_prefetch')), 'pag_fuse': bool(opts.get('pag_fuse')),
            'batch_windows': int(opts.get('batch_windows') or 1), 'fp16_acc_scoped': bool(opts.get('fp16_acc_scoped')),
            'window_split': bool(split_on), 'eta_factor': eta_factor(not match_earlier),
            'speed_stack': not match_earlier, 'match_earlier': bool(match_earlier),
            'faster_available': bool(faster.get('available')), 'faster': bool(faster.get('on')),
            'factors': {'standard': ETA_STACK, 'match_earlier': ETA_EARLIER,
                        'fast': eta_factor(mode='fast') if fast_available else None,
                        'faster': FASTER_FACTOR if faster.get('available') else None}}
    if turbo is not None and turbo_proven():
        out['factors']['turbo'] = turbo_factor() if turbo.get('available') else None
    return out


def finish_info(minutes, match_earlier=False, fast_available=False, plan=None, faster_available=False, fast_reason=None,
                cards=None, ram_cap_gb=None, turbo=None):
    """`finish` of a plan object: the finish time per mode with Settings as they are (contract part 2, section 1;
    fast-contract section 4).

    The top-level pairs are one card's (each image of a batch that runs one image per card, and every image on a one-card
    machine): `standard`; `fast` only for a plan Fast can make (fast_plan_refusal), with `fast_refusal` {reason, message}
    saying why when it is null (the sentence the service answers 400 fast_unavailable with); `faster` (its pair gains
    Faster is offered, and null while "Match earlier results" is on.

    the split policy would give it (`cards`: {'standard': n, 'fast': n}, from the runner; 1 each when not given). Each pair
    there carries `cards`. On a PC with two cards a single Standard image is shared (0.523 of the planner's minutes), a
    single Fast image runs on one card (0.37: about 1.4x Standard's speed there, not 1.9x), and a single Faster
    image that would be shared runs as Standard, shared, until FASTER_SPLIT_PROVEN (its pair is Standard's, stages []).

    v6b:engine-fix: with ram_cap_gb, `engine_start_s` (ENGINE_START_S) where an image of this plan that follows
    another classic image in its engine starts a fresh engine (starts_fresh): the minutes are one image's own, and the batch
    estimate (Runner.estimate) adds the starts. Absent otherwise, so every other finish object is as before.

    v6 Turbo: with `turbo` (turbo_info() as the service has it) while Turbo is on, `turbo` (its pair, on one card) and
    `turbo_refusal` {reason, message} (why it is null), and `single.turbo` (Turbo never shares an image: cards 1); absent while
    Turbo is off, so every finish object is as it was before Turbo existed (with_turbo)."""
    def pair(factor, **extra):
        return None if factor is None else dict({'minutes': round(float(minutes) * factor, 1), 'factor': factor}, **extra)
    cards = cards or {}
    if is_banded_plan(plan):
        # 5.0.2: a Large-image plan's minutes are wall minutes on one RTX 5090 (engine/banded_plan.banded_minutes), so they
        # are said as they are: no speed-stack factor (0.70, a factor of the classic engine's measured times), no two-card
        # saving (not measured for the Large-image engine), no Bolt credit, and no Faster: run_info runs no stage of a
        # Large-image plan Faster (not proven or timed for the Large-image engine), so its `faster` stages are [].
        # Build wave 3 (contract bolt): a banded Bolt plan that fast_plan_refusal admits (BOLT_BANDED, or a forced plan in a
        # developer build) gets its fast figures: its minutes are Bolt's own (banded_plan.banded_minutes at Bolt's rates),
        # on one card, as said.
        n_std = max(1, int(cards.get('standard') or 1))
        refusal = fast_plan_reason(plan) if fast_available else (fast_reason or 'no_recipe')
        fast = pair(BANDED_FACTOR) if refusal is None else None
        out = {'match_earlier': bool(match_earlier), 'standard': pair(BANDED_FACTOR), 'fast': fast,
               'fast_refusal': None if refusal is None else {'reason': refusal,
                                                             'message': fast_refusal_text(refusal)},
               'single': {'standard': pair(BANDED_FACTOR, cards=n_std),
                          'fast': None if fast is None else pair(BANDED_FACTOR, cards=1)}}
        if faster_available:
            out['faster'] = None if match_earlier else pair(BANDED_FACTOR, stages=[])
            out['single']['faster'] = None if match_earlier else pair(BANDED_FACTOR, cards=n_std, stages=[])
        return with_turbo(out, minutes, plan, turbo, ram_cap_gb)
    n_std, n_fast = max(1, int(cards.get('standard') or 1)), max(1, int(cards.get('fast') or 1))
    stack = not match_earlier
    io = plan_io_share(plan)                   # 5.0.2: the cards share no input or output time
    refusal = fast_plan_reason(plan) if fast_available else (fast_reason or 'no_recipe')
    fast = fast1 = None
    if refusal is None:
        fast = pair(fast_eta(plan))
        fast1 = pair(fast_eta(plan, cards=n_fast, io_share=io), cards=n_fast)
    out = {'match_earlier': bool(match_earlier), 'standard': pair(eta_factor(stack)), 'fast': fast,
           'fast_refusal': None if refusal is None else {'reason': refusal,
                                                         'message': fast_refusal_text(refusal)}}
    single = {'standard': pair(eta_factor(stack, n_std, io_share=io), cards=n_std), 'fast': fast1}
    if faster_available:
        on = faster_stages(plan)
        out['faster'] = None if match_earlier else pair(faster_factor(plan), stages=on)
        if match_earlier:
            single['faster'] = None
        elif n_std > 1 and not faster_split_on():
            single['faster'] = dict(single['standard'], stages=[])
        else:
            base = eta_factor(True, n_std, io_share=io)
            single['faster'] = pair(faster_factor(plan, base), cards=n_std, stages=on)
    out['single'] = single
    if ram_cap_gb is not None and starts_fresh(plan, ram_cap_gb):
        out['engine_start_s'] = ENGINE_START_S
    return with_turbo(out, minutes, plan, turbo, ram_cap_gb)


def with_turbo(out, minutes, plan, turbo, ram_cap_gb=None):
    """A finish object with Turbo's figures (finish_info): `turbo` {minutes, factor, plan_minutes} on one card, or None with
    `turbo_refusal` {reason, message} saying why (the sentence a Turbo request is refused with: turbo_said, judged on Turbo's
    own plan on a computer with ram_cap_gb), and `single.turbo` (cards 1). The minutes are Turbo's own plan's (turbo_plan,
    plan_minutes) times its factor, whatever plan the image has in another mode (Redux's lighter one, a Large-image one, or
    REPLACE's). `out` as it is while Turbo is off or no `turbo` was given."""
    if turbo is None or not turbo_proven():
        return out
    if not turbo.get('available'):
        reason, text = turbo.get('reason') or 'not_proven', None
    else:
        reason = turbo_plan_reason(plan, ram_cap_gb)
        text = None
    t = t1 = None
    if reason is None:
        halo = bool(plan.get('halo_fix') if isinstance(plan, dict) else getattr(plan, 'halo_fix', None))
        own = _turbo_own(plan, ram_cap_gb, halo) if plan is not None else None
        m = float(minutes) if own is None or not own.ok else float(own.minutes)
        f = turbo_factor()
        if f is not None:
            t = {'minutes': round(m * f, 1), 'factor': f, 'plan_minutes': m}
            t1 = dict(t, cards=1)
    said = None
    if reason is not None:
        r, text = turbo_said(reason, plan, ram_cap_gb) if text is None else (reason, text)
        said = {'reason': r, 'message': text}
    out = dict(out, turbo=t, turbo_refusal=said)
    out['single'] = dict(out.get('single') or {}, turbo=t1)
    return out


def with_engine_starts(minutes, fresh, images, cards, warm_now=False, start_s=ENGINE_START_S):
    """A batch estimate's minutes (Runner.estimate: the images' one-card minutes spread over the cards, or one image's own)
    with the engine starts it will make (v6b:engine-fix): `fresh` of its `images` start a fresh engine when they
    follow another classic image in theirs (finish_info's engine_start_s); the first image on each card follows none unless
    an engine is warm now (`warm_now`). The starts are spread over the cards as the images are. None stays None."""
    if minutes is None or not fresh:
        return minutes
    starts = int(fresh) if warm_now else max(0, int(fresh) - max(1, int(cards)))
    if not starts:
        return minutes
    add = starts * float(start_s) / 60.0
    return round(float(minutes) + (add if images == 1 else add / max(1, int(cards))), 1)


def fast_plan_refusal(plan):
    """Why Fast cannot make this plan, as fast_refusal's `data.reason`, or None when it can: 'no_recipe'; 'scale' (its
    output factor is above the recipe's max_factor: a second stage); 'size' (a stage would run at a supersample the
    recipe's proof did not render, fast_recipe.SUPERSAMPLES: a 2x image above about 9.4 MP, which the planner renders at
    own reason stands).

    A Large-image plan (5.0.2, contract bolt): 'size', unless its constants say Bolt (mode 'bolt', planned 2x at supersample
    2 by engine/banded_plan) and either banded Bolt is proven (banded_plan.BOLT_BANDED, False until R1b and C4) or the plan
    is forced (constants 'forced' True) in a developer build (service/build_channel.is_dev): then None. Build wave 3: such a
    plan whose recipe constant is not the one the Large-image graph makes (graph_banded.BOLT_RECIPE), or while another
    recipe is installed (banded_plan.bolt_recipe None), is 'no_recipe' instead; every other banded plan stays 'size'."""
    d = fast_recipe.describe()
    if not d['installed']:
        return 'no_recipe'
    if plan is None:
        return None
    plan = _bolt_plan(plan)
    if (plan.get('engine') if isinstance(plan, dict) else getattr(plan, 'engine', 'classic')) == 'banded':
        c = (plan.get('banded') if isinstance(plan, dict) else getattr(plan, 'banded', None)) or {}
        if c.get('mode') == 'bolt':
            from engine import banded_plan, graph_banded
            from service import build_channel
            if banded_plan.BOLT_BANDED or (c.get('forced') is True and build_channel.is_dev()):
                if c.get('recipe') != graph_banded.BOLT_RECIPE or banded_plan.bolt_recipe() is None:
                    return 'no_recipe'
                return None
        return 'size'
    factor = plan.get('factor') if isinstance(plan, dict) else getattr(plan, 'factor', None)
    mf = bolt_max_factor(d)
    if mf is not None and (factor is None or float(factor) > float(mf) or float(factor) not in (2.0, float(mf))):
        return 'scale'
    ok = plan.get('ok', True) if isinstance(plan, dict) else getattr(plan, 'ok', True)
    allowed = {float(x) for x in d['supersamples']}
    if ok and any(float(_stage_field(st, 'supersample', 0) or 0) not in allowed for st in _plan_stages(plan) or []):
        return 'size'
    return None


def _bolt_plan(plan):
    """The plan a Bolt run of this image takes: for a plan the Large-image engine runs in place of the classic executor
    (engine/executor.py, REPLACE), the classic plan it stands in for while banded Bolt is not proven (the executor's
    'bolt_not_proven' fallback); else the plan itself. So a Redux plan card under REPLACE says what Bolt does."""
    from engine import banded_plan
    c = (plan.get('banded') if isinstance(plan, dict) else getattr(plan, 'banded', None)) or {}
    if c.get('replace') and not banded_plan.BOLT_BANDED and getattr(plan, 'classic_plan', None) is not None:
        return plan.classic_plan
    return plan


def fast_plan_ok(plan):
    """A plan Fast can make (fast_plan_refusal is None): one stage (the recipe's max_factor) at a supersample its proof
    rendered. True without a plan (the caller has not said which)."""
    return fast_plan_refusal(plan) is None


SPLIT_MESSAGES = {'pending_ws_proof': 'Each image runs on one GPU in this version.',
                  'one_card': 'One GPU is in use, so each image runs on it.',
                  'match_earlier': '"Match earlier results" is on, so each image runs on one GPU.'}


def gb_text(v):
    return f'{float(v):.0f} GB'


def free_text(v, floor_gb):
    """A card's free memory in the under-the-floor sentence: whole GB, or one decimal rounded down (and below the floor)
    where whole GB would read as the floor or more ("has 19 GB ... needs 19 GB" for 18.7 free; 12 Nov)."""
    v, floor = float(v), float(floor_gb)
    if round(v) < floor:
        return gb_text(v)
    return f'{min(math.floor(v * 10 + 1e-6) / 10, floor - 0.1):.1f} GB'


def under_floor_text(short, floor_gb, tail=None):
    """Engine options implementation."""
    names = ' and '.join(f'GPU {g + 1}' for g, _ in short)
    frees = ' and '.join(free_text(v, floor_gb) for _, v in short)
    verb = 'has' if len(short) == 1 else 'have'
    text = f'{names} {verb} {frees} free; sharing an image needs {gb_text(floor_gb)}'
    return f'{text}, so {tail}.' if tail else f'{text}.'


def split_info(setting, enabled, cards, topology=None, proven=None, floor_gb=None, match_earlier=False, earlier_proven=None):
    """/health engine.split. setting: Settings `split` as it reads; enabled: the GPU numbers in use; cards: [{index,
    mem_free_gb}] with the free memory a shared image would find (the runner adds what its own idle engines give back);
    match_earlier: Settings "Match earlier results" as it reads (a new image would run with the earlier numbers).
    proven / earlier_proven: None = SPLIT_PROVEN / SPLIT_EARLIER_PROVEN (the runner passes what its process may do).
    `reason` 'pending_ws_proof' is the contract's word for "not proven": a build whose SPLIT_PROVEN is False (none since 12
    Nov; the tests hold that state with the fake engine's CU_SPLIT_TEST=0)."""
    proven = SPLIT_PROVEN if proven is None else bool(proven)
    floor = MIN_SPLIT_FREE_VRAM_GB if floor_gb is None else float(floor_gb)
    by = {c['index']: c for c in cards}
    rows = []
    for g in enabled:
        free = by.get(g, {}).get('mem_free_gb')
        rows.append({'gpu': g, 'vram_free_gb': None if free is None else round(float(free), 1),
                     'above_floor': free is None or float(free) >= floor})
    available = proven and len(enabled) > 1
    earlier = bool(match_earlier) and not split_allowed(match_earlier=True, earlier_proven=earlier_proven)
    on = available and bool(setting) and not earlier
    reason = message = None
    if not proven:
        reason = 'pending_ws_proof'
    elif len(enabled) < 2:
        reason = 'one_card'
    elif not setting:
        reason = 'turned_off'
    elif earlier:
        reason = 'match_earlier'
    else:
        short = [(r['gpu'], r['vram_free_gb']) for r in rows if not r['above_floor']]
        if short:
            reason, message = 'card_under_floor', under_floor_text(short, floor)
    if reason in SPLIT_MESSAGES:
        message = SPLIT_MESSAGES[reason]
    return {'available': available, 'on': on, 'reason': reason, 'topology': topology, 'proven': proven,
            'setting': bool(setting), 'floor_gb': floor, 'message': message, 'cards': rows}


FAST_MESSAGES = {'no_recipe': 'Bolt is not in this version.',
                 'pending_proof': 'Bolt is not in this version.',
                 'files_missing': 'Bolt cannot be used: a file it needs cannot be read.',
                 'checking': 'Checking the files Bolt needs.'}
FAST_REFUSAL = 'Bolt is not available. Choose Redux.'


FAST_REFUSALS = {'no_recipe': FAST_REFUSAL, 'pending_proof': FAST_REFUSAL,
                 'files_missing': 'Bolt cannot be used: a file it needs cannot be read. Choose Redux.',
                 'checking': 'Bolt is not ready yet: its files are still being checked. Try again in a moment.',
                 'scale': 'Bolt upscales 2× only. Choose Redux for 4× and above.',
                 'look': 'Bolt offers Light and Default only. Choose Redux for Strong, Heavy, Extreme or Custom.',

                 'size': 'Bolt works on images up to about 9 MP. Choose Redux for larger images.',
                 'memory': ("Bolt needs more memory for this image than this computer has. Choose Redux, which uses a "
                            'lighter setting to fit.'),
                 'memory_all': 'Bolt needs more memory for this image than this computer has.'}

FAST_SIZE_FAILURE = 'This image is too large for Bolt, so it was not upscaled. Queue it again in Redux.'


def fast_info(files_ok=True, proven=None):
    """/health engine.fast. files_ok: the recipe's model files can be read with the right size and sha256 (the health probe
    2026). proven: None = fast_proven() (FAST_PROVEN, CU_FAST); the runner passes True for the fake engine's stand-in
    recipe (CU_FAST_TEST=1, tests only)."""
    d = fast_recipe.describe()
    if not d['installed']:
        reason = 'no_recipe'
    elif not (fast_proven() if proven is None else bool(proven)):
        reason = 'pending_proof'
    elif files_ok is None:
        reason = 'checking'
    elif not files_ok:
        reason = 'files_missing'
    else:
        reason = None
    on = reason is None
    return {'available': on, 'reason': reason, 'message': FAST_MESSAGES.get(reason),
            'recipe': d['recipe'], 'version': d['version'], 'factor': d['factor'] if on else None,
            'factors': d['factors'] if on else None, 'split': fast_split_on() if on else False,
            'looks': list(d['looks']), 'max_factor': bolt_max_factor(d)}


def fast_refusal(effective, info, plan=None):
    """(reason, message) when a request whose effective settings are `effective` asks for Fast and Fast cannot make it, else
    None. info: fast_info() as the service has it now; plan: the image's plan at this scale, once it is known (the size
    sentence is returned."""
    if (effective or {}).get('mode') != 'fast':
        return None
    if not info.get('available'):
        reason = info.get('reason') or 'no_recipe'
        return reason, FAST_REFUSALS.get(reason, FAST_REFUSAL)
    mf = info.get('max_factor')
    if mf is not None and int(effective.get('scale') or 0) > int(mf):
        return 'scale', fast_refusal_text('scale')
    looks = info.get('looks') or []
    if looks and 'preset' in effective and effective.get('preset') not in looks:
        return 'look', FAST_REFUSALS['look']
    if plan is not None:
        reason = fast_plan_reason(plan)
        if reason is not None:
            return reason, fast_refusal_text(reason)
    return None


def fast_plan_reason(plan):
    """fast_plan_refusal for what the person reads, the same in the tray (finish_info) and at Start (fast_refusal): 'memory'
    when Bolt could make this image at full size on a computer with more memory (the plan without the memory cap is one
    Bolt makes) but this computer's cap lightened it so Redux can run it; 'memory_all' when nothing fits this computer's
    cap at this scale, in either mode; otherwise fast_plan_refusal's own reason. fast_plan_refusal itself
    keeps saying 'size' for both, since the run-time check (runner, before a Bolt image starts) tests for 'size'."""
    plan = _bolt_plan(plan)
    reason = fast_plan_refusal(plan)
    if reason != 'size' or plan is None:
        return reason
    get = (lambda k: plan.get(k)) if isinstance(plan, dict) else (lambda k: getattr(plan, k, None))
    size, factor = get('input_size'), get('factor')
    try:
        full = planner.plan(int(size[0]), int(size[1]), int(factor))
    except (TypeError, ValueError, IndexError):
        return reason
    if not (full.ok and fast_plan_refusal(full) is None):
        return reason
    return 'memory' if get('ram_limited') else 'memory_all'   # memory_all: Redux cannot fit it at this scale either


FASTER_MESSAGES = {'pending_proof': 'Speed up upscaling is not in this version.'}
FASTER_WITH_MATCH = 'Speed up upscaling cannot be on while Match earlier results is on.'
MATCH_WITH_FASTER = 'Match earlier results cannot be on while Speed up upscaling is on.'


def faster_info(setting_on=False, match_earlier=False):
    """/health engine.faster. setting_on: Settings `faster`; match_earlier: Settings "Match earlier results" (the two cannot
    both be on; a stored pair from an older file counts as off)."""
    available = faster_proven()
    reason = None if available else 'pending_proof'
    return {'available': available, 'on': bool(available and setting_on and not match_earlier),
            'factor': FASTER_FACTOR, 'split': faster_split_on() if available else False,
            'reason': reason, 'message': FASTER_MESSAGES.get(reason)}


def faster_conflict(current, patch):
    """The 409 faster_with_match sentence for a settings patch that would leave Faster and "Match earlier results" both on,
    else None. current: the settings as they are ({'faster', 'match_earlier'})."""
    faster = patch.get('faster', bool(current.get('faster')))
    match = patch.get('match_earlier', bool(current.get('match_earlier')))
    if not (faster is True and match is True):
        return None
    if patch.get('faster') is True:
        return FASTER_WITH_MATCH
    if patch.get('match_earlier') is True:
        return MATCH_WITH_FASTER
    return None
