`timescale 1ns/1ps

`ifndef TB_MEM_ROOT
`define TB_MEM_ROOT "../02_mem/"
`endif

module tb_tiny_barcode_int8_bnn_core;

    // ============================================================
    // User config
    // ============================================================
    localparam integer IMG_W = 128;
    localparam integer IMG_H = 128;
    localparam integer IMG_SIZE = IMG_W * IMG_H;

    // 40 MHz clock => 25 ns period
    localparam real CLK_PERIOD_NS = 25.0;

    // Default input image mem file. The file must contain 16384 lines.
    // Each line is one signed int8 value written as 2-digit hex.
    // Vivado Tcl passes TB_MEM_ROOT as an absolute project-local path, so this
    // testbench no longer depends on a fixed D:/... folder name.
    localparam string DEFAULT_INPUT_MEM_FILE =
        {`TB_MEM_ROOT, "input_128x128_int8.mem"};

    // This RTL core is a sequential reference implementation.
    // Expected full inference latency is about 120M cycles at 40MHz,
    // i.e. about 3.0 seconds of simulated hardware time.
    localparam integer TIMEOUT_CYCLES  = 200000000;  // 5.0s @ 40MHz
    localparam integer PROGRESS_CYCLES = 5000000;    // print every 125ms simulated time

    // ============================================================
    // DUT signals
    // ============================================================
    logic clk;
    logic rst_n;
    logic start;

    logic input_we;
    logic [13:0] input_addr;
    logic signed [7:0] input_wdata;

    logic busy;
    logic done;
    logic class_id;

    logic signed [31:0] logit0_q20;
    logic signed [31:0] logit1_q20;

    // ============================================================
    // Input image memory
    // ============================================================
    logic signed [7:0] img_mem [0:IMG_SIZE-1];
    string input_mem_file;

    // ============================================================
    // DUT instance
    // ============================================================
    tiny_barcode_int8_bnn_core dut (
        .clk(clk),
        .rst_n(rst_n),
        .start(start),

        .input_we(input_we),
        .input_addr(input_addr),
        .input_wdata(input_wdata),

        .busy(busy),
        .done(done),
        .class_id(class_id),

        .logit0_q20(logit0_q20),
        .logit1_q20(logit1_q20)
    );

    // ============================================================
    // Clock generation: 40 MHz
    // ============================================================
    initial begin
        clk = 1'b0;
    end

    always #(CLK_PERIOD_NS / 2.0) clk = ~clk;

    // ============================================================
    // Counters and file check
    // ============================================================
    integer cycles;
    integer i;
    integer fd;

    // ============================================================
    // Write image into DUT input buffer.
    // Important:
    //   Drive input_we/input_addr/input_wdata at negedge.
    //   DUT samples them at posedge.
    // This avoids race conditions between testbench and always_ff RAM write.
    // ============================================================
    task automatic write_input_image_to_dut;
        begin
            $display("[TB] writing input image to DUT buffer...");

            for (i = 0; i < IMG_SIZE; i = i + 1) begin
                @(negedge clk);
                input_we    = 1'b1;
                input_addr  = i[13:0];
                input_wdata = img_mem[i];

                @(posedge clk);
            end

            @(negedge clk);
            input_we    = 1'b0;
            input_addr  = 14'd0;
            input_wdata = 8'sd0;

            repeat (4) @(posedge clk);
            $display("[TB] input image write finished, total pixels = %0d", IMG_SIZE);
        end
    endtask

    // ============================================================
    // Start one inference.
    // Drive start at negedge so DUT samples it cleanly at posedge.
    // ============================================================
    task automatic start_one_inference;
        begin
            @(negedge clk);
            start = 1'b1;

            @(posedge clk);

            @(negedge clk);
            start = 1'b0;

            $display("[TB] inference started");
        end
    endtask

    // ============================================================
    // Print internal progress through hierarchical references.
    // This is simulation-only and does not change DUT ports.
    // State encoding in the current core:
    // 0 IDLE, 1 CONV_INIT, 2 CONV_READ, 3 CONV_MAC, 4 CONV_STORE,
    // 5 BNN_INIT, 6 BNN_READ, 7 BNN_MAC, 8 BNN_STORE,
    // 9..21 HEAD, 22 FC_INIT, 23 FC_MAC, 24 FC_STORE, 25 DONE.
    // Layer encoding:
    // conv_layer: 0 STEM, 1 S1_0, 2 S1_1, 3 S2_0, 6 S3_0
    // bnn_layer : 4 S2_1, 5 S2_2, 7 S3_1
    // ============================================================
    task automatic print_progress;
        begin
            $display(
                "[TB] cycles=%0d latency_ms=%0f busy=%0b done=%0b state=%0d conv_layer=%0d bnn_layer=%0d oh=%0d ow=%0d oc=%0d ky=%0d kx=%0d ic=%0d cw=%0d",
                cycles,
                cycles * CLK_PERIOD_NS / 1000000.0,
                busy,
                done,
                dut.state,
                dut.conv_layer,
                dut.bnn_layer,
                dut.oh,
                dut.ow,
                dut.oc,
                dut.ky,
                dut.kx,
                dut.ic,
                dut.cw
            );
        end
    endtask

    // ============================================================
    // Main test process
    // ============================================================
    initial begin
        // ------------------------------------------------------------
        // 1. Resolve input mem file path
        // ------------------------------------------------------------
        if (!$value$plusargs("INPUT_MEM=%s", input_mem_file)) begin
            input_mem_file = DEFAULT_INPUT_MEM_FILE;
        end

        $display("===============================================");
        $display("[TB] tiny_barcode_int8_bnn_core simulation");
        $display("[TB] input_mem_file = %s", input_mem_file);
        $display("[TB] timeout_cycles = %0d", TIMEOUT_CYCLES);
        $display("===============================================");

        fd = $fopen(input_mem_file, "r");
        if (fd == 0) begin
            $display("[TB][ERROR] cannot open input mem file: %s", input_mem_file);
            $display("[TB][HINT] regenerate it with tools/make_input_mem_128x128.py, or pass +INPUT_MEM=<absolute_mem_path>");
            $fatal(1);
        end
        $fclose(fd);

        $readmemh(input_mem_file, img_mem);
        $display("[TB] input mem loaded");
        $display("[TB] first pixels: img_mem[0]=%0d img_mem[1]=%0d img_mem[2]=%0d img_mem[3]=%0d",
                 img_mem[0], img_mem[1], img_mem[2], img_mem[3]);

        // ------------------------------------------------------------
        // 2. Initial values
        // ------------------------------------------------------------
        rst_n       = 1'b0;
        start       = 1'b0;
        input_we    = 1'b0;
        input_addr  = 14'd0;
        input_wdata = 8'sd0;
        cycles      = 0;

        // ------------------------------------------------------------
        // 3. Reset
        // ------------------------------------------------------------
        repeat (8) @(posedge clk);
        @(negedge clk);
        rst_n = 1'b1;
        repeat (4) @(posedge clk);

        $display("[TB] reset released");

        // ------------------------------------------------------------
        // 4. Write 128x128 input image into DUT input buffer
        // ------------------------------------------------------------
        write_input_image_to_dut();

        // ------------------------------------------------------------
        // 5. Start inference
        // ------------------------------------------------------------
        start_one_inference();

        // ------------------------------------------------------------
        // 6. Wait for done
        // ------------------------------------------------------------
        while (!done && cycles < TIMEOUT_CYCLES) begin
            @(posedge clk);
            cycles = cycles + 1;

            if ((cycles % PROGRESS_CYCLES) == 0) begin
                print_progress();
            end
        end

        // ------------------------------------------------------------
        // 7. Timeout check
        // ------------------------------------------------------------
        if (!done) begin
            $display("===============================================");
            $display("[TB][ERROR] timeout after %0d cycles", cycles);
            $display("[TB][ERROR] busy=%0b done=%0b", busy, done);
            print_progress();
            $display("===============================================");
            $fatal(1);
        end

        // ------------------------------------------------------------
        // 8. Print result
        // ------------------------------------------------------------
        $display("===============================================");
        $display("[TB][PASS] inference done");
        $display("[TB] cycles     = %0d", cycles);
        $display("[TB] latency_us = %f", cycles * CLK_PERIOD_NS / 1000.0);
        $display("[TB] latency_ms = %f", cycles * CLK_PERIOD_NS / 1000000.0);
        $display("[TB] class_id   = %0d", class_id);
        $display("[TB] logit0_q20 = %0d", logit0_q20);
        $display("[TB] logit1_q20 = %0d", logit1_q20);
        $display("[TB] logit0_float_approx = %f", $itor(logit0_q20) / 1048576.0);
        $display("[TB] logit1_float_approx = %f", $itor(logit1_q20) / 1048576.0);
        $display("===============================================");

        repeat (10) @(posedge clk);
        $finish;
    end

endmodule
