# Independent UART line oracle. Emit one 8N1 string for every input byte.
.sub 'main' :main
    .local int payload, shiftreg, left, digit
    payload = 0
  frame:
    print "0"
    shiftreg = payload
    left = 8
  symbol:
    digit = mod shiftreg, 2
    print digit
    shiftreg = shr shiftreg, 1
    dec left
    if left goto symbol
    print "1\n"
    inc payload
    if payload < 256 goto frame
.end
