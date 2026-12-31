# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - FlySky iBUS channel frame validation.

# FlySky iBUS 32-byte channel packet. Subtract the 30 bytes from 0xffff.
while True:
    if recv_a() == 32:
        if recv_a() == 64:
            low = 159
            high = 255
            count = 28
            while count:
                x = recv_a()
                if count == 28:
                    first = x
                high -= low < x
                low -= x
                count -= 1
            low ^= recv_a()
            high ^= recv_a()
            if low | high:
                continue
            send_b(first)
