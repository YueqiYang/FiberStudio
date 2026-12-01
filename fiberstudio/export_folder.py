"""Choose a parent and an editable, new result-folder name."""
from pathlib import Path
import re
from PyQt5 import QtWidgets as W


def choose_export_folder(parent,tx,default_name):
    directory=W.QFileDialog.getExistingDirectory(parent,tx('导出目录','Export folder'))
    if not directory:return None
    name=default_name
    suffix=2
    while (Path(directory)/name).exists():name=f'{default_name}_{suffix}';suffix+=1
    while True:
        entered,ok=W.QInputDialog.getText(parent,tx('导出文件夹名称','Result folder name'),tx('新建文件夹名称','Name of the new folder'),text=name)
        if not ok:return None
        name=entered.strip()
        reserved={'CON','PRN','AUX','NUL'}|{f'{prefix}{i}' for prefix in ('COM','LPT') for i in range(1,10)}
        if not name or name in ('.','..') or name.endswith('.') or re.search(r'[<>:"/\\|?*\x00-\x1f]',name) or name.split('.')[0].upper() in reserved:
            W.QMessageBox.warning(parent,tx('名称无效','Invalid name'),tx('请输入有效文件夹名称，不要包含路径分隔符。','Enter a valid folder name without path separators.'));continue
        folder=Path(directory)/name
        if folder.exists():
            W.QMessageBox.warning(parent,tx('文件夹已存在','Folder already exists'),tx('请使用另一个名称，已有内容不会覆盖。','Choose another name; existing contents will not be overwritten.'));continue
        return folder
