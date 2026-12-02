"""Halo Reduction (beta) on the classic executor (v6): ClaudeV4Finish's `dehalo` 'edge3f' (with `anchor` and `anchor_factor`
for a later pass) runs node_pack/claude_creative/v4finish_halo.py, which must make exactly the finish the oracle
makes: tests/fixtures/halo2_v4finish_08a5fc28.py (the frozen oracle, sha256 pinned in tests/worker/test_halo_reduction.py),
v4_finish(..., dehalo='edge3f'). Written with the module (not before it), and shown red without it: 30 errors
.

- the module's clamp functions are the oracle's, statement for statement (its development dumps dropped), with the oracle's
  parameters, and they give the oracle's values at f 1.5, 2, 4, 6 and 8 on cards whose rims they remove;
- the node with the option on equals the oracle's finish through to_u8, the shadow toe and the stage crop, 0 differing
  values, in every option case of gate G2 for a first pass, in the anchor's cases for a later pass (f 4), and at the
  finish level for a first pass at stage factor 1.5 and later passes at f 6 (stage factor 1.5) and f 8;
- both executors give the same pixels with the option on: the classic node equals the Large-image engine's banded finish
  (CUFinishBanded's BXF) on the same pass;
- with the option off (absent, or dehalo 'off') the node's output is 5.0.1's finish, bit for bit, and the halo module is
  never imported;
- the node refuses values outside the option's set in plain words (and never with the threaded finish);
- the rims read lower: on the halo tools' metric (CU_HALO_TOOLS) and on a plain overshoot measure of the known edges.
Synthetic scenes and sizes only. Skipped where torch or scipy is not installed:
    python -B -m unittest tests.worker.test_halo_classic   (artegra-enhancer; CU_HALO_TOOLS=<the tools> for the metric)"""
import ast
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HAVE = all(importlib.util.find_spec(m) is not None for m in ('torch', 'scipy'))
ROOT = Path(__file__).resolve().parents[2]
HALO_MODULE = ROOT / 'node_pack' / 'claude_creative' / 'v4finish_halo.py'
ORACLE = ROOT / 'tests' / 'fixtures' / 'halo2_v4finish_08a5fc28.py'
HALO_TOOLS = os.environ.get('CU_HALO_TOOLS')
COPIED = ('DEHALO', '_orient', 'LINE_BINS,LINE_HALF', '_line_weights', '_line_neff', '_line_mean', 'geometry_edges', '_gpool',
          'DEHALO3', 'DEHALO3_GUARDS', 'DEHALO3_GUARD', '_src_index', '_bilinear_rows', '_clamp_geometry', '_clamp_channel',
          'edge_profile_clamp3', '_final_clamp3')


def H():
    from tests.worker import test_halo_reduction as HR
    return HR


def classic():
    from tools.proof import classic as C
    return C.load(ROOT)


def halo_module():
    classic()
    return importlib.import_module('cu_proof_classic.v4finish_halo')


def top_level(path):
    """{name: the statement's source without development-dump lines} of a module's top-level defs and assignments."""
    src = Path(path).read_text(encoding='utf8').replace('\r\n', '\n')
    lines = src.split('\n')
    out = {}
    for n in ast.parse(src).body:
        if isinstance(n, ast.FunctionDef):
            name = n.name
        elif isinstance(n, ast.Assign):
            t = n.targets[0]
            name = t.id if isinstance(t, ast.Name) else ','.join(e.id for e in getattr(t, 'elts', []))
        else:
            continue
        seg = '\n'.join(lines[n.lineno - 1:n.end_lineno])
        out[name] = '\n'.join(x for x in seg.split('\n') if '_dump(' not in x)
    return out


