#pragma once
#include <cstdint>
#include <vector>

namespace tiny_barcode_native_v1 {

struct NativeResult {
    float logit0 = 0.0f;
    float logit1 = 0.0f;
};

struct NativeProfileResult {
    NativeResult result;
    float logit0 = 0.0f;
    float logit1 = 0.0f;

    double stem_conv_ms = 0.0;
    double stem_maxpool_ms = 0.0;
    double stage1_0_conv_ms = 0.0;
    double stage1_1_conv_ms = 0.0;
    double stage1_maxpool_ms = 0.0;
    double stage2_0_conv_ms = 0.0;
    double stage2_1_pack_ms = 0.0;
    double stage2_1_bnn_ms = 0.0;
    double stage2_2_bnn_ms = 0.0;
    double stage2_maxpool_ms = 0.0;
    double stage3_0_conv_ms = 0.0;
    double stage3_1_pack_ms = 0.0;
    double stage3_1_bnn_ms = 0.0;
    double head_feature_ms = 0.0;
    double head_fc_ms = 0.0;
    double total_ms = 0.0;

    // Compatibility aliases for different local versions of bench_v5_full_native_profile.cpp.
    double stem_conv3x3_ms = 0.0;
    double stem_maxpool2x2_ms = 0.0;
    double stage1_0_conv3x3_ms = 0.0;
    double stage1_1_conv3x3_ms = 0.0;
    double stage1_maxpool2x2_ms = 0.0;
    double stage2_0_conv3x3_ms = 0.0;
    double stage2_1_pack_u8_to_bits_ms = 0.0;
    double stage2_1_w1a1_bits_to_bits_ms = 0.0;
    double stage2_2_w1a1_bits_to_u8_ms = 0.0;
    double stage2_1_w1a1_ms = 0.0;
    double stage2_2_w1a1_ms = 0.0;
    double stage2_maxpool2x2_ms = 0.0;
    double stage3_0_conv3x3_ms = 0.0;
    double stage3_1_pack_u8_to_bits_ms = 0.0;
    double stage3_1_w1a1_bits_to_u8_ms = 0.0;
    double stage3_1_w1a1_ms = 0.0;
    double head_feature_build_ms = 0.0;

    double stem_pool_ms = 0.0;
    double s10_conv_ms = 0.0;
    double s11_conv_ms = 0.0;
    double s1_pool_ms = 0.0;
    double s20_conv_ms = 0.0;
    double s21_pack_ms = 0.0;
    double s21_bnn_ms = 0.0;
    double s22_bnn_ms = 0.0;
    double s2_pool_ms = 0.0;
    double s30_conv_ms = 0.0;
    double s31_pack_ms = 0.0;
    double s31_bnn_ms = 0.0;
    double head_build_ms = 0.0;
    double total_profiled_ms = 0.0;
    double total_profile_ms = 0.0;
    double total = 0.0;
};

// input_i8 is one normalized grayscale image, CHW layout 1x128x128, int8 values [-128,127].
// Preprocess formula: x = gray / 127.5 - 1.0; q = clamp(round(x / (1/128)), -128, 127).
// This header is for the Path-A native schedule: stage1.0 stride2, stage2.0 stride1.
NativeResult forward_one_i8(const int8_t* input_i8);
NativeProfileResult forward_one_i8_profile(const int8_t* input_i8);

// Build-time kernel information for checking whether the fast AVX2 path is active.
int native_kernel_avx2_enabled();
const char* native_kernel_variant();

} // namespace tiny_barcode_native_v1
