from __future__ import annotations
import torch, math, textwrap
from pathlib import Path
import numpy as np


import argparse

def parse_args():
    ap = argparse.ArgumentParser(description='Export tiny_barcode INT8+BNN checkpoint to C++ header')
    ap.add_argument('--checkpoint', default='model/best_bnn_qat.pth')
    ap.add_argument('--out', default='generated/tiny_barcode_native_params.h')
    return ap.parse_args()

_args = parse_args()
PTH = Path(_args.checkpoint)
OUT = Path(_args.out)
OUT.parent.mkdir(parents=True, exist_ok=True)
ckpt = torch.load(PTH, map_location='cpu', weights_only=False)
sd = ckpt['model_state_dict'] if 'model_state_dict' in ckpt else ckpt

def t(name):
    return sd[name].detach().cpu().float().numpy()

def scalar(name):
    return float(t(name).reshape(-1)[0])

INPUT_H=128; INPUT_W=128
INPUT_SCALE = scalar('input_quant.fake_quant.scale')
Q8_SCALE = scalar('stem.post_quant.scale')
HEAD_FEAT_SCALE = scalar('head.feat_quant.scale')
HEAD_NORM_SCALE = scalar('head.norm_quant.scale')
HEAD_FEATURES = int(sd['head.fc.weight'].shape[1])

EPS=1e-5

def fold_conv_bn(prefix):
    W=t(f'{prefix}.conv_bn.conv.weight')
    gamma=t(f'{prefix}.conv_bn.bn.weight')
    beta=t(f'{prefix}.conv_bn.bn.bias')
    mean=t(f'{prefix}.conv_bn.bn.running_mean')
    var=t(f'{prefix}.conv_bn.bn.running_var')
    invstd = 1.0/np.sqrt(var+EPS)
    mul = gamma*invstd
    Wf = W * mul[:,None,None,None]
    bf = beta - mean*mul
    return Wf.astype(np.float32), bf.astype(np.float32)

def quant_per_oc_s8(Wf):
    out_c = Wf.shape[0]
    flat = Wf.reshape(out_c,-1)
    scales = np.max(np.abs(flat), axis=1)/127.0
    scales = np.where(scales==0, 1.0, scales).astype(np.float32)
    q = np.round(flat / scales[:,None]).clip(-127,127).astype(np.int8).reshape(Wf.shape)
    return q, scales

