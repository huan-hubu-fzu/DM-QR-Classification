`timescale 1ns/1ps
module tb_int8_simd8_mac;
    logic [63:0] act_u8x8,weight_i8x8;
    logic signed [31:0] partial_sum;
    int i;
    int expected;
    int acts[0:7];
    int weights[0:7];
    int8_simd8_mac dut(.*);
    task automatic apply_and_check;
        begin
            act_u8x8='0;weight_i8x8='0;expected=0;
            for(i=0;i<8;i=i+1)begin
                act_u8x8[i*8 +: 8]=acts[i][7:0];
                weight_i8x8[i*8 +: 8]=weights[i][7:0];
                expected=expected+acts[i]*weights[i];
            end
            #1;
            if(partial_sum!==expected)$fatal(1,"SIMD8 got %0d expected %0d",partial_sum,expected);
        end
    endtask
    initial begin
        for(i=0;i<8;i=i+1)begin acts[i]=i+1;weights[i]=1;end
        apply_and_check();
        for(i=0;i<8;i=i+1)begin acts[i]=255;weights[i]=-128;end
        apply_and_check();
        acts[0]=3;acts[1]=7;acts[2]=11;acts[3]=19;acts[4]=23;acts[5]=31;acts[6]=41;acts[7]=53;
        weights[0]=-2;weights[1]=4;weights[2]=-6;weights[3]=8;weights[4]=-10;weights[5]=12;weights[6]=-14;weights[7]=16;
        apply_and_check();
        $display("[INT8 SIMD8 MAC PASS]");$finish;
    end
endmodule
