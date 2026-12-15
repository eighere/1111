"""Load the vendored MPFB2 add-on inside headless bpy (outside Blender's extension repo)."""
import os, sys
import bpy
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "vendor"))
_USER = os.path.join(HERE, "build", "mpfb_user"); os.makedirs(_USER, exist_ok=True)
_orig = bpy.utils.extension_path_user


def _ext_path_user(package, path="", create=False):
    try:
        return _orig(package, path=path, create=create)
    except ValueError:
        p = os.path.join(_USER, path); os.makedirs(p, exist_ok=True) if create else None
        return p


bpy.utils.extension_path_user = _ext_path_user
import mpfb  # noqa: E402
import re as _re
_src = open(os.path.join(HERE, "vendor", "mpfb", "_preferences.py")).read()
_DEFAULTS = {}
for _m in _re.finditer(r"(\w+): bpy\.props\.(\w+)\((.*?)\n    \)", _src, _re.S):
    _d = _re.search(r"default=([^\n,]+)", _m.group(3))
    if _d:
        try:
            _DEFAULTS[_m.group(1)] = eval(_d.group(1))
        except Exception:
            _DEFAULTS[_m.group(1)] = None
_DEFAULTS.setdefault("mpfb_shelf_label", "")


def _get_pref(name):
    return _DEFAULTS.get(name)


mpfb.get_preference = _get_pref
mpfb.set_preference = lambda name, value: _DEFAULTS.__setitem__(name, value)
try:
    mpfb.register()
except Exception as e:  # UI registration may partially fail headless; services still work
    print("mpfb.register warning:", e)
from mpfb.services.humanservice import HumanService  # noqa: E402,F401
from mpfb.services.targetservice import TargetService  # noqa: E402,F401
from mpfb.services.rigservice import RigService  # noqa: E402,F401
