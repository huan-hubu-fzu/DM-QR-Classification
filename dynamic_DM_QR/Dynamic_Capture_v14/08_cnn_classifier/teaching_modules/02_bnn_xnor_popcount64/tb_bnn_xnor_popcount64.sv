`timescale 1ns/1ps
module tb_bnn_xnor_popcount64;
 logic[63:0] activation_bits,weight_bits;logic[6:0]equal_count;logic signed[7:0]dot_product;
 bnn_xnor_popcount64 dut(.*);
 task automatic check(input logic[63:0]a,w,input integer ec,dp);
  begin activation_bits=a;weight_bits=w;#1;
   if(equal_count!==ec||dot_product!==dp)$fatal(1,"BNN got count=%0d dot=%0d",equal_count,dot_product);
  end
 endtask
 initial begin
  check(64'h0,64'h0,64,64);check(64'h0,~64'h0,0,-64);
  check(64'hAAAA_AAAA_AAAA_AAAA,64'hFFFF_FFFF_FFFF_FFFF,32,0);
  check(64'hFFFF_0000_FFFF_0000,64'hFFFF_0000_0000_FFFF,32,0);
  $display("[BNN XNOR POPCOUNT64 PASS]");$finish;
 end
endmodule
