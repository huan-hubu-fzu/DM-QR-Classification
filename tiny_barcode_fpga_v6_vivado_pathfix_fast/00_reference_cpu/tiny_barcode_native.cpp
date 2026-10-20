#include "tiny_barcode_native.h"
#include "tiny_barcode_native_params.h"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <chrono>
#include <cstdlib>
#include <cstdio>
#include <limits>
#include <stdexcept>
#include <vector>

#if defined(_MSC_VER)
#include <intrin.h>
#endif

#if defined(__AVX2__) || (defined(_MSC_VER) && defined(__AVX2__))
#include <immintrin.h>
#define TB_USE_AVX2 1
#else
#define TB_USE_AVX2 0
#endif

namespace tiny_barcode_native_v1 {
namespace {

// Path-A spatial schedule used by the current checkpoint:
//   input 128x128
//   stem stride2        -> 64x64,  C=32
//   stage1.0 stride2    -> 32x32,  C=32
//   stage1.1 stride1    -> 32x32,  C=32
//   stage2.0 stride1    -> 32x32,  C=64, immediately threshold+bitpack
//   stage2.1/2 W1A1     -> 32x32,  C=64
//   stage3.0 stride2    -> 16x16,  C=128, immediately threshold+bitpack
//   stage3.1 W1A1       -> 16x16,  C=128
static constexpr int REF_STEM_H = 64;
static constexpr int REF_STEM_W = 64;
static constexpr int REF_STAGE1_H = 32;
static constexpr int REF_STAGE1_W = 32;
static constexpr int REF_STAGE2_H = 32;
static constexpr int REF_STAGE2_W = 32;
static constexpr int REF_STAGE3_H = 16;
static constexpr int REF_STAGE3_W = 16;
static constexpr int BNN64_MAX_DOT = 9 * 64;
static constexpr int BNN128_MAX_DOT = 9 * 128;

// v6 implementation note:
// Previous native code kept uint8 activations in CHW layout. That makes the dot
// product over input channels strided by H*W, so CPU SIMD cannot be used well.
// This file keeps uint8 activations in HWC layout between INT8 layers and packs
// INT8 weights from OIHW to O-HW-I once per thread. This is also FPGA-friendly:
// the math is still only 3x3 INT8 MAC, maxpool, XNOR-popcount BNN, average pool,
// and FC. No SE/attention/dynamic branch is introduced.

inline int idx_chw(int c, int h, int w, int H, int W) {
    return (c * H + h) * W + w;
}

inline int idx_hwc(int h, int w, int c, int W, int C) {
    return (h * W + w) * C + c;
}

inline bool str_eq_ci_ascii(const char* a, const char* b) {
    if (!a || !b) return false;
    while (*a && *b) {
        char ca = *a;
        char cb = *b;
        if (ca >= 'A' && ca <= 'Z') ca = static_cast<char>(ca - 'A' + 'a');
        if (cb >= 'A' && cb <= 'Z') cb = static_cast<char>(cb - 'A' + 'a');
        if (ca != cb) return false;
        ++a; ++b;
    }
    return *a == 0 && *b == 0;
}


enum class StemKernelMode {
    SIMPLE,
    SPLIT_BORDER,
    VECQ30
};

inline StemKernelMode stem_kernel_mode() {
    // V2.5 keeps the deployable arithmetic exactly the same as V2.4, but adds
    // a CPU-only AVX2 q30 requantization variant for the first stem layer.
    // Model weights/activations are unchanged: direct INT8 3x3 MAC + fixed-point
    // requantization.  The old V2.4 simple path remains available as v1/simple.
    const char* mode = std::getenv("TB_STEM_KERNEL");
    if (str_eq_ci_ascii(mode, "split") || str_eq_ci_ascii(mode, "splitborder") || str_eq_ci_ascii(mode, "v2")) {
        return StemKernelMode::SPLIT_BORDER;
    }
    if (str_eq_ci_ascii(mode, "v1") || str_eq_ci_ascii(mode, "simple")) {
        return StemKernelMode::SIMPLE;
    }
    if (str_eq_ci_ascii(mode, "vecq30") || str_eq_ci_ascii(mode, "v25") || str_eq_ci_ascii(mode, "default")) {
        return StemKernelMode::VECQ30;
    }
    return StemKernelMode::VECQ30;
}

enum class Stage1KernelMode {
    SPLITBORDER_OC8_XREUSE_W16,
    SPLITBORDER_OC8_W16,
    SPLITBORDER_OC8,
    OC8_GENERIC,
    TILE4OC2_W16,
    TILE4OC2_I8
};

inline Stage1KernelMode stage1_kernel_mode() {
    // Path-A uses stride2/32x32 stage1 shapes, so the old fixed 64x64 stage1 kernels are normally bypassed; deployable math is still direct 3x3 INT8 MAC + fixed-point requant.
    // The new default only pre-expands stage1 INT8 weights into an int16 CPU scratch buffer,
    // removing repeated sign-extension in the AVX2 hot path. Exported/stored model weights
    // remain INT8, so this is a CPU kernel optimization rather than a model-format change.
    //
    //   default / TB_STAGE1_KERNEL=xreuse_w16             -> split-border OC8, W16 scratch, reuse x expansion
    //   TB_STAGE1_KERNEL=w16 / splitborder_w16            -> fixed 64x64 OC8 split-border, W16 scratch
    //   TB_STAGE1_KERNEL=splitborder_i8 / splitborder     -> previous V3.4A5 split-border OC8
    //   TB_STAGE1_KERNEL=oc8 / generic                   -> previous generic OC8 baseline
    //   TB_STAGE1_KERNEL=tile4oc2_w16 / tile_w16         -> A3 tile4oc2 with W16 scratch
    //   TB_STAGE1_KERNEL=tile4oc2_i8 / tile4oc2 / tile   -> previous A3 tile4oc2 INT8 compare path
    const char* mode = std::getenv("TB_STAGE1_KERNEL");
    if (str_eq_ci_ascii(mode, "w16") || str_eq_ci_ascii(mode, "splitborder_w16")) {
        return Stage1KernelMode::SPLITBORDER_OC8_W16;
    }
    if (str_eq_ci_ascii(mode, "xreuse_w16") || str_eq_ci_ascii(mode, "xreuse") || str_eq_ci_ascii(mode, "default") || str_eq_ci_ascii(mode, "v35")) {
        return Stage1KernelMode::SPLITBORDER_OC8_XREUSE_W16;
    }
    if (str_eq_ci_ascii(mode, "oc8") || str_eq_ci_ascii(mode, "baseline") || str_eq_ci_ascii(mode, "generic") || str_eq_ci_ascii(mode, "v32")) {
        return Stage1KernelMode::OC8_GENERIC;
    }
    if (str_eq_ci_ascii(mode, "splitborder_i8") || str_eq_ci_ascii(mode, "splitborder") || str_eq_ci_ascii(mode, "i8")) {
        return Stage1KernelMode::SPLITBORDER_OC8;
    }
    if (str_eq_ci_ascii(mode, "tile4oc2_w16") || str_eq_ci_ascii(mode, "tile_w16") || str_eq_ci_ascii(mode, "a3_w16")) {
        return Stage1KernelMode::TILE4OC2_W16;
    }
    if (str_eq_ci_ascii(mode, "tile4oc2_i8") || str_eq_ci_ascii(mode, "tile4oc2") || str_eq_ci_ascii(mode, "tile") || str_eq_ci_ascii(mode, "a3")) {
        return Stage1KernelMode::TILE4OC2_I8;
    }
    return Stage1KernelMode::SPLITBORDER_OC8_XREUSE_W16;
}

inline bool use_stage1_tile4oc2_kernel() {
    return stage1_kernel_mode() == Stage1KernelMode::TILE4OC2_I8;
}

inline bool use_stage1_splitborder_kernel() {
    return stage1_kernel_mode() == Stage1KernelMode::SPLITBORDER_OC8;
}

enum class ConvBitsKernelMode {
    W16_PREEXPAND,
    OC8_BASELINE,
    OC4_REDUCED_REG
};

inline ConvBitsKernelMode convbits_kernel_mode() {
    // V3.4A4 experiments for the two INT8->BNN bridge layers, kept unchanged in V3.4A5:
    //   default / TB_CONVBITS_KERNEL=w16      -> pre-expanded int16 weights + OC8
    //   set TB_CONVBITS_KERNEL=oc8            -> previous fixed-shape OC8 baseline
    //   set TB_CONVBITS_KERNEL=oc4            -> reduced-register OC4 experiment
    // All modes preserve the exact condition:
    //   INT8 3x3 MAC accumulator >= precomputed accumulator threshold -> packed bit.
    const char* mode = std::getenv("TB_CONVBITS_KERNEL");
    if (str_eq_ci_ascii(mode, "oc8") || str_eq_ci_ascii(mode, "baseline") || str_eq_ci_ascii(mode, "v32")) {
        return ConvBitsKernelMode::OC8_BASELINE;
    }
    if (str_eq_ci_ascii(mode, "oc4") || str_eq_ci_ascii(mode, "reduced") || str_eq_ci_ascii(mode, "reduced_reg")) {
        return ConvBitsKernelMode::OC4_REDUCED_REG;
    }
    return ConvBitsKernelMode::W16_PREEXPAND;
}


enum class Stage2ConvBitsKernelMode {
    XREUSE_W16,
    OLD_W16
};

inline Stage2ConvBitsKernelMode stage2_convbits_kernel_mode() {
    // Stage2.0 is the current largest bridge layer: 32x32, IC=32, OC=64, 3x3 s1p1.
    // Default V2.4 uses the old W16 kernel because the user's Windows/MSVC measurements
    // showed it is faster and more stable than the V2.3 xreuse experiment.
    // xreuse is kept as an optional comparison mode, still single-thread SIMD/register blocking.
    const char* mode = std::getenv("TB_STAGE2_CONVBITS_KERNEL");
    if (str_eq_ci_ascii(mode, "xreuse") || str_eq_ci_ascii(mode, "xreuse_w16") || str_eq_ci_ascii(mode, "v2_3")) {
        return Stage2ConvBitsKernelMode::XREUSE_W16;
    }
    // default / old / old_w16 / v2_2 / w16_old -> measured-best old W16 path
    return Stage2ConvBitsKernelMode::OLD_W16;
}


enum class Stage3ConvBitsKernelMode {
    W16_BASELINE,
    SPLIT_INNER_W16
};

inline Stage3ConvBitsKernelMode stage3_convbits_kernel_mode() {
    // V2.8 restores stage3 baseline/vector-mask as the default after repeated
    // Windows/MSVC A/B tests showed split_inner was not a stable winner.
    // split_inner is retained as an optional comparison path. Both modes keep
    // exactly the same deployable math: direct INT8 3x3 MAC, accumulator-threshold
    // compare, and direct bit packing. No model structure, weight, threshold, or
    // quantization-format change is introduced.
    const char* mode = std::getenv("TB_STAGE3_CONVBITS_KERNEL");
    if (str_eq_ci_ascii(mode, "split") || str_eq_ci_ascii(mode, "split_inner") ||
        str_eq_ci_ascii(mode, "inner") || str_eq_ci_ascii(mode, "v27")) {
        return Stage3ConvBitsKernelMode::SPLIT_INNER_W16;
    }
    // default / base / baseline / old / w16 / v26_base -> measured-stable vector-mask path
    return Stage3ConvBitsKernelMode::W16_BASELINE;
}

enum class Stage1FixedKernelMode {
    BASELINE_W16,
    SPLIT_W16,
    SPLIT_XREUSE_W16
};

inline Stage1FixedKernelMode stage1_fixed_kernel_mode() {
    // Fixed-shape stage1.0/1.1 CPU kernel selector.
    // default / baseline / old / v27: previous measured-stable V2.7 fixed-shape W16 kernels.
    // split: experimental border/interior split using the same per-OC W16 dot kernel.
    // split_xreuse: experimental variant that also reuses one u8->u16 activation
    // expansion across OC8. Both experiments are kept optional because they may be
    // compiler/CPU dependent.
    const char* mode = std::getenv("TB_STAGE1_FIXED_KERNEL");
    if (str_eq_ci_ascii(mode, "split_xreuse") || str_eq_ci_ascii(mode, "xreuse") ||
        str_eq_ci_ascii(mode, "splitx")) {
        return Stage1FixedKernelMode::SPLIT_XREUSE_W16;
    }
    if (str_eq_ci_ascii(mode, "split") || str_eq_ci_ascii(mode, "split_only") ||
        str_eq_ci_ascii(mode, "splitborder")) {
        return Stage1FixedKernelMode::SPLIT_W16;
    }
    return Stage1FixedKernelMode::BASELINE_W16;
}

inline bool stage1_fixed_split_xreuse_enabled() {
    return stage1_fixed_kernel_mode() == Stage1FixedKernelMode::SPLIT_XREUSE_W16;
}

// Integer-only requantization used by the hot inference path.
// q = round(acc * real_multiplier + real_bias), represented as:
// q = round_shift_right(acc * multiplier + bias, shift).
// This follows the same deployment idea used by int8 inference libraries:
// int32 accumulation followed by fixed-point multiplier and a power-of-two shift.
struct AffineQuantParam {
    int32_t multiplier = 0;
    int64_t bias = 0;
    int shift = 0;
};

inline int32_t round_shift_right_i64(int64_t v, int shift) {
    if (shift <= 0) return static_cast<int32_t>(v << (-shift));
    const int64_t offset = int64_t{1} << (shift - 1);
    if (v >= 0) return static_cast<int32_t>((v + offset) >> shift);
    return -static_cast<int32_t>(((-v) + offset) >> shift);
}

inline uint8_t clamp_u8_int(int32_t q) {
    if (q < 0) return 0;
    if (q > 255) return 255;
    return static_cast<uint8_t>(q);
}

inline int8_t clamp_s8_int(int32_t q) {
    if (q < -128) return -128;
    if (q > 127) return 127;
    return static_cast<int8_t>(q);
}

inline uint8_t requant_u8(int32_t acc, const AffineQuantParam& rq) {
    const int64_t scaled = static_cast<int64_t>(acc) * rq.multiplier + rq.bias;
    return clamp_u8_int(round_shift_right_i64(scaled, rq.shift));
}

inline int8_t requant_s8_from_u8(uint8_t q, const AffineQuantParam& rq) {
    const int64_t scaled = static_cast<int64_t>(q) * rq.multiplier + rq.bias;
    return clamp_s8_int(round_shift_right_i64(scaled, rq.shift));
}

inline AffineQuantParam make_affine_param(double real_multiplier, double real_bias, int shift) {
    const double scale = std::ldexp(1.0, shift);
    const int64_t m64 = static_cast<int64_t>(std::llround(real_multiplier * scale));
    if (m64 < std::numeric_limits<int32_t>::min() || m64 > std::numeric_limits<int32_t>::max()) {
        throw std::runtime_error("fixed-point multiplier does not fit int32");
    }
    AffineQuantParam rq;
    rq.multiplier = static_cast<int32_t>(m64);
    rq.bias = static_cast<int64_t>(std::llround(real_bias * scale));
    rq.shift = shift;
    return rq;
}

void init_conv_requant(const float* w_scale, const float* bias, int out_c,
                       double in_scale, double out_scale, int shift,
                       AffineQuantParam* rq) {
    for (int oc = 0; oc < out_c; ++oc) {
        const double real_multiplier = in_scale * static_cast<double>(w_scale[oc]) / out_scale;
        const double real_bias = static_cast<double>(bias[oc]) / out_scale;
        rq[oc] = make_affine_param(real_multiplier, real_bias, shift);
    }
}

void init_bnn_u8_requant(const float* bn_mul, const float* bn_add, int out_c,
                         double out_scale, int shift, AffineQuantParam* rq) {
    for (int oc = 0; oc < out_c; ++oc) {
        const double real_multiplier = static_cast<double>(bn_mul[oc]) / out_scale;
        const double real_bias = static_cast<double>(bn_add[oc]) / out_scale;
        rq[oc] = make_affine_param(real_multiplier, real_bias, shift);
    }
}

void init_head_norm_requant(AffineQuantParam* rq) {
    for (int i = 0; i < HEAD_FEATURES; ++i) {
        const double invstd = 1.0 / std::sqrt(static_cast<double>(head_norm_running_var[i]) + 1.0e-5);
        const double a = static_cast<double>(HEAD_FEAT_SCALE) * invstd * static_cast<double>(head_norm_weight[i]) /
                         static_cast<double>(HEAD_NORM_SCALE);
        const double b = (-static_cast<double>(head_norm_running_mean[i]) * invstd * static_cast<double>(head_norm_weight[i]) +
                          static_cast<double>(head_norm_bias[i])) / static_cast<double>(HEAD_NORM_SCALE);
        rq[i] = make_affine_param(a, b, 20);
    }
}

inline int64_t make_sum_to_headfeat_multiplier(int cnt) {
    // qfeat = round(sum_u8 * Q8_SCALE / (cnt * HEAD_FEAT_SCALE)).
    const double real_multiplier = static_cast<double>(Q8_SCALE) /
                                   (static_cast<double>(cnt) * static_cast<double>(HEAD_FEAT_SCALE));
    return static_cast<int64_t>(std::llround(real_multiplier * static_cast<double>(int64_t{1} << 30)));
}

inline uint8_t quantize_head_sum_u8(uint32_t sum, int64_t multiplier_q30) {
    return clamp_u8_int(round_shift_right_i64(static_cast<int64_t>(sum) * multiplier_q30, 30));
}

void pack_oihw_to_ohwi3x3(const int8_t* w_oihw, int out_c, int in_c, std::vector<int8_t>& w_ohwi) {
    w_ohwi.resize(static_cast<size_t>(out_c) * 9 * in_c);
    for (int oc = 0; oc < out_c; ++oc) {
        for (int ky = 0; ky < 3; ++ky) {
            for (int kx = 0; kx < 3; ++kx) {
                int8_t* dst = w_ohwi.data() + (static_cast<size_t>(oc) * 9 + ky * 3 + kx) * in_c;
                for (int ic = 0; ic < in_c; ++ic) {
                    dst[ic] = w_oihw[(((oc * in_c + ic) * 3 + ky) * 3 + kx)];
                }
            }
        }
    }
}

void pack_ohwi3x3_i8_to_i16(const std::vector<int8_t>& w_ohwi, int out_c, int in_c, std::vector<int16_t>& w_i16) {
    // CPU-only pre-expansion for AVX2 kernels. The exported model weights remain INT8;
    // this only removes repeated sign-extension instructions from the CPU hot path.
    w_i16.resize(static_cast<size_t>(out_c) * 9 * in_c);
    for (size_t i = 0; i < w_i16.size(); ++i) {
        w_i16[i] = static_cast<int16_t>(w_ohwi[i]);
    }
}


void pack_oihw_to_koc3x3_ic1(const int8_t* w_oihw, int out_c, std::vector<int8_t>& w_koc) {
    // Stem-only layout: [ky*3+kx][oc].  IC is fixed to 1.
    w_koc.resize(static_cast<size_t>(9) * out_c);
    for (int ky = 0; ky < 3; ++ky) {
        for (int kx = 0; kx < 3; ++kx) {
            int8_t* dst = w_koc.data() + (ky * 3 + kx) * out_c;
            for (int oc = 0; oc < out_c; ++oc) {
                dst[oc] = w_oihw[((oc * 1 + 0) * 3 + ky) * 3 + kx];
            }
        }
    }
}


int32_t find_acc_threshold_for_u8_threshold(const AffineQuantParam& rq, int32_t q_threshold, int32_t max_abs_acc) {
    // Exact hot-path replacement for: requant_u8(acc, rq) >= q_threshold.
    // Conv requant multipliers are positive for this model because scales are positive.
    // The binary search is done once at startup; inference uses only acc >= threshold.
    if (q_threshold <= 0) return std::numeric_limits<int32_t>::min();
    if (q_threshold > 255) return std::numeric_limits<int32_t>::max();
    if (rq.multiplier <= 0) throw std::runtime_error("conv-to-bits accumulator threshold expects positive multiplier");

    const int32_t lo0 = -max_abs_acc;
    const int32_t hi0 =  max_abs_acc;
    auto ok = [&](int32_t acc) -> bool {
        return static_cast<int32_t>(requant_u8(acc, rq)) >= q_threshold;
    };

    if (ok(lo0)) return lo0;
    if (!ok(hi0)) return hi0 + 1;  // impossible inside the valid accumulator range.

    int32_t lo = lo0;
    int32_t hi = hi0;
    while (lo + 1 < hi) {
        const int32_t mid = lo + static_cast<int32_t>((static_cast<int64_t>(hi) - lo) / 2);
        if (ok(mid)) hi = mid;
        else lo = mid;
    }
    return hi;
}

void init_acc_thresholds_from_u8_thresholds(
    const AffineQuantParam* rq, const int32_t* q_threshold, int out_c, int in_c,
    int32_t* acc_threshold) {
    const int32_t max_abs_acc = 9 * in_c * 255 * 127;
    for (int oc = 0; oc < out_c; ++oc) {
        acc_threshold[oc] = find_acc_threshold_for_u8_threshold(rq[oc], q_threshold[oc], max_abs_acc);
    }
}


void init_bnn_requant_lut(
    const AffineQuantParam* rq, int out_c, int max_abs_dot,
    std::vector<uint8_t>& lut) {

    const int span = 2 * max_abs_dot + 1;
    lut.resize(static_cast<size_t>(out_c) * span);
    for (int oc = 0; oc < out_c; ++oc) {
        uint8_t* dst = lut.data() + static_cast<size_t>(oc) * span;
        for (int dot = -max_abs_dot; dot <= max_abs_dot; ++dot) {
            dst[dot + max_abs_dot] = requant_u8(dot, rq[oc]);
        }
    }
}

inline uint8_t bnn_lut_u8(const std::vector<uint8_t>& lut, int oc, int max_abs_dot, int32_t dot) {
    return lut[static_cast<size_t>(oc) * (2 * max_abs_dot + 1) + static_cast<size_t>(dot + max_abs_dot)];
}

inline int32_t dot_u8s8_scalar(const uint8_t* x, const int8_t* w, int n) {
    int32_t acc = 0;
    for (int i = 0; i < n; ++i) {
        acc += static_cast<int32_t>(x[i]) * static_cast<int32_t>(w[i]);
    }
    return acc;
}

#if TB_USE_AVX2
inline int32_t hsum256_epi32(__m256i v) {
    __m128i lo = _mm256_castsi256_si128(v);
    __m128i hi = _mm256_extracti128_si256(v, 1);
    __m128i sum = _mm_add_epi32(lo, hi);
    sum = _mm_hadd_epi32(sum, sum);
    sum = _mm_hadd_epi32(sum, sum);
    return _mm_cvtsi128_si32(sum);
}

inline __m128i hsum4x256_epi32_avx2(__m256i v0, __m256i v1, __m256i v2, __m256i v3) {
    // Return [sum(v0 lanes), sum(v1 lanes), sum(v2 lanes), sum(v3 lanes)].
    const __m256i h01 = _mm256_hadd_epi32(v0, v1);
    const __m256i h23 = _mm256_hadd_epi32(v2, v3);
    const __m256i h0123 = _mm256_hadd_epi32(h01, h23);
    const __m128i lo = _mm256_castsi256_si128(h0123);
    const __m128i hi = _mm256_extracti128_si256(h0123, 1);
    return _mm_add_epi32(lo, hi);
}

inline uint64_t make_mask8_from_sum256_avx2(
    __m256i sum0, __m256i sum1, __m256i sum2, __m256i sum3,
    __m256i sum4, __m256i sum5, __m256i sum6, __m256i sum7,
    const int32_t* th) {

    const __m128i lo4 = hsum4x256_epi32_avx2(sum0, sum1, sum2, sum3);
    const __m128i hi4 = hsum4x256_epi32_avx2(sum4, sum5, sum6, sum7);
    __m256i acc = _mm256_castsi128_si256(lo4);
    acc = _mm256_inserti128_si256(acc, hi4, 1);
    const __m256i thr = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(th));
    const __m256i gt = _mm256_cmpgt_epi32(acc, thr);
    const __m256i eq = _mm256_cmpeq_epi32(acc, thr);
    const __m256i ge = _mm256_or_si256(gt, eq);
    return static_cast<uint64_t>(_mm256_movemask_ps(_mm256_castsi256_ps(ge)));
}
#endif

inline int32_t dot_u8s8_contig(const uint8_t* x, const int8_t* w, int n) {
#if TB_USE_AVX2
    __m256i sum32 = _mm256_setzero_si256();
    const __m256i ones16 = _mm256_set1_epi16(1);
    int i = 0;
    for (; i + 31 < n; i += 32) {
        const __m128i xu8_lo = _mm_loadu_si128(reinterpret_cast<const __m128i*>(x + i));
        const __m128i xu8_hi = _mm_loadu_si128(reinterpret_cast<const __m128i*>(x + i + 16));
        const __m128i ws8_lo = _mm_loadu_si128(reinterpret_cast<const __m128i*>(w + i));
        const __m128i ws8_hi = _mm_loadu_si128(reinterpret_cast<const __m128i*>(w + i + 16));

        const __m256i x16_lo = _mm256_cvtepu8_epi16(xu8_lo);
        const __m256i x16_hi = _mm256_cvtepu8_epi16(xu8_hi);
        const __m256i w16_lo = _mm256_cvtepi8_epi16(ws8_lo);
        const __m256i w16_hi = _mm256_cvtepi8_epi16(ws8_hi);

        // Product range is [-32640, 32385], so signed int16 product is safe.
        // Then madd_epi16 widens pairwise sums to int32 without the saturation
        // problem of maddubs_epi16.
        const __m256i p16_lo = _mm256_mullo_epi16(x16_lo, w16_lo);
        const __m256i p16_hi = _mm256_mullo_epi16(x16_hi, w16_hi);
        sum32 = _mm256_add_epi32(sum32, _mm256_madd_epi16(p16_lo, ones16));
        sum32 = _mm256_add_epi32(sum32, _mm256_madd_epi16(p16_hi, ones16));
    }
    int32_t acc = hsum256_epi32(sum32);
    for (; i < n; ++i) acc += static_cast<int32_t>(x[i]) * static_cast<int32_t>(w[i]);
    return acc;
#else
    return dot_u8s8_scalar(x, w, n);
#endif
}

// Input image is still external CHW: 1x128x128 signed int8. Output is HWC.
void conv3x3_s8chw_to_u8hwc(
    const int8_t* x, int in_h, int in_w,
    const int8_t* w_oihw, const AffineQuantParam* rq,
    int out_c, int stride, int pad,
    std::vector<uint8_t>& y) {

    const int out_h = (in_h + 2 * pad - 3) / stride + 1;
    const int out_w = (in_w + 2 * pad - 3) / stride + 1;
    y.resize(static_cast<size_t>(out_h) * out_w * out_c);

    for (int oh = 0; oh < out_h; ++oh) {
        for (int ow = 0; ow < out_w; ++ow) {
            uint8_t* ypix = y.data() + idx_hwc(oh, ow, 0, out_w, out_c);
            for (int oc = 0; oc < out_c; ++oc) {
                int32_t acc = 0;
                for (int ky = 0; ky < 3; ++ky) {
                    const int ih = oh * stride + ky - pad;
                    if (ih < 0 || ih >= in_h) continue;
                    for (int kx = 0; kx < 3; ++kx) {
                        const int iw = ow * stride + kx - pad;
                        if (iw < 0 || iw >= in_w) continue;
                        const int wi = (((oc * 1 + 0) * 3 + ky) * 3 + kx);
                        acc += static_cast<int32_t>(x[ih * in_w + iw]) * static_cast<int32_t>(w_oihw[wi]);
                    }
                }
                ypix[oc] = requant_u8(acc, rq[oc]);
            }
        }
    }
}


#if TB_USE_AVX2
inline __m256i round_shift_q30_i64_avx2(__m256i v) {
    const __m256i zero = _mm256_setzero_si256();
    const __m256i neg = _mm256_cmpgt_epi64(zero, v);
    const __m256i abs_v = _mm256_sub_epi64(_mm256_xor_si256(v, neg), neg);
    const __m256i rounded_abs = _mm256_srli_epi64(_mm256_add_epi64(abs_v, _mm256_set1_epi64x(int64_t{1} << 29)), 30);
    return _mm256_sub_epi64(_mm256_xor_si256(rounded_abs, neg), neg);
}

inline void stem_store8_requant_q30_avx2(uint8_t* ypix, int oc0, __m256i acc32,
                                        const int32_t* mult32, const int64_t* bias64) {
    const __m256i m32 = _mm256_load_si256(reinterpret_cast<const __m256i*>(mult32 + oc0));

    const __m256i prod_even = _mm256_mul_epi32(acc32, m32);
    const __m256i prod_odd = _mm256_mul_epi32(_mm256_srli_si256(acc32, 4), _mm256_srli_si256(m32, 4));

    const __m256i be = _mm256_set_epi64x(bias64[oc0 + 6], bias64[oc0 + 4], bias64[oc0 + 2], bias64[oc0 + 0]);
    const __m256i bo = _mm256_set_epi64x(bias64[oc0 + 7], bias64[oc0 + 5], bias64[oc0 + 3], bias64[oc0 + 1]);

    alignas(32) int64_t qe[4];
    alignas(32) int64_t qo[4];
    _mm256_store_si256(reinterpret_cast<__m256i*>(qe), round_shift_q30_i64_avx2(_mm256_add_epi64(prod_even, be)));
    _mm256_store_si256(reinterpret_cast<__m256i*>(qo), round_shift_q30_i64_avx2(_mm256_add_epi64(prod_odd, bo)));

    ypix[oc0 + 0] = clamp_u8_int(static_cast<int32_t>(qe[0]));
    ypix[oc0 + 1] = clamp_u8_int(static_cast<int32_t>(qo[0]));
    ypix[oc0 + 2] = clamp_u8_int(static_cast<int32_t>(qe[1]));
    ypix[oc0 + 3] = clamp_u8_int(static_cast<int32_t>(qo[1]));
    ypix[oc0 + 4] = clamp_u8_int(static_cast<int32_t>(qe[2]));
    ypix[oc0 + 5] = clamp_u8_int(static_cast<int32_t>(qo[2]));
    ypix[oc0 + 6] = clamp_u8_int(static_cast<int32_t>(qe[3]));
    ypix[oc0 + 7] = clamp_u8_int(static_cast<int32_t>(qo[3]));
}
#endif


// Fast stem path for this model: input IC=1, OC=32, stride=2, pad=1.
// It keeps exactly the same arithmetic as conv3x3_s8chw_to_u8hwc, but reuses each
// input tap across all output channels instead of re-reading the same pixel for
// every OC. Output remains HWC uint8.
void conv3x3_s8chw_to_u8hwc_stem32_fast(
    const int8_t* x, int in_h, int in_w,
    const int8_t* w_koc, const AffineQuantParam* rq,
    std::vector<uint8_t>& y) {

    constexpr int out_c = 32;
    constexpr int stride = 2;
    constexpr int pad = 1;
    const int out_h = (in_h + 2 * pad - 3) / stride + 1;
    const int out_w = (in_w + 2 * pad - 3) / stride + 1;
    y.resize(static_cast<size_t>(out_h) * out_w * out_c);

#if TB_USE_AVX2
    alignas(32) int32_t tmp[16];

    auto store_oc16 = [&](uint8_t* ypix, int oc0, __m256i acc0, __m256i acc1) {
        _mm256_store_si256(reinterpret_cast<__m256i*>(tmp), acc0);
        _mm256_store_si256(reinterpret_cast<__m256i*>(tmp + 8), acc1);
        for (int lane = 0; lane < 16; ++lane) {
            ypix[oc0 + lane] = requant_u8(tmp[lane], rq[oc0 + lane]);
        }
    };

    auto compute_range = [&](int oh, int ow, int ky0, int ky1, int kx0, int kx1) {
        uint8_t* ypix = y.data() + idx_hwc(oh, ow, 0, out_w, out_c);
        const int ih_base = oh * stride - pad;
        const int iw_base = ow * stride - pad;
        for (int oc0 = 0; oc0 < out_c; oc0 += 16) {
            __m256i acc0 = _mm256_setzero_si256();
            __m256i acc1 = _mm256_setzero_si256();
            for (int ky = ky0; ky < ky1; ++ky) {
                const int ih = ih_base + ky;
                for (int kx = kx0; kx < kx1; ++kx) {
                    const int iw = iw_base + kx;
                    const int16_t xv = static_cast<int16_t>(x[ih * in_w + iw]);
                    const int8_t* wk = w_koc + (ky * 3 + kx) * out_c + oc0;
                    const __m128i wb = _mm_loadu_si128(reinterpret_cast<const __m128i*>(wk));
                    const __m256i w16 = _mm256_cvtepi8_epi16(wb);
                    const __m256i x16 = _mm256_set1_epi16(xv);
                    const __m256i p16 = _mm256_mullo_epi16(x16, w16);
                    const __m128i plo = _mm256_castsi256_si128(p16);
                    const __m128i phi = _mm256_extracti128_si256(p16, 1);
                    acc0 = _mm256_add_epi32(acc0, _mm256_cvtepi16_epi32(plo));
                    acc1 = _mm256_add_epi32(acc1, _mm256_cvtepi16_epi32(phi));
                }
            }
            store_oc16(ypix, oc0, acc0, acc1);
        }
    };

    auto compute_full = [&](int oh, int ow) {
        uint8_t* ypix = y.data() + idx_hwc(oh, ow, 0, out_w, out_c);
        const int ih_base = oh * stride - pad;
        const int iw_base = ow * stride - pad;
        for (int oc0 = 0; oc0 < out_c; oc0 += 16) {
            __m256i acc0 = _mm256_setzero_si256();
            __m256i acc1 = _mm256_setzero_si256();
            for (int ky = 0; ky < 3; ++ky) {
                const int ih = ih_base + ky;
                for (int kx = 0; kx < 3; ++kx) {
                    const int iw = iw_base + kx;
                    const int16_t xv = static_cast<int16_t>(x[ih * in_w + iw]);
                    const int8_t* wk = w_koc + (ky * 3 + kx) * out_c + oc0;
                    const __m128i wb = _mm_loadu_si128(reinterpret_cast<const __m128i*>(wk));
                    const __m256i w16 = _mm256_cvtepi8_epi16(wb);
                    const __m256i x16 = _mm256_set1_epi16(xv);
                    const __m256i p16 = _mm256_mullo_epi16(x16, w16);
                    const __m128i plo = _mm256_castsi256_si128(p16);
                    const __m128i phi = _mm256_extracti128_si256(p16, 1);
                    acc0 = _mm256_add_epi32(acc0, _mm256_cvtepi16_epi32(plo));
                    acc1 = _mm256_add_epi32(acc1, _mm256_cvtepi16_epi32(phi));
                }
            }
            store_oc16(ypix, oc0, acc0, acc1);
        }
    };

    // Only top row and left column touch padding for 128x128 -> 64x64 stride2/pad1.
    // Keep those few pixels exact with range handling; run the rest as a no-boundary full kernel.
    compute_range(0, 0, 1, 3, 1, 3);
    for (int ow = 1; ow < out_w; ++ow) compute_range(0, ow, 1, 3, 0, 3);
    for (int oh = 1; oh < out_h; ++oh) {
        compute_range(oh, 0, 0, 3, 1, 3);
        for (int ow = 1; ow < out_w; ++ow) compute_full(oh, ow);
    }
#else
    int32_t acc[out_c];
    for (int oh = 0; oh < out_h; ++oh) {
        for (int ow = 0; ow < out_w; ++ow) {
            for (int oc = 0; oc < out_c; ++oc) acc[oc] = 0;

            for (int ky = 0; ky < 3; ++ky) {
                const int ih = oh * stride + ky - pad;
                if (ih < 0 || ih >= in_h) continue;
                for (int kx = 0; kx < 3; ++kx) {
                    const int iw = ow * stride + kx - pad;
                    if (iw < 0 || iw >= in_w) continue;
                    const int32_t xv = static_cast<int32_t>(x[ih * in_w + iw]);
                    const int8_t* wk = w_koc + (ky * 3 + kx) * out_c;
                    for (int oc = 0; oc < out_c; ++oc) {
                        acc[oc] += xv * static_cast<int32_t>(wk[oc]);
                    }
                }
            }

            uint8_t* ypix = y.data() + idx_hwc(oh, ow, 0, out_w, out_c);
            for (int oc = 0; oc < out_c; ++oc) {
                ypix[oc] = requant_u8(acc[oc], rq[oc]);
            }
        }
    }
#endif
}


// V2.4 default stem option: straightforward one-pass stem.  On the user's MSVC
// measurements this family of simple stem kernels was faster than the split-border
// stem experiment.  It preserves the exact same arithmetic and output layout.
void conv3x3_s8chw_to_u8hwc_stem32_simple(
    const int8_t* x, int in_h, int in_w,
    const int8_t* w_koc, const AffineQuantParam* rq,
    std::vector<uint8_t>& y) {

    constexpr int out_c = 32;
    constexpr int stride = 2;
    constexpr int pad = 1;
    const int out_h = (in_h + 2 * pad - 3) / stride + 1;
    const int out_w = (in_w + 2 * pad - 3) / stride + 1;
    y.resize(static_cast<size_t>(out_h) * out_w * out_c);

#if TB_USE_AVX2
    alignas(32) int32_t tmp[16];

    for (int oh = 0; oh < out_h; ++oh) {
        const int ih_base = oh * stride - pad;
        const int ky0 = (ih_base < 0) ? 1 : 0;
        const int ky1 = (ih_base + 2 >= in_h) ? 2 : 3;
        for (int ow = 0; ow < out_w; ++ow) {
            const int iw_base = ow * stride - pad;
            const int kx0 = (iw_base < 0) ? 1 : 0;
            const int kx1 = (iw_base + 2 >= in_w) ? 2 : 3;
            uint8_t* ypix = y.data() + idx_hwc(oh, ow, 0, out_w, out_c);

            for (int oc0 = 0; oc0 < out_c; oc0 += 16) {
                __m256i acc0 = _mm256_setzero_si256();
                __m256i acc1 = _mm256_setzero_si256();

                for (int ky = ky0; ky < ky1; ++ky) {
                    const int ih = ih_base + ky;
                    for (int kx = kx0; kx < kx1; ++kx) {
                        const int iw = iw_base + kx;
                        const int16_t xv = static_cast<int16_t>(x[ih * in_w + iw]);
                        const int8_t* wk = w_koc + (ky * 3 + kx) * out_c + oc0;
                        const __m128i wb = _mm_loadu_si128(reinterpret_cast<const __m128i*>(wk));
                        const __m256i w16 = _mm256_cvtepi8_epi16(wb);
                        const __m256i x16 = _mm256_set1_epi16(xv);
                        const __m256i p16 = _mm256_mullo_epi16(x16, w16);
                        const __m128i plo = _mm256_castsi256_si128(p16);
                        const __m128i phi = _mm256_extracti128_si256(p16, 1);
                        acc0 = _mm256_add_epi32(acc0, _mm256_cvtepi16_epi32(plo));
                        acc1 = _mm256_add_epi32(acc1, _mm256_cvtepi16_epi32(phi));
                    }
                }

                _mm256_store_si256(reinterpret_cast<__m256i*>(tmp), acc0);
                _mm256_store_si256(reinterpret_cast<__m256i*>(tmp + 8), acc1);
                for (int lane = 0; lane < 16; ++lane) {
                    ypix[oc0 + lane] = requant_u8(tmp[lane], rq[oc0 + lane]);
                }
            }
        }
    }
#else
    int32_t acc[out_c];
    for (int oh = 0; oh < out_h; ++oh) {
        for (int ow = 0; ow < out_w; ++ow) {
            for (int oc = 0; oc < out_c; ++oc) acc[oc] = 0;
            for (int ky = 0; ky < 3; ++ky) {
                const int ih = oh * stride + ky - pad;
                if (ih < 0 || ih >= in_h) continue;
                for (int kx = 0; kx < 3; ++kx) {
                    const int iw = ow * stride + kx - pad;
                    if (iw < 0 || iw >= in_w) continue;
                    const int32_t xv = static_cast<int32_t>(x[ih * in_w + iw]);
                    const int8_t* wk = w_koc + (ky * 3 + kx) * out_c;
                    for (int oc = 0; oc < out_c; ++oc) acc[oc] += xv * static_cast<int32_t>(wk[oc]);
                }
            }
            uint8_t* ypix = y.data() + idx_hwc(oh, ow, 0, out_w, out_c);
            for (int oc = 0; oc < out_c; ++oc) ypix[oc] = requant_u8(acc[oc], rq[oc]);
        }
    }
#endif
}


// V2.5 stem candidate: identical 3x3 INT8 MAC path to the V2.4 simple stem,
// but the final q30 fixed-point requantization for 32 output channels is done
// with AVX2 64-bit products in groups of 8 lanes.  This is a CPU kernel-only
// optimization: it does not introduce non-FPGA-friendly operators.
void conv3x3_s8chw_to_u8hwc_stem32_vecq30(
    const int8_t* x, int in_h, int in_w,
    const int8_t* w_koc, const AffineQuantParam* rq,
    std::vector<uint8_t>& y) {

    constexpr int out_c = 32;
    constexpr int stride = 2;
    constexpr int pad = 1;
    const int out_h = (in_h + 2 * pad - 3) / stride + 1;
    const int out_w = (in_w + 2 * pad - 3) / stride + 1;
    y.resize(static_cast<size_t>(out_h) * out_w * out_c);

#if TB_USE_AVX2
    alignas(32) int32_t mult32[out_c];
    alignas(32) int64_t bias64[out_c];
    bool all_q30 = true;
    for (int oc = 0; oc < out_c; ++oc) {
        mult32[oc] = rq[oc].multiplier;
        bias64[oc] = rq[oc].bias;
        all_q30 = all_q30 && (rq[oc].shift == 30);
    }
    if (!all_q30) {
        conv3x3_s8chw_to_u8hwc_stem32_simple(x, in_h, in_w, w_koc, rq, y);
        return;
    }

    for (int oh = 0; oh < out_h; ++oh) {
        const int ih_base = oh * stride - pad;
        const int ky0 = (ih_base < 0) ? 1 : 0;
        const int ky1 = (ih_base + 2 >= in_h) ? 2 : 3;
        for (int ow = 0; ow < out_w; ++ow) {
            const int iw_base = ow * stride - pad;
            const int kx0 = (iw_base < 0) ? 1 : 0;
            const int kx1 = (iw_base + 2 >= in_w) ? 2 : 3;
            uint8_t* ypix = y.data() + idx_hwc(oh, ow, 0, out_w, out_c);

            for (int oc0 = 0; oc0 < out_c; oc0 += 16) {
                __m256i acc0 = _mm256_setzero_si256();
                __m256i acc1 = _mm256_setzero_si256();

                for (int ky = ky0; ky < ky1; ++ky) {
                    const int ih = ih_base + ky;
                    for (int kx = kx0; kx < kx1; ++kx) {
                        const int iw = iw_base + kx;
                        const int16_t xv = static_cast<int16_t>(x[ih * in_w + iw]);
                        const int8_t* wk = w_koc + (ky * 3 + kx) * out_c + oc0;
                        const __m128i wb = _mm_loadu_si128(reinterpret_cast<const __m128i*>(wk));
                        const __m256i w16 = _mm256_cvtepi8_epi16(wb);
                        const __m256i x16 = _mm256_set1_epi16(xv);
                        const __m256i p16 = _mm256_mullo_epi16(x16, w16);
                        const __m128i plo = _mm256_castsi256_si128(p16);
                        const __m128i phi = _mm256_extracti128_si256(p16, 1);
                        acc0 = _mm256_add_epi32(acc0, _mm256_cvtepi16_epi32(plo));
                        acc1 = _mm256_add_epi32(acc1, _mm256_cvtepi16_epi32(phi));
                    }
                }

                stem_store8_requant_q30_avx2(ypix, oc0, acc0, mult32, bias64);
                stem_store8_requant_q30_avx2(ypix, oc0 + 8, acc1, mult32, bias64);
            }
        }
    }
#else
    conv3x3_s8chw_to_u8hwc_stem32_simple(x, in_h, in_w, w_koc, rq, y);
#endif
}


// x/y are HWC. w_ohwi is [out_c][3][3][in_c], contiguous over input channel.
void conv3x3_u8hwc_to_u8hwc(
    const uint8_t* x, int in_c, int in_h, int in_w,
    const int8_t* w_ohwi, const AffineQuantParam* rq,
    int out_c, int stride, int pad,
    std::vector<uint8_t>& y) {

    const int out_h = (in_h + 2 * pad - 3) / stride + 1;
    const int out_w = (in_w + 2 * pad - 3) / stride + 1;
    y.resize(static_cast<size_t>(out_h) * out_w * out_c);

    for (int oh = 0; oh < out_h; ++oh) {
        for (int ow = 0; ow < out_w; ++ow) {
            uint8_t* ypix = y.data() + idx_hwc(oh, ow, 0, out_w, out_c);
            const bool interior = (stride == 1 && pad == 1 && oh > 0 && oh < out_h - 1 && ow > 0 && ow < out_w - 1);
            for (int oc = 0; oc < out_c; ++oc) {
                int32_t acc = 0;
                const int8_t* woc = w_ohwi + static_cast<size_t>(oc) * 9 * in_c;

                if (interior) {
                    for (int ky = 0; ky < 3; ++ky) {
                        const int ih = oh + ky - 1;
                        for (int kx = 0; kx < 3; ++kx) {
                            const int iw = ow + kx - 1;
                            const uint8_t* xpix = x + idx_hwc(ih, iw, 0, in_w, in_c);
                            const int8_t* wker = woc + (ky * 3 + kx) * in_c;
                            acc += dot_u8s8_contig(xpix, wker, in_c);
                        }
                    }
                } else {
                    for (int ky = 0; ky < 3; ++ky) {
                        const int ih = oh * stride + ky - pad;
                        if (ih < 0 || ih >= in_h) continue;
                        for (int kx = 0; kx < 3; ++kx) {
                            const int iw = ow * stride + kx - pad;
                            if (iw < 0 || iw >= in_w) continue;
                            const uint8_t* xpix = x + idx_hwc(ih, iw, 0, in_w, in_c);
                            const int8_t* wker = woc + (ky * 3 + kx) * in_c;
                            acc += dot_u8s8_contig(xpix, wker, in_c);
                        }
                    }
                }

                ypix[oc] = requant_u8(acc, rq[oc]);
            }
        }
    }
}



#if TB_USE_AVX2
inline void dot32_u8s8_accum_avx2(const uint8_t* x, const int8_t* w, const __m256i ones16, __m256i& sum32) {
    const __m128i xu8_lo = _mm_loadu_si128(reinterpret_cast<const __m128i*>(x));
    const __m128i xu8_hi = _mm_loadu_si128(reinterpret_cast<const __m128i*>(x + 16));
    const __m128i ws8_lo = _mm_loadu_si128(reinterpret_cast<const __m128i*>(w));
    const __m128i ws8_hi = _mm_loadu_si128(reinterpret_cast<const __m128i*>(w + 16));
    const __m256i x16_lo = _mm256_cvtepu8_epi16(xu8_lo);
    const __m256i x16_hi = _mm256_cvtepu8_epi16(xu8_hi);
    const __m256i w16_lo = _mm256_cvtepi8_epi16(ws8_lo);
    const __m256i w16_hi = _mm256_cvtepi8_epi16(ws8_hi);
    const __m256i p16_lo = _mm256_mullo_epi16(x16_lo, w16_lo);
    const __m256i p16_hi = _mm256_mullo_epi16(x16_hi, w16_hi);
    sum32 = _mm256_add_epi32(sum32, _mm256_madd_epi16(p16_lo, ones16));
    sum32 = _mm256_add_epi32(sum32, _mm256_madd_epi16(p16_hi, ones16));
}

inline void dot32_u8s16_accum_avx2(const uint8_t* x, const int16_t* w16, const __m256i ones16, __m256i& sum32) {
    const __m128i xu8_lo = _mm_loadu_si128(reinterpret_cast<const __m128i*>(x));
    const __m128i xu8_hi = _mm_loadu_si128(reinterpret_cast<const __m128i*>(x + 16));
    const __m256i x16_lo = _mm256_cvtepu8_epi16(xu8_lo);
    const __m256i x16_hi = _mm256_cvtepu8_epi16(xu8_hi);
    const __m256i w16_lo = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(w16));
    const __m256i w16_hi = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(w16 + 16));
    const __m256i p16_lo = _mm256_mullo_epi16(x16_lo, w16_lo);
    const __m256i p16_hi = _mm256_mullo_epi16(x16_hi, w16_hi);
    sum32 = _mm256_add_epi32(sum32, _mm256_madd_epi16(p16_lo, ones16));
    sum32 = _mm256_add_epi32(sum32, _mm256_madd_epi16(p16_hi, ones16));
}

