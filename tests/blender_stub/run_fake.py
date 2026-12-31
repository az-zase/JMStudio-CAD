import os, sys, warnings
HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv=[a for a in sys.argv if a not in ('jc','nojc')]; sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]
warnings.simplefilter('error', RuntimeWarning)
import types, fakebpy as fb, bpy
import jewelmaker_studio as J
bpy.context.preferences.addons.append(types.SimpleNamespace(module='jewelmaker_studio', preferences=None))
J.register(); print('регистрация: классов', len(fb.REG), 'операторов', len(fb.OPS), 'панелей', len(fb.PANELS))
fb.draw_all(); print('панели нарисованы')
from jewelmaker_studio.core import unite
unite.LEVELS = {k: (v[0], .3, 60_000, 9.0) for k, v in unite.LEVELS.items()}
only = sys.argv[1:] or None
from jewelmaker_studio.tests import selftest
rep, path = selftest.run(bpy.context, only)
print(rep.as_text())
