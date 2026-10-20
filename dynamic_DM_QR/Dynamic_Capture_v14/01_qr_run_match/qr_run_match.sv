`timescale 1ns/1ps
// Five consecutive dark/light/dark/light/dark runs, oldest = r4.
// Cross-multiplication avoids variable division in the ratio comparators.
module qr_run_match (
    input logic [8:0] r0,r1,r2,r3,r4,
    output logic match,
    output logic [11:0] total
);
    always_comb begin
        total={3'b0,r0}+{3'b0,r1}+{3'b0,r2}+{3'b0,r3}+{3'b0,r4};
        match=total>=7 && total<=112 &&
          r0!=0 && r1!=0 && r2!=0 && r3!=0 && r4!=0 &&
          r0*14>=total && r0*14<=total*3 &&
          r1*14>=total && r1*14<=total*3 &&
          r3*14>=total && r3*14<=total*3 &&
          r4*14>=total && r4*14<=total*3 &&
          r2*14>=total*4 && r2*14<=total*8;
    end
endmodule
