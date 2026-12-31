import bpy
import numpy as np

from ..core.i18n import tr
from ..core import analysis as an
from ..core import object_manager as om
from ..core import sampling
from ..core.geometry import MeshData, sphere
from ..core.math_utils import trans
from ..core.report import Report
from . import materials

NOTE = "Проверка выявляет геометрические проблемы и не гарантирует готовность к литью или ЧПУ."


def gather(objs, gems=False):
    out = []
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        if o.type == "MESH" and (om.is_metal(o) or gems and sampling.is_gem(o)):
            v, t = sampling.object_arrays(o, dg)
            if len(t):
                out.append((o, v, t))
    return out


def merged(items):
    vs, ts, b = [], [], 0
    for _, v, t in items:
        vs.append(v)
        ts.append(t + b)
        b += len(v)
    return np.vstack(vs), np.vstack(ts)


def clear_maps():
    for o in [o for o in bpy.data.objects if o.jms.role == "MAP"]:
        om.remove_object(o)


def mark_points(pts, name, color=(1.0, .1, .05), r=.12, limit=300):
    pts = np.asarray(pts, float)
    if not len(pts):
        return None
    if len(pts) > limit:
        pts = pts[np.linspace(0, len(pts) - 1, limit).astype(int)]
    s = sphere((0, 0, 0), r, 6)
    return _map_object(MeshData.merge([s.transformed(trans(p)) for p in pts]), name, [(name, color)], None)


def _map_object(data, name, mats, index):
    name = tr(name)
    me = bpy.data.meshes.new(name)
    me.from_pydata(data.verts.tolist(), [], data.face_list())
    for n, c in mats:
        me.materials.append(materials.blender_material("JMS " + tr(n), c, 0.0, .6))
    if index is not None:
        me.polygons.foreach_set("material_index", np.asarray(index, np.int32))
    me.update()
    ob = bpy.data.objects.new(name, me)
    ob.jms.role = "MAP"
    ob.show_in_front, ob.hide_render = True, True
    om.target_collection(bpy.context).objects.link(ob)
    return ob


def face_map(v, t, cls, name, mats):
    n, _ = an.tri_normals(v, t)
    k = cls >= 0
    data = MeshData((v[t[k]] + n[k][:, None] * .01).reshape(-1, 3), np.arange(k.sum() * 3).reshape(-1, 3))
    return _map_object(data, name, mats, cls[k])


def check_geometry(items, rep=None, marks=True):
    rep = rep or Report("Проверка геометрии")
    bad = []
    for o, v, t in items:
        r = an.mesh_report(v, t)
        rep.info(f"{o.name}: вершин {r['verts']}, треугольников {r['tris']}, оболочек {r['shells']}")
        for key, txt in (("boundary", "открытых рёбер"), ("nonmanifold", "неманифолдных рёбер"), ("flipped", "рёбер с перевёрнутыми гранями"),
                         ("degenerate", "вырожденных граней")):
            if r[key]:
                rep.add("WARN" if key == "degenerate" else "ERROR", f"{o.name}: {txt} {r[key]}")
        if r["inverted_shells"]:
            rep.error(f"{o.name}: оболочек с нормалями внутрь {r['inverted_shells']}")
        if r["self_intersections"]:
            rep.warn(f"{o.name}: самопересечений {r['self_intersections']} пар граней")
        if r["shell_intersections"]:
            rep.warn(f"{o.name}: детали перекрываются ({r['shell_intersections']} пар граней). Постройте Final со сплавлением или включите его при экспорте")
        if r["touching"]:
            rep.warn(f"{o.name}: рёбер касания {r['touching']}. Объём замкнут, но в этих местах поверхности сходятся в линию без толщины")
        if r["duplicates"]:
            rep.info(f"{o.name}: совпадающих вершин {r['duplicates']}")
        if r["closed"]:
            rep.ok(f"{o.name}: объём замкнут, {r['union_volume']:.2f} мм³")
        else:
            rep.error(f"{o.name}: объём не замкнут, масса и толщина недостоверны")
        bad += [r["bad_points"], r["cross_points"][:100]]
    for i in range(len(items)):
        for j in range(i):
            a, b = items[i], items[j]
            if np.all(a[1].min(0) <= b[1].max(0)) and np.all(b[1].min(0) <= a[1].max(0)):
                v, t = merged([a, b])
                p = an.intersecting_pairs(v, t)
                k = len(a[2])
                n = int(((p[:, 0] < k) != (p[:, 1] < k)).sum()) if len(p) else 0
                if n:
                    rep.info(f"Детали «{a[0].name}» и «{b[0].name}» пересекаются")
    rep.info("Метод: топология рёбер, объём оболочек, попарный тест граней. Наложение граней строго в одной плоскости тест не видит.")
    if marks:
        pts = [b for b in bad if len(b)]
        if pts:
            mark_points(np.vstack(pts), "Проблемы геометрии")
    return rep


