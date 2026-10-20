`timescale 1ns/1ps

// Streaming grayscale QR/DM candidate front end.
//
// This block performs only candidate generation.  It deliberately does not
// require a QR/DM decoder to succeed.  Pixels are summarized in 8x8 cells;
// cells with sufficient local contrast and horizontal/vertical transitions
// vote for a matrix-code region.  A persistent rectangular cluster becomes a
// candidate for the downstream INT8+BNN classifier.
//
// The interface is independent of JTAG and OV5640.  Either input adapter may
// provide x/y/gray/valid/frame_start/frame_end.
module matrix_candidate_locator #(
    parameter integer FRAME_W = 128,
    parameter integer FRAME_H = 128,
    parameter integer CELL = 8,
    parameter integer MIN_ACTIVE_CELLS = 6,
    parameter integer EDGE_DELTA = 28,
    parameter integer MIN_CONTRAST = 48,
    parameter integer MIN_H_EDGES = 5,
    parameter integer MIN_V_EDGES = 5,
    parameter integer MIN_DENSITY_PERCENT = 55,
    parameter integer PAD_CELLS = 1
) (
    input  logic clk,
    input  logic rst_n,
    input  logic frame_start,
    input  logic frame_end,
    input  logic pixel_valid,
    input  logic [8:0] pixel_x,
    input  logic [7:0] pixel_y,
    input  logic [7:0] gray,
    output logic candidate_valid,
    output logic scan_done,
    output logic [8:0] candidate_x0,
    output logic [7:0] candidate_y0,
    output logic [8:0] candidate_x1,
    output logic [7:0] candidate_y1,
    output logic [15:0] candidate_score
);
    localparam integer CELLS_X = FRAME_W / CELL;
    localparam integer CELLS_Y = FRAME_H / CELL;

    logic [7:0] previous_pixel;
    logic [7:0] previous_row [0:FRAME_W-1];
    logic [11:0] cell_h_edges [0:CELLS_X-1];
    logic [11:0] cell_v_edges [0:CELLS_X-1];
    logic [7:0] cell_min [0:CELLS_X-1];
    logic [7:0] cell_max [0:CELLS_X-1];
    logic [15:0] active_cells;
    logic [5:0] min_cx, max_cx;
    logic [5:0] min_cy, max_cy;
    integer i;
    logic [CELLS_X*CELLS_Y-1:0] cell_mask;
    logic finish_pending;
    texture_components #(.W(CELLS_X),.H(CELLS_Y),.CELL(CELL),
      .MIN_COUNT(MIN_ACTIVE_CELLS),.MIN_DENSITY_PERCENT(MIN_DENSITY_PERCENT),
      .PAD_CELLS(PAD_CELLS)) u_components (
      .clk(clk),.rst_n(rst_n),.start(finish_pending),.mask(cell_mask),
      .done(scan_done),.valid(candidate_valid),.x0(candidate_x0),.y0(candidate_y0),
      .x1(candidate_x1),.y1(candidate_y1),.score(candidate_score));
    wire cell_last = pixel_valid &&
        ((pixel_x % CELL) == CELL-1) && ((pixel_y % CELL) == CELL-1);
    wire [5:0] cx = pixel_x / CELL;
    wire [5:0] cy = pixel_y / CELL;
    wire h_edge = pixel_valid && (pixel_x != 0) &&
        ((gray > previous_pixel ? gray-previous_pixel : previous_pixel-gray) >= EDGE_DELTA);
    wire v_edge = pixel_valid && (pixel_y != 0) &&
        ((gray > previous_row[pixel_x] ? gray-previous_row[pixel_x] : previous_row[pixel_x]-gray) >= EDGE_DELTA);
    wire cell_active = ((cell_max[cx]-cell_min[cx]) >= MIN_CONTRAST) &&
        ((cell_h_edges[cx] + h_edge) >= MIN_H_EDGES) &&
        ((cell_v_edges[cx] + v_edge) >= MIN_V_EDGES);

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            cell_mask <= '0; finish_pending <= 0;
            previous_pixel <= 0;
            active_cells <= 0;
            min_cx <= CELLS_X-1; min_cy <= CELLS_Y-1;
            max_cx <= 0; max_cy <= 0;
            for (i=0; i<FRAME_W; i=i+1) previous_row[i] <= 0;
            for (i=0; i<CELLS_X; i=i+1) begin
                cell_h_edges[i] <= 0; cell_v_edges[i] <= 0;
                cell_min[i] <= 8'hff; cell_max[i] <= 0;
            end
        end else begin
            finish_pending <= frame_end;
            if (frame_start) begin
                cell_mask <= '0;
                active_cells <= 0;
                min_cx <= CELLS_X-1; min_cy <= CELLS_Y-1;
                max_cx <= 0; max_cy <= 0;
                    for (i=0; i<CELLS_X; i=i+1) begin
                    cell_h_edges[i] <= 0; cell_v_edges[i] <= 0;
                    cell_min[i] <= 8'hff; cell_max[i] <= 0;
                end
            end
            if (pixel_valid) begin
                previous_pixel <= gray;
                previous_row[pixel_x] <= gray;
                if (gray < cell_min[cx]) cell_min[cx] <= gray;
                if (gray > cell_max[cx]) cell_max[cx] <= gray;
                if (h_edge) cell_h_edges[cx] <= cell_h_edges[cx] + 1'b1;
                if (v_edge) cell_v_edges[cx] <= cell_v_edges[cx] + 1'b1;
                if (cell_last) begin
                    cell_mask[cy*CELLS_X+cx] <= cell_active;
                    if (cell_active) begin
                        active_cells <= active_cells + 1'b1;
                        if (cx < min_cx) min_cx <= cx;
                        if (cx > max_cx) max_cx <= cx;
                        if (cy < min_cy) min_cy <= cy;
                        if (cy > max_cy) max_cy <= cy;
                    end
                    cell_h_edges[cx] <= 0; cell_v_edges[cx] <= 0;
                    cell_min[cx] <= 8'hff; cell_max[cx] <= 0;
                end
            end
        end
    end
endmodule
