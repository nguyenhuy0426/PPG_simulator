"""Left click through XTEST: xclick.py X Y (root coordinates)."""
import ctypes
import sys
import time

x11 = ctypes.CDLL("libX11.so.6")
xt = ctypes.CDLL("libXtst.so.6")
x11.XOpenDisplay.restype = ctypes.c_void_p
dpy = ctypes.c_void_p(x11.XOpenDisplay(None))
x, y = map(int, sys.argv[1:3])
xt.XTestFakeMotionEvent(dpy, -1, x, y, 0)
x11.XFlush(dpy)
time.sleep(0.1)
xt.XTestFakeButtonEvent(dpy, 1, 1, 0)
x11.XFlush(dpy)
time.sleep(0.05)
xt.XTestFakeButtonEvent(dpy, 1, 0, 0)
x11.XFlush(dpy)
x11.XCloseDisplay(dpy)
