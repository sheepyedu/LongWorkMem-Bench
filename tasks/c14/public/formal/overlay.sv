/* SPDX-License-Identifier: Apache-2.0 */
module overlay_formal;
    (* gclk *) reg clk;
    (* anyseq *) reg enabled, cold, authenticated, fetch;
    (* anyseq *) reg [9:0] addr;
    (* anyseq *) reg [7:0] owner;
    (* anyseq *) reg [31:0] rom, patch;
    wire [31:0] data;
    wire selected;
    helios_overlay unit(
        .enabled(enabled), .cold(cold), .authenticated(authenticated), .fetch(fetch),
        .word_addr(addr), .owner(owner), .original(rom), .veneer(patch),
        .data(data), .select(selected)
    );
    always @(posedge clk) begin
        if (enabled && cold && authenticated && fetch && owner == 0 &&
            (addr == 10'h030 || addr == 10'h031)) begin
            assert(selected);
            assert(data == patch);
        end else begin
            assert(!selected);
            assert(data == rom);
        end
        cover(selected && rom != patch);
        cover(!selected && rom != patch);
    end
endmodule
