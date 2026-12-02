"""v6's engine arrangement: the Large-image engine as the engine for every plan.

REPLACE, as one switch for every class rather than per class. So the new engine
(the Banded Exact Stage engine, "Large-image engine") becomes v6's engine for every class of plans at once, after v6's own
proofs, which run as checks and hold no class on the classic engine.

What moves is the executor, not the plan. For a plan 5.0.1 makes (planner.plan_501, also the plans it lightens for memory),
the Large-image engine runs that plan's own stages and every classic input value: 5.0.2's forced plan (banded_plan.plan_forced),
the route 5.0.2's blind comparison ran (nine engine cases, 135 pairs, every pair byte-identical). The pixels stay 5.0.1's.
A plan 5.0.1 refuses keeps 5.0.2's routing (planner.plan_502: the Large-image engine's own plan, or 5.0.1's refusal).

One switch, EVERY_PLAN_PROVEN, off until v6's registered blind comparison against 5.0.1, on v6's build, passes ("the new
runs (service/engine_options.bes_every_plan_on); a release build never reads that.

The fallback, always (nothing 5.0.1 admits may be refused): whenever the Large-image engine cannot run the plan
on this computer, the classic plan runs on the classic executor, as in 5.0.1, and the plan says why (`fallback`):
- 'forced_refused': plan_forced refuses it (memory over the cap, tier 3 cannot run the finish, a one-window or too-tall
  canvas, Halo Reduction (beta) at tier 3);
- 'above_proven': its output is above the class's Large-image limit (banded_plan.class_limit_mp);
- 'no_class': no Large-image machine class (a cap under 40 GiB: 32 GB PCs keep the classic executor);
- 'bolt_not_proven': Bolt on the Large-image engine is built but not proven (banded_plan.BOLT_BANDED False);
- 'mode': a mode the Large-image engine has no graph for (Turbo is v6's own and runs only on the classic executor);
- service causes, set by the runner (service/runner.py _planned): 'graphics_memory', 'physical_memory', 'work_disk',
  'processor_check' (the start-up check of the finish's tables has not finished on this computer).

The fullest plan within the cap (v6b:engine-fix). With the switch on, a computer with more memory never gets a lighter
supersample than one with less for the same image and scale:
- a plan 5.0.1 lightened for this computer's memory (`ram_limited`) runs unlightened when the Large-image engine fits the
  plan 5.0.1 makes on a computer with the memory to spare: that plan's own stages, forced (replace_plan 'unlightened'), so
  its pixels are 5.0.1's own for that plan (the identity route), registered as their own rows;
- where the Large-image engine's own plan is fuller still (5.0.1's plan is held at a lighter supersample by its 16,384 px
  side limit, which the Large-image engine does not have), that plan runs only with its own switch, FULLER_PLAN_PROVEN: its
  pixels have no 5.0.1 reference, so they are judged blind against 5.0.1's own plan first (replace_plan 'fuller').
The classic plan as 5.0.1 makes it on this computer stays the service's fallback (`classic_plan`).
"""
from engine import banded_plan, planner, proof_gates

EVERY_PLAN_PROVEN = False
EVERY_PLAN_SOURCE = ("not yet proven on v6: flips on v6's registered blind comparison against 5.0.1; until then v6 keeps "
                     "5.0.2's arrangement")

# Stated times (a stated time is never below the measured one): on the
# same plan the Large-image engine's stages took 1.05-1.31x the classic engine's, so a stage it runs in place of the classic
# executor is said at no less than the classic stage's minutes times BES_STAGE_TIME_RATIO. The 128 GB rows' 1527 s and
# 2044 s outside the stages (cause not found) are not in this figure.
BES_STAGE_TIME_RATIO = 1.31

# the Large-image engine's own plan where it is fuller than 5.0.1's (judged; engine/proof_gates.py FULLER_PLAN_PROVEN)
FULLER_PLAN_PROVEN = False

