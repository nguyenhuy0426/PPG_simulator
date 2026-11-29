"""xwd (ZPixmap, 32 bpp) to PNG: xwd2png.py in.xwd out.png (needs Pillow; the app venv or python3-pil)."""
import struct
import sys

from PIL import Image

d = open(sys.argv[1], "rb").read()
h = struct.unpack(">25I", d[:100])
hsize, w, ht, bpl, ncol, bo = h[0], h[4], h[5], h[12], h[19], h[7]
off = hsize + ncol * 12
Image.frombuffer("RGBX", (w, ht), d[off:off + bpl * ht], "raw", "BGRX" if bo == 0 else "XRGB", bpl, 1) \
    .convert("RGB").save(sys.argv[2])
