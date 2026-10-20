import cv2
from camera.config import CAMERA_INDEX, CAMERA_WIDTH, CAMERA_HEIGHT


def open_camera():
    cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap.release()
        cap = cv2.VideoCapture(CAMERA_INDEX)
    if not cap.isOpened():
        raise RuntimeError('Cannot open camera. Close other camera applications or edit CAMERA_INDEX.')
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
    # Request continuous autofocus when the webcam/backend supports it.
    # Unsupported controls are ignored; this never fabricates lost detail.
    if hasattr(cv2, 'CAP_PROP_AUTOFOCUS'):
        cap.set(cv2.CAP_PROP_AUTOFOCUS, 1)
    # Avoid processing stale buffered frames. Unsupported properties are
    # silently ignored by OpenCV camera backends.
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return cap
