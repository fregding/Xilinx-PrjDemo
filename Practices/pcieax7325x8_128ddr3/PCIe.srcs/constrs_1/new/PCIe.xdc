#############SPI Configurate Setting##################
set_property BITSTREAM.CONFIG.SPI_BUSWIDTH 4 [current_design]
set_property CONFIG_MODE SPIx4 [current_design]
set_property BITSTREAM.CONFIG.CONFIGRATE 50 [current_design]

set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design]
set_property BITSTREAM.CONFIG.UNUSEDPIN Pullup [current_design]
set_property CFGBVS VCCO [current_design]
set_property CONFIG_VOLTAGE 3.3 [current_design]


set_property PACKAGE_PIN B18 [get_ports sys_rst_n]
set_property IOSTANDARD LVCMOS33 [get_ports sys_rst_n]
set_property PULLUP true [get_ports sys_rst_n]
###############################################################################
set_false_path -from [get_ports sys_rst_n]
################################################################################
set_property PACKAGE_PIN A22 [get_ports user_lnk_up]
set_property IOSTANDARD LVCMOS33 [get_ports user_lnk_up]
set_property PACKAGE_PIN C19 [get_ports msi_enable]
set_property IOSTANDARD LVCMOS33 [get_ports msi_enable]
set_property PACKAGE_PIN AE26 [get_ports fan]
set_property IOSTANDARD LVCMOS33 [get_ports fan]

set_property PACKAGE_PIN B19 [get_ports led_ddr3]
set_property IOSTANDARD LVCMOS33 [get_ports led_ddr3]

create_clock -period 10.000 -name sys_clk [get_ports sys_clk_clk_p]
set_property IOSTANDARD DIFF_SSTL15 [get_ports sys_ddr_clk_p]

set_property IOSTANDARD DIFF_SSTL15 [get_ports sys_ddr_clk_n]
#set_property IOSTANDARD DIFF_SSTL15 [get_ports sys_clk_clk_n]
set_property PACKAGE_PIN AE10 [get_ports sys_ddr_clk_p]
set_property PACKAGE_PIN AF10 [get_ports sys_ddr_clk_n]
set_property PACKAGE_PIN U8 [get_ports sys_clk_clk_p]
#
set_property PACKAGE_PIN AG27 [get_ports sys_rst]
set_property IOSTANDARD LVCMOS33 [get_ports sys_rst]


