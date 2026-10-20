`timescale 1ns/1ps

// 本测试只做板级顶层的“连接/编译冒烟检查”。
// 真正的JTAG事务依赖Xilinx BSCANE2原语和硬件管理器，最终仍需综合及上板验证。
module tb_board_top_compile;
    logic sysclk_p=0;
    logic sysclk_n=1;
    logic key1_n=0;
    logic led1,led2,led3,led4;

    always #5 begin
        sysclk_p = ~sysclk_p;
        sysclk_n = ~sysclk_n;
    end

    tiny_barcode_mk7325fa_jtag_top dut (.*);

    initial begin
        #100 key1_n=1;
        #500;
        $display("[BOARD TOP SMOKE PASS] top-level elaborated and clock/reset ran");
        $finish;
    end
endmodule
