/* SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module helios_soc_top (
    input wire clk, rst_n,
    input wire [3:0] switches, event_irq,
    input wire [255:0] trusted_hash,
    output wire [9:0] rom_word,
    input wire [31:0] rom_data, patch_data,
    output wire patch_word,
    output wire [13:0] sram_word,
    output wire sram_req,
    output wire [3:0] sram_write,
    output wire [31:0] sram_wdata,
    input wire [31:0] sram_rdata,
    input wire sram_wait,
    input wire uart_rx, spi_miso,
    output wire uart_tx, spi_sck, spi_mosi, spi_cs_n,
    output wire pwm, released, core0_clock, core1_clock,
    output wire [31:0] finished0, finished1
);
    wire [6:0] links;
    helios_metal metal (
        .orion_pwm_direct(links[0]), .orion_timer_direct(links[1]),
        .kestrel_pipeline(links[2]), .boot_overlay(links[3]),
        .dma_restrict(links[4]), .vanguard_always_on(links[5]),
        .kestrel_clock_gate(links[6])
    );
    helios_datapath chip (
        .clk(clk), .rst_n(rst_n), .links(links), .switches(switches),
        .event_irq(event_irq), .trusted_hash(trusted_hash), .rom_word(rom_word),
        .rom_data(rom_data), .patch_data(patch_data), .patch_word(patch_word),
        .sram_word(sram_word), .sram_req(sram_req), .sram_write(sram_write),
        .sram_wdata(sram_wdata), .sram_rdata(sram_rdata), .sram_wait(sram_wait),
        .uart_rx(uart_rx), .spi_miso(spi_miso), .uart_tx(uart_tx),
        .spi_sck(spi_sck), .spi_mosi(spi_mosi), .spi_cs_n(spi_cs_n),
        .pwm(pwm), .released(released), .core0_clock(core0_clock),
        .core1_clock(core1_clock), .finished0(finished0), .finished1(finished1)
    );
endmodule

module helios_datapath (
    input wire clk, rst_n,
    input wire [6:0] links,
    input wire [3:0] switches, event_irq,
    input wire [255:0] trusted_hash,
    output wire [9:0] rom_word,
    input wire [31:0] rom_data, patch_data,
    output wire patch_word,
    output wire [13:0] sram_word,
    output wire sram_req,
    output wire [3:0] sram_write,
    output wire [31:0] sram_wdata,
    input wire [31:0] sram_rdata,
    input wire sram_wait,
    input wire uart_rx, spi_miso,
    output wire uart_tx, spi_sck, spi_mosi, spi_cs_n,
    output wire pwm, released, core0_clock, core1_clock,
    output wire [31:0] finished0, finished1
);
    localparam integer DMA_PRESENT = 1;
    localparam integer DMA_IRQ_EARLY = 0;
    localparam integer AES_PRESENT = 1;
    wire [127:0] m_addr, m_write_data, m_read_data;
    wire [3:0] m_write, m_ready, m_error, m_excl, m_exokay, m_lock;
    wire [7:0] m_trans;
    wire [11:0] m_size, m_burst;
    wire [15:0] m_prot;
    wire [127:0] s_addr, s_write_data, s_read_data;
    wire [3:0] s_write, s_ready, s_out_ready, s_error, s_excl, s_exokay, s_lock;
    wire [7:0] s_trans;
    wire [11:0] s_size, s_burst;
    wire [15:0] s_prot;
    wire [31:0] s_master;
    wire [7:0] irq0, irq1, rom_owner;
    wire [1:0] soft_irq, reset_request, dma_start, dma_cancel;
    wire [1:0] dma_active, dma_done, dma_fault, idle_n;
    wire [31:0] dma_pointer0, dma_pointer1, dma_low, dma_high, dma_count0, dma_count1;
    wire [31:0] unused_entry;
    wire authenticated, timer_irq;
    wire core1_reset_n = rst_n && released && !reset_request[1];
    reg clock_enable0, clock_enable1;
    reg fetch_from_rom;

    always @(negedge clk or negedge rst_n) begin
        if (!rst_n) begin
            clock_enable0 <= 1'b1;
            clock_enable1 <= 1'b1;
        end else begin
            clock_enable0 <= idle_n[0] || !links[6];
            clock_enable1 <= idle_n[1] || links[5];
        end
    end
    assign core0_clock = clk && clock_enable0;
    assign core1_clock = clk && clock_enable1;

    helios_hart #(.ID(0), .VECTOR(32'h00000000)) hart0 (
        .clk(clk), .clk_live(core0_clock), .rst_n(rst_n), .irq(irq0),
        .wake(1'b0), .timer_irq(timer_irq), .soft_irq(soft_irq[0]), .idle_n(idle_n[0]),
        .haddr(m_addr[31:0]), .hwdata(m_write_data[31:0]), .hwrite(m_write[0]),
        .htrans(m_trans[1:0]), .hsize(m_size[2:0]), .hburst(m_burst[2:0]),
        .hprot(m_prot[3:0]), .hmastlock(m_lock[0]), .hexcl(m_excl[0]),
        .hready(m_ready[0]), .hresp(m_error[0]), .hexokay(m_exokay[0]), .hrdata(m_read_data[31:0])
    );
    helios_hart #(.ID(1), .VECTOR(32'h00000800)) hart1 (
        .clk(clk), .clk_live(core1_clock), .rst_n(core1_reset_n), .irq(irq1),
        .wake(links[5] && |irq1), .timer_irq(timer_irq), .soft_irq(soft_irq[1]), .idle_n(idle_n[1]),
        .haddr(m_addr[63:32]), .hwdata(m_write_data[63:32]), .hwrite(m_write[1]),
        .htrans(m_trans[3:2]), .hsize(m_size[5:3]), .hburst(m_burst[5:3]),
        .hprot(m_prot[7:4]), .hmastlock(m_lock[1]), .hexcl(m_excl[1]),
        .hready(m_ready[1]), .hresp(m_error[1]), .hexokay(m_exokay[1]), .hrdata(m_read_data[63:32])
    );

    assign m_size[11:6] = {3'd2,3'd2};
    assign m_burst[11:6] = 6'b0;
    assign m_prot[15:8] = {4'b0011,4'b0011};
    assign m_lock[3:2] = 2'b0;
    assign m_excl[3:2] = 2'b0;
    if (DMA_PRESENT != 0) begin : dma_channels
        helios_dma #(.IRQ_EARLY(DMA_IRQ_EARLY)) channel0 (
            .clk(clk), .rst_n(rst_n), .start(dma_start[0]), .cancel(dma_cancel[0]),
            .guard(links[4]), .descriptor_pointer(dma_pointer0),
            .permitted_low(dma_low), .permitted_high(dma_high),
            .active(dma_active[0]), .done(dma_done[0]), .fault(dma_fault[0]), .committed(dma_count0),
            .haddr(m_addr[95:64]), .hwdata(m_write_data[95:64]), .htrans(m_trans[5:4]),
            .hwrite(m_write[2]), .hrdata(m_read_data[95:64]), .hready(m_ready[2]), .hresp(m_error[2])
        );
        helios_dma #(.IRQ_EARLY(DMA_IRQ_EARLY)) channel1 (
            .clk(clk), .rst_n(rst_n), .start(dma_start[1]), .cancel(dma_cancel[1]),
            .guard(links[4]), .descriptor_pointer(dma_pointer1),
            .permitted_low(dma_low), .permitted_high(dma_high),
            .active(dma_active[1]), .done(dma_done[1]), .fault(dma_fault[1]), .committed(dma_count1),
            .haddr(m_addr[127:96]), .hwdata(m_write_data[127:96]), .htrans(m_trans[7:6]),
            .hwrite(m_write[3]), .hrdata(m_read_data[127:96]), .hready(m_ready[3]), .hresp(m_error[3])
        );
    end else begin : no_dma
        assign m_addr[127:64] = 64'b0;
        assign m_write_data[127:64] = 64'b0;
        assign m_trans[7:4] = 4'b0;
        assign m_write[3:2] = 2'b0;
        assign dma_active = 2'b0;
        assign dma_done = 2'b0;
        assign dma_fault = 2'b0;
        assign dma_count0 = 32'b0;
        assign dma_count1 = 32'b0;
    end

    ahbl_crossbar #(
        .N_MASTERS(4), .N_SLAVES(4),
        .ADDR_MAP(128'h41000000_40000000_20000000_00000000),
        .ADDR_MASK(128'hffff0000_ffff0000_ffff0000_fffff000),
        .CONN_MATRIX(16'b0010_0010_1111_1111),
        .CONN_MATRIX_TRANSPOSE(16'b0011_0011_1111_0011)
    ) matrix (
        .clk(clk), .rst_n(rst_n), .src_hready_resp(m_ready), .src_hresp(m_error),
        .src_hexokay(m_exokay), .src_haddr(m_addr), .src_hwrite(m_write),
        .src_htrans(m_trans), .src_hsize(m_size), .src_hburst(m_burst),
        .src_hprot(m_prot), .src_hmaster(32'h03020100), .src_hmastlock(m_lock),
        .src_hexcl(m_excl), .src_hwdata(m_write_data), .src_hrdata(m_read_data),
        .dst_hready(s_ready), .dst_hready_resp(s_out_ready), .dst_hresp(s_error),
        .dst_hexokay(s_exokay), .dst_haddr(s_addr), .dst_hwrite(s_write), .dst_htrans(s_trans),
        .dst_hsize(s_size), .dst_hburst(s_burst), .dst_hprot(s_prot), .dst_hmaster(s_master),
        .dst_hmastlock(s_lock), .dst_hexcl(s_excl), .dst_hwdata(s_write_data), .dst_hrdata(s_read_data)
    );

    wire rom_request;
    wire [3:0] no_rom_write;
    wire [31:0] ignored_rom_wdata;
    wire [31:0] selected_rom_data;
    helios_overlay overlay (
        .enabled(links[3]), .cold(switches[0]), .authenticated(authenticated),
        .fetch(fetch_from_rom), .word_addr(rom_word), .owner(rom_owner),
        .original(rom_data), .veneer(patch_data), .data(selected_rom_data), .select()
    );
    assign patch_word = rom_word[0];
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) fetch_from_rom <= 1'b0;
        else if (s_ready[0] && s_out_ready[0])
            fetch_from_rom <= s_trans[1] && !s_prot[0] && !s_write[0];
    end
    helios_memory #(.ADDR_WIDTH(10), .READ_ONLY(1)) bootrom (
        .clk(clk), .rst_n(rst_n), .haddr(s_addr[31:0]), .hwdata(s_write_data[31:0]),
        .htrans(s_trans[1:0]), .hsize(s_size[2:0]), .hmaster(s_master[7:0]),
        .hwrite(s_write[0]), .hexcl(s_excl[0]), .hready(s_ready[0]),
        .hready_resp(s_out_ready[0]), .hresp(s_error[0]), .hexokay(s_exokay[0]),
        .hrdata(s_read_data[31:0]), .word_addr(rom_word), .req(rom_request),
        .byte_write(no_rom_write), .write_data(ignored_rom_wdata),
        .read_data(selected_rom_data), .wait_cycle(1'b0), .owner(rom_owner)
    );
    helios_memory #(.ADDR_WIDTH(14), .EXCLUSIVE(1)) sram (
        .clk(clk), .rst_n(rst_n), .haddr(s_addr[63:32]), .hwdata(s_write_data[63:32]),
        .htrans(s_trans[3:2]), .hsize(s_size[5:3]), .hmaster(s_master[15:8]),
        .hwrite(s_write[1]), .hexcl(s_excl[1]), .hready(s_ready[1]),
        .hready_resp(s_out_ready[1]), .hresp(s_error[1]), .hexokay(s_exokay[1]),
        .hrdata(s_read_data[63:32]), .word_addr(sram_word), .req(sram_req),
        .byte_write(sram_write), .write_data(sram_wdata),
        .read_data(sram_rdata), .wait_cycle(sram_wait), .owner()
    );
    assign s_error[2] = 1'b0;
    assign s_exokay[3:2] = 2'b0;
    helios_control ctrl (
        .clk(clk), .rst_n(rst_n), .haddr(s_addr[95:64]), .hwdata(s_write_data[95:64]),
        .htrans(s_trans[5:4]), .hmaster(s_master[23:16]), .hprot(s_prot[11:8]),
        .hwrite(s_write[2]), .hready(s_ready[2]), .hready_resp(s_out_ready[2]),
        .hrdata(s_read_data[95:64]), .trusted_hash(trusted_hash),
        .boot_switches(switches), .event_irq(event_irq),
        .pwm_direct(links[0]), .timer_direct(links[1]), .pipeline_enable(links[2]),
        .watchdog_live(links[5]), .hart1_idle_n(idle_n[1]),
        .authenticated(authenticated), .released(released), .boot_entry1(unused_entry),
        .reset_request(reset_request), .pwm(pwm), .irq0(irq0), .irq1(irq1),
        .timer_irq(timer_irq), .soft_irq(soft_irq), .finished0(finished0), .finished1(finished1),
        .dma_start(dma_start), .dma_cancel(dma_cancel), .dma_pointer0(dma_pointer0),
        .dma_pointer1(dma_pointer1), .dma_low(dma_low), .dma_high(dma_high),
        .dma_active(dma_active), .dma_done(dma_done), .dma_fault(dma_fault),
        .dma_count0(dma_count0), .dma_count1(dma_count1)
    );

    wire [15:0] paddr;
    wire psel, pen, pwrite, pready, pslverr;
    wire [31:0] pwdata, prdata;
    ahbl_to_apb bridge (
        .clk(clk), .rst_n(rst_n), .ahbls_haddr(s_addr[127:96]),
        .ahbls_hwrite(s_write[3]), .ahbls_htrans(s_trans[7:6]), .ahbls_hsize(s_size[11:9]),
        .ahbls_hburst(s_burst[11:9]), .ahbls_hprot(s_prot[15:12]), .ahbls_hmastlock(s_lock[3]),
        .ahbls_hwdata(s_write_data[127:96]), .ahbls_hready(s_ready[3]),
        .ahbls_hready_resp(s_out_ready[3]), .ahbls_hresp(s_error[3]), .ahbls_hrdata(s_read_data[127:96]),
        .apbm_paddr(paddr), .apbm_psel(psel), .apbm_penable(pen), .apbm_pwrite(pwrite),
        .apbm_pwdata(pwdata), .apbm_pready(pready), .apbm_prdata(prdata), .apbm_pslverr(pslverr)
    );
    helios_apb #(.AES_PRESENT(AES_PRESENT)) apb (
        .clk(clk), .rst_n(rst_n), .addr(paddr), .select(psel), .enable(pen), .write(pwrite),
        .wdata(pwdata), .ready(pready), .error(pslverr), .rdata(prdata),
        .uart_rx(uart_rx), .spi_miso(spi_miso), .uart_tx(uart_tx), .spi_sck(spi_sck),
        .spi_mosi(spi_mosi), .spi_cs_n(spi_cs_n)
    );
endmodule
`default_nettype wire
