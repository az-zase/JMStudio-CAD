import os, sys, re, types, warnings, json, glob, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]
warnings.simplefilter('error', RuntimeWarning)
import fakebpy as fb, bpy
import jewelmaker_studio as J
ad = types.SimpleNamespace(module='jewelmaker_studio', preferences=None, saved={'language': 'en'}); bpy.context.preferences.addons.append(ad)
J.register()
from jewelmaker_studio.core import i18n, object_manager as om, preview, unite, params as pr, project
from jewelmaker_studio.core.scene_guard import select_only
from jewelmaker_studio.gems import manager as gm
unite.LEVELS = {k: (v[0], .3, 60_000, 9.0) for k, v in unite.LEVELS.items()}
CYR = re.compile('[А-Яа-яЁё]'); O = bpy.ops.jms; C = bpy.context; s = C.scene.jms; bad = {}
assert i18n.lang == 'en'
OK_ = {'Язык / Language', 'Авто / Auto', 'Русский', 'По языку Blender и системы / Follows Blender and the system', 'Русский интерфейс'}
def note(where, text):
    if isinstance(text, str) and CYR.search(text) and text not in OK_: bad.setdefault(text, where)
def look(tag):
    fb.Layout.log.clear(); fb.draw_all()
    for f, kw in fb.Layout.log: note(f'панель {tag}', kw.get('text'))
    for k, m in fb.REPORTS: note(f'сообщение {tag}', m)
    fb.REPORTS.clear()
    for o in bpy.data.objects: note(f'имя {tag}', o.name); [note('модификатор', m.name) for m in o.modifiers]
    for n in ('texts', 'materials', 'collections', 'lights', 'cameras', 'worlds', 'node_groups'):
        for x in getattr(bpy.data, n, ()): note(n, x.name)
def statics():
    for c in fb.REG:
        for k in ('bl_label', 'bl_description'): note(f'{c.__name__}.{k}', getattr(c, k, None))
        for b in c.__mro__:
            for n, p in b.__dict__.get('__annotations__', {}).items():
                if hasattr(p, 'kw'):
                    for k in ('name', 'description'): note(f'{c.__name__}.{n}', p.kw.get(k))
                    for it in p.kw.get('items', ()): note(f'{c.__name__}.{n}', it[1]); note(f'{c.__name__}.{n}', it[2])
def ok(r, w=''): assert r == {'FINISHED'}, (w, r, fb.REPORTS[-1:])
statics(); print('подписи классов проверены, осталось русских:', len(bad))
ok(O.setup_scene()); look('пусто')
for gid, g in pr.REGISTRY.items():
    if gid in ('setting_gems', 'distribution'): continue
    for i in range(len(g.presets)):
        try: r = O.create(generator=gid, preset=i)
        except Exception as e: print(gid, i, repr(e)); continue
        if r == {'FINISHED'}: look(gid)
        for e in (getattr(C.object, 'jms', None),):
            if e is not None: [note(f'расчёт {gid}', i18n.tr(f'{k}: {v}')) for k, v in json.loads(e.info or '{}').items()]; [note('предупреждение', i18n.tr(w)) for w in e.warnings.split('\n')]
        O.clean_scene()
print('изделия нарисованы, русских:', len(bad))
s.gem_w = 1.5
ok(O.create(generator='ring_band')); R = C.object; ok(O.gem_track(fix='PAVE')); look('дорожка'); D = C.object
g = om.group_of(D); g.radius = 3; preview.flush(); select_only(C, [om.children_by_role(D, 'INSTANCE')[1]]); look('камень дорожки'); ok(O.parts_delete(what='ALL')); look('удаление')
F = next(o for o in bpy.data.objects if o.jms.generator == 'setting_gems'); select_only(C, [F]); look('закрепка'); ok(O.parts()); look('детали'); select_only(C, [om.children_by_role(F, 'PART')[0]]); look('деталь'); ok(O.parts_delete()); ok(O.parts_restore(what='ALL')); select_only(C, [F]); ok(O.parts()) if F.jms.parts else None
select_only(C, [R]); ok(O.rebuild(final=True)); look('Final'); O.clean_scene()
ok(O.create(generator='ring_solitaire', preset=0)); ok(O.place_gems()); look('камни'); R = C.object
for op in ('check_geometry', 'check_thickness', 'check_casting', 'check_cnc', 'gem_check', 'gem_table', 'mass'):
    try: getattr(O, op)(); look(op)
    except (AttributeError, RuntimeError): pass
