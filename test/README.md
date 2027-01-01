# Check Signum at its pins

Start with the [simulation instructions](../README.md#test-the-current-design). Run `make pins` for the portable memory model and `make ihp` for the IHP model. Each run exercises the same 33 cases.

[The test inventory](../docs/qualification.md#what-the-tests-exercise) groups the cases by the fault they would catch. The ten transmitter tests compare pin values and output enables, then decode the traffic independently. The Modbus tests check both a valid read and recovery after a corrupted request.

[Build #28 results](../evidence/signum65/gates.xml) record the separate gate-level run. To check the published graphics offline, `make figures` compares the illustrated wires with the exported VCDs and the UART grid with its measurement file.
