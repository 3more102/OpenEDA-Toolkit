create_clock -name A -period 1.0 [get_ports clk_a]
create_clock -name B -period 1.5 [get_ports clk_b]
set_clock_uncertainty 0.01 [get_clocks A]
set_clock_uncertainty 0.02 [get_clocks B]
set_output_delay 0.10 -clock A [get_ports y]
set_clock_groups -asynchronous -group [get_clocks A] -group [get_clocks B]
set_multicycle_path 2 -setup -from [get_clocks A] -to [get_clocks A]
set_timing_derate -early -cell_delay 0.90
set_timing_derate -late -cell_delay 1.10
set_timing_derate -early -net_delay 0.95
set_timing_derate -late -net_delay 1.05
