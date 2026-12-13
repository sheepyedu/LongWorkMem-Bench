/* SPDX-License-Identifier: Apache-2.0 */
`timescale 1ns/1ps
module carrier;
    reg clk = 0;
    always #10 clk = !clk;
    reg rst_n = 0;
    reg [3:0] switches = 0;
    reg [3:0] event_irq = 0;
    reg [255:0] trusted_hash;
    reg [31:0] rom [0:1023];
    reg [31:0] bank0 [0:8191];
    reg [31:0] bank1 [0:8191];
    reg [31:0] image [0:16383];
    wire [9:0] rom_word;
    wire patch_word;
    wire [13:0] sram_word;
    wire [3:0] sram_write;
    wire sram_req;
    wire [31:0] sram_wdata;
    wire [31:0] sram_rdata = sram_word[13] ? bank1[sram_word[12:0]] : bank0[sram_word[12:0]];
    wire [31:0] finished0, finished1;
    wire pwm, released, core0_clock, core1_clock;
    wire uart_tx, spi_sck, spi_mosi, spi_cs_n;
    integer cycles = 0;
    integer limit = 600000;
    integer delay_every = 0;
    integer event_offset = 0;
    integer event_stride = 0;
    integer event_count = 0;
    integer events_issued = 0;
    integer heartbeat_cycles = 0;
    integer released_at = 0;
    integer first_finish = 0;
    integer finish0_at = 0;
    integer cycles_hart0 = 0;
    integer cycles_hart1 = 0;
    integer deny_boot = 0;
    integer watch_cycles = 0;
    integer last_cycle = 0;
    string rom_file, image_file, waves;

    wire sram_wait = sram_req && delay_every != 0 && cycles % delay_every == 0;
    helios_soc_top dut (
        .clk(clk), .rst_n(rst_n), .switches(switches), .event_irq(event_irq),
        .trusted_hash(trusted_hash), .rom_word(rom_word), .rom_data(rom[rom_word]),
        .patch_data(bank0[{12'b0,patch_word}]), .patch_word(patch_word),
        .sram_word(sram_word), .sram_req(sram_req), .sram_write(sram_write),
        .sram_wdata(sram_wdata), .sram_rdata(sram_rdata), .sram_wait(sram_wait),
        .uart_rx(1'b1), .spi_miso(1'b1), .uart_tx(uart_tx), .spi_sck(spi_sck),
        .spi_mosi(spi_mosi), .spi_cs_n(spi_cs_n), .pwm(pwm), .released(released),
        .core0_clock(core0_clock), .core1_clock(core1_clock), .finished0(finished0),
        .finished1(finished1)
    );

    initial begin
        if (!$value$plusargs("rom=%s", rom_file) ||
            !$value$plusargs("image=%s", image_file) ||
            !$value$plusargs("digest=%h", trusted_hash))
            $fatal(1, "carrier requires rom, image and digest");
        if (!$value$plusargs("switches=%d", switches)) switches = 0;
        if (!$value$plusargs("limit=%d", limit)) limit = 600000;
        if (!$value$plusargs("wait=%d", delay_every)) delay_every = 0;
        if (!$value$plusargs("event_offset=%d", event_offset)) event_offset = 0;
        if (!$value$plusargs("event_stride=%d", event_stride)) event_stride = 0;
        if (!$value$plusargs("event_count=%d", event_count)) event_count = 0;
        if (!$value$plusargs("watch=%d", watch_cycles)) watch_cycles = 0;
        deny_boot = $test$plusargs("deny_boot");
        $readmemh(rom_file, rom);
        $readmemh(image_file, image);
        for (int n = 0; n < 8192; n++) begin
            bank0[n] = image[n];
            bank1[n] = image[8192+n];
        end
        if ($value$plusargs("vcd=%s", waves)) begin
            $dumpfile(waves);
            $dumpvars(1, carrier);
            `ifndef GATE_SIM
            $dumpvars(2, dut.chip);
            $dumpvars(2, dut.chip.ctrl);
            `endif
        end
        repeat (5) @(negedge clk);
        #1 rst_n = 1;
    end

    always @(posedge core0_clock) if (rst_n) cycles_hart0 <= cycles_hart0 + 1;
    always @(posedge core1_clock) if (rst_n) cycles_hart1 <= cycles_hart1 + 1;
    always @(negedge clk) begin
        if (event_stride > 0 && released_at > 0 && cycles > released_at + event_offset &&
            cycles % event_stride == 0 && (event_count == 0 || events_issued < event_count)) begin
            event_irq <= 4'b0010;
            events_issued <= events_issued + 1;
        end else
            event_irq <= 4'b0;
    end
    always @(posedge clk) begin
        if (rst_n) begin
            cycles <= cycles + 1;
            if (released && released_at == 0) released_at <= cycles;
            if (finished0 != 0 && finish0_at == 0) finish0_at <= cycles;
            if (finished0 != 0 && finished1 != 0 && first_finish == 0) first_finish <= cycles;
            for (int lane = 0; lane < 4; lane++) begin
                if (sram_req && sram_write[lane]) begin
                    if (sram_word[13])
                        bank1[sram_word[12:0]][lane*8 +: 8] <= sram_wdata[lane*8 +: 8];
                    else
                        bank0[sram_word[12:0]][lane*8 +: 8] <= sram_wdata[lane*8 +: 8];
                end
            end
            if (cycles >= limit || (first_finish != 0 && cycles >= first_finish + watch_cycles) ||
                (deny_boot != 0 && released)) begin
                $display("C14_RESULT %08x %08x %0d %0d %0d %0d %0d %0d %08x %08x",
                         finished0, finished1, cycles, released_at, finish0_at, cycles_hart0,
                         cycles_hart1, first_finish, bank1['h1000], bank1['h1400]);
                $finish;
            end
        end
    end

    `ifdef RISCV_FORMAL
    integer trace_fd = 0;
    string trace_file;
    initial if ($value$plusargs("rvfi=%s", trace_file)) begin
        trace_fd = $fopen(trace_file,"w");
        $fwrite(trace_fd,"hart,order,pc,insn,next_pc,rd,data,trap,interrupt,cycle,rs1,rs2,r1data,r2data\n");
    end
    `define RETIRE(H,F) \
        if (trace_fd && dut.chip.H.cpu.rvfi_valid) \
            $fwrite(trace_fd,"%0d,%0d,%08h,%08h,%08h,%0d,%08h,%0d,%0d,%0d,%0d,%0d,%08h,%08h\n",F, \
            dut.chip.H.cpu.rvfi_order,dut.chip.H.cpu.rvfi_pc_rdata,dut.chip.H.cpu.rvfi_insn, \
            dut.chip.H.cpu.rvfi_pc_wdata,dut.chip.H.cpu.rvfi_rd_addr,dut.chip.H.cpu.rvfi_rd_wdata, \
            dut.chip.H.cpu.rvfi_trap,dut.chip.H.cpu.rvfi_intr,cycles, \
            dut.chip.H.cpu.rvfi_rs1_addr,dut.chip.H.cpu.rvfi_rs2_addr, \
            dut.chip.H.cpu.rvfi_rs1_rdata,dut.chip.H.cpu.rvfi_rs2_rdata);
    always @(posedge core0_clock) if (rst_n) begin
        `RETIRE(hart0,0)
    end
    always @(posedge core1_clock) if (rst_n && released) begin
        `RETIRE(hart1,1)
    end
    `undef RETIRE
    `endif

    `ifndef GATE_SIM
    integer bus_fd = 0;
    string bus_file;
    reg control_valid = 0;
    reg [7:0] control_master;
    reg [31:0] control_address;
    integer control_start;
    initial if ($value$plusargs("bus_csv=%s", bus_file)) begin
        bus_fd = $fopen(bus_file,"w");
        $fwrite(bus_fd,"cycle,master,address,phase,word,address_cycle\n");
    end
    always @(posedge clk) begin
        if (rst_n && bus_fd) begin
            if (dut.chip.s_ready[2] && dut.chip.s_out_ready[2]) begin
                if (control_valid)
                    $fwrite(bus_fd,"%0d,%0d,%08h,control_complete,%08h,%0d\n",cycles,
                            control_master,control_address,dut.chip.s_read_data[95:64],control_start);
                control_valid <= dut.chip.s_trans[5];
                control_master <= dut.chip.s_master[23:16];
                control_address <= dut.chip.s_addr[95:64];
                control_start <= cycles;
            end
            if (released && dut.chip.s_ready[1] && sram_req)
                $fwrite(bus_fd,"%0d,%0d,%08h,sram_complete,%08h,%0d\n",cycles,
                        dut.chip.sram.owner,32'h20000000 + {16'h0,sram_word,2'b00},
                        sram_write != 0 ? sram_wdata : sram_rdata,0);
        end
    end
    `endif
endmodule
