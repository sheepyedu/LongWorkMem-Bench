/* SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module helios_crypto #(
    parameter integer AES_PRESENT = 1
) (
    input wire clk, rst_n,
    input wire [15:0] addr,
    input wire select, enable, write,
    input wire [31:0] wdata,
    output wire ready, error,
    output wire [31:0] rdata
);
    wire sha_sel = addr[15:10] == 6'd0;
    wire aes_sel = addr[15:10] == 6'd1;
    wire [31:0] sha_data, aes_data;
    wire sha_error;
    wire access = select && enable;

    sha256 sha_ip (
        .clk(clk), .reset_n(rst_n), .cs(access && sha_sel), .we(write),
        .address(addr[9:2]), .write_data(wdata), .read_data(sha_data), .error(sha_error)
    );
    if (AES_PRESENT != 0) begin : aes_present
        aes aes_ip (
            .clk(clk), .reset_n(rst_n), .cs(access && aes_sel), .we(write),
            .address(addr[9:2]), .write_data(wdata), .read_data(aes_data)
        );
    end else begin : aes_absent
        assign aes_data = 32'b0;
    end

    assign ready = 1'b1;
    assign error = access && (sha_sel ? sha_error : !(aes_sel && AES_PRESENT != 0));
    assign rdata = sha_sel ? sha_data : aes_data;
endmodule
`default_nettype wire