FALLBACKS = {
    'forced_refused': 'the Large-image engine cannot run this plan on this computer',
    'above_proven': "the result is above the Large-image engine's proven size for this computer",
    'no_class': 'this computer has less memory than the Large-image engine plans for',
    'bolt_not_proven': 'Bolt on the Large-image engine is not proven yet',
    'mode': 'the Large-image engine has no graph for this mode',
    'graphics_memory': "the Large-image engine's pass does not fit the graphics card",
    'physical_memory': "the Large-image engine's planes do not fit this computer's memory",
    'work_disk': 'the work drive has too little free space for the Large-image engine',
    'processor_check': "this computer's processor check for the Large-image engine has not finished",
}


def every_plan_proven():
    """EVERY_PLAN_PROVEN with every row of its gate passed (engine/proof_gates.py: the Q rows with their memory and time
    marks, the two-card rows, the small-card and 32/48 GB rows, the unlightened rows, Bolt 4x): the constant alone moves
    nothing."""
    return bool(EVERY_PLAN_PROVEN) and proof_gates.granted('EVERY_PLAN_PROVEN')


def fuller_plan_on():
    """FULLER_PLAN_PROVEN with every row of its gate passed."""
    return bool(FULLER_PLAN_PROVEN) and proof_gates.granted('FULLER_PLAN_PROVEN')


def _ss(p):
    return tuple(float(s.supersample) for s in p.stages)


def is_fuller(a, b):
    """True when plan a has as many stages as b, at least b's supersample on each, and more on one."""
    sa, sb = _ss(a), _ss(b)
    return len(sa) == len(sb) and sa != sb and all(x >= y for x, y in zip(sa, sb))


def _mp(size):
    return int(size[0]) * int(size[1]) / 1e6


def fallback(classic, why, detail=''):
    """The classic plan, run on the classic executor, with the reason the Large-image engine did not take it."""
    if why not in FALLBACKS:
        raise ValueError(f'unknown fallback {why!r}')
    classic.fallback = why
    if detail:
        classic.fallback_detail = detail
    return classic


def replace(classic, cap, mode='standard', halo=False, _state=None, fuller=None):
    """The Large-image engine on a plan 5.0.1 makes (5.0.2's forced plan, marked `replace`), or the classic plan with its
    `fallback`. A plan that is not a classic plan 5.0.1 accepts within the cap (a Large-image plan, a refusal, a plan over the
    cap) is returned as it is: 5.0.2's routing stands for those. The fullest plan the Large-image engine fits within the cap
    runs (the module's docstring): a lightened plan unlightened, and with `fuller` (None: fuller_plan_on()) the Large-image
    engine's own plan where it is fuller still. `replace_plan` in the constants says which: 'forced', 'unlightened' or
    'fuller'."""
    if not classic.ok or getattr(classic, 'engine', 'classic') != 'classic' or classic.peak_ram_gb > float(cap):
        return classic
    if mode not in banded_plan.MODES:
        return fallback(classic, 'mode')
    m = banded_plan.run_mode(mode)
    if m == 'bolt' and not banded_plan.BOLT_BANDED:
        return fallback(classic, 'bolt_not_proven')
    mclass = banded_plan.machine_class(float(cap))
    if mclass is None:
        return fallback(classic, 'no_class')
    if _mp(classic.output_size) > banded_plan.class_limit_mp(mclass):
        return fallback(classic, 'above_proven')
    q = banded_plan.plan_forced(classic, float(cap), mode=m, _state=_state, halo=halo)
    if not q.ok:
        return fallback(classic, 'forced_refused', q.reason)
    timed, how = classic, 'forced'
    if classic.ram_limited:            # 5.0.1 lightened it for this computer's memory: its plan with the memory to spare
        full = planner.with_times(planner.plan_501(classic.input_size[0], classic.input_size[1], classic.factor))
        if full.ok and is_fuller(full, classic):
            u = banded_plan.plan_forced(full, float(cap), mode=m, _state=_state, halo=halo)
            if u.ok:
                q, timed, how = u, full, 'unlightened'
    if fuller_plan_on() if fuller is None else fuller:
        own = banded_plan.plan_banded(classic.input_size[0], classic.input_size[1], classic.factor, float(cap), mode=m,
                                      _state=_state, halo=halo)
        if own.ok and is_fuller(own, timed):
            q, how = own, 'fuller'
    q.banded = dict(q.banded, forced=False, replace=True, replace_plan=how)
    if how != 'fuller':                # the Large-image engine's own plan keeps its own minutes (5.0.2's)
        for s, c in zip(q.stages, timed.stages):
            s.minutes = round(max(float(s.minutes), float(c.minutes) * BES_STAGE_TIME_RATIO), 1)
        q.minutes = round(sum(s.minutes for s in q.stages), 1)
    q.classic_plan = classic           # not a dataclass field: never stored; the runner's service checks fall back to it
    return q


