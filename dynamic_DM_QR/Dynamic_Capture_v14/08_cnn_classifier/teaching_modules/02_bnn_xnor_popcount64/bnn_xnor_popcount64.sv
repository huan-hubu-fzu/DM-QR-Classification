`timescale 1ns/1ps
module bnn_xnor_popcount64(
    input logic [63:0] activation_bits,
    input logic [63:0] weight_bits,
    output logic [6:0] equal_count,
    output logic signed [7:0] dot_product
);
    logic [63:0] same_bits;
    integer i;
    integer count;
    always_comb begin
        same_bits=~(activation_bits^weight_bits);
        count=0;
        for(i=0;i<64;i=i+1)count=count+same_bits[i];
        equal_count=count[6:0];
        dot_product=$signed({1'b0,count[6:0]})*2-8'sd64;
    end
endmodule
