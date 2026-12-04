"""Persistent PS3 Eye settings shared by the service and the companion (JSON in the user profile)."""
import json
import os
import sys

DIR = (os.path.join(os.environ["LOCALAPPDATA"], "PS3Eye") if sys.platform == "win32"
       else os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "ps3eye"))
PATH = os.path.join(DIR, "settings.json")

# name: (default, min, max); 0/1 ranges are switches. Ranges follow the OV7720 registers.
CONTROLS = {
    "autogain": (1, 0, 1), "awb": (1, 0, 1), "gain": (20, 0, 63), "exposure": (120, 0, 255),
    "brightness": (0, -100, 100), "contrast": (100, 0, 200), "gamma": (100, 30, 300),
    "red": (128, 0, 255), "green": (128, 0, 255), "blue": (128, 0, 255), "flip_h": (0, 0, 1), "flip_v": (0, 0, 1),
}
MODES = {640: [75, 60, 50, 40, 30, 25, 20, 15], 320: [187, 150, 137, 125, 100, 75, 60, 50, 40, 30]}
DEFAULT = {"width": 640, "fps": 60, "controls": {k: v[0] for k, v in CONTROLS.items()}}


def load():
    s = json.loads(json.dumps(DEFAULT))
    try:
        with open(PATH, encoding="utf-8") as f:
            user = json.load(f)
    except (OSError, ValueError):
        return s
    if user.get("width") in MODES:
        s["width"] = user["width"]
    if isinstance(user.get("fps"), int) and user["fps"] > 0:
        s["fps"] = user["fps"]
    for k, v in (user.get("controls") or {}).items():
        if k in CONTROLS and isinstance(v, int):
            s["controls"][k] = min(max(v, CONTROLS[k][1]), CONTROLS[k][2])  # clamp: file is user-editable
    return s


def save(s):
    os.makedirs(DIR, exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)
    os.replace(tmp, PATH)  # atomic: the service never reads a half-written file


def mtime():
    try:
        return os.stat(PATH).st_mtime_ns
    except OSError:
        return 0
