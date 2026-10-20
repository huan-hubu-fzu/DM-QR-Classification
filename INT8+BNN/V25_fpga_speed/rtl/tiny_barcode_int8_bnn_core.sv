`timescale 1ns/1ps

`ifndef TB_MEM_ROOT
`define TB_MEM_ROOT "02_mem/"
`endif

// Complete tiny_barcode Path-A INT8+BNN FPGA reference core.
//
// This is a full-model RTL implementation derived from the user's native C++ schedule.
// It intentionally uses FPGA-friendly primitives only:
//   * INT8 3x3 MAC + fixed-point requantization for non-binary layers.
//   * INT8 3x3 MAC + accumulator threshold + bit packing for INT8->BNN bridge layers.
//   * W1A1 layers implemented as packed XNOR + popcount + threshold/requant.
//   * Average-pool head, int8 batch-norm requant and int8 FC.
//
// V24 datapath: one control FSM. All INT8 and BNN layers use four
// output-channel PEs; non-stem layers also use eight input-channel SIMD lanes.
// V25: V24 spatial datapath plus registered per-PE requant parameters.
// The parameter prefetch removes output-channel decode and ROM selection from
// the DSP/carry saturation path without adding inference cycles.
// One-cycle-skewed replica writes prevent Vivado 2019.2 RAM-bank merging.
// prevents Vivado 2019.2 from merging identical banks into an unsupported
// three-port RAM while preserving all inference values and scheduling.

