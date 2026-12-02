"""ClaudeV4Finish in threads, pixel for pixel (Artegra Enhancer v6, fixed-cost lane, 17 Nov 2026; revision 2).

v4_finish_par(...) returns exactly v4finish.v4_finish(...) (same float32 array, bit for bit) for the product's finish
(graph_v5t.V4F: islands, chroma clamp agree5, LF hybmin, glow skygaps, keep_blacks render, island_after_lf; any smooth,
protect, release and fin_b0_hi). Any other option set, and threads < 1, runs v4finish.v4_finish itself.

How it stays exact. Nothing here is new maths: every array is produced by the same numpy / scipy / PIL expression on the same
input array as in v4finish.py (each function below names its source), only in another order and on another thread:
- work that depends on the source alone (Q, its luma, edge zone, band stack and energies, the island detectors' source terms,
  the litter islands, the material mask, the clamp's source Lab terms per strip, the sky gate, the post steps' source terms)
  runs in worker threads while the calling thread does the render-dependent work;
- independent pieces of one step (the five box-blur bands of a band stack, the five band products of a FIN iteration, the
  1024-row clamp strips and the two chroma targets inside each strip, a max and a min filter of the same image) run
  concurrently and are combined in the original order (the FIN band sum keeps its k = 0..4 order; each band's product
  BD[k] * gain is the same float32 multiply stock does inside acc + BD[k] * gain);
- three arrays that v4finish computes more than once from the same input are computed once and shared (luma(Q)'s box blur
  r 1 and its gradient magnitude for both the edge threshold and the edge zone; rgb2lab(gaussian_filter(Q, (1, 1, 0))) for the
  hardware islands, the colour filter and the litter islands);
- island components are kept with one lookup (flags[label]) instead of one full-image comparison per kept component; the
  components are disjoint, so the result is the same boolean image;
- the glow's statistics dict (logged by v4final, discarded by v4_finish) is not computed; with an all-zero sky gate the glow's
  brightness cap is zero everywhere, so its rim and range filters (multiplied by that zero gate) are skipped.
Only numpy, scipy and PIL run in worker threads. Every torch call (creativity map, protect gate, bicubic reference, the LF
transfers) stays on the calling thread, in the original order. No filter is split along its own axis and no matmul input
changes shape. Shared source arrays are marked read-only, so an accidental in-place write raises instead of changing a step.

  same pool and block on them; with one worker that worker waited on work queued behind itself. Now no pool task ever waits
  for work that has not started: _keep_flags' caller claims and runs chunks itself, helper tasks on the pool claim chunks
  from the same counter, queued helpers that never started are cancelled, and the caller waits only for chunks that a running
  thread has already claimed (a claimed chunk runs keep() tests, which never wait). _Dag.take and _Dag.pmap assert that they
  run on the owner thread. So every threads >= 1 finishes, and the pixels do not depend on threads.
  held the dependent task's launch closure (its future, its inputs), so one live future (Q, LQ, mm, mixlf) kept the whole
  graph; pmap results were stored by name and never released; and all source terms (every clamp strip's) were computed at
  once. Now: values live in a store with a reader count per value and are dropped at their last read; no Future callbacks
  are used; pmap results are not stored; source terms needed late start at a phase gate; at most SCHED['strip_window']
  clamp strips are in flight; the FIN band products are summed as they arrive; close() empties the store in finally.
  Proven on the test PC's CPU: peak commit within +0.8 GiB of stock on S4, S1 and S2; the store
  is empty at return and gc.collect() finds no cycle. Process commit right after return is NOT always back to stock's level

lf_add's result (mixlf) is a view of a torch tensor; the pool read it until the hardware islands were done, across the calling
thread's lf_hyb_min, and a pool thread dropped it last. mimalloc parks a large block freed by another thread on the owning
thread's delayed-free list (still committed) and decommits freed arena memory only lazily, so the higher arena high-water
stayed committed after return. SCHED['own_mixlf'] (default True) copies mixlf into numpy memory with the same strides and
frees the torch block on the calling thread before lf_hyb_min, as stock does. Pixels: a copy, same layout, same values.
"""
import math
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import torch
from PIL import Image
from scipy.ndimage import gaussian_filter, binary_dilation, maximum_filter, minimum_filter, label, find_objects, binary_opening

from . import v4finish as V

STRIP, STRIP_OV = 1024, 64          # v4finish.finish: 1024-row strips with 64 rows of context

#   post_src_at / sky_at / csrc_at: when the post steps' source terms, the sky gate and the clamp strips' source terms may
#     start: 'start' (with the first source work), 'fin' (when FIN starts), 'post' (when post starts), 'clamp' (when the clamp
#     starts; csrc only: 'window' = when its strip's window opens)
#   fin_src_at: 'start' or 'lf' (after the calling thread's LF)
#   strip_window: clamp strips in flight at once; band_par: FIN band products in flight at once
#   own_mixlf: copy lf_add's torch-backed result into numpy memory on the calling thread (speed:finish, R1; memory only)
SCHED = dict(post_src_at='fin', sky_at='post', csrc_at='window', fin_src_at='lf', strip_window=2, band_par=5, own_mixlf=True)
# (tuned on S4 only, 17 Nov: fin_src_at 'start' -> 'lf' cut the S4 peak from +1.74 to +0.18 GiB over stock for +4 s; a strip
#  window of 1 saved 0.17 GiB for +7.8 s; band_par 3 saved 0.17 GiB for +2.2 s)
MAX_THREADS = 64                    # the node's INT limit


def _ro(a):
    if isinstance(a, np.ndarray):
        a.flags.writeable = False
    return a


