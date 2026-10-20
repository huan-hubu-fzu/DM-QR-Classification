cmake_minimum_required(VERSION 3.16)
project(tiny_barcode_bnn_native_cpu_pathA_v2_8_windows LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(MSVC)
    add_compile_options(/O2 /Ob2 /Oi /Ot /arch:AVX2 /fp:fast /DNOMINMAX /EHsc /DNDEBUG)
else()
    add_compile_options(-O3 -march=native -ffast-math)
endif()

set(TB_MODEL_SRC "${CMAKE_CURRENT_SOURCE_DIR}/csrc/tiny_barcode_native.cpp")

add_executable(tiny_barcode_native_bench
    ${TB_MODEL_SRC}
    "${CMAKE_CURRENT_SOURCE_DIR}/csrc/bench_native.cpp"
)
add_executable(tiny_barcode_native_profile
    ${TB_MODEL_SRC}
    "${CMAKE_CURRENT_SOURCE_DIR}/csrc/profile_native.cpp"
)
add_executable(tiny_barcode_native_eval
    ${TB_MODEL_SRC}
    "${CMAKE_CURRENT_SOURCE_DIR}/csrc/eval_bin_dataset.cpp"
)

foreach(tgt tiny_barcode_native_bench tiny_barcode_native_profile tiny_barcode_native_eval)
    target_include_directories(${tgt} PRIVATE
        "${CMAKE_CURRENT_SOURCE_DIR}/csrc"
        "${CMAKE_CURRENT_SOURCE_DIR}/generated"
    )
    target_compile_features(${tgt} PRIVATE cxx_std_17)
    if(MSVC)
        target_compile_options(${tgt} PRIVATE /GL)
        target_link_options(${tgt} PRIVATE /LTCG /OPT:REF /OPT:ICF)
    else()
        target_compile_options(${tgt} PRIVATE -flto)
        target_link_options(${tgt} PRIVATE -flto)
    endif()
endforeach()
