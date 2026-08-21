# Virtual clock for the combinational timing example
create_clock -name core_clk -period 1.0
set_input_delay 0.05 -clock core_clk [get_ports {a b}]
set_input_delay 0.02 -clock core_clk [get_ports c]
set_output_delay 0.10 -clock core_clk [get_ports y]
