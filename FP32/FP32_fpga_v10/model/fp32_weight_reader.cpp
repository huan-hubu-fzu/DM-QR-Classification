#include "fp32_weights.hpp"

ap_uint<32> fp32_weight_read(ap_uint<4> layer, ap_uint<18> index) {
#pragma HLS INLINE
  switch (layer) {
    case 0:
      if (index < 288) {
        ap_uint<18> local = index - 0;
        ap_uint<288> word = W_STEM_BANK0[local / 9];
        return word >> ((local % 9) * 32);
      }
      return 0;
    case 1:
      if (index < 9216) {
        ap_uint<18> local = index - 0;
        ap_uint<288> word = W_S10_BANK0[local / 9];
        return word >> ((local % 9) * 32);
      }
      return 0;
    case 2:
      if (index < 9216) {
        ap_uint<18> local = index - 0;
        ap_uint<288> word = W_S11_BANK0[local / 9];
        return word >> ((local % 9) * 32);
      }
      return 0;
    case 3:
      if (index < 16384) {
        ap_uint<18> local = index - 0;
        ap_uint<288> word = W_S20_BANK0[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 18432) {
        ap_uint<18> local = index - 16384;
        ap_uint<288> word = W_S20_BANK1[local / 9];
        return word >> ((local % 9) * 32);
      }
      return 0;
    case 4:
      if (index < 16384) {
        ap_uint<18> local = index - 0;
        ap_uint<288> word = W_S21_BANK0[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 32768) {
        ap_uint<18> local = index - 16384;
        ap_uint<288> word = W_S21_BANK1[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 36864) {
        ap_uint<18> local = index - 32768;
        ap_uint<288> word = W_S21_BANK2[local / 9];
        return word >> ((local % 9) * 32);
      }
      return 0;
    case 5:
      if (index < 16384) {
        ap_uint<18> local = index - 0;
        ap_uint<288> word = W_S22_BANK0[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 32768) {
        ap_uint<18> local = index - 16384;
        ap_uint<288> word = W_S22_BANK1[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 36864) {
        ap_uint<18> local = index - 32768;
        ap_uint<288> word = W_S22_BANK2[local / 9];
        return word >> ((local % 9) * 32);
      }
      return 0;
    case 6:
      if (index < 16384) {
        ap_uint<18> local = index - 0;
        ap_uint<288> word = W_S30_BANK0[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 32768) {
        ap_uint<18> local = index - 16384;
        ap_uint<288> word = W_S30_BANK1[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 49152) {
        ap_uint<18> local = index - 32768;
        ap_uint<288> word = W_S30_BANK2[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 65536) {
        ap_uint<18> local = index - 49152;
        ap_uint<288> word = W_S30_BANK3[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 73728) {
        ap_uint<18> local = index - 65536;
        ap_uint<288> word = W_S30_BANK4[local / 9];
        return word >> ((local % 9) * 32);
      }
      return 0;
    case 7:
      if (index < 16384) {
        ap_uint<18> local = index - 0;
        ap_uint<288> word = W_S31_BANK0[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 32768) {
        ap_uint<18> local = index - 16384;
        ap_uint<288> word = W_S31_BANK1[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 49152) {
        ap_uint<18> local = index - 32768;
        ap_uint<288> word = W_S31_BANK2[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 65536) {
        ap_uint<18> local = index - 49152;
        ap_uint<288> word = W_S31_BANK3[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 81920) {
        ap_uint<18> local = index - 65536;
        ap_uint<288> word = W_S31_BANK4[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 98304) {
        ap_uint<18> local = index - 81920;
        ap_uint<288> word = W_S31_BANK5[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 114688) {
        ap_uint<18> local = index - 98304;
        ap_uint<288> word = W_S31_BANK6[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 131072) {
        ap_uint<18> local = index - 114688;
        ap_uint<288> word = W_S31_BANK7[local / 9];
        return word >> ((local % 9) * 32);
      }
      else if (index < 147456) {
        ap_uint<18> local = index - 131072;
        ap_uint<288> word = W_S31_BANK8[local / 9];
        return word >> ((local % 9) * 32);
      }
      return 0;
    case 8:
      if (index < 1408) {
        ap_uint<18> local = index - 0;
        return W_HEAD[local];
      }
      return 0;
    default: return 0;
  }
}