class _Dag:
    """Dependency scheduler over a bounded pool, owned by the thread that created it.

    The whole graph is declared first (add / slot), then start() launches it. A task is submitted to the pool only when all
    of its inputs have values, so no task waits for another task. Each value carries a reader count (its dependent tasks
    plus the owner's declared take() calls); it is dropped from the store at its last read. Slots are values the owner
    provides with put() (render-dependent arrays and phase gates). Only the owning thread calls take() and pmap() (asserted).
    No Future and no done-callback holds a value: a task's inputs are handed to it when it is submitted and released when it
    returns. close() drops everything that is left, so nothing outlives the call even if the cyclic GC never runs."""

    def __init__(self, ex, timing):
        self.ex, self.timing = ex, timing
        self.owner = threading.get_ident()
        self.cv = threading.Condition()
        self.tasks, self.users, self.readers, self.left = {}, {}, {}, {}
        self.val, self.err, self.done = {}, {}, set()
        self.started = self.closed = False

    # ---- declaration (owner, before start)
    def add(self, name, fn, *deps, takes=0):
        assert not self.started and name not in self.readers, name
        self.tasks[name] = (fn, deps)
        self.readers[name] = int(takes)
        for d in deps:
            self.users.setdefault(d, []).append(name)

    def slot(self, name, takes=0):
        assert not self.started and name not in self.readers, name
        self.readers[name] = int(takes)

    def start(self):
        assert threading.get_ident() == self.owner and not self.started
        for name, (fn, deps) in self.tasks.items():
            for d in deps:
                assert d in self.readers, (name, d)
                self.readers[d] += 1
            self.left[name] = len(deps)
        unread = [n for n, r in self.readers.items() if r <= 0]
        assert not unread, f'values nobody reads: {unread}'
        with self.cv:
            self.started = True
            for n in [n for n, k in self.left.items() if k == 0]:
                self._launch(n)

    # ---- internals (under self.cv)
    def _read(self, name):
        v = self.val[name]
        self.readers[name] -= 1
        if self.readers[name] == 0:
            del self.val[name]
        return v

    def _launch(self, name):
        fn, deps = self.tasks.pop(name)
        del self.left[name]
        bad = next((d for d in deps if d in self.err), None)
        args = [self._read(d) for d in deps if d in self.val]
        if bad is not None:
            args.clear()
            self._finish(name, None, self.err[bad])
            return
        self.ex.submit(self._run, name, fn, args)

    def _finish(self, name, value, error):
        if self.closed:
            return
        self.done.add(name)
        if error is not None:
            self.err[name] = error
        else:
            self.val[name] = value
        self.cv.notify_all()
        for u in self.users.get(name, ()):
            self.left[u] -= 1
            if self.left[u] == 0:
                self._launch(u)

    def _run(self, name, fn, args):
        t0 = time.perf_counter()
        try:
            value, error = fn(*args), None
        except BaseException as e:      # surfaced to the owner by take()
            value, error = None, e
        args.clear()
        with self.cv:
            self.timing[name] = round(time.perf_counter() - t0, 3)
            self._finish(name, value, error)
        value = None

    # ---- owner side
    def put(self, name, value):
        assert threading.get_ident() == self.owner and self.started and name not in self.tasks
        with self.cv:
            assert name not in self.done, name
            self._finish(name, value, None)

    def take(self, name):
        assert threading.get_ident() == self.owner and self.started
        with self.cv:
            while name not in self.val and name not in self.err:
                if name in self.done:
                    raise RuntimeError(f'_Dag: {name} read more often than declared')
                self.cv.wait()
            if name in self.err:
                raise self.err[name]
            return self._read(name)

    def submit(self, fns):
        """Owner only: submit independent no-argument functions now; returns their futures (no callbacks, nothing stored)."""
        assert threading.get_ident() == self.owner
        return [self.ex.submit(f) for f in fns]

    def pmap(self, fns):
        futs = self.submit(fns)
        return [f.result() for f in futs]

    def held(self):
        with self.cv:
            return sorted(self.val)

    def close(self):
        with self.cv:
            self.closed = True
            self.val.clear(); self.err.clear(); self.tasks.clear(); self.users.clear(); self.left.clear()


# ------------------------------------------------------------------------------------------------------------------
# source-only pieces (each line copies v4finish; the function it comes from is named)
# ------------------------------------------------------------------------------------------------------------------
def _lanczos_Q(P_, W, H):
    # v4_finish: pre_im = Image.fromarray(...); Q = np.asarray(pre_im.resize((W, H), Image.LANCZOS), dtype=np.float32) / 255
    pre_im = Image.fromarray(np.clip(np.round(P_ * 255), 0, 255).astype(np.uint8))
    return _ro(np.asarray(pre_im.resize((W, H), Image.LANCZOS), dtype=np.float32) / 255)


def _edges(tbb1):
    # v4_finish: gy, gx = np.gradient(tbb(luma(Q), 1)); G = {'edge_p985': float(np.percentile(np.sqrt(gx * gx + gy * gy), 98.5))}
    # edge_zone(Yq): gy, gx = np.gradient(tbb(Yq, 1)); gm = np.sqrt(gx * gx + gy * gy); e = gm >= np.percentile(gm, pct); zone = binary_dilation(e, iterations=dil)
    gy, gx = np.gradient(tbb1)
    gm = np.sqrt(gx * gx + gy * gy)
    del gy, gx
    p = np.percentile(gm, 98.5)
    zone = binary_dilation(gm >= p, iterations=2)
    return float(p), _ro(zone)


def _tex_lohi(EQ1, EQ2, b0, b0_flat):
    # fin_core: tx = np.sqrt(EQ[1] ** 2 + EQ[2] ** 2); TEX = np.clip(...); k == 0: lo, hi = tuple(p['b0']); b0_flat blend
    tx = np.sqrt(EQ1 ** 2 + EQ2 ** 2)
    TEX = np.clip((tx - np.percentile(tx, 35)) / (np.percentile(tx, 75) - np.percentile(tx, 35) + 1e-6), 0, 1).astype(np.float32)
    del tx
    lo, hi = tuple(b0)
    lo = b0_flat[0] + TEX * (lo - b0_flat[0]); hi = b0_flat[1] + TEX * (hi - b0_flat[1])
    return _ro(lo), _ro(hi)


def _hi_rel(LQ, Es):
    # hardware_islands: Ys = gaussian_filter(luma(Q), 8.0); rel = gaussian_filter(Es, 16.0) / (Ys + 0.05)
    Ys = gaussian_filter(LQ, 8.0)
    rel = gaussian_filter(Es, 16.0) / (Ys + 0.05)
    return rel


def _hi_e01(LQ):
    # hardware_islands: Lq_ = luma(Q); E01 = np.sqrt(gaussian_filter((Lq_ - gaussian_filter(Lq_, 0.8)) ** 2, 4.0))
    return np.sqrt(gaussian_filter((LQ - gaussian_filter(LQ, 0.8)) ** 2, 4.0))