def node_chain(ins, opts, out_size, dehalo=None, anchor=True, threads=None):
    """The classic pack's own ClaudeV4Finish (the node, on IMAGE and MASK tensors) -> ClaudeShadowToe's function -> SaveImage
    (8 bits) -> the stage crop: what a classic pass writes. dehalo None: the input is not given (5.0.1's graph)."""
    import torch
    G2, U8 = H().gate_g2(), H().U8
    pre, cr, st, it, pm, rm, an, factor = ins
    T = lambda a: torch.from_numpy(np.ascontiguousarray(U8[a][..., :3]))[None]
    kw = dict(quantize_8bit=True, keep_blacks=opts['keep_blacks'], clamp=opts['clamp'], lf=opts['lf'],
              glow='none' if opts.get('glow') in (None, 'none') else opts['glow'],
              fin_b0_hi=2.4 if opts['fin_b0_hi'] is None else float(opts['fin_b0_hi']),
              island_after_lf=bool(opts['island_after_lf']))
    if opts.get('protect'):
        kw['protect'] = torch.from_numpy(np.ascontiguousarray(pm, np.float32))[None]
        if opts.get('release'):
            kw['release'] = torch.from_numpy(np.ascontiguousarray(rm, np.float32))[None]
    if threads is not None:
        kw['threads'] = threads
    if dehalo is not None:
        kw['dehalo'] = dehalo
        if anchor and an is not None:
            kw['anchor'] = T(an)
            kw['anchor_factor'] = float(factor)
    (o,) = classic().nodes.ClaudeV4Finish().run(T(cr), T(st), T(it), T(pre), opts['smooth'][0], opts['smooth'][1], 12, 4.0,
                                                opts['islands'], opts['chroma_clamp'], **kw)
    u8 = np.clip(np.round(o[0].numpy() * 255), 0, 255).astype(np.uint8)
    toe = G2.classic_function('shadow_toe_u8')
    saved = np.clip(255. * (toe(u8, *G2.TOE).astype(np.float32) / 255.0), 0, 255).astype(np.uint8)
    ow, oh = out_size
    return np.ascontiguousarray(saved[:oh, :ow])


def later_scene(h, w, stage_f, anchor_f, seed):
    """G2's scene at `stage_f` as a later pass whose original is the pre at w * stage_f / anchor_f px wide, and the anchor
    that original upsampled back to the pre's frame (Pillow's bilinear, as the service makes it)."""
    from PIL import Image
    pre, cr, st, it, pm, rm = H().gate_g2().scene(h, w, stage_f, seed=seed)
    ow = int(round(w * stage_f / anchor_f))
    oh = int(round(h * ow / w))
    orig = np.asarray(Image.fromarray(pre).resize((ow, oh), Image.BILINEAR))
    anchor = np.asarray(Image.fromarray(orig).resize((w, h), Image.BILINEAR))
    return pre, cr, st, it, pm, rm, anchor, stage_f * w / orig.shape[1]


@unittest.skipUnless(HAVE, 'torch and scipy are not installed here (run on the worker runtime)')
class TheModuleIsTheOracles(unittest.TestCase):
    def test_the_copied_clamp_is_the_oracles_statement_for_statement(self):
        mine, theirs = top_level(HALO_MODULE), top_level(ORACLE)
        for name in COPIED:
            self.assertIn(name, mine, name)
            self.assertEqual(mine[name], theirs[name], name)
        M = halo_module()
        self.assertEqual(M.PORTED_FROM, '08a5fc28 node_pack/claude_creative/v4finish.py')
        self.assertEqual(M.MODE, 'edge3f')
        self.assertEqual(M.DEHALO3_GUARD, {'first': 'fringe', 'later': 'fringe'})
        self.assertIs(M.V, classic().v4finish)                         # every other step is 5.0.1's own v4finish.py
        for name in ('fin_core', 'fin_post', 'finish', 'csc_sky', 'chroma_hc2', 'chroma_mm', 'lf_hyb', 'lf_hyb_min'):
            self.assertNotIn(name, mine, name)                         # not copied: called from 5.0.1's module

    def test_the_post_and_finish_are_5_0_1s_with_the_two_clamps_added(self):
        """post_halo is the oracle's post on its 'r3' branch (5.0.1's post plus the clamp after keep_blacks), and
        v4_finish_halo the oracle's v4_finish on the 'edge3f' path: the same statements as 5.0.1's, in 5.0.1's order."""
        def stmts(path, name):
            tree = ast.parse(Path(path).read_text(encoding='utf8'))
            fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
            body = fn.body[1:] if isinstance(fn.body[0], ast.Expr) and isinstance(fn.body[0].value, ast.Constant) else fn.body
            return [ast.unparse(n) for n in body]
        v501 = ROOT / 'node_pack' / 'claude_creative' / 'v4finish.py'
        post501, posth = stmts(v501, 'post'), stmts(HALO_MODULE, 'post_halo')
        self.assertEqual(posth[:len(post501) - 1], post501[:-1])        # 5.0.1's statements first, unchanged
        self.assertEqual(posth[-1], post501[-1].replace('fin_post(', 'V.fin_post('))     # and 5.0.1's last one
        self.assertEqual(len(posth), len(post501) + 1)                  # the one added: the clamp after keep_blacks
        self.assertIn('edge_profile_clamp3(Y2, dehalo[0], dehalo[1], Ysrc=dehalo[2], guard=dehalo[4])', posth[-2])

    def test_the_clamp_gives_the_oracles_values_at_every_factor(self):
        HR, M = H(), halo_module()
        O = HR.oracle()
        from PIL import Image
        for h0, w0, stage_f, later in ((576, 192, 2, None), (576, 192, 1.5, None), (288, 64, 2, 2), (192, 48, 1.5, 4),
                                       (180, 24, 2, 4)):
            with self.subTest(stage_f=stage_f, later=later):
                orig = HR.card(h0, w0, 3)
                src8 = orig if not later else np.asarray(Image.fromarray(orig).resize(
                    (int(round(w0 * later)), int(round(h0 * later))), Image.BILINEAR))
                Hh, Ww = int(round(src8.shape[0] * stage_f)), int(round(src8.shape[1] * stage_f))
                S = HR.U8[src8]
                f = Hh / h0 if later else Hh / S.shape[0]
                Yref, Ys = HR.up_luma(S, Hh, Ww), O.luma(S).astype(np.float32)
                out = HR.rendered(src8, Hh, Ww, 3)
                Y2 = O.luma(out).astype(np.float32)
                want = O.edge_profile_clamp3(Y2, Yref, f, Ysrc=Ys, guard='fringe')
                got = M.edge_profile_clamp3(Y2, Yref, f, Ysrc=Ys, guard='fringe')
                self.assertEqual(int(np.count_nonzero(HR.bits(got) != HR.bits(want))), 0)
                self.assertGreater(int(np.count_nonzero(HR.bits(want) != HR.bits(Y2))), 0)
                dY = (want - Y2).astype(np.float32)
                ref = (Yref, f, Ys, S, 'fringe')
                wf, gf = O._final_clamp3(out, ref, dY), M._final_clamp3(out, ref, dY)
                self.assertEqual(int(np.count_nonzero(HR.bits(gf) != HR.bits(wf))), 0)


