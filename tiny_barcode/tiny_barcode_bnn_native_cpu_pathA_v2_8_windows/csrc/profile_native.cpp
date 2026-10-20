#include "tiny_barcode_native.h"
#include "tiny_barcode_native_params.h"

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <random>
#include <string>
#include <vector>

using namespace tiny_barcode_native_v1;

static bool read_i8_bin(const std::string& path, std::vector<int8_t>& x) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return false;
    x.assign(INPUT_H * INPUT_W, 0);
    f.read(reinterpret_cast<char*>(x.data()), static_cast<std::streamsize>(x.size()));
    return f.gcount() == static_cast<std::streamsize>(x.size());
}

int main(int argc, char** argv) {
    const int repeat = (argc > 1) ? std::max(1, std::atoi(argv[1])) : 500;
    const char* input_path = (argc > 2) ? argv[2] : nullptr;

    std::vector<int8_t> x(INPUT_H * INPUT_W);
    if (input_path && read_i8_bin(input_path, x)) {
        std::printf("Input: %s\n", input_path);
    } else {
        std::mt19937 rng(12345);
        std::uniform_int_distribution<int> dist(-128, 127);
        for (auto& v : x) v = static_cast<int8_t>(dist(rng));
        if (input_path) std::printf("Warning: failed to read %s, using deterministic random input.\n", input_path);
    }

    // Warmup, including thread-local packing/LUT initialization.
    for (int i = 0; i < 100; ++i) (void)forward_one_i8(x.data());

    NativeProfileResult acc{};
    NativeProfileResult last{};
    for (int i = 0; i < repeat; ++i) {
        last = forward_one_i8_profile(x.data());
        acc.stem_conv_ms += last.stem_conv_ms;
        acc.stage1_0_conv_ms += last.stage1_0_conv_ms;
        acc.stage1_1_conv_ms += last.stage1_1_conv_ms;
        acc.stage2_0_conv_ms += last.stage2_0_conv_ms;
        acc.stage2_1_pack_ms += last.stage2_1_pack_ms;
        acc.stage2_1_bnn_ms += last.stage2_1_bnn_ms;
        acc.stage2_2_bnn_ms += last.stage2_2_bnn_ms;
        acc.stage3_0_conv_ms += last.stage3_0_conv_ms;
        acc.stage3_1_pack_ms += last.stage3_1_pack_ms;
        acc.stage3_1_bnn_ms += last.stage3_1_bnn_ms;
        acc.head_feature_ms += last.head_feature_ms;
        acc.head_fc_ms += last.head_fc_ms;
        acc.total_ms += last.total_ms;
    }

    const double inv = 1.0 / static_cast<double>(repeat);
    NativeResult r = forward_one_i8(x.data());
    const char* pred = (r.logit1 > r.logit0) ? "QR" : "DM";

    std::printf("Kernel variant: %s\n", native_kernel_variant());
    std::printf("AVX2 enabled  : %d\n", native_kernel_avx2_enabled());
    std::printf("Repeat        : %d\n", repeat);
    std::printf("Logits        : DM=%.8f QR=%.8f pred=%s\n\n", r.logit0, r.logit1, pred);
    std::printf("Layer average latency (ms/image)\n");
    std::printf("stem_conv            %.6f\n", acc.stem_conv_ms * inv);
    std::printf("stage1.0 INT8 conv   %.6f\n", acc.stage1_0_conv_ms * inv);
    std::printf("stage1.1 INT8 conv   %.6f\n", acc.stage1_1_conv_ms * inv);
    std::printf("stage2.0 conv->bits  %.6f\n", acc.stage2_0_conv_ms * inv);
    std::printf("stage2.1 pack        %.6f\n", acc.stage2_1_pack_ms * inv);
    std::printf("stage2.1 W1A1        %.6f\n", acc.stage2_1_bnn_ms * inv);
    std::printf("stage2.2 W1A1        %.6f\n", acc.stage2_2_bnn_ms * inv);
    std::printf("stage3.0 conv->bits  %.6f\n", acc.stage3_0_conv_ms * inv);
    std::printf("stage3.1 pack        %.6f\n", acc.stage3_1_pack_ms * inv);
    std::printf("stage3.1 W1A1        %.6f\n", acc.stage3_1_bnn_ms * inv);
    std::printf("head feature         %.6f\n", acc.head_feature_ms * inv);
    std::printf("head fc              %.6f\n", acc.head_fc_ms * inv);
    std::printf("TOTAL                %.6f\n", acc.total_ms * inv);
    return 0;
}
