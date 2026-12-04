"""Feeds the PS3 Eye into the "PS3 Eye Camera" DirectShow device (vcam/softcam.dll).

Runs in background at logon (see install.ps1). The USB stream and LED are on only while
some app is actually pulling frames; otherwise the camera idles. Survives unplug/replug.
Settings (resolution, fps, image controls) come from settings.json and apply live.
"""
import ctypes
import logging
import os
import sys
import time

import settings
from ps3eye import PS3Eye, to_bgr

HERE = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
DLL = os.environ.get("PS3EYE_VCAM_DLL") or next(
    (p for p in (os.path.join(HERE, "softcam.dll"), os.path.join(HERE, "vcam", "x64", "Release", "softcam.dll"))
     if os.path.exists(p)), "softcam.dll")
IDLE_AFTER = 3.0  # s without a receiver before the camera is switched off
POLL = 0.25

os.makedirs(settings.DIR, exist_ok=True)
logging.basicConfig(filename=os.path.join(settings.DIR, "service.log"), level=logging.INFO,
                    format="%(asctime)s %(message)s")
# --noconsole build: without this an uncaught error would vanish without a trace
sys.excepthook = lambda *exc: logging.critical("errore fatale", exc_info=exc)


class VCam:
    def __init__(self):
        self.sc = sc = ctypes.CDLL(DLL)
        sc.scCreateCamera.restype = ctypes.c_void_p
        sc.scCreateCamera.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_float]
        sc.scDeleteCamera.argtypes = [ctypes.c_void_p]
        sc.scSendFrame.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        sc.scIsConnected.argtypes = [ctypes.c_void_p]
        sc.scIsConnected.restype = ctypes.c_bool
        self.h, self.width = None, 0

    def resize(self, width):
        if self.h:
            self.sc.scDeleteCamera(self.h)
        # Fails while an app still maps the previous instance's shared memory (e.g. the companion or a
        # call left open across a service restart): wait for it to let go instead of exiting.
        attempt = 0
        while True:
            self.h = self.sc.scCreateCamera(width, width * 3 // 4, 0.0)  # 0 = push frames as they arrive
            if self.h:
                break
            if attempt % 30 == 0:
                logging.warning("camera virtuale ancora occupata da un'app: riprovo")
            attempt += 1
            time.sleep(2)
        self.width = width

    def pulled(self):
        return self.sc.scIsConnected(self.h)

    def send(self, frame):
        self.sc.scSendFrame(self.h, frame.ctypes.data)


def main():
    # the logon/watchdog task starts us every few minutes: leave quietly if already running
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    _mutex = k32.CreateMutexW(None, False, r"Local\PS3EyeService")  # held until process exit
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return
    logging.info("servizio avviato (pid %d)", os.getpid())
    vcam = VCam()
    cfg, cfg_t = settings.load(), settings.mtime()
    vcam.resize(cfg["width"])
    cam, last_seen, hits, next_poll = None, -IDLE_AFTER, [], 0.0
    while True:
        now = time.monotonic()
        if now >= next_poll:
            next_poll = now + POLL
            if vcam.pulled():
                hits = [t for t in hits if now - t < 1.5] + [now]
                # an app listing cameras instantiates the filter once; a real capture keeps pulling
                if cam is not None or len(hits) >= 2:
                    last_seen = now
            t = settings.mtime()
            if t != cfg_t:
                new, cfg_t = settings.load(), t
                if cam and (new["width"], new["fps"]) != (cfg["width"], cfg["fps"]):
                    cam.stop()
                    cam = None
                elif cam:
                    for k, v in new["controls"].items():
                        if cfg["controls"].get(k) != v:
                            cam.set(k, v)
                cfg = new
                logging.info("impostazioni aggiornate: %d px @ %d fps", cfg["width"], cfg["fps"])
        if cam is None:
            if now - last_seen > IDLE_AFTER:
                if vcam.width != cfg["width"]:
                    vcam.resize(cfg["width"])
                time.sleep(POLL)
                continue
            try:
                if vcam.width != cfg["width"]:
                    vcam.resize(cfg["width"])
                cam = PS3Eye(cfg["width"], cfg["fps"])
                cam.start(**cfg["controls"])
                logging.info("stream avviato %dx%d @ %d fps", cam.width, cam.height, cam.fps)
            except Exception as e:  # unplugged / driver missing: retry, never die
                logging.warning("camera non disponibile: %s", e)
                cam = None
                time.sleep(2)
                continue
        if now - last_seen > IDLE_AFTER:
            cam.stop()
            cam = None
            logging.info("nessuna app connessa: camera in pausa")
            continue
        try:
            vcam.send(to_bgr(cam.read(), cam.lut))
        except Exception as e:
            logging.warning("stream interrotto: %s", e)
            try:
                cam.stop()
            except Exception:
                pass
            cam = None


if __name__ == "__main__":
    main()