H0, W0 = 264, 300
SIZE = (2 * W0 - 3, 2 * H0 - 5)


@unittest.skipUnless(HAVE, 'torch and scipy are not installed here (run on the worker runtime)')
class TheNodeWithTheOption(unittest.TestCase):
    def test_on_equals_round_2s_finish_in_every_option_case_first_pass_and_later_pass(self):
        HR = H()
        G2 = HR.gate_g2()
        for later in (False, True):
            ins = HR.scene(H0, W0, 11, later)
            for name, opts in G2.CASES.items():
                if later and name not in ('v4f', 'v4f-protect-release', 'lead', 'no-clamp-glow'):
                    continue
                with self.subTest(later=later, case=name):
                    want = HR.oracle_chain(*ins[:6], opts, SIZE, anchor=ins[6], anchor_factor=ins[7])
                    got = node_chain(ins, opts, SIZE, dehalo='edge3f')
                    self.assertEqual(int(np.count_nonzero(got != want)), 0)
                    off = G2.classic_chain(*ins[:6], opts, SIZE)
                    self.assertGreater(int(np.count_nonzero(want != off)), 0)       # the option changes pixels

    def test_on_at_the_finish_level_for_stage_factor_1_5_and_later_passes_at_6x_and_8x(self):
        HR = H()
        G2 = HR.gate_g2()
        opts = G2.CASES['v4f-protect-release']
        for label, ins, f in (('first 1.5', HR.gate_g2().scene(H0, W0, 1.5, seed=14) + (None, None), 1.5),
                              ('later 6x', later_scene(H0, W0, 1.5, 6.0, 15), 1.5),
                              ('later 8x', later_scene(H0, W0, 2, 8.0, 16), 2)):
            with self.subTest(label):
                if ins[7] is not None:
                    self.assertEqual(ins[7], 6.0 if '6x' in label else 8.0)
                size = (int(round(W0 * f)) - 3, int(round(H0 * f)) - 5)
                want = HR.oracle_chain(*ins[:6], opts, size, anchor=ins[6], anchor_factor=ins[7])
                got = node_chain(ins, opts, size, dehalo='edge3f')
                self.assertEqual(int(np.count_nonzero(got != want)), 0)
                self.assertGreater(int(np.count_nonzero(want != G2.classic_chain(*ins[:6], opts, size))), 0)

    def test_both_executors_give_the_same_pixels(self):
        HR = H()
        G2 = HR.gate_g2()
        tab = HR.tables()['numpy-scipy banded']
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            for later in (False, True):
                ins = HR.scene(H0, W0, 12, later)
                for name in ('v4f', 'v4f-protect-release'):
                    with self.subTest(later=later, case=name):
                        opts = G2.CASES[name]
                        bes, rec = HR.bxf_chain(ins, opts, SIZE, Path(td) / f'{later}-{name}', tab, dehalo='edge3f',
                                                height=288)
                        self.assertEqual(rec['dehalo']['mode'], 'edge3f')
                        got = node_chain(ins, opts, SIZE, dehalo='edge3f')
                        self.assertEqual(int(np.count_nonzero(got != bes)), 0)


