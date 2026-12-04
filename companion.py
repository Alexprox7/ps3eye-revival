"""PS3 Eye companion (Windows + Linux): image controls, mode, live preview, 4-mic levels.

Windows: edits settings.json, which the background service applies live; preview is read from
the virtual camera's shared memory. Linux: drives the in-kernel gspca_ov534 driver via v4l2-ctl.
  python companion.py           GUI
  python companion.py --apply   (Linux) re-apply saved controls, used by the udev/systemd hook
"""
import glob
import mmap
import re
import struct
import subprocess
import sys
import time

import numpy as np

import settings

WIN = sys.platform == "win32"


# --- video backends ------------------------------------------------------------------------
class WinBackend:
    """Talks to ps3eye_service through settings.json and the softcam shared memory."""
    SHM = "PS3Eye Camera/SharedMemory"

    def __init__(self):
        self.cfg = settings.load()
        self.controls = {k: (lo, hi, self.cfg["controls"][k]) for k, (_, lo, hi) in settings.CONTROLS.items()}
        self.shm, self.beat, self.beat_t = None, None, 0.0

    def set(self, name, value):
        self.cfg["controls"][name] = value
        settings.save(self.cfg)

    def set_mode(self, width, fps):
        self.cfg["width"], self.cfg["fps"] = width, fps
        settings.save(self.cfg)
        self._close()  # the service recreates the shared memory at the new size

    def frame(self):
        import ctypes
        if self.shm is None:
            # open only an existing mapping: creating one here would block the service from starting
            h = ctypes.windll.kernel32.OpenFileMappingW(0x0004, False, self.SHM)
            if not h:
                return None
            ctypes.windll.kernel32.CloseHandle(h)
            hdr = mmap.mmap(-1, 24, tagname=self.SHM)
            off, w, hh = struct.unpack_from("<IHH", hdr)  # softcam FrameBuffer::Header
            hdr.close()
            self.shm = (mmap.mmap(-1, off + w * hh * 3, tagname=self.SHM), off, w, hh)
        m, off, w, h = self.shm
        # The service bumps a heartbeat byte every 20 ms. If it stops, the service died or restarted:
        # drop our mapping, or we'd keep the stale one alive and block the new instance from starting.
        now = time.monotonic()
        if m[14] != self.beat:
            self.beat, self.beat_t = m[14], now
        elif now - self.beat_t > 1.0:
            self._close()
            return None
        m[13] = 1  # mark "receiver alive" so the service streams while the preview is open
        return np.frombuffer(m[off:off + w * h * 3], np.uint8).reshape(h, w, 3)

    def _close(self):
        if self.shm:
            self.shm[0].close()
        self.shm, self.beat, self.beat_t = None, None, time.monotonic()


class LinuxBackend:
    """In-kernel driver: controls via v4l2-ctl, preview via OpenCV V4L2."""

    def __init__(self):
        devs = sorted(glob.glob("/dev/v4l/by-id/*USB_Camera-B4*-video-index0"))
        if not devs:
            raise SystemExit("PS3 Eye non trovata (modulo gspca_ov534 caricato?)")
        self.dev = devs[0]
        self.cfg = settings.load()
        self.controls = {}
        out = subprocess.run(["v4l2-ctl", "-d", self.dev, "--list-ctrls"], capture_output=True, text=True).stdout
        for m in re.finditer(r"^\s*(\w+) 0x\w+ \((int|bool|menu)\)\s*:\s*(.*)$", out, re.M):
            kv = dict(re.findall(r"(\w+)=(-?\d+)", m.group(3)))
            lo, hi = int(kv.get("min", 0)), int(kv.get("max", 1))
            self.controls[m.group(1)] = (lo, hi, int(kv.get("value", 0)))
        self.cap = None

    def set(self, name, value):
        subprocess.run(["v4l2-ctl", "-d", self.dev, "-c", f"{name}={value}"], check=False)
        self.cfg.setdefault("v4l2", {})[name] = value
        settings.save(self.cfg)

    def apply_saved(self):
        for k, v in self.cfg.get("v4l2", {}).items():
            if k in self.controls:
                subprocess.run(["v4l2-ctl", "-d", self.dev, "-c", f"{k}={v}"], check=False)

    def set_mode(self, width, fps):
        self.cfg["width"], self.cfg["fps"] = width, fps
        settings.save(self.cfg)
        if self.cap:
            self.cap.release()
            self.cap = None

    def frame(self):
        import cv2
        if self.cap is None:
            self.cap = cv2.VideoCapture(self.dev, cv2.CAP_V4L2)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.cfg["width"])
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.cfg["width"] * 3 // 4)
            self.cap.set(cv2.CAP_PROP_FPS, self.cfg["fps"])
        ok, f = self.cap.read()
        return f if ok else None


