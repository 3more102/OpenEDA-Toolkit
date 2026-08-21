create_clock -name core_clk -period 1.0 [get_ports clk]
set_output_delay 0.10 -clock core_clk [get_ports y]
set_clock_uncertainty 0.01 [get_clocks core_clk]
