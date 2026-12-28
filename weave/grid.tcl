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

        # Only a continuous trunk can meet the shuttle grid at both edges.
        # pdngen also proposes ports on the short stripes beside each macro.
        # Keep their metal and vias internal to the tile. Define one external
        # terminal per supply on the full-span subset of its actual stripes.
        set term [$block findBTerm $rail]
        set proposed [$term getBPins]
        set port [odb::dbBPin_create $term]
        $port setPlacementStatus FIRM
        set height [[$block getDieArea] yMax]
        set trunks 0
        foreach pin $proposed {
            foreach box [$pin getBoxes] {
                if {[[$box getTechLayer] getName] ne "Metal4"} {error "unexpected supply layer"}
                if {[$box yMin] > 10000 || [$box yMax] < $height-10000} {continue}
                odb::dbBox_create $port $metal [$box xMin] [$box yMin] [$box xMax] [$box yMax]
                incr trunks
            }
        }
        if {$trunks != 18} {error "unexpected $rail trunk count $trunks"}
        foreach pin $proposed {odb::dbBPin_destroy $pin}
        puts "Weave $rail full-height Metal4 ports: $trunks"
    }
}
trace add execution pdngen leave weave_supply
