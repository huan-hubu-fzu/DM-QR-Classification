import cv2
import numpy as np
def dashboard(frame,status,last,crop,now,quality=None):
    panel=np.zeros((700,490,3),np.uint8)
    lines=[status,'SPACE: one center-first multiview FPGA scan','Q / ESC: exit',
        'Result remains visible until the next SPACE']
    for i,text in enumerate(lines):
        cv2.putText(panel,text,(12,28+i*28),cv2.FONT_HERSHEY_SIMPLEX,.48,(245,245,245),1)
    if quality:
        color=(0,210,0) if quality['label']=='QUALITY OK' else (0,170,255)
        cv2.rectangle(panel,(6,125),(480,176),(20,20,20),-1)
        cv2.putText(panel,'FRAME: '+quality['label'],(12,145),cv2.FONT_HERSHEY_SIMPLEX,.52,color,1)
        detail=f"sharp {quality['sharpness']:.0f} | dark {quality['dark_ratio']*100:.0f}% | clip {quality['clipped_ratio']*100:.0f}%"
        cv2.putText(panel,detail,(12,168),cv2.FONT_HERSHEY_SIMPLEX,.45,color,1)
    label='WAITING' if last is None else last['prediction']
    if status.startswith('ERROR'): label='STOPPED'
    cv2.rectangle(panel,(6,188),(480,245),(0,0,0),-1)
    cv2.putText(panel,label,(12,230),cv2.FONT_HERSHEY_SIMPLEX,1.4,(0,220,255),3)
    if last:
        lines=[f"LAST capture {last['frame_id']} | age {now-last['captured_at']:.1f}s",
            f"Core {last['core_ms']:.2f}ms | JTAG {last['e2e_ms']}ms",
            f"Capture-to-result {last['total_ms']:.2f}ms",
            f"Scan views {last.get('attempt_count',1)} | scan JTAG {last.get('scan_jtag_ms',last['e2e_ms'])}ms",
            f"FPGA locator: {last.get('locator_source','none')} | score {last.get('locator_score',0)}",
            f"View: {last.get('scan_view',{}).get('name','full')} | zoom {last.get('scan_view',{}).get('scale',1):.2f}x",
            'Below: camera crop at FPGA ROI (last test)']
        for i,text in enumerate(lines):
            cv2.putText(panel,text,(12,275+i*25),cv2.FONT_HERSHEY_SIMPLEX,.48,(245,245,245),1)
        if crop is not None:
            panel[450:690,12:252]=cv2.resize(crop,(240,240))
        else:
            cv2.putText(panel,'No localized ROI',(12,450),cv2.FONT_HERSHEY_SIMPLEX,.6,(200,200,200),1)
    canvas=np.zeros((max(frame.shape[0],700),frame.shape[1]+490,3),np.uint8)
    canvas[:frame.shape[0],:frame.shape[1]]=frame
    canvas[:700,frame.shape[1]:]=panel
    return canvas
