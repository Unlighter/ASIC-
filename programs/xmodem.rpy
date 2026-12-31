# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - XMODEM block and sequence validation.

# Checksum-mode block receiver. ACK good blocks and duplicates.
# Display the last accepted sequence, no payload storage.
expected = 1
while True:
    control = recv_a()
    if control == 4:
        send_b(6)
        expected = 1
        continue
    if control == 1:
        seq = recv_a()
        error = seq ^ recv_a() ^ 255
        count = 128
        total = 0
        while count:
            total += recv_a()
            count -= 1
        error |= total ^ recv_a()
        if error:
            send_b(21)
        else:
            if seq == expected:
                drive(seq, 15)
                expected += 1
                send_b(6)
            else:
                if seq == (expected - 1):
                    send_b(6)
                else:
                    send_b(21)
