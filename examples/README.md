# Programs to open in the studio

Download either JSON file and open it in the [studio](https://unlighter.github.io/Signum/studio.html). Each file includes a clock rate, the four station programs, input changes and the number of cycles to simulate.

| Project | First thing to check |
|---|---|
| [UART, SPI and I²C bridge](signum-bridge.json) | At 50 MHz, follow the SPI reply `C2` onto UIO5. Look for the rejected I²C address on the second transfer. |
| [Four UART senders](signum-uart65.json) | At 65 MHz, compare UIO0, UIO2, UIO4 and UIO6. All four start together and send two copies of `55` in hexadecimal. |

To compare the bridge with the [recorded waveforms](../docs/laptop.md#match-the-two-time-scales), find the falling edge on UIO5 at cycle 10,075. That is the start bit of the reply, 201.5 µs into the 50 MHz trace.

The [filter sources](filters) use a different format. [Compile a filter](../docs/architecture.md#compile-a-packet-pipeline) to produce a studio project with your own input bytes.
