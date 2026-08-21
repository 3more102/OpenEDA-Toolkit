create_clock -name core_clk -period 1.0 -waveform {0.0 0.4} [get_ports clk]
set_input_delay 0.10 -clock core_clk [get_ports d]
set_input_delay 0.10 -clock core_clk [get_ports rst_n]
