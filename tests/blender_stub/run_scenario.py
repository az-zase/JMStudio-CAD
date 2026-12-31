import numpy as np
import sys, warnings; sys.argv=['x','Среда']; exec(open(__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)),'run_fake.py'),encoding='utf-8').read())
from jewelmaker_studio.core import params as pr, object_manager as om, preview
O=bpy.ops.jms; C=bpy.context; n=0
def last(): return fb.REPORTS[-1] if fb.REPORTS else None
def ok(r,what):
    assert r=={'FINISHED'}, (what,r,last())
O.setup_scene(); 
for gid,g in pr.REGISTRY.items():
    if gid in('setting_gems','distribution'): continue
    ok(O.create(generator=gid),gid); fb.draw_all(); n+=1
    ok(O.rebuild(final=True),gid); ok(O.commit(),gid)
    if g.presets: ok(O.preset_apply(preset=len(g.presets)-1),gid); ok(O.revert(),gid)
    fb.draw_all(); ok(O.delete(),gid)
assert not bpy.data.objects, [o.name for o in bpy.data.objects]
print('создание/пресеты/панели', n)
C.scene.unit_settings.scale_length=1.; fb.draw_all(); ok(O.setup_scene(),'g1'); fb.draw_all(); ok(O.create(generator='ring_pave',preset=0),'g2'); rg=C.object; fb.draw_all()
ok(O.place_gems(),'g3'); fb.draw_all(); select_only_=__import__('jewelmaker_studio.core.scene_guard',fromlist=['x']).select_only; select_only_(C,[rg.jms.gems[0].obj]); fb.draw_all(); ok(O.select_product(name=rg.name),'g3'); assert C.object is rg
ok(O.rebuild(final=True),'g5'); ok(O.check(kind='GEOMETRY'),'g6'); ok(O.check(kind='WEIGHT'),'g6'); fb.draw_all(); ok(O.delete(),'g'); print('пошаговая панель: ок')
seen_=[]; from jewelmaker_studio.ui import panels as up_
class L_:
    def menu(s,i,**k): seen_.append(k['text'])
    def separator(s): pass
up_.JMS_MT_start_ring.draw(types_:=__import__('types').SimpleNamespace(layout=L_()),C); assert len(seen_)==8, seen_
for g_ in ('ring_band','ring_signet','ring_solitaire','ring_woven','ring_openwork'): ok(O.create(generator=g_),g_); fb.draw_all()
own_=bpy.data.objects.new('чужой куб',bpy.data.meshes.new('куб')); C.scene.collection.objects.link(own_)
sol_=next(o for o in bpy.data.objects if o.jms.generator=='ring_solitaire'); select_only_(C,[sol_]); ok(O.place_gems(),'c'); ok(O.passport_text(),'c'); ok(O.studio_build(),'c'); s_=C.scene.jms; s_.shrink=3.3; s_.shade='FLAT'
select_only_(C,[sol_]); s_.cam_res=.1; ok(O.cam_prepare(),'c'); fb.draw_all(); ok(O.clean_scene(),'c'); print(last())
assert [o.name for o in bpy.data.objects]==['чужой куб'],[o.name for o in bpy.data.objects]
assert abs(s_.shrink-1.5)<1e-6 and s_.shade=='SMOOTH' and not bpy.data.texts and not s_.report, 'настройки не исходные'
fb.draw_all(); ok(O.clean_scene(),'c'); bpy.data.objects.remove(own_); print('с нуля: ок')
ok(O.create(generator='ring_band'),1); ring=C.object; g=om.group_of(ring); g.profile='COMFORT'; g.width_top=7; g.thick_top=2.6; assert not ring.jms.error, ring.jms.error
s=C.scene.jms; s.gem_w=s.gem_l=2.0; ok(O.gem_add(),2); gem=C.object; print('камень', gem['gem'], [round(x,3) for x in gem.dimensions])
from jewelmaker_studio.core.scene_guard import select_only
select_only(C,[gem,ring],gem); ok(O.distribute(layout_kind='RING'),3); dist=C.object; print('распределено', last())
gd=om.group_of(dist); assert gd.layout=='WRAP' and gd.surface is ring and dist.parent is ring; gd.a0=-40; gd.a1=40; preview.flush(); assert not dist.jms.error, dist.jms.error
kids=om.children_by_role(dist,'INSTANCE'); print('копий',len(kids)); assert all('gem' in k for k in kids)
select_only(C,kids+[ring],ring); ok(O.fasten(fix='PAVE'),4); fix=C.object; print(last(), fix.jms.info); assert om.cut_modifier_name(fix,ring) in ring.modifiers
fb.draw_all()
def pump(objs):
    import time
    k=0
    while k<12:
        fb.DG.updates=[types.SimpleNamespace(id=o,is_updated_geometry=True,is_updated_transform=True) for o in objs]
        preview.on_depsgraph(C.scene,fb.DG)
        if not preview._pending: return k
        time.sleep(.24); fb.run_timers(); k+=1
    raise AssertionError('перестроения не затихают')
