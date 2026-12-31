import sys, types, itertools, math, os, tempfile, inspect
import numpy as np

_ptr = itertools.count(1000)
ICONS = set("""NONE ADD PRESET MESH_TORUS MOD_MIRROR KEYTYPE_KEYFRAME_VEC LINKED MODIFIER MESH_CIRCLE SCULPTMODE_HLT FORCE_VORTEX PARTICLES SCENE_DATA CHECKMARK ERROR
FILE_REFRESH RESTRICT_VIEW_OFF TEXT CANCEL DOT TRASH MESH_DATA INFO TIME PINNED LOOP_BACK COPYDOWN FONT_DATA SNAP_FACE SNAP_NORMAL VIEWZOOM X DRIVER_DISTANCE EXPORT IMPORT USER BLANK1
SHADING_WIRE SHADING_SOLID SHADING_TEXTURE SHADING_RENDERED HIDE_OFF OUTLINER_OB_CAMERA RENDER_STILL RENDER_ANIMATION RESTRICT_RENDER_OFF FILE_FOLDER ASSET_MANAGER""".split())

class Matrix:
    def __init__(s, r=None): s.a = np.eye(4) if r is None else np.array([list(x) for x in r], float)
    @staticmethod
    def Identity(n): return Matrix(np.eye(n))
    @staticmethod
    def Translation(v): m = np.eye(4); m[:3, 3] = list(v); return Matrix(m)
    @staticmethod
    def Diagonal(v): return Matrix(np.diag(list(v)))
    @staticmethod
    def Rotation(a, n, ax):
        c, s_ = math.cos(a), math.sin(a); m = np.eye(4); i, j = {'X': (1, 2), 'Y': (2, 0), 'Z': (0, 1)}[ax]
        m[i, i] = m[j, j] = c; m[i, j] = -s_; m[j, i] = s_; return Matrix(m)
    def __iter__(s): return iter(s.a.tolist())
    def __getitem__(s, i): return s.a[i]
    def __matmul__(s, o):
        if isinstance(o, Matrix): return Matrix(s.a @ o.a)
        v = np.array(list(o), float); n = len(s.a)
        return Vector((s.a @ np.append(v, 1))[:3] if n == 4 else s.a @ v)
    def copy(s): return Matrix(s.a.copy())
    def inverted(s): return Matrix(np.linalg.inv(s.a))
    def transposed(s): return Matrix(s.a.T)
    def to_3x3(s): return Matrix(s.a[:3, :3])
    def to_scale(s): return Vector(np.linalg.norm(s.a[:3, :3], axis=0))
    def identity(s): s.a = np.eye(len(s.a))
    @property
    def col(s): return [Vector(s.a[:, i]) for i in range(len(s.a))]
    @property
    def translation(s): return _TransView(s)
class Vector:
    def __init__(s, v): s.v = np.array(list(v), float)
    def __iter__(s): return iter(s.v.tolist())
    def __getitem__(s, i): return s.v[i]
    def __len__(s): return len(s.v)
    def copy(s): return Vector(s.v)
for i, k in enumerate('xyz'):
    setattr(Vector, k, property(lambda s, i=i: float(s.v[i]), lambda s, v, i=i: s.v.__setitem__(i, v)))
class _TransView(Vector):
    def __init__(s, m): s.m = m
    @property
    def v(s): return s.m.a[:3, 3]
class Eul(Vector):
    def __setitem__(s, i, x): s.v[i] = x

class Struct:
    
    _ro = ()
    def __setattr__(s, k, v):
        if k.startswith('_'): return object.__setattr__(s, k, v)
        if k in s._ro: raise AttributeError(f"{type(s).__name__}.{k} только для чтения")
        d = inspect.getattr_static(type(s), k, None)
        if isinstance(d, property):
            if d.fset is None: raise AttributeError(f"{type(s).__name__}.{k} только для чтения")
            return object.__setattr__(s, k, v)
        if k not in s.__dict__: raise AttributeError(f"{type(s).__name__} не имеет атрибута {k}")
        object.__setattr__(s, k, v)
    def _init(s, **kw):
        s.__dict__.setdefault('_p', next(_ptr))
        s.__dict__.update(kw)
    def as_pointer(s): return s._p

class Coll(list):
    
    def __contains__(s, k): return any(getattr(o, 'name', None) == k for o in s) if isinstance(k, str) else any(o is k for o in s)
    def __getitem__(s, k):
        if isinstance(k, str):
            for o in s:
                if o.name == k: return o
            raise KeyError(k)
        return list.__getitem__(s, k)
    def get(s, k, d=None): return s[k] if k in s else d
    def keys(s): return [o.name for o in s]
    def remove(s, o, **kw):
        for i, x in enumerate(s):
            if x is o: del s[i]; return
        raise RuntimeError("нет элемента")

class ID(Struct):
    def __init__(s): s.__dict__['_idp'] = {}
    def __contains__(s, k): return k in s._idp
    def __getitem__(s, k): return s._idp[k]
    def __setitem__(s, k, v): s._idp[k] = v
    def __delitem__(s, k): del s._idp[k]
    def get(s, k, d=None): return s._idp.get(k, d)
    @property
    def name(s): return s._name
    @name.setter
    def name(s, v): s._name = _unique(s._coll, v, s)
def _unique(coll, n, me=None):
    names = {o._name for o in coll if o is not me}; b, i = n, 0
    while n in names: i += 1; n = f"{b}.{i:03d}"
    return n

class FE(list):
    
    def foreach_get(s, k, out):
        out[:] = np.array([getattr(e, k) for e in s], float).reshape(-1) if s else []
    def foreach_set(s, k, v):
        v = list(v); assert len(v) == len(s), "foreach_set: длина"
        for e, x in zip(s, v): setattr(e, k, x)
class Vert(Struct):
    def __init__(s, co): s._init(co=co)
class Poly(Struct):
    def __init__(s, v): s._init(vertices=v)
class VArr:
    def __init__(s, me): s.me = me
    def __len__(s): return len(s.me._v)
    def __iter__(s): return (Vert(c) for c in s.me._v)
    def add(s, n): s.me._v = np.vstack([s.me._v, np.zeros((n, 3))])
    def foreach_get(s, k, out): assert k == 'co' and len(out) == s.me._v.size; out[:] = s.me._v.reshape(-1)
    def foreach_set(s, k, v): assert k == 'co' and len(v) == s.me._v.size; s.me._v = np.array(v, float).reshape(-1, 3); assert np.isfinite(s.me._v).all()
class LArr:
    def __init__(s, me): s.me = me
    def __len__(s): return len(s.me._l)
    def add(s, n): s.me._l = np.concatenate([s.me._l, np.full(n, -1)])
