`timescale 1ns/1ps
module requant_u8 #(parameter integer SHIFT=8)(
 input logic signed[63:0] accumulator,
 input logic signed[31:0] multiplier,
 input logic signed[63:0] bias,
 output logic[7:0] quantized
);
 logic signed[63:0]scaled,offset,rounded;
 always_comb begin
  scaled=accumulator*multiplier+bias;
  if(SHIFT==0)rounded=scaled;
  else begin
   offset=64'sd1<<<(SHIFT-1);
   if(scaled>=0)rounded=(scaled+offset)>>>SHIFT;
   else rounded=-(((-scaled)+offset)>>>SHIFT);
  end
  if(rounded<0)quantized=8'd0;
  else if(rounded>255)quantized=8'd255;
  else quantized=rounded[7:0];
 end
endmodule
