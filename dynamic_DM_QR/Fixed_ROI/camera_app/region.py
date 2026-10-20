"""Geometry only. Never change exposure/contrast of pixels sent to V25."""
import cv2
import numpy as np

def rectify(crop, points):
    pts=np.asarray(points,dtype=np.float32).reshape(4,2)
    if not np.isfinite(pts).all() or abs(cv2.contourArea(pts)) < 100:
        return None
    h,w=crop.shape[:2]
    if (pts[:,0]<-2).any() or (pts[:,0]>w+2).any() or (pts[:,1]<-2).any() or (pts[:,1]>h+2).any():
        return None
    matrix=cv2.getPerspectiveTransform(pts,np.float32([[0,0],[255,0],[255,255],[0,255]]))
    aligned=cv2.warpPerspective(crop,matrix,(256,256),borderValue=(255,255,255))
    return cv2.copyMakeBorder(aligned,24,24,24,24,cv2.BORDER_CONSTANT,value=(255,255,255))
