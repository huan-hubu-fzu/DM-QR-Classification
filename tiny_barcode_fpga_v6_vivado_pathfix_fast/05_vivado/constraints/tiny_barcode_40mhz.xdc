# 40.000 MHz clock constraint: period = 25.000 ns.
create_clock -name clk -period 25.000 [get_ports clk]

# Generic IO standard for synthesis/implementation checks.
# Replace/add PACKAGE_PIN constraints here for your actual board before bitstream generation.
set_property IOSTANDARD LVCMOS33 [get_ports {clk rst_n start input_we busy done class_id}]
set_property IOSTANDARD LVCMOS33 [get_ports {input_addr[*] input_wdata[*]}]
set_property IOSTANDARD LVCMOS33 [get_ports {logit0_q20[*] logit1_q20[*]}]
