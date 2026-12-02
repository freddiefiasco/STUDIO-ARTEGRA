"""Planner implementation.

v6 takes 5.0.1's planner (the memory fix: the measured peak model stage_peak_gb, the step-down to a lighter supersample
before a refusal, `ram_limited`) as plan_501, verbatim. v6 adds one thing outside it: with speed_port, each stage of a plan
5.0.1 made is marked `speed` True when it also fits the memory cap with the speed port's term (speed_term_gb), else False.
The supersample is the one 5.0.1 chose, so the port never lightens a stage; without speed_port the plan is 5.0.1's."""


from dataclasses import dataclass, field, asdict
from fractions import Fraction
import math

STAGE_FACTORS = {2: [2], 4: [2, 2], 6: [2, 2, Fraction(3, 2)], 8: [2, 2, 2]}
SUPERSAMPLES = [2, Fraction(3, 2), 1]
RENDER_CAP_MP = 150.0
STAGE_OUTPUT_CAP_MP = 150.0
MIN_SIDE = 64
MAX_INPUT_MP = 80.0


MAX_SIDE = 16384


# Peak memory of one stage, in GiB of committed memory, from the stage's render, output and input megapixels. The
# constants are the smallest upper envelope of the peaks measured on RTX 5090 PCs (19 Nov 2026: Redux and Bolt, 2x to
# 8x, renders of 67 to 157 MP, outputs up to 131 MP, inputs up to 32.8 MP; Bolt peaks 5-7 GiB above Redux at the same
# size, so the envelope follows Bolt), times PEAK_MARGIN. The peaks are those of a Windows Job around the service and
# the engine together, about 1 GiB above what the app's Job limit counts (the engine's processes only). It is an
# upper bound for those runs: one card, the original memory settings. Until 5.0.1 the model was 30 + 0.15 x render
# MP + 0.43 x output MP, 15-35 % above the measured peaks, which refused images a 64 GB PC renders.
PEAK_BASE_GB = 22.69
PEAK_PER_RENDER_MP = 0.1463
PEAK_PER_OUTPUT_MP = 0.2687
PEAK_PER_INPUT_MP = 0.3078
PEAK_MARGIN = 1.03


def stage_peak_gb(render_mp, output_mp, input_mp):
    """Upper bound of one stage's peak committed memory in GiB."""
    return PEAK_MARGIN * (PEAK_BASE_GB + PEAK_PER_RENDER_MP * float(render_mp) + PEAK_PER_OUTPUT_MP * float(output_mp)
                          + PEAK_PER_INPUT_MP * float(input_mp))


# v6 speed port (the threaded finish F1 and DAT2's GPU masks D1): what it adds to a stage's peak until
# proof PE2 attributes the fast process's ~2.9 GiB block (3,034-3,035 MiB measured, 3.18 GB: check G4). Charged only on a
# stage marked `speed` True, and only while engine_options.speed_port_on().
SPEED_TERM_BASE_GB = 3.3
SPEED_TERM_PER_OUTPUT_MP = 0.03


def speed_term_gb(output_mp):
    """What the speed port adds to a stage's peak, in GiB."""
    return SPEED_TERM_BASE_GB + SPEED_TERM_PER_OUTPUT_MP * float(output_mp)


def stage_peak(stage):
    """stage_peak_gb of a Stage: its rounded render MP (as stored), its output and its padded input."""
    return stage_peak_gb(stage.render_mp, stage.output_size[0] * stage.output_size[1] / 1e6,
                         stage.padded_size[0] * stage.padded_size[1] / 1e6)


@dataclass
class Stage:
    index: int
    factor: float
    supersample: float
    input_size: tuple          
    padded_size: tuple         
    render_size: tuple
    output_size: tuple         
    render_mp: float
    minutes: float
    speed: object = None       # v6: True runs the speed port; False: it would not fit the memory cap; None: not asked
    dehalo_f: object = None    # v6: Halo Reduction (beta) on this (the last) classic stage: the clamp's f; None: off (not stored)


