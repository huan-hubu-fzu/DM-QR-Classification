`timescale 1ns/1ps
module multiscale_matrix_locator #(
 parameter integer FRAME_W=128, FRAME_H=128
)(input logic clk,rst_n,frame_start,frame_end,pixel_valid,
 input logic [8:0] pixel_x,input logic [7:0] pixel_y,input logic [7:0] gray,
 output logic candidate_valid,scan_done,
 output logic [8:0] candidate_x0,candidate_x1,
 output logic [7:0] candidate_y0,candidate_y1,
 output logic [15:0] candidate_score);
 logic c_valid,c_done,f_valid,f_done,c_seen,f_seen;
 logic [8:0] c_x0,c_x1,f_x0,f_x1;
 logic [7:0] c_y0,c_y1,f_y0,f_y1;
 logic [15:0] c_score,f_score;
 matrix_candidate_locator #(.FRAME_W(FRAME_W),.FRAME_H(FRAME_H),.CELL(8),
   .MIN_ACTIVE_CELLS(6),.EDGE_DELTA(28),.MIN_CONTRAST(48),
   .MIN_H_EDGES(5),.MIN_V_EDGES(5),.MIN_DENSITY_PERCENT(55),.PAD_CELLS(1)) coarse(
   .clk,.rst_n,.frame_start,.frame_end,.pixel_valid,.pixel_x,.pixel_y,.gray,
   .candidate_valid(c_valid),.scan_done(c_done),.candidate_x0(c_x0),.candidate_y0(c_y0),
   .candidate_x1(c_x1),.candidate_y1(c_y1),.candidate_score(c_score));
 matrix_candidate_locator #(.FRAME_W(FRAME_W),.FRAME_H(FRAME_H),.CELL(4),
   .MIN_ACTIVE_CELLS(5),.EDGE_DELTA(16),.MIN_CONTRAST(28),
   .MIN_H_EDGES(3),.MIN_V_EDGES(3),.MIN_DENSITY_PERCENT(45),.PAD_CELLS(2)) fine(
   .clk,.rst_n,.frame_start,.frame_end,.pixel_valid,.pixel_x,.pixel_y,.gray,
   .candidate_valid(f_valid),.scan_done(f_done),.candidate_x0(f_x0),.candidate_y0(f_y0),
   .candidate_x1(f_x1),.candidate_y1(f_y1),.candidate_score(f_score));
 always_ff @(posedge clk) begin
  if(!rst_n) begin c_seen<=0;f_seen<=0;scan_done<=0;candidate_valid<=0;
   candidate_x0<=0;candidate_y0<=0;candidate_x1<=0;candidate_y1<=0;candidate_score<=0;end
  else begin
   scan_done<=0;
   if(frame_start) begin c_seen<=0;f_seen<=0;candidate_valid<=0;end
   if(c_done)c_seen<=1;if(f_done)f_seen<=1;
   if((c_seen||c_done)&&(f_seen||f_done)) begin
    scan_done<=1;c_seen<=0;f_seen<=0;
    if(c_valid) begin candidate_valid<=1;candidate_x0<=c_x0;candidate_y0<=c_y0;
      candidate_x1<=c_x1;candidate_y1<=c_y1;candidate_score<=c_score;end
    else if(f_valid) begin candidate_valid<=1;candidate_x0<=f_x0;candidate_y0<=f_y0;
      candidate_x1<=f_x1;candidate_y1<=f_y1;candidate_score<=f_score+16'd4;end
    else begin candidate_valid<=0;candidate_score<=0;end
   end
  end
 end
endmodule
