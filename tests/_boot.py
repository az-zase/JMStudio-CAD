import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
if "jewelmaker_studio" not in sys.modules:
    pkg = types.ModuleType("jewelmaker_studio")
    pkg.__path__ = [os.path.join(ROOT, "jewelmaker_studio")]
    sys.modules["jewelmaker_studio"] = pkg
from jewelmaker_studio import generators_index
