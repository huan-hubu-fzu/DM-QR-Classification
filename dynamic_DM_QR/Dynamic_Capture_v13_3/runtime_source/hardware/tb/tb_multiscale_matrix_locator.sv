`timescale 1ns/1ps
module tb_multiscale_matrix_locator;
 logic clk=0,rst_n=0,frame_start=0,frame_end=0,pixel_valid=0;
 logic [8:0] pixel_x;logic [7:0] pixel_y,gray;
 logic candidate_valid,scan_done;logic [8:0] candidate_x0,candidate_x1;
 logic [7:0] candidate_y0,candidate_y1;logic [15:0] candidate_score;
 always #5 clk=~clk;
 multiscale_matrix_locator dut(.*);
 integer x,y;
 task send_small_soft_code;
  begin
   for(y=0;y<128;y=y+1)for(x=0;x<128;x=x+1)begin
    @(negedge clk);pixel_valid=1;pixel_x=x;pixel_y=y;
    frame_start=(x==0&&y==0);frame_end=0;
    // 24x24 code with only 36 gray levels of contrast: intentionally below
    // the coarse path's 48-level condition, but visible to the fine fallback.
    gray=(x>=48&&x<72&&y>=48&&y<72)?(((x/2+y/2)&1)?8'd146:8'd110):8'd128;
   end
   @(negedge clk);pixel_valid=0;frame_start=0;frame_end=1;
   @(negedge clk);frame_end=0;
  end
 endtask
 initial begin #20000000;$fatal(1,"multiscale timeout");end
 initial begin
  repeat(3)@(negedge clk);rst_n=1;send_small_soft_code();
  wait(scan_done);@(negedge clk);
  if(!candidate_valid)$fatal(1,"fine path missed small soft code");
  if(candidate_x0>48||candidate_y0>48||candidate_x1<71||candidate_y1<71)
   $fatal(1,"fine ROI does not contain code");
  if((candidate_x1-candidate_x0+1)>64||(candidate_y1-candidate_y0+1)>64)
   $fatal(1,"fine ROI expanded excessively");
  $display("[MULTISCALE PASS] fine fallback found small low-contrast code");$finish;
 end
endmodule
