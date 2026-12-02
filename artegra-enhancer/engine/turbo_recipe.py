"""Turbo recipe (v6; recipe P2): Bolt's graph with ByteDance's Hyper-SDXL 8-step (non-CFG)
LoRA at strength 1.0, no PAG, SamplerCustom at cfg 1 with euler and sgm_uniform timesteps, 4 executed steps in each of the two
passes, and the ControlNet windows on the 4-step grid. Everything else is Bolt's, at supersample 2, one 2x stage.

v6's third mode (a faster recipe never
replaces the default, it is its own selectable mode). The service offers it only while service/engine_options.turbo_proven()
is true: TURBO_PROVEN with its gate's rows PT1-PT6 passed (engine/proof_gates.py), or CU_TURBO=1 in a developer build for
those proof runs. Until then /health says `turbo.available` false ("not proven"), an API request is refused with "Turbo is not
available in this build.". Setup downloads the LoRA with Redux's and Bolt's files (models.manifest.json, its entry
'hyper-sdxl-8steps'), so TURBO_PROVEN's flip needs no new file. The size (the full
setting, proven) is the amended spec's (TESTED_SIZE, RENDER_CAP_MP, MEMORY_TERM_GB). Standard (Redux) and Bolt never read this module; the service runs it on the
classic executor only (the Large-image engine has no Turbo graph: engine/executor.py 'mode')."""
import json
import math

import numpy as np

from engine import fast_recipe, graph_v5t, planner, schedule

LORA = {'file': 'Hyper-SDXL-8steps-lora.safetensors', 'bytes': 787359648, 'strength': 1.0,
        'sha256': 'ca689190e8c46038550384b5675488526cfe5a40d35f82b27acb75c100f417c1',
        'source': 'ByteDance/Hyper-SD revision bc08d970a87c74c71209491d64e3525845698863',
        'url': 'https://huggingface.co/ByteDance/Hyper-SD/resolve/bc08d970a87c74c71209491d64e3525845698863/'
               'Hyper-SDXL-8steps-lora.safetensors',
        'license_file': 'licenses/models/hyper-sdxl-8steps.txt'}
STEPS, CFG, SAMPLER, SCHEDULER = 4, 1.0, 'euler', 'sgm_uniform'
DENOISE = {'Default': {'creative': 0.57, 'structure': 0.50}, 'Light': {'creative': 0.30, 'structure': 0.44}}
TOTALS = {'Default': {'creative': 7, 'structure': 8}, 'Light': {'creative': 13, 'structure': 9}}
CN_ACTIVE = {'creative_tile': 2, 'structure_line': 3, 'structure_tile': 4}
LOOKS = ('Default',)               # ('Light', 'Default') only after proof PT3
MAX_FACTOR = 2
MIN_SUPERSAMPLE = 2                # a stage the planner gives s < 2 is refused (invented objects were measured at s 1)
# Turbo's own size and memory (the full setting, proven, 2800 x 3500 at 2x at supersample 2 on a 64 GB PC). TURBO_PROVEN's flip
# changes only constants, so these are in the tree before Turbo's rows run, dormant while Turbo is off:
# - the tested area: a padded input of PROVEN_MAX_PADDED_PX (2800 x 3500 and 3500 x 2800; proof PT4). Above it Turbo refuses
#   in plain words naming the tested size, on every computer (REFUSALS 'proven_size'), so more memory never loses it;
# - Turbo's render cap, RENDER_CAP_MP: that area's supersample-2 render at 2x, 156.8 MP, the largest render any measured classic
#   job reached (planner.stage_peak_gb was fitted on renders of 67 to 157 MP). Redux and Bolt keep planner.RENDER_CAP_MP, 150;
# - Turbo's memory term: its stage peak is the classic model's (Bolt's: the model follows Bolt, the heaviest mode) less
#   MEMORY_TERM_GB, the smaller of the two measured gaps (job f7090c3b, the prompt's peak commit: S4, a 67.1 MP render,
#   Turbo 42,042 MiB against Bolt's 44,478 in the same job; S1, 122.5 MP, 47,442 against 51,754), rounded down, never the
#   larger one. It applies at every render size, so a 32 GB PC is not refused 1920 x 1080 at 2x on Bolt's
#   figure (MEMORY_TERM_FROM_RENDER_MP 0). The amendment's route A started it at a 67.1 MP render: no Turbo peak was measured
#   below that, and small jobs measured above the classic model there (service/engine_options.SMALL_JOB_PEAK_GB). PT4 (the
#   64 GB class) and PT5 (the 32 GB and 48 GB emulations) prove the planned bound; nothing beyond it until a row measures more.
TESTED_SIZE = (2800, 3500)
PROVEN_MAX_PADDED_PX = TESTED_SIZE[0] * TESTED_SIZE[1]        # 9,800,000 px (3500 x 2188's 7,658,000 before PT4's change)
RENDER_CAP_MP = PROVEN_MAX_PADDED_PX * (MAX_FACTOR * MIN_SUPERSAMPLE) ** 2 / 1e6    # 156.8
MEMORY_MEASURED_MIB = {'S4': (44478, 42042), 'S1': (51754, 47442)}     # (Bolt, Turbo): the prompt's peak commit, f7090c3b
MEMORY_TERM_GB = math.floor(min(b - t for b, t in MEMORY_MEASURED_MIB.values()) / 1024 * 100) / 100   # 2,436 MiB: 2.37 GiB
MEMORY_TERM_FROM_RENDER_MP = 0.0       # the render (MP) from which the term applies: every render (route A's was 67.1)
# Turbo transforms Bolt's own stage graph (fast_recipe R-own, 5.0.1's): any other Bolt recipe is not the graph it was proven on
BOLT_RECIPE = ('H8-e8-s25-c5-p3-k+so16+stk', '1')
# Turbo's time as a share of Bolt's measured time: 0.54 was measured on the base build with the speed port;
# on the product's base without it the spec's paper figure is 0.66, which the service uses (said as not measured) until PT1
# measures the product's own time
OF_BOLT = 0.66

