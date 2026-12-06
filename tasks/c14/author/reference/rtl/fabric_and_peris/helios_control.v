/* SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module helios_control (
    input wire clk, rst_n,
    input wire [31:0] haddr, hwdata,
    input wire [1:0] htrans,
    input wire [7:0] hmaster,
    input wire [3:0] hprot,
    input wire hwrite, hready,
    output wire hready_resp,
    output reg [31:0] hrdata,

    input wire [255:0] trusted_hash,
    input wire [3:0] boot_switches,
    input wire [3:0] event_irq,
    input wire pwm_direct, timer_direct, pipeline_enable, watchdog_live,
    input wire hart1_idle_n,
    output reg authenticated, released,
    output reg [31:0] boot_entry1,
    output reg [1:0] reset_request,
    output wire pwm,
    output wire [7:0] irq0, irq1,
    output wire timer_irq,
    output reg [1:0] soft_irq,
    output reg [31:0] finished0, finished1,

    output reg [1:0] dma_start, dma_cancel,
    output reg [31:0] dma_pointer0, dma_pointer1,
    output wire [31:0] dma_low, dma_high,
    input wire [1:0] dma_active, dma_done, dma_fault,
    input wire [31:0] dma_count0, dma_count1
);
    reg active, writing, privileged;
    reg [1:0] owner, latency, age;
    reg [11:0] addr;

    reg [31:0] clocks, timer_compare;
    reg [31:0] pwm_period, pwm_duty, pwm_count;
    reg [31:0] watchdog, watchdog_reload;
    reg [7:0] pending, irq_mask0, irq_mask1;
    reg [31:0] allowed_low, allowed_high;
    reg [1:0] lock_owner;
    reg [31:0] heartbeat;
    reg [31:0] trace_word;

    wire [11:0] address_phase = haddr[11:0];
    wire orion_pwm = hmaster == 8'd1 && address_phase[11:4] == 8'h04;
    wire orion_timer = hmaster == 8'd1 && address_phase[11:4] == 8'h05;
    wire local_fast = (orion_pwm && pwm_direct) || (orion_timer && timer_direct);
    wire done_now = active && hready && hready_resp;
    wire before_watchdog = watchdog != 0 && (watchdog_live || hart1_idle_n);
    wire [7:0] events_now = {event_irq, 1'b0, before_watchdog && watchdog == 1,
                             dma_done[1], dma_done[0]};
    wire [7:0] irq_ack = done_now && writing && addr == 12'h020 ? hwdata[7:0] : 8'b0;
    wire trusted_writer = owner == 0 && privileged;

    assign hready_resp = !active || age >= latency;
    assign pwm = pwm_count < pwm_duty;
    assign irq0 = irq_mask0 & pending;
    assign irq1 = irq_mask1 & pending;
    assign timer_irq = clocks >= timer_compare;
    assign dma_low = allowed_low;
    assign dma_high = allowed_high;

    always @(*) begin
        hrdata = 32'b0;
        case (addr)
            12'h000: hrdata = 32'h48454c33;
            12'h004: hrdata = {28'b0,boot_switches};
            12'h008: hrdata = {30'b0,released,authenticated};
            12'h00c: hrdata = boot_entry1;
            12'h010: hrdata = finished0;
            12'h014: hrdata = finished1;
            12'h018: hrdata = {30'b0,soft_irq};
            12'h020: hrdata = {24'b0,pending};
            12'h024: hrdata = {24'b0,irq_mask0};
            12'h028: hrdata = {24'b0,irq_mask1};
            12'h02c: hrdata = heartbeat;
            12'h030: hrdata = lock_owner == 2'b11 || lock_owner == owner ? 32'd1 : 32'd0;
            12'h038: hrdata = watchdog;
            12'h03c: hrdata = watchdog_reload;
            12'h040: hrdata = pwm_period;
            12'h044: hrdata = pwm_duty;
            12'h048: hrdata = pwm_count;
            12'h050: hrdata = clocks;
            12'h054: hrdata = timer_compare;
            12'h070: hrdata = trace_word;
            12'h080: hrdata = trusted_hash[255:224];
            12'h084: hrdata = trusted_hash[223:192];
            12'h088: hrdata = trusted_hash[191:160];
            12'h08c: hrdata = trusted_hash[159:128];
            12'h090: hrdata = trusted_hash[127:96];
            12'h094: hrdata = trusted_hash[95:64];
            12'h098: hrdata = trusted_hash[63:32];
            12'h09c: hrdata = trusted_hash[31:0];
            12'h100: hrdata = dma_pointer0;
            12'h104: hrdata = {30'b0,dma_fault[0],dma_active[0]};
            12'h108: hrdata = dma_count0;
            12'h120: hrdata = dma_pointer1;
            12'h124: hrdata = {30'b0,dma_fault[1],dma_active[1]};
            12'h128: hrdata = dma_count1;
            12'h140: hrdata = allowed_low;
            12'h144: hrdata = allowed_high;
            default: hrdata = 32'b0;
        endcase
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            active <= 1'b0;
            writing <= 1'b0;
            privileged <= 1'b0;
            owner <= 2'b0;
            latency <= 2'b0;
            age <= 2'b0;
            addr <= 12'b0;
            clocks <= 32'b0;
            timer_compare <= 32'hffffffff;
            pwm_period <= 32'd16;
            pwm_duty <= 32'd0;
            pwm_count <= 32'd0;
            watchdog <= 32'd0;
            watchdog_reload <= 32'd0;
            pending <= 8'd0;
            irq_mask0 <= 8'd0;
            irq_mask1 <= 8'd0;
            lock_owner <= 2'b11;
            heartbeat <= 32'd0;
            trace_word <= 32'd0;
            authenticated <= 1'b0;
            released <= 1'b0;
            boot_entry1 <= 32'b0;
            reset_request <= 2'b00;
            finished0 <= 32'b0;
            finished1 <= 32'b0;
            dma_start <= 2'b00;
            dma_cancel <= 2'b00;
            dma_pointer0 <= 32'b0;
            dma_pointer1 <= 32'b0;
            allowed_low <= 32'h20000000;
            allowed_high <= 32'h2000d000;
            soft_irq <= 2'b00;
        end else begin
            clocks <= clocks + 1'b1;
            pwm_count <= pwm_count + 1 >= pwm_period ? 32'd0 : pwm_count + 1'b1;
            if (before_watchdog)
                watchdog <= watchdog - 1'b1;
            pending <= (pending & ~irq_ack) | events_now;
            reset_request <= 0;
            dma_start <= 0;
            dma_cancel <= reset_request;
            if (active && !hready_resp)
                age <= age + 1'b1;
            if (hready && hready_resp) begin
                active <= htrans[1];
                if (htrans[1]) begin
                    addr <= address_phase;
                    owner <= hmaster[1:0];
                    writing <= hwrite;
                    privileged <= hprot[1];
                    // The two-cycle servo contract is measured address to completion.
                    latency <= local_fast ? 2'd1 : (pipeline_enable ? 2'd2 : 2'd1);
                    age <= 2'b00;
                end
            end
            if (done_now) begin
                if (!writing && addr == 12'h030 && lock_owner == 2'b11 && owner < 2)
                    lock_owner <= owner;
                if (writing) begin
                    case (addr)
                        12'h008: if (trusted_writer) begin
                            authenticated <= authenticated || hwdata[0];
                            released <= released || (authenticated && hwdata[1]);
                        end
                        12'h00c: if (trusted_writer && !released) boot_entry1 <= hwdata;
                        12'h010: if (owner == 0) finished0 <= hwdata;
                        12'h014: if (owner == 1) finished1 <= hwdata;
                        12'h018: soft_irq <= hwdata[1:0];
                        12'h024: if (owner == 0) irq_mask0 <= hwdata[7:0];
                        12'h028: if (owner == 1) irq_mask1 <= hwdata[7:0];
                        12'h02c: heartbeat <= hwdata;
                        12'h030: if (lock_owner == owner && hwdata == 0) lock_owner <= 2'b11;
                        12'h034: if (trusted_writer) reset_request <= {hwdata[1],1'b0};
                        12'h038: watchdog <= watchdog_reload;
                        12'h03c: if (privileged) begin
                            watchdog_reload <= hwdata;
                            watchdog <= hwdata;
                        end
                        12'h040: pwm_period <= hwdata;
                        12'h044: pwm_duty <= hwdata;
                        12'h054: timer_compare <= hwdata;
                        12'h070: trace_word <= hwdata;
                        12'h100: if (owner == 0 && !dma_active[0]) dma_pointer0 <= hwdata;
                        12'h104: if (owner == 0) begin
                            dma_start[0] <= hwdata[0];
                            dma_cancel[0] <= hwdata[1];
                        end
                        12'h120: if (owner == 1 && !dma_active[1]) dma_pointer1 <= hwdata;
                        12'h124: if (owner == 1) begin
                            dma_start[1] <= hwdata[0];
                            dma_cancel[1] <= hwdata[1];
                        end
                        12'h140: if (trusted_writer && !released) allowed_low <= hwdata;
                        12'h144: if (trusted_writer && !released) allowed_high <= hwdata;
                        default: begin end
                    endcase
                end
            end
            if (reset_request[1]) begin
                irq_mask1 <= 0;
                finished1 <= 0;
                if (lock_owner == 2'd1) lock_owner <= 2'b11;
            end
        end
    end
endmodule
`default_nettype wire