@unittest.skipUnless(HAVE, 'torch and scipy are not installed here (run on the worker runtime)')
class TheNodeWithTheOptionOff(unittest.TestCase):
    def test_off_is_5_0_1s_finish_bit_for_bit_and_never_imports_the_halo_module(self):
        HR = H()
        G2 = HR.gate_g2()
        sys.modules.pop('cu_proof_classic.v4finish_halo', None)
        for later in (False, True):
            ins = HR.scene(H0, W0, 11, later)
            for name in ('v4f', 'v4f-protect-release', 'lead'):
                with self.subTest(later=later, case=name):
                    opts = G2.CASES[name]
                    want = G2.classic_chain(*ins[:6], opts, SIZE)
                    self.assertEqual(int(np.count_nonzero(node_chain(ins, opts, SIZE) != want)), 0)
                    self.assertEqual(int(np.count_nonzero(node_chain(ins, opts, SIZE, dehalo='off', anchor=False) != want)), 0)
        self.assertNotIn('cu_proof_classic.v4finish_halo', sys.modules)

    def test_the_node_lists_the_option_after_5_0_1s_inputs(self):
        it = classic().nodes.ClaudeV4Finish.INPUT_TYPES()
        opt = list(it['optional'])
        self.assertEqual(opt[-3:], ['dehalo', 'anchor', 'anchor_factor'])
        self.assertEqual(it['optional']['dehalo'][0], ['off', 'edge3f'])
        self.assertEqual(it['optional']['dehalo'][1]['default'], 'off')
        self.assertEqual(it['optional']['anchor'], ('IMAGE',))


@unittest.skipUnless(HAVE, 'torch and scipy are not installed here (run on the worker runtime)')
class TheNodeRefuses(unittest.TestCase):
    def test_values_outside_the_options_set_are_refused_in_plain_words(self):
        HR = H()
        G2 = HR.gate_g2()
        ins = HR.scene(96, 128, 11, True)
        opts = G2.CASES['v4f']
        size = (2 * 128 - 3, 2 * 96 - 5)
        bad_anchor = list(ins)
        bad_anchor[6] = np.ascontiguousarray(ins[6][:-2])
        cases = ((dict(dehalo='edge3'), ins, 'dehalo'),
                 (dict(dehalo='edge3f', threads=2), ins, 'threads'),
                 (dict(dehalo='edge3f'), ins[:7] + (0.5,), 'anchor_factor'),
                 (dict(dehalo='edge3f'), tuple(bad_anchor), 'anchor'),
                 (dict(dehalo='off'), ins, 'anchor'))
        for kw, i_, why in cases:
            with self.subTest(kw=kw, why=why):
                with self.assertRaises(ValueError) as cm:
                    node_chain(i_, opts, size, **kw)
                self.assertIn(why, str(cm.exception))


