/* SPDX-License-Identifier: Apache-2.0 */
module channel_formal;
    (* gclk *) reg clk;
    reg rst_n = 1'b0;
    reg started = 1'b0;
    wire start = rst_n && !started;
    (* anyseq *) reg hready, hresp;
    (* anyseq *) reg [31:0] hrdata;
    (* anyconst *) reg [31:0] descriptor;
    wire [31:0] addr, wdata, committed;
    wire [1:0] htrans;
    wire hwrite, active, done, fault;
    reg last_valid = 1'b0;
    reg accepted_write = 1'b0;
    wire commit = accepted_write && hready && !hresp;
    helios_dma device (
        .clk(clk), .rst_n(rst_n), .start(start), .cancel(1'b0), .guard(1'b1),
        .descriptor_pointer(descriptor), .permitted_low(32'h20000100),
        .permitted_high(32'h20000200), .active(active), .done(done), .fault(fault),
        .committed(committed), .haddr(addr), .hwdata(wdata), .htrans(htrans),
        .hwrite(hwrite), .hrdata(hrdata), .hready(hready), .hresp(hresp)
    );
    always @(posedge clk) begin
        rst_n <= 1;
        last_valid <= rst_n;
        if (start) started <= 1;
        if (hready) accepted_write <= htrans[1] && hwrite;
        if (rst_n) begin
            assume(descriptor[31:8] == 24'h200001 && descriptor[1:0] == 0);
            if (!hready) assume(!hresp);
        end
        if (last_valid) begin
            `ifdef VERIFY_FENCE
            if (htrans[1]) assert(addr >= 32'h20000100 && addr <= 32'h200001fc &&
                                   addr[1:0] == 0);
            `endif
            `ifdef VERIFY_COMMIT
            if (!$past(start))
                assert(committed == $past(committed) + ($past(commit) ? 1 : 0));
            `endif
            `ifdef VERIFY_IRQ
            if (done && !fault) assert($past(commit) && !active);
            `endif
            `ifdef VERIFY_STABILITY
            if ($past(htrans[1] && !hready)) begin
                assert(htrans == $past(htrans));
                assert(addr == $past(addr) && hwrite == $past(hwrite));
            end
            `endif
        end
        cover(rst_n && active && htrans[1]);
        cover(rst_n && done && !fault && committed == 1);
    end
endmodule
