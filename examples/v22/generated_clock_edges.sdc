create_clock -name src -period 10 -waveform {1 4} [get_ports clk]
create_generated_clock -name divided_phase -source [get_clocks src] -edges {2 3 4} -edge_shift {0.5 1.0 1.5} [get_pins u_div/CLK]
