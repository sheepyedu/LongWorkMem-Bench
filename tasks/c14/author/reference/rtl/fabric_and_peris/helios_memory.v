/* SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module helios_memory #(
    parameter integer ADDR_WIDTH = 14,
    parameter integer READ_ONLY = 0,
    parameter integer EXCLUSIVE = 0
) (
    input wire clk, rst_n,
    input wire [31:0] haddr, hwdata,
    input wire [1:0] htrans,
    input wire [2:0] hsize,
    input wire [7:0] hmaster,
    input wire hwrite, hexcl, hready,
    output wire hready_resp, hresp, hexokay,
    output wire [31:0] hrdata,
    output wire [ADDR_WIDTH-1:0] word_addr,
    output wire req,
    output wire [3:0] byte_write,
    output wire [31:0] write_data,
    input wire [31:0] read_data,
    input wire wait_cycle,
    output reg [7:0] owner
);
    reg active, writing, exclusive_request, error_last;
    reg [1:0] offset;
    reg [2:0] size;
    reg [ADDR_WIDTH-1:0] word_address;
    reg reservation;
    reg [ADDR_WIDTH-1:0] reserved_word;

    wire bad_access = writing && READ_ONLY != 0;
    wire match_reserved = reservation && word_address == reserved_word;
    wire write_allowed = !exclusive_request || (EXCLUSIVE && owner == 8'd0 && match_reserved);
    wire complete = active && hready && hready_resp;
    wire [3:0] store_mask = size == 3'b000 ? (4'b0001 << offset) :
                            size == 3'b001 ? (4'b0011 << offset) : 4'b1111;

    assign word_addr = word_address;
    assign req = active && !bad_access;
    assign byte_write = active && writing && write_allowed && !bad_access && !wait_cycle
                      ? store_mask : 4'b0;
    assign write_data = hwdata;
    assign hrdata = read_data;
    assign hresp = active && bad_access;
    assign hready_resp = !active || (bad_access ? error_last : !wait_cycle);
    assign hexokay = EXCLUSIVE && active && exclusive_request && owner == 8'd0
                  && (!writing || match_reserved);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            active <= 1'b0;
            writing <= 1'b0;
            exclusive_request <= 1'b0;
            error_last <= 1'b0;
            offset <= 2'b0;
            size <= 3'b0;
            word_address <= 0;
            owner <= 8'b0;
            reservation <= 1'b0;
            reserved_word <= 0;
        end else begin
            error_last <= active && bad_access && !error_last;
            if (hready && hready_resp) begin
                active <= htrans[1];
                if (htrans[1]) begin
                    writing <= hwrite;
                    exclusive_request <= hexcl;
                    offset <= haddr[1:0];
                    size <= hsize;
                    word_address <= haddr[2 +: ADDR_WIDTH];
                    owner <= hmaster;
                end
            end

            if (EXCLUSIVE && complete && !bad_access) begin
                if (!writing && exclusive_request && owner == 8'd0) begin
                    reservation <= 1'b1;
                    reserved_word <= word_address;
                end
                if (writing && (match_reserved || (exclusive_request && owner == 8'd0)))
                    reservation <= 1'b0;
            end
        end
    end
endmodule
`default_nettype wire