inline void dot_tail_u8s8_accum(const uint8_t* x, const int8_t* w, int n, int32_t& acc) {
    for (int i = 0; i < n; ++i) acc += static_cast<int32_t>(x[i]) * static_cast<int32_t>(w[i]);
}



// V3.2 fixed-shape conv-to-bits kernels for the two remaining INT8->BNN bridge layers.
// They preserve exactly the same condition as conv3x3_u8hwc_to_bits_fast():
//     int32_acc >= precomputed_acc_threshold[oc]
// The optimization is deliberately conservative and FPGA-friendly: fixed 3x3 INT8 MAC,
// fixed stride-2/pad-1 boundary handling, and local uint64 word assembly instead of
// repeated read-modify-write bit stores.
inline uint64_t make_mask8_from_acc(
    int32_t a0, int32_t a1, int32_t a2, int32_t a3,
    int32_t a4, int32_t a5, int32_t a6, int32_t a7,
    const int32_t* th) {
    uint64_t m = 0;
    if (a0 >= th[0]) m |= UINT64_C(1) << 0;
    if (a1 >= th[1]) m |= UINT64_C(1) << 1;
    if (a2 >= th[2]) m |= UINT64_C(1) << 2;
    if (a3 >= th[3]) m |= UINT64_C(1) << 3;
    if (a4 >= th[4]) m |= UINT64_C(1) << 4;
    if (a5 >= th[5]) m |= UINT64_C(1) << 5;
    if (a6 >= th[6]) m |= UINT64_C(1) << 6;
    if (a7 >= th[7]) m |= UINT64_C(1) << 7;
    return m;
}

