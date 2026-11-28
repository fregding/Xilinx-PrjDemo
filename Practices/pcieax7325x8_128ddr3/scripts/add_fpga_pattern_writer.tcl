set project_file [file normalize [lindex $argv 0]]
set project_dir [file dirname $project_file]
set rtl_file [file join $project_dir PCIe.srcs sources_1 new axi_ddr_pattern_writer.v]

open_project $project_file
set locked_ips {}
foreach ip [get_ips] {
    if {[get_property IS_LOCKED $ip]} {
        lappend locked_ips $ip
    }
}
if {[llength $locked_ips] > 0} {
    upgrade_ip $locked_ips
}
add_files -norecurse $rtl_file
set_property file_type Verilog [get_files $rtl_file]
update_compile_order -fileset sources_1

set bd_file [get_files -quiet PCIe.bd]
if {[llength $bd_file] != 1} {
    error "Expected exactly one PCIe.bd, found [llength $bd_file]"
}
open_bd_design $bd_file

if {[llength [get_bd_cells -quiet pattern_writer_0]] == 0} {
    set_property CONFIG.NUM_SI {2} [get_bd_cells axi_interconnect_0]
    create_bd_cell -type module -reference axi_ddr_pattern_writer pattern_writer_0
    connect_bd_intf_net [get_bd_intf_pins pattern_writer_0/M_AXI] \
        [get_bd_intf_pins axi_interconnect_0/S01_AXI]

    connect_bd_net [get_bd_pins mig_7series_0/ui_clk] \
        [get_bd_pins pattern_writer_0/aclk] \
        [get_bd_pins axi_interconnect_0/S01_ACLK]
    connect_bd_net [get_bd_pins rst_mig_7series_0_100M/peripheral_aresetn] \
        [get_bd_pins pattern_writer_0/aresetn] \
        [get_bd_pins axi_interconnect_0/S01_ARESETN]
    create_bd_cell -type ip -vlnv xilinx.com:ip:vio:3.0 vio_pattern_writer
    set_property -dict [list \
        CONFIG.C_NUM_PROBE_IN {3} \
        CONFIG.C_NUM_PROBE_OUT {1} \
        CONFIG.C_PROBE_IN0_WIDTH {3} \
        CONFIG.C_PROBE_IN1_WIDTH {1} \
        CONFIG.C_PROBE_IN2_WIDTH {1} \
        CONFIG.C_PROBE_OUT0_WIDTH {1} \
        CONFIG.C_PROBE_OUT0_INIT_VAL {0}] [get_bd_cells vio_pattern_writer]
    connect_bd_net [get_bd_pins mig_7series_0/ui_clk] \
        [get_bd_pins vio_pattern_writer/clk]
    connect_bd_net [get_bd_pins vio_pattern_writer/probe_out0] \
        [get_bd_pins pattern_writer_0/start]
    connect_bd_net [get_bd_pins pattern_writer_0/dbg_state] \
        [get_bd_pins vio_pattern_writer/probe_in0]
    connect_bd_net [get_bd_pins pattern_writer_0/dbg_done] \
        [get_bd_pins vio_pattern_writer/probe_in1]
    connect_bd_net [get_bd_pins pattern_writer_0/dbg_error] \
        [get_bd_pins vio_pattern_writer/probe_in2]

    set writer_space [get_bd_addr_spaces pattern_writer_0/M_AXI]
    set mig_segment [get_bd_addr_segs mig_7series_0/memmap/memaddr]
    assign_bd_address -target_address_space $writer_space \
        -offset 0x80000000 -range 0x80000000 $mig_segment

    create_bd_cell -type ip -vlnv xilinx.com:ip:ila:6.2 ila_pattern_writer
    set_property -dict [list \
        CONFIG.C_NUM_OF_PROBES {8} \
        CONFIG.C_DATA_DEPTH {1024} \
        CONFIG.C_PROBE0_WIDTH {3} \
        CONFIG.C_PROBE1_WIDTH {1} \
        CONFIG.C_PROBE2_WIDTH {1} \
        CONFIG.C_PROBE3_WIDTH {1} \
        CONFIG.C_PROBE4_WIDTH {1} \
        CONFIG.C_PROBE5_WIDTH {1} \
        CONFIG.C_PROBE6_WIDTH {1} \
        CONFIG.C_PROBE7_WIDTH {1}] [get_bd_cells ila_pattern_writer]
    connect_bd_net [get_bd_pins mig_7series_0/ui_clk] \
        [get_bd_pins ila_pattern_writer/clk]
    connect_bd_net [get_bd_pins pattern_writer_0/dbg_state] \
        [get_bd_pins ila_pattern_writer/probe0]
    connect_bd_net [get_bd_pins pattern_writer_0/dbg_awvalid] \
        [get_bd_pins ila_pattern_writer/probe1]
    connect_bd_net [get_bd_pins pattern_writer_0/dbg_awready] \
        [get_bd_pins ila_pattern_writer/probe2]
    connect_bd_net [get_bd_pins pattern_writer_0/dbg_wvalid] \
        [get_bd_pins ila_pattern_writer/probe3]
    connect_bd_net [get_bd_pins pattern_writer_0/dbg_wready] \
        [get_bd_pins ila_pattern_writer/probe4]
    connect_bd_net [get_bd_pins pattern_writer_0/dbg_bvalid] \
        [get_bd_pins ila_pattern_writer/probe5]
    connect_bd_net [get_bd_pins pattern_writer_0/dbg_done] \
        [get_bd_pins ila_pattern_writer/probe6]
    connect_bd_net [get_bd_pins pattern_writer_0/dbg_error] \
        [get_bd_pins ila_pattern_writer/probe7]

    set fan_const [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant:1.1 fan_const]
    set_property -dict [list CONFIG.CONST_WIDTH {1} CONFIG.CONST_VAL {0}] $fan_const
    create_bd_port -dir O fan
    connect_bd_net [get_bd_pins fan_const/dout] [get_bd_ports fan]
}

validate_bd_design
save_bd_design
generate_target all $bd_file
make_wrapper -files $bd_file -top -force
update_compile_order -fileset sources_1
set_property AUTO_INCREMENTAL_CHECKPOINT 0 [get_runs synth_2]
close_project
exit
