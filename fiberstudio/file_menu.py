"""File-list actions use the record's full path, never the displayed basename."""
from pathlib import Path
import os
import subprocess
from PyQt5 import QtCore,QtGui,QtWidgets as W


def open_with(path,parent):
    if os.name!='nt':raise OSError('Open with is supported on Windows')
    import ctypes
    from ctypes import wintypes
    class OPENASINFO(ctypes.Structure):
        _fields_=[('pcszFile',wintypes.LPCWSTR),('pcszClass',wintypes.LPCWSTR),('oaifInFlags',wintypes.DWORD)]
    info=OPENASINFO(str(path),None,5)
    function=ctypes.windll.shell32.SHOpenWithDialog
    function.argtypes=[wintypes.HWND,ctypes.POINTER(OPENASINFO)];function.restype=ctypes.c_long
    result=function(int(parent.winId()),ctypes.byref(info))
    if result<0 and result not in (-2147023673,):raise OSError('Could not open the application chooser')


def perform_file_action(action,path,parent,remove):
    path=Path(path)
    if action=='remove':remove();return
    if action=='copy':W.QApplication.clipboard().setText(str(path));return
    if not path.is_file():raise FileNotFoundError('源文件不存在于此路径 / Source file not found: '+str(path))
    if action=='open':
        if not QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(path))):raise OSError('无法打开文件 / Could not open file')
    elif action=='with':open_with(path,parent)
    elif action=='folder':
        if os.name=='nt':subprocess.Popen(['explorer.exe','/select,',str(path)])
        else:QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(path.parent)))


def install_file_menu(widget,path_at,remove_at,language,message,busy):
    widget.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
    def show(position):
        item=widget.itemAt(position)
        if item is None:return
        index=widget.row(item);path=path_at(index);zh=language()=='zh'
        menu=W.QMenu(widget)
        for key,cn,en in [('remove','移除','Remove'),('open','打开（默认程序）','Open (default app)'),('with','打开方式…','Open with…'),('folder','打开路径','Open file location'),('copy','复制路径','Copy path')]:
            action=menu.addAction(cn if zh else en);action.setData(key)
            if key=='remove':action.setEnabled(not busy())
        if hasattr(widget,'video_menu') and not busy():widget.video_menu(menu,index)
        selected=menu.exec_(widget.viewport().mapToGlobal(position))
        if selected is None or selected.data() is None:return
        try:perform_file_action(selected.data(),path,widget,lambda:remove_at(index) if not busy() else None)
        except Exception as error:message(str(error))
    widget.customContextMenuRequested.connect(show)
