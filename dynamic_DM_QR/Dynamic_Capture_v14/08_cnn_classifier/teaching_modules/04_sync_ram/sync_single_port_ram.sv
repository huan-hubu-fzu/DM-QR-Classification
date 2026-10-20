`timescale 1ns/1ps
module sync_single_port_ram #(parameter integer AW=4,DW=8)(
 input logic clk,input logic we,input logic[AW-1:0]addr,
 input logic[DW-1:0]wdata,output logic[DW-1:0]rdata
);
 logic[DW-1:0]mem[0:(1<<AW)-1];
 always_ff@(posedge clk)begin
  if(we)mem[addr]<=wdata;
  rdata<=mem[addr];
 end
endmodule