RECIPE = {
    'name': 'H8C1-e4-s100-c1',
    'version': '1',
    'proof': 'the product proofs PT1 and PT2 are owed',
    'base': 'fast_recipe R-own',
    'eta_factor': round(0.37 * 0.66, 3),     # Bolt's factor x 0.66 on the base without the speed port (paper, until PT1)
    'eta_factor_speed_port': 0.54,           # x Bolt's measured time with the speed port (base build, S4 0.541, S1 0.529)
    'models': {'loras': [LORA['file']]},
    'lora': LORA, 'steps': STEPS, 'cfg': CFG, 'pag': False, 'sampler': SAMPLER, 'scheduler': SCHEDULER,
    'cn_active': dict(CN_ACTIVE), 'looks': LOOKS, 'max_factor': MAX_FACTOR, 'min_supersample': MIN_SUPERSAMPLE,
    'speed_stack': True, 'split_ok': False,
}

REFUSALS = {
    'not_proven': 'Turbo is not available in this build.',
    'look': 'Turbo works at Default only. Choose Default, or use Bolt or Redux for this Look.',
    'scale': 'Turbo upscales 2× only. Use Redux for larger sizes.',
    'size': (f'Turbo has been tested on images up to {TESTED_SIZE[0]} × {TESTED_SIZE[1]} px (about '
             f'{PROVEN_MAX_PADDED_PX / 1e6:.1f} MP). Use Redux for larger images.'),
    'proven_size': (f'Turbo has been tested on images up to {TESTED_SIZE[0]} × {TESTED_SIZE[1]} px (about '
                    f'{PROVEN_MAX_PADDED_PX / 1e6:.1f} MP). Use Redux for larger images.'),
    'files_missing': "Turbo's model file is missing or damaged. Open Setup to download it again.",
}


class TurboRefused(ValueError):
    """Turbo cannot make this request; `reason` is a REFUSALS key."""
    def __init__(self, reason):
        super().__init__(REFUSALS[reason])
        self.reason = reason


