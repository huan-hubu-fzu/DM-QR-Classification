#include "tiny_barcode_native.h"
#include "tiny_barcode_native_params.h"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

using namespace tiny_barcode_native_v1;
namespace fs = std::filesystem;

struct Sample { std::string path; int label; };

static bool read_i8_bin(const std::string& path, std::vector<int8_t>& x) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return false;
    x.assign(INPUT_H * INPUT_W, 0);
    f.read(reinterpret_cast<char*>(x.data()), static_cast<std::streamsize>(x.size()));
    return f.gcount() == static_cast<std::streamsize>(x.size());
}

static void collect_bins(const fs::path& root, const char* cls, int label, std::vector<Sample>& samples) {
    const fs::path dir = root / cls;
    if (!fs::exists(dir)) return;
    for (const auto& e : fs::recursive_directory_iterator(dir)) {
        if (e.is_regular_file() && e.path().extension() == ".bin") {
            samples.push_back({e.path().string(), label});
        }
    }
}

int main(int argc, char** argv) {
    const fs::path root = (argc > 1) ? fs::path(argv[1]) : fs::path("inputs_i8_test");
    const fs::path out_csv = (argc > 2) ? fs::path(argv[2]) : fs::path("results/native_eval_predictions.csv");

    std::vector<Sample> samples;
    collect_bins(root, "DM", 0, samples);
    collect_bins(root, "QR", 1, samples);
    std::sort(samples.begin(), samples.end(), [](const Sample& a, const Sample& b){ return a.path < b.path; });
    if (samples.empty()) {
        std::fprintf(stderr, "No .bin samples found under %s. Run tools/make_i8_bins.py first.\n", root.string().c_str());
        return 2;
    }
    fs::create_directories(out_csv.parent_path());
    std::ofstream csv(out_csv);
    csv << "path,target,pred,logit_DM,logit_QR,correct\n";

    std::vector<int8_t> x(INPUT_H * INPUT_W);
    int correct = 0, total = 0;
    int cm[2][2] = {{0,0},{0,0}};

    // Warm up with the first sample.
    if (read_i8_bin(samples.front().path, x)) {
        for (int i = 0; i < 50; ++i) (void)forward_one_i8(x.data());
    }

    const auto t0 = std::chrono::high_resolution_clock::now();
    for (const auto& s : samples) {
        if (!read_i8_bin(s.path, x)) {
            std::fprintf(stderr, "Failed to read %s\n", s.path.c_str());
            continue;
        }
        NativeResult r = forward_one_i8(x.data());
        const int pred = (r.logit1 > r.logit0) ? 1 : 0;
        const int ok = (pred == s.label) ? 1 : 0;
        correct += ok;
        total += 1;
        cm[s.label][pred] += 1;
        csv << '"' << s.path << '"' << ',' << s.label << ',' << pred << ',' << r.logit0 << ',' << r.logit1 << ',' << ok << "\n";
    }
    const auto t1 = std::chrono::high_resolution_clock::now();
    const double total_ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
    const double avg_ms = total_ms / std::max(1, total);

    std::printf("Kernel variant: %s\n", native_kernel_variant());
    std::printf("Dataset       : %s\n", root.string().c_str());
    std::printf("Samples       : %d\n", total);
    std::printf("Accuracy      : %.4f%%\n", 100.0 * correct / std::max(1, total));
    std::printf("Confusion     : [[%d,%d],[%d,%d]]\n", cm[0][0], cm[0][1], cm[1][0], cm[1][1]);
    std::printf("Total time    : %.3f ms\n", total_ms);
    std::printf("Average       : %.6f ms/image\n", avg_ms);
    std::printf("Throughput    : %.2f images/s\n", 1000.0 / avg_ms);
    std::printf("CSV           : %s\n", out_csv.string().c_str());
    return 0;
}
