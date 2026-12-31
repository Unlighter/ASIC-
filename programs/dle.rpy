# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - DLE byte unescaping.

# DLE STX / DLE ETX. A doubled DLE represents a literal 0x10.
while True:
    x = recv_a()
    if x == 16:
        x = recv_a()
        if x == 2:
            active = 1
            continue
        if x ^ 16:
            active = 0
            continue
    if active:
        send_b(x)
