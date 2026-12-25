SIM = icarus
TOPLEVEL_LANG = verilog
TOPLEVEL = tb
COCOTB_TEST_MODULES = test
VERILOG_SOURCES = $(CELL_DIR)/sg13cmos5l_udp.v $(CURDIR)/models.v $(CURDIR)/timed.v $(CURDIR)/bench.v
COMPILE_ARGS += -gspecify
export PYTHONPATH := $(ROOT)/test:$(PYTHONPATH)
include $(shell cocotb-config --makefiles)/Makefile.sim
