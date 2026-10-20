`timescale 1ns/1ps
module tb_qr_run_match;
    logic [8:0] r0,r1,r2,r3,r4;
    logic match;
    logic [11:0] total;
    
    qr_run_match dut(
            .r0(r0),
            .r1(r1),
            .r2(r2),
            .r3(r3),
            .r4(r4),
            .match(match),
            .total(total)
            );

    task automatic check_case(
        input logic [8:0] a0,a1,a2,a3,a4,
        input logic expected_match,
        input logic [11:0] expected_total
    );
        begin
            r0=a0;r1=a1;r2=a2;r3=a3;r4=a4;
            #1;
            if(total !== expected_total || match !== expected_match)
                begin
                    $fatal(
                        1,
                        "FAIL runs=%0d,%0d,%0d,%0d,%0d,total=%0d/%0d,match=%0b/%0b",
                                    r0,r1,r2,r3,r4,
                                    total,expected_total,
                                    match,expected_match
                        );
                end      
            else 
                begin    
                    $display(
                        "PASS,runs=%0d,%0d,%0d,%0d,%0d,total=%0d,match=%0b",
                                    r0,r1,r2,r3,r4,
                                    total,
                                    match
                        );                                        
                end
        end
    endtask
    
    initial begin
        check_case(4,4,12,4,4,1'b1,12'd28);
        check_case(8,8,24,8,8,1'b1,12'd56);
        check_case(4,4,4,4,4,1'b0,12'd20);
        check_case(4,0,12,4,4,1'b0,12'd24);
        check_case(1,1,3,1,1,1'b1,12'd7);
        check_case(20,20,60,20,20,1'b0,12'd140);
        check_case(5,5,7,5,5,5'b0,12'd27);
        
        $display("[QR RUN MATCH PASS]");
        $finish;
    end
endmodule    