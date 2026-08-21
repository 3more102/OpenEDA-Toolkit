create_clock -name root_clk -period 1.0 [get_ports clk]
create_generated_clock -name div2_clk -source [get_clocks root_clk] -divide_by 2 [get_ports gclk]
set_false_path -setup -from [get_clocks root_clk] -to [get_clocks div2_clk]
set_multicycle_path 3 -setup -from [get_clocks div2_clk] -to [get_clocks div2_clk]
