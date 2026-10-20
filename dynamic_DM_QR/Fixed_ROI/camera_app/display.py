import cv2
import numpy as np

def dashboard(frame,rect,status,last,crop):
    x,y,w,h = rect
    image=frame.copy()
    cv2.rectangle(image,(x,y),(x+w,y+h),(0,200,255),2)
    panel=np.zeros((700,490,3),dtype=np.uint8)
    lines=[status,'SPACE: one test (release before next)','Q / ESC: exit',
           'Result stays until next accepted SPACE']
    for i,line in enumerate(lines):
        cv2.putText(panel,line,(12,28+i*27),cv2.FONT_HERSHEY_SIMPLEX,0.5,(255,255,255),1)
    label='PRESS SPACE' if last is None else last['prediction']
    if status.startswith('PROCESSING'): label='PROCESSING'
    if status.startswith('ERROR'): label='STOPPED'
    scale=1.15 if len(label)>8 else 1.7
    cv2.putText(panel,label,(12,190),cv2.FONT_HERSHEY_SIMPLEX,scale,(0,220,255),3)
    if last:
        def ms(key):
            v=last.get(key)
            return 'N/A' if v is None else f'{v:.2f} ms'
        warning='FPGA class; presence UNVERIFIED' if last['fpga_ran'] and not last['presence_confirmed'] else 'None: no clear candidate' if last['prediction']=='None' else 'Single code confirmed' if last['presence_confirmed'] else 'Check capture'
        cv2.putText(panel,warning,(12,214),cv2.FONT_HERSHEY_SIMPLEX,0.48,(0,180,255),1)
        info=[f"Frame {last['frame_id']} | {last['reason']}",
              'FPGA core: '+ms('core_ms'),'JTAG load: '+ms('load_ms'),
              'JTAG total: '+ms('e2e_ms'),'Detection: '+ms('detect_ms'),
              'Capture-to-result: '+ms('total_ms')]
        for i,line in enumerate(info):
            cv2.putText(panel,line,(12,244+i*25),cv2.FONT_HERSHEY_SIMPLEX,0.46,(245,245,245),1)
        panel[405:693,12:300]=cv2.resize(crop,(288,288))
    canvas=np.zeros((max(700,image.shape[0]),image.shape[1]+490,3),dtype=np.uint8)
    canvas[:image.shape[0],:image.shape[1]]=image
    canvas[:700,image.shape[1]:]=panel
    return canvas