void conv3x3_u8hwc32_64x64_to_bits64_32x32_s2p1_avx2(
    const uint8_t* x,
    const int8_t* w_ohwi,
    const int32_t* acc_threshold,
    std::vector<uint64_t>& bits) {

    constexpr int in_c = 32;
    constexpr int in_h = 64;
    constexpr int in_w = 64;
    constexpr int out_c = 64;
    constexpr int out_h = 32;
    constexpr int out_w = 32;

    bits.resize(static_cast<size_t>(out_h) * out_w);
    uint64_t* out = bits.data();
    const __m256i ones16 = _mm256_set1_epi16(1);

    for (int oh = 0; oh < out_h; ++oh) {
        const int ih_base = oh * 2 - 1;
        const int ky0 = (ih_base < 0) ? 1 : 0;
        const int ky1 = (ih_base + 2 >= in_h) ? 2 : 3;  // exclusive
        for (int ow = 0; ow < out_w; ++ow) {
            const int iw_base = ow * 2 - 1;
            const int kx0 = (iw_base < 0) ? 1 : 0;
            const int kx1 = (iw_base + 2 >= in_w) ? 2 : 3;  // exclusive

            uint64_t word0 = 0;
            for (int oc0 = 0; oc0 < out_c; oc0 += 8) {
                __m256i sum0 = _mm256_setzero_si256();
                __m256i sum1 = _mm256_setzero_si256();
                __m256i sum2 = _mm256_setzero_si256();
                __m256i sum3 = _mm256_setzero_si256();
                __m256i sum4 = _mm256_setzero_si256();
                __m256i sum5 = _mm256_setzero_si256();
                __m256i sum6 = _mm256_setzero_si256();
                __m256i sum7 = _mm256_setzero_si256();

                for (int ky = ky0; ky < ky1; ++ky) {
                    const int ih = ih_base + ky;
                    for (int kx = kx0; kx < kx1; ++kx) {
                        const int iw = iw_base + kx;
                        const int tap = ky * 3 + kx;
                        const uint8_t* xv = x + (static_cast<size_t>(ih) * in_w + iw) * in_c;
                        dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 0) * 9 + tap) * in_c, ones16, sum0);
                        dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 1) * 9 + tap) * in_c, ones16, sum1);
                        dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 2) * 9 + tap) * in_c, ones16, sum2);
                        dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 3) * 9 + tap) * in_c, ones16, sum3);
                        dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 4) * 9 + tap) * in_c, ones16, sum4);
                        dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 5) * 9 + tap) * in_c, ones16, sum5);
                        dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 6) * 9 + tap) * in_c, ones16, sum6);
                        dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 7) * 9 + tap) * in_c, ones16, sum7);
                    }
                }

                const uint64_t m = make_mask8_from_sum256_avx2(
                    sum0, sum1, sum2, sum3, sum4, sum5, sum6, sum7,
                    acc_threshold + oc0);
                word0 |= (m << oc0);
            }
            out[static_cast<size_t>(oh) * out_w + ow] = word0;
        }
    }
}

void conv3x3_u8hwc64_32x32_to_bits128_16x16_s2p1_avx2(
    const uint8_t* x,
    const int8_t* w_ohwi,
    const int32_t* acc_threshold,
    std::vector<uint64_t>& bits) {

    constexpr int in_c = 64;
    constexpr int in_h = 32;
    constexpr int in_w = 32;
    constexpr int out_c = 128;
    constexpr int out_h = 16;
    constexpr int out_w = 16;
    constexpr int out_cwords = 2;

    bits.resize(static_cast<size_t>(out_h) * out_w * out_cwords);
    uint64_t* out = bits.data();
    const __m256i ones16 = _mm256_set1_epi16(1);

    for (int oh = 0; oh < out_h; ++oh) {
        const int ih_base = oh * 2 - 1;
        const int ky0 = (ih_base < 0) ? 1 : 0;
        const int ky1 = (ih_base + 2 >= in_h) ? 2 : 3;  // exclusive
        for (int ow = 0; ow < out_w; ++ow) {
            const int iw_base = ow * 2 - 1;
            const int kx0 = (iw_base < 0) ? 1 : 0;
            const int kx1 = (iw_base + 2 >= in_w) ? 2 : 3;  // exclusive

            uint64_t word0 = 0;
            uint64_t word1 = 0;
            for (int oc0 = 0; oc0 < out_c; oc0 += 8) {
                __m256i sum0 = _mm256_setzero_si256();
                __m256i sum1 = _mm256_setzero_si256();
                __m256i sum2 = _mm256_setzero_si256();
                __m256i sum3 = _mm256_setzero_si256();
                __m256i sum4 = _mm256_setzero_si256();
                __m256i sum5 = _mm256_setzero_si256();
                __m256i sum6 = _mm256_setzero_si256();
                __m256i sum7 = _mm256_setzero_si256();

                for (int ky = ky0; ky < ky1; ++ky) {
                    const int ih = ih_base + ky;
                    for (int kx = kx0; kx < kx1; ++kx) {
                        const int iw = iw_base + kx;
                        const int tap = ky * 3 + kx;
                        const uint8_t* xpix = x + (static_cast<size_t>(ih) * in_w + iw) * in_c;
                        for (int ic = 0; ic < in_c; ic += 32) {
                            const uint8_t* xv = xpix + ic;
                            dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 0) * 9 + tap) * in_c + ic, ones16, sum0);
                            dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 1) * 9 + tap) * in_c + ic, ones16, sum1);
                            dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 2) * 9 + tap) * in_c + ic, ones16, sum2);
                            dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 3) * 9 + tap) * in_c + ic, ones16, sum3);
                            dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 4) * 9 + tap) * in_c + ic, ones16, sum4);
                            dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 5) * 9 + tap) * in_c + ic, ones16, sum5);
                            dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 6) * 9 + tap) * in_c + ic, ones16, sum6);
                            dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 7) * 9 + tap) * in_c + ic, ones16, sum7);
                        }
                    }
                }

                const uint64_t m = make_mask8_from_sum256_avx2(
                    sum0, sum1, sum2, sum3, sum4, sum5, sum6, sum7,
                    acc_threshold + oc0);
                if (oc0 < 64) word0 |= (m << oc0);
                else word1 |= (m << (oc0 - 64));
            }
            uint64_t* outpix = out + (static_cast<size_t>(oh) * out_w + ow) * out_cwords;
            outpix[0] = word0;
            outpix[1] = word1;
        }
    }
}


// V3.4A5 pre-expanded-weight conv->bits kernels.
// These keep the same INT8 model weights, but the CPU scratch buffer stores a
// sign-extended int16 copy for the two bridge convolutions. It removes repeated
// cvtepi8->epi16 expansion from the hot path while keeping the deployable math
// exactly INT8 MAC + threshold compare + bit pack.
void conv3x3_u8hwc32_64x64_to_bits64_32x32_s2p1_w16_avx2(
    const uint8_t* x,
    const int16_t* w_i16,
    const int32_t* acc_threshold,
    std::vector<uint64_t>& bits) {

    constexpr int in_c = 32;
    constexpr int in_h = 64;
    constexpr int in_w = 64;
    constexpr int out_c = 64;
    constexpr int out_h = 32;
    constexpr int out_w = 32;

    bits.resize(static_cast<size_t>(out_h) * out_w);
    uint64_t* out = bits.data();
    const __m256i ones16 = _mm256_set1_epi16(1);

    for (int oh = 0; oh < out_h; ++oh) {
        const int ih_base = oh * 2 - 1;
        const int ky0 = (ih_base < 0) ? 1 : 0;
        const int ky1 = (ih_base + 2 >= in_h) ? 2 : 3;  // exclusive
        for (int ow = 0; ow < out_w; ++ow) {
            const int iw_base = ow * 2 - 1;
            const int kx0 = (iw_base < 0) ? 1 : 0;
            const int kx1 = (iw_base + 2 >= in_w) ? 2 : 3;  // exclusive

            uint64_t word0 = 0;
            for (int oc0 = 0; oc0 < out_c; oc0 += 8) {
                __m256i sum0 = _mm256_setzero_si256();
                __m256i sum1 = _mm256_setzero_si256();
                __m256i sum2 = _mm256_setzero_si256();
                __m256i sum3 = _mm256_setzero_si256();
                __m256i sum4 = _mm256_setzero_si256();
                __m256i sum5 = _mm256_setzero_si256();
                __m256i sum6 = _mm256_setzero_si256();
                __m256i sum7 = _mm256_setzero_si256();

                for (int ky = ky0; ky < ky1; ++ky) {
                    const int ih = ih_base + ky;
                    for (int kx = kx0; kx < kx1; ++kx) {
                        const int iw = iw_base + kx;
                        const int tap = ky * 3 + kx;
                        const uint8_t* xv = x + (static_cast<size_t>(ih) * in_w + iw) * in_c;
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 0) * 9 + tap) * in_c, ones16, sum0);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 1) * 9 + tap) * in_c, ones16, sum1);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 2) * 9 + tap) * in_c, ones16, sum2);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 3) * 9 + tap) * in_c, ones16, sum3);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 4) * 9 + tap) * in_c, ones16, sum4);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 5) * 9 + tap) * in_c, ones16, sum5);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 6) * 9 + tap) * in_c, ones16, sum6);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 7) * 9 + tap) * in_c, ones16, sum7);
                    }
                }

                const uint64_t m = make_mask8_from_sum256_avx2(
                    sum0, sum1, sum2, sum3, sum4, sum5, sum6, sum7,
                    acc_threshold + oc0);
                word0 |= (m << oc0);
            }
            out[static_cast<size_t>(oh) * out_w + ow] = word0;
        }
    }
}

void conv3x3_u8hwc64_32x32_to_bits128_16x16_s2p1_w16_avx2(
    const uint8_t* x,
    const int16_t* w_i16,
    const int32_t* acc_threshold,
    std::vector<uint64_t>& bits) {

    constexpr int in_c = 64;
    constexpr int in_h = 32;
    constexpr int in_w = 32;
    constexpr int out_c = 128;
    constexpr int out_h = 16;
    constexpr int out_w = 16;
    constexpr int out_cwords = 2;

    bits.resize(static_cast<size_t>(out_h) * out_w * out_cwords);
    uint64_t* out = bits.data();
    const __m256i ones16 = _mm256_set1_epi16(1);

    for (int oh = 0; oh < out_h; ++oh) {
        const int ih_base = oh * 2 - 1;
        const int ky0 = (ih_base < 0) ? 1 : 0;
        const int ky1 = (ih_base + 2 >= in_h) ? 2 : 3;  // exclusive
        for (int ow = 0; ow < out_w; ++ow) {
            const int iw_base = ow * 2 - 1;
            const int kx0 = (iw_base < 0) ? 1 : 0;
            const int kx1 = (iw_base + 2 >= in_w) ? 2 : 3;  // exclusive

            uint64_t word0 = 0;
            uint64_t word1 = 0;
            for (int oc0 = 0; oc0 < out_c; oc0 += 8) {
                __m256i sum0 = _mm256_setzero_si256();
                __m256i sum1 = _mm256_setzero_si256();
                __m256i sum2 = _mm256_setzero_si256();
                __m256i sum3 = _mm256_setzero_si256();
                __m256i sum4 = _mm256_setzero_si256();
                __m256i sum5 = _mm256_setzero_si256();
                __m256i sum6 = _mm256_setzero_si256();
                __m256i sum7 = _mm256_setzero_si256();

                for (int ky = ky0; ky < ky1; ++ky) {
                    const int ih = ih_base + ky;
                    for (int kx = kx0; kx < kx1; ++kx) {
                        const int iw = iw_base + kx;
                        const int tap = ky * 3 + kx;
                        const uint8_t* xpix = x + (static_cast<size_t>(ih) * in_w + iw) * in_c;
                        for (int ic = 0; ic < in_c; ic += 32) {
                            const uint8_t* xv = xpix + ic;
                            dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 0) * 9 + tap) * in_c + ic, ones16, sum0);
                            dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 1) * 9 + tap) * in_c + ic, ones16, sum1);
                            dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 2) * 9 + tap) * in_c + ic, ones16, sum2);
                            dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 3) * 9 + tap) * in_c + ic, ones16, sum3);
                            dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 4) * 9 + tap) * in_c + ic, ones16, sum4);
                            dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 5) * 9 + tap) * in_c + ic, ones16, sum5);
                            dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 6) * 9 + tap) * in_c + ic, ones16, sum6);
                            dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 7) * 9 + tap) * in_c + ic, ones16, sum7);
                        }
                    }
                }

                const uint64_t m = make_mask8_from_sum256_avx2(
                    sum0, sum1, sum2, sum3, sum4, sum5, sum6, sum7,
                    acc_threshold + oc0);
                if (oc0 < 64) word0 |= (m << oc0);
                else word1 |= (m << (oc0 - 64));
            }
            uint64_t* outpix = out + (static_cast<size_t>(oh) * out_w + ow) * out_cwords;
            outpix[0] = word0;
            outpix[1] = word1;
        }
    }
}

inline void conv3x3_u8hwc64_32x32_stage3_bits_pixel_dynamic_w16_avx2(
    const uint8_t* x, int oh, int ow,
    const int16_t* w_i16,
    const int32_t* acc_threshold,
    uint64_t* outpix) {

    constexpr int in_c = 64;
    constexpr int in_h = 32;
    constexpr int in_w = 32;
    constexpr int out_c = 128;
    const __m256i ones16 = _mm256_set1_epi16(1);

    const int ih_base = oh * 2 - 1;
    const int iw_base = ow * 2 - 1;
    const int ky0 = (ih_base < 0) ? 1 : 0;
    const int ky1 = (ih_base + 2 >= in_h) ? 2 : 3;
    const int kx0 = (iw_base < 0) ? 1 : 0;
    const int kx1 = (iw_base + 2 >= in_w) ? 2 : 3;

    uint64_t word0 = 0;
    uint64_t word1 = 0;
    for (int oc0 = 0; oc0 < out_c; oc0 += 8) {
        __m256i sum0 = _mm256_setzero_si256();
        __m256i sum1 = _mm256_setzero_si256();
        __m256i sum2 = _mm256_setzero_si256();
        __m256i sum3 = _mm256_setzero_si256();
        __m256i sum4 = _mm256_setzero_si256();
        __m256i sum5 = _mm256_setzero_si256();
        __m256i sum6 = _mm256_setzero_si256();
        __m256i sum7 = _mm256_setzero_si256();

        for (int ky = ky0; ky < ky1; ++ky) {
            const int ih = ih_base + ky;
            for (int kx = kx0; kx < kx1; ++kx) {
                const int iw = iw_base + kx;
                const int tap = ky * 3 + kx;
                const uint8_t* xpix = x + (static_cast<size_t>(ih) * in_w + iw) * in_c;
                const int16_t* wbase = w_i16 + (static_cast<size_t>(oc0) * 9 + tap) * in_c;
                for (int ic = 0; ic < in_c; ic += 32) {
                    const uint8_t* xv = xpix + ic;
                    dot32_u8s16_accum_avx2(xv, wbase + (static_cast<size_t>(0) * 9 * in_c) + ic, ones16, sum0);
                    dot32_u8s16_accum_avx2(xv, wbase + (static_cast<size_t>(1) * 9 * in_c) + ic, ones16, sum1);
                    dot32_u8s16_accum_avx2(xv, wbase + (static_cast<size_t>(2) * 9 * in_c) + ic, ones16, sum2);
                    dot32_u8s16_accum_avx2(xv, wbase + (static_cast<size_t>(3) * 9 * in_c) + ic, ones16, sum3);
                    dot32_u8s16_accum_avx2(xv, wbase + (static_cast<size_t>(4) * 9 * in_c) + ic, ones16, sum4);
                    dot32_u8s16_accum_avx2(xv, wbase + (static_cast<size_t>(5) * 9 * in_c) + ic, ones16, sum5);
                    dot32_u8s16_accum_avx2(xv, wbase + (static_cast<size_t>(6) * 9 * in_c) + ic, ones16, sum6);
                    dot32_u8s16_accum_avx2(xv, wbase + (static_cast<size_t>(7) * 9 * in_c) + ic, ones16, sum7);
                }
            }
        }

        const uint64_t m = make_mask8_from_sum256_avx2(
                    sum0, sum1, sum2, sum3, sum4, sum5, sum6, sum7,
                    acc_threshold + oc0);
        if (oc0 < 64) word0 |= (m << oc0);
        else word1 |= (m << (oc0 - 64));
    }
    outpix[0] = word0;
    outpix[1] = word1;
}

inline void conv3x3_u8hwc64_32x32_stage3_bits_pixel_inner_w16_avx2(
    const uint8_t* x, int oh, int ow,
    const int16_t* w_i16,
    const int32_t* acc_threshold,
    uint64_t* outpix) {

    constexpr int in_c = 64;
    constexpr int in_w = 32;
    constexpr int out_c = 128;
    const __m256i ones16 = _mm256_set1_epi16(1);

    const int ih_base = oh * 2 - 1;
    const int iw_base = ow * 2 - 1;

    uint64_t word0 = 0;
    uint64_t word1 = 0;
    for (int oc0 = 0; oc0 < out_c; oc0 += 8) {
        __m256i sum0 = _mm256_setzero_si256();
        __m256i sum1 = _mm256_setzero_si256();
        __m256i sum2 = _mm256_setzero_si256();
        __m256i sum3 = _mm256_setzero_si256();
        __m256i sum4 = _mm256_setzero_si256();
        __m256i sum5 = _mm256_setzero_si256();
        __m256i sum6 = _mm256_setzero_si256();
        __m256i sum7 = _mm256_setzero_si256();

        for (int ky = 0; ky < 3; ++ky) {
            const int ih = ih_base + ky;
            for (int kx = 0; kx < 3; ++kx) {
                const int iw = iw_base + kx;
                const int tap = ky * 3 + kx;
                const uint8_t* xpix = x + (static_cast<size_t>(ih) * in_w + iw) * in_c;
                const int16_t* wbase = w_i16 + (static_cast<size_t>(oc0) * 9 + tap) * in_c;
                const uint8_t* xv0 = xpix;
                const uint8_t* xv1 = xpix + 32;
                dot32_u8s16_accum_avx2(xv0, wbase + (static_cast<size_t>(0) * 9 * in_c),      ones16, sum0);
                dot32_u8s16_accum_avx2(xv1, wbase + (static_cast<size_t>(0) * 9 * in_c) + 32, ones16, sum0);
                dot32_u8s16_accum_avx2(xv0, wbase + (static_cast<size_t>(1) * 9 * in_c),      ones16, sum1);
                dot32_u8s16_accum_avx2(xv1, wbase + (static_cast<size_t>(1) * 9 * in_c) + 32, ones16, sum1);
                dot32_u8s16_accum_avx2(xv0, wbase + (static_cast<size_t>(2) * 9 * in_c),      ones16, sum2);
                dot32_u8s16_accum_avx2(xv1, wbase + (static_cast<size_t>(2) * 9 * in_c) + 32, ones16, sum2);
                dot32_u8s16_accum_avx2(xv0, wbase + (static_cast<size_t>(3) * 9 * in_c),      ones16, sum3);
                dot32_u8s16_accum_avx2(xv1, wbase + (static_cast<size_t>(3) * 9 * in_c) + 32, ones16, sum3);
                dot32_u8s16_accum_avx2(xv0, wbase + (static_cast<size_t>(4) * 9 * in_c),      ones16, sum4);
                dot32_u8s16_accum_avx2(xv1, wbase + (static_cast<size_t>(4) * 9 * in_c) + 32, ones16, sum4);
                dot32_u8s16_accum_avx2(xv0, wbase + (static_cast<size_t>(5) * 9 * in_c),      ones16, sum5);
                dot32_u8s16_accum_avx2(xv1, wbase + (static_cast<size_t>(5) * 9 * in_c) + 32, ones16, sum5);
                dot32_u8s16_accum_avx2(xv0, wbase + (static_cast<size_t>(6) * 9 * in_c),      ones16, sum6);
                dot32_u8s16_accum_avx2(xv1, wbase + (static_cast<size_t>(6) * 9 * in_c) + 32, ones16, sum6);
                dot32_u8s16_accum_avx2(xv0, wbase + (static_cast<size_t>(7) * 9 * in_c),      ones16, sum7);
                dot32_u8s16_accum_avx2(xv1, wbase + (static_cast<size_t>(7) * 9 * in_c) + 32, ones16, sum7);
            }
        }

        const uint64_t m = make_mask8_from_sum256_avx2(
                    sum0, sum1, sum2, sum3, sum4, sum5, sum6, sum7,
                    acc_threshold + oc0);
        if (oc0 < 64) word0 |= (m << oc0);
        else word1 |= (m << (oc0 - 64));
    }
    outpix[0] = word0;
    outpix[1] = word1;
}

void conv3x3_u8hwc64_32x32_to_bits128_16x16_s2p1_w16_splitinner_avx2(
    const uint8_t* x,
    const int16_t* w_i16,
    const int32_t* acc_threshold,
    std::vector<uint64_t>& bits) {

    constexpr int out_h = 16;
    constexpr int out_w = 16;
    constexpr int out_cwords = 2;

    bits.resize(static_cast<size_t>(out_h) * out_w * out_cwords);
    uint64_t* out = bits.data();

    // Border output pixels touch zero padding. Keep a small exact dynamic path for them.
    for (int ow = 0; ow < out_w; ++ow) {
        conv3x3_u8hwc64_32x32_stage3_bits_pixel_dynamic_w16_avx2(x, 0, ow, w_i16, acc_threshold, out + static_cast<size_t>(ow) * out_cwords);
        conv3x3_u8hwc64_32x32_stage3_bits_pixel_dynamic_w16_avx2(x, out_h - 1, ow, w_i16, acc_threshold, out + (static_cast<size_t>(out_h - 1) * out_w + ow) * out_cwords);
    }
    for (int oh = 1; oh < out_h - 1; ++oh) {
        conv3x3_u8hwc64_32x32_stage3_bits_pixel_dynamic_w16_avx2(x, oh, 0, w_i16, acc_threshold, out + (static_cast<size_t>(oh) * out_w) * out_cwords);
        conv3x3_u8hwc64_32x32_stage3_bits_pixel_dynamic_w16_avx2(x, oh, out_w - 1, w_i16, acc_threshold, out + (static_cast<size_t>(oh) * out_w + (out_w - 1)) * out_cwords);
    }

    // Interior pixels never touch padding, so all nine taps are valid.
    for (int oh = 1; oh < out_h - 1; ++oh) {
        for (int ow = 1; ow < out_w - 1; ++ow) {
            conv3x3_u8hwc64_32x32_stage3_bits_pixel_inner_w16_avx2(x, oh, ow, w_i16, acc_threshold,
                                                                   out + (static_cast<size_t>(oh) * out_w + ow) * out_cwords);
        }
    }
}


// V3.4A5 reduced-register conv->bits kernels.
// The previous fixed-shape bridge kernels use OC8: eight AVX2 accumulators are live
// together. On MSVC this can create register pressure around the dot32 helper.
// OC4 doubles the output-channel loop count, but often schedules more cleanly on
// x64/AVX2. It is still FPGA-friendly: direct fixed 3x3 INT8 MAC, no im2col buffer,
// no dynamic structure, and direct threshold-to-bit packing.
inline uint64_t make_mask4_from_acc(
    int32_t a0, int32_t a1, int32_t a2, int32_t a3,
    const int32_t* th) {
    uint64_t m = 0;
    if (a0 >= th[0]) m |= UINT64_C(1) << 0;
    if (a1 >= th[1]) m |= UINT64_C(1) << 1;
    if (a2 >= th[2]) m |= UINT64_C(1) << 2;
    if (a3 >= th[3]) m |= UINT64_C(1) << 3;
    return m;
}

void conv3x3_u8hwc32_64x64_to_bits64_32x32_s2p1_oc4_avx2(
    const uint8_t* x,
    const int8_t* w_ohwi,
    const int32_t* acc_threshold,
    std::vector<uint64_t>& bits) {

    constexpr int in_c = 32;
    constexpr int in_h = 64;
    constexpr int in_w = 64;
    constexpr int out_c = 64;
    constexpr int out_h = 32;
    constexpr int out_w = 32;

    bits.resize(static_cast<size_t>(out_h) * out_w);
    uint64_t* out = bits.data();
    const __m256i ones16 = _mm256_set1_epi16(1);

    for (int oh = 0; oh < out_h; ++oh) {
        const int ih_base = oh * 2 - 1;
        const int ky0 = (ih_base < 0) ? 1 : 0;
        const int ky1 = (ih_base + 2 >= in_h) ? 2 : 3;  // exclusive
        for (int ow = 0; ow < out_w; ++ow) {
            const int iw_base = ow * 2 - 1;
            const int kx0 = (iw_base < 0) ? 1 : 0;
            const int kx1 = (iw_base + 2 >= in_w) ? 2 : 3;  // exclusive

            uint64_t word0 = 0;
            for (int oc0 = 0; oc0 < out_c; oc0 += 4) {
                __m256i sum0 = _mm256_setzero_si256();
                __m256i sum1 = _mm256_setzero_si256();
                __m256i sum2 = _mm256_setzero_si256();
                __m256i sum3 = _mm256_setzero_si256();

                for (int ky = ky0; ky < ky1; ++ky) {
                    const int ih = ih_base + ky;
                    for (int kx = kx0; kx < kx1; ++kx) {
                        const int iw = iw_base + kx;
                        const int tap = ky * 3 + kx;
                        const uint8_t* xv = x + (static_cast<size_t>(ih) * in_w + iw) * in_c;
                        dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 0) * 9 + tap) * in_c, ones16, sum0);
                        dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 1) * 9 + tap) * in_c, ones16, sum1);
                        dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 2) * 9 + tap) * in_c, ones16, sum2);
                        dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 3) * 9 + tap) * in_c, ones16, sum3);
                    }
                }

                const uint64_t m = make_mask4_from_acc(
                    hsum256_epi32(sum0), hsum256_epi32(sum1),
                    hsum256_epi32(sum2), hsum256_epi32(sum3),
                    acc_threshold + oc0);
                word0 |= (m << oc0);
            }
            out[static_cast<size_t>(oh) * out_w + ow] = word0;
        }
    }
}

