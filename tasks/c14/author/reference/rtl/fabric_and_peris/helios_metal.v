/* SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
// Strap connections model the allowed BEOL choices on the frozen policy tile.
// The tile places both constants and all sinks at B0.
module helios_metal(
    output wire orion_pwm_direct,
    output wire orion_timer_direct,
    output wire kestrel_pipeline,
    output wire boot_overlay,
    output wire dma_restrict,
    output wire vanguard_always_on,
    output wire kestrel_clock_gate
);
    assign orion_pwm_direct    = 1'b1;
    assign orion_timer_direct  = 1'b1;
    assign kestrel_pipeline    = 1'b1;
    assign boot_overlay        = 1'b1;
    assign dma_restrict        = 1'b1;
    assign vanguard_always_on  = 1'b1;
    assign kestrel_clock_gate  = 1'b1;
endmodule
`default_nettype wire
