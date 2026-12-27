# All generated coordinates are in nm, matching this technology's DEF units.
source $::env(SCRIPTS_DIR)/openroad/common/set_global_connections.tcl
set_global_connections
set_voltage_domain -name CORE -power $::env(VDD_NET) -ground $::env(GND_NET)
define_pdn_grid -name tile -voltage_domain CORE -starts_with POWER -pins Metal4
set block [ord::get_db_block]
if {[$block getDbUnitsPerMicron] != 1000} {error "unexpected database units"}
set origin [[$block getCoreArea] xMin]
foreach {net x} {
# COLUMNS
} {
    add_pdn_stripe -grid tile -layer Metal4 -nets [list $net] -width 2.10 \
        -offset [expr {($x-$origin)/1000.0}] -pitch 44.96 -number_of_straps 1
}
add_pdn_stripe -grid tile -layer Metal1 -followpins -width $::env(PDN_RAIL_WIDTH)
add_pdn_connect -grid tile -layers {Metal1 Metal4}

# The default grid clips at the halo. Restore only the parts above the
# matching macro pins before the flow writes the DEF and checks both nets.
proc weave_supply {command code result operation} {
    if {$code != 0} {return}
    set block [ord::get_db_block]
    set metal [[[ord::get_db] getTech] findLayer Metal4]
    foreach net {VPWR VGND} {
        set wire($net) [odb::dbSWire_create [$block findNet $net] ROUTED]
    }
    foreach {rail x lo hi} {
# BRIDGES
    } {
        set rect [odb::Rect]
        $rect init [expr {$x-1050}] $lo [expr {$x+1050}] $hi
        odb::createSBoxes $wire($rail) $metal [list $rect] STRIPE
    }
    foreach rail {VPWR VGND} {
        puts "Weave $rail SRAM bridges: [llength [$wire($rail) getWires]]"
    }
}
trace add execution pdngen leave weave_supply
