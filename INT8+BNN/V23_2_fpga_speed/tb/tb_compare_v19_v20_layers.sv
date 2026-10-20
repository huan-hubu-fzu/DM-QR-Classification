`timescale 1ns/1ps
`ifndef TB_MEM_ROOT
`define TB_MEM_ROOT "02_mem/"
`endif

// P2 diagnostic only: compares final contents of every intermediate layer
// against the functionally verified P1 reference on exactly the same input.
module tb_compare_v19_v20_layers;
    localparam integer IMG_SIZE = 128*128;
    localparam integer TIMEOUT_CYCLES = 200000000;
    logic clk = 1'b0;
    logic rst_n, start, input_we;
    logic [13:0] input_addr;
    logic signed [7:0] input_wdata;
    logic ref_busy, ref_done, ref_class;
    logic p2_busy, p2_done, p2_class;
    logic signed [31:0] ref_l0, ref_l1, p2_l0, p2_l1;
    logic signed [7:0] img_mem [0:IMG_SIZE-1];
    integer i, cycles, mismatch_count, first_index, total_mismatch;
    logic ref_done_seen, p2_done_seen;

    tiny_barcode_v19_golden_core u_ref (
        .clk(clk), .rst_n(rst_n), .start(start), .input_we(input_we),
        .input_addr(input_addr), .input_wdata(input_wdata), .busy(ref_busy),
        .done(ref_done), .class_id(ref_class), .logit0_q20(ref_l0), .logit1_q20(ref_l1)
    );
    tiny_barcode_int8_bnn_core u_p3 (
        .clk(clk), .rst_n(rst_n), .start(start), .input_we(input_we),
        .input_addr(input_addr), .input_wdata(input_wdata), .busy(p2_busy),
        .done(p2_done), .class_id(p2_class), .logit0_q20(p2_l0), .logit1_q20(p2_l1)
    );

    always #12.5 clk = ~clk;

    task automatic layer_result(input string layer_name, input integer bad, input integer first);
        begin
            if (bad == 0) $display("[LAYER PASS] %s", layer_name);
            else          $display("[LAYER FAIL] %s mismatches=%0d first_index=%0d", layer_name, bad, first);
        end
    endtask

    initial begin
        $readmemh({`TB_MEM_ROOT, "input_128x128_int8.mem"}, img_mem);
        rst_n=0; start=0; input_we=0; input_addr=0; input_wdata=0; cycles=0; ref_done_seen=0; p2_done_seen=0;
        repeat(8) @(posedge clk);
        rst_n=1;
        for (i=0; i<IMG_SIZE; i=i+1) begin
            @(negedge clk); input_we=1; input_addr=i[13:0]; input_wdata=img_mem[i];
        end
        @(negedge clk); input_we=0;
        @(negedge clk); start=1;
        @(posedge clk); @(negedge clk); start=0;
        while ((!ref_done_seen || !p2_done_seen) && cycles<TIMEOUT_CYCLES) begin
            @(posedge clk); cycles=cycles+1; if(ref_done) ref_done_seen=1; if(p2_done) p2_done_seen=1;
        end
        if (!ref_done_seen || !p2_done_seen) $fatal(1,"[COMPARE FAIL] timeout ref_seen=%0d p2_seen=%0d",ref_done_seen,p2_done_seen);

        total_mismatch=0;
        mismatch_count=0; first_index=-1;
        for(i=0;i<131072;i=i+1) if(u_ref.stem_u8x8[i>>3][(i&7)*8 +: 8] !== u_p3.stem_u8x8[i>>3][(i&7)*8 +: 8]) begin mismatch_count=mismatch_count+1; if(first_index<0) first_index=i; end
        layer_result("stem_u8",mismatch_count,first_index); total_mismatch=total_mismatch+mismatch_count;
        mismatch_count=0; first_index=-1;
        for(i=0;i<32768;i=i+1) if(u_ref.s10_u8x8[i>>3][(i&7)*8 +: 8] !== u_p3.s10_u8x8[i>>3][(i&7)*8 +: 8]) begin mismatch_count=mismatch_count+1; if(first_index<0) first_index=i; end
        layer_result("stage1_0/s10_u8",mismatch_count,first_index); total_mismatch=total_mismatch+mismatch_count;
        mismatch_count=0; first_index=-1;
        for(i=0;i<32768;i=i+1) if(u_ref.s11_u8x8[i>>3][(i&7)*8 +: 8] !== u_p3.s11_u8x8[i>>3][(i&7)*8 +: 8]) begin mismatch_count=mismatch_count+1; if(first_index<0) first_index=i; end
        layer_result("stage1_1/s11_u8",mismatch_count,first_index); total_mismatch=total_mismatch+mismatch_count;
        mismatch_count=0; first_index=-1;
        for(i=0;i<1024;i=i+1) if(u_ref.s21_bits[i] !== u_p3.s21_bits[i]) begin mismatch_count=mismatch_count+1; if(first_index<0) first_index=i; end
        layer_result("stage2_0/s21_bits",mismatch_count,first_index); total_mismatch=total_mismatch+mismatch_count;
        mismatch_count=0; first_index=-1;
        for(i=0;i<1024;i=i+1) if(u_ref.s22_bits[i] !== u_p3.s22_bits[i]) begin mismatch_count=mismatch_count+1; if(first_index<0) first_index=i; end
        layer_result("stage2_1/s22_bits",mismatch_count,first_index); total_mismatch=total_mismatch+mismatch_count;
        mismatch_count=0; first_index=-1;
        for(i=0;i<65536;i=i+1) if(u_ref.s22_u8x8[i>>3][(i&7)*8 +: 8] !== u_p3.s22_u8x8[i>>3][(i&7)*8 +: 8]) begin mismatch_count=mismatch_count+1; if(first_index<0) first_index=i; end
        layer_result("stage2_2/s22_u8",mismatch_count,first_index); total_mismatch=total_mismatch+mismatch_count;
        mismatch_count=0; first_index=-1;
        for(i=0;i<512;i=i+1) if(u_ref.s31_bits[i] !== u_p3.s31_bits[i]) begin mismatch_count=mismatch_count+1; if(first_index<0) first_index=i; end
        layer_result("stage3_0/s31_bits",mismatch_count,first_index); total_mismatch=total_mismatch+mismatch_count;
        mismatch_count=0; first_index=-1;
        for(i=0;i<32768;i=i+1) if(u_ref.s31_u8[i] !== u_p3.s31_u8[i]) begin mismatch_count=mismatch_count+1; if(first_index<0) first_index=i; end
        layer_result("stage3_1/s31_u8",mismatch_count,first_index); total_mismatch=total_mismatch+mismatch_count;
        mismatch_count=0; first_index=-1;
        for(i=0;i<704;i=i+1) if(u_ref.head_feat_q[i] !== u_p3.head_feat_q[i]) begin mismatch_count=mismatch_count+1; if(first_index<0) first_index=i; end
        layer_result("head_features",mismatch_count,first_index); total_mismatch=total_mismatch+mismatch_count;

        $display("[LOGITS] GOLDEN=(%0d,%0d) V23.2=(%0d,%0d) class GOLDEN=%0d V23.2=%0d",ref_l0,ref_l1,p2_l0,p2_l1,ref_class,p2_class);
        if(total_mismatch==0 && ref_l0===p2_l0 && ref_l1===p2_l1 && ref_class===p2_class) begin
            $display("[COMPARE PASS] all layers and logits are bit-exact");
            $finish;
        end else $fatal(1,"[COMPARE FAIL] total intermediate mismatches=%0d",total_mismatch);
    end
endmodule


