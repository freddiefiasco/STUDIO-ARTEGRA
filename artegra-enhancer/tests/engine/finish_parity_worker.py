"""F1 parity worker: runs in the ENGINE's Python (torch, numpy, scipy, PIL), one
frame and one threads value per process, and prints one JSON line: the digest of node_pack v4finish.v4_finish's output and of
v4finish_par.v4_finish_par's at that threads value, with the product's finish options (graph_v5t.V4F + island_after_lf),
the island cover counts and what the threaded finish still held at its end. tests/engine/test_speed_port.py starts it.

  <engine python> -B -I finish_parity_worker.py <node_pack/claude_creative> <frame> <threads> [protect: mask|ones|zeros|none]

Frames are synthetic (no image file is read): MANY (1280 x 1536 source; kept leaves, more than 256 litter specks and more
than 256 hardware badges, as the research suite's MANY), WIDE (an odd 1027 x 387 source) and TALL (391 x 1031)."""
import hashlib
import importlib
import json
import sys
import types

import numpy as np
from PIL import Image

OPTS = dict(smooth=(0.2, 0.5), protect_dilate=12, protect_feather=4.0, islands=True, chroma_clamp=True, keep_blacks='render',
            clamp='agree5', lf='hybmin', glow='skygaps', fin_b0_hi=6.0, island_after_lf=True)


def modules(pack):
    pkg = types.ModuleType('ccpack')
    pkg.__path__ = [pack]
    sys.modules['ccpack'] = pkg
    return importlib.import_module('ccpack.v4finish'), importlib.import_module('ccpack.v4finish_par')


def digest(a):
    a = np.ascontiguousarray(a)
    return hashlib.sha256(str(a.dtype).encode() + str(a.shape).encode() + a.tobytes()).hexdigest()


def masks(h, w):
    yy, xx = np.mgrid[0:h, 0:w]
    prot = (((yy > h * 0.55) & (yy < h * 0.8) & (xx > w * 0.1) & (xx < w * 0.45))
            | (((yy - h * 0.3) ** 2 + (xx - w * 0.7) ** 2) < (min(h, w) * 0.12) ** 2))
    rel = (yy > h * 0.6) & (yy < h * 0.7) & (xx > w * 0.2) & (xx < w * 0.3)
    return prot.astype(np.float32), rel.astype(np.float32)


def many(V, seed=11):
    from scipy.ndimage import gaussian_filter as gf
    rng = np.random.default_rng(seed)
    h, w = 1280, 1536
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ph = gf(rng.standard_normal((h, w)), 6) * 24
    floor = 0.50 + 0.012 * np.sin(yy / 2.3 + ph) + 0.004 * gf(rng.standard_normal((h, w)), 1.0)
    floor[(yy % 200) < 3] = 0.15
    floor[(xx % 300) < 3] = 0.15
    wall = 0.55 + 0.10 * (yy / h) + 0.05 * (xx / w)
    L = np.where(xx < 768, np.where(yy < 800, floor, 0.62), wall)
    img = np.stack([L + 0.02, L, L - 0.02], -1).astype(np.float32)
    img[(yy >= 800) & (yy < 860) & (xx < 768)] = 0.30
    tan = np.array([0.62, 0.45, 0.25], np.float32)
    for gy in range(4):
        for gx in range(6):
            cy = 90 + gy * 190 + rng.integers(-20, 21)
            cx = 64 + gx * 128 + rng.integers(-16, 17)
            r = rng.uniform(6, 9)
            d = (yy - cy) ** 2 + (xx - cx) ** 2 < r * r
            tex = rng.random(int(d.sum())).astype(np.float32) * 0.25
            img[d] = tan + tex[:, None] * np.array([1, 0.8, 0.5], np.float32)
    dtan = np.array([0.50, 0.36, 0.22], np.float32)
    for gy in range(20):
        for gx in range(21):
            cy = 875 + gy * 20 + rng.integers(-3, 4)
            cx = 18 + gx * 35 + rng.integers(-4, 5)
            if cy >= h - 4:
                continue
            r = rng.uniform(2.0, 3.0)
            d = (yy - cy) ** 2 + (xx - cx) ** 2 < r * r
            tex = (rng.random(int(d.sum())).astype(np.float32) - 0.5) * 0.12
            img[d] = np.clip(dtan[None] + tex[:, None] * np.array([1, 0.8, 0.5], np.float32), 0, 1)
    pre = V.quantize_8bit(np.clip(img, 0, 1))
    pre_u8 = np.round(pre * 255).astype(np.uint8)
    H, W = 2 * h, 2 * w
    I = V.quantize_8bit(np.asarray(Image.fromarray(pre_u8).resize((W, H), Image.LANCZOS)).astype(np.float32) / 255)
    S, B = I.copy(), I.copy()
    cols = np.array([[0.85, 0.1, 0.1], [0.1, 0.3, 0.85], [0.9, 0.6, 0.05], [0.1, 0.7, 0.3]], np.float32)
    n = 0
    for gy in range(28):
        for gx in range(16):
            y = 40 + gy * 90 + int(rng.integers(-6, 7))
            x = W // 2 + 60 + gx * 90 + int(rng.integers(-6, 7))
            hh, ww = int(rng.integers(10, 16)), int(rng.integers(14, 24))
            if y + hh >= H - 20 or x + ww >= W - 20:
                continue
            patch = np.repeat(cols[n % 4][None, None], hh, 0).repeat(ww, 1)
            patch[::3] *= 0.55
            S[y:y + hh, x:x + ww] = V.quantize_8bit(patch)
            B[y:y + hh, x:x + ww] = V.quantize_8bit(patch[:, ::-1])
            n += 1
    prot = np.zeros((h, w), np.float32)
    prot[:800, :768] = 1.0
    rel = np.zeros((h, w), np.float32)
    rel[600:700, 100:200] = 1.0
    return S, B, I, pre, prot, rel


