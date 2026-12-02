"""Halo Reduction (beta) on the classic executor (v6), off by default:
the whole-image finish of 5.0.1's v4_finish (v4finish.py, imported and unchanged) with the
'edge3f' clamp, as 08a5fc28's v4_finish(..., dehalo='edge3f') makes it (tests/fixtures/halo2_v4finish_08a5fc28.py,
the frozen oracle): the edge3 clamp on post's luma after keep_blacks (its change kept), then _final_clamp3 on the
finish's final RGB (the luma, then the opponent chroma of every pixel the clamps changed), with the reference the bilinear
of the source (pre for a first pass; for a later pass the anchor, the ORIGINAL job input at this pass's input frame, with
anchor_factor = output px per original px) and the thin-line guard DEHALO3_GUARD ('fringe').

It runs on the LAST pass of a job only (engine/graph_v5t.apply_halo_reduction sets this node's inputs on that pass), on the
whole image in one call (never in the classic 1024-row strips), and is imported only when ClaudeV4Finish
runs with dehalo 'edge3f', so with the option off the node pack runs exactly 5.0.1's code. The Large-image engine's finish
runs the same clamp in bands (node_pack/claude_banded/bxf/dehalo.py); tests/worker/test_halo_classic.py checks this module
against the oracle (0 differing values) and against that banded finish.

What it is, plainly (the halo record: "STATUS: NOT FIXED"): the halo at edges of geometry is reduced, not removed; at 4x a thin
dark line can turn two-tone (D-A), a restored dark rim beside a white strip can stay grey (D-D), and some edges on 4x test
cards are slightly softer, below the floors (D-K).

The functions from DEHALO to _final_clamp3 are copied from the oracle verbatim (its development dumps dropped). Every other
step is 5.0.1's own function from v4finish.py, called as 5.0.1's v4_finish calls it ('edge3f' keeps 5.0.1's zoom mode)."""
import math

import numpy as np
import torch
from PIL import Image
from scipy.ndimage import gaussian_filter, binary_dilation, maximum_filter, minimum_filter, label

from . import v4finish as V
from .v4finish import luma

PORTED_FROM = '08a5fc28 node_pack/claude_creative/v4finish.py'
MODE = 'edge3f'                     # the one mode the option runs


# --- copied from 08a5fc28's v4finish.py (the oracle), development dumps dropped ----------------------------------
DEHALO = dict(c_edge=0.10, coh_min=0.5, len_min=12.0, pad=1, tol=0.006, kstd=1.0, line_d=0.03)


def _orient(Yref, sd, si):
    """Dominant gradient direction (radians; x = columns, y = rows) and coherence of the structure tensor of Yref."""
    gx = gaussian_filter(Yref, sd, order=(0, 1))
    gy = gaussian_filter(Yref, sd, order=(1, 0))
    jxx, jyy, jxy = gaussian_filter(gx * gx, si), gaussian_filter(gy * gy, si), gaussian_filter(gx * gy, si)
    theta = 0.5 * np.arctan2(2 * jxy, jxx - jyy)
    disc = np.sqrt(((jxx - jyy) * 0.5) ** 2 + jxy * jxy)
    coh = (2 * disc / (jxx + jyy + 1e-12)) ** 2
    return theta.astype(np.float32), coh.astype(np.float32), gx, gy


LINE_BINS, LINE_HALF = 90, 0.35


def _line_weights(th, sig, half=LINE_HALF):
    """Integer offsets (dy, dx) and weights of a tangent mean at gradient direction th: every pixel of the window whose
    distance from the tangent line is under `half` px, weighted by a triangle in that distance and a Gaussian (sigma sig)
    along the line, as an edge-spread profile is binned by exact distance."""
    K = max(1, int(math.ceil(2.5 * sig)))
    oy, ox = np.mgrid[-K:K + 1, -K:K + 1].astype(np.float32)
    dn = oy * math.sin(th) + ox * math.cos(th)            # across the edge (normal (y, x) = (sin, cos))
    dt = oy * math.cos(th) - ox * math.sin(th)            # along the edge
    wgt = np.exp(-dt * dt / (2 * sig * sig)) * np.clip(1 - np.abs(dn) / half, 0, 1)
    sel = wgt > 1e-3
    wv = (wgt[sel] / wgt[sel].sum()).astype(np.float32)
    return oy[sel].astype(np.int64), ox[sel].astype(np.int64), wv


