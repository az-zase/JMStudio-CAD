import sys; sys.argv=['x','Среда']; exec(open(__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)),'run_fake.py'),encoding='utf-8').read())
import json, math, time, numpy as np, mathutils as mu
from jewelmaker_studio.core import analysis as an, edits, object_manager as om, parts, preview, sampling, unite
from jewelmaker_studio.core.scene_guard import select_only
from jewelmaker_studio.gems import manager as gm
unite.LEVELS['NORMAL'] = ('Обычная', .15, 400_000, 9.0)
O=bpy.ops.jms; C=bpy.context; s=C.scene.jms
def last(): return fb.REPORTS[-1] if fb.REPORTS else None
def ok(r,what=''): assert r=={'FINISHED'}, (what,r,last())
def info(o): return json.loads(o.jms.info)
def X(obs):
    pump()
    for o in obs:
        ref=any(r.obj==o for p in bpy.data.objects for r in p.jms.gems) or any(r.obj==o for p in bpy.data.objects if p.jms.generator=='setting_gems' for r in om.group_of(p).gems)
        if ref:
            for c in o.users_collection: c.objects.unlink(o)
        else: bpy.data.objects.remove(o)
def pump():
    k=0
    while k<12:
        fb.DG.updates=[types.SimpleNamespace(id=o,is_updated_geometry=True,is_updated_transform=True) for o in C.scene.objects]
        preview.on_depsgraph(C.scene,fb.DG)
        if not preview._pending: return k
        time.sleep(.24); fb.run_timers(); k+=1
    raise AssertionError('перестроения не затихают')
