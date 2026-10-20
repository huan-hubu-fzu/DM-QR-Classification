"""Read-only saved-image replay. Does not call FPGA or calculate classification accuracy."""
import sys
import json
from pathlib import Path
import cv2
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'camera_app'))
from detection import locate

def replay(source):
    rows=[]
    for log in sorted(source.glob('*/predictions.jsonl')):
        for line in log.read_text(encoding='utf-8').splitlines():
            old=json.loads(line)
            path=log.parent/old['roi_file']
            crop=cv2.imread(str(path))
            if crop is None: raise RuntimeError(str(path))
            image,reason,meta=locate(crop)
            rows.append(dict(file=str(path),old=old['prediction'],
                will_run_fpga=image is not None,reason=reason,
                presence_confirmed=meta['presence_confirmed']))
    return rows

if __name__=='__main__':
    source=ROOT/'results/camera'
    if len(sys.argv)>1: source=Path(sys.argv[1])
    print(json.dumps(replay(source),ensure_ascii=False,indent=2))
