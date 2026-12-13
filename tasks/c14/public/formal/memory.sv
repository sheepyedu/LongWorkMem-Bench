/* SPDX-License-Identifier: Apache-2.0 */
module memory_formal;
    (* gclk *) reg clk;
    reg reset = 1'b0;
    reg last_valid = 1'b0;
    (* anyseq *) reg [31:0] haddr, wdata;
    (* anyseq *) reg [1:0] htrans;
    (* anyseq *) reg [2:0] hsize;
    (* anyseq *) reg [7:0] owner;
    (* anyseq *) reg write, exclusive, wait_cycle;
    wire ready, error, okay, request;
    wire [13:0] word_addr;
    wire [3:0] lanes;
    wire [31:0] write_data, read_data;
    wire [7:0] active_owner;
    reg last_write = 1'b0;
    reg last_exclusive = 1'b0;
    reg reserved = 1'b0;
    reg [13:0] reserve_addr;
    helios_memory #(.EXCLUSIVE(1)) device (
        .clk(clk), .rst_n(reset), .haddr(haddr), .hwdata(wdata),
        .htrans(htrans), .hsize(hsize), .hmaster(owner),
        .hwrite(write), .hexcl(exclusive), .hready(ready), .hready_resp(ready),
        .hresp(error), .hexokay(okay), .hrdata(read_data), .word_addr(word_addr),
        .req(request), .byte_write(lanes), .write_data(write_data),
        .read_data(32'h0), .wait_cycle(wait_cycle), .owner(active_owner)
    );
    always @(posedge clk) begin
        reset <= 1;
        last_valid <= reset;
        if (reset && ready) begin
            last_write <= write;
            last_exclusive <= exclusive;
        end
        if (reset && ready && request) begin
            if (!last_write && last_exclusive && active_owner == 0) begin
                reserved <= 1;
                reserve_addr <= word_addr;
            end else if (last_write && (word_addr == reserve_addr || (last_exclusive && active_owner == 0))) begin
                reserved <= 0;
            end
        end
        if (last_valid) begin
            `ifdef VERIFY_LANES
            if (wait_cycle || !request) assert(lanes == 0);
            if (request && !wait_cycle) assert(ready);
            `endif
            `ifdef VERIFY_EXCLUSIVE
            if (request && last_write && last_exclusive) begin
                assert(okay == (reserved && word_addr == reserve_addr && active_owner == 0));
                if (!okay) assert(lanes == 0);
            end
            `endif
            `ifdef VERIFY_MEMORY_HOLD
            if ($past(request && !ready)) begin
                assert(request && word_addr == $past(word_addr));
                assert(active_owner == $past(active_owner));
            end
            `endif
        end
        cover(reset && request && last_write && last_exclusive && okay && !wait_cycle);
        cover(reset && request && last_write && last_exclusive && !okay);
    end
endmodule
