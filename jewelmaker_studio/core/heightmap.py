import math
import struct

import numpy as np

from .analysis import _columns, _ragged
from .geometry import MeshData
from .math_utils import TAU, GeometryError


class HeightMap:
    def __init__(self, z, res_x, res_y, kind, info=None):
        self.z, self.res_x, self.res_y, self.kind, self.info = z, res_x, res_y, kind, info or {}

    @property
    def size(self):
        ny, nx = self.z.shape
        return nx * self.res_x, ny * self.res_y

    @property
    def range(self):
        k = np.isfinite(self.z)
        return (float(self.z[k].min()), float(self.z[k].max())) if k.any() else (0.0, 0.0)

    def filled(self, floor):
        return np.where(np.isfinite(self.z), self.z, floor)


def flat(v, t, res, top=True, margin=0.0):
    v = np.asarray(v, float)
    if not top:
        v = v * [-1, 1, -1]
    ext = np.ptp(v, axis=0)
    if max(ext[:2]) / res > 6000:
        raise GeometryError("Слишком мелкий шаг карты: увеличьте его")
    col, z, _s, _f, lo, nx, ny = _columns(v, t, res)
    H = np.full(nx * ny, -np.inf)
    np.maximum.at(H, col, z)
    H = H.reshape(ny, nx)
    base = float(v[:, 2].min())
    H = np.where(np.isfinite(H), H - base, np.nan)
    p = int(round(margin / res))
    if p:
        H = np.pad(H, p, constant_values=np.nan)
    return HeightMap(H, res, res, "FLAT", {"top": top, "depth": float(ext[2])})


def _cast(v, t, res_a, res_y, outer):
    p = v[t]
    a = np.arctan2(p[:, :, 0], p[:, :, 2])
    a = a[:, :1] + (a - a[:, :1] + math.pi) % TAU - math.pi
    n_a = int(round(TAU / res_a))
    y0 = float(v[:, 1].min()) + res_y * .5
    n_y = max(1, int(math.floor((float(v[:, 1].max()) - y0) / res_y)) + 1)
    a0 = np.ceil((a.min(1) + math.pi) / res_a - .5).astype(np.int64)
    a1 = np.floor((a.max(1) + math.pi) / res_a - .5).astype(np.int64)
    r0 = np.ceil((p[:, :, 1].min(1) - y0) / res_y).astype(np.int64)
    r1 = np.floor((p[:, :, 1].max(1) - y0) / res_y).astype(np.int64)
    sa, sr = np.maximum(a1 - a0 + 1, 0), np.maximum(r1 - r0 + 1, 0)
    cnt = sa * sr
    keep = np.nonzero(cnt)[0]
    fill = -np.inf if outer else np.inf
    H = np.full(n_a * n_y, fill)
    hits = np.zeros(n_a * n_y, np.int32)
    cs = np.cumsum(cnt[keep])
    i = 0
    while i < len(keep):
        base = cs[i - 1] if i else 0
        j = max(i + 1, int(np.searchsorted(cs, base + 3_000_000, side="right")))
        f = keep[i:j]
        own, k = _ragged(cnt[f])
        f = f[own]
        ia, iy = a0[f] + k % sa[f], r0[f] + k // sa[f]
        ang = (ia + .5) * res_a - math.pi
        y = y0 + iy * res_y
        T = p[f]
        e1, e2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
        d = np.stack([np.sin(ang), np.zeros(len(f)), np.cos(ang)], 1)
        o = np.stack([np.zeros(len(f)), y, np.zeros(len(f))], 1)
        h = np.cross(d, e2)
        det = np.sum(e1 * h, 1)
        ok = np.abs(det) > 1e-14
        inv = 1 / np.where(ok, det, 1)
        s = o - T[:, 0]
        u = inv * np.sum(s * h, 1)
        q = np.cross(s, e1)
        w = inv * np.sum(d * q, 1)
        r = inv * np.sum(e2 * q, 1)
        ok &= (u >= -1e-9) & (w >= -1e-9) & (u + w <= 1 + 1e-9) & (r > 0)
        idx = (iy * n_a + ia % n_a)[ok]
        (np.maximum if outer else np.minimum).at(H, idx, r[ok])
        np.add.at(hits, idx, 1)
        i = j
    H = np.where(np.isfinite(H), H, np.nan).reshape(n_y, n_a)
    return H, hits.reshape(n_y, n_a)