module tiny_barcode_int8_bnn_core (
    input  logic clk,
    input  logic rst_n,
    input  logic start,
    // Optional deployment-time input loader. Keep input_we=0 to use input_sample_i8.mem.
    input  logic input_we,
    input  logic [13:0] input_addr,
    input  logic signed [7:0] input_wdata,
    output logic busy,
    output logic done,
    output logic class_id,
    output logic signed [31:0] logit0_q20,
    output logic signed [31:0] logit1_q20,
    output logic [31:0] cycles_stem,
    output logic [31:0] cycles_s10,
    output logic [31:0] cycles_s11,
    output logic [31:0] cycles_s20,
    output logic [31:0] cycles_s21,
    output logic [31:0] cycles_s22,
    output logic [31:0] cycles_s30,
    output logic [31:0] cycles_s31,
    output logic [31:0] cycles_head
);
    localparam int INPUT_H = 128;
    localparam int INPUT_W = 128;
    localparam int STEM_H  = 64;
    localparam int STEM_W  = 64;
    localparam int S1_H    = 32;
    localparam int S1_W    = 32;
    localparam int S2_H    = 32;
    localparam int S2_W    = 32;
    localparam int S3_H    = 16;
    localparam int S3_W    = 16;
    localparam int HEAD_FEATURES = 704;

    localparam int L_STEM = 0;
    localparam int L_S10  = 1;
    localparam int L_S11  = 2;
    localparam int L_S20  = 3;
    localparam int L_S21  = 4;
    localparam int L_S22  = 5;
    localparam int L_S30  = 6;
    localparam int L_S31  = 7;

    typedef enum logic [5:0] {
        ST_IDLE,
        ST_CONV_INIT,
        ST_CONV_READ,
        ST_CONV_MAC,
        ST_CONV_STORE,
        ST_CONV_STORE_L1,
        ST_CONV_STORE_L2,
        ST_CONV_STORE_L3,
        ST_CONV_STORE_P1,
        ST_CONV_P1_STORE,
        ST_CONV_P1_STORE_L1,
        ST_CONV_P1_STORE_L2,
        ST_CONV_P1_STORE_L3,
        ST_CONV_STORE_FLUSH,
        ST_BNN_INIT,
        ST_BNN_READ,
        ST_BNN_MAC,
        ST_BNN_STORE,
        ST_BNN_STORE_L1,
        ST_BNN_STORE_L2,
        ST_BNN_STORE_L3,
        ST_BNN_STORE_FLUSH,
        ST_HEAD_S2_INIT,
        ST_HEAD_S2_SUM,
        ST_HEAD_S2_ACC,
        ST_HEAD_S2_STORE,
        ST_HEAD_S3G_INIT,
        ST_HEAD_S3G_SUM,
        ST_HEAD_S3G_ACC,
        ST_HEAD_S3G_STORE,
        ST_HEAD_S3P_INIT,
        ST_HEAD_S3P_SUM,
        ST_HEAD_S3P_ACC,
        ST_HEAD_S3P_STORE,
        ST_HEAD_NORM,
        ST_FC_INIT,
        ST_FC_MAC,
        ST_FC_STORE,
        ST_DONE
    } state_t;

    state_t state;

    // Deployment profiling counters. They are observational only and do not
    // feed the datapath or alter scheduling.
    logic [31:0] profile_cycles [0:8];
    integer profile_i;
    always_comb begin
        cycles_stem = profile_cycles[0]; cycles_s10 = profile_cycles[1];
        cycles_s11 = profile_cycles[2]; cycles_s20 = profile_cycles[3];
        cycles_s21 = profile_cycles[4]; cycles_s22 = profile_cycles[5];
        cycles_s30 = profile_cycles[6]; cycles_s31 = profile_cycles[7];
        cycles_head = profile_cycles[8];
    end

    // Input image and intermediate activations.
    // Large memories are accessed through explicit synchronous read ports below.
    // This is required for Vivado to infer FPGA BRAM instead of trying to
    // dissolve multi-KB activation buffers into registers/LUTs.
    (* ram_style = "block", keep = "true", dont_touch = "yes" *) logic signed [7:0] input_i8 [0:INPUT_H*INPUT_W-1];
    (* ram_style = "block", keep = "true", dont_touch = "yes" *) logic signed [7:0] input_i8_p1 [0:INPUT_H*INPUT_W-1];
    (* ram_style = "block" *) logic [63:0] stem_u8x8 [0:STEM_H*STEM_W*4-1];
    (* ram_style = "block" *) logic [63:0] s10_u8x8  [0:S1_H*S1_W*4-1];
    (* ram_style = "block", keep = "true", dont_touch = "yes" *) logic [63:0] s11_u8x8  [0:S1_H*S1_W*4-1];
    // Read-bank replica for the second spatial lane in S20. Both banks receive
    // identical S11 writes; each exposes one independent synchronous read port.
    (* ram_style = "block", keep = "true", dont_touch = "yes" *) logic [63:0] s11_u8x8_p1 [0:S1_H*S1_W*4-1];
    (* ram_style = "block" *) logic [63:0] s21_bits [0:S2_H*S2_W-1];
    (* ram_style = "block" *) logic [63:0] s22_bits [0:S2_H*S2_W-1];
    (* ram_style = "block", keep = "true", dont_touch = "yes" *) logic [63:0] s22_u8x8 [0:S2_H*S2_W*8-1];
    // Read-bank replica for the second spatial lane in S30.
    (* ram_style = "block", keep = "true", dont_touch = "yes" *) logic [63:0] s22_u8x8_p1 [0:S2_H*S2_W*8-1];
    (* ram_style = "block" *) logic [63:0] s31_bits [0:S3_H*S3_W*2-1];
    (* ram_style = "block" *) logic [7:0] s31_u8 [0:S3_H*S3_W*128-1];
    logic [7:0] head_feat_q [0:HEAD_FEATURES-1];
    logic signed [7:0] head_norm_q [0:HEAD_FEATURES-1];

    // Model parameter memories.
    (* rom_style = "block" *) logic signed [7:0] stem_w_i8 [0:287];
    (* rom_style = "block" *) logic [63:0] stage1_0_w_i8x8 [0:32*9*4-1];
    (* rom_style = "block" *) logic [63:0] stage1_1_w_i8x8 [0:32*9*4-1];
    (* rom_style = "block" *) logic [63:0] stage2_0_w_i8x8 [0:64*9*4-1];
    (* rom_style = "block" *) logic [63:0] stage3_0_w_i8x8 [0:128*9*8-1];

    logic signed [31:0] stem_rq_mul [0:31];
    logic signed [63:0] stem_rq_bias [0:31];
    logic signed [31:0] stage1_0_rq_mul [0:31];
    logic signed [63:0] stage1_0_rq_bias [0:31];
    logic signed [31:0] stage1_1_rq_mul [0:31];
    logic signed [63:0] stage1_1_rq_bias [0:31];
    logic signed [31:0] stage2_0_rq_mul [0:63];
    logic signed [63:0] stage2_0_rq_bias [0:63];
    logic signed [31:0] stage3_0_rq_mul [0:127];
    logic signed [63:0] stage3_0_rq_bias [0:127];

    logic signed [31:0] stage2_0_acc_threshold [0:63];
    logic signed [31:0] stage3_0_acc_threshold [0:127];
    (* rom_style = "block" *) logic [63:0] stage2_1_w_bits [0:64*3*3*1-1];
    logic signed [31:0] stage2_1_dot_threshold [0:63];
    logic signed [31:0] stage2_1_direction [0:63];
    (* rom_style = "block" *) logic [63:0] stage2_2_w_bits [0:64*3*3*1-1];
    logic signed [31:0] stage2_2_rq_mul [0:63];
    logic signed [63:0] stage2_2_rq_bias [0:63];
    (* rom_style = "block" *) logic [63:0] stage3_1_w_bits [0:128*3*3*2-1];
    logic signed [31:0] stage3_1_rq_mul [0:127];
    logic signed [63:0] stage3_1_rq_bias [0:127];

    logic signed [31:0] head_norm_rq_mul [0:HEAD_FEATURES-1];
    logic signed [63:0] head_norm_rq_bias [0:HEAD_FEATURES-1];
    logic signed [7:0] head_fc_w_i8 [0:2*HEAD_FEATURES-1];
    logic signed [63:0] head_fc_out_mul_q30 [0:1];
    logic signed [63:0] head_fc_out_bias_q20 [0:1];
    logic signed [63:0] head_sum_mul_q30 [0:2];

    initial begin
        $readmemh({`TB_MEM_ROOT, "input_sample_i8.mem"}, input_i8);
`ifndef SYNTHESIS
        // Simulation uses the frozen sample without the deployment loader.
        // Hardware fills both banks through input_we before every inference.
        $readmemh({`TB_MEM_ROOT, "input_sample_i8.mem"}, input_i8_p1);
`endif
        $readmemh({`TB_MEM_ROOT, "stem_w_i8.mem"}, stem_w_i8);
        $readmemh({`TB_MEM_ROOT, "stage1_0_w_ohwi_i8x8.mem"}, stage1_0_w_i8x8);
        $readmemh({`TB_MEM_ROOT, "stage1_1_w_ohwi_i8x8.mem"}, stage1_1_w_i8x8);
        $readmemh({`TB_MEM_ROOT, "stage2_0_w_ohwi_i8x8.mem"}, stage2_0_w_i8x8);
        $readmemh({`TB_MEM_ROOT, "stage3_0_w_ohwi_i8x8.mem"}, stage3_0_w_i8x8);

        $readmemh({`TB_MEM_ROOT, "stem_rq_mul_i32.mem"}, stem_rq_mul);
        $readmemh({`TB_MEM_ROOT, "stem_rq_bias_i64.mem"}, stem_rq_bias);
        $readmemh({`TB_MEM_ROOT, "stage1_0_rq_mul_i32.mem"}, stage1_0_rq_mul);
        $readmemh({`TB_MEM_ROOT, "stage1_0_rq_bias_i64.mem"}, stage1_0_rq_bias);
        $readmemh({`TB_MEM_ROOT, "stage1_1_rq_mul_i32.mem"}, stage1_1_rq_mul);
        $readmemh({`TB_MEM_ROOT, "stage1_1_rq_bias_i64.mem"}, stage1_1_rq_bias);
        $readmemh({`TB_MEM_ROOT, "stage2_0_rq_mul_i32.mem"}, stage2_0_rq_mul);
        $readmemh({`TB_MEM_ROOT, "stage2_0_rq_bias_i64.mem"}, stage2_0_rq_bias);
        $readmemh({`TB_MEM_ROOT, "stage3_0_rq_mul_i32.mem"}, stage3_0_rq_mul);
        $readmemh({`TB_MEM_ROOT, "stage3_0_rq_bias_i64.mem"}, stage3_0_rq_bias);

        $readmemh({`TB_MEM_ROOT, "stage2_0_acc_threshold_i32.mem"}, stage2_0_acc_threshold);
        $readmemh({`TB_MEM_ROOT, "stage3_0_acc_threshold_i32.mem"}, stage3_0_acc_threshold);
        $readmemh({`TB_MEM_ROOT, "stage2_1_w_bits_u64.mem"}, stage2_1_w_bits);
        $readmemh({`TB_MEM_ROOT, "stage2_1_dot_threshold_i32.mem"}, stage2_1_dot_threshold);
        $readmemh({`TB_MEM_ROOT, "stage2_1_direction_i32.mem"}, stage2_1_direction);
        $readmemh({`TB_MEM_ROOT, "stage2_2_w_bits_u64.mem"}, stage2_2_w_bits);
        $readmemh({`TB_MEM_ROOT, "stage2_2_rq_mul_i32.mem"}, stage2_2_rq_mul);
        $readmemh({`TB_MEM_ROOT, "stage2_2_rq_bias_i64.mem"}, stage2_2_rq_bias);
        $readmemh({`TB_MEM_ROOT, "stage3_1_w_bits_u64.mem"}, stage3_1_w_bits);
        $readmemh({`TB_MEM_ROOT, "stage3_1_rq_mul_i32.mem"}, stage3_1_rq_mul);
        $readmemh({`TB_MEM_ROOT, "stage3_1_rq_bias_i64.mem"}, stage3_1_rq_bias);

        $readmemh({`TB_MEM_ROOT, "head_norm_rq_mul_i32.mem"}, head_norm_rq_mul);
        $readmemh({`TB_MEM_ROOT, "head_norm_rq_bias_i64.mem"}, head_norm_rq_bias);
        $readmemh({`TB_MEM_ROOT, "head_fc_w_i8.mem"}, head_fc_w_i8);

        // Vivado 2019.2 can report "malformed $readmem task: invalid memory name"
        // for these tiny signed 64-bit arrays in this design context.  They are
        // therefore hard-wired here to the exact values exported in 02_mem/*.mem.
        head_fc_out_mul_q30[0]  = 64'sh000000000000A95A;
        head_fc_out_mul_q30[1]  = 64'sh000000000000B471;
        head_fc_out_bias_q20[0] = 64'sh00000000000006CD;
        head_fc_out_bias_q20[1] = 64'shFFFFFFFFFFFFF933;
        head_sum_mul_q30[0]     = 64'sh000000000010C3E1;
        head_sum_mul_q30[1]     = 64'sh0000000000430F82;
        head_sum_mul_q30[2]     = 64'sh00000000010C3E09;
    end

    int conv_layer, bnn_layer;
    int oh, ow, oc, ky, kx, ic, cw;
    int conv_term_count, bnn_term_count;
    int conv_ih_calc, conv_iw_calc, conv_iw_p1_calc;
    int bnn_ih_calc, bnn_iw_calc;
    logic signed [63:0] acc;
    logic signed [63:0] acc_l2;
    logic signed [63:0] acc_l3;
    // Second output-channel accumulator shared by the dual INT8 and dual BNN paths.
    logic signed [63:0] acc_l1;
    logic signed [63:0] acc_p1;
    logic signed [63:0] acc_p1_l1;
    logic signed [63:0] acc_p1_l2;
    logic signed [63:0] acc_p1_l3;
    logic signed [63:0] bnn_acc;
    logic signed [63:0] bnn_acc_l1;
    logic signed [63:0] bnn_acc_l2;
    logic signed [63:0] bnn_acc_l3;
    logic signed [31:0] conv_mac_term;
    logic signed [31:0] conv_mac_term_l2;
    logic signed [31:0] conv_mac_term_l3;
    logic signed [31:0] conv_mac_term_l1;
    logic signed [31:0] conv_mac_term_p1;
    logic signed [31:0] conv_mac_term_p1_l1;
    logic signed [31:0] conv_mac_term_p1_l2;
    logic signed [31:0] conv_mac_term_p1_l3;
    logic bnn_valid;
    logic signed [31:0] bnn_mac_term;
    logic signed [31:0] bnn_mac_term_l1;
    logic signed [31:0] bnn_mac_term_l2;
    logic signed [31:0] bnn_mac_term_l3;
    logic [63:0] tmp_word;

    int head_c, head_h, head_w, head_ph, head_pw, head_i;
    logic [31:0] head_sum;

    always_ff @(posedge clk) begin
        if (!rst_n || (state == ST_IDLE && start)) begin
            for (profile_i = 0; profile_i < 9; profile_i = profile_i + 1)
                profile_cycles[profile_i] <= 32'd0;
        end else begin
            case (state)
                ST_CONV_INIT, ST_CONV_READ, ST_CONV_MAC,
                ST_CONV_STORE, ST_CONV_STORE_L1,
                ST_CONV_STORE_L2, ST_CONV_STORE_L3, ST_CONV_STORE_P1,
                ST_CONV_P1_STORE, ST_CONV_P1_STORE_L1,
                ST_CONV_P1_STORE_L2, ST_CONV_P1_STORE_L3, ST_CONV_STORE_FLUSH:
                    profile_cycles[conv_layer] <= profile_cycles[conv_layer] + 32'd1;
                ST_BNN_INIT, ST_BNN_READ, ST_BNN_MAC,
                ST_BNN_STORE, ST_BNN_STORE_L1,
                ST_BNN_STORE_L2, ST_BNN_STORE_L3, ST_BNN_STORE_FLUSH:
                    profile_cycles[bnn_layer] <= profile_cycles[bnn_layer] + 32'd1;
                ST_HEAD_S2_INIT, ST_HEAD_S2_SUM, ST_HEAD_S2_ACC, ST_HEAD_S2_STORE,
                ST_HEAD_S3G_INIT, ST_HEAD_S3G_SUM, ST_HEAD_S3G_ACC, ST_HEAD_S3G_STORE,
                ST_HEAD_S3P_INIT, ST_HEAD_S3P_SUM, ST_HEAD_S3P_ACC, ST_HEAD_S3P_STORE,
                ST_HEAD_NORM, ST_FC_INIT, ST_FC_MAC, ST_FC_STORE:
                    profile_cycles[8] <= profile_cycles[8] + 32'd1;
                default: begin end
            endcase
        end
    end
    int fc_oc, fc_i;
    logic signed [63:0] fc_acc;

    function automatic int conv_in_h(input int layer);
        case (layer)
            L_STEM: conv_in_h = INPUT_H;
            L_S10:  conv_in_h = STEM_H;
            L_S11:  conv_in_h = S1_H;
            L_S20:  conv_in_h = S1_H;
            L_S30:  conv_in_h = S2_H;
            default: conv_in_h = 0;
        endcase
    endfunction

    function automatic int conv_in_w(input int layer);
        case (layer)
            L_STEM: conv_in_w = INPUT_W;
            L_S10:  conv_in_w = STEM_W;
            L_S11:  conv_in_w = S1_W;
            L_S20:  conv_in_w = S1_W;
            L_S30:  conv_in_w = S2_W;
            default: conv_in_w = 0;
        endcase
    endfunction

    function automatic int conv_in_c(input int layer);
        case (layer)
            L_STEM: conv_in_c = 1;
            L_S10:  conv_in_c = 32;
            L_S11:  conv_in_c = 32;
            L_S20:  conv_in_c = 32;
            L_S30:  conv_in_c = 64;
            default: conv_in_c = 0;
        endcase
    endfunction

    function automatic int conv_out_h(input int layer);
        case (layer)
            L_STEM: conv_out_h = STEM_H;
            L_S10:  conv_out_h = S1_H;
            L_S11:  conv_out_h = S1_H;
            L_S20:  conv_out_h = S2_H;
            L_S30:  conv_out_h = S3_H;
            default: conv_out_h = 0;
        endcase
    endfunction

    function automatic int conv_out_w(input int layer);
        case (layer)
            L_STEM: conv_out_w = STEM_W;
            L_S10:  conv_out_w = S1_W;
            L_S11:  conv_out_w = S1_W;
            L_S20:  conv_out_w = S2_W;
            L_S30:  conv_out_w = S3_W;
            default: conv_out_w = 0;
        endcase
    endfunction

    function automatic int conv_out_c(input int layer);
        case (layer)
            L_STEM: conv_out_c = 32;
            L_S10:  conv_out_c = 32;
            L_S11:  conv_out_c = 32;
            L_S20:  conv_out_c = 64;
            L_S30:  conv_out_c = 128;
            default: conv_out_c = 0;
        endcase
    endfunction

    function automatic int conv_stride(input int layer);
        case (layer)
            L_STEM: conv_stride = 2;
            L_S10:  conv_stride = 2;
            L_S11:  conv_stride = 1;
            L_S20:  conv_stride = 1;
            L_S30:  conv_stride = 2;
            default: conv_stride = 1;
        endcase
    endfunction


    // -------------------------------------------------------------------------
    // Synthesis-safe memory access layer
    // -------------------------------------------------------------------------
    // The original reference RTL read large activation buffers inside always_comb
    // helper functions. That is fine for simulation, but Vivado cannot map those
    // asynchronous, variable-index reads to BRAM. The registers and RAM ports
    // below make the big memories synchronous so synthesis can keep the full
    // model instead of deleting it or failing on a >1 Mbit register array.

    int unsigned conv_input_addr;
    int unsigned conv_input_addr_p1;
    int unsigned conv_stem_addr;
    int unsigned conv_s10_addr;
    int unsigned conv_s11_addr;
    int unsigned conv_s22_addr;
    int unsigned conv_s11_addr_p1;
    int unsigned conv_s22_addr_p1;
    int unsigned conv_stem_w_addr;
    int unsigned conv_stage1_0_w_addr;
    int unsigned conv_stage1_1_w_addr;
    int unsigned conv_stage2_0_w_addr;
    int unsigned conv_stage3_0_w_addr;
    int unsigned conv_stem_w_addr_l1;
    int unsigned conv_stage1_0_w_addr_l1;
    int unsigned conv_stage1_1_w_addr_l1;
    int unsigned conv_stage2_0_w_addr_l1;
    int unsigned conv_stage3_0_w_addr_l1;
    int unsigned conv_stem_w_addr_l2;
    int unsigned conv_stem_w_addr_l3;
    int unsigned conv_stage1_0_w_addr_l2;
    int unsigned conv_stage1_0_w_addr_l3;
    int unsigned conv_stage1_1_w_addr_l2;
    int unsigned conv_stage1_1_w_addr_l3;
    int unsigned conv_stage2_0_w_addr_l2;
    int unsigned conv_stage2_0_w_addr_l3;
    int unsigned conv_stage3_0_w_addr_l2;
    int unsigned conv_stage3_0_w_addr_l3;
    logic conv_read_valid_now;
    logic conv_read_valid_p1_now;

    logic signed [7:0] input_i8_q;
    logic signed [7:0] input_i8_p1_q;
    logic [63:0] stem_u8x8_q;
    logic [63:0] s10_u8x8_q;
    logic [63:0] s11_u8x8_q;
    logic [63:0] s22_u8x8_q;
    logic [63:0] s11_u8x8_p1_q;
    logic [63:0] s22_u8x8_p1_q;
    logic signed [7:0] stem_w_q;
    logic [63:0] stage1_0_wx8_q;
    logic [63:0] stage1_1_wx8_q;
    logic [63:0] stage2_0_wx8_q;
    logic [63:0] stage3_0_wx8_q;
    logic signed [7:0] stem_w_q_l1;
    logic signed [7:0] stem_w_q_l2;
    logic signed [7:0] stem_w_q_l3;
    logic [63:0] stage1_0_wx8_q_l1;
    logic [63:0] stage1_1_wx8_q_l1;
    logic [63:0] stage2_0_wx8_q_l1;
    logic [63:0] stage3_0_wx8_q_l1;
    logic [63:0] stage1_0_wx8_q_l2;
    logic [63:0] stage1_0_wx8_q_l3;
    logic [63:0] stage1_1_wx8_q_l2;
    logic [63:0] stage1_1_wx8_q_l3;
    logic [63:0] stage2_0_wx8_q_l2;
    logic [63:0] stage2_0_wx8_q_l3;
    logic [63:0] stage3_0_wx8_q_l2;
    logic [63:0] stage3_0_wx8_q_l3;
    logic conv_mac_valid_q;
    logic conv_mac_valid_p1_q;

    int unsigned bnn_s21_addr;
    int unsigned bnn_s22_addr;
    int unsigned bnn_s31_addr;
    int unsigned bnn_stage2_1_w_addr;
    int unsigned bnn_stage2_2_w_addr;
    int unsigned bnn_stage3_1_w_addr;
    int unsigned bnn_stage2_1_w_addr_l1;
    int unsigned bnn_stage2_2_w_addr_l1;
    int unsigned bnn_stage3_1_w_addr_l1;
    int unsigned bnn_stage2_1_w_addr_l2;
    int unsigned bnn_stage2_2_w_addr_l2;
    int unsigned bnn_stage3_1_w_addr_l2;
    int unsigned bnn_stage2_1_w_addr_l3;
    int unsigned bnn_stage2_2_w_addr_l3;
    int unsigned bnn_stage3_1_w_addr_l3;
    logic bnn_read_valid_now;
    logic [63:0] s21_bits_q;
    logic [63:0] s22_bits_q;
    logic [63:0] s31_bits_q;
    logic [63:0] stage2_1_w_q;
    logic [63:0] stage2_2_w_q;
    logic [63:0] stage3_1_w_q;
    logic [63:0] stage2_1_w_q_l1;
    logic [63:0] stage2_2_w_q_l1;
    logic [63:0] stage3_1_w_q_l1;
    logic [63:0] stage2_1_w_q_l2;
    logic [63:0] stage2_2_w_q_l2;
    logic [63:0] stage3_1_w_q_l2;
    logic [63:0] stage2_1_w_q_l3;
    logic [63:0] stage2_2_w_q_l3;
    logic [63:0] stage3_1_w_q_l3;
    logic bnn_valid_q;

    int unsigned head_s2_addr;
    int unsigned head_s3_addr;
    int unsigned s22_u8_raddr;
    logic [7:0] s31_u8_head_q;

    logic stem_we;
    logic s10_we;
    logic s11_we;
    logic s21_we;
    logic s22_bits_we;
    logic s22_u8_we;
    logic s31_bits_we;
    logic s31_u8_we;
    logic s11_rep_we_q;
    logic s22_rep_we_q;
    logic input_rep_we_q;
    int unsigned stem_waddr;
    int unsigned s10_waddr;
    int unsigned s11_waddr;
    int unsigned s21_waddr;
    int unsigned s22_bits_waddr;
    int unsigned s22_u8_waddr;
    int unsigned s31_bits_waddr;
    int unsigned s31_u8_waddr;
    int unsigned s11_rep_waddr_q;
    int unsigned s22_rep_waddr_q;
    int unsigned input_rep_waddr_q;
    logic [7:0] stem_wdata;
    logic [7:0] s10_wdata;
    logic [7:0] s11_wdata;
    logic [63:0] s21_wdata;
    logic [63:0] s22_bits_wdata;
    logic [7:0] s22_u8_wdata;
    logic [63:0] s31_bits_wdata;
    logic [7:0] s31_u8_wdata;
    logic [7:0] s11_rep_wdata_q;
    logic [7:0] s22_rep_wdata_q;
    logic signed [7:0] input_rep_wdata_q;
    logic [63:0] pack_word;
    logic [63:0] pack_word_p1;
    logic [63:0] conv_pack_word_next;
    logic [63:0] conv_pack_word_p1_next;
    logic [63:0] bnn_pack_word_next;
    int unsigned conv_store_oc;
    logic signed [63:0] conv_store_acc;
    int unsigned bnn_store_oc;
    logic signed [63:0] bnn_store_acc;
    logic conv_quant_valid_q;
    logic [7:0] conv_quant_data_q;
    int unsigned conv_quant_oc_q;
    int conv_quant_layer_q;
    logic conv_quant_pixel1_q;
    logic signed [31:0] conv_rq_mul_q0;
    logic signed [31:0] conv_rq_mul_q1;
    logic signed [31:0] conv_rq_mul_q2;
    logic signed [31:0] conv_rq_mul_q3;
    logic signed [63:0] conv_rq_bias_q0;
    logic signed [63:0] conv_rq_bias_q1;
    logic signed [63:0] conv_rq_bias_q2;
    logic signed [63:0] conv_rq_bias_q3;
    logic bnn_quant_valid_q;
    logic [7:0] bnn_quant_data_q;
    int unsigned bnn_quant_oc_q;
    int bnn_quant_layer_q;

    always_comb begin
        conv_input_addr = 0;
        conv_input_addr_p1 = 0;
        conv_stem_addr = 0;
        conv_s10_addr = 0;
        conv_s11_addr = 0;
        conv_s22_addr = 0;
        conv_s11_addr_p1 = 0;
        conv_s22_addr_p1 = 0;
        conv_stem_w_addr = 0;
        conv_stage1_0_w_addr = 0;
        conv_stage1_1_w_addr = 0;
        conv_stage2_0_w_addr = 0;
        conv_stage3_0_w_addr = 0;
        conv_stem_w_addr_l1 = 0;
        conv_stage1_0_w_addr_l1 = 0;
        conv_stage1_1_w_addr_l1 = 0;
        conv_stage2_0_w_addr_l1 = 0;
        conv_stage3_0_w_addr_l1 = 0;
        conv_stem_w_addr_l2 = 0;
        conv_stem_w_addr_l3 = 0;
        conv_stage1_0_w_addr_l2 = 0;
        conv_stage1_0_w_addr_l3 = 0;
        conv_stage1_1_w_addr_l2 = 0;
        conv_stage1_1_w_addr_l3 = 0;
        conv_stage2_0_w_addr_l2 = 0;
        conv_stage2_0_w_addr_l3 = 0;
        conv_stage3_0_w_addr_l2 = 0;
        conv_stage3_0_w_addr_l3 = 0;
        conv_read_valid_now = 1'b0;
        conv_read_valid_p1_now = 1'b0;

        // Weight data is required when either spatial lane is in range. Lane 1
        // can be valid at the left boundary while lane 0 is padding.
        if (((conv_ih_calc >= 0) && (conv_ih_calc < conv_in_h(conv_layer)) &&
             (conv_iw_calc >= 0) && (conv_iw_calc < conv_in_w(conv_layer))) ||
            (((conv_layer == L_STEM) || (conv_layer == L_S20) || (conv_layer == L_S30)) &&
             (conv_ih_calc >= 0) && (conv_ih_calc < conv_in_h(conv_layer)) &&
             (conv_iw_p1_calc >= 0) && (conv_iw_p1_calc < conv_in_w(conv_layer)))) begin
            conv_read_valid_now = (conv_ih_calc >= 0) &&
                                  (conv_ih_calc < conv_in_h(conv_layer)) &&
                                  (conv_iw_calc >= 0) &&
                                  (conv_iw_calc < conv_in_w(conv_layer));
            case (conv_layer)
                L_STEM: begin
                    conv_input_addr = conv_ih_calc * INPUT_W + conv_iw_calc;
                    if ((conv_ih_calc >= 0) && (conv_ih_calc < INPUT_H) &&
                        (conv_iw_p1_calc >= 0) && (conv_iw_p1_calc < INPUT_W)) begin
                        conv_read_valid_p1_now = 1'b1;
                        conv_input_addr_p1 = conv_ih_calc * INPUT_W + conv_iw_p1_calc;
                    end
                    conv_stem_w_addr = ((oc * 1 + ic) * 3 + ky) * 3 + kx;
                    conv_stem_w_addr_l1 = (((oc + 1) * 1 + ic) * 3 + ky) * 3 + kx;
                    conv_stem_w_addr_l2 = (((oc + 2) * 1 + ic) * 3 + ky) * 3 + kx;
                    conv_stem_w_addr_l3 = (((oc + 3) * 1 + ic) * 3 + ky) * 3 + kx;
                end
                L_S10: begin
                    conv_stem_addr = (conv_ih_calc * STEM_W + conv_iw_calc) * 4 + (ic >> 3);
                    conv_stage1_0_w_addr = ((oc * 9 + ky * 3 + kx) * 4) + (ic >> 3);
                    conv_stage1_0_w_addr_l1 = (((oc + 1) * 9 + ky * 3 + kx) * 4) + (ic >> 3);
                    conv_stage1_0_w_addr_l2 = (((oc + 2) * 9 + ky * 3 + kx) * 4) + (ic >> 3);
                    conv_stage1_0_w_addr_l3 = (((oc + 3) * 9 + ky * 3 + kx) * 4) + (ic >> 3);
                end
                L_S11: begin
                    conv_s10_addr = (conv_ih_calc * S1_W + conv_iw_calc) * 4 + (ic >> 3);
                    conv_stage1_1_w_addr = ((oc * 9 + ky * 3 + kx) * 4) + (ic >> 3);
                    conv_stage1_1_w_addr_l1 = (((oc + 1) * 9 + ky * 3 + kx) * 4) + (ic >> 3);
                    conv_stage1_1_w_addr_l2 = (((oc + 2) * 9 + ky * 3 + kx) * 4) + (ic >> 3);
                    conv_stage1_1_w_addr_l3 = (((oc + 3) * 9 + ky * 3 + kx) * 4) + (ic >> 3);
                end
                L_S20: begin
                    conv_s11_addr = (conv_ih_calc * S1_W + conv_iw_calc) * 4 + (ic >> 3);
                    if ((conv_ih_calc >= 0) && (conv_ih_calc < S1_H) &&
                        (conv_iw_p1_calc >= 0) && (conv_iw_p1_calc < S1_W)) begin
                        conv_read_valid_p1_now = 1'b1;
                        conv_s11_addr_p1 = (conv_ih_calc * S1_W + conv_iw_p1_calc) * 4 + (ic >> 3);
                    end
                    conv_stage2_0_w_addr = ((oc * 9 + ky * 3 + kx) * 4) + (ic >> 3);
                    conv_stage2_0_w_addr_l1 = (((oc + 1) * 9 + ky * 3 + kx) * 4) + (ic >> 3);
                    conv_stage2_0_w_addr_l2 = (((oc + 2) * 9 + ky * 3 + kx) * 4) + (ic >> 3);
                    conv_stage2_0_w_addr_l3 = (((oc + 3) * 9 + ky * 3 + kx) * 4) + (ic >> 3);
                end
                L_S30: begin
                    conv_s22_addr = (conv_ih_calc * S2_W + conv_iw_calc) * 8 + (ic >> 3);
                    if ((conv_ih_calc >= 0) && (conv_ih_calc < S2_H) &&
                        (conv_iw_p1_calc >= 0) && (conv_iw_p1_calc < S2_W)) begin
                        conv_read_valid_p1_now = 1'b1;
                        conv_s22_addr_p1 = (conv_ih_calc * S2_W + conv_iw_p1_calc) * 8 + (ic >> 3);
                    end
                    conv_stage3_0_w_addr = ((oc * 9 + ky * 3 + kx) * 8) + (ic >> 3);
                    conv_stage3_0_w_addr_l1 = (((oc + 1) * 9 + ky * 3 + kx) * 8) + (ic >> 3);
                    conv_stage3_0_w_addr_l2 = (((oc + 2) * 9 + ky * 3 + kx) * 8) + (ic >> 3);
                    conv_stage3_0_w_addr_l3 = (((oc + 3) * 9 + ky * 3 + kx) * 8) + (ic >> 3);
                end
                default: begin end
            endcase
        end
    end

    always_comb begin
        bnn_s21_addr = 0;
        bnn_s22_addr = 0;
        bnn_s31_addr = 0;
        bnn_stage2_1_w_addr = 0;
        bnn_stage2_2_w_addr = 0;
        bnn_stage3_1_w_addr = 0;
        bnn_stage2_1_w_addr_l1 = 0;
        bnn_stage2_2_w_addr_l1 = 0;
        bnn_stage3_1_w_addr_l1 = 0;
        bnn_stage2_1_w_addr_l2 = 0;
        bnn_stage2_2_w_addr_l2 = 0;
        bnn_stage3_1_w_addr_l2 = 0;
        bnn_stage2_1_w_addr_l3 = 0;
        bnn_stage2_2_w_addr_l3 = 0;
        bnn_stage3_1_w_addr_l3 = 0;
        bnn_read_valid_now = 1'b0;

        if ((bnn_ih_calc >= 0) && (bnn_ih_calc < bnn_h(bnn_layer)) &&
            (bnn_iw_calc >= 0) && (bnn_iw_calc < bnn_w(bnn_layer))) begin
            bnn_read_valid_now = 1'b1;
            case (bnn_layer)
                L_S21: begin
                    bnn_s21_addr = bnn_ih_calc * S2_W + bnn_iw_calc;
                    bnn_stage2_1_w_addr = ((oc * 3 + ky) * 3 + kx) * 1 + cw;
                    bnn_stage2_1_w_addr_l1 = (((oc + 1) * 3 + ky) * 3 + kx) * 1 + cw;
                    bnn_stage2_1_w_addr_l2 = (((oc + 2) * 3 + ky) * 3 + kx) * 1 + cw;
                    bnn_stage2_1_w_addr_l3 = (((oc + 3) * 3 + ky) * 3 + kx) * 1 + cw;
                end
                L_S22: begin
                    bnn_s22_addr = bnn_ih_calc * S2_W + bnn_iw_calc;
                    bnn_stage2_2_w_addr = ((oc * 3 + ky) * 3 + kx) * 1 + cw;
                    bnn_stage2_2_w_addr_l1 = (((oc + 1) * 3 + ky) * 3 + kx) * 1 + cw;
                    bnn_stage2_2_w_addr_l2 = (((oc + 2) * 3 + ky) * 3 + kx) * 1 + cw;
                    bnn_stage2_2_w_addr_l3 = (((oc + 3) * 3 + ky) * 3 + kx) * 1 + cw;
                end
                L_S31: begin
                    bnn_s31_addr = (bnn_ih_calc * S3_W + bnn_iw_calc) * 2 + cw;
                    bnn_stage3_1_w_addr = ((oc * 3 + ky) * 3 + kx) * 2 + cw;
                    bnn_stage3_1_w_addr_l1 = (((oc + 1) * 3 + ky) * 3 + kx) * 2 + cw;
                    bnn_stage3_1_w_addr_l2 = (((oc + 2) * 3 + ky) * 3 + kx) * 2 + cw;
                    bnn_stage3_1_w_addr_l3 = (((oc + 3) * 3 + ky) * 3 + kx) * 2 + cw;
                end
                default: begin end
            endcase
        end
    end

    always_comb begin
        head_s2_addr = (head_h * S2_W + head_w) * 64 + head_c;
        head_s3_addr = (head_h * S3_W + head_w) * 128 + head_c;
        if (state == ST_HEAD_S3P_SUM) begin
            head_s3_addr = ((head_ph * 8 + head_h) * S3_W + (head_pw * 8 + head_w)) * 128 + head_c;
        end
        s22_u8_raddr = (state == ST_HEAD_S2_SUM) ? (head_s2_addr >> 3) : conv_s22_addr;
    end
    // One physical write port is retained. Lane 0 and lane 1 write on successive
    // store cycles, while their 3x3xC MAC reductions ran in parallel.
    always_comb begin
        stem_we = 1'b0; s10_we = 1'b0; s11_we = 1'b0; s21_we = 1'b0;
        s22_bits_we = 1'b0; s22_u8_we = 1'b0; s31_bits_we = 1'b0; s31_u8_we = 1'b0;
        stem_waddr = 0; s10_waddr = 0; s11_waddr = 0; s21_waddr = 0;
        s22_bits_waddr = 0; s22_u8_waddr = 0; s31_bits_waddr = 0; s31_u8_waddr = 0;
        stem_wdata = 8'd0; s10_wdata = 8'd0; s11_wdata = 8'd0; s21_wdata = 64'd0;
        s22_bits_wdata = 64'd0; s22_u8_wdata = 8'd0; s31_bits_wdata = 64'd0; s31_u8_wdata = 8'd0;
        case (state)
            ST_CONV_STORE_L1: begin conv_store_oc = oc + 1; conv_store_acc = acc_l1; end
            ST_CONV_STORE_L2: begin conv_store_oc = oc + 2; conv_store_acc = acc_l2; end
            ST_CONV_STORE_L3, ST_CONV_STORE_P1: begin conv_store_oc = oc + 3; conv_store_acc = acc_l3; end
            default:          begin conv_store_oc = oc;     conv_store_acc = acc;    end
        endcase
        conv_pack_word_next = ((conv_store_oc % 64) == 0) ? 64'd0 : pack_word;
        conv_pack_word_p1_next = ((conv_store_oc % 64) == 0) ? 64'd0 : pack_word_p1;
        if (conv_layer == L_S20) begin
            if (conv_store_acc >= stage2_0_acc_threshold[conv_store_oc]) conv_pack_word_next[conv_store_oc] = 1'b1;
            case (state)
                ST_CONV_STORE_L1: if (acc_p1_l1 >= stage2_0_acc_threshold[conv_store_oc]) conv_pack_word_p1_next[conv_store_oc] = 1'b1;
                ST_CONV_STORE_L2: if (acc_p1_l2 >= stage2_0_acc_threshold[conv_store_oc]) conv_pack_word_p1_next[conv_store_oc] = 1'b1;
                ST_CONV_STORE_L3: if (acc_p1_l3 >= stage2_0_acc_threshold[conv_store_oc]) conv_pack_word_p1_next[conv_store_oc] = 1'b1;
                default:          if (acc_p1    >= stage2_0_acc_threshold[conv_store_oc]) conv_pack_word_p1_next[conv_store_oc] = 1'b1;
            endcase
        end else if (conv_layer == L_S30) begin
            if (conv_store_acc >= stage3_0_acc_threshold[conv_store_oc]) conv_pack_word_next[conv_store_oc % 64] = 1'b1;
            case (state)
                ST_CONV_STORE_L1: if (acc_p1_l1 >= stage3_0_acc_threshold[conv_store_oc]) conv_pack_word_p1_next[conv_store_oc % 64] = 1'b1;
                ST_CONV_STORE_L2: if (acc_p1_l2 >= stage3_0_acc_threshold[conv_store_oc]) conv_pack_word_p1_next[conv_store_oc % 64] = 1'b1;
                ST_CONV_STORE_L3: if (acc_p1_l3 >= stage3_0_acc_threshold[conv_store_oc]) conv_pack_word_p1_next[conv_store_oc % 64] = 1'b1;
                default:          if (acc_p1    >= stage3_0_acc_threshold[conv_store_oc]) conv_pack_word_p1_next[conv_store_oc % 64] = 1'b1;
            endcase
        end
        case (state)
            ST_BNN_STORE_L1: begin bnn_store_oc = oc + 1; bnn_store_acc = bnn_acc_l1; end
            ST_BNN_STORE_L2: begin bnn_store_oc = oc + 2; bnn_store_acc = bnn_acc_l2; end
            ST_BNN_STORE_L3: begin bnn_store_oc = oc + 3; bnn_store_acc = bnn_acc_l3; end
            default: begin bnn_store_oc = oc; bnn_store_acc = bnn_acc; end
        endcase
        bnn_pack_word_next = (bnn_store_oc == 0) ? 64'd0 : pack_word;
        if (bnn_layer == L_S21) begin
            if (stage2_1_direction[bnn_store_oc] >= 0) begin
                if (bnn_store_acc >= stage2_1_dot_threshold[bnn_store_oc]) bnn_pack_word_next[bnn_store_oc] = 1'b1;
            end else begin
                if (bnn_store_acc <= stage2_1_dot_threshold[bnn_store_oc]) bnn_pack_word_next[bnn_store_oc] = 1'b1;
            end
        end
        // Registered quantization results are written one cycle after they are
        // produced.  The DSP/carry chain therefore no longer terminates at a
        // distant BRAM data pin in the same cycle.
        if (conv_quant_valid_q) begin
            if (conv_quant_layer_q == L_STEM) begin
                stem_we = 1'b1;
                stem_waddr = (oh * STEM_W + ow + conv_quant_pixel1_q) * 32 + conv_quant_oc_q;
                stem_wdata = conv_quant_data_q;
            end else if (conv_quant_layer_q == L_S10) begin
                s10_we = 1'b1;
                s10_waddr = (oh * S1_W + ow) * 32 + conv_quant_oc_q;
                s10_wdata = conv_quant_data_q;
            end else if (conv_quant_layer_q == L_S11) begin
                s11_we = 1'b1;
                s11_waddr = (oh * S1_W + ow) * 32 + conv_quant_oc_q;
                s11_wdata = conv_quant_data_q;
            end
        end
        if (state == ST_CONV_STORE || state == ST_CONV_STORE_L1 ||
            state == ST_CONV_STORE_L2 || state == ST_CONV_STORE_L3) begin
            if (conv_layer == L_S20 && conv_store_oc == 63) begin
                s21_we = 1'b1;
                s21_waddr = oh * S2_W + ow;
                s21_wdata = conv_pack_word_next;
            end else if (conv_layer == L_S30 && (conv_store_oc % 64) == 63) begin
                s31_bits_we = 1'b1;
                s31_bits_waddr = (oh * S3_W + ow) * 2 + (conv_store_oc >> 6);
                s31_bits_wdata = conv_pack_word_next;
            end
        end
        if (state == ST_CONV_STORE_P1) begin
            if (conv_layer == L_S20 && conv_store_oc == 63) begin
                s21_we = 1'b1;
                s21_waddr = oh * S2_W + ow + 1;
                s21_wdata = pack_word_p1;
            end else if (conv_layer == L_S30 && (conv_store_oc % 64) == 63) begin
                s31_bits_we = 1'b1;
                s31_bits_waddr = (oh * S3_W + ow + 1) * 2 + (conv_store_oc >> 6);
                s31_bits_wdata = pack_word_p1;
            end
        end
        if (bnn_quant_valid_q) begin
            if (bnn_quant_layer_q == L_S22) begin
                s22_u8_we = 1'b1;
                s22_u8_waddr = (oh * S2_W + ow) * 64 + bnn_quant_oc_q;
                s22_u8_wdata = bnn_quant_data_q;
            end else if (bnn_quant_layer_q == L_S31) begin
                s31_u8_we = 1'b1;
                s31_u8_waddr = (oh * S3_W + ow) * 128 + bnn_quant_oc_q;
                s31_u8_wdata = bnn_quant_data_q;
            end
        end
        if (state == ST_BNN_STORE || state == ST_BNN_STORE_L1 ||
                     state == ST_BNN_STORE_L2 || state == ST_BNN_STORE_L3) begin
            if (bnn_layer == L_S21 && bnn_store_oc == 63) begin
                s22_bits_we = 1'b1;
                s22_bits_waddr = oh * S2_W + ow;
                s22_bits_wdata = bnn_pack_word_next;
            end
        end
    end

    always_ff @(posedge clk) begin
        if (input_we && state == ST_IDLE) input_i8[input_addr] <= input_wdata;
        input_i8_q <= input_i8[conv_input_addr];
    end

    always_ff @(posedge clk) begin
        if (input_rep_we_q) input_i8_p1[input_rep_waddr_q] <= input_rep_wdata_q;
        input_i8_p1_q <= input_i8_p1[conv_input_addr_p1];
    end

    always_ff @(posedge clk) begin
        if (stem_we) stem_u8x8[stem_waddr >> 3][(stem_waddr & 7)*8 +: 8] <= stem_wdata;
        stem_u8x8_q <= stem_u8x8[conv_stem_addr];
    end

    always_ff @(posedge clk) begin
        if (s10_we) s10_u8x8[s10_waddr >> 3][(s10_waddr & 7)*8 +: 8] <= s10_wdata;
        s10_u8x8_q <= s10_u8x8[conv_s10_addr];
    end

    always_ff @(posedge clk) begin
        if (s11_we) s11_u8x8[s11_waddr >> 3][(s11_waddr & 7)*8 +: 8] <= s11_wdata;
        s11_u8x8_q <= s11_u8x8[conv_s11_addr];
    end

    // Replica writes deliberately trail the primary bank by one clock. This
    // makes the two physical memories non-equivalent to synthesis, preventing
    // cross-bank merging into an unsupported 1W2R inferred RAM.
    always_ff @(posedge clk) begin
        if (s11_rep_we_q) s11_u8x8_p1[s11_rep_waddr_q >> 3][(s11_rep_waddr_q & 7)*8 +: 8] <= s11_rep_wdata_q;
        s11_u8x8_p1_q <= s11_u8x8_p1[conv_s11_addr_p1];
    end

    always_ff @(posedge clk) begin
        if (s21_we) s21_bits[s21_waddr] <= s21_wdata;
        s21_bits_q <= s21_bits[bnn_s21_addr];
    end

    always_ff @(posedge clk) begin
        if (s22_bits_we) s22_bits[s22_bits_waddr] <= s22_bits_wdata;
        s22_bits_q <= s22_bits[bnn_s22_addr];
    end

    always_ff @(posedge clk) begin
        if (s22_u8_we) s22_u8x8[s22_u8_waddr >> 3][(s22_u8_waddr & 7)*8 +: 8] <= s22_u8_wdata;
        s22_u8x8_q <= s22_u8x8[s22_u8_raddr];
    end

    always_ff @(posedge clk) begin
        if (s22_rep_we_q) s22_u8x8_p1[s22_rep_waddr_q >> 3][(s22_rep_waddr_q & 7)*8 +: 8] <= s22_rep_wdata_q;
        s22_u8x8_p1_q <= s22_u8x8_p1[conv_s22_addr_p1];
    end

    // These are ordinary pipeline registers, intentionally kept outside the
    // RAM processes so each memory still matches a simple synchronous template.
    always_ff @(posedge clk) begin
        if (!rst_n) begin
            input_rep_we_q <= 1'b0;
            input_rep_waddr_q <= 0;
            input_rep_wdata_q <= 8'sd0;
            s11_rep_we_q <= 1'b0;
            s11_rep_waddr_q <= 0;
            s11_rep_wdata_q <= 8'd0;
            s22_rep_we_q <= 1'b0;
            s22_rep_waddr_q <= 0;
            s22_rep_wdata_q <= 8'd0;
        end else begin
            input_rep_we_q <= input_we && (state == ST_IDLE);
            input_rep_waddr_q <= input_addr;
            input_rep_wdata_q <= input_wdata;
            s11_rep_we_q <= s11_we;
            s11_rep_waddr_q <= s11_waddr;
            s11_rep_wdata_q <= s11_wdata;
            s22_rep_we_q <= s22_u8_we;
            s22_rep_waddr_q <= s22_u8_waddr;
            s22_rep_wdata_q <= s22_u8_wdata;
        end
    end

    always_ff @(posedge clk) begin
        if (s31_bits_we) s31_bits[s31_bits_waddr] <= s31_bits_wdata;
        s31_bits_q <= s31_bits[bnn_s31_addr];
    end

    always_ff @(posedge clk) begin
        if (s31_u8_we) s31_u8[s31_u8_waddr] <= s31_u8_wdata;
        s31_u8_head_q <= s31_u8[head_s3_addr];
    end

    always_ff @(posedge clk) begin
        stem_w_q     <= stem_w_i8[conv_stem_w_addr];
        stem_w_q_l1  <= stem_w_i8[conv_stem_w_addr_l1];
        stem_w_q_l2  <= stem_w_i8[conv_stem_w_addr_l2];
        stem_w_q_l3  <= stem_w_i8[conv_stem_w_addr_l3];
        stage1_0_wx8_q <= stage1_0_w_i8x8[conv_stage1_0_w_addr];
        stage1_0_wx8_q_l1 <= stage1_0_w_i8x8[conv_stage1_0_w_addr_l1];
        stage1_0_wx8_q_l2 <= stage1_0_w_i8x8[conv_stage1_0_w_addr_l2];
        stage1_0_wx8_q_l3 <= stage1_0_w_i8x8[conv_stage1_0_w_addr_l3];
        stage1_1_wx8_q <= stage1_1_w_i8x8[conv_stage1_1_w_addr];
        stage1_1_wx8_q_l1 <= stage1_1_w_i8x8[conv_stage1_1_w_addr_l1];
        stage1_1_wx8_q_l2 <= stage1_1_w_i8x8[conv_stage1_1_w_addr_l2];
        stage1_1_wx8_q_l3 <= stage1_1_w_i8x8[conv_stage1_1_w_addr_l3];
        stage2_0_wx8_q <= stage2_0_w_i8x8[conv_stage2_0_w_addr];
        stage2_0_wx8_q_l1 <= stage2_0_w_i8x8[conv_stage2_0_w_addr_l1];
        stage2_0_wx8_q_l2 <= stage2_0_w_i8x8[conv_stage2_0_w_addr_l2];
        stage2_0_wx8_q_l3 <= stage2_0_w_i8x8[conv_stage2_0_w_addr_l3];
        stage3_0_wx8_q <= stage3_0_w_i8x8[conv_stage3_0_w_addr];
        stage3_0_wx8_q_l1 <= stage3_0_w_i8x8[conv_stage3_0_w_addr_l1];
        stage3_0_wx8_q_l2 <= stage3_0_w_i8x8[conv_stage3_0_w_addr_l2];
        stage3_0_wx8_q_l3 <= stage3_0_w_i8x8[conv_stage3_0_w_addr_l3];
        stage2_1_w_q <= stage2_1_w_bits[bnn_stage2_1_w_addr];
        stage2_2_w_q <= stage2_2_w_bits[bnn_stage2_2_w_addr];
        stage3_1_w_q <= stage3_1_w_bits[bnn_stage3_1_w_addr];
        stage2_1_w_q_l1 <= stage2_1_w_bits[bnn_stage2_1_w_addr_l1];
        stage2_2_w_q_l1 <= stage2_2_w_bits[bnn_stage2_2_w_addr_l1];
        stage3_1_w_q_l1 <= stage3_1_w_bits[bnn_stage3_1_w_addr_l1];
        stage2_1_w_q_l2 <= stage2_1_w_bits[bnn_stage2_1_w_addr_l2];
        stage2_2_w_q_l2 <= stage2_2_w_bits[bnn_stage2_2_w_addr_l2];
        stage3_1_w_q_l2 <= stage3_1_w_bits[bnn_stage3_1_w_addr_l2];
        stage2_1_w_q_l3 <= stage2_1_w_bits[bnn_stage2_1_w_addr_l3];
        stage2_2_w_q_l3 <= stage2_2_w_bits[bnn_stage2_2_w_addr_l3];
        stage3_1_w_q_l3 <= stage3_1_w_bits[bnn_stage3_1_w_addr_l3];
        conv_mac_valid_q <= conv_read_valid_now;
        conv_mac_valid_p1_q <= conv_read_valid_p1_now;
        bnn_valid_q <= bnn_read_valid_now;
    end

    // Legacy helper functions kept as stubs to avoid accidental asynchronous
    // reads from large memories during Vivado synthesis. The actual datapath
    // now uses the synchronous BRAM/ROM ports declared above.
    function automatic logic [7:0] get_u8_act(input int layer, input int h, input int w, input int c);
        get_u8_act = 8'd0;
    endfunction

    function automatic logic signed [7:0] get_conv_w(input int layer, input int o, input int y, input int x, input int c);
        get_conv_w = 8'sd0;
    endfunction

    function automatic logic signed [31:0] get_conv_mul(input int layer, input int o);
        case (layer)
            L_STEM: get_conv_mul = stem_rq_mul[o];
            L_S10:  get_conv_mul = stage1_0_rq_mul[o];
            L_S11:  get_conv_mul = stage1_1_rq_mul[o];
            L_S20:  get_conv_mul = stage2_0_rq_mul[o];
            L_S30:  get_conv_mul = stage3_0_rq_mul[o];
            default: get_conv_mul = 32'sd0;
        endcase
    endfunction

    function automatic logic signed [63:0] get_conv_bias(input int layer, input int o);
        case (layer)
            L_STEM: get_conv_bias = stem_rq_bias[o];
            L_S10:  get_conv_bias = stage1_0_rq_bias[o];
            L_S11:  get_conv_bias = stage1_1_rq_bias[o];
            L_S20:  get_conv_bias = stage2_0_rq_bias[o];
            L_S30:  get_conv_bias = stage3_0_rq_bias[o];
            default: get_conv_bias = 64'sd0;
        endcase
    endfunction

    function automatic logic signed [31:0] round_shift_right_i64(input logic signed [63:0] v, input int shift);
        logic signed [63:0] off;
        logic signed [63:0] tmp;
        begin
            if (shift <= 0) begin
                round_shift_right_i64 = v <<< (-shift);
            end else begin
                off = 64'sd1 <<< (shift - 1);
                if (v >= 0) begin
                    tmp = (v + off) >>> shift;
                    round_shift_right_i64 = tmp[31:0];
                end else begin
                    tmp = -(((-v) + off) >>> shift);
                    round_shift_right_i64 = tmp[31:0];
                end
            end
        end
    endfunction

    function automatic logic [7:0] requant_u8(input logic signed [63:0] in_acc, input logic signed [31:0] mul, input logic signed [63:0] bias, input int shift);
        logic signed [63:0] scaled;
        logic signed [31:0] q;
        begin
            scaled = in_acc * mul + bias;
            q = round_shift_right_i64(scaled, shift);
            if (q < 0) requant_u8 = 8'd0;
            else if (q > 255) requant_u8 = 8'd255;
            else requant_u8 = q[7:0];
        end
    endfunction

    function automatic logic signed [7:0] requant_s8_from_u8(input logic [7:0] qin, input logic signed [31:0] mul, input logic signed [63:0] bias, input int shift);
        logic signed [63:0] scaled;
        logic signed [31:0] q;
        begin
            scaled = $signed({1'b0, qin}) * mul + bias;
            q = round_shift_right_i64(scaled, shift);
            if (q < -128) requant_s8_from_u8 = -8'sd128;
            else if (q > 127) requant_s8_from_u8 = 8'sd127;
            else requant_s8_from_u8 = q[7:0];
        end
    endfunction

    function automatic logic [7:0] quantize_head_sum_u8(input logic [31:0] sum, input logic signed [63:0] mul_q30);
        logic signed [63:0] scaled;
        logic signed [31:0] q;
        begin
            scaled = $signed({1'b0, sum}) * mul_q30;
            q = round_shift_right_i64(scaled, 30);
            if (q < 0) quantize_head_sum_u8 = 8'd0;
            else if (q > 255) quantize_head_sum_u8 = 8'd255;
            else quantize_head_sum_u8 = q[7:0];
        end
    endfunction

    function automatic logic signed [31:0] fc_logit_q20(input logic signed [63:0] fcacc, input logic signed [63:0] mul_q30, input logic signed [63:0] bias_q20);
        logic signed [63:0] prod_q30;
        logic signed [31:0] prod_q20;
        logic signed [63:0] total;
        begin
            prod_q30 = fcacc * mul_q30;
            prod_q20 = round_shift_right_i64(prod_q30, 10);
            total = $signed(prod_q20) + bias_q20;
            if (total > 64'sd2147483647) fc_logit_q20 = 32'sh7fffffff;
            else if (total < -64'sd2147483648) fc_logit_q20 = 32'sh80000000;
            else fc_logit_q20 = total[31:0];
        end
    endfunction

    function automatic int popcount64(input logic [63:0] x);
        int n;
        int i;
        begin
            n = 0;
            for (i = 0; i < 64; i = i + 1) begin
                n = n + x[i];
            end
            popcount64 = n;
        end
    endfunction

    function automatic int bnn_h(input int layer);
        case (layer)
            L_S21: bnn_h = S2_H;
            L_S22: bnn_h = S2_H;
            L_S31: bnn_h = S3_H;
            default: bnn_h = 0;
        endcase
    endfunction

    function automatic int bnn_w(input int layer);
        case (layer)
            L_S21: bnn_w = S2_W;
            L_S22: bnn_w = S2_W;
            L_S31: bnn_w = S3_W;
            default: bnn_w = 0;
        endcase
    endfunction

    function automatic int bnn_out_c(input int layer);
        case (layer)
            L_S21: bnn_out_c = 64;
            L_S22: bnn_out_c = 64;
            L_S31: bnn_out_c = 128;
            default: bnn_out_c = 0;
        endcase
    endfunction

    function automatic int bnn_cwords(input int layer);
        case (layer)
            L_S21: bnn_cwords = 1;
            L_S22: bnn_cwords = 1;
            L_S31: bnn_cwords = 2;
            default: bnn_cwords = 0;
        endcase
    endfunction

    function automatic logic [63:0] get_bnn_in_word(input int layer, input int h, input int w, input int word);
        get_bnn_in_word = 64'd0;
    endfunction

    function automatic logic [63:0] get_bnn_weight_word(input int layer, input int o, input int y, input int x, input int word);
        get_bnn_weight_word = 64'd0;
    endfunction

    task automatic launch_conv(input int layer);
        begin
            conv_layer <= layer;
            oh <= 0;
            ow <= 0;
            oc <= 0;
            ky <= 0;
            kx <= 0;
            ic <= 0;
            acc <= 64'sd0;
            acc_l1 <= 64'sd0;
            acc_l2 <= 64'sd0;
            acc_l3 <= 64'sd0;
            acc_p1 <= 64'sd0;
            acc_p1_l1 <= 64'sd0;
            acc_p1_l2 <= 64'sd0;
            acc_p1_l3 <= 64'sd0;
            state <= ST_CONV_INIT;
        end
    endtask

    task automatic launch_bnn(input int layer);
        begin
            bnn_layer <= layer;
            oh <= 0;
            ow <= 0;
            oc <= 0;
            ky <= 0;
            kx <= 0;
            cw <= 0;
            acc <= 64'sd0;
            state <= ST_BNN_INIT;
        end
    endtask

    // Advance the address-generation cursor after issuing one synchronous
    // memory request.  The returned RAM data is consumed on the following
    // clock while this cursor issues the next request.
    task automatic advance_conv_request;
        begin
            if ((conv_layer == L_STEM && ic == 0) ||
                (conv_layer != L_STEM && ic >= conv_in_c(conv_layer) - 8)) begin
                ic <= 0;
                if (kx == 2) begin
                    kx <= 0;
                    if (ky == 2) ky <= 0;
                    else ky <= ky + 1;
                end else kx <= kx + 1;
            end else begin
                ic <= (conv_layer == L_STEM) ? (ic + 1) : (ic + 8);
            end
        end
    endtask

    task automatic advance_bnn_request;
        begin
            if (cw == bnn_cwords(bnn_layer) - 1) begin
                cw <= 0;
                if (kx == 2) begin
                    kx <= 0;
                    if (ky == 2) ky <= 0;
                    else ky <= ky + 1;
                end else kx <= kx + 1;
            end else cw <= cw + 1;
        end
    endtask

    // V17: two output channels consume the same activation word. Non-stem
    // convolutions reduce eight adjacent INT8 input channels per MAC cycle.
    always_comb begin
        logic signed [7:0] conv_w_sel;
        logic signed [7:0] conv_w_sel_l1;
        logic signed [7:0] conv_w_sel_l2;
        logic signed [7:0] conv_w_sel_l3;
        logic [63:0] conv_wx8_sel;
        logic [63:0] conv_wx8_sel_l1;
        logic [63:0] conv_wx8_sel_l2;
        logic [63:0] conv_wx8_sel_l3;
        logic [63:0] conv_act_u8x8_sel;
        logic [63:0] conv_act_u8x8_p1_sel;
        logic signed [31:0] lane_sum;
        logic signed [31:0] lane_sum_l1;
        logic signed [31:0] lane_sum_l2;
        logic signed [31:0] lane_sum_l3;
        logic signed [31:0] lane_sum_p1;
        logic signed [31:0] lane_sum_p1_l1;
        logic signed [31:0] lane_sum_p1_l2;
        logic signed [31:0] lane_sum_p1_l3;
        integer lane;
        conv_ih_calc = oh * conv_stride(conv_layer) + ky - 1;
        conv_iw_calc = ow * conv_stride(conv_layer) + kx - 1;
        conv_iw_p1_calc = (ow + 1) * conv_stride(conv_layer) + kx - 1;
        conv_w_sel = 8'sd0; conv_w_sel_l1 = 8'sd0;
        conv_w_sel_l2 = 8'sd0; conv_w_sel_l3 = 8'sd0;
        conv_wx8_sel = 64'd0; conv_wx8_sel_l1 = 64'd0;
        conv_wx8_sel_l2 = 64'd0; conv_wx8_sel_l3 = 64'd0;
        conv_act_u8x8_sel = 64'd0;
        conv_act_u8x8_p1_sel = 64'd0;
        lane_sum = 32'sd0; lane_sum_l1 = 32'sd0;
        lane_sum_l2 = 32'sd0; lane_sum_l3 = 32'sd0;
        lane_sum_p1 = 32'sd0; lane_sum_p1_l1 = 32'sd0;
        lane_sum_p1_l2 = 32'sd0; lane_sum_p1_l3 = 32'sd0;
        conv_mac_term = 32'sd0; conv_mac_term_l1 = 32'sd0;
        conv_mac_term_l2 = 32'sd0; conv_mac_term_l3 = 32'sd0;
        conv_mac_term_p1 = 32'sd0; conv_mac_term_p1_l1 = 32'sd0;
        conv_mac_term_p1_l2 = 32'sd0; conv_mac_term_p1_l3 = 32'sd0;
        case (conv_layer)
            L_STEM: begin conv_w_sel = stem_w_q; conv_w_sel_l1 = stem_w_q_l1; conv_w_sel_l2 = stem_w_q_l2; conv_w_sel_l3 = stem_w_q_l3; end
            L_S10:  begin conv_wx8_sel = stage1_0_wx8_q; conv_wx8_sel_l1 = stage1_0_wx8_q_l1; conv_wx8_sel_l2 = stage1_0_wx8_q_l2; conv_wx8_sel_l3 = stage1_0_wx8_q_l3; conv_act_u8x8_sel = stem_u8x8_q; end
            L_S11:  begin conv_wx8_sel = stage1_1_wx8_q; conv_wx8_sel_l1 = stage1_1_wx8_q_l1; conv_wx8_sel_l2 = stage1_1_wx8_q_l2; conv_wx8_sel_l3 = stage1_1_wx8_q_l3; conv_act_u8x8_sel = s10_u8x8_q; end
            L_S20:  begin conv_wx8_sel = stage2_0_wx8_q; conv_wx8_sel_l1 = stage2_0_wx8_q_l1; conv_wx8_sel_l2 = stage2_0_wx8_q_l2; conv_wx8_sel_l3 = stage2_0_wx8_q_l3; conv_act_u8x8_sel = s11_u8x8_q; conv_act_u8x8_p1_sel = s11_u8x8_p1_q; end
            L_S30:  begin conv_wx8_sel = stage3_0_wx8_q; conv_wx8_sel_l1 = stage3_0_wx8_q_l1; conv_wx8_sel_l2 = stage3_0_wx8_q_l2; conv_wx8_sel_l3 = stage3_0_wx8_q_l3; conv_act_u8x8_sel = s22_u8x8_q; conv_act_u8x8_p1_sel = s22_u8x8_p1_q; end
            default: begin end
        endcase
        if (conv_mac_valid_q) begin
            if (conv_layer == L_STEM) begin
                conv_mac_term = $signed(input_i8_q) * $signed(conv_w_sel);
                conv_mac_term_l1 = $signed(input_i8_q) * $signed(conv_w_sel_l1);
                conv_mac_term_l2 = $signed(input_i8_q) * $signed(conv_w_sel_l2);
                conv_mac_term_l3 = $signed(input_i8_q) * $signed(conv_w_sel_l3);
            end else begin
                for (lane = 0; lane < 8; lane = lane + 1) begin
                    lane_sum = lane_sum +
                        $signed({1'b0, conv_act_u8x8_sel[lane*8 +: 8]}) *
                        $signed(conv_wx8_sel[lane*8 +: 8]);
                    lane_sum_l1 = lane_sum_l1 +
                        $signed({1'b0, conv_act_u8x8_sel[lane*8 +: 8]}) *
                        $signed(conv_wx8_sel_l1[lane*8 +: 8]);
                    lane_sum_l2 = lane_sum_l2 +
                        $signed({1'b0, conv_act_u8x8_sel[lane*8 +: 8]}) *
                        $signed(conv_wx8_sel_l2[lane*8 +: 8]);
                    lane_sum_l3 = lane_sum_l3 +
                        $signed({1'b0, conv_act_u8x8_sel[lane*8 +: 8]}) *
                        $signed(conv_wx8_sel_l3[lane*8 +: 8]);
                end
                conv_mac_term = lane_sum;
                conv_mac_term_l1 = lane_sum_l1;
                conv_mac_term_l2 = lane_sum_l2;
                conv_mac_term_l3 = lane_sum_l3;
            end
        end
        if (conv_mac_valid_p1_q && (conv_layer == L_STEM)) begin
            conv_mac_term_p1 = $signed(input_i8_p1_q) * $signed(conv_w_sel);
            conv_mac_term_p1_l1 = $signed(input_i8_p1_q) * $signed(conv_w_sel_l1);
            conv_mac_term_p1_l2 = $signed(input_i8_p1_q) * $signed(conv_w_sel_l2);
            conv_mac_term_p1_l3 = $signed(input_i8_p1_q) * $signed(conv_w_sel_l3);
        end else if (conv_mac_valid_p1_q && ((conv_layer == L_S20) || (conv_layer == L_S30))) begin
            for (lane = 0; lane < 8; lane = lane + 1) begin
                lane_sum_p1 = lane_sum_p1 +
                    $signed({1'b0, conv_act_u8x8_p1_sel[lane*8 +: 8]}) *
                    $signed(conv_wx8_sel[lane*8 +: 8]);
                lane_sum_p1_l1 = lane_sum_p1_l1 +
                    $signed({1'b0, conv_act_u8x8_p1_sel[lane*8 +: 8]}) *
                    $signed(conv_wx8_sel_l1[lane*8 +: 8]);
                lane_sum_p1_l2 = lane_sum_p1_l2 +
                    $signed({1'b0, conv_act_u8x8_p1_sel[lane*8 +: 8]}) *
                    $signed(conv_wx8_sel_l2[lane*8 +: 8]);
                lane_sum_p1_l3 = lane_sum_p1_l3 +
                    $signed({1'b0, conv_act_u8x8_p1_sel[lane*8 +: 8]}) *
                    $signed(conv_wx8_sel_l3[lane*8 +: 8]);
            end
            conv_mac_term_p1 = lane_sum_p1;
            conv_mac_term_p1_l1 = lane_sum_p1_l1;
            conv_mac_term_p1_l2 = lane_sum_p1_l2;
            conv_mac_term_p1_l3 = lane_sum_p1_l3;
        end
    end

    always_comb begin
        logic [63:0] bnn_in_sel;
        logic [63:0] bnn_w_sel;
        logic [63:0] bnn_w_sel_l1;
        logic [63:0] bnn_w_sel_l2;
        logic [63:0] bnn_w_sel_l3;
        bnn_valid = 1'b0;
        bnn_mac_term = 32'sd0;
        bnn_mac_term_l1 = 32'sd0;
        bnn_mac_term_l2 = 32'sd0;
        bnn_mac_term_l3 = 32'sd0;
        bnn_ih_calc = oh + ky - 1;
        bnn_iw_calc = ow + kx - 1;
        bnn_in_sel = 64'd0;
        bnn_w_sel = 64'd0;
        bnn_w_sel_l1 = 64'd0;
        bnn_w_sel_l2 = 64'd0;
        bnn_w_sel_l3 = 64'd0;

        case (bnn_layer)
            L_S21: begin bnn_in_sel = s21_bits_q; bnn_w_sel = stage2_1_w_q; bnn_w_sel_l1 = stage2_1_w_q_l1; bnn_w_sel_l2 = stage2_1_w_q_l2; bnn_w_sel_l3 = stage2_1_w_q_l3; end
            L_S22: begin bnn_in_sel = s22_bits_q; bnn_w_sel = stage2_2_w_q; bnn_w_sel_l1 = stage2_2_w_q_l1; bnn_w_sel_l2 = stage2_2_w_q_l2; bnn_w_sel_l3 = stage2_2_w_q_l3; end
            L_S31: begin bnn_in_sel = s31_bits_q; bnn_w_sel = stage3_1_w_q; bnn_w_sel_l1 = stage3_1_w_q_l1; bnn_w_sel_l2 = stage3_1_w_q_l2; bnn_w_sel_l3 = stage3_1_w_q_l3; end
            default: begin end
        endcase

        if (bnn_valid_q) begin
            logic [63:0] same_bits;
            logic [63:0] same_bits_l1;
            logic [63:0] same_bits_l2;
            logic [63:0] same_bits_l3;
            int pc;
            int pc_l1;
            int pc_l2;
            int pc_l3;
            same_bits = ~(bnn_in_sel ^ bnn_w_sel);
            same_bits_l1 = ~(bnn_in_sel ^ bnn_w_sel_l1);
            same_bits_l2 = ~(bnn_in_sel ^ bnn_w_sel_l2);
            same_bits_l3 = ~(bnn_in_sel ^ bnn_w_sel_l3);
            pc = popcount64(same_bits);
            pc_l1 = popcount64(same_bits_l1);
            pc_l2 = popcount64(same_bits_l2);
            pc_l3 = popcount64(same_bits_l3);
            bnn_mac_term = 32'sd2 * pc - 32'sd64;
            bnn_mac_term_l1 = 32'sd2 * pc_l1 - 32'sd64;
            bnn_mac_term_l2 = 32'sd2 * pc_l2 - 32'sd64;
            bnn_mac_term_l3 = 32'sd2 * pc_l3 - 32'sd64;
            bnn_valid = 1'b1;
        end
    end

    // FPGA V8: use a synchronous active-low reset for the inference FSM/counters.
    // These counters directly form BRAM address signals. A synchronous reset avoids
    // Vivado DRC REQP-1840 on RAMB18/RAMB36 address/control inputs. The datapath,
    // quantization, BNN layers, weights and inference order are unchanged.
    always_ff @(posedge clk) begin
        if (!rst_n) begin
            state <= ST_IDLE;
            busy <= 1'b0;
            done <= 1'b0;
            class_id <= 1'b0;
            logit0_q20 <= 32'sd0;
            logit1_q20 <= 32'sd0;
            conv_layer <= L_STEM;
            bnn_layer <= L_S21;
            oh <= 0; ow <= 0; oc <= 0; ky <= 0; kx <= 0; ic <= 0; cw <= 0;
            conv_term_count <= 0; bnn_term_count <= 0;
            acc <= 64'sd0;
            acc_l1 <= 64'sd0;
            acc_l2 <= 64'sd0;
            acc_l3 <= 64'sd0;
            acc_p1 <= 64'sd0;
            acc_p1_l1 <= 64'sd0;
            acc_p1_l2 <= 64'sd0;
            acc_p1_l3 <= 64'sd0;
            head_c <= 0; head_h <= 0; head_w <= 0; head_ph <= 0; head_pw <= 0; head_i <= 0;
            head_sum <= 32'd0;
            pack_word <= 64'd0;
            pack_word_p1 <= 64'd0;
            conv_quant_valid_q <= 1'b0;
            conv_quant_data_q <= 8'd0;
            conv_quant_oc_q <= 0;
            conv_quant_layer_q <= L_STEM;
            conv_quant_pixel1_q <= 1'b0;
            conv_rq_mul_q0 <= 32'sd0;
            conv_rq_mul_q1 <= 32'sd0;
            conv_rq_mul_q2 <= 32'sd0;
            conv_rq_mul_q3 <= 32'sd0;
            conv_rq_bias_q0 <= 64'sd0;
            conv_rq_bias_q1 <= 64'sd0;
            conv_rq_bias_q2 <= 64'sd0;
            conv_rq_bias_q3 <= 64'sd0;
            bnn_quant_valid_q <= 1'b0;
            bnn_quant_data_q <= 8'd0;
            bnn_quant_oc_q <= 0;
            bnn_quant_layer_q <= L_S22;
            fc_oc <= 0; fc_i <= 0; fc_acc <= 64'sd0;
        end else begin
            conv_quant_valid_q <= 1'b0;
            bnn_quant_valid_q <= 1'b0;
            case (state)
                ST_IDLE: begin
                    done <= 1'b0;
                    busy <= 1'b0;
                    // input_i8 write is handled by the dedicated synchronous RAM port.
                    if (start) begin
                        busy <= 1'b1;
                        launch_conv(L_STEM);
                    end
                end

                ST_CONV_INIT: begin
                    // These values remain constant for the complete 3x3xC
                    // reduction and both spatial lanes of this PE4 group.
                    conv_rq_mul_q0 <= get_conv_mul(conv_layer, oc);
                    conv_rq_mul_q1 <= get_conv_mul(conv_layer, oc + 1);
                    conv_rq_mul_q2 <= get_conv_mul(conv_layer, oc + 2);
                    conv_rq_mul_q3 <= get_conv_mul(conv_layer, oc + 3);
                    conv_rq_bias_q0 <= get_conv_bias(conv_layer, oc);
                    conv_rq_bias_q1 <= get_conv_bias(conv_layer, oc + 1);
                    conv_rq_bias_q2 <= get_conv_bias(conv_layer, oc + 2);
                    conv_rq_bias_q3 <= get_conv_bias(conv_layer, oc + 3);
                    acc <= 64'sd0;
                    acc_l1 <= 64'sd0;
                    acc_l2 <= 64'sd0;
                    acc_l3 <= 64'sd0;
                    acc_p1 <= 64'sd0;
                    acc_p1_l1 <= 64'sd0;
                    acc_p1_l2 <= 64'sd0;
                    acc_p1_l3 <= 64'sd0;
                    ky <= 0;
                    kx <= 0;
                    ic <= 0;
                    conv_term_count <= 0;
                    state <= ST_CONV_READ;
                end

                ST_CONV_READ: begin
                    // Prime the synchronous RAM pipeline with request 0, then
                    // point the address generator at request 1.
                    advance_conv_request();
                    state <= ST_CONV_MAC;
                end

                ST_CONV_MAC: begin
                    acc <= acc + $signed(conv_mac_term);
                    acc_l1 <= acc_l1 + $signed(conv_mac_term_l1);
                    acc_l2 <= acc_l2 + $signed(conv_mac_term_l2);
                    acc_l3 <= acc_l3 + $signed(conv_mac_term_l3);
                    acc_p1 <= acc_p1 + $signed(conv_mac_term_p1);
                    acc_p1_l1 <= acc_p1_l1 + $signed(conv_mac_term_p1_l1);
                    acc_p1_l2 <= acc_p1_l2 + $signed(conv_mac_term_p1_l2);
                    acc_p1_l3 <= acc_p1_l3 + $signed(conv_mac_term_p1_l3);
                    if (conv_term_count == (9 * ((conv_layer == L_STEM) ? 1 : (conv_in_c(conv_layer) >> 3))) - 1) begin
                        conv_term_count <= 0;
                        ky <= 0; kx <= 0; ic <= 0;
                        state <= ST_CONV_STORE;
                    end else begin
                        conv_term_count <= conv_term_count + 1;
                        advance_conv_request();
                        state <= ST_CONV_MAC;
                    end
                end

                ST_CONV_STORE: begin
                    if (conv_layer == L_STEM || conv_layer == L_S10 || conv_layer == L_S11) begin
                        conv_quant_valid_q <= 1'b1;
                        conv_quant_data_q <= requant_u8(conv_store_acc, conv_rq_mul_q0, conv_rq_bias_q0, 30);
                        conv_quant_oc_q <= conv_store_oc;
                        conv_quant_layer_q <= conv_layer;
                        conv_quant_pixel1_q <= 1'b0;
                    end
                    if (conv_layer == L_S20 || conv_layer == L_S30) pack_word <= conv_pack_word_next;
                    if (conv_layer == L_S20 || conv_layer == L_S30) pack_word_p1 <= conv_pack_word_p1_next;
                    state <= ST_CONV_STORE_L1;
                end

                ST_CONV_STORE_L1: begin
                    if (conv_layer == L_STEM || conv_layer == L_S10 || conv_layer == L_S11) begin
                        conv_quant_valid_q <= 1'b1;
                        conv_quant_data_q <= requant_u8(conv_store_acc, conv_rq_mul_q1, conv_rq_bias_q1, 30);
                        conv_quant_oc_q <= conv_store_oc;
                        conv_quant_layer_q <= conv_layer;
                        conv_quant_pixel1_q <= 1'b0;
                    end
                    if (conv_layer == L_S20 || conv_layer == L_S30) pack_word <= conv_pack_word_next;
                    if (conv_layer == L_S20 || conv_layer == L_S30) pack_word_p1 <= conv_pack_word_p1_next;
                    state <= ST_CONV_STORE_L2;
                end

                ST_CONV_STORE_L2: begin
                    if (conv_layer == L_STEM || conv_layer == L_S10 || conv_layer == L_S11) begin
                        conv_quant_valid_q <= 1'b1;
                        conv_quant_data_q <= requant_u8(conv_store_acc, conv_rq_mul_q2, conv_rq_bias_q2, 30);
                        conv_quant_oc_q <= conv_store_oc;
                        conv_quant_layer_q <= conv_layer;
                        conv_quant_pixel1_q <= 1'b0;
                    end
                    pack_word <= conv_pack_word_next;
                    if (conv_layer == L_S20 || conv_layer == L_S30) pack_word_p1 <= conv_pack_word_p1_next;
                    state <= ST_CONV_STORE_L3;
                end

                ST_CONV_STORE_L3: begin
                    if (conv_layer == L_STEM || conv_layer == L_S10 || conv_layer == L_S11) begin
                        conv_quant_valid_q <= 1'b1;
                        conv_quant_data_q <= requant_u8(conv_store_acc, conv_rq_mul_q3, conv_rq_bias_q3, 30);
                        conv_quant_oc_q <= conv_store_oc;
                        conv_quant_layer_q <= conv_layer;
                        conv_quant_pixel1_q <= 1'b0;
                    end
                    pack_word <= conv_pack_word_next;
                    if (conv_layer == L_S20 || conv_layer == L_S30) begin
                        pack_word_p1 <= conv_pack_word_p1_next;
                        state <= ST_CONV_STORE_P1;
                    end else if (conv_layer == L_STEM) begin
                        state <= ST_CONV_P1_STORE;
                    end else begin
                        state <= ST_CONV_STORE_FLUSH;
                    end
                end

                ST_CONV_STORE_P1: begin
                    // The shared output RAM port commits spatial lane 1 after
                    // lane 0. No MAC or threshold work is repeated here.
                    state <= ST_CONV_STORE_FLUSH;
                end

                ST_CONV_P1_STORE: begin
                    conv_quant_valid_q <= 1'b1;
                    conv_quant_data_q <= requant_u8(acc_p1, conv_rq_mul_q0, conv_rq_bias_q0, 30);
                    conv_quant_oc_q <= oc;
                    conv_quant_layer_q <= L_STEM;
                    conv_quant_pixel1_q <= 1'b1;
                    state <= ST_CONV_P1_STORE_L1;
                end

                ST_CONV_P1_STORE_L1: begin
                    conv_quant_valid_q <= 1'b1;
                    conv_quant_data_q <= requant_u8(acc_p1_l1, conv_rq_mul_q1, conv_rq_bias_q1, 30);
                    conv_quant_oc_q <= oc + 1;
                    conv_quant_layer_q <= L_STEM;
                    conv_quant_pixel1_q <= 1'b1;
                    state <= ST_CONV_P1_STORE_L2;
                end

                ST_CONV_P1_STORE_L2: begin
                    conv_quant_valid_q <= 1'b1;
                    conv_quant_data_q <= requant_u8(acc_p1_l2, conv_rq_mul_q2, conv_rq_bias_q2, 30);
                    conv_quant_oc_q <= oc + 2;
                    conv_quant_layer_q <= L_STEM;
                    conv_quant_pixel1_q <= 1'b1;
                    state <= ST_CONV_P1_STORE_L3;
                end

                ST_CONV_P1_STORE_L3: begin
                    conv_quant_valid_q <= 1'b1;
                    conv_quant_data_q <= requant_u8(acc_p1_l3, conv_rq_mul_q3, conv_rq_bias_q3, 30);
                    conv_quant_oc_q <= oc + 3;
                    conv_quant_layer_q <= L_STEM;
                    conv_quant_pixel1_q <= 1'b1;
                    state <= ST_CONV_STORE_FLUSH;
                end

                ST_CONV_STORE_FLUSH: begin
                    if ((oh == conv_out_h(conv_layer) - 1) &&
                        (((conv_layer == L_STEM || conv_layer == L_S20 || conv_layer == L_S30) &&
                          (ow + 1 == conv_out_w(conv_layer) - 1)) ||
                         ((conv_layer != L_STEM && conv_layer != L_S20 && conv_layer != L_S30) &&
                          (ow == conv_out_w(conv_layer) - 1))) &&
                        (oc + 3 == conv_out_c(conv_layer) - 1)) begin
                        case (conv_layer)
                            L_STEM: launch_conv(L_S10);
                            L_S10:  launch_conv(L_S11);
                            L_S11:  launch_conv(L_S20);
                            L_S20:  launch_bnn(L_S21);
                            L_S30:  launch_bnn(L_S31);
                            default: state <= ST_DONE;
                        endcase
                    end else begin
                        if (oc + 3 == conv_out_c(conv_layer) - 1) begin
                            oc <= 0;
                            if (((conv_layer == L_STEM || conv_layer == L_S20 || conv_layer == L_S30) &&
                                 (ow + 1 == conv_out_w(conv_layer) - 1)) ||
                                ((conv_layer != L_STEM && conv_layer != L_S20 && conv_layer != L_S30) &&
                                 (ow == conv_out_w(conv_layer) - 1))) begin
                                ow <= 0;
                                oh <= oh + 1;
                            end else begin
                                ow <= ow + ((conv_layer == L_STEM || conv_layer == L_S20 || conv_layer == L_S30) ? 2 : 1);
                            end
                        end else begin
                            oc <= oc + 4;
                        end
                        state <= ST_CONV_INIT;
                    end
                end

                ST_BNN_INIT: begin
                    bnn_acc <= 64'sd0;
                    bnn_acc_l1 <= 64'sd0;
                    bnn_acc_l2 <= 64'sd0;
                    bnn_acc_l3 <= 64'sd0;
                    ky <= 0;
                    kx <= 0;
                    cw <= 0;
                    bnn_term_count <= 0;
                    state <= ST_BNN_READ;
                end

                ST_BNN_READ: begin
                    // Prime request 0; subsequent requests overlap MAC cycles.
                    advance_bnn_request();
                    state <= ST_BNN_MAC;
                end

                ST_BNN_MAC: begin
                    if (bnn_valid) begin
                        bnn_acc <= bnn_acc + $signed(bnn_mac_term);
                        bnn_acc_l1 <= bnn_acc_l1 + $signed(bnn_mac_term_l1);
                        bnn_acc_l2 <= bnn_acc_l2 + $signed(bnn_mac_term_l2);
                        bnn_acc_l3 <= bnn_acc_l3 + $signed(bnn_mac_term_l3);
                    end
                    if (bnn_term_count == (9 * bnn_cwords(bnn_layer)) - 1) begin
                        bnn_term_count <= 0;
                        ky <= 0; kx <= 0; cw <= 0;
                        state <= ST_BNN_STORE;
                    end else begin
                        bnn_term_count <= bnn_term_count + 1;
                        advance_bnn_request();
                        state <= ST_BNN_MAC;
                    end
                end

                ST_BNN_STORE: begin
                    // Data memories are written by the explicit synchronous write ports above.
                    // For the binary stage2_1 output, accumulate one packed 64-bit word in
                    // pack_word and commit it after oc==63.
                    if (bnn_layer == L_S21) begin
                        pack_word <= bnn_pack_word_next;
                    end
                    if (bnn_layer == L_S22 || bnn_layer == L_S31) begin
                        bnn_quant_valid_q <= 1'b1;
                        bnn_quant_data_q <= requant_u8(bnn_store_acc,
                            (bnn_layer == L_S22) ? stage2_2_rq_mul[bnn_store_oc] : stage3_1_rq_mul[bnn_store_oc],
                            (bnn_layer == L_S22) ? stage2_2_rq_bias[bnn_store_oc] : stage3_1_rq_bias[bnn_store_oc], 20);
                        bnn_quant_oc_q <= bnn_store_oc;
                        bnn_quant_layer_q <= bnn_layer;
                    end
                    state <= ST_BNN_STORE_L1;
                end

                ST_BNN_STORE_L1: begin
                    if (bnn_layer == L_S21) begin
                        pack_word <= bnn_pack_word_next;
                    end
                    if (bnn_layer == L_S22 || bnn_layer == L_S31) begin
                        bnn_quant_valid_q <= 1'b1;
                        bnn_quant_data_q <= requant_u8(bnn_store_acc,
                            (bnn_layer == L_S22) ? stage2_2_rq_mul[bnn_store_oc] : stage3_1_rq_mul[bnn_store_oc],
                            (bnn_layer == L_S22) ? stage2_2_rq_bias[bnn_store_oc] : stage3_1_rq_bias[bnn_store_oc], 20);
                        bnn_quant_oc_q <= bnn_store_oc;
                        bnn_quant_layer_q <= bnn_layer;
                    end

                    state <= ST_BNN_STORE_L2;
                end

                ST_BNN_STORE_L2: begin
                    if (bnn_layer == L_S21) begin
                        pack_word <= bnn_pack_word_next;
                    end
                    if (bnn_layer == L_S22 || bnn_layer == L_S31) begin
                        bnn_quant_valid_q <= 1'b1;
                        bnn_quant_data_q <= requant_u8(bnn_store_acc,
                            (bnn_layer == L_S22) ? stage2_2_rq_mul[bnn_store_oc] : stage3_1_rq_mul[bnn_store_oc],
                            (bnn_layer == L_S22) ? stage2_2_rq_bias[bnn_store_oc] : stage3_1_rq_bias[bnn_store_oc], 20);
                        bnn_quant_oc_q <= bnn_store_oc;
                        bnn_quant_layer_q <= bnn_layer;
                    end

                    state <= ST_BNN_STORE_L3;
                end

                ST_BNN_STORE_L3: begin
                    if (bnn_layer == L_S21) begin
                        pack_word <= bnn_pack_word_next;
                    end
                    if (bnn_layer == L_S22 || bnn_layer == L_S31) begin
                        bnn_quant_valid_q <= 1'b1;
                        bnn_quant_data_q <= requant_u8(bnn_store_acc,
                            (bnn_layer == L_S22) ? stage2_2_rq_mul[bnn_store_oc] : stage3_1_rq_mul[bnn_store_oc],
                            (bnn_layer == L_S22) ? stage2_2_rq_bias[bnn_store_oc] : stage3_1_rq_bias[bnn_store_oc], 20);
                        bnn_quant_oc_q <= bnn_store_oc;
                        bnn_quant_layer_q <= bnn_layer;
                    end
                    state <= ST_BNN_STORE_FLUSH;
                end

                ST_BNN_STORE_FLUSH: begin
                    if ((oh == bnn_h(bnn_layer) - 1) && (ow == bnn_w(bnn_layer) - 1) && (oc + 3 == bnn_out_c(bnn_layer) - 1)) begin
                        case (bnn_layer)
                            L_S21: launch_bnn(L_S22);
                            L_S22: launch_conv(L_S30);
                            L_S31: state <= ST_HEAD_S2_INIT;
                            default: state <= ST_DONE;
                        endcase
                    end else begin
                        if (oc + 3 == bnn_out_c(bnn_layer) - 1) begin
                            oc <= 0;
                            if (ow == bnn_w(bnn_layer) - 1) begin
                                ow <= 0;
                                oh <= oh + 1;
                            end else begin
                                ow <= ow + 1;
                            end
                        end else begin
                            oc <= oc + 4;
                        end
                        state <= ST_BNN_INIT;
                    end
                end

                ST_HEAD_S2_INIT: begin
                    head_c <= 0;
                    head_h <= 0;
                    head_w <= 0;
                    head_sum <= 32'd0;
                    state <= ST_HEAD_S2_SUM;
                end

                ST_HEAD_S2_SUM: begin
                    // Request one synchronous read from s22_u8.
                    state <= ST_HEAD_S2_ACC;
                end

                ST_HEAD_S2_ACC: begin
                    head_sum <= head_sum + s22_u8x8_q[(head_c & 7)*8 +: 8];
                    if ((head_h == S2_H - 1) && (head_w == S2_W - 1)) begin
                        state <= ST_HEAD_S2_STORE;
                    end else begin
                        if (head_w == S2_W - 1) begin
                            head_w <= 0;
                            head_h <= head_h + 1;
                        end else begin
                            head_w <= head_w + 1;
                        end
                        state <= ST_HEAD_S2_SUM;
                    end
                end

                ST_HEAD_S2_STORE: begin
                    head_feat_q[head_c] <= quantize_head_sum_u8(head_sum, head_sum_mul_q30[0]);
                    if (head_c == 63) begin
                        state <= ST_HEAD_S3G_INIT;
                    end else begin
                        head_c <= head_c + 1;
                        head_h <= 0;
                        head_w <= 0;
                        head_sum <= 32'd0;
                        state <= ST_HEAD_S2_SUM;
                    end
                end

                ST_HEAD_S3G_INIT: begin
                    head_c <= 0;
                    head_h <= 0;
                    head_w <= 0;
                    head_sum <= 32'd0;
                    state <= ST_HEAD_S3G_SUM;
                end

                ST_HEAD_S3G_SUM: begin
                    // Request one synchronous read from s31_u8.
                    state <= ST_HEAD_S3G_ACC;
                end

                ST_HEAD_S3G_ACC: begin
                    head_sum <= head_sum + s31_u8_head_q;
                    if ((head_h == S3_H - 1) && (head_w == S3_W - 1)) begin
                        state <= ST_HEAD_S3G_STORE;
                    end else begin
                        if (head_w == S3_W - 1) begin
                            head_w <= 0;
                            head_h <= head_h + 1;
                        end else begin
                            head_w <= head_w + 1;
                        end
                        state <= ST_HEAD_S3G_SUM;
                    end
                end

                ST_HEAD_S3G_STORE: begin
                    head_feat_q[64 + head_c] <= quantize_head_sum_u8(head_sum, head_sum_mul_q30[1]);
                    if (head_c == 127) begin
                        state <= ST_HEAD_S3P_INIT;
                    end else begin
                        head_c <= head_c + 1;
                        head_h <= 0;
                        head_w <= 0;
                        head_sum <= 32'd0;
                        state <= ST_HEAD_S3G_SUM;
                    end
                end

                ST_HEAD_S3P_INIT: begin
                    head_c <= 0;
                    head_ph <= 0;
                    head_pw <= 0;
                    head_h <= 0;
                    head_w <= 0;
                    head_sum <= 32'd0;
                    state <= ST_HEAD_S3P_SUM;
                end

                ST_HEAD_S3P_SUM: begin
                    // Request one synchronous read from s31_u8.
                    state <= ST_HEAD_S3P_ACC;
                end

                ST_HEAD_S3P_ACC: begin
                    head_sum <= head_sum + s31_u8_head_q;
                    if ((head_h == 7) && (head_w == 7)) begin
                        state <= ST_HEAD_S3P_STORE;
                    end else begin
                        if (head_w == 7) begin
                            head_w <= 0;
                            head_h <= head_h + 1;
                        end else begin
                            head_w <= head_w + 1;
                        end
                        state <= ST_HEAD_S3P_SUM;
                    end
                end

                ST_HEAD_S3P_STORE: begin
                    head_feat_q[64 + 128 + head_c * 4 + head_ph * 2 + head_pw] <= quantize_head_sum_u8(head_sum, head_sum_mul_q30[2]);
                    if ((head_c == 127) && (head_ph == 1) && (head_pw == 1)) begin
                        head_i <= 0;
                        state <= ST_HEAD_NORM;
                    end else begin
                        if (head_pw == 1) begin
                            head_pw <= 0;
                            if (head_ph == 1) begin
                                head_ph <= 0;
                                head_c <= head_c + 1;
                            end else begin
                                head_ph <= head_ph + 1;
                            end
                        end else begin
                            head_pw <= head_pw + 1;
                        end
                        head_h <= 0;
                        head_w <= 0;
                        head_sum <= 32'd0;
                        state <= ST_HEAD_S3P_SUM;
                    end
                end

                ST_HEAD_NORM: begin
                    head_norm_q[head_i] <= requant_s8_from_u8(head_feat_q[head_i], head_norm_rq_mul[head_i], head_norm_rq_bias[head_i], 20);
                    if (head_i == HEAD_FEATURES - 1) begin
                        state <= ST_FC_INIT;
                    end else begin
                        head_i <= head_i + 1;
                    end
                end

                ST_FC_INIT: begin
                    fc_oc <= 0;
                    fc_i <= 0;
                    fc_acc <= 64'sd0;
                    state <= ST_FC_MAC;
                end

                ST_FC_MAC: begin
                    fc_acc <= fc_acc + $signed(head_norm_q[fc_i]) * $signed(head_fc_w_i8[fc_oc * HEAD_FEATURES + fc_i]);
                    if (fc_i == HEAD_FEATURES - 1) begin
                        state <= ST_FC_STORE;
                    end else begin
                        fc_i <= fc_i + 1;
                    end
                end

                ST_FC_STORE: begin
                    if (fc_oc == 0) begin
                        logit0_q20 <= fc_logit_q20(fc_acc, head_fc_out_mul_q30[0], head_fc_out_bias_q20[0]);
                        fc_oc <= 1;
                        fc_i <= 0;
                        fc_acc <= 64'sd0;
                        state <= ST_FC_MAC;
                    end else begin
                        logit1_q20 <= fc_logit_q20(fc_acc, head_fc_out_mul_q30[1], head_fc_out_bias_q20[1]);
                        class_id <= (fc_logit_q20(fc_acc, head_fc_out_mul_q30[1], head_fc_out_bias_q20[1]) >= logit0_q20) ? 1'b1 : 1'b0;
                        state <= ST_DONE;
                    end
                end

                ST_DONE: begin
                    busy <= 1'b0;
                    done <= 1'b1;
                    if (!start) begin
                        state <= ST_IDLE;
                    end
                end

                default: begin
                    state <= ST_IDLE;
                    busy <= 1'b0;
                    done <= 1'b0;
                end
            endcase
        end
    end
endmodule






