#!/usr/bin/env python3
"""serial_capture.py SECONDS OUT.log [CMD ...] — log the ESP32-S3 receiver's serial lines with the laptop's receive time.

Capture only: it never touches the Pi, the LEDs or the app. The simulator is driven from the app's own GUI.
Each line is "<epoch s> <line>". Opening the port resets the board, so the first seconds are start-up lines."""
import sys
import time

import serial

seconds, out, commands = float(sys.argv[1]), sys.argv[2], sys.argv[3:]
port = serial.Serial("/dev/ttyACM0", 115200, timeout=0.2)
start, sent = time.time(), False
with open(out, "w", buffering=1) as log:   # line-buffered: readable while it runs
    while time.time()-start < seconds:
        if not sent and time.time()-start > 2.0:
            for command in commands:
                port.write((command+"\n").encode())
                time.sleep(0.05)
            sent = True
        line = port.readline()
        if line:
            log.write(f"{time.time():.3f} {line.decode(errors='replace').rstrip()}\n")
