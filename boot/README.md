# Start Signum from flash

The [loader](../src/flash.v) reads two 32 KiB slots. Each holds the same kind of command stream you would send over SPI. The loader checks each frame as it arrives and waits for a valid checksum before starting any station.

To make a flash image, follow the [two-program example](../docs/architecture.md#start-without-a-host) from the repository root. It creates `build/boot.bin` with a UART-to-SPI program at offset `0x0000` and a backup filter at `0x8000`. If you omit `--backup`, [slots.py](slots.py) puts the primary image in both slots.

Use the **signum** target for this chip. The other target reads the [earlier two-lane programs](../firmware). After startup, read query `0x44`. The low three bits record what happened.

| Bit | Meaning when set |
|---|---|
| 0 | Flash boot was requested. |
| 1 | The loader tried the backup slot. |
| 2 | Both slots failed. The SPI host can reload the stations. |
