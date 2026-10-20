"""Camera/UI orchestration only; inference, drawing and keys live in separate modules."""
import queue
import threading
import time
from datetime import datetime
import cv2
from capture import open_camera
from config import RESULTS
from localization import fixed_roi
from display import dashboard
from keyboard import Edge, space_state
from pipeline import worker
from startup import await_ready

def main():
    session=RESULTS/'camera'/datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    (session/'images').mkdir(parents=True)
    print('Session:',session,flush=True)
    cap=None
    requests,replies=queue.Queue(maxsize=1),queue.Queue()
    stopped=threading.Event()
    thread=threading.Thread(target=worker,args=(requests,replies,stopped,session))
    thread.start()
    ready=pending=failed=False
    last=shown=None
    seq=0
    edge=Edge()
    status='READY - press SPACE'
    title='V26.4 SPACE - SINGLE TEST'
    try:
        elapsed=await_ready(replies,thread)
        (session/'startup_seconds.txt').write_text(f'{elapsed:.3f}\n',encoding='ascii')
        cap=open_camera()
        ready=True
        cv2.namedWindow(title,cv2.WINDOW_NORMAL)
        cv2.resizeWindow(title,1130,700)
        while True:
            ok,frame=cap.read()
            captured=time.perf_counter()
            if not ok: raise RuntimeError('Camera capture failed')
            seq+=1
            rect,crop=fixed_roi(frame)
            while not replies.empty():
                kind,data=replies.get_nowait()
                if kind=='ready':
                    ready=True
                    status='READY - press SPACE'
                elif kind=='error':
                    failed=True
                    pending=False
                    last=shown=None
                    status='ERROR - see python_error.txt'
                    print(data,flush=True)
                else:
                    pending=False
                    last,shown=data
                    status='DONE - press SPACE for next test'
                    print(last,flush=True)
            down,focused=space_state(title)
            if edge.update(down,focused,ready and not pending and not failed):
                requests.put((seq,crop,captured))
                pending=True
                last=shown=None
                status='PROCESSING - please wait'
            cv2.imshow(title,dashboard(frame,rect,status,last,shown))
            key=cv2.waitKey(1)&255
            if key in (27,ord('q')) or cv2.getWindowProperty(title,cv2.WND_PROP_VISIBLE)<1:
                break
    finally:
        stopped.set()
        if cap is not None:
            cap.release()
        cv2.destroyAllWindows()
        thread.join()

if __name__=='__main__':
    main()