class PArr:
    
    def __init__(s, me): s.me = me
    def __len__(s): return len(s.me._st)
    def ends(s): return np.append(s.me._st[1:], len(s.me._l))
    def __iter__(s): return (Poly(tuple(s.me._l[a:b].tolist())) for a, b in zip(s.me._st, s.ends()))
    def add(s, n): s.me._st = np.concatenate([s.me._st, np.zeros(n, int)]); s.me._at = {}
    def foreach_set(s, k, v):
        v = np.asarray(v)
        if k == 'vertices': assert len(v) == len(s.me._l) and v.min() >= 0 and v.max() < len(s.me._v), 'индексы граней'; s.me._l = v.astype(int)
        elif k == 'loop_start': assert len(v) == len(s) and v[0] == 0 and (np.diff(v) > 2).all(), 'начала граней'; s.me._st = v.astype(int)
        elif k in ('use_smooth', 'material_index'): assert len(v) == len(s), 'foreach_set: длина'; s.me._at[k] = v
        else: raise TypeError(f'{k}: только для чтения')
class TArr:
    def __init__(s, me): s.me = me
    def __len__(s): return len(s.me._t)
    def foreach_get(s, k, out): out[:] = {'vertices': s.me._t.reshape(-1), 'polygon_index': s.me._ti}[k]
class EArr:
    def __init__(s, me): s.me = me
    def __len__(s): return len(s.me._e)
    def foreach_get(s, k, out): out[:] = {'vertices': s.me._e.reshape(-1), 'use_edge_sharp': s.me._at.get('sharp', np.zeros(len(s), bool))}[k]
    def foreach_set(s, k, v): assert k == 'use_edge_sharp' and len(v) == len(s); s.me._at['sharp'] = np.asarray(v, bool)
class Mesh(ID):
    def __init__(s): super().__init__(); s._init(materials=[]); s.clear_geometry()
    vertices, loops, polygons, loop_triangles, edges = (property(c) for c in (VArr, LArr, PArr, TArr, EArr))
    @property
    def users(s): return sum(1 for o in bpy.data.objects if o.data is s) + sum(1 for o in bpy.data.objects if o.jms.source_mesh is s)
    def clear_geometry(s): s._v = np.zeros((0, 3)); s._l = np.zeros(0, int); s._st = np.zeros(0, int); s._t = np.zeros((0, 3), int); s._ti = np.zeros(0, int); s._e = np.zeros((0, 2), int); s._at = {}
    def from_pydata(s, v, e, f, shade_flat=True):
        assert not len(s._v), "from_pydata на непустой сетке"
        s._v = np.array(v, float).reshape(-1, 3); assert np.isfinite(s._v).all()
        assert all(max(x) < len(v) and len(set(x)) == len(x) for x in f), "неверные индексы"
        n = np.array([len(x) for x in f], int); s._l = np.array([i for x in f for i in x], int); s._st = np.cumsum(n) - n if len(n) else n
    def update(s, calc_edges=False, calc_edges_loose=False):
        if calc_edges and len(s._l):
            nx = np.arange(len(s._l)) + 1; nx[s.polygons.ends() - 1] = s._st; e = np.sort(np.stack([s._l, s._l[nx]], 1), 1); s._e = np.unique(e, axis=0)
    def validate(s, **k): n = np.diff(np.append(s._st, len(s._l))); assert (n > 2).all(); return False
    def copy(s):
        o = Mesh(); o.__dict__.update({k: (v.copy() if hasattr(v, 'copy') else v) for k, v in s.__dict__.items() if k in ('_v', '_l', '_st', '_e', '_at', 'materials')}); o._coll = s._coll; o._name = _unique(s._coll, s._name); s._coll.append(o); return o
    def calc_loop_triangles(s):
        n = np.diff(np.append(s._st, len(s._l))); T, I = [np.zeros((0, 3), int)], [np.zeros(0, int)]
        for k in np.unique(n):
            i = np.nonzero(n == k)[0]
            for j in range(1, k - 1): T.append(np.stack([s._l[s._st[i]], s._l[s._st[i] + j], s._l[s._st[i] + j + 1]], 1)); I.append(i)
        t, i = np.vstack(T), np.concatenate(I); o = np.argsort(i, kind='stable'); s._t, s._ti = t[o], i[o]
    def set_sharp_from_angle(s, angle=3.14): pass
class Curve(ID):
    def __init__(s): super().__init__(); s._init(splines=Splines(), dimensions='3D', body='', font=None, size=1., space_character=1., align_x='LEFT', offset=0., extrude=0., resolution_u=12, fill_mode='FULL')
class BP(Struct):
    def __init__(s): s._init(co=(0, 0, 0), handle_left=(0, 0, 0), handle_right=(0, 0, 0), radius=1.)
class BPs(list):
    def add(s, n): s.extend(BP() for _ in range(n))
class Spline(Struct):
    def __init__(s, t): s._init(type=t, bezier_points=BPs([BP()]), points=[], use_cyclic_u=False, resolution_u=12, order_u=4, use_endpoint_u=False)
class Splines(list):
    def new(s, t): s.append(Spline(t)); return s[-1]

MODS = {}
def moddef(t, enums=None, **props): MODS[t] = (props, enums or {})
moddef('BOOLEAN', {'operation': ('INTERSECT', 'UNION', 'DIFFERENCE'), 'solver': ('FLOAT', 'EXACT', 'MANIFOLD')}, operation='DIFFERENCE', object=None, solver='EXACT', use_self=False, use_hole_tolerant=False)
moddef('BEVEL', {'limit_method': ('NONE', 'ANGLE', 'WEIGHT', 'VGROUP')}, width=.1, segments=1, limit_method='ANGLE', angle_limit=.5, profile=.5)
moddef('SOLIDIFY', thickness=.01, offset=-1., use_even_offset=False, use_rim=True)
moddef('DISPLACE', strength=1., mid_level=.5)
moddef('REMESH', {'mode': ('BLOCKS', 'SMOOTH', 'SHARP', 'VOXEL')}, mode='VOXEL', voxel_size=.1, adaptivity=0., use_smooth_shade=False)
moddef('SMOOTH', factor=.5, iterations=1)
moddef('SUBSURF', {'subdivision_type': ('CATMULL_CLARK', 'SIMPLE')}, subdivision_type='CATMULL_CLARK', levels=1, render_levels=2)
moddef('MIRROR', use_axis=(True, False, False), use_clip=False, merge_threshold=.001, mirror_object=None)
moddef('ARRAY', count=2, use_relative_offset=True, relative_offset_displace=(1, 0, 0), use_constant_offset=False, constant_offset_displace=(1, 0, 0), use_object_offset=False, offset_object=None)
moddef('CURVE', {'deform_axis': ('POS_X', 'POS_Y', 'POS_Z', 'NEG_X', 'NEG_Y', 'NEG_Z')}, object=None, deform_axis='POS_X')
moddef('SHRINKWRAP', {'wrap_method': ('NEAREST_SURFACEPOINT', 'PROJECT', 'NEAREST_VERTEX', 'TARGET_PROJECT')}, target=None, wrap_method='NEAREST_SURFACEPOINT', offset=0., use_negative_direction=False, use_positive_direction=True)
moddef('NODES', node_group=None)
moddef('WEIGHTED_NORMAL', {'mode': ('FACE_AREA', 'CORNER_ANGLE', 'FACE_AREA_WITH_ANGLE')}, mode='FACE_AREA', weight=50, thresh=.01, keep_sharp=False)
moddef('DECIMATE', {'decimate_type': ('COLLAPSE', 'UNSUBDIV', 'DISSOLVE')}, decimate_type='COLLAPSE', ratio=1., use_collapse_triangulate=False)
class RP(Struct):
    def __init__(s, n, t, enum=(), ro=False): s._init(identifier=n, name=n, type=t, is_readonly=ro, is_enum_flag=False, enum_items=[types.SimpleNamespace(identifier=e, name=e.title()) for e in enum], enum_items_static=[])
