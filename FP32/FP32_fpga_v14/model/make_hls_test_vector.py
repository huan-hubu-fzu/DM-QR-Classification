from __future__ import annotations
import struct
import sys
from pathlib import Path
import numpy as np
import torch
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT.parents[1]/"tiny_barcode"/"FP32"
sys.path.insert(0,str(SRC.parent))
from FP32.models.tiny_barcode_fp32_teacher import create_tiny_barcode_fp32_teacher

def main():
    image=sorted((ROOT/"01_test_images/DM/batch").glob("*"))[0]
    raw=np.asarray(Image.open(image).convert("L").resize((128,128),Image.Resampling.BILINEAR),dtype=np.uint8)
    x=torch.from_numpy(raw.astype(np.float32)/127.5-1.0)[None,None]
    ck=torch.load(SRC/"checkpoints/fp32_teacher/fp32_teacher/best_fp32_teacher.pth",map_location="cpu")
    c=ck["model_config"]
    m=create_tiny_barcode_fp32_teacher(variant="tiny",activation=c["activation"],dropout=c["dropout"],head_type=c["head_type"],pool_size=c["pool_size"],extra_blocks=c["extra_blocks"],head_bn=c["head_bn"],use_residual=c["use_residual"])
    m.load_state_dict(ck["model_state_dict"],strict=True); m.eval()
    with torch.no_grad(): y=m(x)[0].numpy()
    d=ROOT/"hls/testdata"; d.mkdir(parents=True,exist_ok=True)
    (d/"input_u8.bin").write_bytes(raw.tobytes())
    (d/"expected.bin").write_bytes(struct.pack("<2f",*y))
    print("HLS test vector:",image,"logits",y.tolist())
if __name__=="__main__": main()
