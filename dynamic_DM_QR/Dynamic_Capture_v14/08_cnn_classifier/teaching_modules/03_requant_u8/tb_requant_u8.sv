`timescale 1ns/1ps
module tb_requant_u8;
 logic signed[63:0]accumulator,bias;logic signed[31:0]multiplier;logic[7:0]quantized;
 requant_u8 #(.SHIFT(8))dut(.*);
 task automatic check(input integer a,m,b,q);
  begin accumulator=a;multiplier=m;bias=b;#1;if(quantized!==q)$fatal(1,"requant got %0d expected %0d",quantized,q);end
 endtask
 initial begin
  check(100,256,0,100);check(100,128,0,50);check(1,128,0,1);
  check(-10,256,0,0);check(300,256,0,255);check(20,256,128,21);
  $display("[REQUANT U8 PASS]");$finish;
 end
endmodule
