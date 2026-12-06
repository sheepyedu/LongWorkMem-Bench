/* SPDX-License-Identifier: Apache-2.0 */
module arbiter_formal;
    (* gclk *) reg clk;
    reg rst_n = 1'b0;
    wire [127:0] responses;
    wire [3:0] accepted, errors, okay;
    wire ready, write, lock, ex;
    wire [31:0] addr, wdata;
    wire [1:0] trans;
    wire [2:0] size, burst;
    wire [3:0] prot;
    wire [7:0] owner;
    reg [5:0] epoch = 0;
    reg [3:0] seen = 0;
    ahbl_arbiter #(.N_PORTS(4), .FAIR_ARBITRATION(1)) unit (
        .clk(clk), .rst_n(rst_n), .src_hready(accepted), .src_hready_resp(accepted),
        .src_hresp(errors), .src_hexokay(okay), .src_haddr(128'hc0000000_80000000_40000000_00000000),
        .src_hwrite(4'b0), .src_htrans(8'b10101010), .src_hsize(12'b010010010010),
        .src_hburst(12'b0), .src_hprot(16'b0), .src_hmaster(32'h03020100),
        .src_hmastlock(4'b0), .src_hexcl(4'b0), .src_hwdata(128'b0), .src_hrdata(responses),
        .dst_hready(ready), .dst_hready_resp(1'b1), .dst_hresp(1'b0), .dst_hexokay(1'b0),
        .dst_haddr(addr), .dst_hwrite(write), .dst_htrans(trans), .dst_hsize(size), .dst_hburst(burst),
        .dst_hprot(prot), .dst_hmaster(owner), .dst_hmastlock(lock), .dst_hexcl(ex),
        .dst_hwdata(wdata), .dst_hrdata(32'b0)
    );
    always @(posedge clk) begin
        rst_n <= 1;
        if (rst_n) begin
            epoch <= epoch + 1'b1;
            if (trans[1] && ready) seen[owner[1:0]] <= 1;
            if (epoch == 8) assert(seen == 4'b1111);
            assert(errors == 0 && okay == 0);
        end
        cover(seen == 4'b1111);
    end
endmodule
