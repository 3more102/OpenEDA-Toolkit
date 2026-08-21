create_clock -name core_clk -period 1.0 [get_ports clk]
set_timing_derate -early -cell_delay 0.90
set_timing_derate -late -cell_delay 1.10
