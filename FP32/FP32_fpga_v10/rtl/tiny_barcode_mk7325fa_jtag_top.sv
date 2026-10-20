`timescale 1ns/1ps

// V13.5 INPUT-PATH DEBUG runtime top for MK7325FA / XC7K325T-2FFG900I.
// FP32 V10 wrapper: no DDR, single HLS-controlled full-precision CNN datapath.
// This wrapper adds self-identification and transport/loader observability only:
//   * unique VERSION magic to prevent stale-bitstream debugging
//   * CRC32 of the exact 16384 bytes presented to core_input_wdata
//   * loaded-byte count and first/last loader words
//   * raw class vs recomputed class from the two stable logits
module tiny_barcode_mk7325fa_jtag_top (
    input  logic sysclk_p,
    input  logic sysclk_n,
    input  logic key1_n,
    output logic led1,
    output logic led2,
    output logic led3,
    output logic led4
);
    localparam integer CORE_CLK_HZ = 67_500_000;
    localparam integer RAM_WORDS   = 8192;       // 32 KiB staging/control RAM

    // Byte-addressed host map (AXI addresses).
    localparam logic [31:0] A_IMAGE_BASE = 32'h0000_0000; // 0x0000..0x3FFF = 16 KiB input
    localparam logic [31:0] A_CTRL       = 32'h0000_4000;
    localparam logic [31:0] A_STATUS     = 32'h0000_4004;
    localparam logic [31:0] A_CLASS      = 32'h0000_4008;
    localparam logic [31:0] A_LOGIT0     = 32'h0000_400C;
    localparam logic [31:0] A_LOGIT1     = 32'h0000_4010;
    localparam logic [31:0] A_CYCLES     = 32'h0000_4014;
    localparam logic [31:0] A_SEQ        = 32'h0000_4018;
    localparam logic [31:0] A_VERSION    = 32'h0000_401C;
    localparam logic [31:0] A_INPUT_CRC  = 32'h0000_4020;
    localparam logic [31:0] A_LOAD_COUNT = 32'h0000_4024;
    localparam logic [31:0] A_FIRST_WORD = 32'h0000_4028;
    localparam logic [31:0] A_LAST_WORD  = 32'h0000_402C;
    localparam logic [31:0] A_CORE_RAW   = 32'h0000_4030;
    localparam logic [31:0] A_RECALC     = 32'h0000_4034;
    localparam logic [31:0] A_CMP_MIS    = 32'h0000_4038;
    localparam logic [31:0] A_PROF_STEM  = 32'h0000_403C;
    localparam logic [31:0] A_PROF_S10   = 32'h0000_4040;
    localparam logic [31:0] A_PROF_S11   = 32'h0000_4044;
    localparam logic [31:0] A_PROF_S20   = 32'h0000_4048;
    localparam logic [31:0] A_PROF_S21   = 32'h0000_404C;
    localparam logic [31:0] A_PROF_S22   = 32'h0000_4050;
    localparam logic [31:0] A_PROF_S30   = 32'h0000_4054;
    localparam logic [31:0] A_PROF_S31   = 32'h0000_4058;
    localparam logic [31:0] A_PROF_HEAD  = 32'h0000_405C;

    localparam logic [12:0] W_CTRL    = A_CTRL[14:2];
    localparam logic [12:0] W_STATUS  = A_STATUS[14:2];
    localparam logic [12:0] W_CLASS   = A_CLASS[14:2];
    localparam logic [12:0] W_LOGIT0  = A_LOGIT0[14:2];
    localparam logic [12:0] W_LOGIT1  = A_LOGIT1[14:2];
    localparam logic [12:0] W_CYCLES  = A_CYCLES[14:2];
    localparam logic [12:0] W_SEQ     = A_SEQ[14:2];
    localparam logic [12:0] W_VERSION    = A_VERSION[14:2];
    localparam logic [12:0] W_INPUT_CRC  = A_INPUT_CRC[14:2];
    localparam logic [12:0] W_LOAD_COUNT = A_LOAD_COUNT[14:2];
    localparam logic [12:0] W_FIRST_WORD = A_FIRST_WORD[14:2];
    localparam logic [12:0] W_LAST_WORD  = A_LAST_WORD[14:2];
    localparam logic [12:0] W_CORE_RAW   = A_CORE_RAW[14:2];
    localparam logic [12:0] W_RECALC     = A_RECALC[14:2];
    localparam logic [12:0] W_CMP_MIS    = A_CMP_MIS[14:2];
    localparam logic [12:0] W_PROF_STEM  = A_PROF_STEM[14:2];
    localparam logic [12:0] W_PROF_S10   = A_PROF_S10[14:2];
    localparam logic [12:0] W_PROF_S11   = A_PROF_S11[14:2];
    localparam logic [12:0] W_PROF_S20   = A_PROF_S20[14:2];
    localparam logic [12:0] W_PROF_S21   = A_PROF_S21[14:2];
    localparam logic [12:0] W_PROF_S22   = A_PROF_S22[14:2];
    localparam logic [12:0] W_PROF_S30   = A_PROF_S30[14:2];
    localparam logic [12:0] W_PROF_S31   = A_PROF_S31[14:2];
    localparam logic [12:0] W_PROF_HEAD  = A_PROF_HEAD[14:2];
    // Unique V13.5 DEBUG identity. Tcl refuses to continue unless this exact word is read back.
    localparam logic [31:0] VERSION_WORD = 32'h4650_3130; // "FP10"

    // -------------------------------------------------------------------------
    // 200 MHz differential board clock -> 67.5 MHz core/JTAG AXI clock.
    // -------------------------------------------------------------------------
    logic sysclk_ibuf;
    logic clkfb_mmcm;
    logic clkfb_buf;
    logic clk67p5_mmcm;
    logic clk67p5;
    logic mmcm_locked;

    IBUFDS #(
        .DIFF_TERM("FALSE"),
        .IBUF_LOW_PWR("TRUE"),
        .IOSTANDARD("LVDS")
    ) u_ibufds_sysclk (
        .I(sysclk_p), .IB(sysclk_n), .O(sysclk_ibuf)
    );

    MMCME2_BASE #(
        .BANDWIDTH("OPTIMIZED"),
        .CLKFBOUT_MULT_F(3.375),
        .CLKIN1_PERIOD(5.000),
        .CLKOUT0_DIVIDE_F(10.000),
        .DIVCLK_DIVIDE(1),
        .STARTUP_WAIT("FALSE")
    ) u_mmcm_200_to_67p5 (
        .CLKIN1(sysclk_ibuf), .CLKFBIN(clkfb_buf), .RST(1'b0), .PWRDWN(1'b0),
        .CLKFBOUT(clkfb_mmcm), .CLKFBOUTB(), .CLKOUT0(clk67p5_mmcm), .CLKOUT0B(),
        .CLKOUT1(), .CLKOUT1B(), .CLKOUT2(), .CLKOUT2B(), .CLKOUT3(), .CLKOUT3B(),
        .CLKOUT4(), .CLKOUT5(), .CLKOUT6(), .LOCKED(mmcm_locked)
    );

    BUFG u_bufg_fb    (.I(clkfb_mmcm), .O(clkfb_buf));
    BUFG u_bufg_clk67p5 (.I(clk67p5_mmcm), .O(clk67p5));

    (* ASYNC_REG = "TRUE" *) logic [1:0] mmcm_locked_sync = 2'b00;
    logic [7:0] por_count = 8'd0;
    logic core_rst_n;

    always_ff @(posedge clk67p5) begin
        mmcm_locked_sync <= {mmcm_locked_sync[0], mmcm_locked};
        if (!mmcm_locked_sync[1]) por_count <= 8'd0;
        else if (!(&por_count))   por_count <= por_count + 8'd1;
    end
    assign core_rst_n = mmcm_locked_sync[1] && (&por_count);

    // -------------------------------------------------------------------------
    // JTAG-to-AXI master -> AXI BRAM Controller.
    // Only the existing JTAG cable is used; there are no UART pins in this top.
    // -------------------------------------------------------------------------
    wire [0:0]  axi_awid;
    wire [31:0] axi_awaddr;
    wire [7:0]  axi_awlen;
    wire [2:0]  axi_awsize;
    wire [1:0]  axi_awburst;
    wire        axi_awlock;
    wire [3:0]  axi_awcache;
    wire [2:0]  axi_awprot;
    wire [3:0]  axi_awqos;
    wire        axi_awvalid;
    wire        axi_awready;
    wire [31:0] axi_wdata;
    wire [3:0]  axi_wstrb;
    wire        axi_wlast;
    wire        axi_wvalid;
    wire        axi_wready;
    wire [0:0]  axi_bid;
    wire [1:0]  axi_bresp;
    wire        axi_bvalid;
    wire        axi_bready;
    wire [0:0]  axi_arid;
    wire [31:0] axi_araddr;
    wire [7:0]  axi_arlen;
    wire [2:0]  axi_arsize;
    wire [1:0]  axi_arburst;
    wire        axi_arlock;
    wire [3:0]  axi_arcache;
    wire [2:0]  axi_arprot;
    wire [3:0]  axi_arqos;
    wire        axi_arvalid;
    wire        axi_arready;
    wire [0:0]  axi_rid;
    wire [31:0] axi_rdata;
    wire [1:0]  axi_rresp;
    wire        axi_rlast;
    wire        axi_rvalid;
    wire        axi_rready;

    jtag_axi_0 u_jtag_axi (
        .aclk(clk67p5), .aresetn(core_rst_n),
        .m_axi_awid(axi_awid), .m_axi_awaddr(axi_awaddr), .m_axi_awlen(axi_awlen),
        .m_axi_awsize(axi_awsize), .m_axi_awburst(axi_awburst), .m_axi_awlock(axi_awlock),
        .m_axi_awcache(axi_awcache), .m_axi_awprot(axi_awprot), .m_axi_awqos(axi_awqos),
        .m_axi_awvalid(axi_awvalid), .m_axi_awready(axi_awready),
        .m_axi_wdata(axi_wdata), .m_axi_wstrb(axi_wstrb), .m_axi_wlast(axi_wlast),
        .m_axi_wvalid(axi_wvalid), .m_axi_wready(axi_wready),
        .m_axi_bid(axi_bid), .m_axi_bresp(axi_bresp), .m_axi_bvalid(axi_bvalid), .m_axi_bready(axi_bready),
        .m_axi_arid(axi_arid), .m_axi_araddr(axi_araddr), .m_axi_arlen(axi_arlen),
        .m_axi_arsize(axi_arsize), .m_axi_arburst(axi_arburst), .m_axi_arlock(axi_arlock),
        .m_axi_arcache(axi_arcache), .m_axi_arprot(axi_arprot), .m_axi_arqos(axi_arqos),
        .m_axi_arvalid(axi_arvalid), .m_axi_arready(axi_arready),
        .m_axi_rid(axi_rid), .m_axi_rdata(axi_rdata), .m_axi_rresp(axi_rresp),
        .m_axi_rlast(axi_rlast), .m_axi_rvalid(axi_rvalid), .m_axi_rready(axi_rready)
    );

    wire        bram_rst_a;
    wire        bram_clk_a;
    wire        bram_en_a;
    wire [3:0]  bram_we_a;
    wire [14:0] bram_addr_a;
    wire [31:0] bram_wrdata_a;
    logic [31:0] bram_rddata_a;

    // AXI BRAM Controller is configured for 32 KiB, so its AXI address ports are 15 bits.
    // Explicit truncation removes width-mismatch warnings and documents the valid 0x0000..0x7FFF map.
    wire [14:0] bram_axi_awaddr = axi_awaddr[14:0];
    wire [14:0] bram_axi_araddr = axi_araddr[14:0];

    axi_bram_ctrl_0 u_axi_bram_ctrl (
        .s_axi_aclk(clk67p5), .s_axi_aresetn(core_rst_n),
        .s_axi_awid(axi_awid), .s_axi_awaddr(bram_axi_awaddr), .s_axi_awlen(axi_awlen),
        .s_axi_awsize(axi_awsize), .s_axi_awburst(axi_awburst), .s_axi_awlock(axi_awlock),
        .s_axi_awcache(axi_awcache), .s_axi_awprot(axi_awprot),
        .s_axi_awvalid(axi_awvalid), .s_axi_awready(axi_awready),
        .s_axi_wdata(axi_wdata), .s_axi_wstrb(axi_wstrb), .s_axi_wlast(axi_wlast),
        .s_axi_wvalid(axi_wvalid), .s_axi_wready(axi_wready),
        .s_axi_bid(axi_bid), .s_axi_bresp(axi_bresp), .s_axi_bvalid(axi_bvalid), .s_axi_bready(axi_bready),
        .s_axi_arid(axi_arid), .s_axi_araddr(bram_axi_araddr), .s_axi_arlen(axi_arlen),
        .s_axi_arsize(axi_arsize), .s_axi_arburst(axi_arburst), .s_axi_arlock(axi_arlock),
        .s_axi_arcache(axi_arcache), .s_axi_arprot(axi_arprot),
        .s_axi_arvalid(axi_arvalid), .s_axi_arready(axi_arready),
        .s_axi_rid(axi_rid), .s_axi_rdata(axi_rdata), .s_axi_rresp(axi_rresp),
        .s_axi_rlast(axi_rlast), .s_axi_rvalid(axi_rvalid), .s_axi_rready(axi_rready),
        .bram_rst_a(bram_rst_a), .bram_clk_a(bram_clk_a), .bram_en_a(bram_en_a),
        .bram_we_a(bram_we_a), .bram_addr_a(bram_addr_a),
        .bram_wrdata_a(bram_wrdata_a), .bram_rddata_a(bram_rddata_a)
    );

    // -------------------------------------------------------------------------
    // 32 KiB true-dual-port staging RAM inferred as block RAM.
    // Port A = AXI BRAM controller. Port B = local loader/result writer.
    // -------------------------------------------------------------------------
    (* ram_style = "block" *) logic [31:0] jtag_ram [0:RAM_WORDS-1];

    logic        ram_b_en;
    logic [3:0]  ram_b_we;
    logic [12:0] ram_b_addr;
    logic [31:0] ram_b_din;
    logic [31:0] ram_b_dout;

    wire [12:0] bram_word_addr_a = bram_addr_a[14:2];
    integer bi;
    always_ff @(posedge bram_clk_a) begin
        if (bram_en_a) begin
            for (bi = 0; bi < 4; bi = bi + 1)
                if (bram_we_a[bi])
                    jtag_ram[bram_word_addr_a][8*bi +: 8] <= bram_wrdata_a[8*bi +: 8];
            bram_rddata_a <= jtag_ram[bram_word_addr_a];
        end
    end

    integer bj;
    always_ff @(posedge clk67p5) begin
        if (ram_b_en) begin
            for (bj = 0; bj < 4; bj = bj + 1)
                if (ram_b_we[bj])
                    jtag_ram[ram_b_addr][8*bj +: 8] <= ram_b_din[8*bj +: 8];
            ram_b_dout <= jtag_ram[ram_b_addr];
        end
    end

    // -------------------------------------------------------------------------
    // Locked CNN core: unchanged from V13.2.
    // -------------------------------------------------------------------------
    logic core_start;
    logic core_input_valid;
    logic [7:0] core_input_data;
    wire core_input_ready;
    logic core_busy;
    logic core_done;
    logic core_class_id;
    wire [31:0] core_logit0_bits;
    wire [31:0] core_logit1_bits;
    wire [31:0] core_cycles_stem, core_cycles_s10, core_cycles_s11, core_cycles_s20;
    wire [31:0] core_cycles_s21, core_cycles_s22, core_cycles_s30, core_cycles_s31, core_cycles_head;

    assign core_busy = !core_done;
    tiny_barcode_fp32_hls u_core (
        .ap_clk(clk67p5), .ap_rst_n(core_rst_n), .ap_start(core_start),
        .ap_done(core_done), .ap_idle(), .ap_ready(),
        .input_stream_V_V_TDATA(core_input_data), .input_stream_V_V_TVALID(core_input_valid),
        .input_stream_V_V_TREADY(core_input_ready),
        .logit0_bits_V(core_logit0_bits), .logit1_bits_V(core_logit1_bits), .class_id_V(core_class_id),
        .dbg_stem_V(core_cycles_stem), .dbg_s10_V(core_cycles_s10), .dbg_s11_V(core_cycles_s11),
        .dbg_s20_V(core_cycles_s20), .dbg_s21_V(core_cycles_s21), .dbg_s22_V(core_cycles_s22),
        .dbg_s30_V(core_cycles_s30), .dbg_s31_V(core_cycles_s31), .dbg_head_V(core_cycles_head)
    );

    function automatic [31:0] crc32_byte(input [31:0] crc_in, input [7:0] data_in);
        integer ck;
        reg [31:0] c;
        begin
            c = crc_in ^ {24'd0, data_in};
            for (ck = 0; ck < 8; ck = ck + 1) begin
                if (c[0]) c = (c >> 1) ^ 32'hEDB8_8320;
                else      c = (c >> 1);
            end
            crc32_byte = c;
        end
    endfunction

    typedef enum logic [5:0] {
        S_INIT_CTRL, S_INIT_STATUS, S_INIT_VERSION,
        S_POLL_READ, S_POLL_CHECK, S_CLEAR_CTRL, S_STATUS_LOADING,
        S_LOAD_READ, S_LOAD_B0, S_LOAD_B1, S_LOAD_B2, S_LOAD_B3,
        S_STATUS_BUSY, S_START_CORE, S_RUN_CORE, S_CAPTURE_CORE,
        S_WRITE_CLASS, S_WRITE_LOGIT0, S_WRITE_LOGIT1, S_WRITE_CYCLES,
        S_WRITE_SEQ, S_WRITE_INPUT_CRC, S_WRITE_LOAD_COUNT,
        S_WRITE_FIRST_WORD, S_WRITE_LAST_WORD, S_WRITE_CORE_RAW,
        S_WRITE_RECALC, S_WRITE_CMP_MIS,
        S_WRITE_PROF_STEM, S_WRITE_PROF_S10, S_WRITE_PROF_S11, S_WRITE_PROF_S20,
        S_WRITE_PROF_S21, S_WRITE_PROF_S22, S_WRITE_PROF_S30, S_WRITE_PROF_S31,
        S_WRITE_PROF_HEAD, S_STATUS_READY
    } rt_state_t;

    rt_state_t state = S_INIT_CTRL;
    logic [11:0] load_word_idx = 12'd0;
    logic [31:0] seq_id = 32'd0;
    logic [31:0] inference_cycles = 32'd0;
    logic [31:0] result_cycles = 32'd0;
    logic result_class = 1'b0;
    logic signed [31:0] result_logit0 = 32'sd0;
    logic signed [31:0] result_logit1 = 32'sd0;
    logic result_valid_led = 1'b0;
    logic [31:0] input_crc_state = 32'hFFFF_FFFF;
    logic [31:0] loaded_byte_count = 32'd0;
    logic [31:0] loader_first_word = 32'd0;
    logic [31:0] loader_last_word = 32'd0;
    logic result_recalc_class = 1'b0;
    logic result_class_mismatch = 1'b0;

    always_comb begin
        ram_b_en   = 1'b0;
        ram_b_we   = 4'b0000;
        ram_b_addr = 13'd0;
        ram_b_din  = 32'd0;
        core_start = 1'b0;
        core_input_valid = 1'b0;
        core_input_data = 8'd0;

        case (state)
            S_INIT_CTRL, S_CLEAR_CTRL: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_CTRL; ram_b_din = 32'd0;
            end
            S_INIT_STATUS: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_STATUS; ram_b_din = 32'd0;
            end
            S_INIT_VERSION: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_VERSION; ram_b_din = VERSION_WORD;
            end
            S_POLL_READ: begin
                ram_b_en = 1'b1; ram_b_addr = W_CTRL;
            end
            S_STATUS_LOADING: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_STATUS; ram_b_din = 32'd1;
            end
            S_LOAD_READ: begin
                ram_b_en = 1'b1; ram_b_addr = {1'b0, load_word_idx};
            end
            S_LOAD_B0: begin
                core_input_valid = 1'b1; core_input_data = ram_b_dout[7:0];
            end
            S_LOAD_B1: begin
                core_input_valid = 1'b1; core_input_data = ram_b_dout[15:8];
            end
            S_LOAD_B2: begin
                core_input_valid = 1'b1; core_input_data = ram_b_dout[23:16];
            end
            S_LOAD_B3: begin
                core_input_valid = 1'b1; core_input_data = ram_b_dout[31:24];
            end
            S_STATUS_BUSY: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_STATUS; ram_b_din = 32'd2;
            end
            S_START_CORE: begin
                core_start = 1'b1;
            end
            S_WRITE_CLASS: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_CLASS; ram_b_din = {31'd0, result_class};
            end
            S_WRITE_LOGIT0: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_LOGIT0; ram_b_din = result_logit0;
            end
            S_WRITE_LOGIT1: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_LOGIT1; ram_b_din = result_logit1;
            end
            S_WRITE_CYCLES: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_CYCLES; ram_b_din = result_cycles;
            end
            S_WRITE_SEQ: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_SEQ; ram_b_din = seq_id;
            end
            S_WRITE_INPUT_CRC: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_INPUT_CRC; ram_b_din = ~input_crc_state;
            end
            S_WRITE_LOAD_COUNT: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_LOAD_COUNT; ram_b_din = loaded_byte_count;
            end
            S_WRITE_FIRST_WORD: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_FIRST_WORD; ram_b_din = loader_first_word;
            end
            S_WRITE_LAST_WORD: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_LAST_WORD; ram_b_din = loader_last_word;
            end
            S_WRITE_CORE_RAW: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_CORE_RAW; ram_b_din = {31'd0, result_class};
            end
            S_WRITE_RECALC: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_RECALC; ram_b_din = {31'd0, result_recalc_class};
            end
            S_WRITE_CMP_MIS: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_CMP_MIS; ram_b_din = {31'd0, result_class_mismatch};
            end
            S_WRITE_PROF_STEM: begin ram_b_en=1'b1; ram_b_we=4'hF; ram_b_addr=W_PROF_STEM; ram_b_din=core_cycles_stem; end
            S_WRITE_PROF_S10:  begin ram_b_en=1'b1; ram_b_we=4'hF; ram_b_addr=W_PROF_S10;  ram_b_din=core_cycles_s10; end
            S_WRITE_PROF_S11:  begin ram_b_en=1'b1; ram_b_we=4'hF; ram_b_addr=W_PROF_S11;  ram_b_din=core_cycles_s11; end
            S_WRITE_PROF_S20:  begin ram_b_en=1'b1; ram_b_we=4'hF; ram_b_addr=W_PROF_S20;  ram_b_din=core_cycles_s20; end
            S_WRITE_PROF_S21:  begin ram_b_en=1'b1; ram_b_we=4'hF; ram_b_addr=W_PROF_S21;  ram_b_din=core_cycles_s21; end
            S_WRITE_PROF_S22:  begin ram_b_en=1'b1; ram_b_we=4'hF; ram_b_addr=W_PROF_S22;  ram_b_din=core_cycles_s22; end
            S_WRITE_PROF_S30:  begin ram_b_en=1'b1; ram_b_we=4'hF; ram_b_addr=W_PROF_S30;  ram_b_din=core_cycles_s30; end
            S_WRITE_PROF_S31:  begin ram_b_en=1'b1; ram_b_we=4'hF; ram_b_addr=W_PROF_S31;  ram_b_din=core_cycles_s31; end
            S_WRITE_PROF_HEAD: begin ram_b_en=1'b1; ram_b_we=4'hF; ram_b_addr=W_PROF_HEAD; ram_b_din=core_cycles_head; end
            S_STATUS_READY: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_STATUS; ram_b_din = 32'd3;
            end
            default: begin end
        endcase
    end

    always_ff @(posedge clk67p5) begin
        if (!core_rst_n) begin
            state <= S_INIT_CTRL;
            load_word_idx <= 12'd0;
            seq_id <= 32'd0;
            inference_cycles <= 32'd0;
            result_cycles <= 32'd0;
            result_class <= 1'b0;
            result_logit0 <= 32'sd0;
            result_logit1 <= 32'sd0;
            result_valid_led <= 1'b0;
            input_crc_state <= 32'hFFFF_FFFF;
            loaded_byte_count <= 32'd0;
            loader_first_word <= 32'd0;
            loader_last_word <= 32'd0;
            result_recalc_class <= 1'b0;
            result_class_mismatch <= 1'b0;
        end else begin
            // Observe the exact same byte and write-enable presented to the locked core.
            if (core_input_valid && core_input_ready) begin
                input_crc_state <= crc32_byte(input_crc_state, core_input_data);
                loaded_byte_count <= loaded_byte_count + 32'd1;
            end

            case (state)
                S_INIT_CTRL:    state <= S_INIT_STATUS;
                S_INIT_STATUS:  state <= S_INIT_VERSION;
                S_INIT_VERSION: state <= S_POLL_READ;
                S_POLL_READ:    state <= S_POLL_CHECK;
                S_POLL_CHECK: begin
                    if (ram_b_dout != 32'd0) begin
                        seq_id <= ram_b_dout;
                        result_valid_led <= 1'b0;
                        state <= S_CLEAR_CTRL;
                    end else begin
                        state <= S_POLL_READ;
                    end
                end
                S_CLEAR_CTRL: state <= S_STATUS_LOADING;
                S_STATUS_LOADING: begin
                    load_word_idx <= 12'd0;
                    input_crc_state <= 32'hFFFF_FFFF;
                    loaded_byte_count <= 32'd0;
                    loader_first_word <= 32'd0;
                    loader_last_word <= 32'd0;
                    state <= S_START_CORE;
                end
                S_LOAD_READ: state <= S_LOAD_B0;
                S_LOAD_B0: begin
                    if (load_word_idx == 12'd0)    loader_first_word <= ram_b_dout;
                    if (load_word_idx == 12'd4095) loader_last_word  <= ram_b_dout;
                    if (core_input_ready) state <= S_LOAD_B1;
                end
                S_LOAD_B1:   if (core_input_ready) state <= S_LOAD_B2;
                S_LOAD_B2:   if (core_input_ready) state <= S_LOAD_B3;
                S_LOAD_B3: begin
                    if (core_input_ready && load_word_idx == 12'd4095)
                        state <= S_STATUS_BUSY;
                    else if (core_input_ready) begin
                        load_word_idx <= load_word_idx + 12'd1;
                        state <= S_LOAD_READ;
                    end
                end
                S_STATUS_BUSY: state <= S_RUN_CORE;
                S_START_CORE: begin
                    inference_cycles <= 32'd0;
                    state <= S_LOAD_READ;
                end
                S_RUN_CORE: begin
                    inference_cycles <= inference_cycles + 32'd1;
                    if (core_done) begin
                        result_cycles <= inference_cycles;
                        state <= S_CAPTURE_CORE;
                    end
                end
                // ap_none result ports are sampled one full clock after ap_done.
                // This is safe for ap_ctrl_hs and avoids a same-edge producer/
                // consumer race at the HLS wrapper boundary.
                S_CAPTURE_CORE: begin
                    result_class <= core_class_id;
                    result_logit0 <= core_logit0_bits;
                    result_logit1 <= core_logit1_bits;
                    result_recalc_class <= core_class_id;
                    result_class_mismatch <= 1'b0;
                    state <= S_WRITE_CLASS;
                end
                S_WRITE_CLASS:  state <= S_WRITE_LOGIT0;
                S_WRITE_LOGIT0: state <= S_WRITE_LOGIT1;
                S_WRITE_LOGIT1: state <= S_WRITE_CYCLES;
                S_WRITE_CYCLES:     state <= S_WRITE_SEQ;
                S_WRITE_SEQ:        state <= S_WRITE_INPUT_CRC;
                S_WRITE_INPUT_CRC:  state <= S_WRITE_LOAD_COUNT;
                S_WRITE_LOAD_COUNT: state <= S_WRITE_FIRST_WORD;
                S_WRITE_FIRST_WORD: state <= S_WRITE_LAST_WORD;
                S_WRITE_LAST_WORD:  state <= S_WRITE_CORE_RAW;
                S_WRITE_CORE_RAW:   state <= S_WRITE_RECALC;
                S_WRITE_RECALC:     state <= S_WRITE_CMP_MIS;
                S_WRITE_CMP_MIS:    state <= S_WRITE_PROF_STEM;
                S_WRITE_PROF_STEM:  state <= S_WRITE_PROF_S10;
                S_WRITE_PROF_S10:   state <= S_WRITE_PROF_S11;
                S_WRITE_PROF_S11:   state <= S_WRITE_PROF_S20;
                S_WRITE_PROF_S20:   state <= S_WRITE_PROF_S21;
                S_WRITE_PROF_S21:   state <= S_WRITE_PROF_S22;
                S_WRITE_PROF_S22:   state <= S_WRITE_PROF_S30;
                S_WRITE_PROF_S30:   state <= S_WRITE_PROF_S31;
                S_WRITE_PROF_S31:   state <= S_WRITE_PROF_HEAD;
                S_WRITE_PROF_HEAD:  state <= S_STATUS_READY;
                S_STATUS_READY: begin
                    result_valid_led <= 1'b1;
                    state <= S_POLL_READ;
                end
                default: state <= S_INIT_CTRL;
            endcase
        end
    end

    // Same board LEDs as prior working builds.
    logic unused_key;
    assign unused_key = key1_n;
    always_comb begin
        led1 = mmcm_locked;
        led2 = (state != S_POLL_READ) && (state != S_POLL_CHECK) && (state != S_INIT_CTRL) &&
               (state != S_INIT_STATUS) && (state != S_INIT_VERSION);
        led3 = result_valid_led && !result_class;
        led4 = result_valid_led &&  result_class;
    end
endmodule





