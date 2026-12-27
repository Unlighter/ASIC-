# Keep an independent running checksum of completed transfers.
.trap retry
again: recv r0 4096
add r2 r0
send r2 32
jump again
retry: recover again