# --- microphone levels ----------------------------------------------------------------------
class Mic:
    def __init__(self):
        self.levels = np.zeros(4)
        self.stream = None
        try:
            import sounddevice as sd
            dev = next(i for i, d in enumerate(sd.query_devices())
                       if "USB Camera" in d["name"] and d["max_input_channels"] >= 4)
            self.stream = sd.InputStream(device=dev, channels=4, samplerate=16000, dtype="float32",
                                         blocksize=800, callback=self._cb)
            self.stream.start()
        except Exception as e:  # mic busy/missing must not kill the GUI
            self.error = str(e) or "microfono PS3 Eye non trovato"

    def _cb(self, data, *_):
        rms = np.sqrt((data ** 2).mean(0))
        self.levels = np.maximum(rms, self.levels * 0.85)  # fast attack, slow release


# --- GUI ---------------------------------------------------------------------------------------
LABELS = {"autogain": "Esposizione/guadagno auto", "awb": "Bilanciamento bianco auto", "gain": "Guadagno",
          "exposure": "Esposizione", "brightness": "Luminosità", "contrast": "Contrasto", "gamma": "Gamma",
          "sharpness": "Nitidezza", "red": "Rosso", "green": "Verde", "blue": "Blu", "flip_h": "Specchia orizzontale",
          "flip_v": "Capovolgi verticale"}


def main():
    import tkinter as tk
    from tkinter import ttk
    be = WinBackend() if WIN else LinuxBackend()
    root = tk.Tk()
    root.title("PS3 Eye")
    left, right = ttk.Frame(root, padding=8), ttk.Frame(root, padding=8)
    left.grid(row=0, column=0, sticky="n")
    right.grid(row=0, column=1, sticky="n")

    # mode
    modes = [f"{w}x{w * 3 // 4} @ {f} fps" for w, fs in settings.MODES.items() for f in fs]
    mode = tk.StringVar(value=f"{be.cfg['width']}x{be.cfg['width'] * 3 // 4} @ {be.cfg['fps']} fps")
    ttk.Label(left, text="Modalità").grid(row=0, column=0, sticky="w")
    box = ttk.Combobox(left, textvariable=mode, values=modes, state="readonly", width=24)
    box.grid(row=0, column=1, sticky="we", pady=2)
    box.bind("<<ComboboxSelected>>", lambda _: be.set_mode(int(mode.get().split("x")[0]),
                                                             int(mode.get().split("@ ")[1].split()[0])))

    # controls
    for r, (name, (lo, hi, val)) in enumerate(be.controls.items(), start=1):
        ttk.Label(left, text=LABELS.get(name, name.replace("_", " "))).grid(row=r, column=0, sticky="w")
        if hi - lo == 1:
            v = tk.IntVar(value=val)
            ttk.Checkbutton(left, variable=v, command=lambda n=name, v=v: be.set(n, v.get())).grid(
                row=r, column=1, sticky="w")
        else:
            v = tk.IntVar(value=val)
            s = ttk.Scale(left, from_=lo, to=hi, length=220, variable=v)
            s.grid(row=r, column=1, sticky="we")
            # write on release only: one settings write per gesture, not per pixel of drag
            s.bind("<ButtonRelease-1>", lambda _, n=name, v=v: be.set(n, int(round(v.get()))))

    # preview + mic meters
    view = ttk.Label(right)
    view.grid(row=0, column=0)
    meters = tk.Canvas(right, width=320, height=70, highlightthickness=0)
    meters.grid(row=1, column=0, pady=6)
    status = ttk.Label(right, text="")
    status.grid(row=2, column=0, sticky="w")
    mic = Mic()
    state = {"img": None, "t": time.monotonic(), "n": 0, "fps": 0.0}

    def tick():
        f = be.frame()
        if f is not None:
            small = f[::2, ::2] if f.shape[1] > 320 else f
            rgb = np.ascontiguousarray(small[:, :, ::-1])
            ppm = b"P6 %d %d 255 " % (rgb.shape[1], rgb.shape[0]) + rgb.tobytes()
            state["img"] = tk.PhotoImage(data=ppm, format="PPM")
            view.configure(image=state["img"])
            state["n"] += 1
        now = time.monotonic()
        if now - state["t"] >= 1:
            state["fps"], state["n"], state["t"] = state["n"] / (now - state["t"]), 0, now
        meters.delete("all")
        for i, lv in enumerate(mic.levels):
            db = 20 * np.log10(max(lv, 1e-5))
            w = int(np.clip((db + 70) / 70, 0, 1) * 300)
            meters.create_rectangle(10, 5 + i * 16, 10 + w, 17 + i * 16, fill="#3a7", width=0)
            meters.create_text(5, 11 + i * 16, text=str(i + 1), anchor="e")
        status.configure(text=(f"anteprima {state['fps']:.0f} fps" if f is not None else "in attesa della camera…")
                         + ("" if mic.stream else f"  |  mic: {getattr(mic, 'error', '')}"))
        root.after(33, tick)

    tick()
    root.mainloop()


if __name__ == "__main__":
    if "--apply" in sys.argv:
        LinuxBackend().apply_saved()
    else:
        main()
