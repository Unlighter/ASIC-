read_liberty $::env(LIBERTY)
read_verilog asic.v
link_design tt_um_unlighter_rivet
read_spef asic.spef
create_clock -name clk -period $::env(PERIOD) [get_ports clk]
set_propagated_clock [get_clocks clk]
report_checks -path_delay max
report_checks -path_delay min
write_sdf -digits 5 delays.sdf
exit
