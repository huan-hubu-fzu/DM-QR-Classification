`timescale 1ns/1ps
// QR-only proposal path. Serial row/column scan, bounded cluster table,
// then three-finder geometry. Not a decoder and not a classifier.
// Input contract: complete raster frame. Start/end may coincide with the
// first/last valid pixels (the JTAG top uses this convention).
// Do not start another frame before scan_done.
module qr_finder_locator #(
    parameter integer FRAME_W=128, FRAME_H=128, SLOTS=12,
    parameter integer MIN_CONTRAST=12
) (
    input logic clk,rst_n,frame_start,frame_end,pixel_valid,
    input logic [8:0] pixel_x,
    input logic [7:0] pixel_y,gray,
    output logic candidate_valid,scan_done,
    output logic [8:0] x0,x1,
    output logic [7:0] y0,y1,
    output logic [15:0] score
);
    localparam integer AW=$clog2(FRAME_W*FRAME_H);
    (* ram_style="block" *) logic [7:0] frame_mem[0:FRAME_W*FRAME_H-1];
    logic [AW-1:0] read_addr;
    logic [7:0] read_gray,minimum,maximum,threshold;
    logic [8:0] intensity_sum;
    always_ff @(posedge clk) begin
        if(pixel_valid) frame_mem[int'(pixel_y)*FRAME_W+int'(pixel_x)]<=gray;
        read_gray<=frame_mem[read_addr];
    end
    typedef enum logic [3:0] {IDLE,READ_REQ,READ_WAIT,CONSUME,
      MATCH_SLOT,ADVANCE,TRIPLE,VECTORS,LENGTHS,CHECK,FINISH,THRESHOLD} state_t;
    state_t state;
    logic vertical,color,ratio_ok;
    logic [8:0] r0,r1,r2,r3,r4;
    logic [11:0] run_total;
    qr_run_match u_ratio(.r0(r0),.r1(r1),.r2(r2),.r3(r3),.r4(r4),
      .match(ratio_ok),.total(run_total));
    integer line_no,pos,slot,used,a,b,c,i;
    integer hit_x,hit_y,hit_module;
    logic [7:0] center_x[0:SLOTS-1],center_y[0:SLOTS-1];
    logic [7:0] row_first[0:SLOTS-1],row_last[0:SLOTS-1];
    logic [4:0] module_size[0:SLOTS-1];
    logic [3:0] horizontal_hits[0:SLOTS-1],vertical_hits[0:SLOTS-1];
    logic black_now;
    integer dx,dy,pad,corner_x,corner_y,left_edge,right_edge,top_edge,bottom_edge;
    integer proposed_score,largest_module,smallest_module;
    logic signed [9:0] ux,uy,vx,vy;
    logic signed [20:0] dot;
    logic signed [20:0] length_u,length_v;
    logic eligible;
    always_comb begin
        intensity_sum={1'b0,minimum}+{1'b0,maximum};
        black_now=(pos < (vertical ? FRAME_H:FRAME_W)) && read_gray<threshold;
        dx=hit_x-int'(center_x[slot]); if(dx<0) dx=-dx;
        dy=hit_y-int'(row_last[slot]); if(dy<0) dy=-dy;
        largest_module=module_size[a]; smallest_module=module_size[a];
        if(module_size[b]>largest_module) largest_module=module_size[b];
        if(module_size[c]>largest_module) largest_module=module_size[c];
        if(module_size[b]<smallest_module) smallest_module=module_size[b];
        if(module_size[c]<smallest_module) smallest_module=module_size[c];
        eligible=a!=b && a!=c && b!=c && a<used && b<used && c<used &&
          horizontal_hits[a]>=2 && horizontal_hits[b]>=2 && horizontal_hits[c]>=2 &&
          vertical_hits[a]>=2 && vertical_hits[b]>=2 && vertical_hits[c]>=2 &&
          smallest_module>0 && largest_module<=smallest_module*2;
        corner_x=int'(center_x[b])+int'(center_x[c])-int'(center_x[a]);
        corner_y=int'(center_y[b])+int'(center_y[c])-int'(center_y[a]);
        left_edge=corner_x;right_edge=corner_x;top_edge=corner_y;bottom_edge=corner_y;
        if(int'(center_x[a])<left_edge) left_edge=int'(center_x[a]);
        if(int'(center_x[b])<left_edge) left_edge=int'(center_x[b]);
        if(int'(center_x[c])<left_edge) left_edge=int'(center_x[c]);
        if(int'(center_x[a])>right_edge) right_edge=int'(center_x[a]);
        if(int'(center_x[b])>right_edge) right_edge=int'(center_x[b]);
        if(int'(center_x[c])>right_edge) right_edge=int'(center_x[c]);
        if(int'(center_y[a])<top_edge) top_edge=int'(center_y[a]);
        if(int'(center_y[b])<top_edge) top_edge=int'(center_y[b]);
        if(int'(center_y[c])<top_edge) top_edge=int'(center_y[c]);
        if(int'(center_y[a])>bottom_edge) bottom_edge=int'(center_y[a]);
        if(int'(center_y[b])>bottom_edge) bottom_edge=int'(center_y[b]);
        if(int'(center_y[c])>bottom_edge) bottom_edge=int'(center_y[c]);
        pad=largest_module*4;
        left_edge=left_edge-pad;right_edge=right_edge+pad;
        top_edge=top_edge-pad;bottom_edge=bottom_edge+pad;
        if(left_edge<0) left_edge=0; if(top_edge<0) top_edge=0;
        if(right_edge>=FRAME_W) right_edge=FRAME_W-1;
        if(bottom_edge>=FRAME_H) bottom_edge=FRAME_H-1;
        proposed_score=512+4*(int'(horizontal_hits[a])+int'(horizontal_hits[b])+
          int'(horizontal_hits[c])+int'(vertical_hits[a])+int'(vertical_hits[b])+int'(vertical_hits[c]));
    end
    always_ff @(posedge clk) begin
        if(!rst_n || frame_start) begin
            state<=IDLE;candidate_valid<=0;scan_done<=0;score<=0;
            x0<=0;y0<=0;x1<=0;y1<=0;
            minimum<=pixel_valid?gray:8'd255;maximum<=pixel_valid?gray:8'd0;threshold<=128;
            read_addr<=0;vertical<=0;line_no<=0;pos<=0;used<=0;slot<=0;
            a<=0;b<=0;c<=1;color<=0;r0<=0;r1<=0;r2<=0;r3<=0;r4<=0;
            hit_x<=0;hit_y<=0;hit_module<=0;ux<=0;uy<=0;vx<=0;vy<=0;
            dot<=0;length_u<=0;length_v<=0;
            for(i=0;i<SLOTS;i=i+1) begin
                center_x[i]<=0;center_y[i]<=0;row_first[i]<=0;row_last[i]<=0;
                module_size[i]<=0;horizontal_hits[i]<=0;vertical_hits[i]<=0;
            end
        end else begin
            scan_done<=0;
            if(pixel_valid) begin
                if(gray<minimum) minimum<=gray;
                if(gray>maximum) maximum<=gray;
            end
            case(state)
              IDLE: if(frame_end) state<=THRESHOLD;
              THRESHOLD: begin
                  threshold<=intensity_sum[8:1];
                  if(int'(maximum)-int'(minimum)<MIN_CONTRAST) state<=FINISH;
                  else state<=READ_REQ;
              end
              READ_REQ: begin
                  read_addr<=vertical ? pos*FRAME_W+line_no:line_no*FRAME_W+pos;
                  state<=READ_WAIT;
              end
              READ_WAIT: state<=CONSUME;
              CONSUME: begin
                  state<=ADVANCE;
                  if(pos==0) begin
                      color<=black_now;r0<=1;r1<=0;r2<=0;r3<=0;r4<=0;
                  end else if(black_now==color) r0<=r0+1'b1;
                  else begin
                      if(color && ratio_ok) begin
                          // Current r0 is the LAST dark run, not the first.
                          hit_x<=vertical ? line_no:pos-int'(r0)-int'(r1)-(int'(r2)+1)/2;
                          hit_y<=vertical ? pos-int'(r0)-int'(r1)-(int'(r2)+1)/2:line_no;
                          hit_module<=(int'(run_total)+3)/7;
                          slot<=0;state<=MATCH_SLOT;
                      end
                      r4<=r3;r3<=r2;r2<=r1;r1<=r0;r0<=1;color<=black_now;
                  end
              end
              MATCH_SLOT: begin
                  if(slot<used && hit_module*2>=module_size[slot] &&
                     hit_module<=module_size[slot]*2 &&
                     ((!vertical && dx<=hit_module && dy<=hit_module*2) ||
                      (vertical && dx<=hit_module*2 &&
                       hit_y>=int'(row_first[slot])-hit_module*2 &&
                       hit_y<=int'(row_last[slot])+hit_module*2))) begin
                      if(vertical) begin
                          center_y[slot]<=hit_y[7:0];
                          if(vertical_hits[slot]!=15) vertical_hits[slot]<=vertical_hits[slot]+1'b1;
                      end else begin
                          row_last[slot]<=hit_y[7:0];
                          if(horizontal_hits[slot]!=15) horizontal_hits[slot]<=horizontal_hits[slot]+1'b1;
                      end
                      state<=ADVANCE;
                  end else if(slot+1<used) slot<=slot+1;
                  else begin
                      if(!vertical && used<SLOTS) begin
                          center_x[used]<=hit_x[7:0];center_y[used]<=hit_y[7:0];
                          row_first[used]<=hit_y[7:0];row_last[used]<=hit_y[7:0];
                          module_size[used]<=hit_module[4:0];horizontal_hits[used]<=1;vertical_hits[used]<=0;
                          used<=used+1;
                      end
                      state<=ADVANCE;
                  end
              end
              ADVANCE: begin
                  if(pos==(vertical ? FRAME_H:FRAME_W)) begin
                      pos<=0;
                      if(line_no==(vertical ? FRAME_W-1:FRAME_H-1)) begin
                          line_no<=0;
                          if(vertical) state<=TRIPLE;
                          else begin vertical<=1;state<=READ_REQ;end
                      end else begin line_no<=line_no+1;state<=READ_REQ;end
                  end else begin pos<=pos+1;state<=READ_REQ;end
              end
              TRIPLE: begin
                  if(used<3) state<=FINISH;
                  else state<=VECTORS;
              end
              VECTORS: begin
                  ux<=$signed({1'b0,center_x[b]})-$signed({1'b0,center_x[a]});
                  uy<=$signed({1'b0,center_y[b]})-$signed({1'b0,center_y[a]});
                  vx<=$signed({1'b0,center_x[c]})-$signed({1'b0,center_x[a]});
                  vy<=$signed({1'b0,center_y[c]})-$signed({1'b0,center_y[a]});
                  state<=LENGTHS;
              end
              LENGTHS: begin
                  length_u<=ux*ux+uy*uy;length_v<=vx*vx+vy*vy;dot<=ux*vx+uy*vy;
                  state<=CHECK;
              end
              CHECK: begin
                  if(eligible && length_u>=64*largest_module*largest_module &&
                     length_v>=64*largest_module*largest_module &&
                     length_u<=length_v*4 && length_v<=length_u*4 &&
                     (dot<0 ? -dot:dot)<=(length_u+length_v)/4 &&
                     left_edge<right_edge && top_edge<bottom_edge && proposed_score>score) begin
                      candidate_valid<=1;x0<=left_edge[8:0];y0<=top_edge[7:0];x1<=right_edge[8:0];y1<=bottom_edge[7:0];
                      score<=proposed_score[15:0];
                  end
                  if(c+1<used) begin c<=c+1;state<=VECTORS;end
                  else if(b+2<used) begin b<=b+1;c<=b+2;state<=VECTORS;end
                  else if(a+1<used) begin a<=a+1;b<=0;c<=1;state<=VECTORS;end
                  else state<=FINISH;
              end
              FINISH: begin scan_done<=1;state<=IDLE;end
              default: state<=IDLE;
            endcase
        end
    end
endmodule
