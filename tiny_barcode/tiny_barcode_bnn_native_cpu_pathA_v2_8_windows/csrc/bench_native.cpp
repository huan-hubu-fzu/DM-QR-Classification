#include "tiny_barcode_native.h"
#include "tiny_barcode_native_params.h"

#include <algorithm>
#include <chrono>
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
    const int warmup = (argc > 1) ? std::max(0, std::atoi(argv[1])) : 200;
    const int repeat = (argc > 2) ? std::max(1, std::atoi(argv[2])) : 2000;
    const char* input_path = (argc > 3) ? argv[3] : nullptr;

    std::vector<int8_t> x(INPUT_H * INPUT_W);
    if (input_path && read_i8_bin(input_path, x)) {
        std::printf("Input: %s\n", input_path);
    } else {
        std::mt19937 rng(12345);
        std::uniform_int_distribution<int> dist(-128, 127);
        for (auto& v : x) v = static_cast<int8_t>(dist(rng));
        if (input_path) std::printf("Warning: failed to read %s, using deterministic random input.\n", input_path);
    }

    std::printf("Kernel variant: %s\n", native_kernel_variant());
    std::printf("AVX2 enabled  : %d\n", native_kernel_avx2_enabled());
    std::printf("Warmup        : %d\n", warmup);
    std::printf("Repeat        : %d\n", repeat);

    volatile float guard = 0.0f;
    for (int i = 0; i < warmup; ++i) {
        NativeResult r = forward_one_i8(x.data());
        guard += r.logit0 + r.logit1;
    }

    const auto t0 = std::chrono::high_resolution_clock::now();
    int pred0 = 0, pred1 = 0;
    for (int i = 0; i < repeat; ++i) {
        NativeResult r = forward_one_i8(x.data());
        guard += r.logit0 * 1.0e-12f;
        if (r.logit1 > r.logit0) ++pred1; else ++pred0;
    }
    const auto t1 = std::chrono::high_resolution_clock::now();
    const double total_ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
    const double avg_ms = total_ms / repeat;
    const double fps = 1000.0 / avg_ms;
    NativeResult last = forward_one_i8(x.data());

    std::printf("Last logits   : DM=%.8f QR=%.8f pred=%s\n", last.logit0, last.logit1, (last.logit1 > last.logit0 ? "QR" : "DM"));
    std::printf("Average       : %.6f ms/image\n", avg_ms);
    std::printf("Throughput    : %.2f images/s\n", fps);
    std::printf("Pred counts   : DM=%d QR=%d\n", pred0, pred1);
    if (guard == 123456.0f) std::printf("guard=%f\n", guard);
    return 0;
}
