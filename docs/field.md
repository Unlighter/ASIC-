# Field trials on the frozen chip

This is the test plan for the [released layout](physical.md).
The silicon inputs, including every RTL file and the extracted netlist,
are already fixed in the [release](https://github.com/Unlighter/ASIC-/tree/1ccb4913f9b8f42989654350a1e704074f46bb04).
The controller, new programs, compilers and tests may change. The challenge
is to try **every** item in the list. Record misses and constraints as
well as successes. This is a deliberate engineering selection.

| Experiment | Pass condition |
|---|---|
| Manchester, differential Manchester, biphase mark, biphase space | Encode both half cells at actual pins, decode to the starting data, detect a forbidden pair where the code has one |
| Coded mark inversion, NRZI, five-ones stuffing | Check the serial output against an independent oracle and recover the data after decoding |
| Bit corruption and strobe jitter | Reproduce from a seed and demonstrate local recovery after a detected error with no reload |
| CRC-5/USB, CRC-7/MMC, CRC-8/MAXIM-DOW, CRC-15/CAN, CRC-16/ARC, CRC-24/OPENPGP and CRC-32/ISO-HDLC | Check standard vectors, a damaged record and a valid retry on the same running image |
| Physical evidence | Run representative programs on the released gate netlist and identify exactly which cases ran |

These are clocked digital coding and checking tasks. They exclude clock
recovery, analog behavior, bus arbitration and complete packet stacks.
A code that admits every received string cannot detect arbitrary changes.