void conv3x3_u8hwc64_32x32_to_bits128_16x16_s2p1_oc4_avx2(
    const uint8_t* x,
    const int8_t* w_ohwi,
    const int32_t* acc_threshold,
    std::vector<uint64_t>& bits) {

    constexpr int in_c = 64;
    constexpr int in_h = 32;
    constexpr int in_w = 32;
    constexpr int out_c = 128;
    constexpr int out_h = 16;
    constexpr int out_w = 16;
    constexpr int out_cwords = 2;

    bits.resize(static_cast<size_t>(out_h) * out_w * out_cwords);
    uint64_t* out = bits.data();
    const __m256i ones16 = _mm256_set1_epi16(1);

    for (int oh = 0; oh < out_h; ++oh) {
        const int ih_base = oh * 2 - 1;
        const int ky0 = (ih_base < 0) ? 1 : 0;
        const int ky1 = (ih_base + 2 >= in_h) ? 2 : 3;  // exclusive
        for (int ow = 0; ow < out_w; ++ow) {
            const int iw_base = ow * 2 - 1;
            const int kx0 = (iw_base < 0) ? 1 : 0;
            const int kx1 = (iw_base + 2 >= in_w) ? 2 : 3;  // exclusive

            uint64_t word0 = 0;
            uint64_t word1 = 0;
            for (int oc0 = 0; oc0 < out_c; oc0 += 4) {
                __m256i sum0 = _mm256_setzero_si256();
                __m256i sum1 = _mm256_setzero_si256();
                __m256i sum2 = _mm256_setzero_si256();
                __m256i sum3 = _mm256_setzero_si256();

                for (int ky = ky0; ky < ky1; ++ky) {
                    const int ih = ih_base + ky;
                    for (int kx = kx0; kx < kx1; ++kx) {
                        const int iw = iw_base + kx;
                        const int tap = ky * 3 + kx;
                        const uint8_t* xpix = x + (static_cast<size_t>(ih) * in_w + iw) * in_c;
                        for (int ic = 0; ic < in_c; ic += 32) {
                            const uint8_t* xv = xpix + ic;
                            dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 0) * 9 + tap) * in_c + ic, ones16, sum0);
                            dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 1) * 9 + tap) * in_c + ic, ones16, sum1);
                            dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 2) * 9 + tap) * in_c + ic, ones16, sum2);
                            dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 3) * 9 + tap) * in_c + ic, ones16, sum3);
                        }
                    }
                }

                const uint64_t m = make_mask4_from_acc(
                    hsum256_epi32(sum0), hsum256_epi32(sum1),
                    hsum256_epi32(sum2), hsum256_epi32(sum3),
                    acc_threshold + oc0);
                if (oc0 < 64) word0 |= (m << oc0);
                else word1 |= (m << (oc0 - 64));
            }
            uint64_t* outpix = out + (static_cast<size_t>(oh) * out_w + ow) * out_cwords;
            outpix[0] = word0;
            outpix[1] = word1;
        }
    }
}



// Path-A v2 fixed-shape AVX2 kernels.
// These are CPU implementation optimizations only. The network math is unchanged:
// fixed 3x3 INT8 MAC, fixed-point requant where needed, accumulator-threshold compare,
// and direct uint64 bit packing for INT8->BNN bridge layers.
#if TB_USE_AVX2
inline void store_requant8_u8(
    int32_t a0, int32_t a1, int32_t a2, int32_t a3,
    int32_t a4, int32_t a5, int32_t a6, int32_t a7,
    const AffineQuantParam* rq, uint8_t* y) {
    y[0] = requant_u8(a0, rq[0]);
    y[1] = requant_u8(a1, rq[1]);
    y[2] = requant_u8(a2, rq[2]);
    y[3] = requant_u8(a3, rq[3]);
    y[4] = requant_u8(a4, rq[4]);
    y[5] = requant_u8(a5, rq[5]);
    y[6] = requant_u8(a6, rq[6]);
    y[7] = requant_u8(a7, rq[7]);
}

void conv3x3_u8hwc32_64x64_to_u8hwc32_s2p1_w16_avx2(
    const uint8_t* x,
    const int16_t* w_i16,
    const AffineQuantParam* rq,
    std::vector<uint8_t>& y) {

    constexpr int in_c = 32;
    constexpr int in_h = 64;
    constexpr int in_w = 64;
    constexpr int out_c = 32;
    constexpr int out_h = 32;
    constexpr int out_w = 32;

    y.resize(static_cast<size_t>(out_h) * out_w * out_c);
    uint8_t* out = y.data();
    const __m256i ones16 = _mm256_set1_epi16(1);

    for (int oh = 0; oh < out_h; ++oh) {
        const int ih_base = oh * 2 - 1;
        const int ky0 = (ih_base < 0) ? 1 : 0;
        const int ky1 = (ih_base + 2 >= in_h) ? 2 : 3;
        for (int ow = 0; ow < out_w; ++ow) {
            const int iw_base = ow * 2 - 1;
            const int kx0 = (iw_base < 0) ? 1 : 0;
            const int kx1 = (iw_base + 2 >= in_w) ? 2 : 3;
            uint8_t* ypix = out + (static_cast<size_t>(oh) * out_w + ow) * out_c;

            for (int oc0 = 0; oc0 < out_c; oc0 += 8) {
                __m256i sum0 = _mm256_setzero_si256();
                __m256i sum1 = _mm256_setzero_si256();
                __m256i sum2 = _mm256_setzero_si256();
                __m256i sum3 = _mm256_setzero_si256();
                __m256i sum4 = _mm256_setzero_si256();
                __m256i sum5 = _mm256_setzero_si256();
                __m256i sum6 = _mm256_setzero_si256();
                __m256i sum7 = _mm256_setzero_si256();

                for (int ky = ky0; ky < ky1; ++ky) {
                    const int ih = ih_base + ky;
                    for (int kx = kx0; kx < kx1; ++kx) {
                        const int iw = iw_base + kx;
                        const int tap = ky * 3 + kx;
                        const uint8_t* xv = x + (static_cast<size_t>(ih) * in_w + iw) * in_c;
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 0) * 9 + tap) * in_c, ones16, sum0);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 1) * 9 + tap) * in_c, ones16, sum1);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 2) * 9 + tap) * in_c, ones16, sum2);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 3) * 9 + tap) * in_c, ones16, sum3);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 4) * 9 + tap) * in_c, ones16, sum4);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 5) * 9 + tap) * in_c, ones16, sum5);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 6) * 9 + tap) * in_c, ones16, sum6);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 7) * 9 + tap) * in_c, ones16, sum7);
                    }
                }

                store_requant8_u8(
                    hsum256_epi32(sum0), hsum256_epi32(sum1), hsum256_epi32(sum2), hsum256_epi32(sum3),
                    hsum256_epi32(sum4), hsum256_epi32(sum5), hsum256_epi32(sum6), hsum256_epi32(sum7),
                    rq + oc0, ypix + oc0);
            }
        }
    }
}

void conv3x3_u8hwc32_32x32_to_u8hwc32_s1p1_w16_avx2(
    const uint8_t* x,
    const int16_t* w_i16,
    const AffineQuantParam* rq,
    std::vector<uint8_t>& y) {

    constexpr int in_c = 32;
    constexpr int in_h = 32;
    constexpr int in_w = 32;
    constexpr int out_c = 32;
    constexpr int out_h = 32;
    constexpr int out_w = 32;

    y.resize(static_cast<size_t>(out_h) * out_w * out_c);
    uint8_t* out = y.data();
    const __m256i ones16 = _mm256_set1_epi16(1);

    for (int oh = 0; oh < out_h; ++oh) {
        const int ih_base = oh - 1;
        const int ky0 = (ih_base < 0) ? 1 : 0;
        const int ky1 = (ih_base + 2 >= in_h) ? 2 : 3;
        for (int ow = 0; ow < out_w; ++ow) {
            const int iw_base = ow - 1;
            const int kx0 = (iw_base < 0) ? 1 : 0;
            const int kx1 = (iw_base + 2 >= in_w) ? 2 : 3;
            uint8_t* ypix = out + (static_cast<size_t>(oh) * out_w + ow) * out_c;

            for (int oc0 = 0; oc0 < out_c; oc0 += 8) {
                __m256i sum0 = _mm256_setzero_si256();
                __m256i sum1 = _mm256_setzero_si256();
                __m256i sum2 = _mm256_setzero_si256();
                __m256i sum3 = _mm256_setzero_si256();
                __m256i sum4 = _mm256_setzero_si256();
                __m256i sum5 = _mm256_setzero_si256();
                __m256i sum6 = _mm256_setzero_si256();
                __m256i sum7 = _mm256_setzero_si256();

                for (int ky = ky0; ky < ky1; ++ky) {
                    const int ih = ih_base + ky;
                    for (int kx = kx0; kx < kx1; ++kx) {
                        const int iw = iw_base + kx;
                        const int tap = ky * 3 + kx;
                        const uint8_t* xv = x + (static_cast<size_t>(ih) * in_w + iw) * in_c;
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 0) * 9 + tap) * in_c, ones16, sum0);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 1) * 9 + tap) * in_c, ones16, sum1);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 2) * 9 + tap) * in_c, ones16, sum2);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 3) * 9 + tap) * in_c, ones16, sum3);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 4) * 9 + tap) * in_c, ones16, sum4);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 5) * 9 + tap) * in_c, ones16, sum5);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 6) * 9 + tap) * in_c, ones16, sum6);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 7) * 9 + tap) * in_c, ones16, sum7);
                    }
                }

                store_requant8_u8(
                    hsum256_epi32(sum0), hsum256_epi32(sum1), hsum256_epi32(sum2), hsum256_epi32(sum3),
                    hsum256_epi32(sum4), hsum256_epi32(sum5), hsum256_epi32(sum6), hsum256_epi32(sum7),
                    rq + oc0, ypix + oc0);
            }
        }
    }
}

void conv3x3_u8hwc32_32x32_to_bits64_32x32_s1p1_w16_avx2(
    const uint8_t* x,
    const int16_t* w_i16,
    const int32_t* acc_threshold,
    std::vector<uint64_t>& bits) {

    constexpr int in_c = 32;
    constexpr int in_h = 32;
    constexpr int in_w = 32;
    constexpr int out_c = 64;
    constexpr int out_h = 32;
    constexpr int out_w = 32;

    bits.resize(static_cast<size_t>(out_h) * out_w);
    uint64_t* out = bits.data();
    const __m256i ones16 = _mm256_set1_epi16(1);

    for (int oh = 0; oh < out_h; ++oh) {
        const int ih_base = oh - 1;
        const int ky0 = (ih_base < 0) ? 1 : 0;
        const int ky1 = (ih_base + 2 >= in_h) ? 2 : 3;
        for (int ow = 0; ow < out_w; ++ow) {
            const int iw_base = ow - 1;
            const int kx0 = (iw_base < 0) ? 1 : 0;
            const int kx1 = (iw_base + 2 >= in_w) ? 2 : 3;

            uint64_t word0 = 0;
            for (int oc0 = 0; oc0 < out_c; oc0 += 8) {
                __m256i sum0 = _mm256_setzero_si256();
                __m256i sum1 = _mm256_setzero_si256();
                __m256i sum2 = _mm256_setzero_si256();
                __m256i sum3 = _mm256_setzero_si256();
                __m256i sum4 = _mm256_setzero_si256();
                __m256i sum5 = _mm256_setzero_si256();
                __m256i sum6 = _mm256_setzero_si256();
                __m256i sum7 = _mm256_setzero_si256();

                for (int ky = ky0; ky < ky1; ++ky) {
                    const int ih = ih_base + ky;
                    for (int kx = kx0; kx < kx1; ++kx) {
                        const int iw = iw_base + kx;
                        const int tap = ky * 3 + kx;
                        const uint8_t* xv = x + (static_cast<size_t>(ih) * in_w + iw) * in_c;
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 0) * 9 + tap) * in_c, ones16, sum0);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 1) * 9 + tap) * in_c, ones16, sum1);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 2) * 9 + tap) * in_c, ones16, sum2);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 3) * 9 + tap) * in_c, ones16, sum3);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 4) * 9 + tap) * in_c, ones16, sum4);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 5) * 9 + tap) * in_c, ones16, sum5);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 6) * 9 + tap) * in_c, ones16, sum6);
                        dot32_u8s16_accum_avx2(xv, w_i16 + (static_cast<size_t>(oc0 + 7) * 9 + tap) * in_c, ones16, sum7);
                    }
                }

                const uint64_t m = make_mask8_from_sum256_avx2(
                    sum0, sum1, sum2, sum3, sum4, sum5, sum6, sum7,
                    acc_threshold + oc0);
                word0 |= (m << oc0);
            }
            out[static_cast<size_t>(oh) * out_w + ow] = word0;
        }
    }
}
#endif

void conv3x3_u8hwc_to_u8hwc_oc8_avx2(
    const uint8_t* x, int in_c, int in_h, int in_w,
    const int8_t* w_ohwi, const AffineQuantParam* rq,
    int out_c, int stride, int pad,
    std::vector<uint8_t>& y) {

    const int out_h = (in_h + 2 * pad - 3) / stride + 1;
    const int out_w = (in_w + 2 * pad - 3) / stride + 1;
    y.resize(static_cast<size_t>(out_h) * out_w * out_c);
    const __m256i ones16 = _mm256_set1_epi16(1);

    for (int oh = 0; oh < out_h; ++oh) {
        for (int ow = 0; ow < out_w; ++ow) {
            uint8_t* ypix = y.data() + idx_hwc(oh, ow, 0, out_w, out_c);
            const bool interior = (stride == 1 && pad == 1 && oh > 0 && oh < out_h - 1 && ow > 0 && ow < out_w - 1);

            for (int oc0 = 0; oc0 < out_c; oc0 += 8) {
                __m256i sum0 = _mm256_setzero_si256();
                __m256i sum1 = _mm256_setzero_si256();
                __m256i sum2 = _mm256_setzero_si256();
                __m256i sum3 = _mm256_setzero_si256();
                __m256i sum4 = _mm256_setzero_si256();
                __m256i sum5 = _mm256_setzero_si256();
                __m256i sum6 = _mm256_setzero_si256();
                __m256i sum7 = _mm256_setzero_si256();
                int32_t tail[8] = {0,0,0,0,0,0,0,0};

                if (interior) {
                    for (int ky = 0; ky < 3; ++ky) {
                        const int ih = oh + ky - 1;
                        for (int kx = 0; kx < 3; ++kx) {
                            const int iw = ow + kx - 1;
                            const int tap = ky * 3 + kx;
                            const uint8_t* xpix = x + idx_hwc(ih, iw, 0, in_w, in_c);
                            int ic = 0;
                            for (; ic + 31 < in_c; ic += 32) {
                                const uint8_t* xv = xpix + ic;
                                dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 0) * 9 + tap) * in_c + ic, ones16, sum0);
                                dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 1) * 9 + tap) * in_c + ic, ones16, sum1);
                                dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 2) * 9 + tap) * in_c + ic, ones16, sum2);
                                dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 3) * 9 + tap) * in_c + ic, ones16, sum3);
                                dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 4) * 9 + tap) * in_c + ic, ones16, sum4);
                                dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 5) * 9 + tap) * in_c + ic, ones16, sum5);
                                dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 6) * 9 + tap) * in_c + ic, ones16, sum6);
                                dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 7) * 9 + tap) * in_c + ic, ones16, sum7);
                            }
                            if (ic < in_c) {
                                for (int ob=0; ob<8; ++ob) dot_tail_u8s8_accum(xpix+ic, w_ohwi + (static_cast<size_t>(oc0+ob)*9+tap)*in_c+ic, in_c-ic, tail[ob]);
                            }
                        }
                    }
                } else {
                    for (int ky = 0; ky < 3; ++ky) {
                        const int ih = oh * stride + ky - pad;
                        if (ih < 0 || ih >= in_h) continue;
                        for (int kx = 0; kx < 3; ++kx) {
                            const int iw = ow * stride + kx - pad;
                            if (iw < 0 || iw >= in_w) continue;
                            const int tap = ky * 3 + kx;
                            const uint8_t* xpix = x + idx_hwc(ih, iw, 0, in_w, in_c);
                            int ic = 0;
                            for (; ic + 31 < in_c; ic += 32) {
                                const uint8_t* xv = xpix + ic;
                                dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 0) * 9 + tap) * in_c + ic, ones16, sum0);
                                dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 1) * 9 + tap) * in_c + ic, ones16, sum1);
                                dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 2) * 9 + tap) * in_c + ic, ones16, sum2);
                                dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 3) * 9 + tap) * in_c + ic, ones16, sum3);
                                dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 4) * 9 + tap) * in_c + ic, ones16, sum4);
                                dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 5) * 9 + tap) * in_c + ic, ones16, sum5);
                                dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 6) * 9 + tap) * in_c + ic, ones16, sum6);
                                dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 7) * 9 + tap) * in_c + ic, ones16, sum7);
                            }
                            if (ic < in_c) {
                                for (int ob=0; ob<8; ++ob) dot_tail_u8s8_accum(xpix+ic, w_ohwi + (static_cast<size_t>(oc0+ob)*9+tap)*in_c+ic, in_c-ic, tail[ob]);
                            }
                        }
                    }
                }

                ypix[oc0 + 0] = requant_u8(hsum256_epi32(sum0) + tail[0], rq[oc0 + 0]);
                ypix[oc0 + 1] = requant_u8(hsum256_epi32(sum1) + tail[1], rq[oc0 + 1]);
                ypix[oc0 + 2] = requant_u8(hsum256_epi32(sum2) + tail[2], rq[oc0 + 2]);
                ypix[oc0 + 3] = requant_u8(hsum256_epi32(sum3) + tail[3], rq[oc0 + 3]);
                ypix[oc0 + 4] = requant_u8(hsum256_epi32(sum4) + tail[4], rq[oc0 + 4]);
                ypix[oc0 + 5] = requant_u8(hsum256_epi32(sum5) + tail[5], rq[oc0 + 5]);
                ypix[oc0 + 6] = requant_u8(hsum256_epi32(sum6) + tail[6], rq[oc0 + 6]);
                ypix[oc0 + 7] = requant_u8(hsum256_epi32(sum7) + tail[7], rq[oc0 + 7]);
            }
        }
    }
}


// V3.4A3 stage1-only fixed-shape kernel.
// Shape: H=W=64, IC=32, OC=32, 3x3 stride=1 pad=1, HWC uint8 activation.
//
// The older stage1 AVX2 kernel computed one output pixel at a time and reused neither
// weight vectors nor their int16 expansions across adjacent spatial positions.  This
// kernel keeps the same arithmetic and requantization, but for the interior region it
// computes 4 adjacent output pixels for 2 output channels at once.  For each tap and
// output channel, the 32 int8 weights are loaded/expanded once and applied to 4 HWC
// input pixels.  This is still FPGA-friendly direct 3x3 MAC logic: no SE/attention,
// no dynamic branch, no model change, and no change to W1A1 coverage.
inline void dot32_u8s8_accum1_with_w16_avx2(
    const uint8_t* x,
    const __m256i w16_lo,
    const __m256i w16_hi,
    const __m256i ones16,
    __m256i& sum32) {
    const __m128i xu8_lo = _mm_loadu_si128(reinterpret_cast<const __m128i*>(x));
    const __m128i xu8_hi = _mm_loadu_si128(reinterpret_cast<const __m128i*>(x + 16));
    const __m256i x16_lo = _mm256_cvtepu8_epi16(xu8_lo);
    const __m256i x16_hi = _mm256_cvtepu8_epi16(xu8_hi);
    const __m256i p16_lo = _mm256_mullo_epi16(x16_lo, w16_lo);
    const __m256i p16_hi = _mm256_mullo_epi16(x16_hi, w16_hi);
    sum32 = _mm256_add_epi32(sum32, _mm256_madd_epi16(p16_lo, ones16));
    sum32 = _mm256_add_epi32(sum32, _mm256_madd_epi16(p16_hi, ones16));
}

inline void dot32_u8s8_accum4_reuse_w_avx2(
    const uint8_t* x0,
    const uint8_t* x1,
    const uint8_t* x2,
    const uint8_t* x3,
    const int8_t* w,
    const __m256i ones16,
    __m256i& s0,
    __m256i& s1,
    __m256i& s2,
    __m256i& s3) {
    const __m128i ws8_lo = _mm_loadu_si128(reinterpret_cast<const __m128i*>(w));
    const __m128i ws8_hi = _mm_loadu_si128(reinterpret_cast<const __m128i*>(w + 16));
    const __m256i w16_lo = _mm256_cvtepi8_epi16(ws8_lo);
    const __m256i w16_hi = _mm256_cvtepi8_epi16(ws8_hi);
    dot32_u8s8_accum1_with_w16_avx2(x0, w16_lo, w16_hi, ones16, s0);
    dot32_u8s8_accum1_with_w16_avx2(x1, w16_lo, w16_hi, ones16, s1);
    dot32_u8s8_accum1_with_w16_avx2(x2, w16_lo, w16_hi, ones16, s2);
    dot32_u8s8_accum1_with_w16_avx2(x3, w16_lo, w16_hi, ones16, s3);
}

inline void conv3x3_u8hwc32_64x64_stage1_pixel_exact_avx2(
    const uint8_t* x,
    int oh,
    int ow,
    const int8_t* w_ohwi,
    const AffineQuantParam* rq,
    uint8_t* ypix) {
    constexpr int in_c = 32;
    constexpr int in_h = 64;
    constexpr int in_w = 64;
    constexpr int out_c = 32;
    const __m256i ones16 = _mm256_set1_epi16(1);

    for (int oc = 0; oc < out_c; ++oc) {
        __m256i sum = _mm256_setzero_si256();
        for (int ky = 0; ky < 3; ++ky) {
            const int ih = oh + ky - 1;
            if (ih < 0 || ih >= in_h) continue;
            for (int kx = 0; kx < 3; ++kx) {
                const int iw = ow + kx - 1;
                if (iw < 0 || iw >= in_w) continue;
                const int tap = ky * 3 + kx;
                const uint8_t* xpix = x + (static_cast<size_t>(ih) * in_w + iw) * in_c;
                const int8_t* wptr = w_ohwi + (static_cast<size_t>(oc) * 9 + tap) * in_c;
                dot32_u8s8_accum_avx2(xpix, wptr, ones16, sum);
            }
        }
        ypix[oc] = requant_u8(hsum256_epi32(sum), rq[oc]);
    }
}


// V3.4A5 stage1 fixed-shape split-border OC8 kernel.
// Shape: H=W=64, IC=32, OC=32, 3x3 stride=1 pad=1, HWC uint8 activation.
//
// Compared with the generic OC8 stage1 path, the hot interior loop uses compile-time
// constants and removes per-pixel boundary checks, tail handling, and generic stride/pad
// branches. The border ring is computed by the exact scalar-pixel AVX2 helper above.
// This is deliberately conservative for FPGA migration: direct 3x3 INT8 MAC, OC8
// grouping, fixed-point requant, no im2col, no Winograd, no attention/SE, no layout change.
void conv3x3_u8hwc32_64x64_to_u8hwc32_s1p1_splitborder_oc8_avx2(
    const uint8_t* x,
    const int8_t* w_ohwi,
    const AffineQuantParam* rq,
    std::vector<uint8_t>& y) {

    constexpr int C = 32;
    constexpr int H = 64;
    constexpr int W = 64;
    y.resize(static_cast<size_t>(H) * W * C);
    const __m256i ones16 = _mm256_set1_epi16(1);

    // Exact border path: top/bottom rows and left/right columns.
    for (int ow = 0; ow < W; ++ow) {
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_avx2(x, 0, ow, w_ohwi, rq, y.data() + idx_hwc(0, ow, 0, W, C));
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_avx2(x, H - 1, ow, w_ohwi, rq, y.data() + idx_hwc(H - 1, ow, 0, W, C));
    }
    for (int oh = 1; oh < H - 1; ++oh) {
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_avx2(x, oh, 0, w_ohwi, rq, y.data() + idx_hwc(oh, 0, 0, W, C));
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_avx2(x, oh, W - 1, w_ohwi, rq, y.data() + idx_hwc(oh, W - 1, 0, W, C));
    }

    // Interior hot path: fixed 3x3, fixed IC=32, fixed OC8.
    // No tail loop is needed because IC is exactly one AVX2 dot block.
    for (int oh = 1; oh < H - 1; ++oh) {
        const size_t row_base = static_cast<size_t>(oh) * W;
        for (int ow = 1; ow < W - 1; ++ow) {
            uint8_t* ypix = y.data() + (row_base + ow) * C;
            for (int oc0 = 0; oc0 < C; oc0 += 8) {
                __m256i sum0 = _mm256_setzero_si256();
                __m256i sum1 = _mm256_setzero_si256();
                __m256i sum2 = _mm256_setzero_si256();
                __m256i sum3 = _mm256_setzero_si256();
                __m256i sum4 = _mm256_setzero_si256();
                __m256i sum5 = _mm256_setzero_si256();
                __m256i sum6 = _mm256_setzero_si256();
                __m256i sum7 = _mm256_setzero_si256();

                for (int ky = 0; ky < 3; ++ky) {
                    const int ih = oh + ky - 1;
                    const size_t xrow = static_cast<size_t>(ih) * W;
                    for (int kx = 0; kx < 3; ++kx) {
                        const int iw = ow + kx - 1;
                        const int tap = ky * 3 + kx;
                        const uint8_t* xpix = x + (xrow + iw) * C;
                        dot32_u8s8_accum_avx2(xpix, w_ohwi + (static_cast<size_t>(oc0 + 0) * 9 + tap) * C, ones16, sum0);
                        dot32_u8s8_accum_avx2(xpix, w_ohwi + (static_cast<size_t>(oc0 + 1) * 9 + tap) * C, ones16, sum1);
                        dot32_u8s8_accum_avx2(xpix, w_ohwi + (static_cast<size_t>(oc0 + 2) * 9 + tap) * C, ones16, sum2);
                        dot32_u8s8_accum_avx2(xpix, w_ohwi + (static_cast<size_t>(oc0 + 3) * 9 + tap) * C, ones16, sum3);
                        dot32_u8s8_accum_avx2(xpix, w_ohwi + (static_cast<size_t>(oc0 + 4) * 9 + tap) * C, ones16, sum4);
                        dot32_u8s8_accum_avx2(xpix, w_ohwi + (static_cast<size_t>(oc0 + 5) * 9 + tap) * C, ones16, sum5);
                        dot32_u8s8_accum_avx2(xpix, w_ohwi + (static_cast<size_t>(oc0 + 6) * 9 + tap) * C, ones16, sum6);
                        dot32_u8s8_accum_avx2(xpix, w_ohwi + (static_cast<size_t>(oc0 + 7) * 9 + tap) * C, ones16, sum7);
                    }
                }

                ypix[oc0 + 0] = requant_u8(hsum256_epi32(sum0), rq[oc0 + 0]);
                ypix[oc0 + 1] = requant_u8(hsum256_epi32(sum1), rq[oc0 + 1]);
                ypix[oc0 + 2] = requant_u8(hsum256_epi32(sum2), rq[oc0 + 2]);
                ypix[oc0 + 3] = requant_u8(hsum256_epi32(sum3), rq[oc0 + 3]);
                ypix[oc0 + 4] = requant_u8(hsum256_epi32(sum4), rq[oc0 + 4]);
                ypix[oc0 + 5] = requant_u8(hsum256_epi32(sum5), rq[oc0 + 5]);
                ypix[oc0 + 6] = requant_u8(hsum256_epi32(sum6), rq[oc0 + 6]);
                ypix[oc0 + 7] = requant_u8(hsum256_epi32(sum7), rq[oc0 + 7]);
            }
        }
    }
}

