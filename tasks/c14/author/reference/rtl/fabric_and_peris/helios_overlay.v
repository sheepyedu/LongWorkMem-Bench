/* SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module helios_overlay (
    input wire enabled, cold, authenticated, fetch,
    input wire [9:0] word_addr,
    input wire [7:0] owner,
    input wire [31:0] original, veneer,
    output wire [31:0] data,
    output wire select
);
    assign select = enabled && cold && authenticated && fetch && owner == 0 &&
                    word_addr[9:1] == 9'h018;
    assign data = select ? veneer : original;
endmodule
`default_nettype wire