def edge_card(n=192, seed=2):
    """A source of n x n px (u8): straight steps at several angles between flat tones, and a thin dark line."""
    import math
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    img = np.full((n, n), 0.30, np.float32)
    for ang, off, tone in ((12.0, 40.0, 0.78), (-25.0, 110.0, 0.55), (70.0, 150.0, 0.18)):
        a = math.radians(ang)
        img = np.where(x * math.cos(a) + y * math.sin(a) > off + 0.3, tone, img)
    img[:, n // 2:n // 2 + 1] = 0.05
    rgb = np.repeat(img[..., None], 3, -1) * np.array([1.0, 0.97, 0.92], np.float32)
    rgb += rng.normal(0, 0.003, rgb.shape).astype(np.float32)
    return np.clip(rgb * 255 + 0.5, 0, 255).astype(np.uint8)


def with_rims(src, f, seed=3):
    """The source's bicubic at f x, sharpened (an overshoot at every edge) with grain: the shape of a rendered halo."""
    from PIL import Image
    from scipy.ndimage import gaussian_filter
    n = src.shape[0] * f
    a = np.asarray(Image.fromarray(src).resize((n, n), Image.BICUBIC)).astype(np.float32) / 255
    rng = np.random.default_rng(seed)
    out = a + 1.0 * (a - gaussian_filter(a, (0.6 * f, 0.6 * f, 0))) + rng.normal(0, 0.004, a.shape).astype(np.float32)
    return np.clip(out, 0, 1).astype(np.float32)


def classic_clamps(src, out, f):
    """The option's two clamps as the classic finish runs them, whole: post's clamp on the luma (its change carried), then
    _final_clamp3; the reference is the bilinear of the source (a first pass at f)."""
    HR, M = H(), halo_module()
    S = HR.U8[src]
    Hh, Ww = out.shape[:2]
    Yref, Ys = HR.up_luma(S, Hh, Ww), M.luma(S).astype(np.float32)
    Y2 = M.luma(out).astype(np.float32)
    Y2c = M.edge_profile_clamp3(Y2, Yref, float(f), Ysrc=Ys, guard='fringe')
    dY = (Y2c - Y2).astype(np.float32)
    mid = np.clip(out + dY[..., None], 0, 1).astype(np.float32)
    return M._final_clamp3(mid, (Yref, float(f), Ys, S, 'fringe'), dY), Yref


def overshoot(out, Yref, r, f):
    """The 99th percentile of each pixel's luma beyond the reference's local min/max (a window of 2r+1 px) near the card's
    steps: a plain rim measure (a sharper edge inside the envelope reads 0). The thin dark line's own columns are left out:
    the line is detail the clamp's guard keeps, not a halo (the halo tools' metric closes such sides the same way)."""
    from scipy.ndimage import maximum_filter, minimum_filter, sobel
    Y = H().oracle().luma(out)
    lo, hi = minimum_filter(Yref, 2 * r + 1), maximum_filter(Yref, 2 * r + 1)
    ex = np.maximum(Y - hi, 0) + np.maximum(lo - Y, 0)
    g = np.hypot(sobel(Yref, 0), sobel(Yref, 1))
    near = maximum_filter(g > 0.2, 4 * r + 1)
    line = np.abs(np.arange(Y.shape[1]) - (Y.shape[1] // 2 + f // 2)) < 3 * f
    near &= ~line[None, :]
    return float(np.percentile(ex[near], 99))


@unittest.skipUnless(HAVE, 'torch and scipy are not installed here (run on the worker runtime)')
class TheRimsReadLower(unittest.TestCase):
    def test_a_plain_overshoot_measure(self):
        src = edge_card()
        for f in (2, 4):
            with self.subTest(f=f):
                off = with_rims(src, f)
                on, Yref = classic_clamps(src, off, f)
                r = max(3, round(1.5 * f))
                a, b = overshoot(off, Yref, r, f), overshoot(on, Yref, r, f)
                self.assertGreater(a, 0.05)                              # the card's rims are there
                self.assertLess(b, a - 0.02)                             # reduced, not removed (the halo record D-B)

    @unittest.skipUnless(HALO_TOOLS, 'the halo tools are not named (CU_HALO_TOOLS)')
    def test_the_halo_tools_metric(self):
        from tools.proof import halo_grid
        hm, _ = halo_grid.load(HALO_TOOLS)
        src = edge_card()
        u8 = lambda a: np.clip(np.round(np.asarray(a) * 255), 0, 255).astype(np.uint8)
        for f in (2, 4):
            with self.subTest(f=f):
                off = with_rims(src, f)
                on, _ = classic_clamps(src, off, f)
                rd = lambda o: halo_grid.measure(hm, src.astype(np.float32) / 255, u8(o).astype(np.float32) / 255,
                                                 want_detail=False)[0]['summary']
                a, b = rd(off), rd(on)
                self.assertGreater(a['rim_max']['n'], 5)
                self.assertEqual(a['rim_max']['n'], b['rim_max']['n'])
                self.assertGreater(a['rim_max']['p90'], 2.0)
                self.assertLess(b['rim_max']['p90'], a['rim_max']['p90'] - 1.0)
                self.assertLess(b['rim_max']['p50'], a['rim_max']['p50'])


if __name__ == '__main__':
    unittest.main()
