/* SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module helios_apb #(
    parameter integer AES_PRESENT = 1
) (
    input wire clk, rst_n,
    input wire [15:0] addr,
    input wire select, enable, write,
    input wire [31:0] wdata,
    output wire ready, error,
    output wire [31:0] rdata,
    input wire uart_rx, spi_miso,
    output wire uart_tx, spi_sck, spi_mosi, spi_cs_n
);
    wire crypto_sel = addr[15:11] == 0;
    wire uart_sel = addr[15:11] == 1;
    wire spi_sel = addr[15:11] == 2;
    wire [31:0] crypto_data, uart_data, spi_data;
    wire crypto_ready, uart_ready, spi_ready;
    wire crypto_error, uart_error, spi_error;
    wire [15:0] local_addr = {5'b0,addr[10:0]};

    assign rdata = crypto_sel ? crypto_data : uart_sel ? uart_data :
                   spi_sel ? spi_data : 32'b0;
    assign ready = crypto_sel ? crypto_ready : uart_sel ? uart_ready :
                   spi_sel ? spi_ready : 1'b1;
    assign error = crypto_sel ? crypto_error : uart_sel ? uart_error :
                   spi_sel ? spi_error : select && enable;
    helios_crypto #(.AES_PRESENT(AES_PRESENT)) crypto (
        .clk(clk), .rst_n(rst_n), .addr(local_addr), .select(select && crypto_sel),
        .enable(enable), .write(write), .wdata(wdata), .ready(crypto_ready),
        .error(crypto_error), .rdata(crypto_data)
    );
    uart_mini #(.FIFO_DEPTH(2)) uart (
        .clk(clk), .rst_n(rst_n), .apbs_psel(select && uart_sel),
        .apbs_penable(enable), .apbs_pwrite(write), .apbs_paddr(local_addr),
        .apbs_pwdata(wdata), .apbs_prdata(uart_data), .apbs_pready(uart_ready),
        .apbs_pslverr(uart_error), .rx(uart_rx), .tx(uart_tx), .cts(1'b1),
        .rts(), .irq(), .dreq()
    );
    spi_mini #(.FIFO_DEPTH(2)) spi (
        .clk(clk), .rst_n(rst_n), .apbs_psel(select && spi_sel),
        .apbs_penable(enable), .apbs_pwrite(write), .apbs_paddr(local_addr),
        .apbs_pwdata(wdata), .apbs_prdata(spi_data), .apbs_pready(spi_ready),
        .apbs_pslverr(spi_error), .sclk(spi_sck), .sdo(spi_mosi), .sdi(spi_miso),
        .cs_n(spi_cs_n)
    );
endmodule
`default_nettype wire