def check_thickness(items, lo, hi, samples, rep=None, colored=True):
    rep = rep or Report("Контроль толщины")
    v, t = merged(items)
    f, th, c = an.thickness(v, t, samples)
    ok = np.isfinite(th)
    if not ok.any():
        return rep.error("Толщину измерить не удалось: сетка не замкнута или вывернута")
    sh = an.sharp_mask(v, t, f)
    thin = ok & (th < lo) & ~sh
    edge = ok & (th < lo) & sh
    thick = ok & (th > hi)
    body = ok & ~sh
    if body.any():
        rep.info(f"Замеров {int(ok.sum())}. Толщина: минимум {th[body].min():.2f}, медиана {np.median(th[body]):.2f}, максимум {th[body].max():.2f} мм")
    share = 100 * thin.sum() / ok.sum()
    if thin.any():
        rep.error(f"Тоньше {lo:.2f} мм: {share:.1f} % замеров, минимум {th[thin].min():.2f} мм")
    else:
        rep.ok(f"Участков тоньше {lo:.2f} мм не найдено")
    if edge.any():
        rep.info(f"У острых кромок тонких замеров {int(edge.sum())}: это ожидаемо, но хрупкие кромки лучше скруглить")
    if thick.any():
        rep.warn(f"Массивные участки толще {hi:.1f} мм: {100 * thick.sum() / ok.sum():.1f} % замеров, максимум {th[thick].max():.1f} мм. Возможны усадочные раковины")
    if (~ok).sum() > .02 * len(f):
        rep.info(f"Без данных {int((~ok).sum())} замеров: точки внутри других деталей")
    rep.info("Метод: луч из поверхности внутрь по нормали до выхода из металла, с учётом перекрытия деталей.")
    if colored:
        cls = np.full(len(t), -1)
        cls[f[ok]] = 1
        cls[f[thin]] = 0
        cls[f[thick]] = 2
        face_map(v, t, cls, "Карта толщины", [("Тонко", (.95, .08, .05)), ("Норма", (.15, .7, .25)), ("Массивно", (.15, .35, .95))])
    return rep


