# Draft SDC for the planned single-clock eMIPS ASIC core (rtl/asic/).
#
# Assumptions (see rtl/asic/README.md):
#   - one core clock port `clk` (start at 25 MHz / 40 ns, then try 50 MHz / 20 ns);
#   - `reset_n`, `uart_rx`, `gpio_in[*]` are asynchronous board/IO inputs protected by
#     2-FF synchronizers in the top level (same scheme as the ECP5 board top);
#   - timer_controller has been converted to single clock + `tmr_tick` CE, so
#     no second generated clock is needed.
#
# LibreLane's base SDC still supplies driving cells, load, clock uncertainty
# and generic IO delays; this file adds the core clock and async exceptions.
# Include it via PNR_SDC_FILE / SIGNOFF_SDC_FILE (or ORFS constraint.sdc).

create_clock -name clk -period 20.000 [get_ports clk]
set_clock_uncertainty 0.25 [get_clocks clk]

# Asynchronous pad inputs: synchronizers handle metastability; exclude only
# the pad-to-first-synchronizer path from synchronous setup/hold checks.
set_false_path -from [get_ports {reset_n uart_rx gpio_in[*]}]

# Slow serial/GPIO outputs are driven from internal clocked logic; their
# external board timing is not synchronous to clk.  Remove these lines if a
# specific output-delay budget is defined.
set_false_path -to [get_ports {uart_tx gpio_out[*]}]

# Optional fallback if the timer is kept on a generated 10 MHz clock instead
# of the preferred single-clock CE:
# create_generated_clock -name tmrclk -source [get_ports clk] \
#     -divide_by 5 [get_pins u_tmr_div/q_reg/Q]
# set_clock_groups -asynchronous -group [get_clocks clk] -group [get_clocks tmrclk]
