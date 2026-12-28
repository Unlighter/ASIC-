## How it works

Rivet Weave runs four independent programs. Each station has 256 words of synchronous SRAM, eight byte registers, a serial shifter, a programmable CRC and an exception vector. Each owns one pair of bidirectional pins and one marker output. A one-byte queue links each station to the next. All four programs can start on the same clock. A host can replace one stopped station while its neighbors run.

The host sends 32-bit SPI frames, MSB first, using mode 0. The first byte is a command, the middle two are its argument and the last is CRC-8 with polynomial 07 hex and initial value zero. The first 16 response bits report the preceding command. Deassert CS between frames. A bad frame cannot change a program.

## How to test

Apply a stable system clock, hold CS high and reset for at least twelve cycles. Release reset and give the input synchronizers twelve clocks. Start with a host clock at one tenth of the system frequency or slower. Give CS a high interval of at least six system clocks.

Use the assembler and driver described in docs/weave.md. The four-program bridge receives UART on UIO0 at the system clock divided by 40. Send 01 hex with eight data bits, no parity and one stop bit. Engine B applies XOR with 5A hex. Watch UO3 rise, then sample UIO4 on eight rising edges of UIO5. Expect 5B hex, MSB first. Engine D returns a running checksum to engine A. Host commands 06 and 43 hex in succession, with arguments one and zero, read it in the low response byte of the second frame.

## External hardware

Use a logic analyzer and a 3.3 V SPI host with a common ground. Use a logic-level UART source for the bridge. The register-reader example requires SDA and SCL pull-ups. Add level translation for incompatible voltages. Outputs are software-controlled, so disconnect external drivers before changing direction. Program RAM is volatile. There is no on-chip flash loader.
