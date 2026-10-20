"""One accepted key press -> one saved capture -> gate -> at most one FPGA call."""
import json
import queue
import time
import traceback
import cv2
from detection import locate
from preprocessing import encode_rgb
from transport import JtagTransport

def worker(requests,replies,stopped,session):
    link = JtagTransport(session)
    try:
        link.start(stopped)
        replies.put(('ready',None))
        with (session/'predictions.jsonl').open('w',encoding='utf-8') as log:
            while not stopped.is_set():
                try:
                    seq,crop,captured = requests.get(timeout=0.1)
                except queue.Empty:
                    continue
                start = time.perf_counter()
                aligned,reason,detection = locate(crop)
                detect_ms = (time.perf_counter()-start)*1000
                result = dict(frame_id=seq,prediction='None',reason=reason,
                    detector_format=detection['detector_format'], detection=detection,
                    presence_confirmed=detection['presence_confirmed'],
                    core_ms=None,load_ms=None,e2e_ms=None,
                    detect_ms=detect_ms,preprocess_ms=0.0,fpga_ran=False)
                shown = crop
                if aligned is not None:
                    p = time.perf_counter()
                    words = encode_rgb(cv2.cvtColor(aligned,cv2.COLOR_BGR2RGB))
                    result['preprocess_ms']=(time.perf_counter()-p)*1000
                    result.update(link.infer(seq,words,stopped))
                    result['fpga_ran']=True
                    shown = aligned
                elif reason == 'multiple_codes':
                    result['prediction']='MULTIPLE'
                result['total_ms']=(time.perf_counter()-captured)*1000
                result['captured_at']=captured
                result['roi_file']=f'images/{seq:06d}_roi.png'
                result['input_file']=f'images/{seq:06d}_input.png' if aligned is not None else None
                if not cv2.imwrite(str(session/result['roi_file']),crop):
                    raise RuntimeError('Cannot save capture')
                if aligned is not None and not cv2.imwrite(str(session/result['input_file']),aligned):
                    raise RuntimeError('Cannot save classifier input')
                log.write(json.dumps(result)+'\n')
                log.flush()
                replies.put(('result',(result,shown)))
    except Exception as exc:
        if not stopped.is_set():
            (session/'python_error.txt').write_text(traceback.format_exc(),encoding='utf-8')
            replies.put(('error',str(exc)))
    finally:
        link.close()
