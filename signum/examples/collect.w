# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - I2C register readback collector.

# Wait for the first committed register byte. A missing continuation
# terminates the receiver with a deadline fault and leaves r6 clear.
listen: fork 5 listen take
take: recv r0 32
recv r1 32
recv r2 32
recv r3 32
li r6 4
halt
