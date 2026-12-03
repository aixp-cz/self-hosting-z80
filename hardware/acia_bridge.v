// Reference glue for the phase schedule in HARDWARE.md.
// Active-low CPU controls use their electrical polarity at these ports.
// External HCT245 and HCT574 provide the actual bidirectional data path.
module acia_bridge #(
    parameter FAST_CPU = 0 // 0: 614.4 kHz; 1: 4.9152 MHz (timing not validated)
) (
    input  wire       osc,          // 9.8304 MHz
    input  wire       reset_n,      // CPU reset; release synchronously to osc
    input  wire       clock_reset_n,// startup divider reset; release synchronously
    input  wire [7:0] a_low,
    input  wire       iorq_n,
    input  wire       m1_n,
    input  wire       rd_n,
    input  wire       wr_n,
    output wire       cpu_clk,
    output wire       serial_clk,   // 153.6 kHz, connect to RxCLK and TxCLK
    output wire       acia_e,
    output reg        acia_cs0,
    output reg        acia_rs,
    output reg        acia_rw,      // 1 read, 0 write
    output reg        capture_clk,  // rising edge clocks external HCT574
    output wire       write_oe,     // active-high: enable external HCT245 CPU -> ACIA
    output wire       read_oe,      // active-high: enable external HCT574 -> CPU
    output wire       wait_n
);
    reg [5:0] count;
    wire [5:0] next_count = count + 6'd1;
    wire [3:0] next_phase = next_count[3:0];
    assign cpu_clk = FAST_CPU ? ~count[0] : ~count[3];
    assign acia_e = count[3];
    assign serial_clk = count[5];

    // CPU reset never stops the clock. Hold CPU reset active while the separate
    // startup reset is active, then release divider reset and supply >=3 clocks.
    always @(posedge osc or negedge clock_reset_n) begin
        if (!clock_reset_n)
            count <= 6'd0;
        else
            count <= next_count;
    end

    wire selected = !iorq_n && m1_n && a_low[7:1] == 7'b1000000 && (rd_n ^ wr_n);
    localparam IDLE = 2'd0, SERVICE = 2'd1, DONE = 2'd2;
    reg [1:0] state;
    wire run_n = reset_n && clock_reset_n;
    // WAIT is combinational to catch an I/O request before the CPU sampling edge.
    assign wait_n = !run_n || !(selected && state != DONE);
    assign write_oe = run_n && state == SERVICE && !acia_rw;
    assign read_oe = run_n && state == DONE && acia_rw && selected;

    always @(posedge osc or negedge run_n) begin
        if (!run_n) begin
            state <= IDLE;
            acia_cs0 <= 1'b0;
            acia_rs <= 1'b0;
            acia_rw <= 1'b1;
            capture_clk <= 1'b0;
        end else begin
            // A one-oscillator-tick pulse. No rising edge during a write.
            if (next_phase == 4'd15)
                capture_clk <= 1'b0;
            case (state)
                IDLE: if (next_phase == 4'd2 && selected) begin
                    acia_cs0 <= 1'b1;
                    acia_rs <= a_low[0];
                    acia_rw <= !rd_n;
                    state <= SERVICE;
                end
                SERVICE: begin
                    if (next_phase == 4'd14 && acia_rw)
                        capture_clk <= 1'b1;
                    if (next_phase == 4'd2) begin
                        acia_cs0 <= 1'b0;
                        state <= DONE;
                    end
                end
                DONE: if (!selected) state <= IDLE;
                default: begin
                    state <= IDLE;
                    acia_cs0 <= 1'b0;
                    capture_clk <= 1'b0;
                end
            endcase
        end
    end
endmodule
