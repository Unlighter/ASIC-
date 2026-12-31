# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - XOR transform between the UART and SPI stations.

# Replace this station alone to change the wire transformation.
.trap retry
again: recv r0 4096
xori r0 0x5a
send r0 32
jump again
retry: recover again
