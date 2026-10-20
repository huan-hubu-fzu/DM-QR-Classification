#pragma once
#include <ap_int.h>
#include <hls_stream.h>

void tiny_barcode_fp32_hls(
    hls::stream<ap_uint<8> > &input_stream,
    ap_uint<32> &logit0_bits,
    ap_uint<32> &logit1_bits,
    ap_uint<1> &class_id,
    ap_uint<32> &dbg_stem, ap_uint<32> &dbg_s10, ap_uint<32> &dbg_s11,
    ap_uint<32> &dbg_s20, ap_uint<32> &dbg_s21, ap_uint<32> &dbg_s22,
    ap_uint<32> &dbg_s30, ap_uint<32> &dbg_s31, ap_uint<32> &dbg_head);
