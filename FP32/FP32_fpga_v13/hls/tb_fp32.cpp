#include "tiny_barcode_fp32_hls.hpp"
#include <cmath>
#include <cstdio>
#include <fstream>

static float bits_to_float(ap_uint<32> x){ union{unsigned u;float f;}v;v.u=x.to_uint();return v.f; }
int main(int argc, char **argv){
    if(argc != 3){std::fprintf(stderr,"usage: csim input_u8.bin expected.bin\n");return 2;}
    std::ifstream fi(argv[1],std::ios::binary), fe(argv[2],std::ios::binary);
    if(!fi||!fe){std::fprintf(stderr,"missing HLS testdata: %s / %s\n",argv[1],argv[2]);return 2;}
    hls::stream<ap_uint<8> > s; for(int i=0;i<16384;i++){unsigned char b;fi.read((char*)&b,1);s.write(b);}
    float expected[2];fe.read((char*)expected,sizeof(expected)); ap_uint<32> l0,l1,d[9];ap_uint<1> cls;
    tiny_barcode_fp32_hls(s,l0,l1,cls,d[0],d[1],d[2],d[3],d[4],d[5],d[6],d[7],d[8]); float a=bits_to_float(l0),b=bits_to_float(l1);
    std::ofstream probes("hls_probe_golden.txt");
    const char *names[9]={"stem","s10","s11","s20","s21","s22","s30","s31","head_logit0"};
    for(int i=0;i<9;i++){probes<<names[i]<<" "<<std::hex<<d[i].to_uint()<<"\n";}
    std::printf("HLS logits=(%.9f, %.9f), expected=(%.9f, %.9f)\n",a,b,expected[0],expected[1]);
    if(std::fabs(a-expected[0])>2e-3f||std::fabs(b-expected[1])>2e-3f)return 1;
    std::puts("[COMPARE PASS] FP32 HLS matches PyTorch golden");return 0;
}