def executed(look, role):
    """The 4 executed steps of one pass: ComfyUI's sgm_uniform for SDXL (timesteps linspace(999, 0, total + 1)[:-1] in float32,
    sigma by log-sigma interpolation, 0 appended) over int(4 / denoise) steps, the last 4 of them."""
    d = DENOISE[look][role]
    total = int(STEPS / d)
    if total != TOTALS[look][role]:
        raise ValueError(f'Turbo schedule: {look} {role} gives {total} steps, not {TOTALS[look][role]}')
    ts = [float(t) for t in np.linspace(999.0, 0.0, total + 1, dtype=np.float32)[:-1]]
    sig = [schedule.sigma_t(t) for t in ts] + [0.0]
    return {'denoise': d, 'total': total, 'timesteps': [round(t, 3) for t in ts[-STEPS:]],
            'sigmas': [round(s, 5) for s in sig[-(STEPS + 1):]], 'evals': sig[-(STEPS + 1):-1]}


def end_for_k(evals, k):
    """ControlNet end_percent so that exactly the first k of the executed sigmas are active (schedule.end_mid's bisection)."""
    if k >= len(evals):
        return 1.0
    target = math.sqrt(evals[k - 1] * evals[k])
    lo, hi = 0.0, 1.0
    for _ in range(60):
        m = (lo + hi) / 2
        if schedule.p2s(m) > target:
            lo = m
        else:
            hi = m
    return round(hi, 4)


def active(evals, end):
    """How many executed sigmas a ControlNet ending at `end` is active for."""
    s_end = schedule.p2s(end)
    return sum(1 for s in evals if s >= s_end)


def _nid(g):
    return str(max(int(k) for k in g) + 1)


def transform(bolt_graph, info, look='Default'):
    """Bolt's stage graph -> Turbo's (exactly the trial's transform for P2). Returns (graph, sidecar)."""
    g = json.loads(json.dumps(bolt_graph))
    find = lambda cls, **want: [k for k, n in g.items() if n['class_type'] == cls
                                and all(n['inputs'].get(a) == b for a, b in want.items())]
    lo, pag, spot = find('LoraLoaderModelOnly'), find('PerturbedAttentionGuidance'), find('ClaudeSpotTiles')
    ck = find('CheckpointLoaderSimple', ckpt_name=graph_v5t.MODELS['ckpt'])
    if not (len(lo) == len(pag) == len(spot) == len(ck) == 1):
        raise ValueError("Turbo: the graph is not one of Bolt's stage graphs")
    lo, pag, spot, ck = lo[0], pag[0], spot[0], ck[0]
    if (g[lo]['inputs']['lora_name'] != fast_recipe.LORA['file'] or g[pag]['inputs']['model'] != [lo, 0]
            or g[spot]['inputs']['model'] != [pag, 0]):
        raise ValueError("Turbo: the graph is not one of Bolt's stage graphs")
    g[lo]['inputs']['lora_name'] = LORA['file']
    g[lo]['inputs']['strength_model'] = float(LORA['strength'])
    del g[pag]
    g[spot]['inputs']['model'] = [lo, 0]
    sel = _nid(g)
    g[sel] = {'class_type': 'KSamplerSelect', 'inputs': {'sampler_name': SAMPLER}}
    out = {'recipe': RECIPE['name'], 'version': RECIPE['version'], 'look': look,
           'lora': {k: LORA[k] for k in ('file', 'bytes', 'sha256', 'strength')}, 'cfg': CFG, 'pag': False,
           'sampler': SAMPLER, 'scheduler': SCHEDULER, 'steps': STEPS, 'passes': {}}
    for role, kid in (('creative', info['samplers']['detail']), ('structure', info['samplers']['structure'])):
        k = g[kid]['inputs']
        if g[kid]['class_type'] != 'KSampler' or k['steps'] != fast_recipe.STEPS or k['cfg'] != fast_recipe.CFG:
            raise ValueError("Turbo: the graph's samplers are not Bolt's")
        e = executed(look, role)
        bs = _nid(g)
        g[bs] = {'class_type': 'BasicScheduler', 'inputs': {'model': [ck, 0], 'scheduler': SCHEDULER, 'steps': STEPS,
                                                             'denoise': e['denoise']}}
        g[kid] = {'class_type': 'SamplerCustom', 'inputs': {'model': k['model'], 'add_noise': True, 'noise_seed': k['seed'],
                                                             'cfg': float(CFG), 'positive': k['positive'],
                                                             'negative': k['negative'], 'sampler': [sel, 0], 'sigmas': [bs, 0],
                                                             'latent_image': k['latent_image']}}
        top = k['positive'][0]
        if g[top]['class_type'] != 'ControlNetApplyAdvanced':
            raise ValueError("Turbo: the graph's ControlNets are not Bolt's")
        if role == 'creative':
            end = end_for_k(e['evals'], CN_ACTIVE['creative_tile'])
            g[top]['inputs']['end_percent'] = end
            cns = {'tile': {'node': top, 'end_percent': end, 'active': active(e['evals'], end)}}
        else:
            tile = g[top]['inputs']['positive'][0]
            if g[tile]['class_type'] != 'ControlNetApplyAdvanced' or g[tile]['inputs']['end_percent'] != 1.0:
                raise ValueError("Turbo: the graph's ControlNets are not Bolt's")
            end = end_for_k(e['evals'], CN_ACTIVE['structure_line'])
            g[top]['inputs']['end_percent'] = end
            cns = {'tile': {'node': tile, 'end_percent': 1.0, 'active': STEPS},
                   'line': {'node': top, 'end_percent': end, 'active': active(e['evals'], end)}}
        out['passes'][role] = {'denoise': e['denoise'], 'total': e['total'], 'timesteps': e['timesteps'],
                               'sigmas': e['sigmas'], 'controlnets': cns}
    if any(n['class_type'] in ('KSampler', 'PerturbedAttentionGuidance') for n in g.values()):
        raise ValueError('Turbo: a KSampler or PAG node is left')
    return g, out