def pack_bits_oihw(W):
    # W float OIHW; pack sign bit +1 as 1, -1 as 0; layout [oc][ky][kx][cword]
    oc, ic, kh, kw = W.shape
    cwords=(ic+63)//64
    arr=np.zeros((oc, kh, kw, cwords), dtype=np.uint64)
    for o in range(oc):
      for ky in range(kh):
        for kx in range(kw):
          for i in range(ic):
            if W[o,i,ky,kx] >= 0:
              arr[o,ky,kx,i//64] |= np.uint64(1) << np.uint64(i%64)
    return arr.reshape(-1)

def bnn_params(prefix, use_alpha=True):
    W=t(f'{prefix}.conv_bn.conv.weight')
    gamma=t(f'{prefix}.conv_bn.bn.weight')
    beta=t(f'{prefix}.conv_bn.bn.bias')
    mean=t(f'{prefix}.conv_bn.bn.running_mean')
    var=t(f'{prefix}.conv_bn.bn.running_var')
    invstd=1.0/np.sqrt(var+EPS)
    alpha=np.mean(np.abs(W.reshape(W.shape[0], -1)), axis=1).astype(np.float32) if use_alpha else np.ones(W.shape[0], np.float32)
    bn_mul=(alpha*gamma*invstd).astype(np.float32)
    bn_add=(beta - mean*gamma*invstd).astype(np.float32)
    return pack_bits_oihw(W), bn_mul, bn_add

def pre_threshold(prefix, scale=Q8_SCALE):
    beta=t(f'{prefix}.pre_quant.beta').reshape(-1)
    return np.ceil(beta/scale).clip(0,255).astype(np.int32)

def quant_fc():
    W=t('head.fc.weight')
    out_c=W.shape[0]
    scales=np.max(np.abs(W),axis=1)/127.0
    scales=np.where(scales==0,1.0,scales).astype(np.float32)
    q=np.round(W/scales[:,None]).clip(-127,127).astype(np.int8)
    bias=t('head.fc.bias').astype(np.float32)
    return q,scales,bias

# int8 conv arrays
conv_prefixes = {
    'stem':'stem',
    'stage1_0':'stage1.0',
    'stage1_1':'stage1.1',
    'stage2_0':'stage2.0',
    'stage3_0':'stage3.0',
}
conv_data={}
for outname,prefix in conv_prefixes.items():
    Wf,b=fold_conv_bn(prefix)
    q,s=quant_per_oc_s8(Wf)
    conv_data[outname]=(q,s,b)

# bnn arrays
stage2_1_bits, stage2_1_bn_mul, stage2_1_bn_add = bnn_params('stage2.1')
stage2_2_bits, stage2_2_bn_mul, stage2_2_bn_add = bnn_params('stage2.2')
stage3_1_bits, stage3_1_bn_mul, stage3_1_bn_add = bnn_params('stage3.1')
# thresholds
stage2_1_pre_u8_threshold=pre_threshold('stage2.1')
stage2_2_pre_u8_threshold=pre_threshold('stage2.2')
stage3_1_pre_u8_threshold=pre_threshold('stage3.1')

def q_from_dot(dot, mul, add, out_scale):
    real=mul*dot+add
    q=np.rint(real/out_scale)  # numpy bankers ties but ties unlikely
    return int(np.clip(q,0,255))

def dot_threshold_from_prev(prev_mul, prev_add, next_pre_thr, out_scale, in_c):
    # dot range for full 3x3; including all integers is safe. C++ dot may step by 2.
    maxd=9*in_c
    th=np.zeros_like(next_pre_thr,dtype=np.int32)
    direction=np.ones_like(next_pre_thr,dtype=np.int32)
    for oc in range(len(next_pre_thr)):
        mul=float(prev_mul[oc]); add=float(prev_add[oc]); target=int(next_pre_thr[oc])
        vals=[]
        for d in range(-maxd, maxd+1):
            if q_from_dot(d,mul,add,out_scale) >= target:
                vals.append(d)
        if mul>=0:
            direction[oc]=1
            th[oc]=min(vals) if vals else maxd+1
        else:
            direction[oc]=-1
            th[oc]=max(vals) if vals else -maxd-1
    return th,direction

stage2_1_to_stage2_2_dot_threshold, stage2_1_to_stage2_2_direction = dot_threshold_from_prev(stage2_1_bn_mul, stage2_1_bn_add, stage2_2_pre_u8_threshold, Q8_SCALE, 64)

# FC
head_fc_w_i8, head_fc_w_scale, head_fc_bias = quant_fc()

# Format C++ arrays
def fmt_numbers(arr, kind='int', per_line=16):
    a=np.array(arr).reshape(-1)
    parts=[]
    for x in a:
        if kind=='float':
            parts.append(f'{float(x):.9g}f')
        elif kind=='uint64':
            parts.append(f'UINT64_C({int(x)})')
        else:
            parts.append(str(int(x)))
    lines=[]
    for i in range(0,len(parts),per_line):
        lines.append('    '+', '.join(parts[i:i+per_line]))
    return ',\n'.join(lines)

def arr_decl(ctype, name, arr, kind='int'):
    n=np.array(arr).size
    return f'alignas(64) static constexpr {ctype} {name}[{n}] = {{\n{fmt_numbers(arr, kind)}\n}};\n'

lines=[]
lines.append('#pragma once')
lines.append('#include <cstdint>')
lines.append('')
lines.append('// Auto-generated from a Path-A best_bnn_qat.pth by tools/export_params_from_pth.py')
lines.append('// Model: tiny_barcode INT8 + W1A1 mid_only Path-A early downsample')
lines.append('// Expected native schedule: stem s2, stage1.0 s2, stage1.1 s1, stage2.0 s1, stage3.0 s2')
lines.append('namespace tiny_barcode_native_v1 {')
lines.append(f'static constexpr int INPUT_H = {INPUT_H};')
lines.append(f'static constexpr int INPUT_W = {INPUT_W};')
lines.append(f'static constexpr int HEAD_FEATURES = {HEAD_FEATURES};')
lines.append(f'static constexpr float INPUT_SCALE = {INPUT_SCALE:.9g}f;')
lines.append(f'static constexpr float Q8_SCALE = {Q8_SCALE:.9g}f;')
lines.append(f'static constexpr float HEAD_FEAT_SCALE = {HEAD_FEAT_SCALE:.9g}f;')
lines.append(f'static constexpr float HEAD_NORM_SCALE = {HEAD_NORM_SCALE:.9g}f;')
lines.append(f'static constexpr float stage2_2_post_scale = {scalar("stage2.2.post_quant.scale"):.9g}f;')
lines.append(f'static constexpr float stage3_1_post_scale = {scalar("stage3.1.post_quant.scale"):.9g}f;')
lines.append('')
for name,(q,s,b) in conv_data.items():
    lines.append(arr_decl('int8_t', f'{name}_w_i8', q, 'int'))
    lines.append(arr_decl('float', f'{name}_w_scale', s, 'float'))
    lines.append(arr_decl('float', f'{name}_bias', b, 'float'))
lines.append(arr_decl('uint64_t', 'stage2_1_w_bits', stage2_1_bits, 'uint64'))
# stage2_1 bn arrays not consumed directly except thresholds, but export for audit.
lines.append(arr_decl('float', 'stage2_1_bn_mul_audit', stage2_1_bn_mul, 'float'))
lines.append(arr_decl('float', 'stage2_1_bn_add_audit', stage2_1_bn_add, 'float'))
lines.append(arr_decl('int32_t', 'stage2_1_pre_u8_threshold', stage2_1_pre_u8_threshold, 'int'))
lines.append(arr_decl('int32_t', 'stage2_1_to_stage2_2_dot_threshold', stage2_1_to_stage2_2_dot_threshold, 'int'))
lines.append(arr_decl('int32_t', 'stage2_1_to_stage2_2_direction', stage2_1_to_stage2_2_direction, 'int'))
lines.append(arr_decl('uint64_t', 'stage2_2_w_bits', stage2_2_bits, 'uint64'))
lines.append(arr_decl('float', 'stage2_2_bn_mul', stage2_2_bn_mul, 'float'))
lines.append(arr_decl('float', 'stage2_2_bn_add', stage2_2_bn_add, 'float'))
lines.append(arr_decl('uint64_t', 'stage3_1_w_bits', stage3_1_bits, 'uint64'))
lines.append(arr_decl('float', 'stage3_1_bn_mul', stage3_1_bn_mul, 'float'))
lines.append(arr_decl('float', 'stage3_1_bn_add', stage3_1_bn_add, 'float'))
lines.append(arr_decl('int32_t', 'stage3_1_pre_u8_threshold', stage3_1_pre_u8_threshold, 'int'))
# head
lines.append(arr_decl('float', 'head_norm_weight', t('head.norm.weight'), 'float'))
lines.append(arr_decl('float', 'head_norm_bias', t('head.norm.bias'), 'float'))
lines.append(arr_decl('float', 'head_norm_running_mean', t('head.norm.running_mean'), 'float'))
lines.append(arr_decl('float', 'head_norm_running_var', t('head.norm.running_var'), 'float'))
lines.append(arr_decl('int8_t', 'head_fc_w_i8', head_fc_w_i8, 'int'))
lines.append(arr_decl('float', 'head_fc_w_scale', head_fc_w_scale, 'float'))
lines.append(arr_decl('float', 'head_fc_bias', head_fc_bias, 'float'))
lines.append('} // namespace tiny_barcode_native_v1')
OUT.write_text('\n'.join(lines), encoding='utf-8')
print('wrote', OUT, 'size', OUT.stat().st_size)
print('stage2_1 thresholds unique', np.unique(stage2_1_pre_u8_threshold)[:10], 'to s22 dot', stage2_1_to_stage2_2_dot_threshold[:8], stage2_1_to_stage2_2_direction[:8])