@dataclass
class Plan:
    ok: bool
    factor: int
    input_size: tuple
    output_size: tuple
    stages: list = field(default_factory=list)
    minutes: float = 0.0
    peak_ram_gb: float = 0.0
    reason: str = ''
    suggestions: list = field(default_factory=list)
    ram_limited: bool = False      # a stage uses a lighter supersample than the full one so the image fits the memory cap
    engine: str = 'classic'        # 5.0.2: 'classic' (5.0.1's engine) or 'banded' (the Large-image engine); not stored when classic
    banded: dict = None            # 5.0.2: the Large-image engine's plan constants (engine/banded_plan.py); not stored when None
    fallback: str = None           # v6 (engine/executor.py): why the classic executor runs a plan; not stored when None
    fallback_detail: str = None    # v6: the Large-image planner's own reason behind a 'forced_refused' fallback
    halo_fix: str = None           # v6: Halo Reduction (beta) on the classic executor's last stage ('edge3f'); not stored when None
    halo_withheld_gb: float = None  # v6: the option was asked, but the last stage with the clamp is over the cap (its peak)

    def to_dict(self):
        """JSON shapes (sizes as lists, not tuples): the dict is stored on job records and compared with the copy read back
        5.0.1's, key for key: `engine` and `banded` are left out when they are 'classic' and None, and a Large-image stage's
        `dehalo_f` (Halo Reduction (beta)) when it is None, so a plan without the option is the one made before it existed."""
        d = _lists(asdict(self))
        d['stages'] = [_stage_dict(s) for s in self.stages]
        for st in d['stages']:
            if 'dehalo_f' in st and st['dehalo_f'] is None:
                st.pop('dehalo_f')
        if d.get('engine') == 'classic':
            d.pop('engine')
        if d.get('banded') is None:
            d.pop('banded', None)
        for k in ('fallback', 'fallback_detail', 'halo_fix', 'halo_withheld_gb'):
            if d.get(k) is None:
                d.pop(k, None)
        return d


def _stage_dict(s):
    """A stage's JSON shape; v6's `speed` and `dehalo_f` only when set, so a plan without the speed port or Halo Reduction
    has 5.0.1's keys."""
    d = _lists(asdict(s))
    for k in ('speed', 'dehalo_f'):
        if d.get(k) is None:
            d.pop(k, None)
    return d


def _lists(d):
    return {k: (list(v) if isinstance(v, tuple) else v) for k, v in d.items()}


def _pad_unit(f, s):
    """Smallest m such that m*f*s and m*f are whole and m*f*s is a multiple of 8."""
    fs = Fraction(f) * Fraction(s)
    m = 1
    while not ((m * fs).denominator == 1 and (m * fs).numerator % 8 == 0 and (m * Fraction(f)).denominator == 1):
        m += 1
    return m


def _pad_to(v, unit):
    return int(math.ceil(v / unit) * unit)


def stage_minutes(render_mp):
    return 5.5 + 0.27 * render_mp


