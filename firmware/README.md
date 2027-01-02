# Earlier two-lane programs

The [UART receiver](uart40_rx.rv) and [SPI writer](spi0_write.rv) use the [lane assembler](../tools/lane.py) from the two-lane prototype. The flash utility keeps these programs so the [two-lane release](https://github.com/Unlighter/Signum/tree/history/relay) can still be reproduced.

For the current chip, use the [station assembly examples](../signum/examples) or open a [four-station project](../examples) in the studio. The station assembler expects `.w` source files. For a flash image, select `signum` in the [flash utility](../boot/README.md). The `relay` target accepts the older format.
