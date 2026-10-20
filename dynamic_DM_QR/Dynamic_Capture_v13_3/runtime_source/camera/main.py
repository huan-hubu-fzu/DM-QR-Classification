"""Live preview with one FPGA transaction per accepted SPACE key press."""
import queue
import threading
import time
from datetime import datetime
import cv2
from camera.acquisition.capture import open_camera
from camera.config import RESULTS,FRAME_BUFFER_SIZE,MAX_FRAME_ATTEMPTS
from camera.runtime.startup import await_ready
from camera.runtime.pipeline_fpga import worker
from camera.ui.display import dashboard
from camera.acquisition.frame_quality import BestFrameWindow

def main():
    session=RESULTS/'camera'/datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    session.mkdir(parents=True)
    print('Session:',session,flush=True)
    requests,replies=queue.Queue(maxsize=1),queue.Queue()
    stopped=threading.Event()
    thread=threading.Thread(target=worker,args=(requests,replies,stopped,session))
    thread.start()
    cap=None; pending=failed=False
    last=shown=None; seq=0
    selector=BestFrameWindow(FRAME_BUFFER_SIZE)
    quality={'label':'MEASURING CAMERA','sharpness':0,'clipped_ratio':0,'dark_ratio':0}
    title='Dynamic Capture v12 - FPGA multiview long-range search'
    try:
        elapsed=await_ready(replies,thread)
        (session/'startup_seconds.txt').write_text(str(elapsed),encoding='ascii')
        cap=open_camera()
        cv2.namedWindow(title,cv2.WINDOW_NORMAL); cv2.resizeWindow(title,1130,700)
        status='READY - press SPACE once'
        while True:
            ok,frame=cap.read(); now=time.perf_counter()
            if not ok: raise RuntimeError('Camera capture failed')
            seq+=1
            quality=selector.push(seq,frame,now)
            while not replies.empty():
                kind,data=replies.get_nowait()
                if kind=='error':
                    failed=True; pending=False; last=shown=None
                    status='ERROR - see python_error.txt'; print(data,flush=True)
                elif kind=='preview':
                    cv2.imshow('Completed detection - source frame',data)
                elif kind=='result':
                    last,shown=data
                    if shown is not None:
                        cv2.imshow('Localized ROI - completed test',shown)
                    else:
                        try: cv2.destroyWindow('Localized ROI - completed test')
                        except cv2.error: pass
                    print(f"Saved capture {last['frame_id']}: {last['prediction']}",flush=True)
                elif kind=='scan':
                    pending=False; status='READY - press SPACE once'
                elif kind=='attempt':
                    status=data
            key=cv2.waitKey(1)&255
            if key==32 and not failed and not pending:
                requests.put(selector.ranked(MAX_FRAME_ATTEMPTS))
                pending=True; status='FPGA SEARCHING + CLASSIFYING'
            cv2.imshow(title,dashboard(frame,status,last,shown,now,quality))
            if key in (27,ord('q')) or cv2.getWindowProperty(title,cv2.WND_PROP_VISIBLE)<1: break
    finally:
        stopped.set()
        if cap is not None: cap.release()
        cv2.destroyAllWindows()
        thread.join()
if __name__=='__main__': main()
