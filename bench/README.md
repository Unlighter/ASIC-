# Reproduce a measurement

For the current chip, run `python3 bench/plain65.py --strict` with the [layout dependencies](../docs/signum65.md#verify-the-files). This checks build #28 against the archived reports and compares the wiring before and after the last timing repairs.

Use `python3 bench/test_plain65.py` to check the verifier itself. This test feeds it altered records so you can check that a broken input is rejected. The [gate results](../evidence/signum65/gates.xml) and [timing reports](../docs/signum65.md) stay unchanged.

For the original 50 MHz experiments, follow the [replay guide](../docs/experiments.md#reproduce). To trace a result back to its inputs, start with the question you want to answer.

| Question | Measurement |
|---|---|
| How were the four protocols selected? | [Draw](draw.py) and [published rules](../docs/trial.md) |
| Do the transmitted bytes agree with the programs? | [Transmitter runs](trial.py) and [independent observer](observe.py) |
| How far can the sender drift? | [UART sweep](margin.py) and [405 decisions](../evidence/margin.json) |
| Does a valid retry work after a damaged request? | [Modbus client](modbus.py) and [recorded exchanges](../evidence/modbus.json) |
