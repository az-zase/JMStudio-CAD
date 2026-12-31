import numpy as np


def bspline(p, w, extra, order, cyclic, endpoint, res=12):
    p, w, extra = np.asarray(p, float), np.asarray(w, float), np.asarray(extra, float)
    n = len(p)
    k = int(min(max(2, order), n))
    if cyclic:
        p, w, extra = (np.concatenate([a, a[:k - 1]]) for a in (p, w, extra))
        n = len(p)
    kn = np.arange(n + k, dtype=float)
    if endpoint and not cyclic:
        kn = np.concatenate([np.zeros(k), np.arange(1, n - k + 1), np.full(k, n - k + 1)]).astype(float)
    t0, t1 = kn[k - 1], kn[n]
    m = max(2, int(res * (n - k + 1)))
    t = np.linspace(t0, t1, m, endpoint=not cyclic)
    N = np.zeros((m, n + k - 1))
    for i in range(n + k - 1):
        N[:, i] = (t >= kn[i]) & (t < kn[i + 1])
    if not cyclic:
        last = np.nonzero(kn[:-1] < kn[1:])[0]
        last = last[last < n][-1]
        N[-1] = 0
        N[-1, last] = 1
    for d in range(2, k + 1):
        for i in range(n + k - d):
            a, b = kn[i + d - 1] - kn[i], kn[i + d] - kn[i + 1]
            N[:, i] = (0 if a == 0 else (t - kn[i]) / a * N[:, i]) + (0 if b == 0 else (kn[i + d] - t) / b * N[:, i + 1])
    B = N[:, :n] * w
    s = B.sum(1, keepdims=True)
    return B @ p / s, (B @ extra) / s[:, 0]
