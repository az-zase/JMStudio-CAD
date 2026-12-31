import os, sys, tempfile; sys.argv = ['x', 'Среда']; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'run_fake.py'), encoding='utf-8').read())
import mathutils as mu
import numpy as np
from jewelmaker_studio.core import analysis as an, object_manager as om, preview, sampling, unite
from jewelmaker_studio.core.scene_guard import select_only
from jewelmaker_studio.gems import manager as gm
O, C = bpy.ops.jms, bpy.context
s = C.scene.jms
unite.LEVELS['NORMAL'] = ('Обычная', .12, 400_000, 9.0)
def ok(r, what=''): assert r == {'FINISHED'}, (what, r, fb.REPORTS[-1:])
def vol(o): v, t = sampling.object_arrays(o); v, t, _ = an.topology(v, t); e = an.edge_report(t); assert e['boundary'] + e['nonmanifold'] == 0, e; return an.volume(v, t), an.components(t, len(v))[1]
def shown(): return sorted(o.name for o in bpy.data.objects if o.visible_get() and om.is_metal(o))

ring = om.create(C, 'ring_band', {'width_top': 7, 'width_bottom': 6, 'thick_top': 3}); gems = []
for i in range(3):
    g = gm.new_gem(C, 'ROUND', 'DIAMOND', 2, 2); a = (i - 1) * .25; g.matrix_world = mu.Matrix.Rotation(a, 4, 'Y') @ mu.Matrix.Translation((0, 0, 11.6)) @ mu.Matrix.Diagonal((*g.scale, 1)); gems.append(g)