def _hi_src(Es, rel, E01, cmap, src_smooth=0.03, rel_t=0.08, e01_t=0.0065):
    # hardware_islands: ns = (Er > k * Es + floor) & (gaussian_filter(Es, 8.0) < src_smooth) & (rel < rel_t)
    #                        & (gaussian_filter(E01, 6.0) < e01_t); if cmap is not None: ns &= cmap < 0.3   (bool &: any order)
    c = (gaussian_filter(Es, 8.0) < src_smooth) & (rel < rel_t) & (gaussian_filter(E01, 6.0) < e01_t)
    if cmap is not None:
        c &= cmap < 0.3
    return _ro(c)


def _hi_strong(lab1, Q, edge_t, edge_de=35.0):
    # hardware_islands: lq = rgb2lab(gaussian_filter(Q, (1, 1, 0))); crng = np.maximum(*[maximum_filter(lq[..., ch], 11) -
    # minimum_filter(lq[..., ch], 11) for ch in (1, 2)]); gy, gx = np.gradient(gaussian_filter(luma(Q), 1.0)); gm = np.hypot(gx, gy)
    # strong = binary_dilation((crng >= edge_de) | ((gm >= edge_t) if edge_t is not None else False), iterations=6)
    crng = np.maximum(*[maximum_filter(lab1[..., ch], 11) - minimum_filter(lab1[..., ch], 11) for ch in (1, 2)])
    gy, gx = np.gradient(gaussian_filter(V.luma(Q), 1.0)); gm = np.hypot(gx, gy)
    del gy, gx
    return _ro(binary_dilation((crng >= edge_de) | ((gm >= edge_t) if edge_t is not None else False), iterations=6))


def _keep_flags(ex, n, sl, sizes, keep, lab_, chunk=256, helpers=None):
    """flags[i] = sl[i - 1] is not None and keep(i, lab_, sl[i - 1], sizes[i]) (v4finish._components' test), for i in 1..n.

    Many components: the work is cut into chunks of `chunk` labels. The caller (normally a task on the pool `ex`) claims and
    runs chunks itself; up to `helpers` helper tasks on `ex` claim chunks from the same counter. After the caller finds no
    chunk left, it cancels helpers that never started and waits only for chunks already claimed by a running thread. A
    Each flag is written by exactly one chunk, so the result does not depend on which thread ran which chunk."""
    flags = np.zeros(n + 1, bool)
    starts = list(range(1, n + 1, chunk))

    def run(a):
        for i in range(a, min(n + 1, a + chunk)):
            if sl[i - 1] is not None and keep(i, lab_, sl[i - 1], sizes[i]):
                flags[i] = True
    if len(starts) <= 1 or ex is None:
        for a in starts:
            run(a)
        return flags
    lock = threading.Lock()
    st = {'next': 0, 'finished': 0, 'error': None}
    all_done = threading.Event()

    def work():
        while True:
            with lock:
                k = st['next']
                if k >= len(starts):
                    return
                st['next'] = k + 1
            try:
                run(starts[k])
            except BaseException as e:
                with lock:
                    st['error'] = st['error'] or e
            finally:
                with lock:
                    st['finished'] += 1
                    if st['finished'] == len(starts):
                        all_done.set()
    nh = min(len(starts) - 1, int(helpers) if helpers is not None else len(starts) - 1)
    futs = [ex.submit(work) for _ in range(max(0, nh))]
    work()                              # the caller works too: progress never needs a free pool thread
    for f in futs:
        f.cancel()                      # helpers still queued: dropped (one that starts later finds no chunk and returns)
    all_done.wait()                     # only chunks a running thread has claimed are outstanding
    if st['error'] is not None:
        raise st['error']
    return flags


def _components(mask, keep, ex=None, helpers=None, info=None, tag=''):
    # v4finish._components: label; for each component with a slice, keep(i, lab_, sl, size) -> out[lab_ == i] = True
    lab_, n = label(mask)
    if info is not None:
        info[tag + '_components'] = int(n)
    out = np.zeros(mask.shape, bool)
    if not n:
        return out
    sizes = np.bincount(lab_.ravel()); sl = find_objects(lab_)
    flags = _keep_flags(ex, n, sl, sizes, keep, lab_, helpers=helpers)
    if info is not None:
        info[tag + '_kept'] = int(np.count_nonzero(flags))
    return flags[lab_]          # components are disjoint and label 0 is background: the same image as the per-component loop


def _litter_seed(Es, Qg1, tex_t=0.035):
    # litter_islands: Es = band_energy(luma(Q), 1.0, 6.0, 4.0) (= hardware_islands' Es, shared); a = gaussian_filter(Q, (1, 1, 0));
    # hue / sat; dry; seed
    a = Qg1; mx, mn = a.max(-1), a.min(-1); d = mx - mn; sat = d / np.maximum(mx, 1e-4)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    hue = np.where(mx == r, (60 * (g - b) / np.maximum(d, 1e-6)) % 360, np.where(mx == g, 60 * (b - r) / np.maximum(d, 1e-6) + 120, 60 * (r - g) / np.maximum(d, 1e-6) + 240))
    dry = (hue >= 10) & (hue <= 55) & (sat >= 0.12) & (sat <= 0.6)
    del hue, sat, d, mx, mn
    return _ro(binary_dilation((Es > tex_t) & dry, iterations=3))


def _litter_final(ex, seed, M, lab1, ring=30, ring_mat=0.35, grow=6, feather=2.5, dab_min=8.0, helpers=None, info=None):
    # litter_islands from `H, W = seed.shape` on (M = material_mask(Q, cmap, G)[0], lq = rgb2lab(a))
    H, W = seed.shape
    lq = lab1

    def keep(i, lab_, s, size):
        ys, xs = s
        y0, y1 = max(0, ys.start - ring - 2), min(H, ys.stop + ring + 2); x0, x1 = max(0, xs.start - ring - 2), min(W, xs.stop + ring + 2)
        blob = lab_[y0:y1, x0:x1] == i
        rr = binary_dilation(blob, iterations=ring) & ~blob
        if not (size >= 40 and rr.sum() > 30 and float((M[y0:y1, x0:x1][rr] > 0.5).mean()) >= ring_mat):
            return False
        ab = lq[y0:y1, x0:x1, 1:]
        return float(np.linalg.norm(ab[blob].mean(0) - ab[rr].mean(0))) >= dab_min
    m = _components(seed, keep, ex, helpers, info, 'litter')
    w = binary_dilation(m, iterations=grow).astype(np.float32)
    del m
    return _ro(np.clip(gaussian_filter(w, feather) * 1.5, 0, 1))


