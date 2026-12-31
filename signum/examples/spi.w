# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Mode 0 SPI transmitter.

# Mode 0, data on C0, clock on C1. Marker high during the frame.
.trap retry
drive 00
again: recv r0 4096
load_shift r0
li r1 8
mark 1
bitloop: shiftout 7 00 01 zero one
zero: drive 10
delay 2
drive 00
jump next
one: drive 11
delay 2
drive 01
jump next
next: djnz r1 bitloop
mark 0
send r0 32
jump again
retry: recover 0
