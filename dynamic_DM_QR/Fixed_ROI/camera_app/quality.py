"""Observational metrics, NOT a learned background classifier."""
import cv2
import numpy as np
from config import BLANK_STD_MAX, BLANK_RANGE_MAX

def assess(gray):
    std=float(gray.std())
    span=float(np.percentile(gray,95)-np.percentile(gray,5))
    return dict(gray_std=std, gray_range=span,
                sharpness=float(cv2.Laplacian(gray,cv2.CV_64F).var()),
                mean_brightness=float(gray.mean()),
                near_uniform=std<BLANK_STD_MAX and span<BLANK_RANGE_MAX)