def check_gems(context, gems, metal, gap_min, wall_min):
    from ..gems import manager as gm
    rep = Report("Проверка камней")
    rep.info(f"Камней: {len(gems)}")
    gaps = gm.pair_gaps(gems)
    neg = [g for g in gaps if g[2] < 0]
    close = [g for g in gaps if 0 <= g[2] < gap_min]
    for a, b, d in neg[:8]:
        rep.error(f"Камни пересекаются: {a.name} и {b.name}")
    for a, b, d in close[:8]:
        rep.warn(f"Зазор {d:.3f} мм меньше {gap_min:.2f}: {a.name} и {b.name}")
    if gaps and not neg and not close:
        rep.ok(f"Наименьший зазор между камнями {min(g[2] for g in gaps):.3f} мм")
    if metal:
        v, t = merged(metal)
        cast = an.RayCaster(v, t)
        lo, hi = v[t].min(1), v[t].max(1)
        thin, loose, floating = [], 0, 0
        for g in gems:
            w, op = gm.seat_walls(g, cast)
            if w is not None and op < .6 and w < wall_min:
                thin.append((g.name, w))
            if op > .6:
                loose += 1
            gv, gt = sampling.object_arrays(g)
            near = t[np.all((lo <= gv.max(0) + .01) & (hi >= gv.min(0) - .01), axis=1)]
            x = an.intersecting_pairs(*merged([(None, v, near), (None, gv, gt)])) if len(near) else near
            if not len(x) or not ((x[:, 0] < len(near)) != (x[:, 1] < len(near))).any():
                floating += 1
        for n, w in thin[:8]:
            rep.error(f"{n}: металл вокруг посадки {w:.2f} мм, требуется {wall_min:.2f}")
        if not thin:
            rep.ok("Толщина металла вокруг посадочных мест в норме")
        if loose:
            rep.info(f"{loose} камней открыты более чем с 60 % сторон: для крапановой закрепки это нормально")
        if floating:
            rep.warn(f"{floating} камней не касаются металла: проверьте крапаны и глубину посадки")
        for o in {x for x in bpy.data.objects if om.is_product(x) and x.jms.generator == "setting_gems"}:
            p = om.read_values(o)
            if set(p["gems"]) & set(gems):
                if p["fix"] in ("PRONG", "PAIRS", "SHARED"):
                    rep.info(f"{o.name}: заход крапана {p['prong_d'] * p['bite'] / 100:.2f} мм, высота над рундистом {p['above']:.0f} % короны")
                if p["seats"] and p["host"] is None:
                    rep.warn(f"{o.name}: посадочные места рассчитаны, но основа для выреза не выбрана")
    rep.info("Метод: расстояния между контурами рундистов, лучи от рундиста наружу через металл, тест пересечения граней.")
    return rep


def check_casting(items, s):
    rep = Report("Подготовка к литью")
    v, t = merged(items)
    r = an.mesh_report(v, t)
    if not r["closed"]:
        rep.error("Сетка не замкнута: сначала исправьте геометрию")
    check_thickness(items, s.t_min, s.t_max, s.t_samples, rep)
    k = 1 / (1 - s.shrink / 100)
    ext = np.ptp(v, axis=0)
    rep.info(f"Усадка {s.shrink:.2f} %: масштаб мастер-модели x{k:.4f}, габарит {ext[0] * k:.2f} x {ext[1] * k:.2f} x {ext[2] * k:.2f} мм")
    rep.info(f"При допуске ±{s.tolerance:.2f} мм размер после литья: {ext[0] - s.tolerance:.2f}-{ext[0] + s.tolerance:.2f} мм по X")
    if s.tolerance > s.t_min * .25:
        rep.warn("Допуск больше четверти минимальной толщины: тонкие места могут не пролиться")
    _, a = an.tri_normals(v, t)
    vol = r["union_volume"] or 0
    if vol:
        m = 2 * vol / a.sum()
        rep.info(f"Приведённая толщина 2V/S: {m:.2f} мм, объём {vol:.1f} мм³")
    rep.info("Литниковая система, прибыли и режимы заливки не рассчитываются. " + NOTE)
    return rep


