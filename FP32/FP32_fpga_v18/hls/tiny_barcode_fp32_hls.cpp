#include "tiny_barcode_fp32_hls.hpp"
#include "../model/fp32_weights.hpp"

static ap_uint<8> input_mem[16384];
// One FP32 value per address.  The former 9-values-per-288-bit-word layout
// required a read/modify/write for every channel.  With II=1, consecutive
// writes to lanes of the same word can overlap in RTL and lose updates even
// though C simulation is correct.  Native-width storage has no such hazard.
static ap_uint<32> feature_mem[131072];
// Three physical read replicas per row.  KX=0/1/2 each owns one replica, so
// the nine K9 activation reads never compete for a two-port LUTRAM.
static float linebuf[3][3][2048]; // row-slot, KX read replica, HWC address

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
    return feature_mem[index];
}
static void feature_write(int index, ap_uint<32> value) {
#pragma HLS INLINE
    feature_mem[index] = value;
}
static ap_uint<32> feature_probe9() {
    ap_uint<32> signature = 0;
    PROBE9: for (int i = 0; i < 9; ++i) signature ^= feature_mem[i];
    return signature;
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
                            float loaded = ((float)pixel / 127.5f) - 1.0f;
                            linebuf[loaded_to % 3][0][x*ci+c] = loaded;
                            linebuf[loaded_to % 3][1][x*ci+c] = loaded;
                            linebuf[loaded_to % 3][2][x*ci+c] = loaded;
                        } else {
                            float loaded = u2f(feature_read(input_base+src));
                            linebuf[loaded_to % 3][0][x*ci+c] = loaded;
                            linebuf[loaded_to % 3][1][x*ci+c] = loaded;
                            linebuf[loaded_to % 3][2][x*ci+c] = loaded;
                        }
                    }
                }
            }
        }
        OUT_X: for (int ox = 0; ox < ow; ++ox) {
            OUT_C: for (int oc = 0; oc < co; ++oc) {
                // Five independent feedback lanes match/exceed the FP32 adder
                // latency.  Consecutive IC iterations update different lanes,
                // removing the distance-1 accumulation dependency.
                float partial0 = 0.0f, partial1 = 0.0f, partial2 = 0.0f;
                float partial3 = 0.0f, partial4 = 0.0f;
                IC_K9: for (int ic = 0; ic < ci; ++ic) {
#pragma HLS PIPELINE II=1
                    ap_uint<288> ww = fp32_weight_read9(weight_layer, (oc*ci + ic)*9);
                    float prod[9];
#pragma HLS ARRAY_PARTITION variable=prod complete dim=1
                    K9_MUL: for (int k = 0; k < 9; ++k) {
#pragma HLS UNROLL
                        int ky = k / 3;
                        int kx = k % 3;
                        int iy = center + ky - 1;
                        int ix = ox * stride + kx - 1;
                        float a = (iy < 0 || iy >= h || ix < 0 || ix >= w) ?
                                  0.0f : linebuf[iy % 3][kx][ix*ci+ic];
                        prod[k] = a * u2f(ww.range(k*32+31, k*32));
                    }
                    // Balanced K9 adder tree: nine multipliers operate in parallel.
                    float a01 = prod[0] + prod[1];
                    float a23 = prod[2] + prod[3];
                    float a45 = prod[4] + prod[5];
                    float a67 = prod[6] + prod[7];
                    float b03 = a01 + a23;
                    float b47 = a45 + a67;
                    float k9sum = (b03 + b47) + prod[8];
                    // The stem has ci=1, so accumulation has exactly one term.
                    // Assigning it directly removes the artificial FP adder
                    // feedback edge that made this specialized HLS instance II=2.
                    if (ci == 1) {
                        partial0 = k9sum;
                    } else {
                        switch (ic % 5) {
                            case 0: partial0 += k9sum; break;
                            case 1: partial1 += k9sum; break;
                            case 2: partial2 += k9sum; break;
                            case 3: partial3 += k9sum; break;
                            default: partial4 += k9sum; break;
                        }
                    }
                }
                float sum01 = partial0 + partial1;
                float sum23 = partial2 + partial3;
                float sum04 = (sum01 + sum23) + partial4;
                float sum = u2f(bias[oc]) + sum04;
                feature_write(output_base+(oy*ow + ox)*co + oc, f2u(clamp01(sum)));
            }
        }
    }
}

