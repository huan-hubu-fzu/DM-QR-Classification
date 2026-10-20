`timescale 1ns/1ps
module tb_matrix_candidate_locator;
  logic clk=0,rst_n=0,fs,fe,pv;
  logic [8:0] x; logic [7:0] y,g;
  logic valid,done; logic [8:0] x0,x1; logic [7:0] y0,y1; logic [15:0] score;
  always #5 clk=~clk;
  matrix_candidate_locator #(.FRAME_W(128),.FRAME_H(128)) dut(
    .clk,.rst_n,.frame_start(fs),.frame_end(fe),.pixel_valid(pv),
    .pixel_x(x),.pixel_y(y),.gray(g),.candidate_valid(valid),.scan_done(done),
    .candidate_x0(x0),.candidate_y0(y0),.candidate_x1(x1),.candidate_y1(y1),
    .candidate_score(score));
  task send_frame(input bit with_code);
    integer ix,iy;
    begin
      for(iy=0;iy<128;iy=iy+1) for(ix=0;ix<128;ix=ix+1) begin
        @(negedge clk); pv=1; x=ix; y=iy; fs=(ix==0&&iy==0); fe=0;
        g=(with_code && ix>=32&&ix<96&&iy>=32&&iy<96) ?
          (((ix/4+iy/4)&1)?8'd235:8'd20) : 8'd150;
      end
      @(negedge clk); pv=0; fs=0; fe=1;
      @(negedge clk); fe=0;
    end
  endtask
  initial begin #10000000; $fatal(1,"locator timeout"); end
  initial begin
    fs=0;fe=0;pv=0;x=0;y=0;g=0;
    repeat(3) @(negedge clk); rst_n=1;
    send_frame(1); wait(done); @(negedge clk); if(!valid) $fatal(1,"code candidate missed");
    // The locator preserves one 8-pixel quiet-border cell around the code.
    if(x0!=24 || y0!=24 || x1!=103 || y1!=103)
      $fatal(1,"padded ROI mismatch: got %0d,%0d..%0d,%0d",x0,y0,x1,y1);
    $display("[LOCATOR PASS] code-like matrix candidate box %0d,%0d..%0d,%0d",x0,y0,x1,y1);
    @(negedge clk); rst_n=0; repeat(2) @(negedge clk); rst_n=1;
    send_frame(0); wait(done); @(negedge clk); if(valid) $fatal(1,"uniform background false positive");
    $display("[LOCATOR PASS] uniform background rejected");
    $finish;
  end
endmodule
