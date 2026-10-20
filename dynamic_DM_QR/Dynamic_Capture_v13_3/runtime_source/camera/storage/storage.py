"""Capture evidence and FPGA result under the same event id."""
import json
from datetime import datetime
import cv2
def save(session,result,frame,crop):
    event=f"{result['frame_id']:08d}"
    folder=session/'captures'/event
    folder.mkdir(parents=True,exist_ok=False)
    for name,image in (('frame.png',frame),('input.png',crop)):
        if image is None: continue
        if not cv2.imwrite(str(folder/name),image):
            raise RuntimeError('Failed to save '+str(folder/name))
    result.update(saved_at=datetime.now().isoformat(),
        frame_file=str((folder/'frame.png').relative_to(session)),
        input_file=str((folder/'input.png').relative_to(session)) if crop is not None else None)
    (folder/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    with (session/'predictions.jsonl').open('a',encoding='utf-8') as f:
        f.write(json.dumps(result,ensure_ascii=False)+'\n')
