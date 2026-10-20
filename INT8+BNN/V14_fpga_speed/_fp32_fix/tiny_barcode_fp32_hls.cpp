#include "tiny_barcode_fp32_hls.hpp"
#include "../model/fp32_weights.hpp"

static ap_uint<8> input_mem[16384];
static ap_uint<288> feature_mem[14564]; // ceil(131072 / 9), nine FP32 values per BRAM word
static float linebuf[3][2048]; // three rows; max(C*W)=2048 words per row

static float u2f(ap_uint<32> x) {
    union { unsigned u; float f; } v;
    v.u = x.to_uint();
    return v.f;
}
static ap_uint<32> f2u(float x) {
    union { unsigned u; float f; } v;
    v.f = x;
    return v.u;
}
static float clamp01(float x) { return x < 0.0f ? 0.0f : (x > 1.0f ? 1.0f : x); }
static ap_uint<32> feature_read(int index) {
#pragma HLS INLINE
    ap_uint<288> word = feature_mem[index / 9];
    return word >> ((index % 9) * 32);
}
static void feature_write(int index, ap_uint<32> value) {
#pragma HLS INLINE
    int address = index / 9;
    int shift = (index % 9) * 32;
    ap_uint<288> word = feature_mem[address];
    ap_uint<288> mask = ap_uint<288>(0xFFFFFFFFu) << shift;
    word = (word & ~mask) | (ap_uint<288>(value) << shift);
    feature_mem[address] = word;
}

static void conv3x3_inplace(int h, int w, int ci, int co, int stride, int input_base, int output_base,
                            bool packed_u8_input, ap_uint<4> weight_layer,
                            const ap_uint<32> *bias) {
    const int oh = h / stride, ow = w / stride;
    int loaded_to = -1;
    ROW: for (int oy = 0; oy < oh; ++oy) {
        int center = oy * stride;
        int need_to = center + 1;
        LOAD_ROWS: while (loaded_to < need_to) {
            ++loaded_to;
            if (loaded_to < h) {
                LOAD_X: for (int x = 0; x < w; ++x) {
                    LOAD_C: for (int c = 0; c < ci; ++c) {
#pragma HLS PIPELINE II=1
                        int src = (loaded_to*w + x)*ci + c;
                        if (packed_u8_input) {
                            ap_uint<8> pixel = input_mem[src];
                            linebuf[loaded_to % 3][x*ci+c] = ((float)pixel / 127.5f) - 1.0f;
                        } else {
                            linebuf[loaded_to % 3][x*ci+c] = u2f(feature_read(input_base+src));
                        }
                    }
                }
            }
        }
        OUT_X: for (int ox = 0; ox < ow; ++ox) {
            OUT_C: for (int oc = 0; oc < co; ++oc) {
                float sum = u2f(bias[oc]);
                KY: for (int ky = 0; ky < 3; ++ky) {
                    int iy = center + ky - 1;
                    KX: for (int kx = 0; kx < 3; ++kx) {
                        int ix = ox * stride + kx - 1;
                        IC: for (int ic = 0; ic < ci; ++ic) {
#pragma HLS PIPELINE II=1
                            float a = (iy < 0 || iy >= h || ix < 0 || ix >= w) ? 0.0f : linebuf[iy % 3][ix*ci+ic];
                            float b = u2f(fp32_weight_read(weight_layer, ((oc*ci + ic)*3 + ky)*3 + kx));
                            sum += a * b;
                        }
                    }
                }
                feature_write(output_base+(oy*ow + ox)*co + oc, f2u(clamp01(sum)));
            }
        }
    }
}

void tiny_barcode_fp32_hls(hls::stream<ap_uint<8> > &input_stream, ap_uint<32> &logit0_bits,
                           ap_uint<32> &logit1_bits, ap_uint<1> &class_id) {
#pragma HLS INTERFACE axis port=input_stream
#pragma HLS INTERFACE ap_none port=logit0_bits
#pragma HLS INTERFACE ap_none port=logit1_bits
#pragma HLS INTERFACE ap_none port=class_id
#pragma HLS INTERFACE ap_ctrl_hs port=return
#pragma HLS RESOURCE variable=feature_mem core=RAM_2P_BRAM
#pragma HLS RESOURCE variable=input_mem core=RAM_1P_BRAM
#pragma HLS ARRAY_PARTITION variable=linebuf complete dim=1
    LOAD_INPUT: for (int i = 0; i < 16384; ++i) {
#pragma HLS PIPELINE II=1
        input_mem[i] = input_stream.read();
    }
    conv3x3_inplace(128,128,1,32,2,0,0,true,0,B_STEM);
    conv3x3_inplace(64,64,32,32,1,0,0,false,1,B_S10);
    conv3x3_inplace(64,64,32,32,1,0,0,false,2,B_S11);
    conv3x3_inplace(64,64,32,64,2,0,0,false,3,B_S20);
    conv3x3_inplace(32,32,64,64,1,0,0,false,4,B_S21);
    conv3x3_inplace(32,32,64,64,1,0,0,false,5,B_S22);

    float gap2[64];
    for(int c=0;c<64;c++){ float s=0; for(int p=0;p<1024;p++) s += u2f(feature_read(p*64+c)); gap2[c]=s/1024.0f; }
    conv3x3_inplace(32,32,64,128,2,0,0,false,6,B_S30);
    conv3x3_inplace(16,16,128,128,1,0,0,false,7,B_S31);

    float feat[704];
    for(int c=0;c<64;c++) feat[c]=gap2[c];
    for(int c=0;c<128;c++) { float s=0; for(int p=0;p<256;p++) s += u2f(feature_read(p*128+c)); feat[64+c]=s/256.0f; }
    for(int by=0;by<2;by++) for(int bx=0;bx<2;bx++) for(int c=0;c<128;c++) {
        float s=0; for(int y=0;y<8;y++) for(int x=0;x<8;x++) s += u2f(feature_read((((by*8+y)*16+(bx*8+x))*128)+c));
        feat[192+c*4+(by*2+bx)]=s/64.0f; // PyTorch NCHW flatten order
    }
    float out[2];
    for(int o=0;o<2;o++){ float s=u2f(B_HEAD[o]); for(int i=0;i<704;i++) s += feat[i]*u2f(fp32_weight_read(8,o*704+i)); out[o]=s; }
    logit0_bits=f2u(out[0]); logit1_bits=f2u(out[1]); class_id=(out[1]>=out[0]);
}