def plan_501(width, height, factor, render_cap=RENDER_CAP_MP, output_cap=STAGE_OUTPUT_CAP_MP, ram_cap_gb=None):
    """The stages for `factor`. With ram_cap_gb (the memory cap in GiB), each stage takes the fullest supersample whose
    peak fits the cap (2, then 1.5, then 1) before the image is refused; `ram_limited` then says a stage was lightened for
    memory. When no supersample fits, the stage keeps its lightest one and peak_ram_gb is above the cap, so the caller's
    memory refusal names the least memory the image needs. Without ram_cap_gb the plan is the one every earlier version
    made."""
    w0, h0 = int(width), int(height)
    cap = None if ram_cap_gb is None else float(ram_cap_gb)
    ram_limited = False
    if factor not in STAGE_FACTORS:
        return Plan(False, factor, (w0, h0), (0, 0), reason='Choose an upscale of 2×, 4×, 6× or 8×.')
    out = (w0 * factor, h0 * factor)
    if min(w0, h0) < MIN_SIDE:
        return Plan(False, factor, (w0, h0), out, reason=f'This image is too small ({w0:,} × {h0:,} px). The shortest side must be at least {MIN_SIDE} px.')
    if w0 * h0 / 1e6 > MAX_INPUT_MP:
        return Plan(False, factor, (w0, h0), out, reason=f'This image is very large ({w0 * h0 / 1e6:.0f} MP). Images up to {MAX_INPUT_MP:.0f} MP are supported.')
    stages, cur = [], (w0, h0)
    for i, f in enumerate(STAGE_FACTORS[factor]):
        f = Fraction(f)
        chosen, too_wide, fitting = None, False, []
        for s in SUPERSAMPLES:
            unit = _pad_unit(f, s)
            pw, ph = _pad_to(cur[0], unit), _pad_to(cur[1], unit)
            rw, rh = int(pw * f * s), int(ph * f * s)
            ow, oh = int(cur[0] * f), int(cur[1] * f)
            rmp, omp = rw * rh / 1e6, ow * oh / 1e6
            
            
            sides = [int(pw * f), int(ph * f)] + ([] if f * s == 4 else [rw, rh])
            if max(sides) > MAX_SIDE:
                too_wide = True
                continue
            if rmp <= render_cap and omp <= output_cap:
                fitting.append(Stage(i, float(f), float(s), cur, (pw, ph), (rw, rh), (ow, oh), round(rmp, 1),
                                     round(stage_minutes(rmp), 1)))
                # the figure peak_ram_gb is made of (the stage's rounded render MP), rounded as it is, so a stage chosen
                # here never fails the caller's memory check, and one that passes it is never lightened
                if cap is None or round(stage_peak(fitting[-1]), 1) <= cap:
                    chosen = fitting[-1]
                    break
        if chosen is None and fitting:
            chosen = fitting[-1]                 # nothing fits the memory cap: the lightest, so the refusal says the least
        elif chosen is not None and fitting and chosen is not fitting[0]:
            ram_limited = True
        if chosen is None:
            ow, oh = int(cur[0] * f), int(cur[1] * f)
            fits = lambda g: w0 * h0 * g * g / 1e6 <= output_cap and max(w0, h0) * g <= MAX_SIDE
            sug = [f'{g}×' for g in sorted(STAGE_FACTORS) if g < factor and fits(g)]
            if too_wide and out[0] * out[1] / 1e6 <= output_cap:
                
                reason = f'{factor}× would make {out[0]:,} × {out[1]:,} px, over the {MAX_SIDE:,} px limit for the longest side.'
            else:
                reason = (f'{factor}× would make a {out[0]:,} × {out[1]:,} px image ({out[0] * out[1] / 1e6:.0f} MP). '
                          f'The largest supported output is about {output_cap:.0f} MP.')
            return Plan(False, factor, (w0, h0), out, stages, reason=reason,
                        suggestions=([f'Choose {sug[-1]} for this image'] if sug else []) + ['Or use a smaller source image'])
        stages.append(chosen)
        cur = chosen.output_size
    minutes = round(sum(s.minutes for s in stages), 1)
    peak = round(max(stage_peak(s) for s in stages), 1)
    return Plan(True, factor, (w0, h0), cur, stages, minutes, peak, ram_limited=ram_limited)


# 5.0.2: SAM fits the card. 5.0.1's SAM3_Detect upsamples all 200 query masks to the
# whole pass input on the card (about 0.37 GiB per input MP), so a protect-on pass with a large input spills into shared GPU
# memory. A stage whose padded input is above SAM_STOCK_MAX_MP (MP) takes the lean SAM node instead (engine/graph_v5t.py,
# node_pack/claude_creative/sam_lean.py): the same masks, with only the kept mask upsampled. Every other stage keeps
# SAM3_Detect. The figure is set by eng:prove's registered ceiling check (P1), as eng:sam-501 registered the rule.
SAM_STOCK_MAX_MP = 33.0
SAM_STOCK_MAX_SOURCE = (
    "eng:prove P1 (5.0.1 and 5.0.2 on an RTX 5090 32 GB, run cd49af7ecbb14917a8a34f4dc78bf808, 26 Nov 2026): at a 36.96 MP "
    "protect-on later-pass input (5600 x 6600) 5.0.1's SAM3_Detect used 26.4 GiB of dedicated GPU memory with no shared "
    "spill and the card not pinned; the lean node used 12.8 GiB at the same input, with the same masks. Registered rule: "
    "floor(0.9 x 36.96) = 33 MP. Before it, S0b (run 9e0e33826f354851aa42e2132ca359cd, 19 Nov 2026): SAM-step demand "
    "13.823 + 0.3695 GiB per padded input MP; a 66.4 MP pass-3 input spilled 9.3 GiB into shared GPU memory, a 16.6 MP one "
    "did not (registered ceiling 21.0 MP, a lower bound, and cap floor(0.9 x 21.0) = 18 MP).")