void conv3x3_u8hwc32_64x64_to_u8hwc32_s1p1_tile4oc2_avx2(
    const uint8_t* x,
    const int8_t* w_ohwi,
    const AffineQuantParam* rq,
    std::vector<uint8_t>& y) {

    constexpr int C = 32;
    constexpr int H = 64;
    constexpr int W = 64;
    y.resize(static_cast<size_t>(H) * W * C);
    const __m256i ones16 = _mm256_set1_epi16(1);

    // Exact border path: only the outer ring needs padding checks.
    for (int ow = 0; ow < W; ++ow) {
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_avx2(x, 0, ow, w_ohwi, rq, y.data() + idx_hwc(0, ow, 0, W, C));
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_avx2(x, H - 1, ow, w_ohwi, rq, y.data() + idx_hwc(H - 1, ow, 0, W, C));
    }
    for (int oh = 1; oh < H - 1; ++oh) {
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_avx2(x, oh, 0, w_ohwi, rq, y.data() + idx_hwc(oh, 0, 0, W, C));
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_avx2(x, oh, W - 1, w_ohwi, rq, y.data() + idx_hwc(oh, W - 1, 0, W, C));
    }

    // Interior fast path. Process 4 adjacent output pixels and 2 output channels.
    for (int oh = 1; oh < H - 1; ++oh) {
        int ow = 1;
        for (; ow + 3 < W - 1; ow += 4) {
            uint8_t* y0 = y.data() + idx_hwc(oh, ow + 0, 0, W, C);
            uint8_t* y1 = y.data() + idx_hwc(oh, ow + 1, 0, W, C);
            uint8_t* y2 = y.data() + idx_hwc(oh, ow + 2, 0, W, C);
            uint8_t* y3 = y.data() + idx_hwc(oh, ow + 3, 0, W, C);

            for (int oc0 = 0; oc0 < C; oc0 += 2) {
                __m256i s00 = _mm256_setzero_si256();
                __m256i s01 = _mm256_setzero_si256();
                __m256i s02 = _mm256_setzero_si256();
                __m256i s03 = _mm256_setzero_si256();
                __m256i s10 = _mm256_setzero_si256();
                __m256i s11 = _mm256_setzero_si256();
                __m256i s12 = _mm256_setzero_si256();
                __m256i s13 = _mm256_setzero_si256();

                for (int ky = 0; ky < 3; ++ky) {
                    const int ih = oh + ky - 1;
                    for (int kx = 0; kx < 3; ++kx) {
                        const int iw = ow + kx - 1;
                        const int tap = ky * 3 + kx;
                        const uint8_t* x0 = x + (static_cast<size_t>(ih) * W + (iw + 0)) * C;
                        const uint8_t* x1 = x + (static_cast<size_t>(ih) * W + (iw + 1)) * C;
                        const uint8_t* x2 = x + (static_cast<size_t>(ih) * W + (iw + 2)) * C;
                        const uint8_t* x3 = x + (static_cast<size_t>(ih) * W + (iw + 3)) * C;
                        const int8_t* w0 = w_ohwi + (static_cast<size_t>(oc0 + 0) * 9 + tap) * C;
                        const int8_t* w1 = w_ohwi + (static_cast<size_t>(oc0 + 1) * 9 + tap) * C;
                        dot32_u8s8_accum4_reuse_w_avx2(x0, x1, x2, x3, w0, ones16, s00, s01, s02, s03);
                        dot32_u8s8_accum4_reuse_w_avx2(x0, x1, x2, x3, w1, ones16, s10, s11, s12, s13);
                    }
                }

                y0[oc0 + 0] = requant_u8(hsum256_epi32(s00), rq[oc0 + 0]);
                y1[oc0 + 0] = requant_u8(hsum256_epi32(s01), rq[oc0 + 0]);
                y2[oc0 + 0] = requant_u8(hsum256_epi32(s02), rq[oc0 + 0]);
                y3[oc0 + 0] = requant_u8(hsum256_epi32(s03), rq[oc0 + 0]);
                y0[oc0 + 1] = requant_u8(hsum256_epi32(s10), rq[oc0 + 1]);
                y1[oc0 + 1] = requant_u8(hsum256_epi32(s11), rq[oc0 + 1]);
                y2[oc0 + 1] = requant_u8(hsum256_epi32(s12), rq[oc0 + 1]);
                y3[oc0 + 1] = requant_u8(hsum256_epi32(s13), rq[oc0 + 1]);
            }
        }

        // Two-pixel tail: ow=61,62 for the 62-wide interior region.
        for (; ow < W - 1; ++ow) {
            conv3x3_u8hwc32_64x64_stage1_pixel_exact_avx2(x, oh, ow, w_ohwi, rq, y.data() + idx_hwc(oh, ow, 0, W, C));
        }
    }
}

#endif


// V3.5 stage1 W16-scratch kernels.
// Exported weights are still INT8. At startup we build a thread-local int16 copy of
// stage1 weights so the AVX2 hot loop does not repeatedly execute cvtepi8_epi16 for
// every output pixel and output channel. Arithmetic remains exact int32 accumulation
// of uint8 activation * int8 weight, followed by the same fixed-point requantization.
inline void dot32_u8s16_accum4_reuse_w16_avx2(
    const uint8_t* x0,
    const uint8_t* x1,
    const uint8_t* x2,
    const uint8_t* x3,
    const int16_t* w16,
    const __m256i ones16,
    __m256i& s0,
    __m256i& s1,
    __m256i& s2,
    __m256i& s3) {
    const __m256i w16_lo = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(w16));
    const __m256i w16_hi = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(w16 + 16));
    dot32_u8s8_accum1_with_w16_avx2(x0, w16_lo, w16_hi, ones16, s0);
    dot32_u8s8_accum1_with_w16_avx2(x1, w16_lo, w16_hi, ones16, s1);
    dot32_u8s8_accum1_with_w16_avx2(x2, w16_lo, w16_hi, ones16, s2);
    dot32_u8s8_accum1_with_w16_avx2(x3, w16_lo, w16_hi, ones16, s3);
}

inline void conv3x3_u8hwc32_64x64_stage1_pixel_exact_w16_avx2(
    const uint8_t* x,
    int oh,
    int ow,
    const int16_t* w_i16,
    const AffineQuantParam* rq,
    uint8_t* ypix) {
    constexpr int in_c = 32;
    constexpr int in_h = 64;
    constexpr int in_w = 64;
    constexpr int out_c = 32;
    const __m256i ones16 = _mm256_set1_epi16(1);

    for (int oc = 0; oc < out_c; ++oc) {
        __m256i sum = _mm256_setzero_si256();
        for (int ky = 0; ky < 3; ++ky) {
            const int ih = oh + ky - 1;
            if (ih < 0 || ih >= in_h) continue;
            for (int kx = 0; kx < 3; ++kx) {
                const int iw = ow + kx - 1;
                if (iw < 0 || iw >= in_w) continue;
                const int tap = ky * 3 + kx;
                const uint8_t* xpix = x + (static_cast<size_t>(ih) * in_w + iw) * in_c;
                const int16_t* wptr = w_i16 + (static_cast<size_t>(oc) * 9 + tap) * in_c;
                dot32_u8s16_accum_avx2(xpix, wptr, ones16, sum);
            }
        }
        ypix[oc] = requant_u8(hsum256_epi32(sum), rq[oc]);
    }
}


inline void stage1_dot32_xreuse_w16_one_avx2(
    const __m256i x16_lo,
    const __m256i x16_hi,
    const int16_t* w16,
    const __m256i ones16,
    __m256i& sum32) {
    const __m256i w16_lo = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(w16));
    const __m256i w16_hi = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(w16 + 16));
    const __m256i p16_lo = _mm256_mullo_epi16(x16_lo, w16_lo);
    const __m256i p16_hi = _mm256_mullo_epi16(x16_hi, w16_hi);
    sum32 = _mm256_add_epi32(sum32, _mm256_madd_epi16(p16_lo, ones16));
    sum32 = _mm256_add_epi32(sum32, _mm256_madd_epi16(p16_hi, ones16));
}

inline void stage1_dot32_xreuse_w16_oc8_avx2(
    const uint8_t* xpix,
    const int16_t* w0,
    const int16_t* w1,
    const int16_t* w2,
    const int16_t* w3,
    const int16_t* w4,
    const int16_t* w5,
    const int16_t* w6,
    const int16_t* w7,
    const __m256i ones16,
    __m256i& sum0,
    __m256i& sum1,
    __m256i& sum2,
    __m256i& sum3,
    __m256i& sum4,
    __m256i& sum5,
    __m256i& sum6,
    __m256i& sum7) {
    const __m128i xu8_lo = _mm_loadu_si128(reinterpret_cast<const __m128i*>(xpix));
    const __m128i xu8_hi = _mm_loadu_si128(reinterpret_cast<const __m128i*>(xpix + 16));
    const __m256i x16_lo = _mm256_cvtepu8_epi16(xu8_lo);
    const __m256i x16_hi = _mm256_cvtepu8_epi16(xu8_hi);
    stage1_dot32_xreuse_w16_one_avx2(x16_lo, x16_hi, w0, ones16, sum0);
    stage1_dot32_xreuse_w16_one_avx2(x16_lo, x16_hi, w1, ones16, sum1);
    stage1_dot32_xreuse_w16_one_avx2(x16_lo, x16_hi, w2, ones16, sum2);
    stage1_dot32_xreuse_w16_one_avx2(x16_lo, x16_hi, w3, ones16, sum3);
    stage1_dot32_xreuse_w16_one_avx2(x16_lo, x16_hi, w4, ones16, sum4);
    stage1_dot32_xreuse_w16_one_avx2(x16_lo, x16_hi, w5, ones16, sum5);
    stage1_dot32_xreuse_w16_one_avx2(x16_lo, x16_hi, w6, ones16, sum6);
    stage1_dot32_xreuse_w16_one_avx2(x16_lo, x16_hi, w7, ones16, sum7);
}

void conv3x3_u8hwc32_64x64_to_u8hwc32_s1p1_splitborder_oc8_xreuse_w16_avx2(
    const uint8_t* x,
    const int16_t* w_i16,
    const AffineQuantParam* rq,
    std::vector<uint8_t>& y) {

    constexpr int C = 32;
    constexpr int H = 64;
    constexpr int W = 64;
    y.resize(static_cast<size_t>(H) * W * C);
    const __m256i ones16 = _mm256_set1_epi16(1);

    // Border path is deliberately shared with the exact W16 pixel helper.
    for (int ow = 0; ow < W; ++ow) {
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_w16_avx2(x, 0, ow, w_i16, rq, y.data() + idx_hwc(0, ow, 0, W, C));
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_w16_avx2(x, H - 1, ow, w_i16, rq, y.data() + idx_hwc(H - 1, ow, 0, W, C));
    }
    for (int oh = 1; oh < H - 1; ++oh) {
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_w16_avx2(x, oh, 0, w_i16, rq, y.data() + idx_hwc(oh, 0, 0, W, C));
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_w16_avx2(x, oh, W - 1, w_i16, rq, y.data() + idx_hwc(oh, W - 1, 0, W, C));
    }

    // Interior hot path: one xpix load/u8->u16 expansion is reused across OC8.
    for (int oh = 1; oh < H - 1; ++oh) {
        const size_t row_base = static_cast<size_t>(oh) * W;
        for (int ow = 1; ow < W - 1; ++ow) {
            uint8_t* ypix = y.data() + (row_base + ow) * C;
            for (int oc0 = 0; oc0 < C; oc0 += 8) {
                __m256i sum0 = _mm256_setzero_si256();
                __m256i sum1 = _mm256_setzero_si256();
                __m256i sum2 = _mm256_setzero_si256();
                __m256i sum3 = _mm256_setzero_si256();
                __m256i sum4 = _mm256_setzero_si256();
                __m256i sum5 = _mm256_setzero_si256();
                __m256i sum6 = _mm256_setzero_si256();
                __m256i sum7 = _mm256_setzero_si256();

                for (int ky = 0; ky < 3; ++ky) {
                    const int ih = oh + ky - 1;
                    const size_t xrow = static_cast<size_t>(ih) * W;
                    for (int kx = 0; kx < 3; ++kx) {
                        const int iw = ow + kx - 1;
                        const int tap = ky * 3 + kx;
                        const uint8_t* xpix = x + (xrow + iw) * C;
                        stage1_dot32_xreuse_w16_oc8_avx2(
                            xpix,
                            w_i16 + (static_cast<size_t>(oc0 + 0) * 9 + tap) * C,
                            w_i16 + (static_cast<size_t>(oc0 + 1) * 9 + tap) * C,
                            w_i16 + (static_cast<size_t>(oc0 + 2) * 9 + tap) * C,
                            w_i16 + (static_cast<size_t>(oc0 + 3) * 9 + tap) * C,
                            w_i16 + (static_cast<size_t>(oc0 + 4) * 9 + tap) * C,
                            w_i16 + (static_cast<size_t>(oc0 + 5) * 9 + tap) * C,
                            w_i16 + (static_cast<size_t>(oc0 + 6) * 9 + tap) * C,
                            w_i16 + (static_cast<size_t>(oc0 + 7) * 9 + tap) * C,
                            ones16,
                            sum0, sum1, sum2, sum3, sum4, sum5, sum6, sum7);
                    }
                }

                ypix[oc0 + 0] = requant_u8(hsum256_epi32(sum0), rq[oc0 + 0]);
                ypix[oc0 + 1] = requant_u8(hsum256_epi32(sum1), rq[oc0 + 1]);
                ypix[oc0 + 2] = requant_u8(hsum256_epi32(sum2), rq[oc0 + 2]);
                ypix[oc0 + 3] = requant_u8(hsum256_epi32(sum3), rq[oc0 + 3]);
                ypix[oc0 + 4] = requant_u8(hsum256_epi32(sum4), rq[oc0 + 4]);
                ypix[oc0 + 5] = requant_u8(hsum256_epi32(sum5), rq[oc0 + 5]);
                ypix[oc0 + 6] = requant_u8(hsum256_epi32(sum6), rq[oc0 + 6]);
                ypix[oc0 + 7] = requant_u8(hsum256_epi32(sum7), rq[oc0 + 7]);
            }
        }
    }
}

void conv3x3_u8hwc32_64x64_to_u8hwc32_s1p1_splitborder_oc8_w16_avx2(
    const uint8_t* x,
    const int16_t* w_i16,
    const AffineQuantParam* rq,
    std::vector<uint8_t>& y) {

    constexpr int C = 32;
    constexpr int H = 64;
    constexpr int W = 64;
    y.resize(static_cast<size_t>(H) * W * C);
    const __m256i ones16 = _mm256_set1_epi16(1);

    // Exact border path: top/bottom rows and left/right columns.
    for (int ow = 0; ow < W; ++ow) {
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_w16_avx2(x, 0, ow, w_i16, rq, y.data() + idx_hwc(0, ow, 0, W, C));
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_w16_avx2(x, H - 1, ow, w_i16, rq, y.data() + idx_hwc(H - 1, ow, 0, W, C));
    }
    for (int oh = 1; oh < H - 1; ++oh) {
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_w16_avx2(x, oh, 0, w_i16, rq, y.data() + idx_hwc(oh, 0, 0, W, C));
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_w16_avx2(x, oh, W - 1, w_i16, rq, y.data() + idx_hwc(oh, W - 1, 0, W, C));
    }

    // Interior hot path: fixed 3x3, fixed IC=32, fixed OC8.
    for (int oh = 1; oh < H - 1; ++oh) {
        const size_t row_base = static_cast<size_t>(oh) * W;
        for (int ow = 1; ow < W - 1; ++ow) {
            uint8_t* ypix = y.data() + (row_base + ow) * C;
            for (int oc0 = 0; oc0 < C; oc0 += 8) {
                __m256i sum0 = _mm256_setzero_si256();
                __m256i sum1 = _mm256_setzero_si256();
                __m256i sum2 = _mm256_setzero_si256();
                __m256i sum3 = _mm256_setzero_si256();
                __m256i sum4 = _mm256_setzero_si256();
                __m256i sum5 = _mm256_setzero_si256();
                __m256i sum6 = _mm256_setzero_si256();
                __m256i sum7 = _mm256_setzero_si256();

                for (int ky = 0; ky < 3; ++ky) {
                    const int ih = oh + ky - 1;
                    const size_t xrow = static_cast<size_t>(ih) * W;
                    for (int kx = 0; kx < 3; ++kx) {
                        const int iw = ow + kx - 1;
                        const int tap = ky * 3 + kx;
                        const uint8_t* xpix = x + (xrow + iw) * C;
                        dot32_u8s16_accum_avx2(xpix, w_i16 + (static_cast<size_t>(oc0 + 0) * 9 + tap) * C, ones16, sum0);
                        dot32_u8s16_accum_avx2(xpix, w_i16 + (static_cast<size_t>(oc0 + 1) * 9 + tap) * C, ones16, sum1);
                        dot32_u8s16_accum_avx2(xpix, w_i16 + (static_cast<size_t>(oc0 + 2) * 9 + tap) * C, ones16, sum2);
                        dot32_u8s16_accum_avx2(xpix, w_i16 + (static_cast<size_t>(oc0 + 3) * 9 + tap) * C, ones16, sum3);
                        dot32_u8s16_accum_avx2(xpix, w_i16 + (static_cast<size_t>(oc0 + 4) * 9 + tap) * C, ones16, sum4);
                        dot32_u8s16_accum_avx2(xpix, w_i16 + (static_cast<size_t>(oc0 + 5) * 9 + tap) * C, ones16, sum5);
                        dot32_u8s16_accum_avx2(xpix, w_i16 + (static_cast<size_t>(oc0 + 6) * 9 + tap) * C, ones16, sum6);
                        dot32_u8s16_accum_avx2(xpix, w_i16 + (static_cast<size_t>(oc0 + 7) * 9 + tap) * C, ones16, sum7);
                    }
                }

                ypix[oc0 + 0] = requant_u8(hsum256_epi32(sum0), rq[oc0 + 0]);
                ypix[oc0 + 1] = requant_u8(hsum256_epi32(sum1), rq[oc0 + 1]);
                ypix[oc0 + 2] = requant_u8(hsum256_epi32(sum2), rq[oc0 + 2]);
                ypix[oc0 + 3] = requant_u8(hsum256_epi32(sum3), rq[oc0 + 3]);
                ypix[oc0 + 4] = requant_u8(hsum256_epi32(sum4), rq[oc0 + 4]);
                ypix[oc0 + 5] = requant_u8(hsum256_epi32(sum5), rq[oc0 + 5]);
                ypix[oc0 + 6] = requant_u8(hsum256_epi32(sum6), rq[oc0 + 6]);
                ypix[oc0 + 7] = requant_u8(hsum256_epi32(sum7), rq[oc0 + 7]);
            }
        }
    }
}

void conv3x3_u8hwc32_64x64_to_u8hwc32_s1p1_tile4oc2_w16_avx2(
    const uint8_t* x,
    const int16_t* w_i16,
    const AffineQuantParam* rq,
    std::vector<uint8_t>& y) {

    constexpr int C = 32;
    constexpr int H = 64;
    constexpr int W = 64;
    y.resize(static_cast<size_t>(H) * W * C);
    const __m256i ones16 = _mm256_set1_epi16(1);

    // Exact border path: only the outer ring needs padding checks.
    for (int ow = 0; ow < W; ++ow) {
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_w16_avx2(x, 0, ow, w_i16, rq, y.data() + idx_hwc(0, ow, 0, W, C));
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_w16_avx2(x, H - 1, ow, w_i16, rq, y.data() + idx_hwc(H - 1, ow, 0, W, C));
    }
    for (int oh = 1; oh < H - 1; ++oh) {
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_w16_avx2(x, oh, 0, w_i16, rq, y.data() + idx_hwc(oh, 0, 0, W, C));
        conv3x3_u8hwc32_64x64_stage1_pixel_exact_w16_avx2(x, oh, W - 1, w_i16, rq, y.data() + idx_hwc(oh, W - 1, 0, W, C));
    }

    // Interior fast path. Process 4 adjacent output pixels and 2 output channels.
    for (int oh = 1; oh < H - 1; ++oh) {
        int ow = 1;
        for (; ow + 3 < W - 1; ow += 4) {
            uint8_t* y0 = y.data() + idx_hwc(oh, ow + 0, 0, W, C);
            uint8_t* y1 = y.data() + idx_hwc(oh, ow + 1, 0, W, C);
            uint8_t* y2 = y.data() + idx_hwc(oh, ow + 2, 0, W, C);
            uint8_t* y3 = y.data() + idx_hwc(oh, ow + 3, 0, W, C);

            for (int oc0 = 0; oc0 < C; oc0 += 2) {
                __m256i s00 = _mm256_setzero_si256();
                __m256i s01 = _mm256_setzero_si256();
                __m256i s02 = _mm256_setzero_si256();
                __m256i s03 = _mm256_setzero_si256();
                __m256i s10 = _mm256_setzero_si256();
                __m256i s11 = _mm256_setzero_si256();
                __m256i s12 = _mm256_setzero_si256();
                __m256i s13 = _mm256_setzero_si256();

                for (int ky = 0; ky < 3; ++ky) {
                    const int ih = oh + ky - 1;
                    for (int kx = 0; kx < 3; ++kx) {
                        const int iw = ow + kx - 1;
                        const int tap = ky * 3 + kx;
                        const uint8_t* x0 = x + (static_cast<size_t>(ih) * W + (iw + 0)) * C;
                        const uint8_t* x1 = x + (static_cast<size_t>(ih) * W + (iw + 1)) * C;
                        const uint8_t* x2 = x + (static_cast<size_t>(ih) * W + (iw + 2)) * C;
                        const uint8_t* x3 = x + (static_cast<size_t>(ih) * W + (iw + 3)) * C;
                        const int16_t* w0 = w_i16 + (static_cast<size_t>(oc0 + 0) * 9 + tap) * C;
                        const int16_t* w1 = w_i16 + (static_cast<size_t>(oc0 + 1) * 9 + tap) * C;
                        dot32_u8s16_accum4_reuse_w16_avx2(x0, x1, x2, x3, w0, ones16, s00, s01, s02, s03);
                        dot32_u8s16_accum4_reuse_w16_avx2(x0, x1, x2, x3, w1, ones16, s10, s11, s12, s13);
                    }
                }

                y0[oc0 + 0] = requant_u8(hsum256_epi32(s00), rq[oc0 + 0]);
                y1[oc0 + 0] = requant_u8(hsum256_epi32(s01), rq[oc0 + 0]);
                y2[oc0 + 0] = requant_u8(hsum256_epi32(s02), rq[oc0 + 0]);
                y3[oc0 + 0] = requant_u8(hsum256_epi32(s03), rq[oc0 + 0]);
                y0[oc0 + 1] = requant_u8(hsum256_epi32(s10), rq[oc0 + 1]);
                y1[oc0 + 1] = requant_u8(hsum256_epi32(s11), rq[oc0 + 1]);
                y2[oc0 + 1] = requant_u8(hsum256_epi32(s12), rq[oc0 + 1]);
                y3[oc0 + 1] = requant_u8(hsum256_epi32(s13), rq[oc0 + 1]);
            }
        }

        // Two-pixel tail: ow=61,62 for the 62-wide interior region.
        for (; ow < W - 1; ++ow) {
            conv3x3_u8hwc32_64x64_stage1_pixel_exact_w16_avx2(x, oh, ow, w_i16, rq, y.data() + idx_hwc(oh, ow, 0, W, C));
        }
    }
}


