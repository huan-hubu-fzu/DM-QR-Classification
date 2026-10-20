`timescale 1ns/1ps
module threshold_bit_packer(
 input logic signed[63:0]accumulator,
 input logic signed[31:0]threshold,
 input logic direction_le,
 input logic[5:0]bit_index,
 input logic[63:0]word_in,
 output logic decision,
 output logic[63:0]word_out
);
 always_comb begin
  decision=direction_le?(accumulator<=threshold):(accumulator>=threshold);
  word_out=word_in;
  word_out[bit_index]=decision;
 end
endmodule
