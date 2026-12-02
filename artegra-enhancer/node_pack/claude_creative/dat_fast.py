"""Pixel-identical speed-ups for ClaudeUpscaleModelTiled (Artegra Enhancer v6, fixed-cost lane, 17 Nov 2026).

Why DAT2 keeps the GPU idle. spandrel 0.4.2's DAT (4xRealWebPhoto_v4_dat2: split 8 x 32, shift 4 x 16, img_size 64) has 9
shifted spatial-attention blocks. Each one, on any input whose padded size is not 64 x 64, rebuilds both shifted-window
attention masks ON THE CPU in every forward (Adaptive_Spatial_Attention.forward -> calculate_mask(_H, _W, dtype)) and copies
each to the GPU (`mask_tmp[i].to(x.device)`). On a 512 px tile each mask is [1024, 256, 256] float32 (256 MiB): per tile that
is 9 calculate_mask calls of two masks each (measured 0.11-0.19 s per call on a 48-thread test PC at 8 threads, about 1.0-1.7 s per
pageable host-to-device copies of 256 MiB.

1. gpu_masks(descriptor): for the duration of one node call, every Adaptive_Spatial_Attention of THIS model instance gets a
   calculate_mask that returns two lazy masks; `.to(device)` builds the requested mask directly on that device with the same
   arithmetic as spandrel's (integer window ids written into a zero float tensor, the pairwise difference, -100.0 where it is
   not 0, 0.0 where it is 0). Every value is 0.0 or -100.0, produced by exact float operations on small integers, so the GPU
   tensor equals the CPU one bit for bit. The masks are built one at a time, when the forward asks for each (as the stock
   code copies them), in place, so the GPU holds what it held before plus one bool temporary (64 MiB on a 512 px tile).
   Installed only when spandrel's DAT.py is the audited file (DAT_SHA256); otherwise the stock code runs and the node says so.
2. margin_tiled_upscale_la: the stock node's margin tiling (same tiles, same order, same CPU blend arithmetic, same output),
   except that the next tile's forward is launched before the current tile is blended on the CPU, so the CPU blend overlaps
   the GPU's work. The previous tile's GPU output is released before the next launch (no extra VRAM).
"""
import contextlib
import hashlib
import inspect
import time
import types

import torch

DAT_SHA256 = {'9e7b8e8926fb905275a5d8a29fcc185210f85e38ba8e41f82d80f816d98bd121'}   # spandrel 0.4.2 architectures/DAT/__arch/DAT.py
_audit = {}


def dat_module():
    """spandrel's DAT module if its source is the audited file, else None (cached per process)."""
    if 'mod' not in _audit:
        mod = None
        try:
            from spandrel.architectures.DAT.__arch import DAT as M
            with open(inspect.getsourcefile(M), 'rb') as f:
                if hashlib.sha256(f.read()).hexdigest() in DAT_SHA256:
                    mod = M
        except Exception:
            mod = None
        _audit['mod'] = mod
    return _audit['mod']


