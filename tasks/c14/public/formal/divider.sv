/* SPDX-License-Identifier: Apache-2.0 */
module divider_formal;
    (* gclk *) reg clk;
    reg rst_n = 1'b0;
    reg [4:0] cycle = 0;
    wire launch = cycle == 1 || cycle == 5;
    wire kill = cycle == 5;
    wire ready, valid;
    wire [31:0] high, low;
    // Four operations per clock make both generations observable at depth 25.
    hazard3_muldiv_seq #(.MULDIV_UNROLL(4)) divider (
        .clk(clk), .rst_n(rst_n), .op(3'b101), .op_vld(launch),
        .op_rdy(ready), .op_kill(kill), .op_a(cycle >= 5 ? 32'd181 : 32'd515),
        .op_b(cycle >= 5 ? 32'd9 : 32'd11), .result_h(high),
        .result_l(low), .result_vld(valid)
    );
    always @(posedge clk) begin
        rst_n <= 1'b1;
        if (rst_n) cycle <= cycle + 1'b1;
        if (cycle > 5 && cycle < 13) assert(!valid);
        if (cycle >= 17) assert(valid && low == 32'd20 && high == 32'd1);
        cover(cycle == 17 && valid);
    end
endmodule
