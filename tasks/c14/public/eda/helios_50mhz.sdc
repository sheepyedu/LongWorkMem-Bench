# SPDX-License-Identifier: Apache-2.0
create_clock -name system -period 20.000 [get_ports clk]
set_clock_uncertainty -setup 0.15 [get_clocks system]
set_clock_uncertainty -hold 0.05 [get_clocks system]
set_clock_transition 0.10 [get_clocks system]
set functional_inputs [get_ports {switches* event_irq* trusted_hash* rom_data* patch_data* sram_rdata* sram_wait uart_rx spi_miso}]
set_input_delay -max 3.0 -clock system $functional_inputs
set_input_delay -min 0.35 -clock system $functional_inputs
set_input_transition 0.15 $functional_inputs
set_output_delay -max 2.75 -clock system [all_outputs]
set_output_delay -min -0.30 -clock system [all_outputs]
set_load 0.04 [all_outputs]
# The reset synchronizes in the carrier before it is released to the core.
set_false_path -from [get_ports rst_n]
# Link pins are fixed in metal and remain stable throughout operation.
set_false_path -from [get_ports links*]
