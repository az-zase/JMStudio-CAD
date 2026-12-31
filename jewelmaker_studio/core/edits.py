import json
import math
from dataclasses import replace

import numpy as np

from .geometry import tile

KINDS = "GSHBUI"
TITLES = {"G": "камней", "S": "выемок", "H": "ножек и бортов", "B": "деталей", "U": "звеньев и штифтов", "I": "мест раскладки"}
CORE = .55
SHARED = {"Корнеры", "Корнеры ореола", "Общие крапаны", "Канал", "Борт канала"}
HOLD = SHARED | {"Каст", "Глухой каст", "Крапаны", "Донце"}


def load(text):
    try:
        d = json.loads(text) if text else {}
    except ValueError:
        d = {}
    return {k: {x: r for x, r in d.get(k, {}).items() if x in KINDS and r.get("at")} for k in ("del", "mov")}


def dump(st):
    d = {k: {x: r for x, r in st.get(k, {}).items() if r["at"]} for k in ("del", "mov")}
    d = {k: r for k, r in d.items() if r}
    return json.dumps(d, ensure_ascii=False, separators=(",", ":")) if d else ""


def empty(st):
    return not any(r["at"] for k in ("del", "mov") for r in st.get(k, {}).values())


def _mid(m):
    return (m.verts.min(0) + m.verts.max(0)) / 2


def linked(b):
    return {i for u in b.units for i in u[0]}


def items(b, kind):
    if kind == "G":
        n, c = [""] * len(b.anchors), [a.matrix[:3, 3] for a in b.anchors]
    elif kind == "I":
        n, c = [""] * len(b.instances), [np.asarray(m)[:3, 3] for m in b.instances]
    elif kind == "S":
        n, c = [""] * len(b.cutters), [_mid(m) for m in b.cutters]
    elif kind == "H":
        n, c = [x for x, _ in b.holders], [_mid(m) for _, m in b.holders]
    elif kind == "B":
        skip = linked(b)
        own = [x for i, x in enumerate(b.solids) if i not in skip]
        n, c = [x for x, _ in own], [_mid(m) for _, m in own]
    else:
        n, c = [], []
        for ids, parts, mats in b.units:
            v = np.vstack([m.verts for m in parts])
            p = np.append((v.min(0) + v.max(0)) / 2, 1.0)
            n += [b.solids[ids[0]][0]] * len(mats)
            c += [(m @ p)[:3] for m in mats]
    return n, np.array(c, float).reshape(-1, 3)


def core(b):
    skip = linked(b)
    own = [x for i, x in enumerate(b.solids) if i not in skip]
    if not own or b.loose:
        return set()
    d = np.array([np.linalg.norm(np.ptp(m.verts, axis=0)) for _, m in own])
    big = {i for i in np.nonzero(d >= CORE * d.max())[0].tolist() if own[i][0] not in HOLD}
    return big or {int(np.argmax(d))}


def _find(rec, names, C):
    n, out, used = len(C), [], set()
    same = rec["n"] == n
    for e in rec["at"]:
        i = int(e[0])
        if same and 0 <= i < n and names[i] == e[4]:
            j = i
        else:
            j = -1
            k = np.array([names[x] == e[4] and x not in used for x in range(n)], bool)
            if k.any():
                d = np.where(k, np.linalg.norm(C - np.array(e[1:4]), axis=1), np.inf)
                x = int(np.argmin(d))
                o = np.linalg.norm(C - C[x], axis=1)
                o[[y for y in range(n) if names[y] != names[x] or o[y] < 1e-6]] = np.inf
                near = float(o.min()) if np.isfinite(o.min()) else 1e9
                if d[x] < min(.6 * near, 5.0):
                    j = x
        e[0] = j
        if j >= 0 and j not in used:
            used.add(j)
            e[1:4] = [round(float(x), 4) for x in C[j]]
            out.append((e, j))
    rec["n"] = n
    return out


def mark(st, what, kind, index, names, C, matrix=None):
    rec = st.setdefault(what, {}).setdefault(kind, {"n": len(C), "at": []})
    old = next((e for e in rec["at"] if e[0] == index), None)
    e = [int(index), *[round(float(x), 4) for x in C[index]], names[index]]
    if matrix is not None:
        e.append([round(float(x), 7) for x in np.asarray(matrix, float).ravel()])
    if old is not None:
        rec["at"].remove(old)
    rec["at"].append(e)


def drop(st, what, kinds=KINDS):
    n = sum(len(st.get(what, {}).get(k, {"at": ()})["at"]) for k in kinds)
    for k in kinds:
        st.get(what, {}).pop(k, None)
    return n


