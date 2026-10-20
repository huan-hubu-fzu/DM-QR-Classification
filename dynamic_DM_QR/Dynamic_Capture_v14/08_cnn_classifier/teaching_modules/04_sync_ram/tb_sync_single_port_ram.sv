`timescale 1ns/1ps
module tb_sync_single_port_ram;
 logic clk=0,we=0;logic[3:0]addr=0;logic[7:0]wdata=0,rdata;
 always#5 clk=~clk;
 sync_single_port_ram dut(.*);
 initial begin
  @(negedge clk);we=1;addr=4'd3;wdata=8'hA5;
  @(negedge clk);we=0;addr=4'd3;
  @(negedge clk);if(rdata!==8'hA5)$fatal(1,"RAM read got %h",rdata);
  we=1;addr=4'd9;wdata=8'h3C;
  @(negedge clk);we=0;addr=4'd9;
  @(negedge clk);if(rdata!==8'h3C)$fatal(1,"RAM second read failed");
  $display("[SYNC RAM PASS]");$finish;
 end
endmodule