for t in ('GEOMETRY', 'THICKNESS', 'CASTING', 'CNC', 'MASS'):
    try: O.check(kind=t); look(t)
    except Exception: pass
d = tempfile.mkdtemp(); ok(O.passport(filepath=os.path.join(d, 'ring.html'))); look('паспорт')
select_only(C, [R]); s.exp_format = 'STL'; ok(O.export(filepath=os.path.join(d, 'ring.stl'))); look('экспорт')
from jewelmaker_studio.production import cam
for m in ('WAX', 'METAL'):
    s.cam_mode = m; s.cam_remesh = False; r = cam.prepare(C, R, s); rep, files = cam.export_set(C, R, s, os.path.join(d, 'cam_' + m + '.stl'), r); rep.show(C); look('ЧПУ')
for f in glob.glob(d + '/*'):
    note('имя файла', os.path.basename(f))
    if f.endswith(('.txt', '.html')):
        for l in open(f, encoding='utf-8-sig').read().replace('<', '\n<').split('\n'): note(os.path.basename(f), l)
for t in bpy.data.texts:
    for l in t.as_string().split('\n') if hasattr(t, 'as_string') else (): note('текст ' + t.name, l)
s.gem_gap = 5
try: O.gem_map(); look('карта')
except Exception as e: print('карта', repr(e))
ok(O.studio_build()); look('студия')
print('инструменты проверены, русских:', len(bad))
O.clean_scene(); ok(O.create(generator='bangle')); B = C.object; g = om.group_of(B); g.hinge = True; g.hinge_at = 10; preview.flush(); look('отказ'); assert B.jms.error; print('  ошибка на экране:', i18n.tr(B.jms.error))
g.hinge_at = 180; g.stones = True; preview.flush(); ok(O.place_gems()); look('браслет')
P = ad.preferences; P.layout = fb.Layout(); fb.Layout.log.clear(); type(P).draw(P, C); assert len(fb.Layout.log) >= 1; [note('настройки', kw.get('text')) for _f, kw in fb.Layout.log]
m = B.modifiers.new('JMS Посадочные места', 'BOOLEAN'); m2 = B.modifiers.new('JMS вырез abc', 'BOOLEAN'); w = bpy.data.collections.new('Jewelmaker Студия'); om.rename_legacy()
assert m.name == om.MOD_CUT and m2.name == om.CUT + 'abc' and w.name.startswith('Jewelmaker Studio'), (m.name, m2.name, w.name); B.modifiers.remove(m); B.modifiers.remove(m2); bpy.data.collections.remove(w)
select_only(C, [B]); ok(O.passport_text()); assert 'Passport: ' + B.name in [t.name for t in bpy.data.texts]
n, key, stones = B.name, B.jms.built_key, len([1 for r in B.jms.gems if r.obj])
ad.preferences.language = 'ru'; from jewelmaker_studio import registration; registration.relocalize()
assert i18n.lang == 'ru' and B.jms.generator == 'bangle' and om.group_of(B).stones and len([1 for r in B.jms.gems if r.obj]) == stones
fb.Layout.log.clear(); fb.draw_all(); assert any(kw.get('text') == 'Расставить камни' for _f, kw in fb.Layout.log); assert next(c for c in fb.REG if c.__name__ == 'JMS_PT_guide').bl_label == 'С чего начать'
select_only(C, [B]); ok(O.passport_text()); assert ['Паспорт: ' + B.name] == [t.name for t in bpy.data.texts if B.name in t.name], [t.name for t in bpy.data.texts]
om.group_of(B).width = 7; preview.flush(); assert not B.jms.error and B.jms.built_key != key
ad.preferences.language = 'en'; registration.relocalize(); assert next(c for c in fb.REG if c.__name__ == 'JMS_PT_guide').bl_label == 'Getting started'; fb.REPORTS.clear(); select_only(C, [B]); ok(O.passport_text()); look('снова английский'); print('смена языка на ходу: ок')
if '--selftest' in sys.argv:
    from jewelmaker_studio.tests import selftest
    rep, path = selftest.run(C, [a for a in sys.argv if a in dict(selftest.STEPS)] or None)
    for l in rep.as_text().split('\n'): note('самодиагностика', l)
    print(rep.as_text())
print('не переведено:', len(bad))
for k, w in list(bad.items())[:150]: print(f'  [{w}] {k!r}')
sys.exit(1 if bad else 0)