def stage_peak_gb(render_mp, output_mp, input_mp):
    """Upper bound of a Turbo stage's peak committed memory in GiB: the classic model's (planner.stage_peak_gb) less
    MEMORY_TERM_GB for a render of MEMORY_TERM_FROM_RENDER_MP or more."""
    peak = planner.stage_peak_gb(render_mp, output_mp, input_mp)
    return peak - MEMORY_TERM_GB if float(render_mp) >= MEMORY_TERM_FROM_RENDER_MP else peak


def stage_peak(stage):
    """stage_peak_gb of a planner.Stage, read as planner.stage_peak reads it (its rounded render MP, output, padded input)."""
    return stage_peak_gb(stage.render_mp, stage.output_size[0] * stage.output_size[1] / 1e6,
                         stage.padded_size[0] * stage.padded_size[1] / 1e6)


def plan(width, height, factor=MAX_FACTOR, ram_cap_gb=None, halo_reduction=False, speed_port=False):
    """Turbo's own plan of an image (a planner.Plan), never the one Redux or Bolt gets: one 2x stage at supersample 2 within
    Turbo's render cap (planner.plan_501 with RENDER_CAP_MP, with 5.0.2's minutes, planner.with_times), its peak by
    stage_peak. It never takes a lighter supersample for memory: a stage over ram_cap_gb keeps its supersample, with
    peak_ram_gb above the cap, so the caller refuses it for memory with that figure (ram_limited is never set). An image above
    the render cap gets plan_501's lighter stage, which refusal() refuses with the tested size. The planner's own refusals
    (too small, input over 80 MP, an output over its caps or sides) are its own. halo_reduction (Halo Reduction (beta), only
    while it may run on Turbo): the clamp on the stage's finish, planner.with_halo's rule on Turbo's peak. speed_port: each
    stage's `speed`, planner.mark_speed's rule on Turbo's peak. Any scale but 2x is the planner's plan (the caller refuses
    'scale')."""
    if int(factor) != MAX_FACTOR:
        return planner.plan(width, height, factor, ram_cap_gb=ram_cap_gb)
    p = planner.with_times(planner.plan_501(width, height, int(factor), render_cap=RENDER_CAP_MP))
    if not p.ok:
        return p
    p.peak_ram_gb = round(max(stage_peak(s) for s in p.stages), 1)
    cap = None if ram_cap_gb is None else float(ram_cap_gb)
    if halo_reduction:
        _with_halo(p, cap)
    if speed_port:
        _mark_speed(p, cap)
    return p


