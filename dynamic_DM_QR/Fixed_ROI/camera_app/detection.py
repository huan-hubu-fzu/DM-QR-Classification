"""Optional decoding/localization plus explicit unverified fixed-ROI fallback."""
import cv2
import numpy as np
import zxingcpp
from quality import assess
from region import rectify

def locate(crop):
    gray=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY)
    meta=assess(gray)
    meta.update(detector_format=None, presence_confirmed=False, source='none')
    codes=[b for b in zxingcpp.read_barcodes(gray,
        formats=zxingcpp.BarcodeFormat.QRCode | zxingcpp.BarcodeFormat.DataMatrix) if b.valid]
    if len(codes)>1:
        return None,'multiple_codes',meta
    if len(codes)==1:
        pos=codes[0].position
        pts=[[p.x,p.y] for p in (pos.top_left,pos.top_right,pos.bottom_right,pos.bottom_left)]
        aligned=rectify(crop,pts)
        meta.update(detector_format=str(codes[0].format),presence_confirmed=True,source='decoded_crop')
        return (aligned if aligned is not None else crop.copy()),'decoded_code',meta
    # QR geometry detection requires no successful payload decoding.
    # Local contrast enhancement is only used to find corners, never as model input.
    detector=cv2.QRCodeDetector()
    enhanced=cv2.createCLAHE(clipLimit=2.0,tileGridSize=(8,8)).apply(gray)
    for view in (gray,enhanced):
        ok,points=detector.detect(view)
        if ok and points is not None:
            aligned=rectify(crop,points)
            if aligned is not None:
                meta.update(source='qr_geometry',presence_confirmed=False)
                return aligned,'geometry_candidate',meta
    if meta['near_uniform']:
        return None,'near_uniform_no_candidate',meta
    # No general DM detector is claimed here. A user-triggered nonuniform ROI
    # may still contain an undecodable DM; keep it available for classification.
    meta.update(source='fixed_roi',presence_confirmed=False)
    return crop.copy(),'unverified_roi',meta