// V17 selectively accelerates only s10/s11.  Both layers have the same
// 64x64x32 -> 64x64x32 shape and each weight set is one physical ROM bank.
// Keeping this reader local avoids the all-layer, two-read mux that made the
// V15/V16 all-layer PE2 design exceed the device LUT capacity.
static ap_uint<288> early_weight_read9(ap_uint<1> layer, int index) {
#pragma HLS INLINE
    return layer == 0 ? W_S10_BANK0[index] : W_S11_BANK0[index];
}

static void conv3x3_early_pe2(ap_uint<1> layer, const ap_uint<32> *bias) {
    int loaded_to = -1;
    EARLY_ROW: for (int oy = 0; oy < 64; ++oy) {
        int need_to = oy + 1;
        EARLY_LOAD_ROWS: while (loaded_to < need_to) {
            ++loaded_to;
            if (loaded_to < 64) {
                EARLY_LOAD_X: for (int x = 0; x < 64; ++x) {
                    EARLY_LOAD_C: for (int c = 0; c < 32; ++c) {
#pragma HLS PIPELINE II=1
                        float v = u2f(feature_read((loaded_to*64+x)*32+c));
                        linebuf[loaded_to % 3][0][x*32+c] = v;
                        linebuf[loaded_to % 3][1][x*32+c] = v;
                        linebuf[loaded_to % 3][2][x*32+c] = v;
                    }
                }
            }
        }
        EARLY_X: for (int ox = 0; ox < 64; ++ox) {
            EARLY_PAIR: for (int oc = 0; oc < 32; oc += 2) {
                float p00=0, p01=0, p02=0, p03=0, p04=0;
                float p10=0, p11=0, p12=0, p13=0, p14=0;
                EARLY_IC: for (int ic = 0; ic < 32; ++ic) {
#pragma HLS PIPELINE II=1
                    ap_uint<288> ww0 = early_weight_read9(layer, oc*32+ic);
                    ap_uint<288> ww1 = early_weight_read9(layer, (oc+1)*32+ic);
                    float q0[9], q1[9];
#pragma HLS ARRAY_PARTITION variable=q0 complete dim=1
#pragma HLS ARRAY_PARTITION variable=q1 complete dim=1
                    EARLY_K9: for (int k=0; k<9; ++k) {
#pragma HLS UNROLL
                        int ky=k/3, kx=k%3;
                        int iy=oy+ky-1, ix=ox+kx-1;
                        float a=(iy<0 || iy>=64 || ix<0 || ix>=64) ? 0.0f : linebuf[iy%3][kx][ix*32+ic];
                        q0[k]=a*u2f(ww0.range(k*32+31,k*32));
                        q1[k]=a*u2f(ww1.range(k*32+31,k*32));
                    }
                    float s0=((q0[0]+q0[1])+(q0[2]+q0[3]))+((q0[4]+q0[5])+(q0[6]+q0[7]))+q0[8];
                    float s1=((q1[0]+q1[1])+(q1[2]+q1[3]))+((q1[4]+q1[5])+(q1[6]+q1[7]))+q1[8];
                    switch(ic%5) {
                        case 0:p00+=s0;p10+=s1;break; case 1:p01+=s0;p11+=s1;break;
                        case 2:p02+=s0;p12+=s1;break; case 3:p03+=s0;p13+=s1;break;
                        default:p04+=s0;p14+=s1;break;
                    }
                }
                float r0=u2f(bias[oc])+(((p00+p01)+(p02+p03))+p04);
                float r1=u2f(bias[oc+1])+(((p10+p11)+(p12+p13))+p14);
                int out=(oy*64+ox)*32+oc;
                feature_write(out,f2u(clamp01(r0)));
                feature_write(out+1,f2u(clamp01(r1)));
            }
        }
    }
}

