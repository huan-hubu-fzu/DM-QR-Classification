`timescale 1ns/1ps
module int8_simd8_mac (
    input  logic [63:0] act_u8x8,
    input  logic [63:0] weight_i8x8,
    output logic signed [31:0] partial_sum
);
    integer lane;
    always_comb begin
        partial_sum = 32'sd0;
        for (lane=0; lane<8; lane=lane+1)
            partial_sum = partial_sum +
                $signed({1'b0,act_u8x8[lane*8 +: 8]}) *
                $signed(weight_i8x8[lane*8 +: 8]);
    end
endmodule