def _material(Q, cmap, G):
    return _ro(V.material_mask(Q, cmap, G)[0])          # verbatim material_mask; only its first output is used by litter


def _hi_render(ex, mixlf, Es, src, strong, k=2.2, floor=0.02, min_px=30, max_px=15000, ring=24, ring_smooth=0.85, grow=4,
               feather=2.5, helpers=None, info=None):
    # hardware_islands from Er onward, on the precomputed source terms
    Er = V.band_energy(V.luma(mixlf), 1.0, 6.0, 4.0)
    ns = (Er > k * Es + floor) & src
    del Er
    H, W = ns.shape
    nsd = binary_dilation(ns, iterations=2)
    del ns

    def keep(i, lab_, s, size):
        if not (min_px <= size <= max_px):
            return False
        ys, xs = s
        y0, y1 = max(0, ys.start - ring - 2), min(H, ys.stop + ring + 2); x0, x1 = max(0, xs.start - ring - 2), min(W, xs.stop + ring + 2)
        blob = lab_[y0:y1, x0:x1] == i
        rr = binary_dilation(blob, iterations=ring) & ~binary_dilation(blob, iterations=3)
        if not (rr.sum() > 30 and float((~nsd[y0:y1, x0:x1][rr]).mean()) >= ring_smooth):
            return False
        return not strong[s][lab_[s] == i].any()      # keep0(...) and not strong[s_][lab_[s_] == i].any()
    m = _components(nsd, keep, ex, helpers, info, 'hardware')
    w = binary_dilation(m, iterations=grow).astype(np.float32)
    del m
    return np.clip(gaussian_filter(w, feather) * 1.5, 0, 1)


def _colour_filter(w, mixlf, lab1, dab_p90=10.0):
    # colour_filter(w, mixlf, Q): b = rgb2lab(gaussian_filter(Q, (1, 1, 0)))[..., 1:] is the shared lab1
    from scipy.ndimage import labeled_comprehension
    sup = w > 0.02
    lab_, n = label(sup)
    if n == 0:
        return w
    a = V.rgb2lab(gaussian_filter(mixlf, (1, 1, 0)))[..., 1:]; b = lab1[..., 1:]
    dab = np.sqrt(((a - b) ** 2).sum(-1)); del a, b
    core = np.where(w > 0.5, lab_, 0)
    idx = np.arange(1, n + 1)
    p90 = labeled_comprehension(dab, core, idx, lambda v: np.percentile(v, 90) if v.size else 0.0, float, 0.0)
    del dab, core
    keep = np.zeros(n + 1, bool); keep[1:] = p90 >= dab_p90
    return (w * keep[lab_]).astype(np.float32)


def _post_src(Yq, zone, Q):
    # post (ar 'agree2'): az, w, lo, hi; qs_ and cq; fin_post 'srcwarm': Cq, bq, rq (src sigma 2.0)
    r, tol = 3, 0.04
    az = binary_dilation(zone, iterations=r + 2); w = gaussian_filter(az.astype(np.float32), 1.5)
    del az
    lo, hi = minimum_filter(Yq, 2 * r + 1) - tol, maximum_filter(Yq, 2 * r + 1) + tol
    qs_ = gaussian_filter(Yq, 1.5)
    cq = Yq > 0.5 * (maximum_filter(qs_, 15) + minimum_filter(qs_, 15))
    return {k: _ro(v) for k, v in dict(w=w, lo=lo, hi=hi, cq=cq).items()}


def _post_srcwarm(Yq, Q, sg=2.0):
    Cq = Q - Yq[..., None]
    bq = np.stack([gaussian_filter(Cq[..., c], sg) for c in range(3)], -1)
    del Cq
    rq = np.sqrt((bq ** 2).sum(-1)) / np.maximum(gaussian_filter(Yq, sg), 0.04)
    return _ro(rq)


def _clamp_src(Qs, s_list=(2.0, 1.0), s1=1.0, s2=4.0, sw=3.0):
    # clamp_r2 on one strip: lq = rgb2lab(Q); per target sigma: sb = G(lq[..., 1:], s_), cs, hs;
    # agreement_r2: Yq = luma(Q); bq = gaussian_filter(Yq, s1) - gaussian_filter(Yq, s2); eq = gaussian_filter(bq * bq, sw)
    lq = V.rgb2lab(Qs)
    out = {'lq': lq}
    for s_ in s_list:
        sb = V.G(lq[..., 1:], s_)
        cs = np.sqrt((sb ** 2).sum(-1))
        hs = np.arctan2(sb[..., 1], sb[..., 0])
        out[s_] = (_ro(sb), _ro(cs), _ro(hs))
    Yq = V.luma(Qs)
    bq = gaussian_filter(Yq, s1) - gaussian_filter(Yq, s2)
    out['bq'], out['eq'] = _ro(bq), _ro(gaussian_filter(bq * bq, sw))
    _ro(lq)
    return out


def _agreement(O, bq, eq, s1=1.0, s2=4.0, sw=3.0, t0=0.2, t1=0.6, e_flat=0.004):
    # agreement_r2(O, Q) with Q's terms precomputed
    Yo = V.luma(O)
    bo = gaussian_filter(Yo, s1) - gaussian_filter(Yo, s2)
    del Yo
    num = gaussian_filter(bo * bq, sw); eo = gaussian_filter(bo * bo, sw)
    del bo
    ncc = num / np.sqrt(eo * eq + 1e-12)
    del num
    w = np.clip((ncc - t0) / (t1 - t0), 0, 1)
    del ncc
    w = np.where(np.sqrt(np.maximum(eo, eq)) < e_flat, 1.0, w)
    return gaussian_filter(w.astype(np.float32), 1.0)


