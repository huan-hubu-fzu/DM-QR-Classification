`timescale 1ns/1ps

// V13.5 INPUT-PATH DEBUG runtime top for MK7325FA / XC7K325T-2FFG900I.
// V25 wrapper for registered requant-parameter timing closure.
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
    localparam logic [31:0] A_BOX_X0=32'h0000_4060, A_BOX_Y0=32'h0000_4064;
    localparam logic [31:0] A_BOX_X1=32'h0000_4068, A_BOX_Y1=32'h0000_406C;
    localparam logic [31:0] A_LOC_SCORE=32'h0000_4070;
    localparam logic [31:0] A_LOC_SOURCE=32'h0000_4074;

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
    localparam logic [12:0] W_BOX_X0=A_BOX_X0[14:2], W_BOX_Y0=A_BOX_Y0[14:2];
    localparam logic [12:0] W_BOX_X1=A_BOX_X1[14:2], W_BOX_Y1=A_BOX_Y1[14:2];
    localparam logic [12:0] W_LOC_SCORE=A_LOC_SCORE[14:2];
    localparam logic [12:0] W_LOC_SOURCE=A_LOC_SOURCE[14:2];
    // Unique V13.5 DEBUG identity. Tcl refuses to continue unless this exact word is read back.
    localparam logic [31:0] VERSION_WORD = 32'h563B_4C31; // V11 explicit QR + DM + texture paths

    // -------------------------------------------------------------------------
    // 200 MHz differential board clock -> 60 MHz core/JTAG AXI clock.
    // V10.2 missed routed timing by 0.717 ns at 67.5 MHz.  The 60 MHz period
    // adds 1.852 ns, retaining over 1 ns of projected engineering margin.
    // -------------------------------------------------------------------------
    logic sysclk_ibuf;
    logic clkfb_mmcm;
    logic clkfb_buf;
    logic clk60_mmcm;
    logic clk60;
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
        .CLKOUT0_DIVIDE_F(11.250),
        .DIVCLK_DIVIDE(1),
        .STARTUP_WAIT("FALSE")
    ) u_mmcm_200_to_60 (
        .CLKIN1(sysclk_ibuf), .CLKFBIN(clkfb_buf), .RST(1'b0), .PWRDWN(1'b0),
        .CLKFBOUT(clkfb_mmcm), .CLKFBOUTB(), .CLKOUT0(clk60_mmcm), .CLKOUT0B(),
        .CLKOUT1(), .CLKOUT1B(), .CLKOUT2(), .CLKOUT2B(), .CLKOUT3(), .CLKOUT3B(),
        .CLKOUT4(), .CLKOUT5(), .CLKOUT6(), .LOCKED(mmcm_locked)
    );

    BUFG u_bufg_fb    (.I(clkfb_mmcm), .O(clkfb_buf));
    BUFG u_bufg_clk60 (.I(clk60_mmcm), .O(clk60));

    (* ASYNC_REG = "TRUE" *) logic [1:0] mmcm_locked_sync = 2'b00;
    logic [7:0] por_count = 8'd0;
    logic core_rst_n;

    always_ff @(posedge clk60) begin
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
        .aclk(clk60), .aresetn(core_rst_n),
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
        .s_axi_aclk(clk60), .s_axi_aresetn(core_rst_n),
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
    // Four independent byte lanes form the 32-bit RAM. Vivado 2019.2 rejected
    // the previous monolithic dual-clock, dual-port, byte-enable template.
    // Each lane now matches a simple true-dual-port RAM inference template.
    (* ram_style = "block" *) logic [7:0] jtag_ram_b0 [0:RAM_WORDS-1];
    (* ram_style = "block" *) logic [7:0] jtag_ram_b1 [0:RAM_WORDS-1];
    (* ram_style = "block" *) logic [7:0] jtag_ram_b2 [0:RAM_WORDS-1];
    (* ram_style = "block" *) logic [7:0] jtag_ram_b3 [0:RAM_WORDS-1];

    logic        ram_b_en;
    logic [3:0]  ram_b_we;
    logic [12:0] ram_b_addr;
    logic [31:0] ram_b_din;
    logic [31:0] ram_b_dout;

    wire [12:0] bram_word_addr_a = bram_addr_a[14:2];
    always_ff @(posedge bram_clk_a) begin
        if (bram_en_a) begin
            if (bram_we_a[0]) jtag_ram_b0[bram_word_addr_a] <= bram_wrdata_a[7:0];
            if (bram_we_a[1]) jtag_ram_b1[bram_word_addr_a] <= bram_wrdata_a[15:8];
            if (bram_we_a[2]) jtag_ram_b2[bram_word_addr_a] <= bram_wrdata_a[23:16];
            if (bram_we_a[3]) jtag_ram_b3[bram_word_addr_a] <= bram_wrdata_a[31:24];
            bram_rddata_a <= {jtag_ram_b3[bram_word_addr_a],jtag_ram_b2[bram_word_addr_a],
                              jtag_ram_b1[bram_word_addr_a],jtag_ram_b0[bram_word_addr_a]};
        end
    end

    always_ff @(posedge clk60) begin
        if (ram_b_en) begin
            if (ram_b_we[0]) jtag_ram_b0[ram_b_addr] <= ram_b_din[7:0];
            if (ram_b_we[1]) jtag_ram_b1[ram_b_addr] <= ram_b_din[15:8];
            if (ram_b_we[2]) jtag_ram_b2[ram_b_addr] <= ram_b_din[23:16];
            if (ram_b_we[3]) jtag_ram_b3[ram_b_addr] <= ram_b_din[31:24];
            ram_b_dout <= {jtag_ram_b3[ram_b_addr],jtag_ram_b2[ram_b_addr],
                           jtag_ram_b1[ram_b_addr],jtag_ram_b0[ram_b_addr]};
        end
    end

    // -------------------------------------------------------------------------
    // Locked CNN core: unchanged from V13.2.
    // -------------------------------------------------------------------------
    logic core_start;
    logic core_input_we;
    logic [13:0] core_input_addr;
    logic signed [7:0] core_input_wdata;
    logic core_busy;
    logic core_done;
    logic core_class_id;
    logic signed [31:0] core_logit0_q20;
    logic signed [31:0] core_logit1_q20;
    logic [31:0] core_cycles_stem, core_cycles_s10, core_cycles_s11, core_cycles_s20;
    logic [31:0] core_cycles_s21, core_cycles_s22, core_cycles_s30, core_cycles_s31, core_cycles_head;
    logic locator_frame_start, locator_frame_end, locator_pixel_valid;
    logic [6:0] locator_pixel_x;
    logic [6:0] locator_pixel_y;
    logic [7:0] locator_gray;
    logic locator_candidate_valid, locator_scan_done;
    logic [8:0] locator_x0, locator_x1;
    logic [7:0] locator_y0, locator_y1;
    logic [15:0] locator_score;
    logic dm_candidate_valid,dm_scan_done;
    logic [8:0] dm_x0,dm_x1; logic [7:0] dm_y0,dm_y1;
    logic [15:0] dm_score;
    logic qr_candidate_valid,qr_scan_done,qr_complete;
    logic [8:0] qr_x0,qr_x1;
    logic [7:0] qr_y0,qr_y1;
    logic [15:0] qr_score;
    logic dm_complete, texture_complete, dm_valid_saved;
    always_ff @(posedge clk60) begin
      if (!core_rst_n || locator_frame_start) begin
        dm_complete<=0;texture_complete<=0;dm_valid_saved<=0;qr_complete<=0;
      end else begin
        if(dm_scan_done) begin dm_complete<=1;dm_valid_saved<=dm_candidate_valid;end
        if(locator_scan_done) texture_complete<=1;
        if(qr_scan_done) qr_complete<=1;
      end
    end
    logic selected_candidate_valid;
    logic [8:0] selected_x0, selected_x1;
    logic [7:0] selected_y0, selected_y1;
    logic [15:0] selected_score;
    logic [1:0] selected_evidence;

    multiscale_matrix_locator #(.FRAME_W(128), .FRAME_H(128)) u_locator (
        .clk(clk60), .rst_n(core_rst_n),
        .frame_start(locator_frame_start), .frame_end(locator_frame_end),
        .pixel_valid(locator_pixel_valid), .pixel_x({2'b0,locator_pixel_x}),
        .pixel_y({1'b0,locator_pixel_y}), .gray(locator_gray),
        .candidate_valid(locator_candidate_valid), .scan_done(locator_scan_done),
        .candidate_x0(locator_x0), .candidate_y0(locator_y0),
        .candidate_x1(locator_x1), .candidate_y1(locator_y1),
        .candidate_score(locator_score)
    );

    dm_l_finder #(.FRAME_W(128),.FRAME_H(128)) u_dm_locator (
      .clk(clk60),.rst_n(core_rst_n),.frame_start(locator_frame_start),
      .frame_end(locator_frame_end),.pixel_valid(locator_pixel_valid),
      .pixel_x({2'b0,locator_pixel_x}),.pixel_y({1'b0,locator_pixel_y}),.gray(locator_gray),
      .candidate_valid(dm_candidate_valid),.scan_done(dm_scan_done),
      .x0(dm_x0),.y0(dm_y0),.x1(dm_x1),.y1(dm_y1),.score(dm_score));

    qr_finder_locator #(.FRAME_W(128),.FRAME_H(128)) u_qr_locator (
      .clk(clk60),.rst_n(core_rst_n),.frame_start(locator_frame_start),
      .frame_end(locator_frame_end),.pixel_valid(locator_pixel_valid),
      .pixel_x({2'b0,locator_pixel_x}),.pixel_y({1'b0,locator_pixel_y}),.gray(locator_gray),
      .candidate_valid(qr_candidate_valid),.scan_done(qr_scan_done),
      .x0(qr_x0),.y0(qr_y0),.x1(qr_x1),.y1(qr_y1),.score(qr_score));

    candidate_selector u_candidate_selector (
      .texture_valid(locator_candidate_valid),
      .texture_x0(locator_x0),.texture_y0(locator_y0),
      .texture_x1(locator_x1),.texture_y1(locator_y1),.texture_score(locator_score),
      .border_valid(dm_valid_saved),.border_x0(dm_x0),.border_y0(dm_y0),
      .border_x1(dm_x1),.border_y1(dm_y1),.border_score(dm_score),
      .qr_valid(qr_candidate_valid),.qr_x0(qr_x0),.qr_y0(qr_y0),
      .qr_x1(qr_x1),.qr_y1(qr_y1),.qr_score(qr_score),
      .selected_valid(selected_candidate_valid),
      .selected_x0(selected_x0),.selected_y0(selected_y0),
      .selected_x1(selected_x1),.selected_y1(selected_y1),
      .selected_score(selected_score),.selected_evidence(selected_evidence));

    tiny_barcode_int8_bnn_core u_core (
        .clk(clk60), .rst_n(core_rst_n), .start(core_start),
        .input_we(core_input_we), .input_addr(core_input_addr), .input_wdata(core_input_wdata),
        .busy(core_busy), .done(core_done), .class_id(core_class_id),
        .logit0_q20(core_logit0_q20), .logit1_q20(core_logit1_q20),
        .cycles_stem(core_cycles_stem), .cycles_s10(core_cycles_s10),
        .cycles_s11(core_cycles_s11), .cycles_s20(core_cycles_s20),
        .cycles_s21(core_cycles_s21), .cycles_s22(core_cycles_s22),
        .cycles_s30(core_cycles_s30), .cycles_s31(core_cycles_s31),
        .cycles_head(core_cycles_head)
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
        S_WAIT_LOCATOR, S_CROP_READ, S_CROP_WRITE,
        S_STATUS_BUSY, S_START_CORE, S_RUN_CORE,
        S_WRITE_CLASS, S_WRITE_LOGIT0, S_WRITE_LOGIT1, S_WRITE_CYCLES,
        S_WRITE_SEQ, S_WRITE_INPUT_CRC, S_WRITE_LOAD_COUNT,
        S_WRITE_FIRST_WORD, S_WRITE_LAST_WORD, S_WRITE_CORE_RAW,
        S_WRITE_RECALC, S_WRITE_CMP_MIS,
        S_WRITE_PROF_STEM, S_WRITE_PROF_S10, S_WRITE_PROF_S11, S_WRITE_PROF_S20,
        S_WRITE_PROF_S21, S_WRITE_PROF_S22, S_WRITE_PROF_S30, S_WRITE_PROF_S31,
        S_WRITE_PROF_HEAD, S_WRITE_BOX_X0, S_WRITE_BOX_Y0,
        S_WRITE_BOX_X1, S_WRITE_BOX_Y1, S_WRITE_LOC_SCORE, S_WRITE_LOC_SOURCE, S_STATUS_READY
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
    logic no_candidate = 1'b0;
    logic [13:0] crop_index = 14'd0;
    logic [1:0] crop_byte_select = 2'd0;
    logic [6:0] crop_x0, crop_y0, crop_x1, crop_y1;
    logic [15:0] result_locator_score=0;
    logic [1:0] result_locator_source=0; // structural evidence, never a class label
    logic enhance_pass = 1'b0;
    logic [21:0] crop_gray_sum = 22'd0;
    logic [7:0] crop_gray_min = 8'hff, crop_gray_max = 8'h00, crop_gray_mean = 8'd128;

    function automatic logic signed [7:0] gray_to_i8(input logic [7:0] g);
        integer q;
        begin
            // Exact result of round(256*g/255-128) for integer g, with 255
            // saturated to +127. This avoids a synthesized divider.
            q = (g >= 128) ? (g - 127) : (g - 128);
            if (g == 255) q = 127;
            gray_to_i8 = q[7:0];
        end
    endfunction

    function automatic logic [7:0] selected_gray_byte(
        input logic [31:0] word, input logic [1:0] lane);
        begin
            case (lane)
                2'd0: selected_gray_byte = word[7:0];
                2'd1: selected_gray_byte = word[15:8];
                2'd2: selected_gray_byte = word[23:16];
                default: selected_gray_byte = word[31:24];
            endcase
        end
    endfunction

    function automatic logic [7:0] enhance_gray(
        input logic [7:0] g, input logic [7:0] mean);
        integer centered, boosted;
        begin
            // Hardware-cheap ROI normalization: 1.5x contrast around the
            // measured ROI mean, then recenter at mid-gray. No divider/DSP.
            centered = $signed({1'b0,g}) - $signed({1'b0,mean});
            boosted = 128 + centered + (centered >>> 1);
            if (boosted < 0) enhance_gray = 8'd0;
            else if (boosted > 255) enhance_gray = 8'd255;
            else enhance_gray = boosted[7:0];
        end
    endfunction

    always_comb begin
        ram_b_en   = 1'b0;
        ram_b_we   = 4'b0000;
        ram_b_addr = 13'd0;
        ram_b_din  = 32'd0;
        core_start = 1'b0;
        core_input_we = 1'b0;
        core_input_addr = 14'd0;
        core_input_wdata = 8'sd0;
        locator_frame_start = 1'b0;
        locator_frame_end = 1'b0;
        locator_pixel_valid = 1'b0;
        locator_pixel_x = 7'd0;
        locator_pixel_y = 7'd0;
        locator_gray = 8'd0;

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
            S_LOAD_B0: begin : locator_b0
                integer p;
                p = load_word_idx*4;
                locator_pixel_valid = 1'b1; locator_gray = ram_b_dout[7:0];
                locator_pixel_x = p & 127;
                locator_pixel_y = p >> 7;
                locator_frame_start = (load_word_idx == 0);
            end
            S_LOAD_B1: begin : locator_b1
                integer p;
                p = load_word_idx*4+1;
                locator_pixel_valid = 1'b1; locator_gray = ram_b_dout[15:8];
                locator_pixel_x = p & 127;
                locator_pixel_y = p >> 7;
            end
            S_LOAD_B2: begin : locator_b2
                integer p;
                p = load_word_idx*4+2;
                locator_pixel_valid = 1'b1; locator_gray = ram_b_dout[23:16];
                locator_pixel_x = p & 127;
                locator_pixel_y = p >> 7;
            end
            S_LOAD_B3: begin : locator_b3
                integer p;
                p = load_word_idx*4+3;
                locator_pixel_valid = 1'b1; locator_gray = ram_b_dout[31:24];
                locator_pixel_x = p & 127;
                locator_pixel_y = p >> 7;
                locator_frame_end = (load_word_idx == 4095);
            end
            S_CROP_READ: begin : crop_address
                integer ox, oy, sx, sy, bw, bh, source_index;
                ox = crop_index & 127; oy = crop_index >> 7;
                bw = crop_x1-crop_x0+1; bh = crop_y1-crop_y0+1;
                sx = crop_x0 + ((ox*bw) >> 7);
                sy = crop_y0 + ((oy*bh) >> 7);
                source_index = sy*128+sx;
                ram_b_en = 1'b1; ram_b_addr = source_index >> 2;
            end
            S_CROP_WRITE: begin
                core_input_we = 1'b1; core_input_addr = crop_index;
                case (crop_byte_select)
                    2'd0: core_input_wdata = gray_to_i8(enhance_pass ? enhance_gray(ram_b_dout[7:0],crop_gray_mean) : ram_b_dout[7:0]);
                    2'd1: core_input_wdata = gray_to_i8(enhance_pass ? enhance_gray(ram_b_dout[15:8],crop_gray_mean) : ram_b_dout[15:8]);
                    2'd2: core_input_wdata = gray_to_i8(enhance_pass ? enhance_gray(ram_b_dout[23:16],crop_gray_mean) : ram_b_dout[23:16]);
                    default: core_input_wdata = gray_to_i8(enhance_pass ? enhance_gray(ram_b_dout[31:24],crop_gray_mean) : ram_b_dout[31:24]);
                endcase
            end
            S_STATUS_BUSY: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_STATUS; ram_b_din = 32'd2;
            end
            S_START_CORE: begin
                core_start = 1'b1;
            end
            S_WRITE_CLASS: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_CLASS;
                ram_b_din = no_candidate ? 32'd2 : {31'd0, result_class};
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
            S_WRITE_BOX_X0: begin ram_b_en=1'b1; ram_b_we=4'hF; ram_b_addr=W_BOX_X0; ram_b_din=crop_x0; end
            S_WRITE_BOX_Y0: begin ram_b_en=1'b1; ram_b_we=4'hF; ram_b_addr=W_BOX_Y0; ram_b_din=crop_y0; end
            S_WRITE_BOX_X1: begin ram_b_en=1'b1; ram_b_we=4'hF; ram_b_addr=W_BOX_X1; ram_b_din=crop_x1; end
            S_WRITE_BOX_Y1: begin ram_b_en=1'b1; ram_b_we=4'hF; ram_b_addr=W_BOX_Y1; ram_b_din=crop_y1; end
            S_WRITE_LOC_SCORE: begin ram_b_en=1'b1; ram_b_we=4'hF; ram_b_addr=W_LOC_SCORE; ram_b_din=result_locator_score; end
            S_WRITE_LOC_SOURCE: begin ram_b_en=1'b1; ram_b_we=4'hF; ram_b_addr=W_LOC_SOURCE; ram_b_din=result_locator_source; end
            S_STATUS_READY: begin
                ram_b_en = 1'b1; ram_b_we = 4'hF; ram_b_addr = W_STATUS; ram_b_din = 32'd3;
            end
            default: begin end
        endcase
    end

    always_ff @(posedge clk60) begin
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
            no_candidate <= 1'b0;
            crop_index <= 14'd0;
            crop_byte_select <= 2'd0;
            crop_x0 <= 0; crop_y0 <= 0; crop_x1 <= 127; crop_y1 <= 127;
            result_locator_score<=0;result_locator_source<=0;
            enhance_pass<=0;crop_gray_sum<=0;crop_gray_min<=8'hff;crop_gray_max<=0;crop_gray_mean<=8'd128;
        end else begin
            // Observe the exact same byte and write-enable presented to the locked core.
            if (core_input_we) begin
                input_crc_state <= crc32_byte(input_crc_state, core_input_wdata);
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
                    no_candidate <= 1'b0;
                    result_locator_score<=0;result_locator_source<=0;
                    state <= S_LOAD_READ;
                end
                S_LOAD_READ: state <= S_LOAD_B0;
                S_LOAD_B0: begin
                    if (load_word_idx == 12'd0)    loader_first_word <= ram_b_dout;
                    if (load_word_idx == 12'd4095) loader_last_word  <= ram_b_dout;
                    state <= S_LOAD_B1;
                end
                S_LOAD_B1:   state <= S_LOAD_B2;
                S_LOAD_B2:   state <= S_LOAD_B3;
                S_LOAD_B3: begin
                    if (load_word_idx == 12'd4095)
                        state <= S_WAIT_LOCATOR;
                    else begin
                        load_word_idx <= load_word_idx + 12'd1;
                        state <= S_LOAD_READ;
                    end
                end
                S_WAIT_LOCATOR: begin
                    if (texture_complete && dm_complete && qr_complete) begin
                        if (selected_candidate_valid) begin
                            crop_x0 <= selected_x0[6:0];
                            crop_y0 <= selected_y0[6:0];
                            crop_x1 <= selected_x1[6:0];
                            crop_y1 <= selected_y1[6:0];
                            result_locator_score <= selected_score;
                            result_locator_source <= selected_evidence;
                            crop_index <= 14'd0;
                            enhance_pass <= 1'b0;
                            crop_gray_sum <= 22'd0;
                            crop_gray_min <= 8'hff;
                            crop_gray_max <= 8'h00;
                            state <= S_CROP_READ;
                        end else begin
                            no_candidate <= 1'b1;
                            result_cycles <= 32'd0;
                            result_logit0 <= 32'sd0; result_logit1 <= 32'sd0;
                            state <= S_WRITE_CLASS;
                        end
                    end
                end
                S_CROP_READ: begin : remember_byte
                    integer ox, oy, sx, sy, bw, bh, source_index;
                    ox = crop_index & 127; oy = crop_index >> 7;
                    bw = crop_x1-crop_x0+1; bh = crop_y1-crop_y0+1;
                    sx = crop_x0 + ((ox*bw) >> 7);
                    sy = crop_y0 + ((oy*bh) >> 7);
                    source_index = sy*128+sx;
                    crop_byte_select <= source_index & 3;
                    state <= S_CROP_WRITE;
                end
                S_CROP_WRITE: begin
                    if (!enhance_pass) begin : roi_statistics
                        logic [7:0] cg;
                        cg = selected_gray_byte(ram_b_dout,crop_byte_select);
                        crop_gray_sum <= crop_gray_sum + cg;
                        if (cg < crop_gray_min) crop_gray_min <= cg;
                        if (cg > crop_gray_max) crop_gray_max <= cg;
                    end
                    if (crop_index == 14'd16383) begin
                        // Rewrite only genuinely difficult ROIs.  The last
                        // sample is immaterial to these deliberately broad
                        // thresholds and avoids a divider/critical path.
                        if (!enhance_pass &&
                            (((crop_gray_sum >> 14) < 8'd90) ||
                             ((crop_gray_max-crop_gray_min) < 8'd96))) begin
                            crop_gray_mean <= crop_gray_sum >> 14;
                            enhance_pass <= 1'b1;
                            crop_index <= 14'd0;
                            state <= S_CROP_READ;
                        end else begin
                            state <= S_STATUS_BUSY;
                        end
                    end
                    else begin
                        crop_index <= crop_index + 1'b1;
                        state <= S_CROP_READ;
                    end
                end
                S_STATUS_BUSY: state <= S_START_CORE;
                S_START_CORE: begin
                    inference_cycles <= 32'd0;
                    state <= S_RUN_CORE;
                end
                S_RUN_CORE: begin
                    inference_cycles <= inference_cycles + 32'd1;
                    if (core_done) begin
                        result_cycles <= inference_cycles;
                        result_class <= core_class_id;
                        result_logit0 <= core_logit0_q20;
                        result_logit1 <= core_logit1_q20;
                        result_recalc_class <= (core_logit1_q20 >= core_logit0_q20);
                        result_class_mismatch <= (core_class_id != (core_logit1_q20 >= core_logit0_q20));
                        // A two-class network always chooses DM or QR, even for
                        // background. Reject only very small class margins in
                        // this pre-retraining version; real background data will
                        // replace this provisional threshold.
                        if (core_logit1_q20 >= core_logit0_q20)
                            no_candidate <= (core_logit1_q20-core_logit0_q20 < 32'sd157286);
                        else
                            no_candidate <= (core_logit0_q20-core_logit1_q20 < 32'sd157286);
                        state <= S_WRITE_CLASS;
                    end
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
                S_WRITE_PROF_HEAD:  state <= S_WRITE_BOX_X0;
                S_WRITE_BOX_X0:     state <= S_WRITE_BOX_Y0;
                S_WRITE_BOX_Y0:     state <= S_WRITE_BOX_X1;
                S_WRITE_BOX_X1:     state <= S_WRITE_BOX_Y1;
                S_WRITE_BOX_Y1:     state <= S_WRITE_LOC_SCORE;
                S_WRITE_LOC_SCORE:  state <= S_WRITE_LOC_SOURCE;
                S_WRITE_LOC_SOURCE: state <= S_STATUS_READY;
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