def _out_mp(stage):
    return stage.output_size[0] * stage.output_size[1] / 1e6


def _with_halo(p, cap):
    """planner.with_halo on a Turbo plan: the last stage runs the clamp (dehalo_f, halo_fix, its memory and time) where its
    peak with the clamp's charge fits the cap; else the plan runs without it (halo_withheld_gb: that peak)."""
    last = p.stages[-1]
    peak = stage_peak(last) + planner.halo_charge_gb(_out_mp(last))
    if cap is not None and round(peak, 1) > cap:
        p.halo_withheld_gb = round(peak, 1)
        return p
    last.dehalo_f = float(last.factor) * int(last.input_size[0]) / int(p.input_size[0])
    last.minutes = round(last.minutes + planner.HALO_CLASSIC_S_PER_OUTPUT_MP * _out_mp(last) / 60.0, 1)
    p.minutes = round(sum(s.minutes for s in p.stages), 1)
    p.peak_ram_gb = round(max(p.peak_ram_gb, peak), 1)
    p.halo_fix = planner.HALO_FIX
    return p


def _mark_speed(p, cap):
    """planner.mark_speed on a Turbo plan: `speed` True where the stage's peak with the speed port's term fits the cap (never
    on a stage with the clamp), and peak_ram_gb counting the term and the clamp where they run."""
    for s in p.stages:
        s.speed = (cap is None or round(stage_peak(s) + planner.speed_term_gb(_out_mp(s)), 1) <= cap) and s.dehalo_f is None
    p.peak_ram_gb = round(max(stage_peak(s) + (planner.speed_term_gb(_out_mp(s)) if s.speed else 0.0)
                              + (planner.halo_charge_gb(_out_mp(s)) if s.dehalo_f is not None else 0.0)
                              for s in p.stages), 1)
    return p


def refusal(look, factor, plan=None):
    """The REFUSALS key for a request Turbo cannot make (before its proof the caller refuses 'not_proven' first), else
    None. plan: the image's plan at this scale (a planner.Plan or its dict): a stage below supersample 2, or a second stage,
    is refused ('size': with Turbo's own plan, an image above the render cap); so is a padded input above the tested area
    ('proven_size')."""
    if look not in LOOKS:
        return 'look'
    if int(factor) > MAX_FACTOR:
        return 'scale'
    if plan is not None:
        stages = plan.get('stages') if isinstance(plan, dict) else getattr(plan, 'stages', None)
        stages = list(stages or [])
        get = lambda st, key: st.get(key) if isinstance(st, dict) else getattr(st, key)
        if len(stages) != 1 or float(get(stages[0], 'supersample')) < MIN_SUPERSAMPLE:
            return 'size'
        pw, ph = get(stages[0], 'padded_size')
        if int(pw) * int(ph) > PROVEN_MAX_PADDED_PX:
            return 'proven_size'
    return None


def build(input_name, w, h, params, prefix, f=2, s=2, live_preview=None, look='Default'):
    """Turbo's stage graph for one 2x stage: Bolt's (fast_recipe.build) then transform. (graph, info); info['turbo'] holds
    the sidecar fields of the Turbo recipe and info['fast'] is dropped. TurboRefused for a Look, scale or supersample the
    recipe does not run."""
    if look not in LOOKS:
        raise TurboRefused('look')
    if f != 2:
        raise TurboRefused('scale')
    if float(s) < MIN_SUPERSAMPLE:
        raise TurboRefused('size')
    g, info = fast_recipe.build(input_name, w, h, params, prefix, f=f, s=s, live_preview=live_preview)
    g, side = transform(g, info, look)
    info = dict(info, turbo=side)
    info.pop('fast', None)
    return g, info


def describe():
    """What the service says about the recipe (no files are read here)."""
    return {'recipe': RECIPE['name'], 'version': RECIPE['version'], 'looks': list(LOOKS), 'max_factor': MAX_FACTOR,
            'min_supersample': MIN_SUPERSAMPLE, 'split': bool(RECIPE['split_ok']),
            'lora': {k: LORA[k] for k in ('file', 'bytes', 'sha256', 'strength')}}
