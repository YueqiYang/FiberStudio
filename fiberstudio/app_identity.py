"""Stable Windows taskbar identity and explicit, multi-size window icons."""
from pathlib import Path
import sys
from PyQt5 import QtCore, QtGui

APP_USER_MODEL_ID = "FiberStudio.Desktop"
_CLASS_ICONS = {}


def configure_taskbar_identity():
    if sys.platform != "win32":
        return
    import ctypes
    setter = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
    setter.argtypes = [ctypes.c_wchar_p]
    setter.restype = ctypes.c_long
    result = setter(APP_USER_MODEL_ID)
    if result < 0:
        raise OSError(f"Could not set Fiber Studio taskbar identity: {result:#x}")


def application_icon():
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    original = QtGui.QPixmap(str(root / "assets" / "logo.png"))
    icon = QtGui.QIcon()
    if original.isNull():
        raise RuntimeError("Fiber Studio application logo could not be loaded")
    for side in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        icon.addPixmap(original.scaled(side, side, QtCore.Qt.KeepAspectRatio,
                                       QtCore.Qt.SmoothTransformation))
    return icon


def apply_native_window_icons(window):
    """Give Windows the same class fallback icons as Qt's per-window icons.

    Qt's WM_SETICON handles can be correct while its registered window class
    still has the generic Windows application icon. Keep owned copies alive
    for the lifetime of the class, including after a window is hidden.
    """
    if sys.platform!='win32' or QtGui.QGuiApplication.platformName()!='windows':return None
    import ctypes
    from ctypes import wintypes as T
    user=ctypes.WinDLL('user32',use_last_error=True)
    user.SendMessageW.argtypes=[T.HWND,T.UINT,T.WPARAM,T.LPARAM];user.SendMessageW.restype=ctypes.c_ssize_t
    user.GetClassNameW.argtypes=[T.HWND,T.LPWSTR,ctypes.c_int]
    user.GetClassLongPtrW.argtypes=[T.HWND,ctypes.c_int];user.GetClassLongPtrW.restype=ctypes.c_size_t
    user.SetClassLongPtrW.argtypes=[T.HWND,ctypes.c_int,ctypes.c_ssize_t];user.SetClassLongPtrW.restype=ctypes.c_size_t
    user.CopyIcon.argtypes=[T.HICON];user.CopyIcon.restype=T.HICON
    user.DestroyIcon.argtypes=[T.HICON]
    hwnd=int(window.winId());big=user.SendMessageW(hwnd,0x7f,1,0);small=user.SendMessageW(hwnd,0x7f,0,0)
    if not big or not small:return None
    name=ctypes.create_unicode_buffer(256)
    if not user.GetClassNameW(hwnd,name,len(name)):raise ctypes.WinError(ctypes.get_last_error())
    previous=_CLASS_ICONS.get(name.value)
    if previous and previous['source']==(big,small) and all(user.GetClassLongPtrW(hwnd,key)==value for key,value in zip((-14,-34),previous['owned'])):
        return dict(class_name=name.value,class_big=previous['owned'][0],class_small=previous['owned'][1])
    owned=(user.CopyIcon(big),user.CopyIcon(small))
    if not all(owned):
        for handle in owned:
            if handle:user.DestroyIcon(handle)
        raise ctypes.WinError(ctypes.get_last_error())
    originals=[user.GetClassLongPtrW(hwnd,key) for key in (-14,-34)]
    try:
        for key,handle in zip((-14,-34),owned):
            ctypes.set_last_error(0)
            if not user.SetClassLongPtrW(hwnd,key,handle) and ctypes.get_last_error():raise ctypes.WinError(ctypes.get_last_error())
    except OSError:
        for key,handle in zip((-14,-34),originals):user.SetClassLongPtrW(hwnd,key,handle)
        for handle in owned:user.DestroyIcon(handle)
        raise
    _CLASS_ICONS[name.value]=dict(source=(big,small),owned=owned)
    if previous:
        for handle in previous['owned']:user.DestroyIcon(handle)
    return dict(class_name=name.value,class_big=owned[0],class_small=owned[1])