fix = gm.fasten(C, gems, ring, {'fix': 'PRONG', 'prong_d': .6, 'depth': 1.2, 'hole_depth': 2.5, 'count': 4})
txt = om.create(C, 'text', {'body': 'Ночь', 'mode': 'ENGRAVED', 'layout': 'INNER', 'size': 2.2, 'depth': .4}, setup=lambda o, g: setattr(g, 'host', ring))
before = shown(); v0 = an.union_volume(*sampling.mesh_arrays(ring.data)); base = ring.data; mods = [(m.name, m.show_viewport) for m in ring.modifiers]
assert unite.root_of(fix) is ring and unite.root_of(txt) is ring, 'основа не найдена'
select_only(C, [fix]); ok(O.rebuild(final=True), 'Final с закрепки'); print(fb.REPORTS[-1])
assert unite.is_united(ring) and C.object is ring and ring.jms.quality == 'FINAL' and not ring.jms.warnings, ring.jms.warnings
v1, n = vol(ring); print('объём', round(v0, 1), '->', round(v1, 1), 'оболочек', n); assert n == 1 and ring.data is not base
top = ring.data._v[:, 2].max(); assert top > 12, 'крапаны не вошли'
inner = np.hypot(ring.data._v[:, 0], ring.data._v[:, 2]).min(); assert inner > 8.74, inner
r = np.hypot(ring.data._v[:, 0], ring.data._v[:, 2]); assert ((r > 9.1) & (r < 9.2) & (ring.data._v[:, 2] < 0)).any(), 'гравировка не вырезана'
assert shown() == [ring.name] and not any(m.show_viewport or m.show_render for m in ring.modifiers), shown()
fb.draw_all(); print('панели с готовой моделью: ок')
ok(O.metal_set(key='AG925')); assert base.materials[0].name == ring.data.materials[0].name
ok(O.check(kind='GEOMETRY')); assert 'замечаний нет' in s.report_title or 'предупреж' in s.report_title, s.report_title
ok(O.check(kind='WEIGHT')); print(s.report_title); ok(O.passport_text()); d = tempfile.mkdtemp()
s.exp_scope = 'PRODUCT'; ok(O.export(filepath=d + '/кольцо')); print(fb.REPORTS[-1]); ok(O.studio_build()); assert unite.is_united(ring); ok(O.studio_remove())
gems[0].location = (gems[0].location[0], gems[0].location[1], gems[0].location[2] + .3); preview.relink(); om.rebuild(fix, raise_errors=True)
assert not unite.is_united(ring) and shown() == before and ring.data is base and [(m.name, m.show_viewport) for m in ring.modifiers] == mods, 'возврат неполный'
assert not [m.name for m in bpy.data.meshes if 'готовая' in m.name], 'остались лишние сетки'; assert fix.jms.quality == 'PREVIEW' and ring.jms.quality == 'PREVIEW'
print('возврат к построению: ок')
select_only(C, [ring]); ok(O.rebuild(final=True)); om.group_of(ring).size = 18.5; preview.flush(); assert not unite.is_united(ring) and shown() == before
ok(O.rebuild(final=True)); ok(O.rebuild(final=False)); assert not unite.is_united(ring) and shown() == before
ok(O.rebuild(final=True)); sh = ring.data._at['sharp'].copy(); s.shade = 'FLAT'; s.shade = 'SMOOTH'; assert (ring.data._at['sharp'] == sh).all() and sh.any() and not any(m.show_viewport for m in ring.modifiers)
two = ring.copy(); two.data = ring.data.copy(); C.scene.collection.objects.link(two); src = ring.jms.source_mesh
select_only(C, [two]); om.group_of(two).width_top = 9; preview.flush(); assert not two.jms.error, two.jms.error
assert not unite.is_united(two) and unite.is_united(ring) and two.data is not src and ring.jms.source_mesh is src, 'копия испортила оригинал'; om.remove_product(two); assert unite.is_united(ring); print('копия: ок')
unite.release(ring); s.exp_scope = 'SELECTED'; select_only(C, [fix]); ok(O.export(filepath=d + '/закрепка')); assert not unite.is_united(ring) and shown() == before; print(fb.REPORTS[-1])
cube = bpy.data.objects.new('плита', bpy.data.meshes.new('плита')); C.scene.collection.objects.link(cube)
from jewelmaker_studio.core.geometry import MeshData
q = np.array([(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]); v = np.array([(i, j, k) for k in (-2, 0) for j in (-5, 5) for i in (-5, 5)], float) + (40, 0, 0)
om.write_mesh(cube.data, MeshData(v, q)); g = gm.new_gem(C, 'ROUND', 'RUBY', 3, 3); g.matrix_world = mu.Matrix.Translation((40, 0, .4)) @ mu.Matrix.Diagonal((*g.scale, 1))
f2 = gm.fasten(C, [g], cube, {'fix': 'PRONG', 'prong_d': .7, 'depth': 1.2, 'hole_depth': 3, 'count': 4}); select_only(C, [cube, f2], f2); ok(O.rebuild(final=True)); assert unite.is_united(cube), f2.jms.warnings
vc, n = vol(cube); print('плита с камнем', round(vc, 1), 'оболочек', n); assert n == 1 and 180 < vc < 205
s.cam_seats = 'MARK'; s.cam_res = .1; ok(O.cam_prepare()); print(fb.REPORTS[-1]); ok(O.cam_clear()); unite.release(cube); assert abs(an.volume(*sampling.mesh_arrays(cube.data)) - 200) < .01; om.remove_product(f2)
bad = MeshData(v, q[1:]); cube.data.clear_geometry(); om.write_mesh(cube.data, bad); g.matrix_world = mu.Matrix.Translation((40, 0, .4)) @ mu.Matrix.Diagonal((*g.scale, 1)); f2 = gm.fasten(C, [g], cube, {'fix': 'PRONG', 'prong_d': .7, 'depth': 1.2, 'hole_depth': 3, 'count': 4})
n_ = unite.make(C, cube); assert n_ and 'не замкнута' in n_[0] and not unite.is_united(cube), n_; print(n_[0]); om.remove_product(f2); bpy.data.objects.remove(cube)
item = om.create(C, 'organic_form', {'kind': 'PEBBLE', 'size': 2.0, 'height': 60}); ds = om.create(C, 'distribution', {'layout': 'RING', 'mode': 'COUNT', 'count': 5, 'a0': -40, 'a1': 40, 'radius': 11.6}, setup=lambda o, g_: setattr(g_, 'item', item)); ds.parent = ring
fb.draw_all(); r_ = unite.make(C, ring); assert unite.is_united(ring), r_; print('раскладка вошла, объём', round(vol(ring)[0], 1)); unite.release(ring); ds.parent = None; om.remove_product(ds); om.remove_product(item)
select_only(C, [ring]); ok(O.bake()); assert ring.jms.generator == '' and not unite.is_united(ring) and not ring.modifiers and shown() == [ring.name], shown(); print('обычная сетка: ок', vol(ring)[1])
om.remove_object(ring); [om.remove_object(x) for x in list(bpy.data.objects) if sampling.is_gem(x)]
assert not bpy.data.objects, [o.name for o in bpy.data.objects]
from jewelmaker_studio.tools import modifiers as md
from jewelmaker_studio.core.geometry import sphere
ring = om.create(C, 'ring_band', {'width_top': 6, 'width_bottom': 6, 'thick_top': 3, 'thick_side': 3})
def ball(name, at, r):
    o = bpy.data.objects.new(name, bpy.data.meshes.new(name)); C.scene.collection.objects.link(o); om.write_mesh(o.data, sphere(at, r, 48)); return o
a_, b_ = ball('шар', (0, 0, 12.2), 1.5), ball('ямка', (11.8, 0, 0), 1.2); v0 = an.volume(*sampling.mesh_arrays(ring.data))
md.add(C, ring, 'DIFFERENCE', b_); md.add(C, ring, 'UNION', a_); assert not unite.make(C, ring, raise_errors=True) and unite.is_united(ring)
v1, n = vol(ring); print('шар и ямка', round(v0, 1), '->', round(v1, 1)); assert n == 1 and ring.data._v[:, 2].max() > 13.6 and v1 > v0 + 5
near = np.linalg.norm(ring.data._v - (11.8, 0, 0), axis=1).min(); assert abs(near - 1.2) < .01, near
unite.release(ring); assert all(m.show_viewport for m in ring.modifiers); om.remove_product(ring); om.remove_object(a_); om.remove_object(b_)
ring = om.create(C, 'ring_pave'); select_only(C, [ring]); ok(O.rebuild(final=True)); ok(O.delete()); assert not bpy.data.objects, [o.name for o in bpy.data.objects]
ring = om.create(C, 'ring_solitaire'); select_only(C, [ring]); ok(O.place_gems()); ok(O.rebuild(final=True)); assert unite.is_united(ring); ok(O.library_save(title='готовое')); assert not unite.is_united(ring); ok(O.library_delete(title='готовое')); ok(O.rebuild(final=True)); ok(O.clean_scene()); assert not bpy.data.objects
left = [m.name for m in bpy.data.meshes if not m.users and 'готовая' in m.name]; assert not left, left
print('готовая модель на имитаторе: всё ок')
