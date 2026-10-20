`timescale 1ns/1ps

module tb_texture_components;
    logic clk=0,rst_n=0,start=0,done,valid;
    logic [255:0] mask='0;
    logic [8:0]x0,x1;
    logic [7:0]y0,y1;
    logic [15:0]score;
    
    always #5 clk=~clk;
    
    texture_components dut(.*);
    
    integer x,y;
    
    task run_mask;
        begin 
            @(negedge clk);
                start = 1;
            @(negedge clk);
                start = 0;
            wait(done);
            @(negedge clk);
        end    
    endtask

    initial begin
        #1000000;
        $fatal(1,"component timeout");    
    end
    
    initial begin
        repeat(3) @(posedge clk);
            rst_n=1;
        for(y=6;y<10;y=y+1)
        for(x=6;x<10;x=x+1)    
        mask[y*16+x]=1;
        
        mask[0]=1;mask[15]=1;mask[240]=1;mask[255]=1;
            run_mask();
                if(!valid || x0!=40 || x1!=87 || y0!=40 || y1!=87)
                    $fatal(1,"component ROI mismatch: got %0d,%0d..%0d,%0d expected 40,40..87,87",x0,y0,x0,y1);    
        mask='1;
            run_mask();
                if(valid)
                    $fatal(1,"full-frame texture accepted");
        mask='0;
            run_mask();
                if(valid)
                    $fatal(1,"blank accepted");        
        
        $display("[COMPONENT PASS] local ROI, full-frame and blank checks");
        
        $finish;
    end
endmodule    