def _line_neff(sig):
    """The smallest effective number of pixels in a tangent mean over all orientations."""
    return min(float(1.0 / (w * w).sum()) for w in
               (_line_weights(-np.pi / 2 + (b + 0.5) * np.pi / LINE_BINS, sig)[2] for b in range(LINE_BINS)))


def _line_mean(A, ys, xs, theta, sig):
    """Mean of A along the edge tangent through each pixel (ys, xs) from whole pixels only (_line_weights), so a 1-2 px rim
    keeps its height (an interpolated sample would average it with the ramp). theta: the gradient direction per pixel
    (radians), binned into LINE_BINS orientations."""
    H, W = A.shape
    bins = (((theta + np.pi / 2) / np.pi) * LINE_BINS).astype(np.int64) % LINE_BINS
    out = np.empty(ys.shape, np.float32)
    order = np.argsort(bins, kind='stable')
    starts = np.searchsorted(bins[order], np.arange(LINE_BINS + 1))
    for bi in range(LINE_BINS):
        idx = order[starts[bi]:starts[bi + 1]]
        if idx.size == 0:
            continue
        dys, dxs, wv = _line_weights(-np.pi / 2 + (bi + 0.5) * np.pi / LINE_BINS, sig)
        y0, x0 = ys[idx].astype(np.int64), xs[idx].astype(np.int64)
        acc = np.zeros(idx.size, np.float32)
        for w_, dy, dx in zip(wv, dys, dxs):
            acc += w_ * A[np.clip(y0 + dy, 0, H - 1), np.clip(x0 + dx, 0, W - 1)]
        out[idx] = acc
    return out


def geometry_edges(Yref, gx, gy, coh, f, c_edge, coh_min, len_min, coord64=False):
    """Edges of geometry in the reference: non-maximum-suppressed gradient pixels with a step of >= c_edge (luma) across
    +-1.5 f px, locally coherent (>= coh_min), in 8-connected runs of >= len_min px. Bool map at output size."""
    from scipy.ndimage import map_coordinates
    mag = np.hypot(gx, gy)
    ys, xs = np.nonzero(mag >= 0.25 * c_edge / max(1.0, f))
    m = mag[ys, xs]
    nx_, ny_ = gx[ys, xs] / np.maximum(m, 1e-9), gy[ys, xs] / np.maximum(m, 1e-9)
    ct = np.float64 if coord64 else np.float32     # float64: a sample's weights do not depend on where the array starts
    yf, xf = ys.astype(ct), xs.astype(ct)
    mp = map_coordinates(mag, [yf + ny_, xf + nx_], order=1, mode='nearest', prefilter=False)
    mm = map_coordinates(mag, [yf - ny_, xf - nx_], order=1, mode='nearest', prefilter=False)
    keep = (m >= mp) & (m > mm)
    ys, xs, nx_, ny_, yf, xf = ys[keep], xs[keep], nx_[keep], ny_[keep], yf[keep], xf[keep]
    d = 1.5 * f
    con = (map_coordinates(Yref, [yf + d * ny_, xf + d * nx_], order=1, mode='nearest', prefilter=False)
           - map_coordinates(Yref, [yf - d * ny_, xf - d * nx_], order=1, mode='nearest', prefilter=False))
    sel = (con >= c_edge) & (coh[ys, xs] >= coh_min)
    e = np.zeros(Yref.shape, bool)
    e[ys[sel], xs[sel]] = True
    lab_, n = label(e, structure=np.ones((3, 3), bool))
    if n:
        ok = np.bincount(lab_.ravel()) >= len_min
        ok[0] = False
        e = ok[lab_]
    return e


