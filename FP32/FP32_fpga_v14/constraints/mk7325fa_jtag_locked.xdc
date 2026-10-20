###############################################################################
# FP32 V14 JTAG-ONLY runtime - MK7325FA / XC7K325T-2FFG900I
# Vivado part: xc7k325tffg900-2
# No UART/USB-232 pins are used. JTAG uses the FPGA's dedicated JTAG pins.
###############################################################################
set_property PACKAGE_PIN AD12 [get_ports sysclk_p]
set_property PACKAGE_PIN AD11 [get_ports sysclk_n]
set_property IOSTANDARD LVDS [get_ports {sysclk_p sysclk_n}]
create_clock -name sysclk_200m -period 5.000 [get_ports sysclk_p]

set_property PACKAGE_PIN G28 [get_ports key1_n]
set_property IOSTANDARD LVCMOS33 [get_ports key1_n]

set_property PACKAGE_PIN H19 [get_ports led1]
set_property PACKAGE_PIN J19 [get_ports led2]
set_property PACKAGE_PIN K20 [get_ports led3]
set_property PACKAGE_PIN K19 [get_ports led4]
set_property IOSTANDARD LVCMOS33 [get_ports {led1 led2 led3 led4}]
set_property DRIVE 8 [get_ports {led1 led2 led3 led4}]
set_property SLEW SLOW [get_ports {led1 led2 led3 led4}]

set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design]
