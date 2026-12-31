# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Dallas ROM CRC verification.

# Dallas ROM code. Accept only zero residue across all eight bytes.
while True:
    family = recv_a()
    crc = reverse(family)
    left = 8
    while left:
        bit = 8
        while bit:
            crc = fold(crc, 49)
            bit -= 1
        left -= 1
        if left:
            crc ^= reverse(recv_a())
    if crc == 0:
        send_b(family)
