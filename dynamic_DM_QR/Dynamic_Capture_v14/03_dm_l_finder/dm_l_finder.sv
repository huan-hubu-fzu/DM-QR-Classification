`timescale 1ns/1ps

// Data Matrix specific candidate generator.
// Detects the two adjacent solid borders (the L finder), then requires useful
// transition activity near the two opposite clock-border directions.
module dm_l_finder #(
    parameter integer FRAME_W=128,
    parameter integer FRAME_H=128,
    parameter integer MIN_SOLID=16,
    parameter integer CORNER_TOL=10,
    parameter integer MIN_CLOCK_TRANSITIONS=4
)(
    input logic clk,input logic rst_n,
    input logic frame_start,input logic frame_end,input logic pixel_valid,
    input logic [8:0] pixel_x,input logic [7:0] pixel_y,input logic [7:0] gray,
    output logic candidate_valid,output logic scan_done,
    output logic [8:0] x0,output logic [7:0] y0,
    output logic [8:0] x1,output logic [7:0] y1,
    output logic [15:0] score
);
    logic previous_black;
    logic previous_row_black[0:FRAME_W-1];
    logic [8:0] h_run,h_start,row_best_len,row_best_start,row_best_end;
    logic [8:0] best_h_x0,best_h_x1; logic [7:0] best_h_y;
    logic [8:0] best_h_len;
    logic [7:0] v_run[0:FRAME_W-1],v_start[0:FRAME_W-1];
    logic [7:0] best_v_y0,best_v_y1; logic [8:0] best_v_x;
    logic [7:0] best_v_len;
    logic [7:0] row_changes,row_transition[0:FRAME_H-1];
    logic [7:0] col_transition[0:FRAME_W-1];
    integer i;
    wire black=gray<8'd128;
    wire h_change=pixel_valid && pixel_x!=0 && (black!=previous_black);
    wire v_change=pixel_valid && pixel_y!=0 && (black!=previous_row_black[pixel_x]);

    function automatic integer abs_i(input integer v);
      begin abs_i=(v<0)?-v:v; end
    endfunction

    always_ff @(posedge clk) begin : dm_state
      integer final_h_len,final_h_start,final_h_end;
      integer bx0,by0,bx1,by1,other_x,other_y;
      logic corner_ok,clock_ok,aspect_ok;
      if(!rst_n) begin
        candidate_valid<=0;scan_done<=0;score<=0;x0<=0;y0<=0;x1<=0;y1<=0;
        previous_black<=0;h_run<=0;h_start<=0;row_best_len<=0;
        row_best_start<=0;row_best_end<=0;best_h_len<=0;best_h_x0<=0;best_h_x1<=0;best_h_y<=0;
        best_v_len<=0;best_v_x<=0;best_v_y0<=0;best_v_y1<=0;row_changes<=0;
        for(i=0;i<FRAME_W;i=i+1) begin
          previous_row_black[i]<=0;v_run[i]<=0;v_start[i]<=0;col_transition[i]<=0;
        end
        for(i=0;i<FRAME_H;i=i+1) row_transition[i]<=0;
      end else begin
        candidate_valid<=0;scan_done<=0;
        if(frame_start) begin
          h_run<=0;row_best_len<=0;best_h_len<=0;best_v_len<=0;row_changes<=0;
          for(i=0;i<FRAME_W;i=i+1) begin v_run[i]<=0;col_transition[i]<=0; end
          for(i=0;i<FRAME_H;i=i+1) row_transition[i]<=0;
        end
        if(pixel_valid) begin
          previous_black<=black;
          previous_row_black[pixel_x]<=black;
          if(h_change) row_changes<=row_changes+1'b1;
          if(v_change) col_transition[pixel_x]<=col_transition[pixel_x]+1'b1;

          if(pixel_x==0) begin h_run<=black?1:0;h_start<=0;row_best_len<=0;row_changes<=0; end
          else if(black) begin
            if(!previous_black) begin h_run<=1;h_start<=pixel_x; end
            else h_run<=h_run+1'b1;
          end else if(previous_black) begin
            if(h_run>row_best_len) begin row_best_len<=h_run;row_best_start<=h_start;row_best_end<=pixel_x-1'b1; end
            h_run<=0;
          end

          if(black) begin
            if(pixel_y==0 || !previous_row_black[pixel_x]) begin v_run[pixel_x]<=1;v_start[pixel_x]<=pixel_y; end
            else v_run[pixel_x]<=v_run[pixel_x]+1'b1;
          end else if(previous_row_black[pixel_x]) begin
            if(v_run[pixel_x]>best_v_len) begin
              best_v_len<=v_run[pixel_x];best_v_x<=pixel_x;
              best_v_y0<=v_start[pixel_x];best_v_y1<=pixel_y-1'b1;
            end
            v_run[pixel_x]<=0;
          end

          if(pixel_x==FRAME_W-1) begin
            final_h_len=(black && h_run+1>row_best_len)?h_run+1:row_best_len;
            final_h_start=(black && h_run+1>row_best_len)?h_start:row_best_start;
            final_h_end=(black && h_run+1>row_best_len)?pixel_x:row_best_end;
            if(final_h_len>best_h_len) begin
              best_h_len<=final_h_len;best_h_x0<=final_h_start;
              best_h_x1<=final_h_end;best_h_y<=pixel_y;
            end
            row_transition[pixel_y]<=row_changes+h_change;
            row_best_len<=0;h_run<=0;
          end
        end
        if(frame_end) begin
          scan_done<=1;
          bx0=(best_h_x0<best_v_x)?best_h_x0:best_v_x;
          bx1=(best_h_x1>best_v_x)?best_h_x1:best_v_x;
          by0=(best_h_y<best_v_y0)?best_h_y:best_v_y0;
          by1=(best_h_y>best_v_y1)?best_h_y:best_v_y1;
          corner_ok=((abs_i(best_v_x-best_h_x0)<=CORNER_TOL)||(abs_i(best_v_x-best_h_x1)<=CORNER_TOL))&&
                    ((abs_i(best_h_y-best_v_y0)<=CORNER_TOL)||(abs_i(best_h_y-best_v_y1)<=CORNER_TOL));
          other_x=(abs_i(best_v_x-best_h_x0)<=CORNER_TOL)?best_h_x1:best_h_x0;
          other_y=(abs_i(best_h_y-best_v_y0)<=CORNER_TOL)?best_v_y1:best_v_y0;
          clock_ok=(row_transition[other_y]>=MIN_CLOCK_TRANSITIONS)&&(col_transition[other_x]>=MIN_CLOCK_TRANSITIONS);
          aspect_ok=((bx1-bx0+1)*100<=(by1-by0+1)*220)&&((by1-by0+1)*100<=(bx1-bx0+1)*220);
          score<={best_h_len[7:0],best_v_len};
          if(best_h_len>=MIN_SOLID&&best_v_len>=MIN_SOLID&&corner_ok&&clock_ok&&aspect_ok) begin
            candidate_valid<=1;
            x0<=(bx0>6)?bx0-6:0;y0<=(by0>6)?by0-6:0;
            x1<=(bx1+6<FRAME_W)?bx1+6:FRAME_W-1;
            y1<=(by1+6<FRAME_H)?by1+6:FRAME_H-1;
          end
        end
      end
    end
endmodule
