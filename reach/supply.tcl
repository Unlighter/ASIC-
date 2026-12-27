# SRAM power columns are already on Metal4. No horizontal upper metal
# exists in this tile, so use a single grid without a macro-to-M5 via.
source $::env(SCRIPTS_DIR)/openroad/common/set_global_connections.tcl
set_global_connections
set_voltage_domain -name CORE -power $::env(VDD_NET) -ground $::env(GND_NET)
define_pdn_grid -name tile -voltage_domain CORE -starts_with POWER -pins Metal4
add_pdn_stripe -grid tile -layer Metal4 -starts_with POWER \
    -pitch $::env(PDN_VPITCH) -spacing $::env(PDN_VSPACING) \
    -width $::env(PDN_VWIDTH) -offset $::env(PDN_VOFFSET) -extend_to_core_ring
add_pdn_stripe -grid tile -layer Metal1 -followpins -width $::env(PDN_RAIL_WIDTH)
add_pdn_connect -grid tile -layers {Metal1 Metal4}
