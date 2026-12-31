# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Clock and latch control for a 16-bit gamepad.

# Classic 16-bit controller poll. UIO2 is clock, UIO3 is latch, UI4 is data.
# 24.576 MHz. Active-low button states arrive B first.
.trap retry
poll: drive 11
delay 294
drive 01
delay 146
li r2 8
low: msb r0 2
drive 00
delay 146
drive 01
delay 144
djnz r2 low
msb r1 2
drive 00
delay 146
drive 01
li r2 7
delay 144
high: msb r1 2
drive 00
delay 146
drive 01
delay 144
djnz r2 high
not r0 r0
not r1 r1
send r0 4096
send r1 4096
li r2 90
idle: delay 4095
djnz r2 idle
jump poll
retry: recover poll