def _target(lo_, wa, sbcshs, s_, rlo_, rhi_, hue_deg=10.0, rpad=2.5, neutral=5.0, neutral_mis=8.0):
    # clamp_r2.target for mode 'agree3' (agree5 runs agree3's target), with sb, cs, hs precomputed for this sigma
    # (the del lines only free arrays no later line reads)
    sb, cs, hs = sbcshs
    ob = V.G(lo_[..., 1:], s_)
    co = np.sqrt((ob ** 2).sum(-1))
    ho = np.arctan2(ob[..., 1], ob[..., 0])
    dh = (ho - hs + np.pi) % (2 * np.pi) - np.pi
    d = ob - sb; mag = np.sqrt((d ** 2).sum(-1, keepdims=True)) + 1e-6
    wch = np.clip((cs - 4.0) / 4.0, 0, 1)[..., None]
    ceil = rhi_ * cs + rpad
    h2 = hs + np.clip(dh, -np.radians(hue_deg), np.radians(hue_deg))
    r2 = np.clip(co, np.maximum(rlo_ * cs - rpad, 0), ceil)
    t_ag = wch * np.stack([r2 * np.cos(h2), r2 * np.sin(h2)], -1) + (1 - wch) * (sb + d * (neutral * np.tanh(mag / neutral) / mag))
    del h2, r2
    f = np.clip((np.degrees(np.abs(dh)) - 60.0) / 60.0, 0, 1)
    fl = np.where(co >= 4.0, np.minimum(np.maximum(rlo_ * cs - rpad, 0), 1.6 * co), co)
    rm = np.minimum(np.maximum(co, fl), ceil * (1 - 0.6 * f))
    del f, fl, ceil, co
    wfam = np.clip((45.0 - np.degrees(np.abs(dh))) / 15.0, 0, 1)[..., None]
    del dh
    t_mis = wch * np.stack([rm * np.cos(ho), rm * np.sin(ho)], -1) + (1 - wch) * (sb + d * (neutral_mis * np.tanh(mag / neutral_mis) / mag))
    del rm, ho, wch, d, mag
    t_mis = wfam * t_ag + (1 - wfam) * t_mis
    del wfam
    return wa * t_ag + (1 - wa) * t_mis, ob


def _clamp_combine(O, lo_, wa, t, ob, tw, obw, hs, cs, warm=(15, 110, 1.00, 1.0, 0.9)):
    # clamp_r2 after its two target() calls (mode agree5: warm blend, then the cyan-cast rule), then lab2rgb and luma keep
    out = lo_.copy(); out[..., 1:] = lo_[..., 1:] + (t - ob)
    h0w, h1w, rhiw, sw, rlow = warm
    hdeg = np.degrees(hs) % 360
    ww = (np.clip((hdeg - h0w) / 8, 0, 1) * np.clip((h1w - hdeg) / 8, 0, 1) * np.clip((cs - 6) / 4, 0, 1))[..., None]
    del hdeg
    outw = lo_.copy(); outw[..., 1:] = lo_[..., 1:] + (tw - obw)
    out = ww * outw + (1 - ww) * out
    del outw, ww
    co = np.sqrt((out[..., 1:] ** 2).sum(-1)); hh = np.degrees(np.arctan2(out[..., 2], out[..., 1])) % 360
    hq = np.degrees(hs) % 360; dq = np.abs(hh - hq); dq = np.minimum(dq, 360 - dq)
    del hq
    hw = np.clip((hh - 165) / 10, 0, 1) * np.clip((270 - hh) / 10, 0, 1) * np.clip((dq - 30) / 15, 0, 1)
    del hh, dq
    bw = (1 - wa[..., 0]) * hw
    del hw
    fac = np.where(co > 3, 3 / np.maximum(co, 1e-6), 1.0)
    del co
    out[..., 1:] = out[..., 1:] * (1 - bw * (1 - fac))[..., None]
    del bw, fac
    rgb = V.lab2rgb(out); del out
    Y, Y2 = V.luma(O), V.luma(rgb)
    return np.clip(rgb * (Y / np.maximum(Y2, 1e-4))[..., None], 0, 1).astype(np.float32)


def _sky_src(Q, Yq, size=31, sig=12.0):
    # csc_sky(mode 'gaps'): sky = sky_mask(Q); gate_s = sky_gaps(Q, sky); qs, qmx, qmn, qb, ref, gate (before the rim)
    sky = V.sky_mask(Q)
    gate_s = V.sky_gaps(Q, sky)
    del sky
    qs = gaussian_filter(Yq, 1.5); qmx, qmn = maximum_filter(qs, size), minimum_filter(qs, size)
    qb = (qs > qmx - 0.2 * (qmx - qmn)).astype(np.float32)
    del qs
    ref = gaussian_filter(Yq * qb, sig) / np.maximum(gaussian_filter(qb, sig), 1e-3)
    del qb
    gate = np.clip(((qmx - qmn) - 0.2) / 0.1, 0, 1) * gate_s
    return _ro(ref), _ro(gate)


def _band(EQk, lo, hi, clamp, beta_sig, zone, BD, k, sigk):
    # fin_core, one band of one iteration: ratio, gain, its blur and edge cap; returns BD[k] * gain (the same float32
    # multiply stock does inside acc = acc + BD[k] * gain). Takes BD[k] out of the shared list so it is freed here.
    BDk = BD[k]; BD[k] = None
    ratio = EQk / V.locE(BDk, sigk)
    gain = np.where(ratio * hi < 1, ratio * hi, np.where(ratio * lo > 1, ratio * lo, 1.0))
    del ratio
    gain = V.g(np.clip(gain, *clamp).astype(np.float32), beta_sig)
    if k in (1, 2):
        gain = np.where(zone, np.minimum(gain, 1.0), gain)
    return BDk * gain


# ------------------------------------------------------------------------------------------------------------------
def product_options(keep_blacks, clamp, lf, glow, islands, chroma_clamp, island_after_lf):
    """True when v4_finish_par covers this option set (the product's V4F with island_after_lf)."""
    return (islands and chroma_clamp and keep_blacks == 'render' and clamp == 'agree5' and lf == 'hybmin'
            and glow == 'skygaps' and bool(island_after_lf))


