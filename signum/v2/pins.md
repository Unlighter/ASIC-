### Optional autonomous startup and symbol input

For automatic startup, hold UI0 high across reset and wait for flash power-up before releasing reset. Use a 3.3 V mode 0 flash supporting command 03 hex with 24-bit addresses. Connect UO7 to flash CS with a pull-up, UO1 to clock, UO2 to flash data input and UI3 to flash data output. Two slots start at 0 and 32768. Keep this strap high on every reset while flash is attached. Host-only mode reuses UO7 for error reporting and requires the flash to be disconnected. After boot, read command 44 hex to inspect the attempt and fallback flags.

The optional programmable receiver takes two synchronized bits on UIO6 and UIO7 each system clock while UI7 is high. UO4 carries its output bit. Enable only with station D idle and its pins released. Supply a common 50 MHz clock for 100 Mbit/s reception. Connect logic-level test equipment or an appropriate external front end. A cable cannot connect directly.
