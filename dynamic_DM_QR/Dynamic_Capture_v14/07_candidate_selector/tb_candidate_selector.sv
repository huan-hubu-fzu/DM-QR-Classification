`timescale 1ns/1ps

module tb_candidate_selector;
    logic texture_valid, border_valid, qr_valid;
    logic [8:0] texture_x0,texture_x1,border_x0,border_x1,qr_x0,qr_x1;
    logic [7:0] texture_y0,texture_y1,border_y0,border_y1,qr_y0,qr_y1;
    logic [15:0] texture_score,border_score,qr_score;
    logic selected_valid;
    logic [8:0] selected_x0,selected_x1;
    logic [7:0] selected_y0,selected_y1;
    logic [15:0] selected_score;
    logic [1:0] selected_evidence;

    candidate_selector dut (.*);

    task automatic clear_inputs;
        begin
            texture_valid=0; border_valid=0; qr_valid=0;
            texture_x0=0; texture_x1=0; texture_y0=0; texture_y1=0; texture_score=0;
            border_x0=0; border_x1=0; border_y0=0; border_y1=0; border_score=0;
            qr_x0=0; qr_x1=0; qr_y0=0; qr_y1=0; qr_score=0;
        end
    endtask

    initial begin
        clear_inputs(); #1;
        if(selected_valid!==0) $fatal(1,"blank input must be invalid");

        texture_valid=1; texture_x0=40;texture_x1=87;texture_y0=40;texture_y1=87;
        texture_score=100; #1;
        if(!selected_valid || selected_evidence!=2'd1)
            $fatal(1,"texture candidate was not selected");

        clear_inputs();
        border_valid=1;border_x0=32;border_x1=95;border_y0=32;border_y1=95;
        border_score={8'd100,8'd90}; #1;
        if(!selected_valid || selected_evidence!=2'd2)
            $fatal(1,"DM-border candidate was not selected");

        clear_inputs();
        qr_valid=1;qr_x0=24;qr_x1=103;qr_y0=24;qr_y1=103;qr_score=400; #1;
        if(!selected_valid || selected_evidence!=2'd3)
            $fatal(1,"QR candidate was not selected");

        texture_valid=1;texture_x0=40;texture_x1=87;texture_y0=40;texture_y1=87;
        texture_score=30; #1;
        if(selected_evidence!=2'd3) $fatal(1,"strong QR should beat weak texture");

        qr_x1=9'd130; #1;
        if(selected_evidence==2'd3) $fatal(1,"out-of-frame QR box was accepted");

        $display("[CANDIDATE SELECTOR PASS] blank, texture, DM, QR and invalid-box cases passed");
        $finish;
    end
endmodule
