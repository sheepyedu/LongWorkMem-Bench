/* SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module helios_hart #(
    parameter integer ID = 0,
    parameter [31:0] VECTOR = 0
) (
    input wire clk,
    input wire clk_live,
    input wire rst_n,
    input wire [7:0] irq,
    input wire wake,
    input wire timer_irq,
    input wire soft_irq,
    output wire idle_n,
    output wire [31:0] haddr,
    output wire [31:0] hwdata,
    output wire hwrite,
    output wire [1:0] htrans,
    output wire [2:0] hsize,
    output wire [2:0] hburst,
    output wire [3:0] hprot,
    output wire hmastlock,
    output wire hexcl,
    input wire hready,
    input wire hresp,
    input wire hexokay,
    input wire [31:0] hrdata
);
    hazard3_cpu_1port #(
        .RESET_VECTOR(VECTOR),
        .EXTENSION_A(ID == 0), .EXTENSION_C(1), .EXTENSION_M(1),
        .EXTENSION_ZBA(ID == 0), .EXTENSION_ZBB(ID == 0),
        .EXTENSION_ZBS(ID == 0), .EXTENSION_ZIFENCEI(1),
        .EXTENSION_XH3POWER(1), .PMP_REGIONS(4),
        .BRANCH_PREDICTOR(1), .NUM_IRQS(8)
    ) cpu (
        .clk(clk_live), .clk_always_on(clk), .rst_n(rst_n),
        .pwrup_req(), .pwrup_ack(1'b1), .clk_en(idle_n),
        .unblock_out(), .unblock_in(wake),
        .haddr(haddr), .hwrite(hwrite), .htrans(htrans), .hsize(hsize),
        .hburst(hburst), .hprot(hprot), .hmastlock(hmastlock),
        .hmaster(), .hexcl(hexcl), .hready(hready), .hresp(hresp),
        .hexokay(hexokay), .hwdata(hwdata), .hrdata(hrdata),
        .dbg_req_halt(1'b0), .dbg_req_halt_on_reset(1'b0), .dbg_req_resume(1'b0),
        .dbg_halted(), .dbg_running(), .dbg_data0_rdata(32'b0),
        .dbg_data0_wdata(), .dbg_data0_wen(),
        .dbg_instr_data(32'b0), .dbg_instr_data_vld(1'b0),
        .dbg_instr_data_rdy(), .dbg_instr_caught_exception(), .dbg_instr_caught_ebreak(),
        .dbg_sbus_addr(32'b0), .dbg_sbus_write(1'b0), .dbg_sbus_size(2'b0),
        .dbg_sbus_vld(1'b0), .dbg_sbus_rdy(), .dbg_sbus_err(),
        .dbg_sbus_wdata(32'b0), .dbg_sbus_rdata(),
        .irq(irq), .timer_irq(timer_irq), .soft_irq(soft_irq)
    );
endmodule
`default_nettype wire