def odd(V, h, w, seed):
    """An odd-sized frame with structure (gradients, edges, speckle) and two differing passes."""
    from scipy.ndimage import gaussian_filter as gf
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    base = 0.45 + 0.2 * np.sin(xx / 37.0) * np.cos(yy / 23.0) + 0.08 * gf(rng.standard_normal((h, w)), 2.0)
    base[(xx % 97) < 2] = 0.1
    pre = V.quantize_8bit(np.clip(np.stack([base + 0.03, base, base - 0.03], -1), 0, 1).astype(np.float32))
    pre_u8 = np.round(pre * 255).astype(np.uint8)
    I = V.quantize_8bit(np.asarray(Image.fromarray(pre_u8).resize((2 * w, 2 * h), Image.LANCZOS)).astype(np.float32) / 255)
    noise = lambda: (gf(rng.standard_normal((2 * h, 2 * w, 3)), (1.2, 1.2, 0)) * 0.05).astype(np.float32)
    S = V.quantize_8bit(np.clip(I + noise(), 0, 1))
    B = V.quantize_8bit(np.clip(I + noise() * 0.5, 0, 1))
    pr, rl = masks(h, w)
    return S, B, I, pre, pr, rl


def frame(name, V):
    if name == 'MANY':
        return many(V)
    if name == 'WIDE':
        return odd(V, 387, 1027, 5)
    if name == 'TALL':
        return odd(V, 1031, 391, 7)
    raise SystemExit(f'unknown frame {name}')


def main():
    pack, name, threads = sys.argv[1], sys.argv[2], int(sys.argv[3])
    protect_kind = sys.argv[4] if len(sys.argv) > 4 else 'mask'
    V, P = modules(pack)
    S, B, I, pre, prot, rel = frame(name, V)
    if protect_kind == 'ones':
        prot = np.ones_like(prot)
    elif protect_kind == 'zeros':
        prot = np.zeros_like(prot)
    elif protect_kind == 'none':
        prot, rel = None, None
    stock = V.v4_finish(S, B, I, pre, prot, release=rel, **{k: v for k, v in OPTS.items()})
    tm = {}
    par = P.v4_finish_par(S, B, I, pre, prot, release=rel, threads=threads, timing=tm, **OPTS)
    print(json.dumps({'frame': name, 'threads': threads, 'protect': protect_kind, 'stock': digest(stock), 'par': digest(par),
                      'equal': digest(stock) == digest(par), 'cover': tm.get('cover'), 'held_at_end': tm.get('held_at_end'),
                      'module_sha256': hashlib.sha256(open(P.__file__, 'rb').read()).hexdigest()}), flush=True)


if __name__ == '__main__':
    main()
