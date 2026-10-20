`timescale 1ns/1ps
// V10 unified candidate arbitration.  Structure detectors propose regions;
// this block never labels them QR or Data Matrix.  It only selects the most
// plausible matrix-code ROI, preferring high evidence and proximity to centre.
module candidate_selector #(
    parameter integer CX = 64,
    parameter integer CY = 64,
    parameter integer MIN_RANK = 40
) (
    input  logic        texture_valid,
    input  logic [8:0]  texture_x0, texture_x1,
    input  logic [7:0]  texture_y0, texture_y1,
    input  logic [15:0] texture_score,
    input  logic        border_valid,
    input  logic [8:0]  border_x0, border_x1,
    input  logic [7:0]  border_y0, border_y1,
    input  logic [15:0] border_score,
    input  logic        qr_valid,
    input  logic [8:0]  qr_x0, qr_x1,
    input  logic [7:0]  qr_y0, qr_y1,
    input  logic [15:0] qr_score,
    output logic        selected_valid,
    output logic [8:0]  selected_x0, selected_x1,
    output logic [7:0]  selected_y0, selected_y1,
    output logic [15:0] selected_score,
    output logic [1:0]  selected_evidence
);
    logic texture_ok,border_ok,qr_ok;
    integer qcx,qcy,qd,q_rank;
    integer tcx, tcy, bcx, bcy, td, bd;
    integer t_evidence, b_evidence, t_rank, b_rank;
    always_comb begin
        texture_ok=texture_valid && texture_x1>=texture_x0 && texture_y1>=texture_y0 &&
          (int'(texture_x1)-int'(texture_x0)+1)*(int'(texture_y1)-int'(texture_y0)+1)<=9830;
        border_ok=border_valid && border_x1>=border_x0 && border_y1>=border_y0 &&
          (int'(border_x1)-int'(border_x0)+1)*(int'(border_y1)-int'(border_y0)+1)<=9830;
        tcx = (texture_x0 + texture_x1) >> 1;
        tcy = (texture_y0 + texture_y1) >> 1;
        bcx = (border_x0 + border_x1) >> 1;
        bcy = (border_y0 + border_y1) >> 1;
        td = ((tcx > CX) ? tcx-CX : CX-tcx) + ((tcy > CY) ? tcy-CY : CY-tcy);
        bd = ((bcx > CX) ? bcx-CX : CX-bcx) + ((bcy > CY) ? bcy-CY : CY-bcy);
        // Normalize three heuristic score scales before arbitration.
        // Scores are engineering ranks, not calibrated probabilities.
        // No hidden QR flag in texture_score. QR has its own valid/ROI ports.
        t_evidence = (texture_score > 127 ? 127 : int'(texture_score)) << 3;
        b_evidence = ((border_score[15:8] < border_score[7:0]) ?
                      border_score[15:8] : border_score[7:0]) << 3;
        // Centre distance is a soft preference, not a hard rejection rule.
        t_rank = t_evidence - (td << 1);
        b_rank = b_evidence - (bd << 1);
        qr_ok=qr_valid && qr_x1>qr_x0 && qr_y1>qr_y0 && qr_x1<128 && qr_y1<128;
        qcx=(int'(qr_x0)+int'(qr_x1))>>1;
        qcy=(int'(qr_y0)+int'(qr_y1))>>1;
        qd=(qcx>CX?qcx-CX:CX-qcx)+(qcy>CY?qcy-CY:CY-qcy);
        q_rank=int'(qr_score)-(qd<<1);
        selected_valid = 1'b0;
        selected_x0 = 0; selected_y0 = 0; selected_x1 = 0; selected_y1 = 0;
        selected_score = 0; selected_evidence = 0;
        if (texture_ok && t_rank >= MIN_RANK &&
            (!border_ok || t_rank >= b_rank)) begin
            selected_valid = 1'b1;
            selected_x0 = texture_x0; selected_y0 = texture_y0;
            selected_x1 = texture_x1; selected_y1 = texture_y1;
            selected_score = texture_score; selected_evidence = 2'd1;
        end else if (border_ok && b_rank >= MIN_RANK) begin
            selected_valid = 1'b1;
            selected_x0 = border_x0; selected_y0 = border_y0;
            selected_x1 = border_x1; selected_y1 = border_y1;
            selected_score = b_evidence[15:0]; selected_evidence = 2'd2;
        end
        // Only a cross-checked three-finder proposal can take this branch.
        // Evidence source is NOT the final CNN class.
        if(qr_ok && q_rank>=MIN_RANK &&
           (!texture_ok || q_rank>=t_rank) && (!border_ok || q_rank>=b_rank)) begin
            selected_valid=1;
            selected_x0=qr_x0;selected_y0=qr_y0;selected_x1=qr_x1;selected_y1=qr_y1;
            selected_score=qr_score;selected_evidence=2'd3;
        end
    end
endmodule