def sam_lean(width, height):
    """True when a SAM input of width x height px (a stage's padded input, or a protected-area preview's source) is above
    SAM_STOCK_MAX_MP, so the lean SAM node runs in place of SAM3_Detect."""
    return int(width) * int(height) / 1e6 > SAM_STOCK_MAX_MP


# 5.0.2: honest times. 5.0.1's stage minutes (stage_minutes: 5.5 + 0.27 x render MP) had no input or output term, and a
# 6x protect-on image said 80.5 min (Standard: the minutes x engine_options.ETA_STACK, 0.70) and took 114.6: the x4 model
# and the hints cost about 20 s per input MP, the finish and the save about 6 s per output MP. 5.0.2's stage minutes are
# 5.5 + TIME_PER_RENDER_MP x render MP + TIME_PER_INPUT_MP x padded input MP + TIME_PER_OUTPUT_MP x output MP, and never
# below 5.0.1's. The three figures are the smallest upper envelope (an LP, rounded up) of the stage times measured on the
# 5.0.1 engine on 19 Nov 2026 (tests/fixtures/stage_times_5_0_1.json: 19 stages of 11 jobs, Standard and Bolt, 64 GB PCs
# and the 128 GB PC): every one took at most the time said, for its mode's factor, and so did every job's
# stages together. Times only: no stage, size or graph depends on them.
TIME_BASE_MINUTES = 5.5
TIME_PER_RENDER_MP = 0.238
TIME_PER_INPUT_MP = 0.423
TIME_PER_OUTPUT_MP = 0.128


def stage_minutes_502(render_mp, input_mp, output_mp):
    """Planner minutes of one stage (5.0.2): an upper bound of the measured stage times, never below 5.0.1's."""
    return max(stage_minutes(render_mp), TIME_BASE_MINUTES + TIME_PER_RENDER_MP * float(render_mp)
               + TIME_PER_INPUT_MP * float(input_mp) + TIME_PER_OUTPUT_MP * float(output_mp))


def stage_io_minutes(render_mp, input_mp, output_mp):
    """The part of stage_minutes_502 that is input and output work beyond a full-supersample 2x stage of the same render
    (whose input is a 16th and whose output a quarter of its render): the x4 model and hints on a larger input, the finish
    and save on a larger output. Two cards sharing one image share none of it (service/engine_options.plan_io_share); 0 for a
    full-supersample 2x stage."""
    r = float(render_mp)
    return max(0.0, TIME_PER_INPUT_MP * (float(input_mp) - r / 16) + TIME_PER_OUTPUT_MP * (float(output_mp) - r / 4))


def with_times(p):
    """A classic plan with 5.0.2's minutes (stage_minutes_502 per stage, rounded as 5.0.1 rounds; the plan's the sum). Only
    the minutes change, and only for a plan 5.0.1 made (ok); a refusal is returned as it is."""
    if not p.ok:
        return p
    for s in p.stages:
        s.minutes = round(stage_minutes_502(s.render_size[0] * s.render_size[1] / 1e6,
                                            s.padded_size[0] * s.padded_size[1] / 1e6,
                                            s.output_size[0] * s.output_size[1] / 1e6), 1)
    p.minutes = round(sum(s.minutes for s in p.stages), 1)
    return p


