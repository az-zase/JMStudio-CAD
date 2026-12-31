import sys; sys.argv=['x','Среда']; exec(open(__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)),'run_fake.py'),encoding='utf-8').read())
import json, time, numpy as np
from jewelmaker_studio.core import params as pr, object_manager as om, preview
from jewelmaker_studio.core.scene_guard import select_only
from jewelmaker_studio.gems import manager as gm
O=bpy.ops.jms; C=bpy.context; s=C.scene.jms
def last(): return fb.REPORTS[-1] if fb.REPORTS else None
def ok(r,what): assert r=={'FINISHED'}, (what,r,last())
def bad(r,what): assert r=={'CANCELLED'}, (what,r,last()); print('  отказ:',last()[1])
def pump():
    k=0
    while k<12:
        fb.DG.updates=[types.SimpleNamespace(id=o,is_updated_geometry=True,is_updated_transform=True) for o in bpy.data.objects]
        preview.on_depsgraph(C.scene,fb.DG)
        if not preview._pending: return k
        time.sleep(.24); fb.run_timers(); k+=1
    raise AssertionError('перестроения не затихают')
def info(o): return json.loads(o.jms.info)
def on_surface(kids, base, tol=.05):
    from jewelmaker_studio.core import sampling, analysis as an
    v,t=sampling.mesh_arrays(base.data); v=v@base.matrix_world.a[:3,:3].T+base.matrix_world.a[:3,3]
    p=np.array([k.matrix_world.a[:3,3] for k in kids])
    a,b,c=v[t[:,0]],v[t[:,1]],v[t[:,2]]; from jewelmaker_studio.core.solid import closest
    d=closest(p,a,b,c) if False else np.array([min(np.linalg.norm(q-x) for x in v[np.argsort(np.linalg.norm(v-q,axis=1))[:1]]) for q in p])
    return d.max()
ok(O.setup_scene(),0)
ok(O.create(generator='bangle'),1); B=C.object; s.cut='ROUND'; s.gem_w=1.8; fb.draw_all()
ok(O.gem_track(fix='PAVE'),1); print(last()[1]); assert om.group_of(B).stones and not B.jms.error; n0=len([r for r in B.jms.gems if r.obj]); assert n0==info(B)['Камней, шт.'] if isinstance(info(B)['Камней, шт.'],int) else str(n0)==info(B)['Камней, шт.']
fb.draw_all(); g=om.group_of(B); g.rows=2; g.width=6; g.arc=200; preview.flush(); assert not B.jms.error,B.jms.error; fb.draw_all(); print('два ряда:',len(B.jms.gems))
g.section='TWIST'; g.width=7; g.thick=7; g.twists=9; g.rows=1; g.strands=2; preview.flush(); assert not B.jms.error,B.jms.error; print('витой:',len(B.jms.gems),info(B)); fb.draw_all()
select_only(C,[B.jms.gems[0].obj]); fb.draw_all()
select_only(C,[B]); s.gem_w=1.2; ok(O.delete(),1); assert not [o for o in bpy.data.objects], [o.name for o in bpy.data.objects]
ok(O.create(generator='bracelet_tennis'),2); T=C.object; ok(O.place_gems(),2); print('шарнирный:',info(T)); fb.draw_all()
g=om.group_of(T); g.path='LINE'; preview.flush(); assert not T.jms.error; g.joint='BAR'; preview.flush(); assert not T.jms.error; g.joint='HINGE'; g.path='CIRCLE'; g.clasp=8; preview.flush(); assert not T.jms.error; g.single=True; preview.flush(); assert len(T.jms.gems)==1; fb.draw_all(); ok(O.delete(),2)
ok(O.create(generator='ring_band'),3); R=C.object; om.group_of(R).width_top=6; om.group_of(R).thick_top=2.4; preview.flush(); s.gem_w=1.5
ok(O.gem_track(fix='PAVE'),3); print(last()[1]); D=C.object; assert gm.is_layout(D) and D.parent is R; gd=om.group_of(D)
F=next(o for o in bpy.data.objects if o.jms.generator=='setting_gems'); refs=[r.obj for r in om.group_of(F).gems]; assert refs==[D],refs; assert om.cut_modifier_name(F,R) in R.modifiers
n=len(om.children_by_role(D,'INSTANCE')); nf=len(om.linked_gems([D])); assert n==nf; fb.draw_all()
gd.a0,gd.a1=-90,90; preview.flush(); m=len(om.children_by_role(D,'INSTANCE')); assert m>n; pump(); assert str(m)==str(info(F)['Камней']),(m,info(F)); print('дуга шире: камней',n,'->',m,'закрепка следует')
gd.rows=3; gd.stagger=True; preview.flush(); pump(); m=len(om.children_by_role(D,'INSTANCE')); assert str(m)==str(info(F)['Камней']); print('три ряда:',m)
gd.wind=5; gd.rows=1; preview.flush(); assert not D.jms.error,D.jms.error; pump(); print('обвить кольцо:',len(om.children_by_role(D,'INSTANCE')),D.jms.warnings); gd.wind=0; preview.flush()
z0=max(k.matrix_world.a[2,3] for k in om.children_by_role(D,'INSTANCE')); om.group_of(R).size=om.group_of(R).size+1; preview.flush(); pump(); z1=max(k.matrix_world.a[2,3] for k in om.children_by_role(D,'INSTANCE')); assert abs(z1-z0-.5)<.08,(z0,z1); print('размер кольца +1: камни поднялись на',round(z1-z0,3))
k=om.children_by_role(D,'INSTANCE'); select_only(C,[k[2]]); fb.draw_all(); s.gem_w=1.2; ok(O.gem_resize(),3); preview.flush(); pump(); assert abs(k[0].dimensions.x-1.2)<.02 or abs(om.children_by_role(D,'INSTANCE')[0].dimensions.x-1.2)<.02; print('размер всей дорожки через один камень: ок',len(om.children_by_role(D,'INSTANCE')))
bad(O.distribute(layout_kind='CIRCLE'),3)
select_only(C,[D]); ok(O.distribution_release(),3); assert len([r for r in om.group_of(F).gems if r.obj])==len([o for o in bpy.data.objects if 'gem' in o]); print('отсоединено:',last()[1])
for o in list(bpy.data.objects):
    if o.name in bpy.data.objects: pass