def apply(b, st, moved=True):
    keep, moves, gone = {}, {}, {}
    for k in KINDS:
        names, C = items(b, k)
        cut = {j for _e, j in _find(st["del"][k], names, C)} if k in st.get("del", {}) else set()
        if k == "B":
            cut -= core(b)
        keep[k] = [i for i in range(len(C)) if i not in cut]
        if cut:
            gone[k] = len(cut)
        if k in "HB" and k in st.get("mov", {}):
            for e, j in _find(st["mov"][k], names, C):
                if j not in cut:
                    moves[k, j] = np.array(e[5], float).reshape(4, 4)
    if not gone and not moves:
        return replace(b, keep=keep, moves={}, removed={})

    def put(kind, i, m):
        return m.transformed(moves[kind, i]) if moved and (kind, i) in moves else m
    out = replace(b, keep=keep, moves=moves, removed=gone, info=dict(b.info), warnings=list(b.warnings))
    out.anchors = [b.anchors[i] for i in keep["G"]]
    out.instances = [b.instances[i] for i in keep["I"]]
    out.cutters = [b.cutters[i] for i in keep["S"]]
    out.holders = [(b.holders[i][0], put("H", i, b.holders[i][1])) for i in keep["H"]]
    skip = linked(b)
    own = [x for i, x in enumerate(b.solids) if i not in skip]
    out.solids = [(own[i][0], put("B", i, own[i][1])) for i in keep["B"]]
    out.units, at, left = [], 0, set(keep["U"])
    for ids, parts, mats in b.units:
        mats2 = np.array([m for c, m in enumerate(mats) if at + c in left]).reshape(-1, 4, 4)
        at += len(mats)
        if not len(mats2):
            continue
        i = len(out.solids)
        out.solids += [(b.solids[x][0], tile(m, mats2) if len(mats2) != len(mats) else b.solids[x][1]) for x, m in zip(ids, parts)]
        out.units.append((range(i, len(out.solids)), parts, mats2))
    for key, kind in (("Камней, шт.", "G"), ("Камней", "G"), ("Посадочных мест", "S"), ("Объектов", "I")):
        if key in out.info and gone.get(kind):
            out.info[key] = len(keep[kind])
    if gone:
        out.info["Убрано вручную"] = ", ".join(f"{TITLES[k]} {n}" for k, n in gone.items())
    if moves:
        out.info["Сдвинуто вручную"] = len(moves)
    return out


def _reach(v, a):
    m = np.linalg.inv(a.matrix)
    p = v @ m[:3, :3].T + m[:3, 3]
    r = min(a.w, a.l) / 2
    p = p[(p[:, 2] > -1.6 * r - .6) & (p[:, 2] < 1.6 * r)]
    if not len(p):
        return math.inf
    return float(((np.hypot(p[:, 0] / a.w * 2, p[:, 1] / a.l * 2) - 1) * r).min())


def owners(b, stones=None):
    A = b.anchors if stones is None else stones
    out = {}
    if not A:
        return out
    P = np.array([a.matrix[:3, 3] for a in A])
    R = np.array([max(a.w, a.l) for a in A])
    skip, base = linked(b), core(b)
    own = [x for i, x in enumerate(b.solids) if i not in skip]
    todo = [("H", i, n, m) for i, (n, m) in enumerate(b.holders)] + [("B", i, n, m) for i, (n, m) in enumerate(own) if i not in base and n in HOLD]
    for k, i, n, m in todo + [("S", i, "", m) for i, m in enumerate(b.cutters)]:
        lo, hi = m.verts.min(0), m.verts.max(0)
        near = np.nonzero((np.linalg.norm(np.clip(P, lo, hi) - P, axis=1) < R))[0]
        d = {int(j): _reach(m.verts, A[j]) for j in near}
        if k == "S":
            c = (lo + hi) / 2
            one = np.linalg.norm(hi - lo) < 2.5 * R.max() + 4
            j = min(d, key=lambda x: np.linalg.norm(np.cross(c - P[x], A[x].matrix[:3, 2])), default=None)
            out[k, i] = ({j} if one else {x for x, y in d.items() if y < 0}) if j is not None else set()
        else:
            c = {j: y for j, y in d.items() if y < .1}
            out[k, i] = set(c) if n in SHARED else {min(c, key=c.get)} if c else set()
    at = 0
    for _ids, _parts, mats in b.units:
        n = len(mats)
        for c in range(n):
            j = c + len(A) - n
            out["U", at + c] = {j} if 0 <= j < len(A) else set()
        at += n
    return out


def around(b, stones, gone=(), stones_of=None):
    s, res = set(stones), {"S": [], "H": [], "B": [], "U": []}
    for (k, i), o in owners(b, stones_of).items():
        if o & s and o <= s | set(gone):
            res[k].append(i)
    return res
