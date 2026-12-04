"""PS3 Eye (OV534 + OV7720) user-mode driver over WinUSB/libusb.

SPDX-License-Identifier: GPL-2.0-or-later
Register tables and USB protocol derive from the Linux gspca ov534 driver
(C) 2008 Antonio Ospite, Jim Paris, 2009 Jean-Francois Moine, Richard Kaswy, Max Thrun
(GPL-2.0-or-later), via PS3EYEDriver by Eugene Zatepyakin et al.
Needs WinUSB bound to interface 0 only (MI_00); the mic (MI_01) stays on usbaudio.sys.
"""
import ctypes
import sys
import threading
import time

import libusb_package
import numpy as np
import usb.backend.libusb1 as lb
import usb.core
import usb.util

VID, PID = 0x1415, 0x2000
EP_VIDEO = 0x81

OV534_INIT = [
    (0xe7, 0x3a), (0xf1, 0x42),
    (0x92, 0x01), (0x93, 0x18), (0x94, 0x10), (0x95, 0x10), (0xe2, 0x00), (0xe7, 0x3e),
    (0x96, 0x00), (0x97, 0x20), (0x97, 0x20), (0x97, 0x20), (0x97, 0x0a), (0x97, 0x3f),
    (0x97, 0x4a), (0x97, 0x20), (0x97, 0x15), (0x97, 0x0b),
    (0x8e, 0x40), (0x1f, 0x81), (0xc0, 0x50), (0xc1, 0x3c), (0xc2, 0x01), (0xc3, 0x01),
    (0x50, 0x89), (0x88, 0x08), (0x8d, 0x00), (0x8e, 0x00),
    (0x1c, 0x00), (0x1d, 0x00), (0x1d, 0x02), (0x1d, 0x00), (0x1d, 0x01), (0x1d, 0x2c), (0x1d, 0x00),
    (0x1c, 0x0a), (0x1d, 0x08), (0x1d, 0x0e),
    (0x34, 0x05), (0xe3, 0x04), (0x89, 0x00), (0x76, 0x00), (0xe7, 0x2e), (0x31, 0xf9),
    (0x25, 0x42), (0x21, 0xf0), (0xe5, 0x04),
]
OV772X_INIT = [
    (0x12, 0x80), (0x3d, 0x00), (0x12, 0x01), (0x11, 0x01), (0x14, 0x40), (0x15, 0x00),
    (0x63, 0xaa), (0x64, 0x87), (0x66, 0x00), (0x67, 0x02), (0x17, 0x26), (0x18, 0xa0),
    (0x19, 0x07), (0x1a, 0xf0), (0x29, 0xa0), (0x2a, 0x00), (0x2c, 0xf0), (0x20, 0x10),
    (0x4e, 0x0f), (0x3e, 0xf3), (0x0d, 0x41), (0x32, 0x00), (0x13, 0xf0), (0x22, 0x7f),
    (0x23, 0x03), (0x24, 0x40), (0x25, 0x30), (0x26, 0xa1), (0x2a, 0x00), (0x2b, 0x00),
    (0x13, 0xf7), (0x0c, 0xc0), (0x11, 0x00), (0x0d, 0x41), (0x8e, 0x00),
]
BRIDGE_START = {
    640: [(0x1c, 0x00), (0x1d, 0x00), (0x1d, 0x02), (0x1d, 0x00), (0x1d, 0x01), (0x1d, 0x2c), (0x1d, 0x00), (0xc0, 0x50), (0xc1, 0x3c)],
    320: [(0x1c, 0x00), (0x1d, 0x00), (0x1d, 0x02), (0x1d, 0x00), (0x1d, 0x00), (0x1d, 0x4b), (0x1d, 0x00), (0xc0, 0x28), (0xc1, 0x1e)],
}
SENSOR_START = {
    640: [(0x12, 0x01), (0x17, 0x26), (0x18, 0xa0), (0x19, 0x07), (0x1a, 0xf0), (0x29, 0xa0), (0x2c, 0xf0), (0x65, 0x20)],
    320: [(0x12, 0x41), (0x17, 0x3f), (0x18, 0x50), (0x19, 0x03), (0x1a, 0x78), (0x29, 0x50), (0x2c, 0x78), (0x65, 0x2f)],
}
# (fps, reg 0x11, reg 0x0d, bridge 0xe5); faster entries are flagged "partly corrupt" upstream, so omitted
RATES = {
    640: [(75, 0x01, 0x81, 0x02), (60, 0x00, 0x41, 0x04), (50, 0x01, 0x41, 0x02), (40, 0x02, 0xc1, 0x04),
          (30, 0x04, 0x81, 0x02), (25, 0x00, 0x01, 0x02), (20, 0x04, 0x41, 0x02), (15, 0x09, 0x81, 0x02),
          (10, 0x09, 0x41, 0x02), (8, 0x02, 0x01, 0x02), (5, 0x04, 0x01, 0x02), (3, 0x06, 0x01, 0x02),
          (2, 0x09, 0x01, 0x02)],
    320: [(187, 0x01, 0x81, 0x02), (150, 0x00, 0x41, 0x04), (137, 0x02, 0xc1, 0x02), (125, 0x01, 0x41, 0x02),
          (100, 0x02, 0xc1, 0x04), (90, 0x03, 0x81, 0x02), (75, 0x04, 0x81, 0x02), (60, 0x04, 0xc1, 0x04),
          (50, 0x04, 0x41, 0x02), (40, 0x06, 0x81, 0x03), (37, 0x00, 0x01, 0x04), (30, 0x04, 0x41, 0x04),
          (17, 0x18, 0xc1, 0x02), (15, 0x18, 0x81, 0x02), (12, 0x02, 0x01, 0x04), (10, 0x18, 0x41, 0x02),
          (7, 0x04, 0x01, 0x04), (5, 0x06, 0x01, 0x04), (3, 0x09, 0x01, 0x04), (2, 0x18, 0x01, 0x02)],
}
NUM_XFER, XFER_SIZE = 16, 65536
PAYLOAD = 2048  # bridge sends 2048-byte payloads, each with a 12-byte UVC-style header