def build_mask(mod, H, W, dtype, which, device):
    """One of spandrel 0.4.2 Adaptive_Spatial_Attention.calculate_mask's two masks (which 0 or 1), built on `device`.
    Same operations as the stock method for that window kind; the two masked_fill calls are done in place (the second one's
    condition `== 0` selects exactly the entries the stock code selects: the -100.0 entries are not 0)."""
    s0, s1 = mod.split_size[0], mod.split_size[1]
    t0, t1 = mod.shift_size[0], mod.shift_size[1]
    if which == 0:
        a, b, sa, sb = s0, s1, t0, t1
    else:
        a, b, sa, sb = s1, s0, t1, t0
    img_mask = torch.zeros((1, H, W, 1), dtype=dtype, device=device)
    h_slices = (slice(0, -a), slice(-a, -sa), slice(-sa, None))
    w_slices = (slice(0, -b), slice(-b, -sb), slice(-sb, None))
    cnt = 0
    for h in h_slices:
        for w in w_slices:
            img_mask[:, h, w, :] = cnt
            cnt += 1
    img_mask = img_mask.view(1, H // a, a, W // b, b, 1)
    img_mask = img_mask.permute(0, 1, 3, 2, 4, 5).contiguous().view(-1, a, b, 1)
    mask_windows = img_mask.view(-1, a * b)
    m = mask_windows.unsqueeze(1) - mask_windows.unsqueeze(2)
    m.masked_fill_(m != 0, -100.0)
    m.masked_fill_(m == 0, 0.0)
    return m


class _LazyMask:
    """What the patched calculate_mask returns: the forward calls `.to(x.device)` on it, which builds the mask there."""
    __slots__ = ('mod', 'H', 'W', 'dtype', 'which')

    def __init__(self, mod, H, W, dtype, which):
        self.mod, self.H, self.W, self.dtype, self.which = mod, H, W, dtype, which

    def to(self, device, *args, **kwargs):
        if args or kwargs:
            raise TypeError('dat_fast lazy mask: only .to(device) is supported')
        return build_mask(self.mod, self.H, self.W, self.dtype, self.which, torch.device(device))


def _calculate_mask_lazy(self, H, W, dtype=None):
    return _LazyMask(self, H, W, dtype, 0), _LazyMask(self, H, W, dtype, 1)


@contextlib.contextmanager
def gpu_masks(descriptor):
    """Patch the model instance's spatial-attention blocks for the duration of the block (restored in finally).
    Yields the number of patched blocks (0: not a DAT model, or not the audited spandrel file: stock behaviour)."""
    M = dat_module()
    mods = []
    net = getattr(descriptor, 'model', descriptor)
    if M is not None and isinstance(net, torch.nn.Module):
        for mod in net.modules():
            if isinstance(mod, M.Adaptive_Spatial_Attention):
                mod.calculate_mask = types.MethodType(_calculate_mask_lazy, mod)
                mods.append(mod)
    try:
        yield len(mods)
    finally:
        for mod in mods:
            try:
                del mod.calculate_mask
            except AttributeError:
                pass


def margin_tiled_upscale_la(img, fn, scale, tile=512, margin=64, blend=16, timer=None):
    """__init__.margin_tiled_upscale with the next tile's forward launched before the current tile's CPU blend. Same tiles in
    the same order, same arithmetic on the same CPU tensors, same output. timer: optional dict, gets wait/launch/blend seconds
    and the tile count (measurement only)."""
    B, C, H, W = img.shape
    if H <= tile and W <= tile:
        return torch.cat([fn(img[b:b + 1]) for b in range(B)], 0)
    if tile <= 2 * margin + blend:
        raise ValueError('margin_tiled_upscale: tile must exceed 2 * margin + blend')
    core = tile - 2 * margin
    step = core - blend

    def starts(n):
        if n <= tile:
            return [0]
        s = list(range(0, n - core, step)) + [n - core]   # core starts; cores cover [s, s + core)
        return sorted(set(max(0, min(n - core, v)) for v in s))

    def ramp(n_core, at_lo, at_hi):
        w = torch.ones(n_core)
        r = torch.arange(1, blend + 1, dtype=torch.float32) / (blend + 1)
        if not at_lo:
            w[:blend] = r
        if not at_hi:
            w[-blend:] = torch.minimum(w[-blend:], r.flip(0))
        return w

    t = timer if timer is not None else {}
    for k in ('wait_s', 'launch_s', 'blend_s', 'tiles'):
        t.setdefault(k, 0)
    out = None
    wsum = torch.zeros((1, 1, H * scale, W * scale))
    ys, xs = starts(H), starts(W)
    for b in range(B):
        acc = None
        wsum.zero_()
        cells = []
        for y in ys:
            for x in xs:
                cy0, cy1 = (0, H) if H <= tile else (y, y + core)
                cx0, cx1 = (0, W) if W <= tile else (x, x + core)
                iy0, iy1, ix0, ix1 = max(0, cy0 - margin), min(H, cy1 + margin), max(0, cx0 - margin), min(W, cx1 + margin)
                cells.append((cy0, cy1, cx0, cx1, iy0, iy1, ix0, ix1))
        c = cells[0]
        q = time.perf_counter()
        nxt = fn(img[b:b + 1, :, c[4]:c[5], c[6]:c[7]])
        t['launch_s'] += time.perf_counter() - q
        for i, (cy0, cy1, cx0, cx1, iy0, iy1, ix0, ix1) in enumerate(cells):
            q = time.perf_counter()
            o = nxt.float().cpu()
            nxt = None                       # the GPU output of tile i is released before tile i + 1 is launched
            t['wait_s'] += time.perf_counter() - q
            if i + 1 < len(cells):
                c = cells[i + 1]
                q = time.perf_counter()
                nxt = fn(img[b:b + 1, :, c[4]:c[5], c[6]:c[7]])
                t['launch_s'] += time.perf_counter() - q
            q = time.perf_counter()
            o = o[..., (cy0 - iy0) * scale:(cy1 - iy0) * scale, (cx0 - ix0) * scale:(cx1 - ix0) * scale]
            wy = ramp(cy1 - cy0, cy0 == 0 or H <= tile, cy1 == H or H <= tile).repeat_interleave(scale)
            wx = ramp(cx1 - cx0, cx0 == 0 or W <= tile, cx1 == W or W <= tile).repeat_interleave(scale)
            w = (wy[:, None] * wx[None, :])[None, None]
            if acc is None:
                acc = torch.zeros((1, o.shape[1], H * scale, W * scale))
            acc[..., cy0 * scale:cy1 * scale, cx0 * scale:cx1 * scale] += o * w
            wsum[..., cy0 * scale:cy1 * scale, cx0 * scale:cx1 * scale] += w
            t['blend_s'] += time.perf_counter() - q
            t['tiles'] += 1
        r = acc / wsum
        out = r if out is None else torch.cat([out, r], 0)
    return out.to(dtype=img.dtype)  # stays on the CPU (ComfyUI's tiled_scale output_device = intermediate device)
