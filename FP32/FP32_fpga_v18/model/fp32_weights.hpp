#pragma once
#include <ap_int.h>

extern const ap_uint<288> W_STEM_BANK0[32];
extern const ap_uint<32> B_STEM[32];
extern const ap_uint<288> W_S10_BANK0[1024];
extern const ap_uint<32> B_S10[32];
extern const ap_uint<288> W_S11_BANK0[1024];
extern const ap_uint<32> B_S11[32];
extern const ap_uint<288> W_S20_BANK0[1820];
extern const ap_uint<288> W_S20_BANK1[228];
extern const ap_uint<32> B_S20[64];
extern const ap_uint<288> W_S21_BANK0[1820];
extern const ap_uint<288> W_S21_BANK1[1820];
extern const ap_uint<288> W_S21_BANK2[456];
extern const ap_uint<32> B_S21[64];
extern const ap_uint<288> W_S22_BANK0[1820];
extern const ap_uint<288> W_S22_BANK1[1820];
extern const ap_uint<288> W_S22_BANK2[456];
extern const ap_uint<32> B_S22[64];
extern const ap_uint<288> W_S30_BANK0[1820];
extern const ap_uint<288> W_S30_BANK1[1820];
extern const ap_uint<288> W_S30_BANK2[1820];
extern const ap_uint<288> W_S30_BANK3[1820];
extern const ap_uint<288> W_S30_BANK4[912];
extern const ap_uint<32> B_S30[128];
extern const ap_uint<288> W_S31_BANK0[1820];
extern const ap_uint<288> W_S31_BANK1[1820];
extern const ap_uint<288> W_S31_BANK2[1820];
extern const ap_uint<288> W_S31_BANK3[1820];
extern const ap_uint<288> W_S31_BANK4[1820];
extern const ap_uint<288> W_S31_BANK5[1820];
extern const ap_uint<288> W_S31_BANK6[1820];
extern const ap_uint<288> W_S31_BANK7[1820];
extern const ap_uint<288> W_S31_BANK8[1820];
extern const ap_uint<288> W_S31_BANK9[4];
extern const ap_uint<32> B_S31[128];
extern const ap_uint<32> W_HEAD[1408];
extern const ap_uint<32> B_HEAD[2];

ap_uint<32> fp32_weight_read(ap_uint<4> layer, ap_uint<18> index);
ap_uint<288> fp32_weight_read9(ap_uint<4> layer, ap_uint<18> index);
