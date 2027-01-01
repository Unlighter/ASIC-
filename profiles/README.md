# Describe a record in bytes

Each entry in [records.json](records.json) tells the [record compiler](../tools/record.py) how to recognize a message, check it and choose a byte to forward. For example, `sht3x` takes two data bytes, starts its CRC at `0xFF`, uses polynomial `0x31` and selects the first byte (field zero).

These rules operate on bytes. The [station pipeline](../docs/architecture.md#compile-a-packet-pipeline) handles the UART timing separately. A passing record test covers the message format defined here.

Run `PYTHONPATH=tools python3 test/records.py` from the repository root to check the rules. Use `make routes` to exercise the compiled filters on the simulated chip.
