"""窗口截图（Win32 PrintWindow，遮挡/后台窗口均可抓）"""
import ctypes
from ctypes import wintypes

from PIL import Image

PW_RENDERFULLCONTENT = 0x2


def shot_hwnd(hwnd: int) -> Image.Image | None:
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32

    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    if w <= 0 or h <= 0:
        return None

    hdc_window = user32.GetWindowDC(hwnd)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_window)
    bitmap = gdi32.CreateCompatibleBitmap(hdc_window, w, h)
    gdi32.SelectObject(hdc_mem, bitmap)

    ok = user32.PrintWindow(hwnd, hdc_mem, PW_RENDERFULLCONTENT)
    image = None
    if ok:
        # BITMAPINFOHEADER → PIL
        class BMIHEADER(ctypes.Structure):
            _fields_ = [('biSize', wintypes.DWORD), ('biWidth', wintypes.LONG),
                        ('biHeight', wintypes.LONG), ('biPlanes', wintypes.WORD),
                        ('biBitCount', wintypes.WORD), ('biCompression', wintypes.DWORD),
                        ('biSizeImage', wintypes.DWORD), ('xPelsPerMeter', wintypes.LONG),
                        ('yPelsPerMeter', wintypes.LONG), ('clrUsed', wintypes.DWORD),
                        ('clrImportant', wintypes.DWORD)]
        bmi = BMIHEADER()
        gdi32.GetObjectW(bitmap, ctypes.sizeof(bmi), ctypes.byref(bmi))
        buf = ctypes.create_string_buffer(bmi.biSizeImage or w * h * 4)
        gdi32.GetDIBits(hdc_mem, bitmap, 0, h, buf,
                        ctypes.byref(bmi), 0)   # DIB_RGB_COLORS
        # 32bit BGRA → PIL（上下翻转）
        image = Image.frombuffer('RGBA', (w, h), buf.raw, 'raw', 'BGRA', 0, -1)

    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(hwnd, hdc_window)
    return image