ok(O.clean_scene(),3)
ok(O.create(generator='ring_signet'),4); R=C.object; s.gem_w=1.2; select_only(C,[R]); ok(O.gem_add(),4); G=C.object
select_only(C,[G,R],R); ok(O.distribute(layout_kind='CIRCLE'),4); D=C.object; gd=om.group_of(D); assert gd.surface is R; r0=gd.radius; print(last()[1],'радиус',round(r0,2),'крестик',D.empty_display_size); fb.draw_all()
def rad(): return np.array([np.hypot(*k.matrix_world.a[:2,3]) for k in om.children_by_role(D,'INSTANCE')])
gd.a0,gd.a1=0,360
for r in (2.5,3.5): gd.radius=r; preview.flush(); assert not D.jms.error; assert np.abs(rad()-r).max()<1e-3 and abs(D.empty_display_size-r)<1e-6; print('радиус',r,'камней',len(rad()),D.jms.warnings)
top=max(k.matrix_world.a[2,3] for k in om.children_by_role(D,'INSTANCE')); from jewelmaker_studio.core import sampling; assert abs(top-sampling.mesh_arrays(R.data)[0][:,2].max())<.25,top
D.location=(1.5,0,3); C.view_layer.update(); pump(); C.view_layer.update(); z_=[k.matrix_world.a[2,3] for k in om.children_by_role(D,'INSTANCE')]; assert abs(max(z_)-top)<.05 and abs(np.mean([k.matrix_world.a[0,3] for k in om.children_by_role(D,'INSTANCE')])-1.5)<.05,(z_,top); print('раскладку сдвинули: камни остались на поверхности'); D.location=(0,0,0); C.view_layer.update(); pump()
gd.layout='RADIAL'; gd.rows=3; preview.flush(); assert not D.jms.error and rad().max()<=3.5+1e-3; print('кругами:',len(rad())); fb.draw_all()
gd.radius=200; preview.flush(); print('слишком большой радиус:',D.jms.error or D.jms.warnings); gd.radius=3; preview.flush(); assert not D.jms.error
ok(O.fasten(fix='PAVE'),4); F=C.object; assert om.group_of(F).host is R and [r.obj for r in om.group_of(F).gems]==[D],(om.group_of(F).host,last()); print(last()[1]); fb.draw_all()
ok(O.clean_scene(),4)
ok(O.create(generator='ring_band'),4); ok(O.gem_track(fix='PAVE'),4); select_only(C,[next(o for o in bpy.data.objects if o.jms.generator=='ring_band')]); ok(O.delete(),4); assert not list(bpy.data.objects),[o.name for o in bpy.data.objects]; print('кольцо удалено вместе с дорожкой')
s.gem_w=1.5; ok(O.gem_add(),5); bad(O.distribute(layout_kind='WRAP'),5); ok(O.delete(),5) if om.is_product(C.object) else None
me=bpy.data.meshes.new('моя'); from jewelmaker_studio.core.geometry import torus; from jewelmaker_studio.core.math_utils import basis
t=torus(10,1.6,64,24).transformed(basis((0,0,0),(0,1,0))); ob=bpy.data.objects.new('моя сетка',me); C.scene.collection.objects.link(ob); om.write_mesh(me,t); select_only(C,[ob]); C.view_layer.update()
ok(O.gem_track(fix='PRONG'),6); print('чужая сетка:',last()[1]); D=C.object; assert not D.jms.error and D.parent is ob; fb.draw_all()
before=len(bpy.data.objects); select_only(C,[ob]); s.gem_w=30; bad(O.gem_track(fix='PAVE'),6); assert len(bpy.data.objects)==before,'остался мусор'
print('дорожки: всё ок')
