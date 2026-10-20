`timescale 1ns/1ps
module tb_threshold_bit_packer;
 logic signed[63:0]accumulator;logic signed[31:0]threshold;logic direction_le;
 logic[5:0]bit_index;logic[63:0]word_in,word_out;logic decision;
 threshold_bit_packer dut(.*);
 initial begin
  word_in=0;bit_index=5;accumulator=20;threshold=10;direction_le=0;#1;
  if(!decision||word_out!==64'h20)$fatal(1,"GE pack failed");
  word_in=~64'h0;bit_index=5;accumulator=5;threshold=10;direction_le=0;#1;
  if(decision||word_out[5]!==0)$fatal(1,"GE clear failed");
  word_in=0;bit_index=9;accumulator=-3;threshold=0;direction_le=1;#1;
  if(!decision||word_out!==64'h200)$fatal(1,"LE pack failed");
  $display("[THRESHOLD BIT PACKER PASS]");$finish;
 end
endmodule
