# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Threshold trigger with hysteresis.

# Trigger once at 192, rearm below 64. Count events on Q.
while True:
    x = recv_a()
    if x < 64:
        active = 0
    if active:
        continue
    if 191 < x:
        active = 1
        events += 1
        drive(events, 15)
        send_b(x)
