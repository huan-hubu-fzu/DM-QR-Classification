`timescale 1ns/1ps
module layer_loop_controller #(
 parameter integer OUT_H=2,OUT_W=3,OUT_C=4,K=3,CHANNEL_GROUPS=2
)(input logic clk,rst_n,start,
 output logic busy,issue_valid,done,
 output integer oh,ow,oc,ky,kx,cg);
 always_ff@(posedge clk)begin
  if(!rst_n)begin busy<=0;issue_valid<=0;done<=0;oh<=0;ow<=0;oc<=0;ky<=0;kx<=0;cg<=0;end
  else begin
   done<=0;issue_valid<=0;
   if(!busy)begin
    if(start)begin busy<=1;issue_valid<=1;oh<=0;ow<=0;oc<=0;ky<=0;kx<=0;cg<=0;end
   end else begin
    issue_valid<=1;
    if(cg+1<CHANNEL_GROUPS)cg<=cg+1;
    else begin cg<=0;
     if(kx+1<K)kx<=kx+1;
     else begin kx<=0;
      if(ky+1<K)ky<=ky+1;
      else begin ky<=0;
       if(oc+1<OUT_C)oc<=oc+1;
       else begin oc<=0;
        if(ow+1<OUT_W)ow<=ow+1;
        else begin ow<=0;
         if(oh+1<OUT_H)oh<=oh+1;
         else begin busy<=0;issue_valid<=0;done<=1;end
        end
       end
      end
     end
    end
   end
  end
 end
endmodule