void tiny_barcode_fp32_hls(hls::stream<ap_uint<8> > &input_stream, ap_uint<32> &logit0_bits,
                           ap_uint<32> &logit1_bits, ap_uint<1> &class_id,
                           ap_uint<32> &dbg_stem, ap_uint<32> &dbg_s10, ap_uint<32> &dbg_s11,
                           ap_uint<32> &dbg_s20, ap_uint<32> &dbg_s21, ap_uint<32> &dbg_s22,
                           ap_uint<32> &dbg_s30, ap_uint<32> &dbg_s31, ap_uint<32> &dbg_head) {
#pragma HLS INTERFACE axis port=input_stream
#pragma HLS INTERFACE ap_none port=logit0_bits
#pragma HLS INTERFACE ap_none port=logit1_bits
#pragma HLS INTERFACE ap_none port=class_id
#pragma HLS INTERFACE ap_none port=dbg_stem
#pragma HLS INTERFACE ap_none port=dbg_s10
#pragma HLS INTERFACE ap_none port=dbg_s11
#pragma HLS INTERFACE ap_none port=dbg_s20
#pragma HLS INTERFACE ap_none port=dbg_s21
#pragma HLS INTERFACE ap_none port=dbg_s22
#pragma HLS INTERFACE ap_none port=dbg_s30
#pragma HLS INTERFACE ap_none port=dbg_s31
#pragma HLS INTERFACE ap_none port=dbg_head
#pragma HLS INTERFACE ap_ctrl_hs port=return
#pragma HLS RESOURCE variable=feature_mem core=RAM_2P_BRAM
#pragma HLS RESOURCE variable=input_mem core=RAM_1P_LUTRAM
#pragma HLS RESOURCE variable=B_STEM core=ROM_1P_LUTRAM
#pragma HLS RESOURCE variable=B_S10 core=ROM_1P_LUTRAM
#pragma HLS RESOURCE variable=B_S11 core=ROM_1P_LUTRAM
#pragma HLS RESOURCE variable=B_S20 core=ROM_1P_LUTRAM
#pragma HLS RESOURCE variable=B_S21 core=ROM_1P_LUTRAM
#pragma HLS RESOURCE variable=B_S22 core=ROM_1P_LUTRAM
#pragma HLS RESOURCE variable=B_S30 core=ROM_1P_LUTRAM
#pragma HLS RESOURCE variable=B_S31 core=ROM_1P_LUTRAM
#pragma HLS RESOURCE variable=W_HEAD core=ROM_1P_LUTRAM
#pragma HLS ARRAY_PARTITION variable=linebuf complete dim=1
#pragma HLS ARRAY_PARTITION variable=linebuf complete dim=2
#pragma HLS RESOURCE variable=linebuf core=RAM_2P_LUTRAM
    LOAD_INPUT: for (int i = 0; i < 16384; ++i) {
#pragma HLS PIPELINE II=1
        input_mem[i] = input_stream.read();
    }
    conv3x3_inplace(128,128,1,32,2,0,0,true,0,B_STEM);
    dbg_stem=feature_probe9();
    conv3x3_early_pe2(0,B_S10);
    dbg_s10=feature_probe9();
    conv3x3_early_pe2(1,B_S11);
    dbg_s11=feature_probe9();
    conv3x3_inplace(64,64,32,64,2,0,0,false,3,B_S20);
    dbg_s20=feature_probe9();
    conv3x3_inplace(32,32,64,64,1,0,0,false,4,B_S21);
    dbg_s21=feature_probe9();
    conv3x3_inplace(32,32,64,64,1,0,0,false,5,B_S22);
    dbg_s22=feature_probe9();

    // Accumulate the classifier directly in the exact flattened-feature order.
    // This removes the gap2/feat scratch RAMs and their RTL read-latency path.
    float head0 = u2f(B_HEAD[0]);
    float head1 = u2f(B_HEAD[1]);
    HEAD_GAP2: for(int c=0;c<64;c++) {
        float s=0;
        for(int p=0;p<1024;p++) s += u2f(feature_read(p*64+c));
        float v=s/1024.0f;
        head0 += v*u2f(fp32_weight_read(8,c));
        head1 += v*u2f(fp32_weight_read(8,704+c));
    }
    conv3x3_inplace(32,32,64,128,2,0,0,false,6,B_S30);
    dbg_s30=feature_probe9();
    conv3x3_inplace(16,16,128,128,1,0,0,false,7,B_S31);
    dbg_s31=feature_probe9();

    HEAD_GAP1: for(int c=0;c<128;c++) {
        float s=0;
        for(int p=0;p<256;p++) s += u2f(feature_read(p*128+c));
        float v=s/256.0f;
        head0 += v*u2f(fp32_weight_read(8,64+c));
        head1 += v*u2f(fp32_weight_read(8,704+64+c));
    }
    // PyTorch flatten order is channel first, then the four 2x2 spatial bins.
    HEAD_SPATIAL: for(int c=0;c<128;c++) for(int by=0;by<2;by++) for(int bx=0;bx<2;bx++) {
        float s=0;
        for(int y=0;y<8;y++) for(int x=0;x<8;x++)
            s += u2f(feature_read((((by*8+y)*16+(bx*8+x))*128)+c));
        float v=s/64.0f;
        int q=by*2+bx;
        int fi=192+c*4+q;
        head0 += v*u2f(fp32_weight_read(8,fi));
        head1 += v*u2f(fp32_weight_read(8,704+fi));
    }
    dbg_head=f2u(head0);
    logit0_bits=f2u(head0); logit1_bits=f2u(head1); class_id=(head1>=head0);
}