def bore_radius(v, t):
    H, hits = _cast(v, t, math.radians(2), max(float(np.ptp(v[:, 1])) / 40, 1e-3), False)
    k = np.isfinite(H)
    if not k.any() or (hits[k] % 2).any() and (hits[k] % 2).mean() > .2:
        return 0.0
    return float(np.nanmin(H))


def unroll(v, t, res, outer=True, base=None):
    v = np.asarray(v, float)
    r = bore_radius(v, t) if base is None else base
    if r <= 0:
        raise GeometryError("Развёртка возможна только для кольца: вдоль оси Y должно быть отверстие")
    n = max(64, int(round(TAU * r / res)))
    if n > 8000:
        raise GeometryError("Слишком мелкий шаг карты: увеличьте его")
    H, hits = _cast(v, t, TAU / n, res, outer)
    k = np.isfinite(H)
    under = float((hits[k] > 2).mean()) if k.any() else 0.0
    z = H - r if outer else r - H
    return HeightMap(z, TAU * r / n, res, "RING_OUT" if outer else "RING_IN",
                     {"radius": r, "diameter": 2 * r, "length": TAU * r, "undercut": under})


def write_tiff16(path, hm, z_max=None, floor=0.0, dpi_mm=True):
    z = hm.filled(floor)
    top = float(np.max(z)) if z_max is None else z_max
    span = max(top - floor, 1e-6)
    px = np.clip(np.round((z - floor) / span * 65535), 0, 65535).astype("<u2")[::-1]
    h, w = px.shape
    data = px.tobytes()
    off = 8
    tail = off + len(data)
    rx, ry = 10 / hm.res_x, 10 / hm.res_y
    ent = [(256, 4, 1, w), (257, 4, 1, h), (258, 3, 1, 16), (259, 3, 1, 1), (262, 3, 1, 1), (273, 4, 1, off), (274, 3, 1, 1), (277, 3, 1, 1),
           (278, 4, 1, h), (279, 4, 1, len(data)), (282, 5, 1, None), (283, 5, 1, None), (296, 3, 1, 3)]
    ifd = tail
    extra = ifd + 2 + len(ent) * 12 + 4
    out = struct.pack("<H", len(ent))
    rat = b""
    for tag, typ, n, val in ent:
        if typ == 5:
            v = rx if tag == 282 else ry
            out += struct.pack("<HHII", tag, typ, n, extra + len(rat))
            rat += struct.pack("<II", int(round(v * 10000)), 10000)
        elif typ == 3:
            out += struct.pack("<HHIHH", tag, typ, n, val, 0)
        else:
            out += struct.pack("<HHII", tag, typ, n, val)
    with open(path, "wb") as f:
        f.write(struct.pack("<2sHI", b"II", 42, ifd))
        f.write(data)
        f.write(out + struct.pack("<I", 0) + rat)
    return top


def relief_mesh(hm, floor=0.0, back=1.0, step=1):
    z = hm.filled(floor)[::step, ::step]
    ny, nx = z.shape
    if nx < 2 or ny < 2:
        raise GeometryError("Карта слишком мала для рельефа")
    x = np.arange(nx) * hm.res_x * step
    y = np.arange(ny) * hm.res_y * step
    X, Y = np.meshgrid(x, y)
    top = np.column_stack([X.ravel(), Y.ravel(), z.ravel()])
    low = np.column_stack([X.ravel(), Y.ravel(), np.full(nx * ny, min(floor, float(z.min())) - back)])
    i = (np.arange(ny - 1)[:, None] * nx + np.arange(nx - 1)[None]).ravel()
    q = np.stack([i, i + 1, i + nx + 1, i + nx], 1)
    n = nx * ny
    rim = np.concatenate([np.arange(nx - 1), np.arange(ny - 1) * nx + nx - 1, (ny - 1) * nx + np.arange(nx - 1, 0, -1), np.arange(ny - 1, 0, -1) * nx])
    nxt = np.roll(rim, -1)
    side = np.stack([rim + n, nxt + n, nxt, rim], 1)
    return MeshData(np.vstack([top, low]), np.vstack([q, q[:, ::-1] + n, side])).oriented()
