## How it works

Rivet Weave 2 runs four independent programs. Each station has 256 words of synchronous SRAM, eight byte registers, a serial shifter, a programmable CRC and an exception vector. Each owns one pair of bidirectional pins and one marker output. A one-byte queue links each station to the next. All four programs can start on the same clock. A host can replace one stopped station while its neighbors run.

The host sends 32-bit SPI frames, MSB first, using mode 0. The first byte is a command, the middle two are its argument and the last is CRC-8 with polynomial 07 hex and initial value zero. The first 16 response bits report the preceding command. Deassert CS between frames. A bad frame cannot change a program.

## How to test

For the host test, disconnect flash. Apply a 50 MHz clock, hold UI0 low and CS high and reset for at least twelve cycles. Release reset and give the input synchronizers twelve clocks. Start with a host clock at one tenth of the system frequency or slower. Give CS a high interval of at least six system clocks.

Use the four assembly files uart.w, filter.w, spi.w and receipt.w in weave/examples with the assembler and driver described in docs/weave.md. This example receives UART on UIO0 at the system clock divided by 40 (1.25 Mbaud at 50 MHz). Send 01 hex with eight data bits, no parity and one stop bit. Engine B applies XOR with 5A hex. Watch UO3 rise, then sample UIO4 on eight rising edges of UIO5. Expect 5B hex, MSB first. Engine D returns a running checksum to engine A. Host commands 06 and 43 hex in succession, with arguments one and zero, read it in the low response byte of the second frame.

## External hardware

Use a logic analyzer and a 3.3 V SPI host with a common ground. Use a logic-level UART source for the bridge. The register-reader example requires SDA and SCL pull-ups. Add level translation for incompatible voltages. Outputs are software-controlled, so disconnect external drivers before changing direction. Program RAM is volatile. Hold UI0 low for host startup.

### Optional autonomous startup and symbol input

For automatic startup, hold UI0 high across reset and wait for flash power-up before releasing reset. Use a 3.3 V mode 0 flash supporting command 03 hex with 24-bit addresses. Connect UO7 to flash CS with a pull-up, UO1 to clock, UO2 to flash data input and UI3 to flash data output. Two slots start at 0 and 32768. Keep this strap high on every reset while flash is attached. Host-only mode reuses UO7 for error reporting and requires the flash to be disconnected. After boot, read command 44 hex to inspect the attempt and fallback flags.

The optional programmable receiver takes two synchronized bits on UIO6 and UIO7 each system clock while UI7 is high. UO4 carries its output bit. Enable only with station D idle and its pins released. Supply a common 50 MHz clock for 100 Mbit/s reception. Connect logic-level test equipment or an appropriate external front end. A cable cannot connect directly.