class PS3Eye:
    def __init__(self, width=640, fps=60):
        self.width = 640 if width > 320 else 320
        self.height = self.width * 3 // 4
        self.fps, r11, r0d, re5 = next((r for r in RATES[self.width] if fps >= r[0]), RATES[self.width][-1])
        self._rate = (r11, r0d, re5)
        backend = libusb_package.get_libusb1_backend()
        self.dev = usb.core.find(idVendor=VID, idProduct=PID, backend=backend)
        if self.dev is None:
            raise RuntimeError("PS3 Eye non trovata (WinUSB su MI_00 installato?)")
        if sys.platform != "win32" and self.dev.is_kernel_driver_active(0):
            self.dev.detach_kernel_driver(0)  # gspca_ov534; reattached by replug or `modprobe -r/+`
        usb.util.claim_interface(self.dev, 0)
        self._lock = threading.Condition()
        self._frame = None
        self._seq = 0
        self._run = False
        self.dropped = 0
        self.error = None
        self.errors = 0
        self.raw_io = False
        self.ctrl = {}
        self.lut = None

    # --- register access -------------------------------------------------
    def reg_w(self, reg, val):
        self.dev.ctrl_transfer(0x40, 0x01, 0x00, reg, bytes([val]), 500)

    def reg_r(self, reg):
        return self.dev.ctrl_transfer(0xc0, 0x01, 0x00, reg, 1, 500)[0]

    def _sccb_ok(self):
        for _ in range(5):
            s = self.reg_r(0xf6)
            if s == 0x00:
                return True
            if s == 0x04:
                return False
        return False

    def sccb_w(self, reg, val):
        self.reg_w(0xf2, reg)
        self.reg_w(0xf3, val)
        self.reg_w(0xf5, 0x37)
        if not self._sccb_ok():
            raise IOError(f"SCCB write 0x{reg:02x} fallita")

    def sccb_r(self, reg):
        self.reg_w(0xf2, reg)
        self.reg_w(0xf5, 0x33)
        self._sccb_ok()
        self.reg_w(0xf5, 0xf9)
        self._sccb_ok()
        return self.reg_r(0xf4)

    def led(self, on):
        self.reg_w(0x21, self.reg_r(0x21) | 0x80)
        v = self.reg_r(0x23)
        self.reg_w(0x23, (v | 0x80) if on else (v & 0x7f))
        if not on:
            self.reg_w(0x21, self.reg_r(0x21) & 0x7f)

    # --- controls (OV7720 registers) --------------------------------------
    def set(self, name, val):
        val = int(val)
        if name == "autogain":
            self.sccb_w(0x13, 0xf7 if val else 0xf0)
            v = self.sccb_r(0x64)
            self.sccb_w(0x64, (v | 0x03) if val else (v & 0xfc))
        elif name == "awb":
            self.sccb_w(0x63, 0xe0 if val else 0xaa)
        elif name == "gain":  # 0..63
            hi = {0x00: 0x00, 0x10: 0x30, 0x20: 0x70, 0x30: 0xf0}[val & 0x30]
            self.sccb_w(0x00, (val & 0x0f) | hi)
        elif name == "exposure":  # 0..255
            self.sccb_w(0x08, val >> 7)
            self.sccb_w(0x10, (val << 1) & 0xff)
        elif name in ("red", "blue", "green"):  # channel gains, effective with awb=0
            self.sccb_w({"blue": 0x42, "red": 0x43, "green": 0x44}[name], val)
        elif name in ("brightness", "contrast", "gamma"):
            # Sensor runs in RAW Bayer mode, so its DSP brightness/contrast regs (0x9b/0x9c) are
            # no-ops (measured). Done on the host instead, as a LUT applied in to_bgr().
            self.ctrl[name] = val
            b, c, g = (self.ctrl.get("brightness", 0), self.ctrl.get("contrast", 100),
                       max(self.ctrl.get("gamma", 100), 1))
            x = np.arange(256) / 255.0
            lut = ((x ** (100.0 / g)) * 255 - 128) * c / 100.0 + 128 + b
            self.lut = None if (b, c, g) == (0, 100, 100) else np.clip(lut, 0, 255).astype(np.uint8)
        elif name in ("flip_h", "flip_v"):
            self.ctrl[name] = val
            v = self.sccb_r(0x0c) & ~0xc0
            v |= 0 if self.ctrl.get("flip_h") else 0x40
            v |= 0 if self.ctrl.get("flip_v") else 0x80
            self.sccb_w(0x0c, v)
        else:
            raise KeyError(name)
        self.ctrl[name] = val

    # --- streaming --------------------------------------------------------
    def start(self, **controls):
        self.reg_w(0xe7, 0x3a)
        self.reg_w(0xe0, 0x08)
        time.sleep(0.1)
        self.reg_w(0xf1, 0x42)
        self.sccb_w(0x12, 0x80)
        time.sleep(0.01)
        for r, v in OV534_INIT:
            self.reg_w(r, v)
        self.led(1)
        for r, v in OV772X_INIT:
            self.sccb_w(r, v)
        self.reg_w(0xe0, 0x09)
        for r, v in BRIDGE_START[self.width]:
            self.reg_w(r, v)
        for r, v in SENSOR_START[self.width]:
            self.sccb_w(r, v)
        r11, r0d, re5 = self._rate
        self.sccb_w(0x11, r11)
        self.sccb_w(0x0d, r0d)
        self.reg_w(0xe5, re5)
        defaults = dict(autogain=1, awb=1, gain=20, exposure=120, brightness=0, contrast=100, gamma=100,
                        red=128, blue=128, green=128, flip_h=0, flip_v=0)
        defaults.update(controls)
        for k, v in defaults.items():
            self.set(k, v)
        self.led(1)
        self.dev.clear_halt(EP_VIDEO)
        self.reg_w(0xe0, 0x00)  # start stream
        self._run = True
        self._thread = threading.Thread(target=self._reader, daemon=True)
        self._thread.start()

    def _reader(self):
        # Async bulk: keep NUM_XFER transfers queued, else the OV534 FIFO overruns between reads
        # and truncates frames (seen as 76-byte payload + ERR/EOF with sync reads).
        lib = lb._lib
        handle = self.dev._ctx.handle.handle
        ctx = self.dev._ctx.backend.ctx
        size = self.width * self.height
        frame = np.empty(size, np.uint8)
        st = {"pos": 0, "pts": None, "fid": None, "active": False}
        self._inflight = 0

        def feed(data):
            for off in range(0, len(data), PAYLOAD):
                p = data[off:off + PAYLOAD]
                flags = int(p[1]) if len(p) >= 12 else 0
                if flags & 0x40:
                    self.errors += 1  # bridge reported an error (e.g. FIFO overrun)
                if len(p) < 12 or p[0] != 12 or flags & 0x40 or not flags & 0x04:
                    st["active"] = False  # bad header / error / no PTS: drop until next frame
                    continue
                pts = int.from_bytes(p[2:6].tobytes(), "little")
                fid = flags & 1
                if pts != st["pts"] or fid != st["fid"]:
                    if st["active"]:
                        self.dropped += 1  # previous frame never got EOF
                    st.update(pts=pts, fid=fid, pos=0, active=True)
                if not st["active"]:
                    continue
                body, pos = p[12:], st["pos"]
                if pos + len(body) > size:
                    st["active"] = False
                    self.dropped += 1
                    continue
                frame[pos:pos + len(body)] = body
                pos += len(body)
                st["pos"] = pos
                if flags & 0x02:  # EOF
                    st.update(pts=None, active=False)
                    if pos == size:
                        with self._lock:
                            self._frame = frame.reshape(self.height, self.width).copy()
                            self._seq += 1
                            self._lock.notify_all()
                    else:
                        self.dropped += 1

        def done(xfer_p):
            t = xfer_p.contents
            if t.status == lb.LIBUSB_TRANSFER_COMPLETED:
                feed(np.ctypeslib.as_array(ctypes.cast(t.buffer, ctypes.POINTER(ctypes.c_ubyte)),
                                           (t.actual_length,)) if t.actual_length else b"")
                if self._run and lib.libusb_submit_transfer(xfer_p) == 0:
                    return
            elif t.status != lb.LIBUSB_TRANSFER_CANCELLED:
                self.error = lb._str_transfer_error.get(t.status, t.status)
                self._run = False
            self._inflight -= 1

        # RAW_IO: WinUSB hands all queued reads to the host controller at once instead of serially;
        # without it the gaps between reads overrun the OV534 FIFO at 640x480 >= 40 fps.
        # Needs libusb >= 1.0.28 (libusb-package ships 1.0.30); older builds just run without it.
        if hasattr(lib, "libusb_endpoint_set_raw_io"):
            self.raw_io = lib.libusb_endpoint_set_raw_io(handle, ctypes.c_ubyte(EP_VIDEO), 1) == 0
        self._cb = lb._libusb_transfer_cb_fn_p(done)
        self._xfers = []
        for _ in range(NUM_XFER):
            buf = (ctypes.c_ubyte * XFER_SIZE)()
            x = lib.libusb_alloc_transfer(0)
            t = x.contents
            t.dev_handle, t.endpoint, t.type, t.timeout = handle, EP_VIDEO, lb._LIBUSB_TRANSFER_TYPE_BULK, 0
            t.buffer, t.length, t.callback = ctypes.cast(buf, ctypes.c_void_p), XFER_SIZE, self._cb
            self._xfers.append((x, buf))
            if lib.libusb_submit_transfer(x) == 0:
                self._inflight += 1
        while self._run or self._inflight:
            if not self._run:
                for x, _ in self._xfers:
                    lib.libusb_cancel_transfer(x)
            lib.libusb_handle_events(ctx)
        for x, _ in self._xfers:
            lib.libusb_free_transfer(x)

    def read(self, timeout=2.0):
        """Return the newest raw Bayer (GRBG) frame as HxW uint8, waiting for a new one."""
        with self._lock:
            seq = self._seq
            if not self._lock.wait_for(lambda: self._seq != seq, timeout):
                raise TimeoutError(f"nessun frame dalla PS3 Eye ({self.error or 'timeout'})")
            return self._frame

    def stop(self):
        if not getattr(self, "_thread", None):
            return
        self._run = False
        self._thread.join(2)
        self.reg_w(0xe0, 0x09)
        self.led(0)
        usb.util.release_interface(self.dev, 0)
        usb.util.dispose_resources(self.dev)
        self._thread = None


def to_bgr(bayer, lut=None):
    import cv2
    # sensor pattern is GRBG; OpenCV names Bayer codes by the 2nd row, so GRBG == COLOR_BayerGB2BGR
    # LUT on the 1-channel Bayer data: 3x less work than on BGR, same result for per-pixel curves
    return cv2.cvtColor(bayer if lut is None else cv2.LUT(bayer, lut), cv2.COLOR_BayerGB2BGR)