def plan_502(width, height, factor, render_cap=RENDER_CAP_MP, output_cap=STAGE_OUTPUT_CAP_MP, ram_cap_gb=None,
             halo_reduction=False):
    """5.0.2's planner (engine design, section 2.1): 5.0.1's plan (plan_501, verbatim) for every image 5.0.1 accepts on this
    computer, lightened for memory or not; otherwise the Large-image engine's plan when that engine is proven for the size on
    this machine class (engine/banded_plan.py); otherwise 5.0.1's own answer, its refusal. With non-default render or output
    caps, or without a memory cap (no machine class), only 5.0.1's plan is made. A classic plan carries 5.0.2's minutes
    (with_times); every other value of it is plan_501's. halo_reduction: the job's Halo Reduction (beta) option, which a
    Large-image plan counts on its last stage (banded_plan.plan_banded halo). v6: a classic plan carries it on its last
    stage too (with_halo: the same stages, the clamp's memory and time added, or withheld where it does not fit; 5.0.2's
    Classic engine kept 5.0.1's finish). When the option alone stops a Large-image plan (tier 3 cannot run it), that
    refusal is the answer, since it names what to change."""
    p = with_times(plan_501(width, height, factor, render_cap, output_cap, ram_cap_gb))
    if ram_cap_gb is None or render_cap != RENDER_CAP_MP or output_cap != STAGE_OUTPUT_CAP_MP:
        return with_halo(p, ram_cap_gb) if halo_reduction else p
    if p.ok and p.peak_ram_gb <= float(ram_cap_gb):
        return with_halo(p, ram_cap_gb) if halo_reduction else p
    from engine import banded_plan
    if not halo_reduction:
        q = banded_plan.plan_banded(width, height, factor, float(ram_cap_gb), classic=p)
        return q if q.ok else p
    q = banded_plan.plan_banded(width, height, factor, float(ram_cap_gb), classic=p, halo=True)
    return q if (q.ok or q.reason == banded_plan.HALO_TIER3_REASON) else p


# v6 Halo Reduction (beta) on the classic executor (node_pack/claude_creative/v4finish_halo.py: the 'edge3f' clamp on
# the LAST pass's whole-image finish). What it adds to that stage, outside plan_501 (which stays 5.0.1's, verbatim): its
# memory on the stage's peak and its time in the stage's minutes. Measured HALO_CLASSIC_MEASURED (see with_halo).
HALO_FIX = 'edge3f'
HALO_CLASSIC_BASE_GB = 0.0625
HALO_CLASSIC_B_PER_OUTPUT_PX = 16.0
HALO_CLASSIC_S_PER_OUTPUT_MP = 3.0


def halo_charge_gb(output_mp):
    """What Halo Reduction (beta) adds to a classic stage's peak, in GiB (with the model's PEAK_MARGIN)."""
    return PEAK_MARGIN * (HALO_CLASSIC_BASE_GB + HALO_CLASSIC_B_PER_OUTPUT_PX * float(output_mp) * 1e6 / 2 ** 30)


def with_halo(p, ram_cap_gb=None, input_width=None):
    """Halo Reduction (beta) on a classic plan 5.0.1 made (p, ok and within the cap): its last stage runs the clamp. It
    carries halo_fix 'edge3f' and the stage's dehalo_f (the clamp's f: output px per original px, the stage's factor times
    its input width over the job's), the clamp's memory on that stage's peak (halo_charge_gb) and its time in the stage's
    minutes (HALO_CLASSIC_S_PER_OUTPUT_MP). The stages, supersamples and sizes are p's: the option never lightens a render.
    Where the last stage with the clamp would be over the cap, the plan runs without it (halo_withheld_gb: that peak, which
    the image's note names), so admission and the largest output are the same with the option on and off.
    A refused or empty plan is returned as it is."""
    if not p.ok or not p.stages or getattr(p, 'engine', 'classic') != 'classic':
        return p
    last = p.stages[-1]
    out_mp = last.output_size[0] * last.output_size[1] / 1e6
    peak = stage_peak(last) + (speed_term_gb(out_mp) if last.speed else 0.0) + halo_charge_gb(out_mp)
    if ram_cap_gb is not None and round(peak, 1) > float(ram_cap_gb):
        p.halo_withheld_gb = round(peak, 1)
        return p
    w0 = int(input_width) if input_width else int(p.input_size[0])
    last.dehalo_f = float(last.factor) * int(last.input_size[0]) / w0
    last.minutes = round(last.minutes + HALO_CLASSIC_S_PER_OUTPUT_MP * out_mp / 60.0, 1)
    p.minutes = round(sum(s.minutes for s in p.stages), 1)
    p.peak_ram_gb = round(max(p.peak_ram_gb, peak), 1)
    p.halo_fix = HALO_FIX
    return p