def holders(o): return len(om.build_of(o)[0].holders)
def gems(o): return [r.obj for r in o.jms.gems if r.obj]
def bits(o): return {parts.key_of(p):p for p in om.children_by_role(o,'PART')}
ok(O.setup_scene())
ok(O.create(generator='bangle')); B=C.object; g=om.group_of(B); g.section='FLAT'; g.width=6; g.thick=2.6; g.stones=True; g.by='COUNT'; g.number=21; preview.flush(); assert not B.jms.error,B.jms.error
ok(O.place_gems()); assert len(gems(B))==21; fb.draw_all(); h0,c0=holders(B),len(om.build_of(B)[0].cutters); xs=sorted(round(math.degrees(math.atan2(k.matrix_world.a[0,3],k.matrix_world.a[2,3])),1) for k in gems(B)); assert abs(xs[0]+xs[-1])<.2,xs; print('ровно 21 камень, середина по центру; корнеров',h0,'выемок',c0)
mid=gems(B)[10]; names=[k.name for k in gems(B)]; select_only(C,[mid]); fb.draw_all(); ok(O.parts_delete(what='ALL')); print(last()[1]); b=om.build_of(B)[0]
assert len(gems(B))==20 and len(b.cutters)==c0-1 and [k.name for k in gems(B)]==names[:10]+names[11:], (len(gems(B)),len(b.cutters)); h1=len(b.holders); print('камень целиком: корнеров',h0,'->',h1,info(B)['Убрано вручную'])
one=gems(B)[0]; select_only(C,[one]); ok(O.parts_delete(what='SEAT')); assert len(om.build_of(B)[0].cutters)==c0-2 and len(gems(B))==20; print('только выемка: ок')
select_only(C,[one]); ok(O.parts_delete(what='GEM')); assert len(gems(B))==19 and len(om.build_of(B)[0].cutters)==c0-2; print('только камень: ок')
two=gems(B)[1]; X([two]); pump(); assert len(gems(B))==18 and two not in list(bpy.data.objects),(len(gems(B)),); print('клавиша X на камне: ок, осталось',len(gems(B)))
g.width=7; preview.flush(); assert len(gems(B))==18 and holders(B)==h1; g.inner_w=64; preview.flush(); assert len(gems(B))==18 and holders(B)==h1; 
g.number=25; preview.flush(); assert len(gems(B))==22,(len(gems(B)),info(B)); print('число камней 21 -> 25: убранные места следуют за положением, камней',len(gems(B))); g.number=21; preview.flush(); assert len(gems(B))==18
select_only(C,[B]); ok(O.parts()); assert B.jms.parts; p=bits(B); assert len(p)==h1 and not om.children_by_role(B,'HOLDER'),(len(p),h1); fb.draw_all(); print('отдельных деталей',len(p),last()[1])
k=sorted(p)[:3]; select_only(C,[p[i] for i in k]); fb.draw_all(); ok(O.parts_delete()); assert len(bits(B))==h1-3 and not set(k)&set(bits(B)); print('удалено 3 корнера кнопкой:',last()[1])
q=bits(B); k=sorted(q)[5:9]; X([q[i] for i in k]); pump(); assert len(bits(B))==h1-7,(len(bits(B)),h1); print('удалено 4 корнера клавишей X')
q=bits(B); m=q[sorted(q)[0]]; key=parts.key_of(m); was=m.matrix_basis.copy(); m.matrix_basis=mu.Matrix.Translation((0,.7,0))@m.matrix_basis; select_only(C,[m]); ok(O.parts_like()); assert len(C.selected_objects)==len(bits(B))
B.jms.show_seats=True; preview.flush(); assert len(om.children_by_role(B,'SEAT'))==len(om.build_of(B)[0].cutters); st=om.children_by_role(B,'SEAT')[4]; select_only(C,[st]); ok(O.parts_delete()); assert len(om.children_by_role(B,'SEAT'))==len(om.build_of(B)[0].cutters)==c0-3; print('выемка отдельно: ок'); B.jms.show_seats=False; preview.flush(); assert not om.children_by_role(B,'SEAT')
select_only(C,[B]); ok(O.parts()); assert not B.jms.parts and not om.children_by_role(B,'PART') and len(om.children_by_role(B,'HOLDER'))==1; b,raw,_=om.build_of(B); assert key in b.moves and holders(B)==h1-7; i=b.keep['H'].index(key[1]); d=edits._mid(b.holders[i][1])-edits._mid(raw.holders[key[1]][1]); assert np.allclose(d,[0,.7,0],atol=1e-4),d; print('сдвиг корнера сохранён:',d.round(3),info(B)['Убрано вручную'],info(B).get('Сдвинуто вручную'))
E=B.jms.edits; two_=B.copy(); two_.data=B.data.copy(); C.scene.collection.objects.link(two_); om.group_of(two_).width=8; preview.flush(); pump(); assert not two_.jms.error and len(gems(two_))==len(gems(B))==18 and not set(gems(two_))&set(gems(B)) and holders(two_)==holders(B) and B.jms.edits==E,(len(gems(two_)),len(gems(B))); om.remove_product(two_); assert len(gems(B))==18; print('копия изделия: свои камни, те же правки')
v,t=sampling.mesh_arrays(om.children_by_role(B,'HOLDER')[0].data); assert an.components(t,len(v))[1]==h1-7
ok(O.parts()); assert B.jms.parts; ok(O.rebuild(final=True)); assert unite.is_united(B) and not B.jms.parts and not om.children_by_role(B,'PART'),B.jms.warnings; v,t=sampling.mesh_arrays(B.data); print('Final:',round(an.volume(v,t),1),'мм³, оболочек',an.components(t,len(v))[1]); fb.draw_all()
ok(O.parts_restore(what='S')); assert not unite.is_united(B); assert len(om.build_of(B)[0].cutters)==c0; ok(O.parts_restore(what='G')); assert len(gems(B))==21; print(last()[1]); ok(O.parts_restore(what='ALL')); assert not B.jms.edits and holders(B)==h0; fb.draw_all(); print('вернуть всё: ок')
X(gems(B)); pump(); assert not gems(B); select_only(C,[B]); ok(O.place_gems()); assert len(gems(B))==21; print('удалить все камни и расставить заново: ок'); ok(O.delete()); assert not list(bpy.data.objects),[o.name for o in bpy.data.objects]
ok(O.create(generator='ring_solitaire',preset=0)); R=C.object; ok(O.place_gems()); g=om.group_of(R); g.side=3; preview.flush(); print('камней у солитера',len(gems(R))); fb.draw_all()
big=max(gems(R),key=lambda o:o.dimensions.x); small=[o for o in gems(R) if o!=big]; n=len(gems(R)); b0=om.build_of(R)[0]
select_only(C,[big]); ok(O.parts_delete(what='HOLD')); b1=om.build_of(R)[0]; print('каст удалён, камень на месте:',[x for x,_ in b0.solids].count('Каст'),'->',[x for x,_ in b1.solids].count('Каст'),'деталей тела',len(b1.solids)); assert len(gems(R))==n and [x for x,_ in b1.solids]==['Шинка'],[x for x,_ in b1.solids]
select_only(C,[big]); ok(O.parts_delete(what='GEM')); left=gems(R); assert len(left)==n-1 and max(o.dimensions.x for o in left)<big_d if (big_d:=2.5) else 0,[o.dimensions.x for o in left]; print('центральный камень убран, боковые на местах')
select_only(C,[R]); ok(O.parts_restore(what='ALL')); assert len(gems(R))==n and max(o.dimensions.x for o in gems(R))>4,[round(o.dimensions.x,2) for o in gems(R)]; print('возврат: размеры камней',sorted({round(o.dimensions.x,2) for o in gems(R)}))
ok(O.parts()); p=bits(R); pr_=[o for k,o in p.items() if o.name.startswith('Каст')]; select_only(C,pr_[:1]); ok(O.parts_delete()); assert len(bits(R))==len(p)-1; select_only(C,[R]); ok(O.parts()); ok(O.delete()); print('одна ножка каста: ок')
ok(O.create(generator='ring_band')); R=C.object; g=om.group_of(R); g.width_top=6; g.thick_top=2.4; preview.flush(); s.gem_w=1.5; ok(O.gem_track(fix='PAVE')); D=C.object; F=next(o for o in bpy.data.objects if o.jms.generator=='setting_gems'); pump()
def stones(): return sorted(om.children_by_role(D,'INSTANCE'),key=lambda o:o['jms_index'])
n=len(stones()); k=stones(); select_only(C,[k[0],k[1]]); fb.draw_all(); ok(O.parts_delete(what='ALL')); pump(); assert len(stones())==n-2 and len(om.read_values(F)['gems'])==n-2 and len(om.build_of(F)[0].cutters)==n-2; print('дорожка: камней',n,'->',len(stones()),'закрепка и выемки следом')
X([stones()[-1]]); pump(); assert len(stones())==n-3 and str(n-3)==info(F)['Камней'],info(F); print('X на камне дорожки: ок')
select_only(C,[stones()[3]]); ok(O.parts_delete(what='SEAT')); assert len(om.build_of(F)[0].cutters)==n-4 and len(stones())==n-3
try: r_=O.parts_delete(what='GEM')
except Exception as e: r_=e
assert r_=={'CANCELLED'},r_; print('  отказ:',last()[1])
select_only(C,[F]); ok(O.parts()); p=bits(F); assert len(p)==len(om.build_of(F)[0].solids); X(list(p.values())[:2]); pump(); assert len(bits(F))==len(p)-2; select_only(C,[F]); ok(O.parts()); fb.draw_all(); print('ножки паве на кольце по отдельности:',len(p),'->',len(p)-2)
gd=om.group_of(D); gd.mode='TOTAL'; gd.count=9; preview.flush(); pump(); print('точное число на дорожке: 9 мест, убрано раньше',info(D).get('Убрано вручную'),'камней',len(stones())); select_only(C,[stones()[0]]); fb.draw_all(); ok(O.parts_restore(what='ALL')); pump(); assert len(stones())==9
select_only(C,[R]); ok(O.rebuild(final=True)); assert unite.is_united(R),R.jms.warnings; ok(O.delete()); assert not list(bpy.data.objects),[o.name for o in bpy.data.objects]
ok(O.create(generator='ring_band')); R=C.object; gs=[]
for i in range(3):
    x=gm.new_gem(C,'ROUND','DIAMOND',2,2); x.matrix_world=mu.Matrix.Rotation((i-1)*.3,4,'Y')@mu.Matrix.Translation((0,0,10.6)); gs.append(x)