def _gpool(x, s, oy=0, H_full=None):
    """Gaussian blur of sigma s (s > 8) through a pooled grid ANCHORED TO THE WHOLE IMAGE: cells of
    q = int(s // 4) px start at the image's row 0 and column 0, so a full-width band of rows [oy, oy + h) of an image of
    H_full rows gives the whole image's values on its rows wherever the band carries edge_profile_clamp_reach() rows of
    real image above and below. (g() starts its grid at the array's own first row and zooms back to the array's own size,
    so a band of it differs from the whole image everywhere.)
    Cells past the image's last row or column repeat it (as g()'s 'edge' padding); a band's partial cells at a cut are left
    out. Cell means are summed in a fixed order (rows, then columns, float64), the grid is blurred by gaussian_filter
    (sigma s / q) and read back bilinearly at every pixel centre, clamped to the end cells."""
    x = np.asarray(x, np.float32)
    h, w = x.shape
    oy = int(oy)
    H_full = h + oy if H_full is None else int(H_full)
    if s <= 8:
        return gaussian_filter(x, s)
    q = int(s // 4)
    c0 = -(-oy // q)
    c1 = -(-H_full // q) if oy + h >= H_full else (oy + h) // q
    if c1 - c0 < 2:
        raise ValueError(f'_gpool: a band of {h} rows at row {oy} holds under two cells of {q} rows')
    r0, r1 = c0 * q - oy, c1 * q - oy
    xr = x[r0:min(r1, h)]
    if r1 > h:
        xr = np.concatenate([xr, np.repeat(xr[-1:], r1 - h, 0)], 0)
    Wp = -(-w // q) * q
    if Wp > w:
        xr = np.concatenate([xr, np.repeat(xr[:, -1:], Wp - w, 1)], 1)
    nr, nc = c1 - c0, Wp // q
    a3 = xr.reshape(nr, q, Wp)
    acc = np.zeros((nr, Wp), np.float64)
    for i in range(q):
        acc += a3[:, i, :]
    a4 = acc.reshape(nr, nc, q)
    cells = np.zeros((nr, nc), np.float64)
    for j in range(q):
        cells += a4[:, :, j]
    y = gaussian_filter((cells / (q * q)).astype(np.float32), s / q).astype(np.float64)
    t = np.clip((np.arange(oy, oy + h, dtype=np.float64) + 0.5) / q - 0.5 - c0, 0, nr - 1)
    i0 = np.minimum(np.floor(t).astype(np.int64), nr - 2)
    ft = (t - i0)[:, None]
    rows = y[i0] * (1 - ft) + y[i0 + 1] * ft
    if nc < 2:
        return np.repeat(rows[:, :1], w, 1).astype(np.float32)
    u = np.clip((np.arange(w, dtype=np.float64) + 0.5) / q - 0.5, 0, nc - 1)
    j0 = np.minimum(np.floor(u).astype(np.int64), nc - 2)
    fu = (u - j0)[None, :]
    return (rows[:, j0] * (1 - fu) + rows[:, j0 + 1] * fu).astype(np.float32)


DEHALO3 = dict(DEHALO, kh=2.5, rho_l=0.02)


DEHALO3_GUARDS = ('bil', 'fringe', 'srcwin', 'fringe_srcwin')


DEHALO3_GUARD = {'first': 'fringe', 'later': 'fringe'}


def _src_index(n_out, n_src, o0=0, n_full=None):
    """The source index (nearest, no interpolation) of output rows (columns) o0 .. o0 + n_out of n_full output rows."""
    n_full = n_out + o0 if n_full is None else int(n_full)
    t = (np.arange(o0, o0 + n_out, dtype=np.float64) + 0.5) * n_src / n_full
    return np.minimum(t.astype(np.int64), n_src - 1)


def _bilinear_rows(a, H_full, W, oy=0, h=None):
    """torch's bilinear (align_corners=False, no antialias) of a [hs, ws] or [hs, ws, c] array to H_full x W, for output
    rows oy .. oy + h only, computed in float64 from global coordinates (a band gives the whole image's rows)."""
    a = np.asarray(a, np.float32)
    hs, ws = a.shape[:2]
    h = H_full - oy if h is None else int(h)
    sy = np.maximum((np.arange(oy, oy + h, dtype=np.float64) + 0.5) * hs / H_full - 0.5, 0)
    sx = np.maximum((np.arange(W, dtype=np.float64) + 0.5) * ws / W - 0.5, 0)
    y0 = np.minimum(np.floor(sy).astype(np.int64), hs - 1)
    x0 = np.minimum(np.floor(sx).astype(np.int64), ws - 1)
    y1, x1 = np.minimum(y0 + 1, hs - 1), np.minimum(x0 + 1, ws - 1)
    fy, fx = sy - y0, sx - x0
    ex = (slice(None),) + (None,) * (a.ndim - 1)
    fy, fx = fy[ex], fx[(None, slice(None)) + (None,) * (a.ndim - 2)]
    a64 = a.astype(np.float64)
    r0 = a64[y0][:, x0] * (1 - fx) + a64[y0][:, x1] * fx
    r1 = a64[y1][:, x0] * (1 - fx) + a64[y1][:, x1] * fx
    return (r0 * (1 - fy) + r1 * fy).astype(np.float32)


def _clamp_geometry(Yref, f, p):
    """Where the round-2 clamp acts (edges of geometry of Yref and their orientation; as edge_profile_clamp), or None."""
    f = float(max(f, 1.0))
    r = max(3, int(round(1.5 * f)))
    sig_t = 2.0 * f
    K = max(1, int(math.ceil(2.5 * sig_t)))
    theta, coh, gx, gy = _orient(Yref, max(1.0, 0.5 * f), max(2.0, f))
    e = geometry_edges(Yref, gx, gy, coh, f, p['c_edge'], p['coh_min'], p['len_min'] * f, coord64=True)
    del gx, gy, coh
    if not e.any():
        return None
    w = np.clip(gaussian_filter(binary_dilation(e, iterations=r + int(p['pad'])).astype(np.float32), 1.0) * 1.5, 0, 1)
    del e
    act = w > 0.01
    near = binary_dilation(act, iterations=K)
    return dict(f=f, r=r, sig_t=sig_t, off_sigma=12.0 * f, theta=theta, w=w, act=act, near=near)


def _clamp_channel(A2, Aenv, g, p, oy=0, H_full=None, guard='bil', Ysrc=None, sel=None):
    """The edge3 removal on one channel A2 (luma, or one opponent chroma) against the non-ringing reference Aenv of the same
    channel, at the geometry g (_clamp_geometry). sel (optional bool map): compute only at the active pixels inside it
    (every value there is the unrestricted call's: the tone and texture fields still use the whole zone, and the tangent
    means and the envelope are computed over sel's own neighbourhood); elsewhere A2 is returned unchanged. Returns float32."""
    blur = lambda x_, s_: _gpool(x_, s_, oy, H_full)
    H, W = A2.shape
    r, sig_t, theta, w, act, near = g['r'], g['sig_t'], g['theta'], g['w'], g['act'], g['near']
    if sel is not None:
        K = max(1, int(math.ceil(2.5 * sig_t)))
        near = binary_dilation(act & sel, iterations=K)
    ys, xs = np.nonzero(binary_dilation(near, iterations=r))
    R = Aenv.copy()                                           # the reference averaged along the edge tangent
    R[ys, xs] = _line_mean(Aenv, ys, xs, theta[ys, xs], sig_t)
    del ys, xs
    lo, hi = minimum_filter(R, 2 * r + 1), maximum_filter(R, 2 * r + 1)
    far = (~binary_dilation(act, iterations=r + 2)).astype(np.float32)
    den = blur(far, g['off_sigma'])
    off = np.where(den > 0.05, blur((A2 - Aenv) * far, g['off_sigma']) / np.maximum(den, 1e-6), 0.0).astype(np.float32)
    hp = A2 - gaussian_filter(A2, g['f'])
    tex = np.sqrt(np.maximum(np.where(den > 0.05, blur(hp * hp * far, g['off_sigma']) / np.maximum(den, 1e-6),
                                      blur(hp * hp, g['off_sigma'])), 0)).astype(np.float32)
    del hp, far, den
    tol = (p['tol'] + p['kstd'] * tex / math.sqrt(_line_neff(sig_t))).astype(np.float32)
    ya, xa = np.nonzero(act if sel is None else act & sel)
    offa, tola, texa = off[ya, xa], tol[ya, xa], tex[ya, xa]
    loa, hia = lo[ya, xa] + offa - tola, hi[ya, xa] + offa + tola
    del off, tol, tex, lo, hi
    if guard in ('srcwin', 'fringe_srcwin'):
        Sn = np.asarray(Ysrc, np.float32)[_src_index(H, Ysrc.shape[0], oy, H_full)][:, _src_index(W, Ysrc.shape[1])]
        fla = np.minimum(minimum_filter(Sn, 2 * r + 1)[ya, xa] + offa - tola, loa)
        fha = np.maximum(maximum_filter(Sn, 2 * r + 1)[ya, xa] + offa + tola, hia)
        del Sn
    tha = theta[ya, xa]
    a2 = A2[ya, xa]
    P = _line_mean(A2, ya, xa, tha, sig_t)
    E = P - np.clip(P, loa, hia)                              # the excess of the along-edge mean profile
    from scipy.ndimage import map_coordinates
    sx, cy = np.sin(tha).astype(np.float64), np.cos(tha).astype(np.float64)
    yaf, xaf = ya.astype(np.float64), xa.astype(np.float64)
    Rm = map_coordinates(R, [yaf - r * sx, xaf - r * cy], order=1, mode='nearest', prefilter=False)
    Rp = map_coordinates(R, [yaf + r * sx, xaf + r * cy], order=1, mode='nearest', prefilter=False)
    Rc = R[ya, xa]
    ld = float(p['line_d'])
    keep_lift = np.clip(1 - (Rc - np.maximum(Rm, Rp)) / ld, 0, 1)        # 0 on a light line of the reference
    keep_drop = np.clip(1 - (np.minimum(Rm, Rp) - Rc) / ld, 0, 1)        # 0 on a dark line of the reference
    del Rm, Rp, Rc
    if guard in ('fringe', 'fringe_srcwin'):                   # the guard holds only on the source's own line pixels
        Ys_ = np.asarray(Ysrc, np.float32)
        hs, ws = Ys_.shape
        Hf = H + oy if H_full is None else int(H_full)

        def sn(yy, xx):
            iy = np.clip(((oy + yy + 0.5) * hs / Hf).astype(np.int64), 0, hs - 1)
            ix = np.clip(((xx + 0.5) * ws / W).astype(np.int64), 0, ws - 1)
            return Ys_[iy, ix]
        Sc, Sm, Sp = sn(yaf, xaf), sn(yaf - r * sx, xaf - r * cy), sn(yaf + r * sx, xaf + r * cy)
        keep_lift = 1 - (1 - keep_lift) * np.clip((Sc - np.maximum(Sm, Sp)) / ld, 0, 1)
        keep_drop = 1 - (1 - keep_drop) * np.clip((np.minimum(Sm, Sp) - Sc) / ld, 0, 1)
        del Sc, Sm, Sp
    El = P - np.clip(P, fla, fha) if guard in ('srcwin', 'fringe_srcwin') else np.zeros_like(P)
    Ep = keep_lift * np.maximum(E, 0) + (1 - keep_lift) * np.maximum(El, 0)
    Em = keep_drop * np.minimum(E, 0) + (1 - keep_drop) * np.minimum(El, 0)
    h = a2 - P                                                # the pixel's own along-edge high-pass (its grain)
    b = float(p['kh']) * texa + tola                          # the texture level it keeps
    gp = np.clip(Ep / np.maximum(tola, 1e-6), 0, 1)           # a bead's cap fades in with the shared excess
    gm = np.clip(-Em / np.maximum(tola, 1e-6), 0, 1)
    rem = w[ya, xa] * (Ep + gp * np.maximum(h - b, 0) + Em + gm * np.minimum(h + b, 0))
    out = A2.copy()
    out[ya, xa] = a2 - rem
    return out


def edge_profile_clamp3(Y2, Yref, f, p=None, oy=0, H_full=None, Ysrc=None, guard='bil'):
    """The 'edge3' clamp: edge_profile_clamp's envelope, tone offset, allowance and zone (pooled fields, the
    original as reference), with the grain kept (an offset smooth along the edge, the pixel's own along-edge high-pass up to
    kh x the texture level) and the thin-line guard `guard` (DEHALO3_GUARDS). Ysrc: the source luma at its OWN resolution
    (the pass input for a first pass, the anchor at its own frame for a later pass), for the guards other than 'bil'.
    oy, H_full: Y2's first row and the whole image's rows (a band). Returns Y2 itself where no edge of geometry exists."""
    if guard not in DEHALO3_GUARDS:
        raise ValueError(f'edge_profile_clamp3: guard must be one of {DEHALO3_GUARDS} (got {guard!r})')
    if guard != 'bil' and Ysrc is None:
        raise ValueError(f'edge_profile_clamp3: guard {guard!r} needs Ysrc, the source at its own resolution')
    p = {**DEHALO3, **(p or {})}
    Y2 = np.asarray(Y2, np.float32)
    g = _clamp_geometry(np.asarray(Yref, np.float32), f, p)
    if g is None:
        return Y2
    return _clamp_channel(Y2, np.asarray(Yref, np.float32), g, p, oy, H_full, guard, Ysrc)


def _final_clamp3(out, ref, dYp=None, oy=0, H_full=None):
    """'edge3f': the edge3 clamp once more on the finish's final RGB, the luma change added to every channel; then each
    opponent chroma channel (R' - Y', B' - Y') of every pixel either clamp changed goes through the same clamp against the
    source's chroma (bilinear of the source RGB), in the proportion rho = |luma removed| / rho_l (post's dYp + this one's),
    capped at 1; G' keeps the luma. ref = (Yref at output size, f, source luma at its own size, source RGB at its own size,
    guard). Unchanged pixels are the finish's own, bit for bit; with no edge of geometry `out` itself is returned."""
    if ref is None:
        return out
    p = dict(DEHALO3)
    out = np.asarray(out, np.float32)
    H, W = out.shape[:2]
    Hf = H + oy if H_full is None else int(H_full)
    Yref = np.asarray(ref[0], np.float32)
    g = _clamp_geometry(Yref, ref[1], p)
    if g is None:
        return out
    Y = luma(out).astype(np.float32)
    Y2 = _clamp_channel(Y, Yref, g, p, oy, H_full, ref[4], ref[2])
    res = np.clip(out + (Y2 - Y)[..., None], 0, 1).astype(np.float32)
    dYt = Y2 - Y if dYp is None else (Y2 - Y) + np.asarray(dYp, np.float32)
    rho = np.clip(np.abs(dYt) / float(p['rho_l']), 0, 1).astype(np.float32)
    del dYt
    if rho.any():
        Yr = luma(res).astype(np.float32)
        Sr = np.asarray(ref[3], np.float32)
        Ys = luma(Sr).astype(np.float32)
        for c in (0, 2):
            Cref = _bilinear_rows(Sr[..., c] - Ys, Hf, W, oy, H)
            C0 = res[..., c] - Yr
            Cn = _clamp_channel(C0, Cref, g, p, oy, H_full, 'bil', None, sel=rho > 0)
            res[..., c] = Yr + C0 + rho * (Cn - C0)
            del Cref, C0, Cn
        res[..., 1] = (Yr - 0.2126 * res[..., 0] - 0.0722 * res[..., 2]) / 0.7152
        res = np.clip(res, 0, 1).astype(np.float32)
    return res


# --- the finish ----------------------------------------------------------------------------------------------------------
def post_halo(D, Y, Yq, Y2, zone, Q, ar='plain', kb=0.75, kb_pre=False, chroma='mul', ar_min=200, dehalo=None, dctx=None):
    """5.0.1's post (v4finish.post) with the revised clamp after keep_blacks, as the oracle's post(...,
    dehalo_smooth='r3'): dehalo = (Yref, f, source luma, source RGB, guard); the clamp's luma change is left in dctx['dY']
    for the final clamp."""
    Y2 = Y2.copy()
    if ar:
        r, tol = 3, 0.04
        az = binary_dilation(zone, iterations=r + 2); w = gaussian_filter(az.astype(np.float32), 1.5)
        lo, hi = minimum_filter(Yq, 2 * r + 1) - tol, maximum_filter(Yq, 2 * r + 1) + tol
        if ar in ('agree', 'agree2'):
            ys_, qs_ = gaussian_filter(Y2, 1.5), gaussian_filter(Yq, 1.5)
            cr = Y2 > 0.5 * (maximum_filter(ys_, 15) + minimum_filter(ys_, 15))
            cq = Yq > 0.5 * (maximum_filter(qs_, 15) + minimum_filter(qs_, 15))
            dis = cr != cq
            if ar == 'agree2':
                lab_, n = label(dis)
                big = np.bincount(lab_.ravel()) >= ar_min; big[0] = False
                dis = big[lab_]; del lab_
            w = w * gaussian_filter((~dis).astype(np.float32), 1.0)
        Y2 = Y2 + w * (np.clip(Y2, lo, hi) - Y2)
    if kb:
        wd = np.clip((0.22 - Y) / 0.17, 0, 1)
        if kb_pre == 'narrow':
            wd = wd * np.maximum(np.clip((0.22 - gaussian_filter(Yq, 2.0)) / 0.17, 0, 1), np.clip((Y - 0.06) / 0.04, 0, 1))
        elif kb_pre:
            wd = wd * np.clip((0.22 - gaussian_filter(Yq, 2.0)) / 0.17, 0, 1)
        Y2 = Y2 - kb * wd * np.maximum(Y2 - Y, 0)
    if dehalo is not None:
        Y2b = Y2
        Y2 = edge_profile_clamp3(Y2, dehalo[0], dehalo[1], Ysrc=dehalo[2], guard=dehalo[4])
        if dctx is not None:
            dctx['dY'] = (Y2 - Y2b).astype(np.float32)
        del Y2b
    return V.fin_post(D, Y, Yq, Y2, zone, antiring=None, keep_blacks=0.0, chroma=chroma, Q=Q, src=(2.0, 0.9, 1.05))


def v4_finish_halo(creative, structure, init, pre, protect=None, *, smooth=(0.3, 0.6), protect_dilate=12,
                   protect_feather=4.0, islands=True, chroma_clamp=True, keep_blacks='pre_narrow', clamp='lead', lf='hyb',
                   glow=None, fin_b0_hi=None, release=None, island_after_lf=False, anchor=None, anchor_factor=None):
    """5.0.1's v4_finish (same arguments, same steps) with Halo Reduction (beta): the oracle's v4_finish(...,
    dehalo='edge3f', anchor=anchor, anchor_factor=anchor_factor). anchor: a later pass's original at the pass input's frame
    (H x W x 3 float in [0, 1], pre's size), with anchor_factor >= 1 (output px per original px); None for a first pass (the
    reference is pre, f = output / pre). Returns float32 HxWx3 in [0, 1]."""
    if (keep_blacks not in ('pre_narrow', 'render') or clamp not in ('lead', 'mm', 'agree5') or lf not in ('hyb', 'hybmin')
            or glow not in (None, 'none', 'skygaps')):
        raise ValueError('v4_finish: keep_blacks must be pre_narrow|render, clamp lead|mm|agree5, lf hyb|hybmin, glow None|skygaps')
    if anchor is not None and not (anchor_factor and float(anchor_factor) >= 1.0):
        raise ValueError(f'v4_finish: an anchor needs anchor_factor >= 1 (got {anchor_factor!r})')
    S = V._f32(creative, 'creative'); B = V._f32(structure, 'structure'); P_ = V._f32(pre, 'pre')
    H, W = S.shape[:2]
    if B.shape != S.shape:
        raise ValueError(f'v4_finish: structure {B.shape} != creative {S.shape}')
    if islands:
        I = V._f32(init, 'init')
        if I.shape != S.shape:
            raise ValueError(f'v4_finish: init {I.shape} != creative {S.shape}')
    A_ = None
    if anchor is not None:
        A_ = V._f32(anchor, 'anchor')
        if A_.shape[:2] != P_.shape[:2]:
            raise ValueError(f'v4_finish: the anchor {A_.shape[:2]} must be the pre size {P_.shape[:2]}')

    pre_t = torch.from_numpy(P_)
    m = V.v3g_map(pre_t, H, W, (smooth[0], smooth[1]))
    if protect is not None:
        pm = np.asarray(protect, dtype=np.float32)
        if pm.shape != P_.shape[:2]:
            raise ValueError(f'v4_finish: protect {pm.shape} must be at PRE resolution {P_.shape[:2]}')
        m = m * (1 - V.protect_gate(pm, H, W, protect_dilate, protect_feather, release=release))

    ref = torch.nn.functional.interpolate(pre_t.permute(2, 0, 1)[None], size=(H, W), mode='bicubic', align_corners=False,
                                          antialias=False)[0].permute(1, 2, 0).numpy()
    pre_im = Image.fromarray(np.clip(np.round(P_ * 255), 0, 255).astype(np.uint8))
    Q = np.asarray(pre_im.resize((W, H), Image.LANCZOS), dtype=np.float32) / 255
    gy, gx = np.gradient(V.tbb(luma(Q), 1)); G = {'edge_p985': float(np.percentile(np.sqrt(gx * gx + gy * gy), 98.5))}; del gx, gy

    mm = m.copy()
    mix = (mm[..., None] * S + (1 - mm[..., None]) * B).astype(np.float32)
    if islands:
        mixlf = V.lf_add(mix, ref, 0.0)
        whw = V.hardware_islands(mixlf, Q, cmap=mm, edge_t=G['edge_p985'])
        whw = V.colour_filter(whw, mixlf, Q)
        w = np.maximum(whw, V.litter_islands(Q, mm, G)); del mixlf, whw
        if not island_after_lf:
            mix = (w[..., None] * I + (1 - w[..., None]) * mix).astype(np.float32)
    X = (V.lf_hyb(mix, ref, 0.06) if lf == 'hyb' else V.lf_hyb_min(mix, ref, 0.06)); del mix

    if islands and island_after_lf:
        X = (w[..., None] * I + (1 - w[..., None]) * X).astype(np.float32)

    finp = V.FINP if fin_b0_hi is None else {**V.FINP, 'b0': (V.FINP['b0'][0], float(fin_b0_hi))}
    Y, Yq, Y2, zone = V.fin_core(X, Q, finp)
    up = lambda a_: torch.nn.functional.interpolate(torch.from_numpy(np.ascontiguousarray(luma(a_)))[None, None],
                                                    size=(H, W), mode='bilinear', align_corners=False,
                                                    antialias=False)[0, 0].numpy().astype(np.float32)
    src3 = P_ if A_ is None else A_
    dh = (up(src3), H / P_.shape[0] if A_ is None else float(anchor_factor), luma(src3).astype(np.float32), src3,
          DEHALO3_GUARD['first' if A_ is None else 'later'])
    del src3
    dctx = {}
    out = post_halo(X, Y, Yq, Y2, zone, Q, ar='agree2', kb_pre='narrow' if keep_blacks == 'pre_narrow' else False,
                    chroma='srcwarm', ar_min=80, dehalo=dh, dctx=dctx)
    fin = lambda o_: _final_clamp3(o_, dh, dctx.get('dY'))
    glow = glow == 'skygaps'
    if chroma_clamp and clamp == 'agree5':
        out, _ = V.finish(V.to_u8(out).astype(np.float32) / 255, Q, 'agree5', glow)
        return fin(out)
    if chroma_clamp:
        if clamp == 'lead':
            out = V.chroma_hc2(out, Q, warm=V.WARM)
        else:
            out = V.chroma_mm(V.to_u8(out).astype(np.float32) / 255, Q)
    if glow:
        out, _ = V.csc_sky(V.to_u8(out).astype(np.float32) / 255, Q, tol=0.03, dil=4, mode='gaps', rim=5)
    return fin(out)
