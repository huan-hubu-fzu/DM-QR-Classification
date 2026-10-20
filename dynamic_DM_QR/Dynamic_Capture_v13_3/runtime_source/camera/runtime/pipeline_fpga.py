"""Full-frame FPGA localization and INT8+BNN classification worker."""
import queue
import time
import traceback
import cv2
from camera.fpga.transport import JtagTransport
from camera.fpga.preprocessing import encode_full_frame_rgb
from camera.fpga.scan_views import make_scan_plan,map_box_to_frame
from camera.storage.storage import save
from camera.config import GENERIC_MIN_LOGIT_MARGIN

def _strong_result(result):
    if result['prediction']=='NONE': return False
    if result['locator_source'] in ('qr_three_finders','dm_l_border'): return True
    return abs(result['logit0']-result['logit1']) >= GENERIC_MIN_LOGIT_MARGIN

def worker(requests,replies,stopped,session):
    link=JtagTransport(session); event=0
    try:
        link.start(stopped); replies.put(('ready',None))
        while not stopped.is_set():
            try: candidates=requests.get(timeout=.1)
            except queue.Empty: continue
            request_started=time.perf_counter(); attempted=[]
            best_rejected=None;result=None;scan_load_ms=0;scan_jtag_ms=0
            for frame_attempt,(seq,frame,captured,frame_quality) in enumerate(candidates,1):
                views=make_scan_plan(frame.shape)
                for view_index,view in enumerate(views,1):
                    replies.put(('attempt',f'FPGA VIEW {view_index}/{len(views)} - {view.name}'))
                    event+=1;t=time.perf_counter()
                    # Crops are a fixed scan grid. They contain no PC-side detector decision.
                    view_frame=view.crop(frame)
                    words=encode_full_frame_rgb(cv2.cvtColor(view_frame,cv2.COLOR_BGR2RGB))
                    preprocess_ms=(time.perf_counter()-t)*1000
                    candidate=link.infer(event,words,stopped)
                    scan_load_ms+=candidate['load_ms'];scan_jtag_ms+=candidate['e2e_ms']
                    candidate['scan_view']=view.metadata()
                    candidate['fpga_box_in_view_128']=candidate['fpga_box_128']
                    candidate['fpga_box_128']=map_box_to_frame(candidate['fpga_box_128'],view,frame.shape)
                    candidate['accepted']=_strong_result(candidate)
                    attempted.append({'camera_frame':seq,'view':view.name,'scale':view.scale,
                                      'prediction':candidate['prediction'],
                                      'locator_source':candidate['locator_source'],
                                      'locator_score':candidate['locator_score'],
                                      'logit_margin':abs(candidate['logit0']-candidate['logit1']),
                                      'accepted':candidate['accepted']})
                    if candidate['prediction']!='NONE':
                        margin=abs(candidate['logit0']-candidate['logit1'])
                        if best_rejected is None or margin>best_rejected[0]:
                            best_rejected=(margin,candidate)
                    if candidate['accepted']:
                        result=candidate
                        break
                if result is not None: break
            if result is None:
                result = best_rejected[1] if best_rejected else candidate
                result.update(prediction='NONE',logit0=0.0,logit1=0.0,core_ms=0.0)
            result.update(camera_frame=seq,frame_quality=frame_quality,
                preprocess_ms=preprocess_ms,total_ms=(time.perf_counter()-request_started)*1000,
                captured_at=captured,localization_engine='FPGA_V12_MULTIVIEW_V11_RTL',
                attempted_frames=attempted,attempt_count=len(attempted),
                scan_load_ms=scan_load_ms,scan_jtag_ms=scan_jtag_ms)
            annotated=frame.copy(); crop=None
            result['roi_valid']=False
            if result['prediction']!='NONE':
                x0,y0,x1,y1=result['fpga_box_128']
                result['points']=[[x0,y0],[x1,y0],[x1,y1],[x0,y1]]
                cv2.rectangle(annotated,(x0,y0),(x1,y1),(0,220,0),2)
                crop=frame[y0:y1+1,x0:x1+1].copy()
                if crop.size==0: raise RuntimeError('Invalid FPGA ROI coordinates')
                result['roi_valid']=True
            replies.put(('preview',annotated))
            save(session,result,frame,crop)
            replies.put(('result',(result,crop)))
            replies.put(('scan','done'))
    except Exception as exc:
        if not stopped.is_set():
            (session/'python_error.txt').write_text(traceback.format_exc(),encoding='utf-8')
            replies.put(('error',str(exc)))
    finally: link.close()
