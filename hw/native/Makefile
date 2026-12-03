# Native helpers of the Pi app. Build on the Pi: make -C hw/native   (g++ from build-essential)
# max30102_flicker         the MAX30102 mode's LED writer (both DACs on one schedule) (hw/max30102_flicker.py starts it when it is built)
# max30102_flicker_timing  same, logging each write time to $MAX30102_FLICKER_TIMING (bench only, never started by the app)
CXX ?= g++
CXXFLAGS ?= -O2 -std=c++17 -pthread -Wall -Wextra -Wpedantic -Wconversion -D_FORTIFY_SOURCE=2 -fstack-protector-strong -fPIE
LDFLAGS ?= -pthread -pie -Wl,-z,relro,-z,now

all: max30102_flicker

max30102_flicker: max30102_flicker.cpp
	$(CXX) $(CXXFLAGS) -o $@ $< $(LDFLAGS)

max30102_flicker_timing: max30102_flicker.cpp
	$(CXX) $(CXXFLAGS) -DFLICKER_TIMING -o $@ $< $(LDFLAGS)

clean:
	rm -f max30102_flicker max30102_flicker_timing

.PHONY: all clean