// V2.3 xreuse stage2.0 conv->bits optional kernel, kept for comparison in V2.4.
// Shape: H=W=32, IC=32, OC=64, 3x3 stride=1 pad=1, HWC uint8 input.
// Compared with the old W16 kernel, this reuses one u8->u16 activation expansion
// across 8 output channels for the same 3x3 tap.  It is still a direct single-thread
// INT8 MAC -> accumulator threshold -> bitpack implementation, so it remains FPGA-friendly.
inline void conv3x3_u8hwc32_32x32_stage2_bits_pixel_exact_xreuse_w16_avx2(
    const uint8_t* x,
    int oh,
    int ow,
    const int16_t* w_i16,
    const int32_t* acc_threshold,
    uint64_t* out_word) {

    constexpr int C = 32;
    constexpr int H = 32;
    constexpr int W = 32;
    constexpr int OC = 64;
    const __m256i ones16 = _mm256_set1_epi16(1);

    uint64_t word0 = 0;
    for (int oc0 = 0; oc0 < OC; oc0 += 8) {
        __m256i sum0 = _mm256_setzero_si256();
        __m256i sum1 = _mm256_setzero_si256();
        __m256i sum2 = _mm256_setzero_si256();
        __m256i sum3 = _mm256_setzero_si256();
        __m256i sum4 = _mm256_setzero_si256();
        __m256i sum5 = _mm256_setzero_si256();
        __m256i sum6 = _mm256_setzero_si256();
        __m256i sum7 = _mm256_setzero_si256();

        for (int ky = 0; ky < 3; ++ky) {
            const int ih = oh + ky - 1;
            if (ih < 0 || ih >= H) continue;
            for (int kx = 0; kx < 3; ++kx) {
                const int iw = ow + kx - 1;
                if (iw < 0 || iw >= W) continue;
                const int tap = ky * 3 + kx;
                const uint8_t* xpix = x + (static_cast<size_t>(ih) * W + iw) * C;
                stage1_dot32_xreuse_w16_oc8_avx2(
                    xpix,
                    w_i16 + (static_cast<size_t>(oc0 + 0) * 9 + tap) * C,
                    w_i16 + (static_cast<size_t>(oc0 + 1) * 9 + tap) * C,
                    w_i16 + (static_cast<size_t>(oc0 + 2) * 9 + tap) * C,
                    w_i16 + (static_cast<size_t>(oc0 + 3) * 9 + tap) * C,
                    w_i16 + (static_cast<size_t>(oc0 + 4) * 9 + tap) * C,
                    w_i16 + (static_cast<size_t>(oc0 + 5) * 9 + tap) * C,
                    w_i16 + (static_cast<size_t>(oc0 + 6) * 9 + tap) * C,
                    w_i16 + (static_cast<size_t>(oc0 + 7) * 9 + tap) * C,
                    ones16,
                    sum0, sum1, sum2, sum3, sum4, sum5, sum6, sum7);
            }
        }

        const uint64_t m = make_mask8_from_sum256_avx2(
                    sum0, sum1, sum2, sum3, sum4, sum5, sum6, sum7,
                    acc_threshold + oc0);
        word0 |= (m << oc0);
    }
    *out_word = word0;
}

void conv3x3_u8hwc32_32x32_to_bits64_32x32_s1p1_xreuse_w16_avx2(
    const uint8_t* x,
    const int16_t* w_i16,
    const int32_t* acc_threshold,
    std::vector<uint64_t>& bits) {

    constexpr int C = 32;
    constexpr int H = 32;
    constexpr int W = 32;
    constexpr int OC = 64;
    bits.resize(static_cast<size_t>(H) * W);
    uint64_t* out = bits.data();
    const __m256i ones16 = _mm256_set1_epi16(1);

    // Exact border path. Only the 1-pixel outer ring needs padding checks.
    for (int ow = 0; ow < W; ++ow) {
        conv3x3_u8hwc32_32x32_stage2_bits_pixel_exact_xreuse_w16_avx2(x, 0, ow, w_i16, acc_threshold, out + ow);
        conv3x3_u8hwc32_32x32_stage2_bits_pixel_exact_xreuse_w16_avx2(x, H - 1, ow, w_i16, acc_threshold, out + static_cast<size_t>(H - 1) * W + ow);
    }
    for (int oh = 1; oh < H - 1; ++oh) {
        conv3x3_u8hwc32_32x32_stage2_bits_pixel_exact_xreuse_w16_avx2(x, oh, 0, w_i16, acc_threshold, out + static_cast<size_t>(oh) * W);
        conv3x3_u8hwc32_32x32_stage2_bits_pixel_exact_xreuse_w16_avx2(x, oh, W - 1, w_i16, acc_threshold, out + static_cast<size_t>(oh) * W + (W - 1));
    }

    // Interior hot path: fixed 3x3. One input expansion is shared across OC8.
    for (int oh = 1; oh < H - 1; ++oh) {
        const size_t row_base = static_cast<size_t>(oh) * W;
        for (int ow = 1; ow < W - 1; ++ow) {
            uint64_t word0 = 0;
            for (int oc0 = 0; oc0 < OC; oc0 += 8) {
                __m256i sum0 = _mm256_setzero_si256();
                __m256i sum1 = _mm256_setzero_si256();
                __m256i sum2 = _mm256_setzero_si256();
                __m256i sum3 = _mm256_setzero_si256();
                __m256i sum4 = _mm256_setzero_si256();
                __m256i sum5 = _mm256_setzero_si256();
                __m256i sum6 = _mm256_setzero_si256();
                __m256i sum7 = _mm256_setzero_si256();

                for (int ky = 0; ky < 3; ++ky) {
                    const int ih = oh + ky - 1;
                    const size_t xrow = static_cast<size_t>(ih) * W;
                    for (int kx = 0; kx < 3; ++kx) {
                        const int iw = ow + kx - 1;
                        const int tap = ky * 3 + kx;
                        const uint8_t* xpix = x + (xrow + iw) * C;
                        stage1_dot32_xreuse_w16_oc8_avx2(
                            xpix,
                            w_i16 + (static_cast<size_t>(oc0 + 0) * 9 + tap) * C,
                            w_i16 + (static_cast<size_t>(oc0 + 1) * 9 + tap) * C,
                            w_i16 + (static_cast<size_t>(oc0 + 2) * 9 + tap) * C,
                            w_i16 + (static_cast<size_t>(oc0 + 3) * 9 + tap) * C,
                            w_i16 + (static_cast<size_t>(oc0 + 4) * 9 + tap) * C,
                            w_i16 + (static_cast<size_t>(oc0 + 5) * 9 + tap) * C,
                            w_i16 + (static_cast<size_t>(oc0 + 6) * 9 + tap) * C,
                            w_i16 + (static_cast<size_t>(oc0 + 7) * 9 + tap) * C,
                            ones16,
                            sum0, sum1, sum2, sum3, sum4, sum5, sum6, sum7);
                    }
                }

                const uint64_t m = make_mask8_from_sum256_avx2(
                    sum0, sum1, sum2, sum3, sum4, sum5, sum6, sum7,
                    acc_threshold + oc0);
                word0 |= (m << oc0);
            }
            out[row_base + ow] = word0;
        }
    }
}


// V2.8 fixed-shape stage1 speed kernels.
// These are CPU implementation optimizations only:
//   1) split the small padding border from the hot non-padding interior, so the
//      common pixels run without per-output ky/kx boundary checks;
//   2) reuse one u8->u16 activation expansion across OC8 for each 3x3 tap.
// Model format and FPGA-deployable arithmetic are unchanged.
inline void conv3x3_u8hwc32_stage1_pixel_exact_w16_avx2(
    const uint8_t* x,
    int in_h,
    int in_w,
    int stride,
    int oh,
    int ow,
    const int16_t* w_i16,
    const AffineQuantParam* rq,
    uint8_t* ypix) {

    constexpr int C = 32;
    const __m256i ones16 = _mm256_set1_epi16(1);
    const int ih_base = oh * stride - 1;
    const int iw_base = ow * stride - 1;

    for (int oc = 0; oc < C; ++oc) {
        __m256i sum = _mm256_setzero_si256();
        for (int ky = 0; ky < 3; ++ky) {
            const int ih = ih_base + ky;
            if (ih < 0 || ih >= in_h) continue;
            for (int kx = 0; kx < 3; ++kx) {
                const int iw = iw_base + kx;
                if (iw < 0 || iw >= in_w) continue;
                const int tap = ky * 3 + kx;
                const uint8_t* xpix = x + (static_cast<size_t>(ih) * in_w + iw) * C;
                const int16_t* wptr = w_i16 + (static_cast<size_t>(oc) * 9 + tap) * C;
                dot32_u8s16_accum_avx2(xpix, wptr, ones16, sum);
            }
        }
        ypix[oc] = requant_u8(hsum256_epi32(sum), rq[oc]);
    }
}

inline void stage1_store_oc8_u8(
    uint8_t* ypix,
    int oc0,
    const AffineQuantParam* rq,
    __m256i sum0, __m256i sum1, __m256i sum2, __m256i sum3,
    __m256i sum4, __m256i sum5, __m256i sum6, __m256i sum7) {
    ypix[oc0 + 0] = requant_u8(hsum256_epi32(sum0), rq[oc0 + 0]);
    ypix[oc0 + 1] = requant_u8(hsum256_epi32(sum1), rq[oc0 + 1]);
    ypix[oc0 + 2] = requant_u8(hsum256_epi32(sum2), rq[oc0 + 2]);
    ypix[oc0 + 3] = requant_u8(hsum256_epi32(sum3), rq[oc0 + 3]);
    ypix[oc0 + 4] = requant_u8(hsum256_epi32(sum4), rq[oc0 + 4]);
    ypix[oc0 + 5] = requant_u8(hsum256_epi32(sum5), rq[oc0 + 5]);
    ypix[oc0 + 6] = requant_u8(hsum256_epi32(sum6), rq[oc0 + 6]);
    ypix[oc0 + 7] = requant_u8(hsum256_epi32(sum7), rq[oc0 + 7]);
}

inline void stage1_interior_pixel_oc8_xreuse_w16_avx2(
    const uint8_t* x,
    int in_w,
    int ih_base,
    int iw_base,
    const int16_t* w_i16,
    const AffineQuantParam* rq,
    uint8_t* ypix) {

    constexpr int C = 32;
    const __m256i ones16 = _mm256_set1_epi16(1);

    for (int oc0 = 0; oc0 < C; oc0 += 8) {
        __m256i sum0 = _mm256_setzero_si256();
        __m256i sum1 = _mm256_setzero_si256();
        __m256i sum2 = _mm256_setzero_si256();
        __m256i sum3 = _mm256_setzero_si256();
        __m256i sum4 = _mm256_setzero_si256();
        __m256i sum5 = _mm256_setzero_si256();
        __m256i sum6 = _mm256_setzero_si256();
        __m256i sum7 = _mm256_setzero_si256();

        for (int ky = 0; ky < 3; ++ky) {
            const int ih = ih_base + ky;
            const size_t xrow = static_cast<size_t>(ih) * in_w;
            for (int kx = 0; kx < 3; ++kx) {
                const int iw = iw_base + kx;
                const int tap = ky * 3 + kx;
                const uint8_t* xpix = x + (xrow + iw) * C;
                stage1_dot32_xreuse_w16_oc8_avx2(
                    xpix,
                    w_i16 + (static_cast<size_t>(oc0 + 0) * 9 + tap) * C,
                    w_i16 + (static_cast<size_t>(oc0 + 1) * 9 + tap) * C,
                    w_i16 + (static_cast<size_t>(oc0 + 2) * 9 + tap) * C,
                    w_i16 + (static_cast<size_t>(oc0 + 3) * 9 + tap) * C,
                    w_i16 + (static_cast<size_t>(oc0 + 4) * 9 + tap) * C,
                    w_i16 + (static_cast<size_t>(oc0 + 5) * 9 + tap) * C,
                    w_i16 + (static_cast<size_t>(oc0 + 6) * 9 + tap) * C,
                    w_i16 + (static_cast<size_t>(oc0 + 7) * 9 + tap) * C,
                    ones16,
                    sum0, sum1, sum2, sum3, sum4, sum5, sum6, sum7);
            }
        }

        stage1_store_oc8_u8(ypix, oc0, rq, sum0, sum1, sum2, sum3, sum4, sum5, sum6, sum7);
    }
}


inline void stage1_interior_pixel_oc8_w16_avx2(
    const uint8_t* x,
    int in_w,
    int ih_base,
    int iw_base,
    const int16_t* w_i16,
    const AffineQuantParam* rq,
    uint8_t* ypix) {

    constexpr int C = 32;
    const __m256i ones16 = _mm256_set1_epi16(1);

    for (int oc0 = 0; oc0 < C; oc0 += 8) {
        __m256i sum0 = _mm256_setzero_si256();
        __m256i sum1 = _mm256_setzero_si256();
        __m256i sum2 = _mm256_setzero_si256();
        __m256i sum3 = _mm256_setzero_si256();
        __m256i sum4 = _mm256_setzero_si256();
        __m256i sum5 = _mm256_setzero_si256();
        __m256i sum6 = _mm256_setzero_si256();
        __m256i sum7 = _mm256_setzero_si256();

        for (int ky = 0; ky < 3; ++ky) {
            const int ih = ih_base + ky;
            const size_t xrow = static_cast<size_t>(ih) * in_w;
            for (int kx = 0; kx < 3; ++kx) {
                const int iw = iw_base + kx;
                const int tap = ky * 3 + kx;
                const uint8_t* xpix = x + (xrow + iw) * C;
                dot32_u8s16_accum_avx2(xpix, w_i16 + (static_cast<size_t>(oc0 + 0) * 9 + tap) * C, ones16, sum0);
                dot32_u8s16_accum_avx2(xpix, w_i16 + (static_cast<size_t>(oc0 + 1) * 9 + tap) * C, ones16, sum1);
                dot32_u8s16_accum_avx2(xpix, w_i16 + (static_cast<size_t>(oc0 + 2) * 9 + tap) * C, ones16, sum2);
                dot32_u8s16_accum_avx2(xpix, w_i16 + (static_cast<size_t>(oc0 + 3) * 9 + tap) * C, ones16, sum3);
                dot32_u8s16_accum_avx2(xpix, w_i16 + (static_cast<size_t>(oc0 + 4) * 9 + tap) * C, ones16, sum4);
                dot32_u8s16_accum_avx2(xpix, w_i16 + (static_cast<size_t>(oc0 + 5) * 9 + tap) * C, ones16, sum5);
                dot32_u8s16_accum_avx2(xpix, w_i16 + (static_cast<size_t>(oc0 + 6) * 9 + tap) * C, ones16, sum6);
                dot32_u8s16_accum_avx2(xpix, w_i16 + (static_cast<size_t>(oc0 + 7) * 9 + tap) * C, ones16, sum7);
            }
        }

        stage1_store_oc8_u8(ypix, oc0, rq, sum0, sum1, sum2, sum3, sum4, sum5, sum6, sum7);
    }
}

void conv3x3_u8hwc32_64x64_to_u8hwc32_s2p1_w16_split_avx2(
    const uint8_t* x,
    const int16_t* w_i16,
    const AffineQuantParam* rq,
    std::vector<uint8_t>& y) {

    constexpr int C = 32;
    constexpr int in_h = 64;
    constexpr int in_w = 64;
    constexpr int out_h = 32;
    constexpr int out_w = 32;
    y.resize(static_cast<size_t>(out_h) * out_w * C);
    uint8_t* out = y.data();

    for (int ow = 0; ow < out_w; ++ow) {
        conv3x3_u8hwc32_stage1_pixel_exact_w16_avx2(
            x, in_h, in_w, 2, 0, ow, w_i16, rq,
            out + static_cast<size_t>(ow) * C);
    }
    for (int oh = 1; oh < out_h; ++oh) {
        conv3x3_u8hwc32_stage1_pixel_exact_w16_avx2(
            x, in_h, in_w, 2, oh, 0, w_i16, rq,
            out + (static_cast<size_t>(oh) * out_w) * C);
    }

    for (int oh = 1; oh < out_h; ++oh) {
        const int ih_base = oh * 2 - 1;
        for (int ow = 1; ow < out_w; ++ow) {
            const int iw_base = ow * 2 - 1;
            uint8_t* ypix = out + (static_cast<size_t>(oh) * out_w + ow) * C;
            stage1_interior_pixel_oc8_w16_avx2(x, in_w, ih_base, iw_base, w_i16, rq, ypix);
        }
    }
}

void conv3x3_u8hwc32_32x32_to_u8hwc32_s1p1_w16_split_avx2(
    const uint8_t* x,
    const int16_t* w_i16,
    const AffineQuantParam* rq,
    std::vector<uint8_t>& y) {

    constexpr int C = 32;
    constexpr int in_h = 32;
    constexpr int in_w = 32;
    constexpr int out_h = 32;
    constexpr int out_w = 32;
    y.resize(static_cast<size_t>(out_h) * out_w * C);
    uint8_t* out = y.data();

    for (int ow = 0; ow < out_w; ++ow) {
        conv3x3_u8hwc32_stage1_pixel_exact_w16_avx2(
            x, in_h, in_w, 1, 0, ow, w_i16, rq,
            out + static_cast<size_t>(ow) * C);
        conv3x3_u8hwc32_stage1_pixel_exact_w16_avx2(
            x, in_h, in_w, 1, out_h - 1, ow, w_i16, rq,
            out + (static_cast<size_t>(out_h - 1) * out_w + ow) * C);
    }
    for (int oh = 1; oh < out_h - 1; ++oh) {
        conv3x3_u8hwc32_stage1_pixel_exact_w16_avx2(
            x, in_h, in_w, 1, oh, 0, w_i16, rq,
            out + (static_cast<size_t>(oh) * out_w) * C);
        conv3x3_u8hwc32_stage1_pixel_exact_w16_avx2(
            x, in_h, in_w, 1, oh, out_w - 1, w_i16, rq,
            out + (static_cast<size_t>(oh) * out_w + (out_w - 1)) * C);
    }

    for (int oh = 1; oh < out_h - 1; ++oh) {
        const int ih_base = oh - 1;
        for (int ow = 1; ow < out_w - 1; ++ow) {
            const int iw_base = ow - 1;
            uint8_t* ypix = out + (static_cast<size_t>(oh) * out_w + ow) * C;
            stage1_interior_pixel_oc8_w16_avx2(x, in_w, ih_base, iw_base, w_i16, rq, ypix);
        }
    }
}

void conv3x3_u8hwc32_64x64_to_u8hwc32_s2p1_w16_split_xreuse_avx2(
    const uint8_t* x,
    const int16_t* w_i16,
    const AffineQuantParam* rq,
    std::vector<uint8_t>& y) {

    constexpr int C = 32;
    constexpr int in_h = 64;
    constexpr int in_w = 64;
    constexpr int out_h = 32;
    constexpr int out_w = 32;
    y.resize(static_cast<size_t>(out_h) * out_w * C);
    uint8_t* out = y.data();

    // Exact border for stride2/pad1. With 64x64 input and 32x32 output, only
    // top row and left column need padding; bottom/right are fully valid.
    for (int ow = 0; ow < out_w; ++ow) {
        conv3x3_u8hwc32_stage1_pixel_exact_w16_avx2(
            x, in_h, in_w, 2, 0, ow, w_i16, rq,
            out + static_cast<size_t>(ow) * C);
    }
    for (int oh = 1; oh < out_h; ++oh) {
        conv3x3_u8hwc32_stage1_pixel_exact_w16_avx2(
            x, in_h, in_w, 2, oh, 0, w_i16, rq,
            out + (static_cast<size_t>(oh) * out_w) * C);
    }

    for (int oh = 1; oh < out_h; ++oh) {
        const int ih_base = oh * 2 - 1;
        for (int ow = 1; ow < out_w; ++ow) {
            const int iw_base = ow * 2 - 1;
            uint8_t* ypix = out + (static_cast<size_t>(oh) * out_w + ow) * C;
            stage1_interior_pixel_oc8_xreuse_w16_avx2(x, in_w, ih_base, iw_base, w_i16, rq, ypix);
        }
    }
}

void conv3x3_u8hwc32_32x32_to_u8hwc32_s1p1_w16_split_xreuse_avx2(
    const uint8_t* x,
    const int16_t* w_i16,
    const AffineQuantParam* rq,
    std::vector<uint8_t>& y) {

    constexpr int C = 32;
    constexpr int in_h = 32;
    constexpr int in_w = 32;
    constexpr int out_h = 32;
    constexpr int out_w = 32;
    y.resize(static_cast<size_t>(out_h) * out_w * C);
    uint8_t* out = y.data();

    // Exact border ring for stride1/pad1.
    for (int ow = 0; ow < out_w; ++ow) {
        conv3x3_u8hwc32_stage1_pixel_exact_w16_avx2(
            x, in_h, in_w, 1, 0, ow, w_i16, rq,
            out + static_cast<size_t>(ow) * C);
        conv3x3_u8hwc32_stage1_pixel_exact_w16_avx2(
            x, in_h, in_w, 1, out_h - 1, ow, w_i16, rq,
            out + (static_cast<size_t>(out_h - 1) * out_w + ow) * C);
    }
    for (int oh = 1; oh < out_h - 1; ++oh) {
        conv3x3_u8hwc32_stage1_pixel_exact_w16_avx2(
            x, in_h, in_w, 1, oh, 0, w_i16, rq,
            out + (static_cast<size_t>(oh) * out_w) * C);
        conv3x3_u8hwc32_stage1_pixel_exact_w16_avx2(
            x, in_h, in_w, 1, oh, out_w - 1, w_i16, rq,
            out + (static_cast<size_t>(oh) * out_w + (out_w - 1)) * C);
    }

    for (int oh = 1; oh < out_h - 1; ++oh) {
        const int ih_base = oh - 1;
        for (int ow = 1; ow < out_w - 1; ++ow) {
            const int iw_base = ow - 1;
            uint8_t* ypix = out + (static_cast<size_t>(oh) * out_w + ow) * C;
            stage1_interior_pixel_oc8_xreuse_w16_avx2(x, in_w, ih_base, iw_base, w_i16, rq, ypix);
        }
    }
}

void conv3x3_u8hwc_to_u8hwc_fast(
    const uint8_t* x, int in_c, int in_h, int in_w,
    const int8_t* w_ohwi, const int16_t* w_i16, const AffineQuantParam* rq,
    int out_c, int stride, int pad,
    std::vector<uint8_t>& y) {
#if TB_USE_AVX2
    // Path-A v2: fixed-shape W16 kernels for the current schedule.
    // stage1.0: 64x64 -> 32x32, stride2; stage1.1: 32x32 -> 32x32, stride1.
    if (w_i16 != nullptr && in_c == 32 && in_h == 64 && in_w == 64 && out_c == 32 && stride == 2 && pad == 1) {
        const Stage1FixedKernelMode m = stage1_fixed_kernel_mode();
        if (m == Stage1FixedKernelMode::SPLIT_XREUSE_W16) {
            conv3x3_u8hwc32_64x64_to_u8hwc32_s2p1_w16_split_xreuse_avx2(x, w_i16, rq, y);
        } else if (m == Stage1FixedKernelMode::SPLIT_W16) {
            conv3x3_u8hwc32_64x64_to_u8hwc32_s2p1_w16_split_avx2(x, w_i16, rq, y);
        } else {
            conv3x3_u8hwc32_64x64_to_u8hwc32_s2p1_w16_avx2(x, w_i16, rq, y);
        }
        return;
    }
    if (w_i16 != nullptr && in_c == 32 && in_h == 32 && in_w == 32 && out_c == 32 && stride == 1 && pad == 1) {
        const Stage1FixedKernelMode m = stage1_fixed_kernel_mode();
        if (m == Stage1FixedKernelMode::SPLIT_XREUSE_W16) {
            conv3x3_u8hwc32_32x32_to_u8hwc32_s1p1_w16_split_xreuse_avx2(x, w_i16, rq, y);
        } else if (m == Stage1FixedKernelMode::SPLIT_W16) {
            conv3x3_u8hwc32_32x32_to_u8hwc32_s1p1_w16_split_avx2(x, w_i16, rq, y);
        } else {
            conv3x3_u8hwc32_32x32_to_u8hwc32_s1p1_w16_avx2(x, w_i16, rq, y);
        }
        return;
    }
    if (in_c == 32 && in_h == 64 && in_w == 64 && out_c == 32 && stride == 1 && pad == 1) {
        const Stage1KernelMode s1_mode = stage1_kernel_mode();
        if (s1_mode == Stage1KernelMode::SPLITBORDER_OC8_XREUSE_W16 && w_i16 != nullptr) {
            conv3x3_u8hwc32_64x64_to_u8hwc32_s1p1_splitborder_oc8_xreuse_w16_avx2(x, w_i16, rq, y);
            return;
        }
        if (s1_mode == Stage1KernelMode::SPLITBORDER_OC8_W16 && w_i16 != nullptr) {
            conv3x3_u8hwc32_64x64_to_u8hwc32_s1p1_splitborder_oc8_w16_avx2(x, w_i16, rq, y);
            return;
        }
        if (s1_mode == Stage1KernelMode::TILE4OC2_W16 && w_i16 != nullptr) {
            conv3x3_u8hwc32_64x64_to_u8hwc32_s1p1_tile4oc2_w16_avx2(x, w_i16, rq, y);
            return;
        }
        if (s1_mode == Stage1KernelMode::SPLITBORDER_OC8) {
            conv3x3_u8hwc32_64x64_to_u8hwc32_s1p1_splitborder_oc8_avx2(x, w_ohwi, rq, y);
            return;
        }
        if (s1_mode == Stage1KernelMode::TILE4OC2_I8) {
            conv3x3_u8hwc32_64x64_to_u8hwc32_s1p1_tile4oc2_avx2(x, w_ohwi, rq, y);
            return;
        }
        // Otherwise fall through to the previous generic OC8 baseline.
    }
    if ((out_c % 8) == 0 && in_c >= 32) {
        conv3x3_u8hwc_to_u8hwc_oc8_avx2(x, in_c, in_h, in_w, w_ohwi, rq, out_c, stride, pad, y);
        return;
    }
#endif
    conv3x3_u8hwc_to_u8hwc(x, in_c, in_h, in_w, w_ohwi, rq, out_c, stride, pad, y);
}