F=gm.fasten(C,gs,R,{'fix':'PRONG','prong_d':.6,'depth':1.2,'hole_depth':2.5,'count':4}); preview.relink(); h=len(om.build_of(F)[0].solids); select_only(C,[gs[1]]); ok(O.parts_delete(what='HOLD')); assert len(om.build_of(F)[0].solids)==h*2//3,(h,len(om.build_of(F)[0].solids)); X([gs[0]]); pump(); assert len(om.read_values(F)['gems'])==2; select_only(C,[gs[1]]); ok(O.parts_delete(what='ALL')); assert len(om.read_values(F)['gems'])==1; print('отдельные камни: ок'); ok(O.clean_scene())
ok(O.create(generator='bracelet_tennis')); T=C.object; g=om.group_of(T); g.by='COUNT'; g.number=32; preview.flush(); ok(O.place_gems()); assert len(gems(T))==32; select_only(C,[gems(T)[5]]); ok(O.parts_delete(what='ALL')); b=om.build_of(T)[0]; assert len(gems(T))==31 and len(b.units[0][2])==31; print('каст со звеном удалён:',info(T)['Убрано вручную'])
select_only(C,[T]); ok(O.parts()); p=bits(T); assert len(p)==31+31,len(p); me={o.data.name for o in p.values()}; assert len(me)==2; ok(O.parts()); assert not om.children_by_role(T,'PART')
g.clasp=9; g.clasp_at=90; preview.flush(); assert not T.jms.error,T.jms.error; ok(O.create(generator='box_clasp' if 'box_clasp' in pr_ids else 'clasp_box')) if (pr_ids:=set(om.pr.REGISTRY)) and ({'box_clasp','clasp_box'}&pr_ids) else ok(O.create(generator=next(i for i,q in om.pr.REGISTRY.items() if q.category=='FINDING'))); K=C.object; print('фурнитура:',K.name)
select_only(C,[T,K],K); fb.draw_all(); ok(O.attach()); assert K.parent is T and K.jms.on_base is T; print(last()[1]); fb.draw_all(); r0=np.hypot(*K.matrix_world.a[[0,2],3]) if True else 0
for a_ in (0,90,180): K.jms.on_angle=a_; C.view_layer.update(); w=K.matrix_world.a[:3,3]; assert abs(((math.degrees(math.atan2(w[0],w[2]))-a_+180)%360)-180)<.1,(a_,w)
g.number=40; preview.flush(); C.view_layer.update(); r1=np.hypot(*K.matrix_world.a[[0,2],3]); assert r1>r0+2,(r0,r1); print('замок сдвинут на 180 и едет за размером: радиус',round(float(r0),1),'->',round(float(r1),1)); ok(O.detach()); assert K.parent is None and K.jms.on_base is None; fb.draw_all(); ok(O.clean_scene())
ok(O.create(generator='bangle')); B=C.object; g=om.group_of(B); g.hinge=True; g.clasp_at=90; g.hinge_at=-90; preview.flush(); assert not B.jms.error; g.hinge_at=100; preview.flush(); assert 'близко' in B.jms.error; print('  отказ:',B.jms.error); g.hinge_at=-90; preview.flush(); ok(O.parts()); p=bits(B); lock=[o for o in p.values() if 'замка' in o.name]; assert len(lock)==3,[o.name for o in p.values()]; X(lock); pump(); select_only(C,[B]); ok(O.parts()); assert not [n_ for n_,_ in om.build_of(B)[0].solids if 'замка' in n_]; print('замок удалён отдельно от браслета:',info(B)['Убрано вручную']); ok(O.clean_scene())
print('детали: всё ок')
