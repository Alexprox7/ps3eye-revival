"""Self-check on real hardware: python test_capture.py [width] [fps]
Grabs 3 s of frames, prints real fps / dropped frames, saves a debayered snapshot."""
import sys
import time

import cv2

from ps3eye import PS3Eye, to_bgr

w = int(sys.argv[1]) if len(sys.argv) > 1 else 640
fps = int(sys.argv[2]) if len(sys.argv) > 2 else 60
cam = PS3Eye(w, fps)
cam.start()
try:
    frame = cam.read()
    assert frame.shape == (cam.height, cam.width)
    n, t0 = 0, time.perf_counter()
    while time.perf_counter() - t0 < 3:
        frame = cam.read()
        n += 1
    real = n / (time.perf_counter() - t0)
    out = f"snapshot_{cam.width}x{cam.height}.png"
    cv2.imwrite(out, to_bgr(frame))
    print(f"{cam.width}x{cam.height} richiesti {cam.fps} fps -> misurati {real:.1f} fps, scartati {cam.dropped}, salvato {out}")
    assert real > cam.fps * 0.9, "frame rate sotto il 90% del nominale"
finally:
    cam.stop()