z0=max(k.matrix_world.a[2,3] for k in om.children_by_role(dist,'INSTANCE')); c1=fix.jms.cutter.data._v[:,2].max()
g.size=18.5; preview.flush(); assert not ring.jms.error
n_=pump([o for o in bpy.data.objects]); z1=max(k.matrix_world.a[2,3] for k in om.children_by_role(dist,'INSTANCE')); kids=om.children_by_role(dist,'INSTANCE')
print('кольцо 17.5 -> 18.5: камни поднялись на',round(z1-z0,3),'мм, кастеры на',round(fix.jms.cutter.data._v[:,2].max()-c1,3),'мм, циклов',n_); assert abs(z1-z0-.5)<.02
c0=fix.jms.cutter.data._v.copy(); gd.gap=.4; preview.flush()
fb.DG.updates=[types.SimpleNamespace(id=kids[0],is_updated_geometry=False,is_updated_transform=True)]
preview.on_depsgraph(C.scene,fb.DG); assert bpy.app.timers.f,'таймер не запущен'
import time; time.sleep(.3); fb.run_timers(); assert not np.allclose(c0[:50],fix.jms.cutter.data._v[:50]),'закрепка не обновилась'; assert not bpy.app.timers.f,'таймер не остановлен'
fix.jms.built_key='старый'; preview.on_undo(); fb.run_timers(); assert fix.jms.built_key!='старый'; print('связи, таймер, отмена: ок')
select_only(C,[ring]); 
for k in ('GEOMETRY','THICKNESS','CASTING','CNC','WEIGHT'): ok(O.check(kind=k),k); print(k,'->',s.report_title,[x.text for x in s.report if x.level=='WARN'][:2] if k=='GEOMETRY' else '')
ok(O.check_gems(),5); print(s.report_title); [print('   ',x.level,x.text) for x in s.report]
fb.draw_all(); ok(O.clear_maps(),6)
select_only(C,kids,kids[0]); fb.draw_all()
ok(O.gem_table(),7); print(last()); assert s.report[0].text.startswith('Бриллиант')
from jewelmaker_studio.gems import overlay
ok(O.gem_map(),7); assert fb.DRAW; fb.draw_all(); [f() for f in list(fb.DRAW)]; assert fb.DRAW, 'рисование карты упало'; ok(O.gem_map(),7); assert not fb.DRAW; print('карта камней: ок')
for k_ in ('ALL','SAME','SIZE','CUT','STONE','OVERLAP','CLOSE'):
    select_only(C,[kids[0]]); ok(O.gem_select(kind=k_),k_); print('выделить',k_,len(C.selected_objects) if last()[1].startswith('Выд') else 0)
select_only(C,kids,kids[0]); fb.draw_all()
s.cut='OVAL'; s.stone='RUBY'; ok(O.gem_replace(),8); preview.flush(); print(gem['gem'],[round(x,2) for x in gem.dimensions])
s.gem_w=1.5; s.gem_l=2.5; ok(O.gem_resize(),8); print([round(x,2) for x in gem.dimensions]); pump([gem]); kids=om.children_by_role(dist,'INSTANCE'); assert all(k.data==gem.data for k in kids) and not dist.jms.error; print('копий после замены огранки',len(kids))
select_only(C,[kids[0],ring],ring); ok(O.gem_snap(),8)
import tempfile,os
d=tempfile.mkdtemp()
select_only(C,[ring])
for k_ in ('SOLID','MATERIAL','RENDERED','WIRE','WIRE'): ok(O.view(kind=k_),k_)
s.shade='FLAT'; fb.draw_all(); assert not any(m.name.startswith('JMS Normals') for m in ring.modifiers); s.shade='SMOOTH'; assert ring.modifiers[-1].name=='JMS Normals', [m.name for m in ring.modifiers]
for k_ in ('WHITE','BLACK','DRAMA'): s.st_style=k_; ok(O.studio_build(),k_); fb.draw_all()
from jewelmaker_studio.production import studio as sd
import math
c_,R_,z_=sd.bounds(sd.targets(C,ring))
for a_ in sd.ANGLES:
    for f_ in ('SQUARE','TALL','WIDE'):
        s.st_angle=a_; s.st_frame=f_; ok(O.studio_build(),a_); cam_=C.scene.camera; rd=C.scene.render
        V_=np.vstack([(o.data._v@o.matrix_world.a[:3,:3].T+o.matrix_world.a[:3,3]) for o in sd.targets(C,ring)])
        q_=(V_-cam_.matrix_world.a[:3,3])@cam_.matrix_world.a[:3,:3]; assert (q_[:,2]<0).all()
        t_=18/85; ax=np.abs(q_[:,0]/-q_[:,2]).max()/(t_*min(1,rd.resolution_x/rd.resolution_y)); ay=np.abs(q_[:,1]/-q_[:,2]).max()/(t_*min(1,rd.resolution_y/rd.resolution_x)); assert max(ax,ay)<1 and max(ax,ay)>.45,(a_,f_,ax,ay)
        for o in sd.collection(C).objects:
            if o.type=='LIGHT': d_=c_-o.matrix_world.a[:3,3]; assert np.dot(-o.matrix_world.a[:3,2],d_/np.linalg.norm(d_))>.999 and o.matrix_world.a[2,3]>z_
