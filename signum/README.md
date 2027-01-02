# From station code to an SPI upload

The [assembler](asm.py) turns each instruction into a 32-bit word. The [driver](driver.py) packs the words into SPI commands and adds a group launch. The [instruction guide](../docs/isa.md) covers the registers, pins and timeout handlers.

There are two useful starting points.

* For a short program you can edit by hand, follow [UART input](examples/uart.w) → [XOR filter](examples/filter.w) → [SPI output](examples/spi.w) → [running checksum](examples/receipt.w). The [flash example](../docs/architecture.md#start-without-a-host) assembles these four files together.
* For the bridge shown in the README, [serial_bridge.py](v2/serial_bridge.py) generates the sampling and transmit schedules. [Build the bridge](../docs/architecture.md#connect-uart-spi-and-ic-in-one-image) to change the SPI mode, serial rate or I²C address.

In the hand-written example, station B applies `xori r0 0x5a`. For an input byte of `0x35`, look for `0x6F` on the SPI output. Change the constant in [filter.w](examples/filter.w) to try a different transformation.

The [hardware source](../src) implements the stations. The files here assemble, load and test their programs.