class RNA:
    def __init__(s, props): s.properties = RnaProps(props)
class RnaProps(dict):
    
    def __iter__(s): return iter(s.values())
class Modifier(Struct):
    def __init__(s, n, t):
        p, e = MODS[t]; s._init(name=n, type=t, show_viewport=True, show_render=True, _enums=e, **p)
        s._rna = RNA({k: RP(k, 'ENUM' if k in e else 'FLOAT', e.get(k, ())) for k in list(p) + ['show_viewport']})
    @property
    def bl_rna(s): return s._rna
    def __setattr__(s, k, v):
        if k in s.__dict__.get('_enums', {}) and v not in s._enums[k]: raise TypeError(f'enum "{v}" not found in {s._enums[k]}')
        super().__setattr__(k, v)
class Mods(Coll):
    def new(s, n, t):
        names = {m.name for m in s}; b, i = n, 0
        while n in names: i += 1; n = f"{b}.{i:03d}"
        s.append(Modifier(n, t)); return s[-1]
class RStruct(Struct):
    
    _en = {}
    def __init__(s, **kw): s._init(**kw); object.__setattr__(s, '_rna', RNA({k: RP(k, 'ENUM' if k in s._en else 'FLOAT', s._en.get(k, ())) for k in kw}))
    @property
    def bl_rna(s): return s._rna
    def __setattr__(s, k, v):
        if k in s._en and v not in s._en[k]: raise TypeError(f'enum "{v}" not found in {s._en[k]}')
        super().__setattr__(k, v)
class DataID(ID, RStruct):
    _f = {}
    def __init__(s, *a): ID.__init__(s); RStruct.__init__(s, **s._f)
    @property
    def users(s): return sum(1 for o in bpy.data.objects if o.data is s)
class Light(DataID): _en = {'shape': ('SQUARE', 'RECTANGLE', 'DISK', 'ELLIPSE')}; _f = dict(energy=10., shape='SQUARE', size=1., size_y=1., color=(1, 1, 1))
class Camera(DataID): _f = dict(lens=50., sensor_width=36., clip_start=.1, clip_end=100.)
class Sock(Struct):
    def __init__(s, n, node): s._init(name=n, default_value=None, _node=node)
class Socks(list):
    def __getitem__(s, k):
        if isinstance(k, str):
            for x in s:
                if x.name == k: return x
            raise KeyError(f'bpy_prop_collection[key]: key "{k}" not found')
        return list.__getitem__(s, k)
    def __contains__(s, k): return any(x.name == k for x in s)
class Ramp(Struct):
    def __init__(s): s._init(elements=[types.SimpleNamespace(position=0., color=(0, 0, 0, 1)), types.SimpleNamespace(position=1., color=(1, 1, 1, 1))])
SH = lambda i, o, **x: (i, o, x)
NODES = {'ShaderNodeOutputMaterial': SH(['Surface', 'Volume', 'Displacement'], []), 'ShaderNodeBsdfGlass': SH(['Color', 'Roughness', 'IOR', 'Normal'], ['BSDF']), 'ShaderNodeAddShader': SH(['Shader', 'Shader'], ['Shader']),
 'ShaderNodeOutputWorld': SH(['Surface', 'Volume'], []), 'ShaderNodeMixShader': SH(['Fac', 'Shader', 'Shader'], ['Shader']), 'ShaderNodeLightPath': SH([], ['Is Camera Ray', 'Is Shadow Ray']), 'ShaderNodeBackground': SH(['Color', 'Strength'], ['Background']),
 'ShaderNodeTexCoord': SH([], ['Generated', 'Normal', 'UV', 'Object']), 'ShaderNodeSeparateXYZ': SH(['Vector'], ['X', 'Y', 'Z']), 'ShaderNodeValToRGB': SH(['Fac'], ['Color', 'Alpha'], color_ramp=Ramp),
 'ShaderNodeBsdfPrincipled': SH(['Base Color', 'Metallic', 'Roughness', 'IOR', 'Alpha', 'Transmission Weight', 'Coat Weight', 'Subsurface Weight'], ['BSDF']), 'ShaderNodeMath': SH(['Value', 'Value', 'Value'], ['Value'], operation=lambda: 'ADD'),
 'NodeGroupInput': SH([], []), 'NodeGroupOutput': SH([], []), 'GeometryNodeInputMeshEdgeAngle': SH([], ['Unsigned Angle', 'Signed Angle']), 'GeometryNodeSetShadeSmooth': SH(['Mesh', 'Selection', 'Shade Smooth'], ['Mesh'], domain=lambda: 'EDGE')}
class Node(RStruct):
    _en = {'operation': ('ADD', 'SUBTRACT', 'MULTIPLY', 'GREATER_THAN', 'LESS_THAN'), 'domain': ('EDGE', 'FACE')}
    def __init__(s, t, tree):
        if t not in NODES: raise RuntimeError(f"Error: Node type {t} undefined")
        i, o, x = NODES[t]
        if t == 'NodeGroupInput': o = [n for n, d in tree.interface.items if d == 'INPUT']
        if t == 'NodeGroupOutput': i = [n for n, d in tree.interface.items if d == 'OUTPUT']
        RStruct.__init__(s, name=t, location=(0, 0), **{k: v() for k, v in x.items()}); s._init(bl_idname=t, type={'ShaderNodeBsdfPrincipled': 'BSDF_PRINCIPLED', 'ShaderNodeBsdfGlass': 'BSDF_GLASS'}.get(t, t.upper()), inputs=Socks(Sock(n, s) for n in i), outputs=Socks(Sock(n, s) for n in o))
class NodeColl(Coll):
    def __init__(s, tree): super().__init__(); s.tree = tree
    def new(s, t): s.append(Node(t, s.tree)); return s[-1]