s.st_angle='THREE'; s.st_frame='SQUARE'; print('кадр: ок')
s.st_spin=True; ok(O.studio_build(),'spin'); fb.draw_all(); ok(O.studio_view(),'v'); ok(O.studio_view(),'v'); ok(O.studio_remove(),'rm'); s.st_spin=False; assert C.scene.world is None and C.object is ring; fb.draw_all(); print('студия: ок')
select_only(C,[ring]); ok(O.sprue(),'sprue'); spr=C.object; print(last(), spr.jms.info); fb.draw_all()
select_only(C,[ring]); s.cam_res=.05; ok(O.shrink_alloy(),'a'); print('усадка',round(s.shrink,2)); ok(O.cam_prepare(),'cam'); print(last()); [print('   ',x.level,x.text) for x in s.report]; fb.draw_all(); ok(O.cam_export(filepath=d+'/кольцо.stl'),'cam2'); print(last()); ok(O.cam_clear(),'camc'); assert C.object is ring
s.cam_mode='METAL'; assert not s.cam_shrink_on and s.cam_stock==0; s.cam_mode='WAX'
ok(O.passport(filepath=d+'/кольцо.html'),'pass'); print(last()); ok(O.passport_text(),'pt'); print(sorted(os.listdir(d))); print(open(d+'/кольцо_настройка_CAM.txt',encoding='utf-8-sig').read()[:2600])
select_only(C,[spr]); ok(O.delete(),'del'); select_only(C,[ring]); fb.draw_all()
select_only(C,[fix]); g_=om.group_of(fix)
for f_ in ('PRONG','SHARED','CHANNEL','BEZEL','PAVE'): g_.fix=f_; preview.flush(); assert not fix.jms.error,(f_,fix.jms.error); ok(O.fit_setting(),f_); print(f_,last()[1])
select_only(C,[ring]); ok(O.gem_modernize(),'mod')
select_only(C,[ring])
for f in('STL','3MF','OBJ'): s.exp_format=f; s.exp_shrink=True; s.exp_place='FLOOR'; ok(O.export(filepath=d+'/r'+f),f); print(last())
s.exp_split=True; s.exp_format='STL'; ok(O.export(filepath=d+'/split'),9); print(sorted(os.listdir(d)))
ok(O.preset_save(name='Моё: кольцо'),10); from jewelmaker_studio.core import project; print(project.user_presets('ring_band')); ok(O.preset_apply(user_preset='Моё_ кольцо'),10); fb.draw_all(); ok(O.preset_delete(generator='ring_band',user_preset='Моё_ кольцо'),10)
ok(O.params_export(filepath=d+'/p.json'),11); ok(O.params_import(filepath=d+'/p.json'),11); two=C.object; print(two.name,last())
ok(O.metal_set(key='AG925'),12) if two._sel else None
select_only(C,[ring,two],ring); ok(O.copy_params(),13); print(last()); ok(O.metal_set(key='AG925'),12); ok(O.metal_edit(key='AG925',name='Сплав X',density=9.5,price=100.),12); fb.draw_all()
for k in ('BEVEL','SOLIDIFY','MIRROR','ARRAY','RADIAL','REMESH'): ok(O.modifier(tool=k),k)
fb.draw_all(); ok(O.hollow(),14); ok(O.modifier_remove(name=ring.modifiers[-1].name),14)
assert O.modifier(tool='UNION')=={'FINISHED'}
select_only(C,[two]); ok(O.bake(),15); assert two.jms.generator=='' and two.data._v.size; ok(O.create(generator='earring_hoop'),16); ok(O.mirror_pair(),16); print('пара',C.object.name)
select_only(C,[dist]); ok(O.distribution_release(),17); print(last())
r=O.create(generator='ring_band'); g2=om.group_of(C.object); g2.size=80; print('ошибка в панели:',C.object.jms.error); fb.draw_all(); g2.size=17
before=len(fb.REG); J.unregister(); assert not fb.REG and not any(getattr(bpy.app.handlers,h) for h,_ in preview.HANDLERS); J.register(); assert len(fb.REG)==before; fb.draw_all(); print('повторная регистрация ок')
