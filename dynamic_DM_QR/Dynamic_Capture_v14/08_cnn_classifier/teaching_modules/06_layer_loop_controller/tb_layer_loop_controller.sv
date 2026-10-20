`timescale 1ns/1ps
module tb_layer_loop_controller;
 logic clk=0,rst_n=0,start=0,busy,issue_valid,done;integer oh,ow,oc,ky,kx,cg,count;
 always#5 clk=~clk;
 layer_loop_controller #(.OUT_H(2),.OUT_W(3),.OUT_C(4),.K(3),.CHANNEL_GROUPS(2))dut(.*);
 initial begin
  repeat(2)@(negedge clk);rst_n=1;@(negedge clk);start=1;@(negedge clk);start=0;
  count=0;while(!done)begin @(posedge clk);if(issue_valid)count=count+1;end
  if(count!==2*3*4*3*3*2)$fatal(1,"loop issued %0d expected 432",count);
  if(busy)$fatal(1,"busy not cleared");
  $display("[LAYER LOOP CONTROLLER PASS] issued %0d terms",count);$finish;
 end
 initial begin#100000;$fatal(1,"controller timeout");end
endmodule
