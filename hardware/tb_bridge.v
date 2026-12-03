`timescale 1ns/1ps

// Functional, zero-propagation-delay test. Does not establish electrical timing.
module bridge_case #(parameter FAST = 0)(input wire osc, output reg finished = 0);
    reg reset_n = 0, clock_reset_n = 0;
    reg [7:0] addr = 0;
    reg iorq_n = 1, m1_n = 1, rd_n = 1, wr_n = 1;
    wire cpu_clk, serial_clk, e, cs, rs, rw, capture, write_oe, read_oe, wait_n;
    reg [7:0] acia_bus = 8'ha6;
    reg [7:0] latched = 0;
    reg [3:0] phase = 0;
    integer accesses = 0, captures = 0, cpu_edges = 0, e_edges = 0;
    integer before_access, before_capture, spins, i, j;
    time last_cpu = 0, last_e = 0, last_e_fall = 0, last_serial = 0, capture_started = 0;

`ifdef GATE_LEVEL
    acia_bridge dut (
`else
    acia_bridge #(.FAST_CPU(FAST)) dut (
`endif
        .osc(osc), .reset_n(reset_n), .clock_reset_n(clock_reset_n),
        .a_low(addr), .iorq_n(iorq_n), .m1_n(m1_n), .rd_n(rd_n), .wr_n(wr_n),
        .cpu_clk(cpu_clk), .serial_clk(serial_clk), .acia_e(e), .acia_cs0(cs),
        .acia_rs(rs), .acia_rw(rw), .capture_clk(capture),
        .write_oe(write_oe), .read_oe(read_oe), .wait_n(wait_n)
    );
    always @(posedge osc or negedge clock_reset_n)
        if (!clock_reset_n) phase <= 0; else phase <= phase + 1;
    always @(posedge cpu_clk) begin
        cpu_edges = cpu_edges + 1;
        if (clock_reset_n) begin
            if (last_cpu && $time-last_cpu != (FAST ? 200 : 1600))
                $fatal(1,"FAST=%0d CPU period wrong",FAST);
            last_cpu = $time;
        end
    end
    always @(posedge e) begin
        e_edges = e_edges + 1;
        if (clock_reset_n) begin
            if (last_e && $time-last_e != 1600) $fatal(1,"FAST=%0d E period wrong",FAST);
            if (last_e_fall && $time-last_e_fall != 800) $fatal(1,"FAST=%0d E low width wrong",FAST);
            last_e = $time;
        end
    end
    always @(posedge serial_clk) begin
        if (clock_reset_n) begin
            if (last_serial && $time-last_serial != 6400) $fatal(1,"FAST=%0d serial period wrong",FAST);
            last_serial = $time;
        end
    end
    always @(posedge capture) begin
        if (!cs || !rw || !e) $fatal(1,"FAST=%0d invalid capture window", FAST);
