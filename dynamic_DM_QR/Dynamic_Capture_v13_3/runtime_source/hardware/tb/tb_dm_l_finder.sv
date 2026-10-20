`timescale 1ns/1ps
module tb_dm_l_finder;
 logic clk=0,rst_n=0,fs=0,fe=0,pv=0; logic [8:0] x; logic [7:0] y,g;
 logic valid,done; logic [8:0] x0,x1; logic [7:0] y0,y1; logic [15:0] score;
 always #5 clk=~clk;
 dm_l_finder dut(.clk,.rst_n,.frame_start(fs),.frame_end(fe),.pixel_valid(pv),
  .pixel_x(x),.pixel_y(y),.gray(g),.candidate_valid(valid),.scan_done(done),
  .x0,.y0,.x1,.y1,.score);
 task frame(input bit dm);
   integer ix,iy; bit black;
   begin
    for(iy=0;iy<128;iy=iy+1) for(ix=0;ix<128;ix=ix+1) begin
      black=0;
      if(dm&&ix==32&&iy>=32&&iy<=95) black=1;
      if(dm&&iy==95&&ix>=32&&ix<=95) black=1;
      if(dm&&iy==32&&ix>=32&&ix<=95&&(((ix-32)/4)&1)==0) black=1;
      if(dm&&ix==95&&iy>=32&&iy<=95&&(((iy-32)/4)&1)==0) black=1;
      if(dm&&ix>32&&ix<95&&iy>32&&iy<95&&(((ix/5)+(iy/5))&1)) black=1;
      @(negedge clk);pv=1;x=ix;y=iy;g=black?8'd15:8'd240;fs=(ix==0&&iy==0);fe=0;
    end
    @(negedge clk);pv=0;fs=0;fe=1;@(negedge clk);fe=0;
   end
 endtask
 initial begin
  repeat(3)@(negedge clk);rst_n=1;frame(1);@(posedge clk);
  if(!valid)$fatal(1,"DM L finder missed synthetic code");
  $display("[DM LOCATOR PASS] L finder box %0d,%0d..%0d,%0d",x0,y0,x1,y1);
  @(negedge clk);rst_n=0;repeat(2)@(negedge clk);rst_n=1;frame(0);@(posedge clk);
  if(valid)$fatal(1,"DM L finder accepted uniform background");
  $display("[DM LOCATOR PASS] uniform background rejected");$finish;
 end
endmodule