def mark_speed(p, ram_cap_gb=None):
    """v6's speed port on a plan 5.0.1 made: each stage gets `speed` True when its peak with speed_term_gb still fits the
    cap (the same rounding as peak_ram_gb), else False, and peak_ram_gb counts the term on the stages marked True. The
    stages, supersamples and sizes are plan_501's: the port costs time when it does not fit, never pixels. A stage that
    runs Halo Reduction (beta) (dehalo_f) is marked False: the threaded finish has no Halo Reduction path
    (engine_options.speed_port_for 'halo'); its peak keeps the clamp's charge."""
    if not p.ok:
        return p
    cap = None if ram_cap_gb is None else float(ram_cap_gb)
    mp = lambda s: s.output_size[0] * s.output_size[1] / 1e6
    for s in p.stages:
        with_port = stage_peak(s) + speed_term_gb(mp(s))
        s.speed = (cap is None or round(with_port, 1) <= cap) and s.dehalo_f is None
    p.peak_ram_gb = round(max(stage_peak(s) + (speed_term_gb(mp(s)) if s.speed else 0.0)
                              + (halo_charge_gb(mp(s)) if s.dehalo_f is not None else 0.0) for s in p.stages), 1)
    return p


def plan(width, height, factor, render_cap=RENDER_CAP_MP, output_cap=STAGE_OUTPUT_CAP_MP, ram_cap_gb=None,
         halo_reduction=False, speed_port=False, mode='standard', replace=False, fuller=None):
    """v6's planner: 5.0.2's (plan_502: plan_501 for every image 5.0.1 accepts on this computer, else the Large-image
    engine's plan, else 5.0.1's refusal). replace (engine_options.bes_every_plan_on: off until v6's proof): the Large-image
    engine runs the plan 5.0.1 makes, in the job's run mode, or the classic executor does and the plan says why
    (engine/executor.py). fuller (engine_options.fuller_plan_on; None: the executor's own switch): with replace, the
    Large-image engine's own plan where it is fuller than 5.0.1's. speed_port (engine_options.speed_port_on): mark_speed on a
    classic plan. The speed port never runs on a Large-image pass, whose finish is CUFinishBanded with its own processes
   . v6b:engine-fix: with halo_reduction and REPLACE off, a classic plan whose last pass
    has no room for the clamp runs on the Large-image engine with its own stages and the clamp where that fits
    (executor.halo_route, Redux only: `mode`), so a computer with more memory never loses the option a smaller one gets on
    the Large-image engine; otherwise it runs without it, as before."""
    p = plan_502(width, height, factor, render_cap, output_cap, ram_cap_gb, halo_reduction)
    if replace and ram_cap_gb is not None and render_cap == RENDER_CAP_MP and output_cap == STAGE_OUTPUT_CAP_MP:
        from engine import executor
        p = executor.replace(p, float(ram_cap_gb), mode, halo_reduction, fuller=fuller)
    elif (halo_reduction and ram_cap_gb is not None and render_cap == RENDER_CAP_MP and output_cap == STAGE_OUTPUT_CAP_MP
          and getattr(p, 'halo_withheld_gb', None) is not None):
        from engine import executor
        p = executor.halo_route(p, float(ram_cap_gb), mode)
    if speed_port and p.ok and getattr(p, 'engine', 'classic') == 'classic':
        mark_speed(p, ram_cap_gb)
    return p