`ifndef GATE_LEVEL
        if (dut.count[3:0] != 14) $fatal(1,"FAST=%0d capture phase wrong", FAST);
`endif
        captures = captures + 1;
        capture_started = $time;
        latched = acia_bus;
    end
    always @(negedge capture) begin
        if (capture_started && $time-capture_started != 100)
            $fatal(1,"FAST=%0d capture pulse width wrong",FAST);
        capture_started = 0;
    end
    always @(negedge e) begin
        if (clock_reset_n && last_e && $time-last_e != 800)
            $fatal(1,"FAST=%0d E high width wrong",FAST);
        if (clock_reset_n) last_e_fall = $time;
        if (cs && reset_n && clock_reset_n) begin
            if (!rw && !write_oe) $fatal(1,"FAST=%0d write driver not enabled at falling E",FAST);
            accesses = accesses + 1;
        end
    end

    task cycle;
        input read_cycle;
        input reg_select;
        input integer requested_phase;
        begin
            if (requested_phase < 0) begin
                @(posedge cpu_clk); #1;
            end else begin
                begin : find_phase
                    forever begin
                        @(negedge osc);
                        if (phase == requested_phase) disable find_phase;
                    end
                end
                #1;
            end
            addr = 8'h80 | reg_select;
            iorq_n = 0; rd_n = !read_cycle; wr_n = read_cycle;
            before_access = accesses; before_capture = captures;
            #1;
            if (wait_n !== 0) $fatal(1,"FAST=%0d WAIT did not assert",FAST);
            spins = 0;
            begin : wait_for_ready
                forever begin
                    @(negedge cpu_clk); #1;
                    spins = spins + 1;
                    if (spins > 40) $fatal(1,"FAST=%0d WAIT stuck",FAST);
                    if (wait_n) disable wait_for_ready;
                end
            end
            if (accesses != before_access + 1) $fatal(1,"FAST=%0d expected one E transaction",FAST);
            if (read_cycle) begin
                if (captures != before_capture + 1 || !read_oe || latched != acia_bus)
                    $fatal(1,"FAST=%0d read latch invalid",FAST);
                @(negedge cpu_clk); #1;
                if (!read_oe || latched != 8'ha6) $fatal(1,"FAST=%0d read hold failed",FAST);
            end else if (captures != before_capture || read_oe || write_oe) begin
                $fatal(1,"FAST=%0d bad write completion controls",FAST);
            end
            @(posedge cpu_clk); #1;
            iorq_n = 1; rd_n = 1; wr_n = 1;
            repeat (3) @(posedge osc);
            #1;
            if (cs || read_oe || write_oe || !wait_n) $fatal(1,"FAST=%0d bus not released",FAST);
        end
    endtask

    initial begin
        repeat (3) @(negedge osc);
        clock_reset_n = 1;
        repeat (64) @(negedge osc);
        if (cpu_edges < 3 || e_edges < 3) $fatal(1,"FAST=%0d clocks stopped during CPU reset",FAST);
        if (cs || read_oe || write_oe || !wait_n) $fatal(1,"FAST=%0d reset controls invalid",FAST);
        reset_n = 1;
        repeat (4) @(negedge osc);
        cycle(0,0,-1);
        cycle(1,1,-1);
        cycle(1,0,-1);
        cycle(0,1,-1);
        for (i=0; i<16; i=i+1)
            for (j=0; j<4; j=j+1)
                cycle(j & 1, (j >> 1) & 1, i);
        // Interrupt acknowledge and non-port address must never activate the bridge.
        @(posedge cpu_clk); #1; addr=8'h80; iorq_n=0; m1_n=0; rd_n=0;
        repeat (40) @(negedge osc);
        if (!wait_n || cs) $fatal(1,"FAST=%0d interrupt acknowledged as port",FAST);
        iorq_n=1; m1_n=1; rd_n=1;
        @(posedge cpu_clk); #1; addr=8'h82; iorq_n=0; rd_n=0;
        repeat (40) @(negedge osc);
        if (!wait_n || cs) $fatal(1,"FAST=%0d wrong port selected",FAST);
        iorq_n=1; rd_n=1;
        // Reset while a selected request is held; bridge outputs must go safe.
        @(posedge cpu_clk); #1; addr=8'h80; iorq_n=0; wr_n=0;
        wait(cs); #1;
        if (wait_n || !write_oe) $fatal(1,"FAST=%0d active write not held before reset",FAST);
        reset_n=0; #1;
        if (cs || read_oe || write_oe || !wait_n) $fatal(1,"FAST=%0d async reset controls",FAST);
        iorq_n=1; wr_n=1;
        repeat (32) @(negedge osc);
        reset_n=1;
        cycle(1,0,-1);
        finished = 1;
        $display("FAST=%0d: PASS, CPU edges=%0d E edges=%0d transactions=%0d", FAST,cpu_edges,e_edges,accesses);
    end
endmodule

module tb_bridge;
    reg osc = 0;
`ifdef GATE_LEVEL
    wire done_one;
    bridge_case #(.FAST(`FAST_MODE)) gate(osc, done_one);
`else
    wire done_slow, done_fast;
    bridge_case #(.FAST(0)) slow(osc, done_slow);
    bridge_case #(.FAST(1)) fast(osc, done_fast);
`endif
    always #50 osc = ~osc;
    initial begin
`ifdef GATE_LEVEL
        if (`FAST_MODE == 0) $dumpfile("hardware/out/gate_0.vcd");
        else $dumpfile("hardware/out/gate_1.vcd");
`else
        $dumpfile("hardware/out/tb_bridge.vcd");
`endif
        $dumpvars(0, tb_bridge);
`ifdef GATE_LEVEL
        wait(done_one);
`else
        wait(done_slow && done_fast);
`endif
        $display("bridge RTL test PASS");
        $finish;
    end
    initial begin #2000000; $fatal(1,"testbench timeout"); end
endmodule