// Fused path for layers immediately followed by W1A1 packing.
// v2_speed keeps the same logical condition as:
//     requant_u8(acc, rq[oc]) >= pre_u8_threshold[oc]
// but replaces it with an exact startup-precomputed accumulator threshold:
//     acc >= acc_threshold[oc]
// This removes hot-path fixed-point requantization while preserving the bit result.
// Output is packed HWC bits: [h][w][ceil(out_c/64)].
void conv3x3_u8hwc_to_bits_fast(
    const uint8_t* x, int in_c, int in_h, int in_w,
    const int8_t* w_ohwi, const int16_t* w_i16, const int32_t* acc_threshold,
    int out_c, int stride, int pad,
    std::vector<uint64_t>& bits) {

    const int out_h = (in_h + 2 * pad - 3) / stride + 1;
    const int out_w = (in_w + 2 * pad - 3) / stride + 1;
    const int out_cwords = (out_c + 63) / 64;

#if TB_USE_AVX2
    const ConvBitsKernelMode cb_mode = convbits_kernel_mode();
    // Path-A v2: current stage2.0 is 32x32 stride1. Use a fixed-shape W16 fused
    // conv -> accumulator threshold -> bitpack kernel instead of the generic OC8 fallback.
    if (cb_mode == ConvBitsKernelMode::W16_PREEXPAND && w_i16 != nullptr &&
        in_c == 32 && in_h == 32 && in_w == 32 && out_c == 64 && stride == 1 && pad == 1) {
        if (stage2_convbits_kernel_mode() == Stage2ConvBitsKernelMode::XREUSE_W16) {
            conv3x3_u8hwc32_32x32_to_bits64_32x32_s1p1_xreuse_w16_avx2(x, w_i16, acc_threshold, bits);
        } else {
            conv3x3_u8hwc32_32x32_to_bits64_32x32_s1p1_w16_avx2(x, w_i16, acc_threshold, bits);
        }
        return;
    }
    if (in_c == 32 && in_h == 64 && in_w == 64 && out_c == 64 && stride == 2 && pad == 1) {
        if (cb_mode == ConvBitsKernelMode::W16_PREEXPAND) {
            conv3x3_u8hwc32_64x64_to_bits64_32x32_s2p1_w16_avx2(x, w_i16, acc_threshold, bits);
        } else if (cb_mode == ConvBitsKernelMode::OC4_REDUCED_REG) {
            conv3x3_u8hwc32_64x64_to_bits64_32x32_s2p1_oc4_avx2(x, w_ohwi, acc_threshold, bits);
        } else {
            conv3x3_u8hwc32_64x64_to_bits64_32x32_s2p1_avx2(x, w_ohwi, acc_threshold, bits);
        }
        return;
    }
    if (in_c == 64 && in_h == 32 && in_w == 32 && out_c == 128 && stride == 2 && pad == 1) {
        if (cb_mode == ConvBitsKernelMode::W16_PREEXPAND) {
            if (stage3_convbits_kernel_mode() == Stage3ConvBitsKernelMode::SPLIT_INNER_W16) {
                conv3x3_u8hwc64_32x32_to_bits128_16x16_s2p1_w16_splitinner_avx2(x, w_i16, acc_threshold, bits);
            } else {
                conv3x3_u8hwc64_32x32_to_bits128_16x16_s2p1_w16_avx2(x, w_i16, acc_threshold, bits);
            }
        } else if (cb_mode == ConvBitsKernelMode::OC4_REDUCED_REG) {
            conv3x3_u8hwc64_32x32_to_bits128_16x16_s2p1_oc4_avx2(x, w_ohwi, acc_threshold, bits);
        } else {
            conv3x3_u8hwc64_32x32_to_bits128_16x16_s2p1_avx2(x, w_ohwi, acc_threshold, bits);
        }
        return;
    }
#endif

    bits.assign(static_cast<size_t>(out_h) * out_w * out_cwords, 0ULL);

#if TB_USE_AVX2
    if ((out_c % 8) == 0 && in_c >= 32) {
        const __m256i ones16 = _mm256_set1_epi16(1);

        for (int oh = 0; oh < out_h; ++oh) {
            for (int ow = 0; ow < out_w; ++ow) {
                uint64_t* outpix = bits.data() + (static_cast<size_t>(oh) * out_w + ow) * out_cwords;
                const bool interior = (stride == 1 && pad == 1 && oh > 0 && oh < out_h - 1 && ow > 0 && ow < out_w - 1);

                for (int oc0 = 0; oc0 < out_c; oc0 += 8) {
                    __m256i sum0 = _mm256_setzero_si256();
                    __m256i sum1 = _mm256_setzero_si256();
                    __m256i sum2 = _mm256_setzero_si256();
                    __m256i sum3 = _mm256_setzero_si256();
                    __m256i sum4 = _mm256_setzero_si256();
                    __m256i sum5 = _mm256_setzero_si256();
                    __m256i sum6 = _mm256_setzero_si256();
                    __m256i sum7 = _mm256_setzero_si256();
                    int32_t tail[8] = {0,0,0,0,0,0,0,0};

                    if (interior) {
                        for (int ky = 0; ky < 3; ++ky) {
                            const int ih = oh + ky - 1;
                            for (int kx = 0; kx < 3; ++kx) {
                                const int iw = ow + kx - 1;
                                const int tap = ky * 3 + kx;
                                const uint8_t* xpix = x + idx_hwc(ih, iw, 0, in_w, in_c);
                                int ic = 0;
                                for (; ic + 31 < in_c; ic += 32) {
                                    const uint8_t* xv = xpix + ic;
                                    dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 0) * 9 + tap) * in_c + ic, ones16, sum0);
                                    dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 1) * 9 + tap) * in_c + ic, ones16, sum1);
                                    dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 2) * 9 + tap) * in_c + ic, ones16, sum2);
                                    dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 3) * 9 + tap) * in_c + ic, ones16, sum3);
                                    dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 4) * 9 + tap) * in_c + ic, ones16, sum4);
                                    dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 5) * 9 + tap) * in_c + ic, ones16, sum5);
                                    dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 6) * 9 + tap) * in_c + ic, ones16, sum6);
                                    dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 7) * 9 + tap) * in_c + ic, ones16, sum7);
                                }
                                if (ic < in_c) {
                                    for (int ob = 0; ob < 8; ++ob) {
                                        dot_tail_u8s8_accum(xpix + ic,
                                            w_ohwi + (static_cast<size_t>(oc0 + ob) * 9 + tap) * in_c + ic,
                                            in_c - ic, tail[ob]);
                                    }
                                }
                            }
                        }
                    } else {
                        for (int ky = 0; ky < 3; ++ky) {
                            const int ih = oh * stride + ky - pad;
                            if (ih < 0 || ih >= in_h) continue;
                            for (int kx = 0; kx < 3; ++kx) {
                                const int iw = ow * stride + kx - pad;
                                if (iw < 0 || iw >= in_w) continue;
                                const int tap = ky * 3 + kx;
                                const uint8_t* xpix = x + idx_hwc(ih, iw, 0, in_w, in_c);
                                int ic = 0;
                                for (; ic + 31 < in_c; ic += 32) {
                                    const uint8_t* xv = xpix + ic;
                                    dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 0) * 9 + tap) * in_c + ic, ones16, sum0);
                                    dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 1) * 9 + tap) * in_c + ic, ones16, sum1);
                                    dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 2) * 9 + tap) * in_c + ic, ones16, sum2);
                                    dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 3) * 9 + tap) * in_c + ic, ones16, sum3);
                                    dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 4) * 9 + tap) * in_c + ic, ones16, sum4);
                                    dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 5) * 9 + tap) * in_c + ic, ones16, sum5);
                                    dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 6) * 9 + tap) * in_c + ic, ones16, sum6);
                                    dot32_u8s8_accum_avx2(xv, w_ohwi + (static_cast<size_t>(oc0 + 7) * 9 + tap) * in_c + ic, ones16, sum7);
                                }
                                if (ic < in_c) {
                                    for (int ob = 0; ob < 8; ++ob) {
                                        dot_tail_u8s8_accum(xpix + ic,
                                            w_ohwi + (static_cast<size_t>(oc0 + ob) * 9 + tap) * in_c + ic,
                                            in_c - ic, tail[ob]);
                                    }
                                }
                            }
                        }
                    }

                    const int32_t acc0 = hsum256_epi32(sum0) + tail[0];
                    const int32_t acc1 = hsum256_epi32(sum1) + tail[1];
                    const int32_t acc2 = hsum256_epi32(sum2) + tail[2];
                    const int32_t acc3 = hsum256_epi32(sum3) + tail[3];
                    const int32_t acc4 = hsum256_epi32(sum4) + tail[4];
                    const int32_t acc5 = hsum256_epi32(sum5) + tail[5];
                    const int32_t acc6 = hsum256_epi32(sum6) + tail[6];
                    const int32_t acc7 = hsum256_epi32(sum7) + tail[7];

                    if (acc0 >= acc_threshold[oc0 + 0]) outpix[(oc0 + 0) >> 6] |= (1ULL << ((oc0 + 0) & 63));
                    if (acc1 >= acc_threshold[oc0 + 1]) outpix[(oc0 + 1) >> 6] |= (1ULL << ((oc0 + 1) & 63));
                    if (acc2 >= acc_threshold[oc0 + 2]) outpix[(oc0 + 2) >> 6] |= (1ULL << ((oc0 + 2) & 63));
                    if (acc3 >= acc_threshold[oc0 + 3]) outpix[(oc0 + 3) >> 6] |= (1ULL << ((oc0 + 3) & 63));
                    if (acc4 >= acc_threshold[oc0 + 4]) outpix[(oc0 + 4) >> 6] |= (1ULL << ((oc0 + 4) & 63));
                    if (acc5 >= acc_threshold[oc0 + 5]) outpix[(oc0 + 5) >> 6] |= (1ULL << ((oc0 + 5) & 63));
                    if (acc6 >= acc_threshold[oc0 + 6]) outpix[(oc0 + 6) >> 6] |= (1ULL << ((oc0 + 6) & 63));
                    if (acc7 >= acc_threshold[oc0 + 7]) outpix[(oc0 + 7) >> 6] |= (1ULL << ((oc0 + 7) & 63));
                }
            }
        }
        return;
    }
#endif

    for (int oh = 0; oh < out_h; ++oh) {
        for (int ow = 0; ow < out_w; ++ow) {
            uint64_t* outpix = bits.data() + (static_cast<size_t>(oh) * out_w + ow) * out_cwords;
            const bool interior = (stride == 1 && pad == 1 && oh > 0 && oh < out_h - 1 && ow > 0 && ow < out_w - 1);
            for (int oc = 0; oc < out_c; ++oc) {
                int32_t acc = 0;
                const int8_t* woc = w_ohwi + static_cast<size_t>(oc) * 9 * in_c;

                if (interior) {
                    for (int ky = 0; ky < 3; ++ky) {
                        const int ih = oh + ky - 1;
                        for (int kx = 0; kx < 3; ++kx) {
                            const int iw = ow + kx - 1;
                            const uint8_t* xpix = x + idx_hwc(ih, iw, 0, in_w, in_c);
                            const int8_t* wker = woc + (ky * 3 + kx) * in_c;
                            acc += dot_u8s8_contig(xpix, wker, in_c);
                        }
                    }
                } else {
                    for (int ky = 0; ky < 3; ++ky) {
                        const int ih = oh * stride + ky - pad;
                        if (ih < 0 || ih >= in_h) continue;
                        for (int kx = 0; kx < 3; ++kx) {
                            const int iw = ow * stride + kx - pad;
                            if (iw < 0 || iw >= in_w) continue;
                            const uint8_t* xpix = x + idx_hwc(ih, iw, 0, in_w, in_c);
                            const int8_t* wker = woc + (ky * 3 + kx) * in_c;
                            acc += dot_u8s8_contig(xpix, wker, in_c);
                        }
                    }
                }

                if (acc >= acc_threshold[oc]) {
                    outpix[oc >> 6] |= (1ULL << (oc & 63));
                }
            }
        }
    }
}


void maxpool2x2_u8hwc(const uint8_t* x, int c, int in_h, int in_w, std::vector<uint8_t>& y) {
    const int out_h = in_h / 2;
    const int out_w = in_w / 2;
    y.resize(static_cast<size_t>(out_h) * out_w * c);
    for (int oh = 0; oh < out_h; ++oh) {
        for (int ow = 0; ow < out_w; ++ow) {
            uint8_t* ypix = y.data() + idx_hwc(oh, ow, 0, out_w, c);
            const uint8_t* p00 = x + idx_hwc(oh * 2 + 0, ow * 2 + 0, 0, in_w, c);
            const uint8_t* p01 = x + idx_hwc(oh * 2 + 0, ow * 2 + 1, 0, in_w, c);
            const uint8_t* p10 = x + idx_hwc(oh * 2 + 1, ow * 2 + 0, 0, in_w, c);
            const uint8_t* p11 = x + idx_hwc(oh * 2 + 1, ow * 2 + 1, 0, in_w, c);
            for (int ch = 0; ch < c; ++ch) {
                ypix[ch] = std::max(std::max(p00[ch], p01[ch]), std::max(p10[ch], p11[ch]));
            }
        }
    }
}

inline int cwords_for(int c) { return (c + 63) / 64; }

inline uint64_t last_mask_for(int c) {
    const int r = c & 63;
    return r == 0 ? ~0ULL : ((1ULL << r) - 1ULL);
}

void pack_u8hwc_to_bits(
    const uint8_t* x, int c, int h, int w,
    const int32_t* channel_threshold,
    std::vector<uint64_t>& bits) {

    const int cwords = cwords_for(c);
    bits.assign(static_cast<size_t>(h) * w * cwords, 0ULL);
    for (int yy = 0; yy < h; ++yy) {
        for (int xx = 0; xx < w; ++xx) {
            const uint8_t* xpix = x + idx_hwc(yy, xx, 0, w, c);
            for (int cw = 0; cw < cwords; ++cw) {
                uint64_t word = 0ULL;
                const int base = cw * 64;
                const int lim = std::min(64, c - base);
                for (int b = 0; b < lim; ++b) {
                    const int ch = base + b;
                    if (static_cast<int32_t>(xpix[ch]) >= channel_threshold[ch]) word |= (1ULL << b);
                }
                bits[(static_cast<size_t>(yy) * w + xx) * cwords + cw] = word;
            }
        }
    }
}

void bnn3x3_bits_to_bits(
    const std::vector<uint64_t>& in_bits,
    int in_c, int in_h, int in_w,
    const uint64_t* weight_bits,
    int out_c,
    const float* /*bn_mul*/,
    const float* /*bn_add*/,
    const int32_t* dot_threshold,
    const int32_t* direction,
    std::vector<uint64_t>& out_bits) {

    const int in_cwords = cwords_for(in_c);
    const int out_cwords = (out_c + 63) / 64;
    const uint64_t last_in_mask = last_mask_for(in_c);
    out_bits.assign(static_cast<size_t>(in_h) * in_w * out_cwords, 0ULL);

    for (int oh = 0; oh < in_h; ++oh) {
        for (int ow = 0; ow < in_w; ++ow) {
            uint64_t* outpix = out_bits.data() + (static_cast<size_t>(oh) * in_w + ow) * out_cwords;
            for (int oc = 0; oc < out_c; ++oc) {
                int32_t dot = 0;
                for (int ky = 0; ky < 3; ++ky) {
                    const int ih = oh + ky - 1;
                    if (ih < 0 || ih >= in_h) continue;
                    for (int kx = 0; kx < 3; ++kx) {
                        const int iw = ow + kx - 1;
                        if (iw < 0 || iw >= in_w) continue;
                        const uint64_t* xwords = in_bits.data() + (static_cast<size_t>(ih) * in_w + iw) * in_cwords;
                        const uint64_t* wwords = weight_bits + (((oc * 3 + ky) * 3 + kx) * in_cwords);
                        for (int cw = 0; cw < in_cwords; ++cw) {
                            const uint64_t mask = (cw == in_cwords - 1) ? last_in_mask : ~0ULL;
                            const uint64_t same = ~(xwords[cw] ^ wwords[cw]) & mask;
#if defined(_MSC_VER)
                            const int pc = static_cast<int>(__popcnt64(same));
                            const int vb = static_cast<int>(__popcnt64(mask));
#else
                            const int pc = static_cast<int>(__builtin_popcountll(same));
                            const int vb = static_cast<int>(__builtin_popcountll(mask));
#endif
                            dot += 2 * pc - vb;
                        }
                    }
                }
                const bool bit = (direction[oc] >= 0) ? (dot >= dot_threshold[oc]) : (dot <= dot_threshold[oc]);
                if (bit) outpix[oc >> 6] |= (1ULL << (oc & 63));
            }
        }
    }
}

// Output y is HWC uint8.
void bnn3x3_bits_to_u8hwc(
    const std::vector<uint64_t>& in_bits,
    int in_c, int in_h, int in_w,
    const uint64_t* weight_bits,
    int out_c,
    const AffineQuantParam* rq,
    std::vector<uint8_t>& y) {

    const int in_cwords = cwords_for(in_c);
    const uint64_t last_in_mask = last_mask_for(in_c);
    y.resize(static_cast<size_t>(in_h) * in_w * out_c);

    for (int oh = 0; oh < in_h; ++oh) {
        for (int ow = 0; ow < in_w; ++ow) {
            uint8_t* ypix = y.data() + idx_hwc(oh, ow, 0, in_w, out_c);
            for (int oc = 0; oc < out_c; ++oc) {
                int32_t dot = 0;
                for (int ky = 0; ky < 3; ++ky) {
                    const int ih = oh + ky - 1;
                    if (ih < 0 || ih >= in_h) continue;
                    for (int kx = 0; kx < 3; ++kx) {
                        const int iw = ow + kx - 1;
                        if (iw < 0 || iw >= in_w) continue;
                        const uint64_t* xwords = in_bits.data() + (static_cast<size_t>(ih) * in_w + iw) * in_cwords;
                        const uint64_t* wwords = weight_bits + (((oc * 3 + ky) * 3 + kx) * in_cwords);
                        for (int cw = 0; cw < in_cwords; ++cw) {
                            const uint64_t mask = (cw == in_cwords - 1) ? last_in_mask : ~0ULL;
                            const uint64_t same = ~(xwords[cw] ^ wwords[cw]) & mask;
#if defined(_MSC_VER)
                            const int pc = static_cast<int>(__popcnt64(same));
                            const int vb = static_cast<int>(__popcnt64(mask));
#else
                            const int pc = static_cast<int>(__builtin_popcountll(same));
                            const int vb = static_cast<int>(__builtin_popcountll(mask));
#endif
                            dot += 2 * pc - vb;
                        }
                    }
                }
                ypix[oc] = requant_u8(dot, rq[oc]);
            }
        }
    }
}


inline int tb_popcnt64(uint64_t x) {
#if defined(_MSC_VER)
    return static_cast<int>(__popcnt64(x));
#else
    return static_cast<int>(__builtin_popcountll(x));
#endif
}

// Specialized stage2.1 path: in_c=64, out_c=64, one uint64 word per pixel.
// This removes generic cword loops, repeated mask popcounts, and vector zero-fill.
void bnn3x3_64_to_64_bits_fast(
    const std::vector<uint64_t>& in_bits,
    int h, int w,
    const uint64_t* weight_bits,
    const int32_t* dot_threshold,
    const int32_t* direction,
    std::vector<uint64_t>& out_bits) {

    out_bits.resize(static_cast<size_t>(h) * w);
    const uint64_t* in = in_bits.data();
    uint64_t* out = out_bits.data();

    for (int oh = 0; oh < h; ++oh) {
        for (int ow = 0; ow < w; ++ow) {
            uint64_t outword = 0ULL;
            const bool interior = (oh > 0 && oh < h - 1 && ow > 0 && ow < w - 1);

            if (interior) {
                const size_t row0 = static_cast<size_t>(oh - 1) * w;
                const uint64_t* x0 = in + row0 + (ow - 1);
                for (int oc = 0; oc < 64; ++oc) {
                    const uint64_t* ww = weight_bits + static_cast<size_t>(oc) * 9;
                    int pc = 0;
                    pc += tb_popcnt64(~(x0[0]     ^ ww[0]));
                    pc += tb_popcnt64(~(x0[1]     ^ ww[1]));
                    pc += tb_popcnt64(~(x0[2]     ^ ww[2]));
                    pc += tb_popcnt64(~(x0[w]     ^ ww[3]));
                    pc += tb_popcnt64(~(x0[w + 1] ^ ww[4]));
                    pc += tb_popcnt64(~(x0[w + 2] ^ ww[5]));
                    pc += tb_popcnt64(~(x0[2 * w]     ^ ww[6]));
                    pc += tb_popcnt64(~(x0[2 * w + 1] ^ ww[7]));
                    pc += tb_popcnt64(~(x0[2 * w + 2] ^ ww[8]));
                    const int32_t dot = 2 * pc - 9 * 64;
                    const bool bit = (direction[oc] >= 0) ? (dot >= dot_threshold[oc]) : (dot <= dot_threshold[oc]);
                    if (bit) outword |= (1ULL << oc);
                }
            } else {
                for (int oc = 0; oc < 64; ++oc) {
                    const uint64_t* ww = weight_bits + static_cast<size_t>(oc) * 9;
                    int pc = 0;
                    int valid = 0;
                    for (int ky = 0; ky < 3; ++ky) {
                        const int ih = oh + ky - 1;
                        if (ih < 0 || ih >= h) continue;
                        for (int kx = 0; kx < 3; ++kx) {
                            const int iw = ow + kx - 1;
                            if (iw < 0 || iw >= w) continue;
                            const int tap = ky * 3 + kx;
                            pc += tb_popcnt64(~(in[static_cast<size_t>(ih) * w + iw] ^ ww[tap]));
                            ++valid;
                        }
                    }
                    const int32_t dot = 2 * pc - valid * 64;
                    const bool bit = (direction[oc] >= 0) ? (dot >= dot_threshold[oc]) : (dot <= dot_threshold[oc]);
                    if (bit) outword |= (1ULL << oc);
                }
            }
            out[static_cast<size_t>(oh) * w + ow] = outword;
        }
    }
}

// Specialized stage2.2 path: in_c=64, out_c=64, bits -> HWC uint8.
void bnn3x3_64_to_u8hwc64_fast(
    const std::vector<uint64_t>& in_bits,
    int h, int w,
    const uint64_t* weight_bits,
    const std::vector<uint8_t>& rq_lut,
    std::vector<uint8_t>& y) {

    y.resize(static_cast<size_t>(h) * w * 64);
    const uint64_t* in = in_bits.data();

    for (int oh = 0; oh < h; ++oh) {
        for (int ow = 0; ow < w; ++ow) {
            uint8_t* ypix = y.data() + idx_hwc(oh, ow, 0, w, 64);
            const bool interior = (oh > 0 && oh < h - 1 && ow > 0 && ow < w - 1);

            if (interior) {
                const size_t row0 = static_cast<size_t>(oh - 1) * w;
                const uint64_t* x0 = in + row0 + (ow - 1);
                for (int oc = 0; oc < 64; ++oc) {
                    const uint64_t* ww = weight_bits + static_cast<size_t>(oc) * 9;
                    int pc = 0;
                    pc += tb_popcnt64(~(x0[0]     ^ ww[0]));
                    pc += tb_popcnt64(~(x0[1]     ^ ww[1]));
                    pc += tb_popcnt64(~(x0[2]     ^ ww[2]));
                    pc += tb_popcnt64(~(x0[w]     ^ ww[3]));
                    pc += tb_popcnt64(~(x0[w + 1] ^ ww[4]));
                    pc += tb_popcnt64(~(x0[w + 2] ^ ww[5]));
                    pc += tb_popcnt64(~(x0[2 * w]     ^ ww[6]));
                    pc += tb_popcnt64(~(x0[2 * w + 1] ^ ww[7]));
                    pc += tb_popcnt64(~(x0[2 * w + 2] ^ ww[8]));
                    const int32_t dot = 2 * pc - 9 * 64;
                    ypix[oc] = bnn_lut_u8(rq_lut, oc, BNN64_MAX_DOT, dot);
                }
            } else {
                for (int oc = 0; oc < 64; ++oc) {
                    const uint64_t* ww = weight_bits + static_cast<size_t>(oc) * 9;
                    int pc = 0;
                    int valid = 0;
                    for (int ky = 0; ky < 3; ++ky) {
                        const int ih = oh + ky - 1;
                        if (ih < 0 || ih >= h) continue;
                        for (int kx = 0; kx < 3; ++kx) {
                            const int iw = ow + kx - 1;
                            if (iw < 0 || iw >= w) continue;
                            const int tap = ky * 3 + kx;
                            pc += tb_popcnt64(~(in[static_cast<size_t>(ih) * w + iw] ^ ww[tap]));
                            ++valid;
                        }
                    }
                    const int32_t dot = 2 * pc - valid * 64;
                    ypix[oc] = bnn_lut_u8(rq_lut, oc, BNN64_MAX_DOT, dot);
                }
            }
        }
    }
}