def v4_finish_par(creative, structure, init, pre, protect=None, *, smooth=(0.3, 0.6), protect_dilate=12, protect_feather=4.0,
                  islands=True, chroma_clamp=True, keep_blacks='pre_narrow', clamp='lead', lf='hyb', glow=None, fin_b0_hi=None,
                  release=None, island_after_lf=False, threads=6, timing=None, sched=None):
    """v4finish.v4_finish, same signature and same output, with `threads` worker threads (1..64; the pixels do not depend on
    it; any threads >= 1 finishes). `timing`: optional dict that gets stage times, island cover and component counts, phase
    marks and the store's leftovers (measurement only). `sched`: optional overrides of SCHED (memory and time only)."""
    kw = dict(smooth=smooth, protect_dilate=protect_dilate, protect_feather=protect_feather, islands=islands,
              chroma_clamp=chroma_clamp, keep_blacks=keep_blacks, clamp=clamp, lf=lf, glow=glow, fin_b0_hi=fin_b0_hi,
              release=release, island_after_lf=island_after_lf)
    if (keep_blacks not in ('pre_narrow', 'render') or clamp not in ('lead', 'mm', 'agree5') or lf not in ('hyb', 'hybmin')
            or glow not in (None, 'none', 'skygaps')):
        return V.v4_finish(creative, structure, init, pre, protect, **kw)      # raises the original error
    try:
        threads = int(threads)
    except (TypeError, ValueError):
        threads = 0
    if not product_options(keep_blacks, clamp, lf, glow, islands, chroma_clamp, island_after_lf) or threads < 1:
        return V.v4_finish(creative, structure, init, pre, protect, **kw)
    threads = min(threads, MAX_THREADS)
    sc = {**SCHED, **(sched or {})}
    assert sc['post_src_at'] in ('start', 'fin', 'post') and sc['sky_at'] in ('start', 'fin', 'post', 'clamp')
    assert sc['csrc_at'] in ('start', 'fin', 'post', 'window') and sc['fin_src_at'] in ('start', 'lf')
    K, BP = max(1, int(sc['strip_window'])), max(1, int(sc['band_par']))
    tm = timing if timing is not None else {}
    tm['threads'], tm['sched'] = threads, sc
    marks = tm.setdefault('marks', [])
    t_all = time.perf_counter()
    mark = lambda nme: marks.append((nme, round(time.perf_counter() - t_all, 3)))
    S = V._f32(creative, 'creative'); B = V._f32(structure, 'structure'); P_ = V._f32(pre, 'pre')
    H, W = S.shape[:2]
    if B.shape != S.shape:
        raise ValueError(f'v4_finish: structure {B.shape} != creative {S.shape}')
    I = V._f32(init, 'init')
    if I.shape != S.shape:
        raise ValueError(f'v4_finish: init {I.shape} != creative {S.shape}')
    pm = None
    if protect is not None:
        pm = np.asarray(protect, dtype=np.float32)
        if pm.shape != P_.shape[:2]:
            raise ValueError(f'v4_finish: protect {pm.shape} must be at PRE resolution {P_.shape[:2]}')
    finp = V.FINP if fin_b0_hi is None else {**V.FINP, 'b0': (V.FINP['b0'][0], float(fin_b0_hi))}
    p = {**V.DEF, **finp}
    assert 'edge0' not in p and 'b0' in p and 'b0_flat' in p
    info = tm.setdefault('cover', {})
    hlp = threads - 1                     # component chunk helpers per island task
    ex = ThreadPoolExecutor(max_workers=threads, thread_name_prefix='v4fin')
    dag = _Dag(ex, tm.setdefault('tasks', {}))
    gate = {'start': (), 'lf': ('g_lf',), 'fin': ('g_fin',), 'post': ('g_post',), 'clamp': ('g_clamp',)}
    strips = []
    for y0 in range(0, H, STRIP):
        strips.append((y0, max(0, y0 - STRIP_OV), min(H, y0 + STRIP + STRIP_OV)))
    try:
        # ---- the whole graph, declared before it starts (reader counts must be complete before any value is read)
        dag.add('Q', lambda: _lanczos_Q(P_, W, H))
        dag.add('LQ', lambda Q: _ro(V.luma(Q)), 'Q', takes=1)                        # luma(Q) (= fin_core's Yq)
        fg = gate[sc['fin_src_at']]
        for r in V.R:
            dag.add(f'tbbQ{r}', lambda LQ, *_, r=r: _ro(V.tbb(LQ, r)), 'LQ', *fg)    # stack(Yq): tbb(L, r) for r in R
        dag.add('edges', _edges, 'tbbQ1', takes=1)                                   # (edge_p985, zone)
        dag.add('BQ', lambda LQ, *t: [LQ] + list(t), 'LQ', *[f'tbbQ{r}' for r in V.R])
        for k in range(5):
            dag.add(f'EQ{k}', lambda bl, k=k: _ro(V.locE(bl[k] - bl[k + 1], V.SIG[k])), 'BQ', takes=1)   # locE(BQ[k], SIG[k])
        dag.add('lohi0', lambda e1, e2: _tex_lohi(e1, e2, p['b0'], p['b0_flat']), 'EQ1', 'EQ2', takes=1)
        dag.add('Qg1', lambda Q: _ro(gaussian_filter(Q, (1, 1, 0))), 'Q')
        dag.add('lab1', lambda a: _ro(V.rgb2lab(a)), 'Qg1')
        dag.add('Es', lambda LQ: _ro(V.band_energy(LQ, 1.0, 6.0, 4.0)), 'LQ')
        dag.add('rel', _hi_rel, 'LQ', 'Es')
        dag.add('E01', _hi_e01, 'LQ')
        dag.add('strong', lambda lab1, Q, e: _hi_strong(lab1, Q, e[0]), 'lab1', 'Q', 'edges')
        dag.add('lseed', _litter_seed, 'Es', 'Qg1')
        dag.add('post_src', lambda LQ, e, Q, *_: _post_src(LQ, e[1], Q), 'LQ', 'edges', 'Q', *gate[sc['post_src_at']], takes=1)
        dag.add('rq', lambda LQ, Q, *_: _post_srcwarm(LQ, Q), 'LQ', 'Q', *gate[sc['post_src_at']], takes=1)
        dag.add('sky', lambda Q, LQ, *_: _sky_src(Q, LQ), 'Q', 'LQ', *gate[sc['sky_at']], takes=1)
        dag.slot('mm')
        dag.add('hsrc', lambda Es, rel, E01, mm: _hi_src(Es, rel, E01, mm), 'Es', 'rel', 'E01', 'mm')
        dag.add('mat', lambda Q, mm, e: _material(Q, mm, {'edge_p985': e[0]}), 'Q', 'mm', 'edges')
        dag.add('litter', lambda seed, M, lab1: _litter_final(ex, seed, M, lab1, helpers=hlp, info=info), 'lseed', 'mat', 'lab1',
                takes=1)
        dag.slot('mixlf')
        dag.add('whw', lambda mixlf, Es, src, strong: _hi_render(ex, mixlf, Es, src, strong, helpers=hlp, info=info),
                'mixlf', 'Es', 'hsrc', 'strong')
        dag.add('whwc', lambda w, mixlf, lab1: _colour_filter(w, mixlf, lab1), 'whw', 'mixlf', 'lab1', takes=1)
        # clamp strips: strip i's work waits for its window gate go{i} (and its source terms for csrc_at)
        dag.slot('O')
        for i, (y0, a, b) in enumerate(strips):
            dag.slot(f'go{i}')
            cg = (f'go{i}',) if sc['csrc_at'] == 'window' else gate[sc['csrc_at']]
            dag.add(f'csrc{i}', lambda Q, *_, a=a, b=b: _clamp_src(Q[a:b]), 'Q', *cg)
            dag.add(f'lo{i}', lambda O, _, a=a, b=b: _ro(V.rgb2lab(O[a:b])), 'O', f'go{i}')
            dag.add(f'wa{i}', lambda O, c, _, a=a, b=b: _ro(_agreement(O[a:b], c['bq'], c['eq'])[..., None]), 'O', f'csrc{i}', f'go{i}')
            dag.add(f't{i}', lambda lo_, wa, c: _target(lo_, wa, c[2.0], 2.0, 0.9, 1.18), f'lo{i}', f'wa{i}', f'csrc{i}')
            dag.add(f'tw{i}', lambda lo_, wa, c: _target(lo_, wa, c[1.0], 1.0, 0.9, 1.00), f'lo{i}', f'wa{i}', f'csrc{i}')
            dag.add(f'cl{i}', lambda O, lo_, wa, t, tw, c, a=a, b=b: _clamp_combine(O[a:b], lo_, wa, t[0], t[1], tw[0], tw[1], c[2.0][2], c[2.0][1]),
                    'O', f'lo{i}', f'wa{i}', f't{i}', f'tw{i}', f'csrc{i}', takes=1)
        used = {d for (_, deps) in dag.tasks.values() for d in deps}
        for g_ in ('g_lf', 'g_fin', 'g_post', 'g_clamp'):
            if g_ in used:
                dag.slot(g_)
        put_gate = lambda g_: dag.put(g_, True) if g_ in used else None
        dag.start()
        mark('start')

        # ---- calling thread: the torch steps in v4_finish's order
        q = time.perf_counter()
        pre_t = torch.from_numpy(P_)
        m = V.v3g_map(pre_t, H, W, (smooth[0], smooth[1]))
        if pm is not None:
            m = m * (1 - V.protect_gate(pm, H, W, protect_dilate, protect_feather, release=release))
        ref = torch.nn.functional.interpolate(pre_t.permute(2, 0, 1)[None], size=(H, W), mode='bicubic', align_corners=False, antialias=False)[0].permute(1, 2, 0).numpy()
        mm = m.copy()
        del m
        _ro(mm)                  # (ref goes to torch.from_numpy in the LF transfers: left writeable, as in v4finish)
        dag.put('mm', mm)
        mix = (mm[..., None] * S + (1 - mm[..., None]) * B).astype(np.float32)
        del mm
        mixlf = V.lf_add(mix, ref, 0.0)
        if sc['own_mixlf']:
            # lf_add returns a view of a torch tensor, i.e. memory of torch's CPU allocator (mimalloc arenas). The pool reads
            # mixlf until the hardware islands are done, which is after the calling thread's lf_hyb_min below; stock frees it
            # before lf_hyb_min. Held across lf_hyb_min, torch's allocator takes fresh arena memory for lf_hyb_min's
            # temporaries, and mimalloc keeps freed arena memory committed until a later allocation. A
            # numpy-owned copy with the same strides (empty_like keeps the layout) lets the torch block go here, on the
            # calling thread, before lf_hyb_min, as in stock. Same values, same layout: no pixel can change.
            own = np.empty_like(mixlf)
            np.copyto(own, mixlf)
            mixlf = own
            del own
        _ro(mixlf)
        tm['main_map_mix_lf'] = round(time.perf_counter() - q, 3)
        dag.put('mixlf', mixlf)
        del mixlf
        mark('lf')
        q = time.perf_counter()
        X = V.lf_hyb_min(mix, ref, 0.06); del mix, ref
        tm['main_lf_hyb_min'] = round(time.perf_counter() - q, 3)
        put_gate('g_lf')
        mark('islands_wait')
        q = time.perf_counter()
        whwc = dag.take('whwc'); lit = dag.take('litter')
        w = np.maximum(whwc, lit)
        info.update({'protect': pm is not None, 'release': release is not None,   # which branches had work (measurement)
                     'hardware_px': int(np.count_nonzero(whwc > 0.5)), 'litter_px': int(np.count_nonzero(lit > 0.5))})
        del whwc, lit
        tm['wait_islands'] = round(time.perf_counter() - q, 3)
        X = (w[..., None] * I + (1 - w[..., None]) * X).astype(np.float32)
        del w

        # ---- fin_core (s3_fin.fin_core) on the precomputed source stack
        mark('fin')
        put_gate('g_fin')
        q = time.perf_counter()
        _ro(X)
        Y = V.luma(X)
        Yq = dag.take('LQ')
        zone = dag.take('edges')[1]
        EQ = [dag.take(f'EQ{k}') for k in range(5)]
        lo0, hi0 = dag.take('lohi0')
        clamps = [p['g0'], p['g12'], p['g12'], p['g34'], p['g34']]
        tm['wait_fin_src'] = round(time.perf_counter() - q, 3)
        q = time.perf_counter()
        Ycur = Y

        def stack(L):
            tb = dag.pmap([lambda r=r: V.tbb(L, r) for r in V.R])
            bl = [L] + tb
            del tb
            return [bl[i] - bl[i + 1] for i in range(5)], bl[-1]

        def band_fn(BD, k):
            lo, hi = (lo0, hi0) if k == 0 else V.DEAD[k]
            return lambda: _band(EQ[k], lo, hi, clamps[k], p['beta'] * V.SIG[k], zone, BD, k, V.SIG[k])
        for _ in range(int(p['iters'])):
            BD, resD = stack(Ycur)
            acc = resD; del resD
            fns = [band_fn(BD, k) for k in range(5)]
            futs = dag.submit(fns[:BP]) + [None] * (5 - BP)       # at most BP band products in flight
            for k in range(5):
                f = futs[k]; futs[k] = None
                prod = f.result(); del f
                if k + BP < 5:
                    futs[k + BP] = dag.submit([fns[k + BP]])[0]
                acc = acc + prod             # acc = acc + BD[k] * gain, k = 0..4 in order
                del prod
            del fns, futs, BD
            Ycur = acc.astype(np.float32); del acc
        del EQ, lo0, hi0
        BD, resD = stack(Ycur)
        del Ycur
        b0 = p['tau0'] * np.tanh(BD[0] / p['tau0'])
        if p['kappa']:
            pol = np.sign(gaussian_filter(BD[0] ** 3, 8.0))
            b0 = b0 * (1 + p['kappa'] * pol * np.sign(b0))
            del pol
        Y2 = resD + b0 + BD[1] + BD[2] + BD[3] + BD[4]
        del BD, resD, b0
        Y2 = np.where(Y2 > 0.95, 0.95 + 0.05 * np.tanh((Y2 - 0.95) / 0.05), Y2)
        Y, Y2 = Y.astype(np.float32), Y2.astype(np.float32)   # (fin_core's Yq.astype is not read by post: its terms are post_src)
        del Yq, zone
        tm['fin_core'] = round(time.perf_counter() - q, 3)

        mark('post')
        put_gate('g_post')
        q = time.perf_counter()
        ps = dag.take('post_src')
        Y2 = Y2.copy()
        ys_ = gaussian_filter(Y2, 1.5)
        mx_, mn_ = dag.pmap([lambda: maximum_filter(ys_, 15), lambda: minimum_filter(ys_, 15)])
        del ys_
        cr = Y2 > 0.5 * (mx_ + mn_)
        del mx_, mn_
        dis = cr != ps['cq']
        del cr
        lab_, n = label(dis)
        big = np.bincount(lab_.ravel()) >= 80; big[0] = False
        dis = big[lab_]; del lab_, big
        wpost = ps['w'] * gaussian_filter((~dis).astype(np.float32), 1.0)
        del dis
        Y2 = Y2 + wpost * (np.clip(Y2, ps['lo'], ps['hi']) - Y2)
        del wpost, ps
        wd = np.clip((0.22 - Y) / 0.17, 0, 1)
        Y2 = Y2 - 0.75 * wd * np.maximum(Y2 - Y, 0)
        del wd
        # fin_post(D, Y, Yq, Y2, zone, antiring=None, keep_blacks=0.0, chroma='srcwarm', Q=Q, src=(2.0, 0.9, 1.05))
        D = X
        del X
        Y2 = Y2.copy()
        dY = (Y2 - Y)[..., None]
        add = D + dY
        del dY
        gn = np.clip(Y2 / np.maximum(Y, 1e-4), 0.5, 2.0)[..., None]
        del Y2
        a_ = np.clip((Y - 0.004) / 0.012, 0, 1)[..., None]
        mul = a_ * D * gn + (1 - a_) * add
        del a_, gn
        sg, m0, m1 = (2.0, 0.9, 1.05)
        Cd = D - Y[..., None]
        bcs = dag.pmap([lambda c=c: gaussian_filter(Cd[..., c], sg) for c in range(3)] + [lambda: V.warm_gate(D)])
        del Cd, D
        bc = np.stack(bcs[:3], -1)
        rc = np.sqrt((bc ** 2).sum(-1)) / np.maximum(gaussian_filter(Y, sg), 0.04)
        del bc, Y
        rq = dag.take('rq')
        wk = V.smooth01((rc / np.maximum(rq, 1e-4) - m0) / (m1 - m0))
        del rc, rq
        wk = wk * bcs[3]
        del bcs
        out = (1 - wk[..., None]) * mul + wk[..., None] * add
        del add, mul, wk
        out = np.clip(out, 0, 1).astype(np.float32)
        tm['post'] = round(time.perf_counter() - q, 3)

        # ---- v4final.finish: clamp_r2 agree5 in 1024-row strips (K strips in flight, each strip's two targets concurrently)
        mark('clamp')
        put_gate('g_clamp')
        q = time.perf_counter()
        O = V.to_u8(out).astype(np.float32) / 255
        del out
        _ro(O)
        res = np.empty_like(O)
        dag.put('O', O)
        del O                     # the strips read O from the store; it is dropped after the last strip's combine
        ns = len(strips)
        for i in range(min(K, ns)):
            dag.put(f'go{i}', True)
        for i, (y0, a, b) in enumerate(strips):
            r = dag.take(f'cl{i}')
            res[y0:min(H, y0 + STRIP)] = r[y0 - a:y0 - a + min(STRIP, H - y0)]
            del r
            if i + K < ns:
                dag.put(f'go{i + K}', True)
        tm['clamp'] = round(time.perf_counter() - q, 3)

        # ---- csc_sky(res, Q, tol=0.03, dil=4, mode='gaps', rim=5)
        mark('glow')
        q = time.perf_counter()
        sref, sgate = dag.take('sky')
        info['sky_gate_px'] = int(np.count_nonzero(sgate > 0))
        Yr = V.luma(res)
        if sgate.any():
            ys = gaussian_filter(Yr, 1.5)
            ymx, ymn = dag.pmap([lambda: maximum_filter(ys, 31), lambda: minimum_filter(ys, 31)])
            del ys
            rb = np.clip((Yr - 0.5 * (ymx + ymn)) / np.maximum(0.1 * (ymx - ymn), 1e-3), 0, 1)
            darkc = Yr < 0.5 * (ymx + ymn)
            del ymx, ymn
            sgate = sgate * np.clip(gaussian_filter(binary_dilation(darkc, iterations=5).astype(np.float32), 1.0) * 1.3, 0, 1)
            del darkc
            Y2g = Yr - sgate * rb * np.maximum(Yr - (sref + 0.03), 0)
            del rb
        else:
            Y2g = Yr.copy()      # gate == +0 everywhere: gate * rb * max(.) == +0, so Y - that == Y exactly
        del sref, sgate
        out = np.clip(res * (Y2g / np.maximum(Yr, 1e-4))[..., None], 0, 1)
        del res, Y2g, Yr
        tm['glow'] = round(time.perf_counter() - q, 3)
        mark('end')
        tm['held_at_end'] = dag.held()      # values still in the store on the normal path: must be [] (tested)
        return out.astype(np.float32)
    finally:
        dag.close()                         # first: a task that ends during shutdown stores nothing and launches nothing
        ex.shutdown(wait=True, cancel_futures=True)
        dag.close()
        dag = ex = None
        tm['total'] = round(time.perf_counter() - t_all, 3)
