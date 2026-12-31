# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Pelco-D camera pan command filter.

# Follow the pan speed of camera 3 on validated seven-byte commands.
while True:
    if recv_a() == 255:
        address = recv_a()
        total = address + recv_a() + recv_a()
        pan = recv_a()
        total += pan
        total += recv_a()
        if total == recv_a():
            if address == 3:
                send_b(pan)
