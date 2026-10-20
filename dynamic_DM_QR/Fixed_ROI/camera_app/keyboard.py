"""Physical key rising edge: holding SPACE never queues repeated inference."""
import ctypes
from ctypes import wintypes

class Edge:
    def __init__(self):
        self.was_down = False

    def update(self, down, focused, idle):
        pressed = down and not self.was_down
        self.was_down = down
        return pressed and focused and idle

def space_state(title):
    api = ctypes.windll.user32
    api.GetForegroundWindow.restype = wintypes.HWND
    api.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    api.GetAsyncKeyState.argtypes = [ctypes.c_int]
    api.GetAsyncKeyState.restype = ctypes.c_short
    hwnd = api.GetForegroundWindow()
    text = ctypes.create_unicode_buffer(512)
    api.GetWindowTextW(hwnd,text,512)
    return bool(api.GetAsyncKeyState(0x20) & 0x8000), title in text.value
