# Compile a byte filter

These `.rpy` programs use a small [structured language](../tools/structured.py). The compiler reads the source and generates station instructions. There is no Python runtime on the chip.

The [Dallas ROM example](dallas_rom.rpy) reads eight bytes, updates a CRC one bit at a time and forwards the family byte only when the final residue is zero. Build the SPI command stream from the repository root.

```sh
mkdir -p build
PYTHONPATH=signum:tools python3 signum/v2/pipeline.py programs/dallas_rom.rpy -o build/dallas.spi
```

To try different input bytes in the browser, follow the [studio export example](../docs/architecture.md#compile-a-packet-pipeline).
