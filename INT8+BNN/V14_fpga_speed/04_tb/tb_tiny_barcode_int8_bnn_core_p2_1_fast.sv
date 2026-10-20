`timescale 1ns/1ps

`ifndef TB_MEM_ROOT
`define TB_MEM_ROOT "../02_mem/"
`endif

// Fast debug wrapper TB.
// This does NOT bypass the DUT. It reuses the same DUT interface and removes
// long progress printing/waveform related overhead.
module tb_tiny_barcode_int8_bnn_core_p2_1_fast;
    localparam integer IMG_SIZE = 128*128;
    localparam real CLK_PERIOD_NS = 25.0;
    localparam integer TIMEOUT_CYCLES = 200000000;
    localparam string DEFAULT_INPUT_MEM_FILE = "D:/V14_fpga_speed/02_mem/input_128x128_int8.mem";

    logic clk=0;
    logic rst_n;
    logic start;
    logic input_we;
    logic [13:0] input_addr;
    logic signed [7:0] input_wdata;
    logic busy, done, class_id;
    logic signed [31:0] logit0_q20, logit1_q20;
    logic signed [7:0] img_mem [0:IMG_SIZE-1];
    string input_mem_file;
    integer i;
    integer cycles;
    integer fd;

    tiny_barcode_int8_bnn_core dut(
        .clk(clk), .rst_n(rst_n), .start(start),
        .input_we(input_we), .input_addr(input_addr), .input_wdata(input_wdata),
        .busy(busy), .done(done), .class_id(class_id),
        .logit0_q20(logit0_q20), .logit1_q20(logit1_q20)
    );

    always #(CLK_PERIOD_NS/2.0) clk = ~clk;

    initial begin
        if (!$value$plusargs("INPUT_MEM=%s", input_mem_file)) input_mem_file=DEFAULT_INPUT_MEM_FILE;
        fd = $fopen(input_mem_file, "r");
        if (fd == 0) begin
            $display("[TB_FAST][ERROR] cannot open input mem file: %s", input_mem_file);
            $display("[TB_FAST][HINT] regenerate it with tools/make_input_mem_128x128.py, or pass +INPUT_MEM=<absolute_mem_path>");
            $fatal(1);
        end
        $fclose(fd);
        $readmemh(input_mem_file,img_mem);

        rst_n=0; start=0; input_we=0; input_addr=0; input_wdata=0; cycles=0;
        repeat(8) @(posedge clk);
        rst_n=1;

        for(i=0;i<IMG_SIZE;i=i+1) begin
            @(negedge clk);
            input_we=1;
            input_addr=i[13:0];
            input_wdata=img_mem[i];
            @(posedge clk);
        end
        @(negedge clk);
        input_we=0;

        @(negedge clk); start=1;
        @(posedge clk);
        @(negedge clk); start=0;

        while(!done && cycles<TIMEOUT_CYCLES) begin
            @(posedge clk);
            cycles=cycles+1;
        end
        if(!done) begin
            $display("[TB_FAST][ERROR] timeout after %0d cycles",cycles);
            $fatal(1);
        end

        $display("[TB_FAST] inference done");
        $display("[TB_FAST] cycles=%0d latency_ms=%0f",cycles,cycles*CLK_PERIOD_NS/1000000.0);
        $display("[TB_FAST] class_id=%0d logit0=%0d logit1=%0d",class_id,logit0_q20,logit1_q20);
        $display("[TB_FAST] PASS");
        $finish;
    end
endmodule
