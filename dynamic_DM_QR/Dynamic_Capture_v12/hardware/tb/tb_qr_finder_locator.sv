`timescale 1ns/1ps
module tb_qr_finder_locator;
    logic clk=0,rst_n=0,fs=0,fe=0,pv=0;
    logic [8:0] x=0;
    logic [7:0] y=0,g=255;
    logic valid,done,selected;
    logic [8:0] x0,x1,sx0,sx1;
    logic [7:0] y0,y1,sy0,sy1;
    logic [15:0] score,ss;
    logic [1:0] source;
    always #5 clk=~clk;
    qr_finder_locator dut(.clk,.rst_n,.frame_start(fs),.frame_end(fe),
      .pixel_valid(pv),.pixel_x(x),.pixel_y(y),.gray(g),
      .candidate_valid(valid),.scan_done(done),.x0,.x1,.y0,.y1,.score);
    // No texture or DM evidence: this explicitly tests that QR reaches output.
    candidate_selector arb(.texture_valid(1'b0),.texture_x0(9'd0),.texture_x1(9'd0),
      .texture_y0(8'd0),.texture_y1(8'd0),.texture_score(16'd0),
      .border_valid(1'b0),.border_x0(9'd0),.border_x1(9'd0),
      .border_y0(8'd0),.border_y1(8'd0),.border_score(16'd0),
      .qr_valid(valid),.qr_x0(x0),.qr_x1(x1),.qr_y0(y0),.qr_y1(y1),.qr_score(score),
      .selected_valid(selected),.selected_x0(sx0),.selected_x1(sx1),
      .selected_y0(sy0),.selected_y1(sy1),.selected_score(ss),.selected_evidence(source));
    function automatic bit finder(input integer px,py,ox,oy,m);
        integer u,v;
        begin
            u=(px-ox)/m;v=(py-oy)/m;
            finder=px>=ox && py>=oy && px<ox+7*m && py<oy+7*m &&
              (u==0 || u==6 || v==0 || v==6 || (u>=2 && u<=4 && v>=2 && v<=4));
        end
    endfunction
    task automatic check_frame(input integer kind,input bit expected);
        integer ix,iy,px,py;bit dark;
        begin
            @(negedge clk);fs=1;pv=0;
            @(negedge clk);fs=0;
            for(iy=0;iy<128;iy=iy+1) for(ix=0;ix<128;ix=ix+1) begin
                @(negedge clk);pv=1;x=ix;y=iy;
                fs=(ix==0 && iy==0);fe=(ix==127 && iy==127);
                px=kind==3?iy:ix;py=kind==3?127-ix:iy;
                dark=finder(px,py,24,24,3);
                if(kind!=2) dark=dark||finder(px,py,80,24,3)||finder(px,py,24,80,3);
                if(kind==0) dark=0;
                if(kind==4) dark=(ix%8<4);
                g=kind==5 ? (dark?18:58):(dark?20:235);
            end
            @(negedge clk);pv=0;fe=0;fs=0;
            @(negedge clk);fe=0;
            wait(done);@(negedge clk);
            if(valid!==expected) $fatal(1,"QR case %0d valid=%b expected=%b",kind,valid,expected);
            if(expected && (!selected || source!=3 || sx0!=x0 || sy0!=y0 || sx1!=x1 || sy1!=y1))
                $fatal(1,"QR candidate disconnected from arbitration");
            if(expected && (x0>(kind==3?27:24) || y0>24 || x1<(kind==3?103:100) || y1<100))
                $fatal(1,"QR incomplete bounds %0d,%0d..%0d,%0d",x0,y0,x1,y1);
            $display("QR case %0d PASS valid=%b source=%0d box=%0d,%0d..%0d,%0d",kind,valid,source,x0,y0,x1,y1);
        end
    endtask
    initial begin #20000000;$fatal(1,"QR timeout");end
    initial begin
        repeat(3) @(negedge clk);rst_n=1;
        check_frame(1,1);check_frame(0,0);check_frame(2,0);
        check_frame(3,1);check_frame(4,0);check_frame(5,1);
        $display("[QR PATH PASS] geometry, darkness, negatives, reset and arbitration");$finish;
    end
endmodule
