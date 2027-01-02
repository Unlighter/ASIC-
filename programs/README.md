# Compile a byte filter

These `.rpy` programs use a small [structured language](../tools/structured.py). The compiler reads the source and generates station instructions. There is no Python runtime on the chip.

The [Dallas ROM example](dallas_rom.rpy) reads eight bytes, updates a CRC one bit at a time and forwards the family byte only when the final residue is zero. Build the SPI command stream from the repository root.

```sh
mkdir -p build
PYTHONPATH=signum:tools python3 signum/v2/pipeline.py programs/dallas_rom.rpy -o build/dallas.spi
```

To see the checksum decision, build a [studio](https://unlighter.github.io/Signum/studio.html) project with a valid eight-byte record.

```sh
PYTHONPATH=signum:tools python3 signum/v2/pipeline.py programs/dallas_rom.rpy --data 280102030405069e --json -o build/dallas.json
```

Open `build/dallas.json` and look for `0x28` on UIO4. Change the last byte from `9e` to `9f` and rebuild. The checksum now fails and the transmitter stays idle. See the [compiler guide](../docs/architecture.md#compile-a-packet-pipeline) for more examples.
