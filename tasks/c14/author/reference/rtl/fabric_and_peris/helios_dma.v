/* SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module helios_dma #(
    parameter integer IRQ_EARLY = 0
) (
    input wire clk, rst_n,
    input wire start, cancel, guard,
    input wire [31:0] descriptor_pointer,
    input wire [31:0] permitted_low, permitted_high,
    output reg active, done, fault,
    output reg [31:0] committed,
    output wire [31:0] haddr, hwdata,
    output wire [1:0] htrans,
    output wire hwrite,
    input wire [31:0] hrdata,
    input wire hready, hresp
);
    localparam IDLE = 4'd0, DESC_ADDR = 4'd1, DESC_DATA = 4'd2,
               READ_ADDR = 4'd3, READ_DATA = 4'd4,
               WRITE_ADDR = 4'd5, WRITE_DATA = 4'd6;
    reg [3:0] state;
    reg [1:0] desc_index;
    reg [31:0] descriptor, source, dest, next, payload;
    reg [31:0] remaining, descriptors;
    reg [31:0] fence_low, fence_high;
    reg cancelled;

    wire desc_address = state == DESC_ADDR;
    wire read_address = state == READ_ADDR;
    wire write_address = state == WRITE_ADDR;
    wire in_address = desc_address || read_address || write_address;
    wire in_data = state == DESC_DATA || state == READ_DATA || state == WRITE_DATA;
    wire aligned = haddr[1:0] == 2'b00;
    wire on_sram = haddr[31:16] == 16'h2000;
    wire in_bounds = {haddr[31:2], 2'b00} >= fence_low &&
                     {haddr[31:2], 2'b11} < fence_high;
    wire authorized = aligned && on_sram && (!guard || in_bounds);
    wire failed = (in_address && !authorized) || (in_data && hready && hresp);

    assign haddr = desc_address ? descriptor + {28'b0, desc_index, 2'b0} :
                   read_address ? source : dest;
    assign htrans = in_address && authorized && !cancelled ? 2'b10 : 2'b00;
    assign hwrite = write_address;
    assign hwdata = payload;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE;
            active <= 1'b0;
            done <= 1'b0;
            fault <= 1'b0;
            committed <= 32'b0;
            desc_index <= 2'b0;
            descriptor <= 32'b0;
            source <= 32'b0;
            dest <= 32'b0;
            next <= 32'b0;
            payload <= 32'b0;
            remaining <= 32'b0;
            descriptors <= 32'b0;
            fence_low <= 32'b0;
            fence_high <= 32'b0;
            cancelled <= 1'b0;
        end else begin
            done <= 1'b0;
            if (cancel && active)
                cancelled <= 1'b1;
            if (failed || (cancelled && (in_address || hready))) begin
                fault <= 1'b1;
                done <= 1'b1;
                active <= 1'b0;
                state <= IDLE;
            end else begin
                case (state)
                    IDLE: if (start) begin
                        state <= DESC_ADDR;
                        active <= 1'b1;
                        fault <= 1'b0;
                        committed <= 32'b0;
                        descriptor <= descriptor_pointer;
                        desc_index <= 2'b0;
                        descriptors <= 32'd1;
                        fence_low <= permitted_low;
                        fence_high <= permitted_high;
                        cancelled <= 1'b0;
                    end
                    DESC_ADDR: if (hready)
                        state <= DESC_DATA;
                    DESC_DATA: if (hready) begin
                        case (desc_index)
                            2'd0: source <= hrdata;
                            2'd1: dest <= hrdata;
                            2'd2: remaining <= hrdata;
                            2'd3: next <= hrdata;
                        endcase
                        desc_index <= desc_index + 1'b1;
                        if (desc_index != 2'd3) begin
                            state <= DESC_ADDR;
                        end else if (remaining == 0 || remaining > 32'd4096) begin
                            fault <= 1'b1;
                            done <= 1'b1;
                            active <= 1'b0;
                            state <= IDLE;
                        end else begin
                            state <= READ_ADDR;
                        end
                    end
                    READ_ADDR: if (hready)
                        state <= READ_DATA;
                    READ_DATA: if (hready) begin
                        payload <= hrdata;
                        state <= WRITE_ADDR;
                    end
                    WRITE_ADDR: if (hready) begin
                        state <= WRITE_DATA;
                        if (IRQ_EARLY && remaining == 1 && next == 0)
                            done <= 1'b1;
                    end
                    WRITE_DATA: if (hready) begin
                        committed <= committed + 1'b1;
                        if (remaining > 1) begin
                            dest <= dest + 4;
                            source <= source + 4;
                            remaining <= remaining - 1'b1;
                            state <= READ_ADDR;
                        end else if (next != 0 && descriptors < 32'd256) begin
                            descriptor <= next;
                            descriptors <= descriptors + 1'b1;
                            desc_index <= 2'b0;
                            state <= DESC_ADDR;
                        end else begin
                            state <= IDLE;
                            active <= 1'b0;
                            done <= !IRQ_EARLY || next != 0;
                            fault <= next != 0;
                        end
                    end
                    default: state <= IDLE;
                endcase
            end
        end
    end
endmodule
`default_nettype wire
