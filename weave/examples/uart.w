# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - UART receiver with stop-bit recovery.

# Receive 8N1 on A0 at clock/40. Never forward a bad stop bit.
.trap resync
idle: fork 0 idle listen
listen: fork 0 start listen
start: delay 59
msb r0 0
delay 39
msb r0 0
delay 39
msb r0 0
delay 39
msb r0 0
delay 39
msb r0 0
delay 39
msb r0 0
delay 39
msb r0 0
delay 39
msb r0 0
reverse r0 r0
delay 38
expect 0 1
send r0 32
recv r1 256
jump idle
resync: read r7 cause
wait 0 1 4096
recover listen