def check_cnc(items, s, colored=True):
    from .cnc_dirs import directions
    rep = Report("Подготовка к CNC")
    v, t = merged(items)
    ext = np.ptp(v, axis=0)
    blank = np.array(s.blank)
    if np.all(np.sort(ext) <= np.sort(blank) + 1e-6):
        fit = np.all(ext <= blank + 1e-6)
        rep.add("OK" if fit else "WARN", f"Модель {ext[0]:.1f} x {ext[1]:.1f} x {ext[2]:.1f} мм " + ("помещается в заготовку" if fit else "поместится в заготовку только после поворота"))
    else:
        rep.error(f"Модель {ext[0]:.1f} x {ext[1]:.1f} x {ext[2]:.1f} мм больше заготовки")
    ds = directions(s.cnc_mode, s.cnc_steps)
    got = np.zeros(len(t), bool)
    far = np.zeros(len(t), bool)
    area = None
    for d in ds:
        ok, area = an.tool_reach(v, t, d, s.tool_d, s.tool_ball, s.tool_reach)
        got |= ok
        free, _ = an.tool_reach(v, t, d, s.tool_d, s.tool_ball)
        far |= free
    thin_tool = np.zeros(len(t), bool)
    for d in ds:
        thin_tool |= an.tool_reach(v, t, d, .05, True)[0]
    tot = area.sum()
    un = 100 * area[~got].sum() / tot
    narrow = 100 * area[thin_tool & ~far].sum() / tot
    under = 100 * area[~thin_tool].sum() / tot
    deep = 100 * area[far & ~got].sum() / tot
    rep.info(f"Направлений обработки: {len(ds)}, фреза {s.tool_d:.2f} мм, вылет {s.tool_reach:.1f} мм")
    rep.add("OK" if un < .5 else "WARN" if un < 5 else "ERROR", f"Недоступно инструменту {un:.1f} % поверхности")
    if narrow >= .1:
        rep.warn(f"Узкие углубления и внутренние углы меньше фрезы: {narrow:.1f} % поверхности")
    if deep >= .1:
        rep.warn(f"Глубже вылета инструмента: {deep:.1f} % поверхности")
    if under >= .1:
        rep.warn(f"Поднутрения, не видимые ни с одной стороны: {under:.1f} %. Измените ориентацию или разделите модель")
    f, th, _ = an.thickness(v, t, min(s.t_samples, 4000))
    k = np.isfinite(th) & ~an.sharp_mask(v, t, f)
    if k.any() and (th[k] < s.t_min).any():
        rep.warn(f"Есть элементы тоньше {s.t_min:.2f} мм: воск или полимер может сломаться при обработке")
    rep.info("Это проверка доступности по карте высот. Траектории, столкновения шпинделя и режимы резания НЕ рассчитываются: нужна CAM-программа.")
    if colored and (~got).any():
        face_map(v, t, np.where(got, -1, 0), "Недоступно фрезе", [("Недоступно фрезе", (.95, .15, .05))])
    return rep


def weigh(items):
    rep = Report("Масса и материалы")
    groups, bad = {}, False
    for o, v, t in items:
        root = o
        while not om.is_product(root) and root.parent is not None and root.parent.type == "MESH":
            root = root.parent
        key = root.jms.metal
        a = materials.get(key)
        vw, tw, _ = an.topology(v, t)
        e = an.edge_report(tw)
        if e["boundary"] or e["nonmanifold"]:
            rep.error(f"{o.name}: сетка не замкнута, масса не рассчитывается")
            bad = True
            continue
        vol = an.union_volume(vw, tw)
        rep.info(f"{o.name}: {vol:.2f} мм³, {vol * a['density'] / 1000:.3f} г ({a['name']})")
        groups.setdefault(key, []).append((o, vw, tw))
    total, cost = 0.0, 0.0
    for key, it in groups.items():
        a = materials.get(key)
        vol = an.union_volume(*merged(it)) if len(it) > 1 else an.union_volume(it[0][1], it[0][2])
        g = vol * a["density"] / 1000
        total += g
        cost += g * a["price"]
        rep.info(f"Сплав {a['name']} ({a['density']:.2f} г/см³): {vol:.2f} мм³, {g:.3f} г" + (f", {g * a['price']:.2f} за материал" if a["price"] else ""))
    if groups:
        rep.ok(f"Металл без камней: {total:.3f} г" + (f", стоимость материала {cost:.2f}" if cost else ""))
        rep.info("Масса приблизительная: без литников, припусков и потерь. Плотность зависит от лигатуры, проверьте её у поставщика.")
    elif not bad:
        rep.error("Нет металлических деталей для расчёта")
    return rep, total