class Links(list):
    def new(s, a, b): assert isinstance(a, Sock) and isinstance(b, Sock) and a in a._node.outputs.__iter__() and b in b._node.inputs.__iter__(), 'связь: выход -> вход'; s.append((a, b))
class Iface:
    def __init__(s): s.items = []
    def new_socket(s, name, description='', in_out='INPUT', socket_type='', parent=None): assert in_out in ('INPUT', 'OUTPUT') and socket_type.startswith('NodeSocket'); s.items.append((name, in_out))
class Tree(ID):
    def __init__(s, t='ShaderNodeTree'): super().__init__(); s._init(type=t, interface=Iface(), links=Links()); s.__dict__['nodes'] = NodeColl(s)
class World(ID):
    def __init__(s): super().__init__(); s._init(node_tree=Tree())
    @property
    def users(s): return sum(1 for x in bpy.data.scenes if x.world is s)
class RenderS(RStruct): _en = {'engine': ('BLENDER_EEVEE', 'BLENDER_WORKBENCH', 'CYCLES')}
class ViewS(RStruct): _en = {'view_transform': ('Standard', 'AgX', 'Filmic', 'Raw'), 'look': ('None', 'AgX - Punchy')}
class ShadeS(RStruct): _en = {'type': ('WIREFRAME', 'SOLID', 'MATERIAL', 'RENDERED')}
class R3D(RStruct): _en = {'view_perspective': ('PERSP', 'ORTHO', 'CAMERA')}
OBTYPE = {Mesh: 'MESH', Curve: 'CURVE', Light: 'LIGHT', Camera: 'CAMERA'}
class Object(ID):
    def __init__(s, data):
        super().__init__()
        s._init(data=data, _parent=None, matrix_parent_inverse=Matrix(), matrix_basis=Matrix(), modifiers=Mods(), display_type='TEXTURED', hide_render=False, show_in_front=False,
                empty_display_type='PLAIN_AXES', empty_display_size=1., rotation_euler=Eul((0, 0, 0)), _sel=False, _hid=False, mode='OBJECT', _cols=[], animation_data=None, hide_select=False, visible_camera=True, lock_location=(False,) * 3, lock_rotation=(False,) * 3, lock_scale=(False,) * 3, parent_type='OBJECT', constraints=[], _mw=Matrix())
    @property
    def type(s): return 'EMPTY' if s.data is None else ('FONT' if getattr(s.data, '_font', False) else OBTYPE[type(s.data)])
    @property
    def parent(s): return s._parent
    @parent.setter
    def parent(s, v): s._parent = v
    @property
    def children(s): return [o for o in bpy.data.objects if o._parent is s]
    def _world(s): return s.matrix_basis if s._parent is None else s._parent._world() @ s.matrix_parent_inverse @ s.matrix_basis
    @property
    def matrix_world(s):
        
        p = sys._getframe(1).f_code.co_filename
        return s._mw.copy() if 'jewelmaker_studio' in p and 'tests' not in p else s._world()
    @matrix_world.setter
    def matrix_world(s, m):
        s.matrix_basis = Matrix(m) if s._parent is None else Matrix(np.linalg.inv((s._parent._world() @ s.matrix_parent_inverse).a) @ m.a); s._mw = Matrix(m)
    @property
    def location(s): return s.matrix_basis.translation
    @location.setter
    def location(s, v): s.matrix_basis.a[:3, 3] = list(v)
    @property
    def scale(s): return _Scale(s)
    @scale.setter
    def scale(s, v):
        a = s.matrix_basis.a; n = np.linalg.norm(a[:3, :3], axis=0); a[:3, :3] = a[:3, :3] / n * np.array(list(v), float)
    @property
    def bound_box(s):
        v = s.data._v if isinstance(s.data, Mesh) and len(s.data._v) else np.zeros((1, 3)); lo, hi = v.min(0), v.max(0)
        return [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    @property
    def dimensions(s): return Vector(np.ptp(np.array(s.bound_box), axis=0) * np.linalg.norm(s.matrix_world.a[:3, :3], axis=0))
    @property
    def users_collection(s): return tuple(c for c in [bpy.context.scene.collection] + list(bpy.data.collections) + [x.collection for x in bpy.data.scenes] if s in c.objects)
    def copy(s):
        o = Object(s.data); o._idp.update(s._idp); o._coll = bpy.data.objects; o._name = _unique(bpy.data.objects, s._name); o.matrix_basis = s.matrix_basis.copy(); o._parent = s._parent; o._mw = s._mw.copy()
        list.append(bpy.data.objects, o); pgcopy(s, o); return o
    def animation_data_clear(s): pass
    def driver_add(s, path, i=-1): getattr(s, path); return types.SimpleNamespace(driver=types.SimpleNamespace(type='AVERAGE', expression=''))
    def select_set(s, v): s._sel = bool(v)
    def select_get(s): return s._sel
    def hide_set(s, v): s._hid = bool(v)
    def hide_get(s): return s._hid
    def visible_get(s): return not s._hid
    def evaluated_get(s, dg): assert dg is DG; return Eval(s)
    def to_mesh(s): return Eval(s).to_mesh()
    def to_mesh_clear(s): pass
    def to_curve(s, dg, apply_modifiers=False):
        from matplotlib.textpath import TextPath
        c = Curve(); c._name = 'tmp'; x = 0; cu = s.data; assert cu._font
        for ch in cu.body:
            for p in (TextPath((0, 0), ch, size=cu.size).to_polygons(closed_only=True) if ch.strip() else []):
                sp = Spline('POLY'); sp.use_cyclic_u = True; sp.points = [types.SimpleNamespace(co=(a + x, b, 0, 1), radius=1.) for a, b in p[:-1]]; c.splines.append(sp)
            x += cu.size * .7 * cu.space_character
        return c
    def to_curve_clear(s): pass
class _Scale(Vector):
    def __init__(s, o): s.o = o
    @property
    def v(s): return _ScArr(s.o)
class _ScArr:
    def __init__(s, o): s.o = o
    def _n(s): return np.linalg.norm(s.o.matrix_basis.a[:3, :3], axis=0)
    def __getitem__(s, i): return s._n()[i]
    def __setitem__(s, i, x): n = s._n(); n[i] = abs(x); s.o.scale = n
    def tolist(s): return s._n().tolist()
    def __len__(s): return 3
class Eval:
    def __init__(s, o): s.o = o
    def to_mesh(s):
        if isinstance(s.o.data, Mesh): return s.o.data
        m = Mesh(); return m
    def to_mesh_clear(s): pass
    def closest_point_on_mesh(s, p):
        v = s.o.data._v; p = np.array(list(p)); i = int(np.argmin(np.linalg.norm(v - p, axis=1))); return True, Vector(v[i]), Vector(v[i] / max(np.linalg.norm(v[i]), 1e-9)), 0
DG = types.SimpleNamespace(updates=[])
class Collection(ID):
    def __init__(s): super().__init__(); s._init(objects=LinkColl(), children=LinkColl())
    @property
    def all_objects(s): return list(s.objects) + [o for c in s.children for o in c.all_objects]
    @property
    def children_recursive(s): return [x for c in s.children for x in [c, *c.children_recursive]]
class LinkColl(Coll):
    def link(s, o):
        if o in s: raise RuntimeError("уже в коллекции")
        s.append(o)
    def unlink(s, o): Coll.remove(s, o)
class DataColl(Coll):
    def __init__(s, f): super().__init__(); s.f = f
    def new(s, name, *a, **k):
        o = s.f(*a, **k); o._coll = s; o._name = _unique(s, name); s.append(o); return o
    def remove(s, o, do_unlink=True, **k):
        Coll.remove(s, o)
        if isinstance(o, Object):
            for c in [x.collection for x in bpy.data.scenes] + list(bpy.data.collections):
                if o in c.objects: c.objects.unlink(o)
            for x in bpy.data.objects:
                if x._parent is o: x._parent = None
                purge(x, o)
                for m in x.modifiers:
                    for k in ('object', 'target', 'offset_object', 'mirror_object'):
                        if m.__dict__.get(k) is o: object.__setattr__(m, k, None)
            o._dead = True
class Material(ID, RStruct):
    def __init__(s):
        ID.__init__(s); t = Tree(); t.nodes.new('ShaderNodeBsdfPrincipled'); t.nodes.new('ShaderNodeOutputMaterial')
        RStruct.__init__(s, diffuse_color=(1, 1, 1, 1), metallic=0., roughness=.5, use_raytrace_refraction=False); s._init(node_tree=t)
class Text(ID):
    def __init__(s): super().__init__(); s._t = ''
    def clear(s): s._t = ''
    def write(s, t): s._t += t
class Units(Struct):
    def __init__(s): s._init(system='METRIC', scale_length=1., length_unit='METERS')
class Cursor(Struct):
    def __init__(s): s._init(matrix=Matrix())
    @property
    def location(s): return s.matrix.translation
class SceneT(ID):
    def __init__(s):
        super().__init__(); c = Collection(); c._coll = []; c._name = 'Scene Collection'; s._init(collection=c, unit_settings=Units(), cursor=Cursor(), world=None, camera=None, frame_start=1, frame_end=250,
            render=RenderS(engine='BLENDER_EEVEE', resolution_x=1920, resolution_y=1080, resolution_percentage=100, film_transparent=False), view_settings=ViewS(view_transform='AgX', look='None', exposure=0.),
            cycles=RStruct(samples=4096, preview_samples=1024, use_denoising=True, use_preview_denoising=False, max_bounces=12, transmission_bounces=12, glossy_bounces=4, caustics_reflective=True, caustics_refractive=True, device='CPU'),
            eevee=RStruct(taa_render_samples=64, use_raytracing=False))
    @property
    def objects(s): return Coll(s.collection.all_objects)
class LayerObjs(Coll):
    @property
    def active(s): a = CTX._active; return a if a is not None and not a.__dict__.get('_dead') else None
    @active.setter
    def active(s, v): CTX._active = v
def refresh():
    for o in bpy.data.objects: o._mw = o._world().copy()
class ViewLayer:
    @property
    def objects(s): return LayerObjs(CTX.scene.collection.all_objects)
    def update(s): refresh()
class Space(Struct):
    def __init__(s): s._init(clip_start=.1, clip_end=100., overlay=Overlay(), shading=ShadeS(type='SOLID'), region_3d=R3D(view_perspective='PERSP')); s._rna = RNA({k: RP(k, 'FLOAT') for k in ('clip_start', 'clip_end')})
    @property
    def bl_rna(s): return s._rna
class Overlay(Struct):
    def __init__(s): s._init(grid_scale=1., show_overlays=True, show_wireframes=False, wireframe_threshold=.5); s._rna = RNA({k: RP(k, 'FLOAT') for k in ('grid_scale', 'wireframe_threshold')})
    @property
    def bl_rna(s): return s._rna
class Context:
    def __init__(s):
        s._active = None; s.view_layer = ViewLayer(); s.region = types.SimpleNamespace(width=300, height=600); s._scene = None
        s.preferences = types.SimpleNamespace(addons=Addons(), system=types.SimpleNamespace(ui_scale=1.), view=types.SimpleNamespace(language='ru_RU'))
        s.window = types.SimpleNamespace(); s.window_manager = WM(); s.space_data = None
        s.screen = types.SimpleNamespace(areas=[types.SimpleNamespace(type='VIEW_3D', spaces=types.SimpleNamespace(active=Space()), tag_redraw=lambda: None)]); s.window_manager.windows = [types.SimpleNamespace(screen=s.screen)]; s.region_data = object()
    @property
    def scene(s): return s.window.scene
    @property
    def object(s): return s.view_layer.objects.active
    @property
    def selected_objects(s): return [o for o in s.view_layer.objects if o._sel]
    @property
    def mode(s): return 'OBJECT'
    @property
    def collection(s): return s.scene.collection
    def evaluated_depsgraph_get(s): refresh(); return DG
class WM:
    windows = ()
    def invoke_confirm(s, o, e): return {'RUNNING_MODAL'}
    def invoke_props_dialog(s, o): return {'RUNNING_MODAL'}
    def fileselect_add(s, o): pass
    def progress_begin(s, a, b): s._pr = (a, b)
    def progress_update(s, v): assert s._pr[0] <= v <= s._pr[1] and isinstance(v, int)
    def progress_end(s): s._pr = None
class Addons(list):
    def get(s, k): return next((a for a in s if a.module == k), None)

PK = {'FloatProperty': {'default', 'min', 'max', 'soft_min', 'soft_max', 'step', 'precision', 'subtype', 'unit'}, 'IntProperty': {'default', 'min', 'max', 'soft_min', 'soft_max', 'step', 'subtype'},
      'BoolProperty': {'default', 'subtype'}, 'StringProperty': {'default', 'maxlen', 'subtype', 'search'}, 'EnumProperty': {'items', 'default'}, 'PointerProperty': {'type', 'poll'}, 'CollectionProperty': {'type'},
      'FloatVectorProperty': {'default', 'min', 'max', 'size', 'subtype', 'unit', 'precision', 'step'}}
SUB = {'FloatProperty': {'NONE', 'PERCENTAGE', 'FACTOR', 'ANGLE', 'DISTANCE'}, 'StringProperty': {'NONE', 'FILE_PATH', 'DIR_PATH'}, 'FloatVectorProperty': {'NONE', 'COLOR'}}
class Prop:
    def __init__(s, kind, kw):
        s.kind, s.kw = kind, kw; s.keywords, s.function = kw, lambda **q: Prop(kind, q)
        bad = set(kw) - PK[kind] - {'name', 'description', 'update', 'options', 'get', 'set'}
        if bad: raise TypeError(f"{kind}: неизвестные ключи {bad}")
        for k in ('name', 'description'): assert isinstance(kw.get(k, ''), str)
        assert len(kw.get('name', '')) < 64, "имя длиннее 63: " + kw.get('name', '')
        if 'subtype' in kw: assert kw['subtype'] in SUB.get(kind, {'NONE'}), kw['subtype']
        if kw.get('unit', 'NONE') not in ('NONE', 'LENGTH'): raise TypeError('unit')
        if kw.get('options'): assert set(kw['options']) <= {'HIDDEN', 'SKIP_SAVE', 'ANIMATABLE'}
        if kind == 'EnumProperty':
            it = kw['items']; ids = [i[0] for i in it]; assert all(len(i) == 3 and all(isinstance(x, str) for x in i) for i in it), it; assert len(set(ids)) == len(ids), ids
            if 'default' in kw and kw['default'] not in ids: raise TypeError(f"default {kw['default']} не в {ids}")
        if kind in ('FloatProperty', 'IntProperty'):
            t = float if kind[0] == 'F' else int
            for k in ('default', 'min', 'max'): 
                if k in kw and not isinstance(kw[k], (int, float) if t is float else int): raise TypeError(kw)
            if 'min' in kw: assert kw['min'] <= kw.get('default', 0) <= kw.get('max', 1e30), kw
            assert 0 <= kw.get('precision', 2) <= 6
        if kind in ('PointerProperty', 'CollectionProperty'): assert isinstance(kw['type'], type), kw
    def default(s, owner):
        k = s.kw
        if s.kind == 'PointerProperty': return new_pg(k['type'], owner) if issubclass(k['type'], PropertyGroup) else None
        if s.kind == 'CollectionProperty': return PGColl(k['type'], owner)
        if s.kind == 'EnumProperty': return k.get('default', k['items'][0][0])
        if s.kind == 'FloatVectorProperty': return tuple(k.get('default', (0,) * k.get('size', 3)))
        return k.get('default', {'FloatProperty': 0., 'IntProperty': 0, 'BoolProperty': False, 'StringProperty': ''}[s.kind])
    def coerce(s, v):
        k = s.kw
        if s.kind == 'FloatProperty': 
            if isinstance(v, bool) or not isinstance(v, (int, float, np.floating)): raise TypeError(f"float ожидался, получено {v!r}")
            return float(np.float32(min(max(v, k.get('min', -1e30)), k.get('max', 1e30))))
        if s.kind == 'IntProperty':
            if not isinstance(v, (int, np.integer)): raise TypeError(f"int ожидался, получено {v!r}")
            return int(min(max(v, k.get('min', -2**31)), k.get('max', 2**31)))
        if s.kind == 'BoolProperty': return bool(v)
        if s.kind == 'StringProperty':
            if not isinstance(v, str): raise TypeError(f"str ожидался, получено {v!r}")
            return v
        if s.kind == 'EnumProperty':
            ids = [i[0] for i in k['items']]
            if v not in ids: raise TypeError(f'enum "{v}" not found in {tuple(ids)}')
            return v
        if s.kind == 'PointerProperty':
            if v is not None and not isinstance(v, k['type']): raise TypeError(f"{k['type']} ожидался, получено {type(v)}")
            return v
        if s.kind == 'FloatVectorProperty': assert len(v) == k.get('size', 3); return tuple(map(float, v))
        raise AttributeError("коллекции не присваиваются")
class PropertyGroup(Struct):
    def __getattribute__(s, k):
        d = object.__getattribute__(s, '__dict__')
        if k.startswith('_') or k in ('id_data', 'as_pointer', 'bl_rna', 'property_unset'): return object.__getattribute__(s, k)
        ps = PROPS.get(type(s))
        if ps is None: raise RuntimeError(f"{type(s).__name__} не зарегистрирован")
        if k not in ps: raise AttributeError(f"{type(s).__name__} не имеет {k}")
        if k not in d: d[k] = ps[k].default(d['_owner'])
        return d[k]
    def __setattr__(s, k, v):
        if k.startswith('_'): return object.__setattr__(s, k, v)
        ps = PROPS[type(s)]
        if k not in ps: raise AttributeError(f"{type(s).__name__} не имеет {k}")
        s.__dict__[k] = ps[k].coerce(v)
        u = ps[k].kw.get('update')
        if u: u(s, bpy.context)
    def property_unset(s, k): assert k in PROPS[type(s)], k; s.__dict__.pop(k, None)
    @property
    def id_data(s): return s.__dict__['_owner']
    @property
    def bl_rna(s): return RNA({k: RP(k, 'X') for k in PROPS[type(s)]})
def new_pg(t, owner): o = t.__new__(t); o.__dict__.update(_owner=owner, _p=next(_ptr)); return o
class PGColl(list):
    def __init__(s, t, o): s.t, s.o = t, o
    def add(s): s.append(new_pg(s.t, s.o)); return s[-1]
    def remove(s, i): del s[i]
PROPS = {}
def pgcopy(a, b):
    for k, v in a.__dict__.items():
        if isinstance(v, PropertyGroup): b.__dict__[k] = _pgc(v, b)
def _pgc(v, owner):
    n = new_pg(type(v), owner)
    for k, x in v.__dict__.items():
        if k in ('_owner', '_p'): continue
        if isinstance(x, PropertyGroup): x = _pgc(x, owner)
        elif isinstance(x, PGColl):
            c = PGColl(x.t, owner); c.extend(_pgc(i, owner) for i in x); x = c
        n.__dict__[k] = x
    return n
def purge(x, dead):
    def go(g):
        for k, v in list(g.__dict__.items()):
            if v is dead: g.__dict__[k] = None
            elif isinstance(v, PropertyGroup): go(v)
            elif isinstance(v, PGColl): [go(i) for i in v]
    for v in list(x.__dict__.values()):
        if isinstance(v, PropertyGroup): go(v)
class Desc:
    
    def __init__(s, p): s.p = p
    def __set_name__(s, o, n): s.n = n
    def __get__(s, i, o):
        if i is None: return s
        if i.__dict__.get('_dead'): raise ReferenceError("StructRNA of type Object has been removed")
        return i.__dict__.setdefault('_x_' + s.n, s.p.default(i))
class IDMeta(type):
    def __setattr__(c, k, v):
        if isinstance(v, Prop): v = Desc(v); v.n = k
        type.__setattr__(c, k, v)
Object = IDMeta('Object', (Object,), {}); SceneT = IDMeta('Scene', (SceneT,), {})

class Operator:
    def report(s, t, m): assert isinstance(m, str) and t <= {'INFO', 'WARNING', 'ERROR'}; REPORTS.append((next(iter(t)), m))
class Panel: pass
class Menu: pass
class AddonPreferences: pass
REPORTS, REG, OPS, MENUS, PANELS = [], [], {}, {}, []
def register_class(c):
    assert c not in REG, f"{c.__name__} уже зарегистрирован"
    an = {}
    for b in reversed(c.__mro__): an.update({k: v for k, v in b.__dict__.get('__annotations__', {}).items() if isinstance(v, Prop)})
    if issubclass(c, PropertyGroup):
        for p in an.values():
            t = p.kw.get('type')
            if t and issubclass(t, PropertyGroup): assert t in PROPS, f"{t.__name__} должен быть зарегистрирован раньше {c.__name__}"
        PROPS[c] = an
    elif issubclass(c, Operator):
        i = c.bl_idname; assert i == i.lower() and i.count('.') == 1 and c.bl_label, i; assert i not in OPS, i
        a, b = i.split('.'); assert c.__name__ == f"{a.upper()}_OT_{b}", c.__name__
        assert set(getattr(c, 'bl_options', set())) <= {'REGISTER', 'UNDO', 'INTERNAL'}; OPS[i] = (c, an)
    elif issubclass(c, Menu): assert '_MT_' in c.__name__ and c.bl_idname == c.__name__; MENUS[c.bl_idname] = c
    elif issubclass(c, Panel): assert '_PT_' in c.__name__ and c.bl_idname == c.__name__ and c.bl_space_type == 'VIEW_3D' and c.bl_region_type == 'UI' and c.bl_category; PANELS.append(c)
    elif issubclass(c, AddonPreferences):
        o = c.__new__(c); ad = CTX.preferences.addons.get(c.bl_idname); assert ad, c.bl_idname
        old = getattr(ad, 'saved', {})
        for k, p in an.items(): setattr(o, k, old.get(k, p.default(None)))
        ad.preferences = o
    else: raise TypeError(c)
    REG.append(c)
def unregister_class(c):
    REG.remove(c)
    if issubclass(c, AddonPreferences):
        ad = CTX.preferences.addons.get(c.bl_idname); ad.saved = dict(ad.preferences.__dict__); ad.preferences = None
    if issubclass(c, Operator): del OPS[c.bl_idname]
    if issubclass(c, Menu): del MENUS[c.bl_idname]
    if issubclass(c, Panel): PANELS.remove(c)
    if issubclass(c, PropertyGroup): del PROPS[c]
EXT = {}
class OpCall:
    def __init__(s, i): s.i = i
    def get_rna_type(s):
        if s.i in EXT: return types.SimpleNamespace(properties=EXT[s.i][1], name=EXT[s.i][2])
        if s.i in OPS: return types.SimpleNamespace(properties={k: RP(k, 'X') for k in OPS[s.i][1]}, name=OPS[s.i][0].bl_label)
        raise KeyError(f'get_rna_type("{s.i}") не найден')
    def poll(s): return True
    def __call__(s, mode='EXEC_DEFAULT', **kw):
        if s.i in EXT: return EXT[s.i][0](mode, **kw)
        if s.i not in OPS: raise AttributeError(f'оператор {s.i} не найден')
        c, an = OPS[s.i]
        if hasattr(c, 'poll') and not c.poll(CTX): raise RuntimeError(f"Operator bpy.ops.{s.i}.poll() failed")
        o = c.__new__(c)
        for k, p in an.items(): object.__setattr__(o, k, p.default(None))
        for k, v in kw.items():
            if k not in an: raise TypeError(f"{s.i}: нет свойства {k}")
            object.__setattr__(o, k, an[k].coerce(v))
        refresh(); r = o.execute(CTX); refresh(); assert r <= {'FINISHED', 'CANCELLED'}, r; return r
class OpMod:
    def __init__(s, m): s.m = m
    def __getattr__(s, f): return OpCall(f"{s.m}.{f}")
    def __dir__(s): return [i.split('.')[1] for i in list(EXT) + list(OPS) if i.startswith(s.m + '.')]
class OpsRoot:
    def __getattr__(s, m): return OpMod(m)
    def __dir__(s): return sorted({i.split('.')[0] for i in list(EXT) + list(OPS)})

KW = {'label': {'text', 'icon', 'icon_value', 'translate'}, 'operator': {'text', 'icon', 'icon_value', 'emboss', 'depress', 'translate'}, 'menu': {'text', 'icon'},
      'prop': {'text', 'icon', 'toggle', 'slider', 'expand', 'index', 'emboss', 'invert_checkbox', 'icon_only'}}
class Layout(Struct):
    log = []
    def __init__(s): s._init(enabled=True, active=True, alert=False, scale_x=1., scale_y=1., operator_context='INVOKE_DEFAULT', use_property_split=False)
    def _chk(s, f, kw):
        assert set(kw) <= KW[f], (f, kw); ic = kw.get('icon', 'NONE'); assert ic in ICONS, f"иконка {ic}"; Layout.log.append((f, kw))
        if 'text' in kw: assert isinstance(kw['text'], str), kw
    def row(s, align=False, heading=''): return Layout()
    column = row
    def box(s): return Layout()
    def split(s, factor=0., align=False): return Layout()
    def grid_flow(s, row_major=False, columns=0, even_columns=False, even_rows=False, align=False): return Layout()
    def panel(s, idname, default_closed=False): assert idname.isascii(); return Layout(), Layout()
    def separator(s, factor=1., type='AUTO'): pass
    def label(s, **kw): s._chk('label', kw)
    def operator_menu_enum(s, i, p, text='', icon='NONE'): assert i in OPS and p in OPS[i][1], (i, p)
    def menu(s, i, **kw): s._chk('menu', kw); assert i in MENUS, i
    def prop(s, d, k, **kw):
        s._chk('prop', kw)
        assert type(d).__name__ not in ('_View', 'Layout'), 'Blender примет только свой объект, а не обёртку'
        if isinstance(d, PropertyGroup): assert k in PROPS[type(d)], k
        else: getattr(d, k)
    def operator(s, i, **kw):
        s._chk('operator', kw)
        if i in EXT: return types.SimpleNamespace()
        assert i in OPS, i; c, an = OPS[i]
        class P:
            def __setattr__(p, k, v): assert k in an, (i, k); object.__setattr__(p, k, an[k].coerce(v))
        p = P()
        for k, x in an.items(): object.__setattr__(p, k, x.default(None))
        if hasattr(c, 'description'): assert isinstance(c.description(CTX, p), str)
        return p
def draw_all():
    for c in PANELS + list(MENUS.values()):
        if hasattr(c, 'poll') and not c.poll(CTX): continue
        o = c.__new__(c); o.layout = Layout(); o.draw(CTX)

class Timers:
    def __init__(s): s.f = []
    def register(s, f, first_interval=0, persistent=False): s.f.append(f)
    def unregister(s, f): s.f.remove(f)
    def is_registered(s, f): return f in s.f
DRAW = []
bpy = types.ModuleType('bpy'); sys.modules['bpy'] = bpy
bpy.types = types.ModuleType('bpy.types')
class _UI: bl_rna = types.SimpleNamespace(functions={'label': types.SimpleNamespace(parameters={'icon': types.SimpleNamespace(enum_items={k: 1 for k in ICONS})})})
for n, v in dict(Object=Object, Scene=SceneT, Mesh=Mesh, Collection=Collection, VectorFont=type('VectorFont', (ID,), {}), PropertyGroup=PropertyGroup, SpaceView3D=type('SpaceView3D', (), {'draw_handler_add': staticmethod(lambda f, a, r, m: DRAW.append(f) or f), 'draw_handler_remove': staticmethod(lambda h, r: DRAW.remove(h))}), Operator=Operator, Panel=Panel, Menu=Menu, AddonPreferences=AddonPreferences, UILayout=_UI).items(): setattr(bpy.types, n, v)
bpy.props = types.ModuleType('bpy.props'); sys.modules['bpy.props'] = bpy.props; sys.modules['bpy.types'] = bpy.types
for k in PK: setattr(bpy.props, k, lambda k=k, **kw: Prop(k, kw))
D = bpy.data = types.SimpleNamespace(filepath='')
def mkcurve(t): c = Curve(); c._font = t == 'FONT'; return c
D.objects = DataColl(Object); D.meshes = DataColl(Mesh); D.collections = DataColl(Collection); D.curves = DataColl(mkcurve); D.scenes = DataColl(SceneT); D.materials = DataColl(Material); D.texts = DataColl(Text); D.images = DataColl(ID)
D.lights = DataColl(lambda t: Light()); D.cameras = DataColl(Camera); D.worlds = DataColl(World); D.node_groups = DataColl(Tree)
LIB = {}
class _Lib:
    def write(s, path, ids, fake_user=False, **k):
        assert isinstance(ids, set) and all(isinstance(o, ID) for o in ids); LIB[path] = list(ids); open(path, 'w').write('blend')
    def load(s, path, link=False):
        class M:
            def __enter__(m): m.src = types.SimpleNamespace(objects=[o.name for o in LIB[path]]); m.dst = types.SimpleNamespace(objects=[]); return m.src, m.dst
            def __exit__(m, *a):
                mp = {}
                for o in LIB[path]:
                    if o.name in m.dst.objects: mp[o] = o.copy()
                for o, c in mp.items():
                    c._parent = mp.get(o._parent)
                    if c.jms.owner in mp: c.jms.owner = mp[c.jms.owner]
                    if c.jms.cutter in mp: c.jms.cutter = mp[c.jms.cutter]
                m.dst.objects = list(mp.values())
        return M()
D.libraries = _Lib()
def nfo(ev, depsgraph=None):
    m = D.meshes.new('eval'); src = ev.to_mesh()
    if len(src._v): m.from_pydata(src._v.tolist(), [], [p.vertices for p in src.polygons])
    return m
D.meshes.new_from_object = nfo
CTX = bpy.context = Context(); CTX.window.scene = D.scenes.new('Scene')
bpy.ops = OpsRoot()
UD = tempfile.mkdtemp()
def epu(pkg, path='', create=False): 
    if not pkg.startswith('bl_ext.'): raise ValueError('not an extension')
    return UD
def ures(t, path='', create=False): p = os.path.join(UD, path); os.makedirs(p, exist_ok=True); return p
bpy.utils = types.SimpleNamespace(register_class=register_class, unregister_class=unregister_class, extension_path_user=epu, user_resource=ures)
H = types.ModuleType('bpy.app.handlers'); H.persistent = lambda f: f
for n in ('depsgraph_update_post', 'undo_post', 'redo_post', 'load_post'): setattr(H, n, [])
bpy.app = types.ModuleType('bpy.app'); bpy.app.version = (5, 3, 0); bpy.app.background = False; bpy.app.timers = Timers(); bpy.app.handlers = H
sys.modules['bpy.app'] = bpy.app; sys.modules['bpy.app.handlers'] = H
bpy.path = types.SimpleNamespace(abspath=lambda p: p, clean_name=lambda n: ''.join(c if c.isalnum() else '_' for c in n), ensure_ext=lambda p, e: p if p.endswith(e) else p + e)
mu = types.ModuleType('mathutils'); mu.Matrix, mu.Vector = Matrix, Vector; sys.modules['mathutils'] = mu
def run_timers():
    refresh()
    for f in list(bpy.app.timers.f):
        if f() is None and f in bpy.app.timers.f: bpy.app.timers.f.remove(f)
EXT['object.mode_set'] = (lambda m, mode='OBJECT': {'FINISHED'}, {'mode': RP('mode', 'ENUM')}, 'Set Mode')

EXT['render.render'] = (lambda m, **k: {'FINISHED'}, {'animation': RP('animation', 'BOOLEAN')}, 'Render')
EXT['wm.path_open'] = (lambda m, **k: {'FINISHED'}, {'filepath': RP('filepath', 'STRING')}, 'Open')
class _Any:
    def __init__(s, *a, **k): pass
    def __getattr__(s, k): return lambda *a, **q: _Any()
gpu = types.ModuleType('gpu'); gpu.shader = types.SimpleNamespace(from_builtin=lambda n: _Any() if n in ('UNIFORM_COLOR', 'SMOOTH_COLOR', 'POLYLINE_UNIFORM_COLOR') else 1 / 0)
gpu.state = types.SimpleNamespace(blend_set=lambda m: None if m in ('NONE', 'ALPHA') else 1 / 0, line_width_set=lambda w: None)
blf = types.ModuleType('blf'); blf.size = lambda f, z: None; blf.color = lambda f, r, g, b, a: None; blf.dimensions = lambda f, t: (10., 10.); blf.position = lambda f, x, y, z: None; blf.draw = lambda f, t: None
ge, gb = types.ModuleType('gpu_extras'), types.ModuleType('gpu_extras.batch')
def _bfs(sh, kind, attrs): assert kind in ('LINES', 'TRIS', 'POINTS') and all(len(p) == 3 for p in attrs['pos']); return _Any()
gb.batch_for_shader = _bfs; ge.batch = gb
bx, bv = types.ModuleType('bpy_extras'), types.ModuleType('bpy_extras.view3d_utils'); bv.location_3d_to_region_2d = lambda reg, r3, p: Vector((p[0] * 10, p[1] * 10)); bx.view3d_utils = bv
sys.modules.update({'gpu': gpu, 'blf': blf, 'gpu_extras': ge, 'gpu_extras.batch': gb, 'bpy_extras': bx, 'bpy_extras.view3d_utils': bv})