def halo_route(classic, cap, mode='standard', _state=None):
    """Halo Reduction (beta) where the classic executor cannot hold it (v6b:engine-fix, engine-check). A classic plan
    5.0.1 makes within the cap whose last pass has no room for the clamp (planner.with_halo withheld it: `halo_withheld_gb`)
    runs on the Large-image engine with the classic plan's own stages (5.0.2's forced plan, the identity route of 5.0.2's
    blind comparison) and the clamp on its last pass, when this computer has a Large-image class and that plan fits the cap.
    Without it a larger computer could lose the option a smaller one gets: a 48 GB PC whose classic plan is refused runs the
    image on the Large-image engine with the clamp, while an 80 GB PC whose classic plan fits with 0.1 GiB to spare ran it
    without. Every other case returns `classic` as it is (the option withheld, as before): never a refusal (an image admitted
    with the option off is admitted with it on), never a lighter or a fuller render (the classic's own supersamples; a fuller
    plan is FULLER_PLAN_PROVEN's question), Redux only (Bolt on the Large-image engine is not proven, BOLT_BANDED), and not at
    tier 3 (the Large-image engine's clamp needs the banded finish). Marked as REPLACE's plans are (`replace`, replace_plan
    'halo'), so the service's own checks turn it back into the classic plan (Runner._planned) and its time is said honestly
    (BES_STAGE_TIME_RATIO). Off with the option (engine_options.halo_ported) and gated by its rows (H-R6)."""
    if (not classic.ok or getattr(classic, 'engine', 'classic') != 'classic' or getattr(classic, 'halo_withheld_gb', None)
            is None or classic.peak_ram_gb > float(cap)):
        return classic
    if mode not in banded_plan.MODES or banded_plan.run_mode(mode) != 'redux':
        return classic
    mclass = banded_plan.machine_class(float(cap))
    if mclass is None or _mp(classic.output_size) > banded_plan.class_limit_mp(mclass):
        return classic
    q = banded_plan.plan_forced(classic, float(cap), mode='redux', _state=_state, halo=True)
    if not q.ok or (q.banded or {}).get('halo_fix') != banded_plan.HALO_REDUCTION:
        return classic
    q.banded = dict(q.banded, forced=False, replace=True, replace_plan='halo')
    for s, c in zip(q.stages, classic.stages):
        s.minutes = round(max(float(s.minutes), float(c.minutes) * BES_STAGE_TIME_RATIO), 1)
    q.minutes = round(sum(s.minutes for s in q.stages), 1)
    q.classic_plan = classic           # the plan the service's checks fall back to: the classic plan, the option withheld
    return q


def is_replace(plan):
    """True for a plan the Large-image engine runs in place of the classic executor (a Plan or its stored dict)."""
    c = (plan.get('banded') if isinstance(plan, dict) else getattr(plan, 'banded', None)) or {}
    return bool(c.get('replace'))