// Specialized stage3.1 path: in_c=128, out_c=128, two uint64 words per pixel.
void bnn3x3_128_to_u8hwc128_fast(
    const std::vector<uint64_t>& in_bits,
    int h, int w,
    const uint64_t* weight_bits,
    const std::vector<uint8_t>& rq_lut,
    std::vector<uint8_t>& y) {

    constexpr int cwords = 2;
    y.resize(static_cast<size_t>(h) * w * 128);
    const uint64_t* in = in_bits.data();

    for (int oh = 0; oh < h; ++oh) {
        for (int ow = 0; ow < w; ++ow) {
            uint8_t* ypix = y.data() + idx_hwc(oh, ow, 0, w, 128);
            const bool interior = (oh > 0 && oh < h - 1 && ow > 0 && ow < w - 1);

            if (interior) {
                const size_t base0 = (static_cast<size_t>(oh - 1) * w + (ow - 1)) * cwords;
                for (int oc = 0; oc < 128; ++oc) {
                    const uint64_t* ww = weight_bits + static_cast<size_t>(oc) * 9 * cwords;
                    int pc = 0;
                    for (int tap = 0; tap < 9; ++tap) {
                        const int dy = tap / 3;
                        const int dx = tap - dy * 3;
                        const uint64_t* xw = in + base0 + (static_cast<size_t>(dy) * w + dx) * cwords;
                        const uint64_t* wt = ww + tap * cwords;
                        pc += tb_popcnt64(~(xw[0] ^ wt[0]));
                        pc += tb_popcnt64(~(xw[1] ^ wt[1]));
                    }
                    const int32_t dot = 2 * pc - 9 * 128;
                    ypix[oc] = bnn_lut_u8(rq_lut, oc, BNN128_MAX_DOT, dot);
                }
            } else {
                for (int oc = 0; oc < 128; ++oc) {
                    const uint64_t* ww = weight_bits + static_cast<size_t>(oc) * 9 * cwords;
                    int pc = 0;
                    int valid = 0;
                    for (int ky = 0; ky < 3; ++ky) {
                        const int ih = oh + ky - 1;
                        if (ih < 0 || ih >= h) continue;
                        for (int kx = 0; kx < 3; ++kx) {
                            const int iw = ow + kx - 1;
                            if (iw < 0 || iw >= w) continue;
                            const int tap = ky * 3 + kx;
                            const uint64_t* xw = in + (static_cast<size_t>(ih) * w + iw) * cwords;
                            const uint64_t* wt = ww + tap * cwords;
                            pc += tb_popcnt64(~(xw[0] ^ wt[0]));
                            pc += tb_popcnt64(~(xw[1] ^ wt[1]));
                            ++valid;
                        }
                    }
                    const int32_t dot = 2 * pc - valid * 128;
                    ypix[oc] = bnn_lut_u8(rq_lut, oc, BNN128_MAX_DOT, dot);
                }
            }
        }
    }
}

void build_head_features_hwc(
    const uint8_t* s2, int s2_h, int s2_w,
    const uint8_t* s3, int s3_h, int s3_w,
    int64_t s2_sum_to_feat_q30,
    int64_t s3_global_sum_to_feat_q30,
    int64_t s3_pool_sum_to_feat_q30,
    const AffineQuantParam* head_norm_rq,
    std::vector<int8_t>& norm_q) {

    uint8_t feat_q[HEAD_FEATURES];
    int p = 0;

    // Stage2 global average: 64 dims, implemented as uint32 sum -> uint8 feature.
    for (int c = 0; c < 64; ++c) {
        uint32_t sum = 0;
        for (int h = 0; h < s2_h; ++h)
            for (int w = 0; w < s2_w; ++w)
                sum += s2[idx_hwc(h, w, c, s2_w, 64)];
        feat_q[p++] = quantize_head_sum_u8(sum, s2_sum_to_feat_q30);
    }

    // Stage3 global average: 128 dims.
    for (int c = 0; c < 128; ++c) {
        uint32_t sum = 0;
        for (int h = 0; h < s3_h; ++h)
            for (int w = 0; w < s3_w; ++w)
                sum += s3[idx_hwc(h, w, c, s3_w, 128)];
        feat_q[p++] = quantize_head_sum_u8(sum, s3_global_sum_to_feat_q30);
    }

    // Stage3 adaptive average pool to 2x2: 512 dims.
    for (int c = 0; c < 128; ++c) {
        for (int ph = 0; ph < 2; ++ph) {
            const int h0 = ph * s3_h / 2;
            const int h1 = (ph + 1) * s3_h / 2;
            for (int pw = 0; pw < 2; ++pw) {
                const int w0 = pw * s3_w / 2;
                const int w1 = (pw + 1) * s3_w / 2;
                uint32_t sum = 0;
                for (int h = h0; h < h1; ++h) {
                    for (int w = w0; w < w1; ++w) {
                        sum += s3[idx_hwc(h, w, c, s3_w, 128)];
                    }
                }
                feat_q[p++] = quantize_head_sum_u8(sum, s3_pool_sum_to_feat_q30);
            }
        }
    }

    if (p != HEAD_FEATURES) throw std::runtime_error("HEAD_FEATURES mismatch");

    norm_q.resize(HEAD_FEATURES);
    for (int i = 0; i < HEAD_FEATURES; ++i) {
        norm_q[i] = requant_s8_from_u8(feat_q[i], head_norm_rq[i]);
    }
}

NativeResult head_fc(const std::vector<int8_t>& norm_q) {
    NativeResult r;
    float* out[2] = {&r.logit0, &r.logit1};
    for (int oc = 0; oc < 2; ++oc) {
        int32_t acc = 0;
        for (int i = 0; i < HEAD_FEATURES; ++i) {
            acc += static_cast<int32_t>(norm_q[i]) * static_cast<int32_t>(head_fc_w_i8[oc * HEAD_FEATURES + i]);
        }
        *out[oc] = static_cast<float>(acc) * (HEAD_NORM_SCALE * head_fc_w_scale[oc]) + head_fc_bias[oc];
    }
    return r;
}

struct ScratchBuffers {
    std::vector<uint8_t> stem, stem_pool;
    std::vector<uint8_t> s10, s11, s1_pool;
    std::vector<uint8_t> s20, s22, s2_pool;
    std::vector<uint8_t> s30, s31;
    std::vector<uint64_t> s21_in_bits, s22_in_bits, s31_in_bits;
    std::vector<int8_t> head_norm_q;

    bool packed_ready = false;
    std::vector<int8_t> w_stem_koc;
    std::vector<int8_t> w_s10, w_s11, w_s20, w_s30;
    std::vector<int16_t> w_s10_i16, w_s11_i16, w_s20_i16, w_s30_i16;

    AffineQuantParam rq_stem[32];
    AffineQuantParam rq_s10[32];
    AffineQuantParam rq_s11[32];
    AffineQuantParam rq_s20[64];
    AffineQuantParam rq_s22[64];
    AffineQuantParam rq_s30[128];
    AffineQuantParam rq_s31[128];
    int32_t s20_acc_threshold[64];
    int32_t s30_acc_threshold[128];
    std::vector<uint8_t> s22_bnn_lut;
    std::vector<uint8_t> s31_bnn_lut;
    AffineQuantParam rq_head_norm[HEAD_FEATURES];
    int64_t head_s2_sum_to_feat_q30 = 0;
    int64_t head_s3_global_sum_to_feat_q30 = 0;
    int64_t head_s3_pool_sum_to_feat_q30 = 0;

    void init_packed_weights_once() {
        if (packed_ready) return;
        pack_oihw_to_koc3x3_ic1(stem_w_i8, 32, w_stem_koc);
        pack_oihw_to_ohwi3x3(stage1_0_w_i8, 32, 32, w_s10);
        pack_oihw_to_ohwi3x3(stage1_1_w_i8, 32, 32, w_s11);
        pack_ohwi3x3_i8_to_i16(w_s10, 32, 32, w_s10_i16);
        pack_ohwi3x3_i8_to_i16(w_s11, 32, 32, w_s11_i16);
        pack_oihw_to_ohwi3x3(stage2_0_w_i8, 64, 32, w_s20);
        pack_oihw_to_ohwi3x3(stage3_0_w_i8, 128, 64, w_s30);
        pack_ohwi3x3_i8_to_i16(w_s20, 64, 32, w_s20_i16);
        pack_ohwi3x3_i8_to_i16(w_s30, 128, 64, w_s30_i16);

        // Hot-path fixed-point parameters. These are generated at startup here;
        // for FPGA export, bake the same integer arrays into the generated header.
        init_conv_requant(stem_w_scale, stem_bias, 32, INPUT_SCALE, Q8_SCALE, 30, rq_stem);
        init_conv_requant(stage1_0_w_scale, stage1_0_bias, 32, Q8_SCALE, Q8_SCALE, 30, rq_s10);
        init_conv_requant(stage1_1_w_scale, stage1_1_bias, 32, Q8_SCALE, Q8_SCALE, 30, rq_s11);
        init_conv_requant(stage2_0_w_scale, stage2_0_bias, 64, Q8_SCALE, Q8_SCALE, 30, rq_s20);
        init_bnn_u8_requant(stage2_2_bn_mul, stage2_2_bn_add, 64, stage2_2_post_scale, 20, rq_s22);
        init_conv_requant(stage3_0_w_scale, stage3_0_bias, 128, Q8_SCALE, Q8_SCALE, 30, rq_s30);
        init_acc_thresholds_from_u8_thresholds(rq_s20, stage2_1_pre_u8_threshold, 64, 32, s20_acc_threshold);
        init_acc_thresholds_from_u8_thresholds(rq_s30, stage3_1_pre_u8_threshold, 128, 64, s30_acc_threshold);
        init_bnn_u8_requant(stage3_1_bn_mul, stage3_1_bn_add, 128, stage3_1_post_scale, 20, rq_s31);
        init_bnn_requant_lut(rq_s22, 64, BNN64_MAX_DOT, s22_bnn_lut);
        init_bnn_requant_lut(rq_s31, 128, BNN128_MAX_DOT, s31_bnn_lut);
        init_head_norm_requant(rq_head_norm);
        head_s2_sum_to_feat_q30 = make_sum_to_headfeat_multiplier(REF_STAGE2_H * REF_STAGE2_W);
        head_s3_global_sum_to_feat_q30 = make_sum_to_headfeat_multiplier(REF_STAGE3_H * REF_STAGE3_W);
        head_s3_pool_sum_to_feat_q30 = make_sum_to_headfeat_multiplier((REF_STAGE3_H / 2) * (REF_STAGE3_W / 2));

        packed_ready = true;
    }
};

} // namespace


NativeResult forward_one_i8(const int8_t* input_i8) {
    static thread_local ScratchBuffers scratch;
    scratch.init_packed_weights_once();

    auto& stem = scratch.stem;
    auto& s10 = scratch.s10;
    auto& s11 = scratch.s11;
    auto& s22 = scratch.s22;
    auto& s31 = scratch.s31;
    auto& s21_in_bits = scratch.s21_in_bits;
    auto& s22_in_bits = scratch.s22_in_bits;
    auto& s31_in_bits = scratch.s31_in_bits;
    auto& head_norm_q = scratch.head_norm_q;

    // External input: CHW qint8. Internal INT8 activations: HWC quint8.
    const StemKernelMode stem_mode = stem_kernel_mode();
    if (stem_mode == StemKernelMode::SPLIT_BORDER) {
        conv3x3_s8chw_to_u8hwc_stem32_fast(input_i8, INPUT_H, INPUT_W,
                                           scratch.w_stem_koc.data(), scratch.rq_stem, stem);
    } else if (stem_mode == StemKernelMode::SIMPLE) {
        conv3x3_s8chw_to_u8hwc_stem32_simple(input_i8, INPUT_H, INPUT_W,
                                             scratch.w_stem_koc.data(), scratch.rq_stem, stem);
    } else {
        conv3x3_s8chw_to_u8hwc_stem32_vecq30(input_i8, INPUT_H, INPUT_W,
                                             scratch.w_stem_koc.data(), scratch.rq_stem, stem);
    }

    // Match the current Path-A checkpoint spatial schedule. There are no maxpools here.
    // stage1.0 is the early downsample: 64x64 -> 32x32.
    conv3x3_u8hwc_to_u8hwc_fast(stem.data(), 32, REF_STEM_H, REF_STEM_W,
                                scratch.w_s10.data(), scratch.w_s10_i16.data(), scratch.rq_s10,
                                32, 2, 1, s10);
    // stage1.1 stays at 32x32.
    conv3x3_u8hwc_to_u8hwc_fast(s10.data(), 32, REF_STAGE1_H, REF_STAGE1_W,
                                scratch.w_s11.data(), scratch.w_s11_i16.data(), scratch.rq_s11,
                                32, 1, 1, s11);

    // Path-A: stage2.0 is stride1 and is consumed only by W1A1 packing,
    // so fuse conv accumulator -> threshold -> bitpack.
    conv3x3_u8hwc_to_bits_fast(s11.data(), 32, REF_STAGE1_H, REF_STAGE1_W,
                               scratch.w_s20.data(), scratch.w_s20_i16.data(), scratch.s20_acc_threshold,
                               64, 1, 1, s21_in_bits);
    bnn3x3_64_to_64_bits_fast(s21_in_bits, REF_STAGE2_H, REF_STAGE2_W,
                              stage2_1_w_bits,
                              stage2_1_to_stage2_2_dot_threshold, stage2_1_to_stage2_2_direction,
                              s22_in_bits);
    bnn3x3_64_to_u8hwc64_fast(s22_in_bits, REF_STAGE2_H, REF_STAGE2_W,
                              stage2_2_w_bits, scratch.s22_bnn_lut, s22);

    // v4: stage3.0 is consumed only by W1A1 packing, so fuse conv requant + threshold.
    conv3x3_u8hwc_to_bits_fast(s22.data(), 64, REF_STAGE2_H, REF_STAGE2_W,
                               scratch.w_s30.data(), scratch.w_s30_i16.data(), scratch.s30_acc_threshold,
                               128, 2, 1, s31_in_bits);
    bnn3x3_128_to_u8hwc128_fast(s31_in_bits, REF_STAGE3_H, REF_STAGE3_W,
                                stage3_1_w_bits, scratch.s31_bnn_lut, s31);

    build_head_features_hwc(s22.data(), REF_STAGE2_H, REF_STAGE2_W, s31.data(), REF_STAGE3_H, REF_STAGE3_W,
                            scratch.head_s2_sum_to_feat_q30, scratch.head_s3_global_sum_to_feat_q30,
                            scratch.head_s3_pool_sum_to_feat_q30, scratch.rq_head_norm, head_norm_q);
    return head_fc(head_norm_q);
}



namespace {
using TbClock = std::chrono::high_resolution_clock;
inline double ms_between(TbClock::time_point a, TbClock::time_point b) {
    return std::chrono::duration<double, std::milli>(b - a).count();
}

inline void sync_profile_aliases(NativeProfileResult& p) {
    // Canonical names used by the profile benchmark.
    p.stem_conv3x3_ms = p.stem_conv_ms;
    p.stem_maxpool2x2_ms = p.stem_maxpool_ms;
    p.stage1_0_conv3x3_ms = p.stage1_0_conv_ms;
    p.stage1_1_conv3x3_ms = p.stage1_1_conv_ms;
    p.stage1_maxpool2x2_ms = p.stage1_maxpool_ms;
    p.stage2_0_conv3x3_ms = p.stage2_0_conv_ms;
    p.stage2_1_pack_u8_to_bits_ms = p.stage2_1_pack_ms;
    p.stage2_1_w1a1_bits_to_bits_ms = p.stage2_1_bnn_ms;
    p.stage2_2_w1a1_bits_to_u8_ms = p.stage2_2_bnn_ms;
    p.stage2_1_w1a1_ms = p.stage2_1_bnn_ms;
    p.stage2_2_w1a1_ms = p.stage2_2_bnn_ms;
    p.stage2_maxpool2x2_ms = p.stage2_maxpool_ms;
    p.stage3_0_conv3x3_ms = p.stage3_0_conv_ms;
    p.stage3_1_pack_u8_to_bits_ms = p.stage3_1_pack_ms;
    p.stage3_1_w1a1_bits_to_u8_ms = p.stage3_1_bnn_ms;
    p.stage3_1_w1a1_ms = p.stage3_1_bnn_ms;
    p.head_feature_build_ms = p.head_feature_ms;

    // Short aliases used by some older local profile files.
    p.stem_pool_ms = p.stem_maxpool_ms;
    p.s10_conv_ms = p.stage1_0_conv_ms;
    p.s11_conv_ms = p.stage1_1_conv_ms;
    p.s1_pool_ms = p.stage1_maxpool_ms;
    p.s20_conv_ms = p.stage2_0_conv_ms;
    p.s21_pack_ms = p.stage2_1_pack_ms;
    p.s21_bnn_ms = p.stage2_1_bnn_ms;
    p.s22_bnn_ms = p.stage2_2_bnn_ms;
    p.s2_pool_ms = p.stage2_maxpool_ms;
    p.s30_conv_ms = p.stage3_0_conv_ms;
    p.s31_pack_ms = p.stage3_1_pack_ms;
    p.s31_bnn_ms = p.stage3_1_bnn_ms;
    p.head_build_ms = p.head_feature_ms;

    p.total_profiled_ms = p.total_ms;
    p.total_profile_ms = p.total_ms;
    p.total = p.total_ms;
}
} // namespace

NativeProfileResult forward_one_i8_profile(const int8_t* input_i8) {
    static thread_local ScratchBuffers scratch;
    scratch.init_packed_weights_once();

    NativeProfileResult p{};
    const auto t_total0 = TbClock::now();

    auto& stem = scratch.stem;
    auto& s10 = scratch.s10;
    auto& s11 = scratch.s11;
    auto& s22 = scratch.s22;
    auto& s31 = scratch.s31;
    auto& s21_in_bits = scratch.s21_in_bits;
    auto& s22_in_bits = scratch.s22_in_bits;
    auto& s31_in_bits = scratch.s31_in_bits;
    auto& head_norm_q = scratch.head_norm_q;

    auto t0 = TbClock::now();
    const StemKernelMode stem_mode = stem_kernel_mode();
    if (stem_mode == StemKernelMode::SPLIT_BORDER) {
        conv3x3_s8chw_to_u8hwc_stem32_fast(input_i8, INPUT_H, INPUT_W,
                                           scratch.w_stem_koc.data(), scratch.rq_stem, stem);
    } else if (stem_mode == StemKernelMode::SIMPLE) {
        conv3x3_s8chw_to_u8hwc_stem32_simple(input_i8, INPUT_H, INPUT_W,
                                             scratch.w_stem_koc.data(), scratch.rq_stem, stem);
    } else {
        conv3x3_s8chw_to_u8hwc_stem32_vecq30(input_i8, INPUT_H, INPUT_W,
                                             scratch.w_stem_koc.data(), scratch.rq_stem, stem);
    }
    auto t1 = TbClock::now();
    p.stem_conv_ms = ms_between(t0, t1);

    p.stem_maxpool_ms = 0.0;

    t0 = TbClock::now();
    conv3x3_u8hwc_to_u8hwc_fast(stem.data(), 32, REF_STEM_H, REF_STEM_W,
                                scratch.w_s10.data(), scratch.w_s10_i16.data(), scratch.rq_s10,
                                32, 2, 1, s10);
    t1 = TbClock::now();
    p.stage1_0_conv_ms = ms_between(t0, t1);

    t0 = TbClock::now();
    conv3x3_u8hwc_to_u8hwc_fast(s10.data(), 32, REF_STAGE1_H, REF_STAGE1_W,
                                scratch.w_s11.data(), scratch.w_s11_i16.data(), scratch.rq_s11,
                                32, 1, 1, s11);
    t1 = TbClock::now();
    p.stage1_1_conv_ms = ms_between(t0, t1);

    p.stage1_maxpool_ms = 0.0;

    t0 = TbClock::now();
    conv3x3_u8hwc_to_bits_fast(s11.data(), 32, REF_STAGE1_H, REF_STAGE1_W,
                               scratch.w_s20.data(), scratch.w_s20_i16.data(), scratch.s20_acc_threshold,
                               64, 1, 1, s21_in_bits);
    t1 = TbClock::now();
    p.stage2_0_conv_ms = ms_between(t0, t1);

    // v4: previous standalone pack_u8hwc_to_bits() is fused into stage2.0 conv output.
    p.stage2_1_pack_ms = 0.0;

    t0 = TbClock::now();
    bnn3x3_64_to_64_bits_fast(s21_in_bits, REF_STAGE2_H, REF_STAGE2_W,
                              stage2_1_w_bits,
                              stage2_1_to_stage2_2_dot_threshold, stage2_1_to_stage2_2_direction,
                              s22_in_bits);
    t1 = TbClock::now();
    p.stage2_1_bnn_ms = ms_between(t0, t1);

    t0 = TbClock::now();
    bnn3x3_64_to_u8hwc64_fast(s22_in_bits, REF_STAGE2_H, REF_STAGE2_W,
                              stage2_2_w_bits, scratch.s22_bnn_lut, s22);
    t1 = TbClock::now();
    p.stage2_2_bnn_ms = ms_between(t0, t1);

    p.stage2_maxpool_ms = 0.0;

    t0 = TbClock::now();
    conv3x3_u8hwc_to_bits_fast(s22.data(), 64, REF_STAGE2_H, REF_STAGE2_W,
                               scratch.w_s30.data(), scratch.w_s30_i16.data(), scratch.s30_acc_threshold,
                               128, 2, 1, s31_in_bits);
    t1 = TbClock::now();
    p.stage3_0_conv_ms = ms_between(t0, t1);

    // v4: previous standalone pack_u8hwc_to_bits() is fused into stage3.0 conv output.
    p.stage3_1_pack_ms = 0.0;

    t0 = TbClock::now();
    bnn3x3_128_to_u8hwc128_fast(s31_in_bits, REF_STAGE3_H, REF_STAGE3_W,
                                stage3_1_w_bits, scratch.s31_bnn_lut, s31);
    t1 = TbClock::now();
    p.stage3_1_bnn_ms = ms_between(t0, t1);

    t0 = TbClock::now();
    build_head_features_hwc(s22.data(), REF_STAGE2_H, REF_STAGE2_W, s31.data(), REF_STAGE3_H, REF_STAGE3_W,
                            scratch.head_s2_sum_to_feat_q30, scratch.head_s3_global_sum_to_feat_q30,
                            scratch.head_s3_pool_sum_to_feat_q30, scratch.rq_head_norm, head_norm_q);
    t1 = TbClock::now();
    p.head_feature_ms = ms_between(t0, t1);

    t0 = TbClock::now();
    p.result = head_fc(head_norm_q);
    t1 = TbClock::now();
    p.head_fc_ms = ms_between(t0, t1);

    const auto t_total1 = TbClock::now();
    p.total_ms = ms_between(t_total0, t_total1);
    p.logit0 = p.result.logit0;
    p.logit1 = p.result.logit1;
    sync_profile_aliases(p);
    return p;
}

int native_kernel_avx2_enabled() {
    return TB_USE_AVX2 ? 1 : 0;
}

const char* native_kernel_variant() {
#if TB_USE_AVX2
    const ConvBitsKernelMode cb_mode = convbits_kernel_mode();
    const StemKernelMode smode = stem_kernel_mode();
    const Stage1FixedKernelMode s1_mode = stage1_fixed_kernel_mode();
    const bool stage3_split = (stage3_convbits_kernel_mode() == Stage3ConvBitsKernelMode::SPLIT_INNER_W16);

    const char* stem_tag = (smode == StemKernelMode::SPLIT_BORDER) ? "stem_split" :
                           (smode == StemKernelMode::VECQ30) ? "stem_vecq30" : "stem_v1";
    const char* s1_tag = (s1_mode == Stage1FixedKernelMode::SPLIT_XREUSE_W16) ? "stage1_splitx" :
                         (s1_mode == Stage1FixedKernelMode::SPLIT_W16) ? "stage1_split" : "stage1_v27";
    const char* s2_tag = (stage2_convbits_kernel_mode() == Stage2ConvBitsKernelMode::XREUSE_W16) ? "stage2_xreuse_w16" : "stage2_old_w16";
    const char* s3_tag = stage3_split ? "stage3_splitinner" : "stage3_base";

    static thread_local char buf[192];
    if (cb_mode == ConvBitsKernelMode::W16_PREEXPAND) {
#if defined(_MSC_VER)
        sprintf_s(buf, sizeof(buf), "AVX2 pathA_v2_8_%s_%s_%s_%s_singlethread", stem_tag, s1_tag, s2_tag, s3_tag);
#else
        std::snprintf(buf, sizeof(buf), "AVX2 pathA_v2_8_%s_%s_%s_%s_singlethread", stem_tag, s1_tag, s2_tag, s3_tag);
#endif
        return buf;
    }
#if defined(_MSC_VER)
    sprintf_s(buf, sizeof(buf), "AVX2 pathA_v2_8_%s_%s_singlethread", stem_tag,
              cb_mode == ConvBitsKernelMode::OC8_BASELINE ? "convbits_oc8" : "convbits_oc4");
#else
    std::snprintf(buf, sizeof(buf), "AVX2 pathA_v2_8_%s_%s_singlethread", stem_tag,
                  cb_mode == ConvBitsKernelMode::OC8_BASELINE ? "convbits_oc8" : "convbits_oc4");
#endif
    return buf;
#else
    return "scalar pathA_v2_8_singlethread: scalar math fallback";
#endif
}
} // namespace tiny_barcode_native_v1
