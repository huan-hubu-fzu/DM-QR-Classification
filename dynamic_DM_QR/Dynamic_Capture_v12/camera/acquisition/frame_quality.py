"""Camera-frame quality scoring and short-window best-frame selection."""
from collections import deque
import cv2
import numpy as np


def measure(frame,previous_gray=None):
    gray=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
    mean=float(gray.mean()); contrast=float(gray.std())
    dark=float(np.mean(gray<35)); clipped=float(np.mean(gray>245))
    sharp=float(cv2.Laplacian(gray,cv2.CV_32F).var())
    motion=0.0 if previous_gray is None else float(cv2.absdiff(gray,previous_gray).mean())
    problems=[]
    if dark>.42 or mean<55: problems.append('TOO DARK')
    if clipped>.24 or mean>205: problems.append('OVEREXPOSED')
    if sharp<75: problems.append('OUT OF FOCUS')
    if motion>20: problems.append('HOLD STILL')
    score=min(sharp,600)+2.0*contrast-450*clipped-260*dark-motion
    return dict(label=' / '.join(problems) if problems else 'QUALITY OK',score=float(score),
        mean=mean,contrast=contrast,dark_ratio=dark,clipped_ratio=clipped,
        sharpness=sharp,motion=motion),gray


class BestFrameWindow:
    def __init__(self,length=6):
        self.items=deque(maxlen=length)
        self.previous_gray=None

    def push(self,seq,frame,captured):
        quality,gray=measure(frame,self.previous_gray)
        self.previous_gray=gray
        self.items.append((quality['score'],seq,frame.copy(),captured,quality))
        return quality

    def best(self):
        _,seq,frame,captured,quality=max(self.items,key=lambda item:item[0])
        return seq,frame,captured,quality

    def ranked(self,limit=3):
        """Return independent frame copies, best camera quality first."""
        ordered=sorted(self.items,key=lambda item:item[0],reverse=True)[:limit]
        return [(seq,frame,captured,quality) for _,seq,frame,captured,quality in ordered]
