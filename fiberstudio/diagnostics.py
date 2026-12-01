"""Persist Python/native crash diagnostics and keep Qt callback errors visible."""
import sys,traceback,faulthandler
from pathlib import Path
from datetime import datetime
from PyQt5 import QtCore,QtWidgets as W
from . import __version__


def install_exception_logging(app,folder,interactive=True):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    stream=(folder/'native-crash.log').open('a',encoding='utf-8')
    try:faulthandler.enable(stream,all_threads=True)
    except (OSError,RuntimeError):pass
    app._fiber_fault_stream=stream
    def report(kind,error,tb):
        details=''.join(traceback.format_exception(kind,error,tb))
        with (folder/'error.log').open('a',encoding='utf-8') as output:
            output.write(f'\n{datetime.now().astimezone().isoformat()} Fiber Studio {__version__}\n'+details)
        app._fiber_exception_count=getattr(app,'_fiber_exception_count',0)+1
        if not interactive:app.exit(1);return
        box=getattr(app,'_fiber_error_box',None)
        if box is not None and box.isVisible():return
        box=W.QDialog();box.setWindowTitle('Fiber Studio · Error / 异常');box.resize(680,420)
        layout=W.QVBoxLayout(box);text=W.QTextBrowser()
        text.setPlainText('An unexpected error occurred. Details were saved.\n发生异常，详细信息已保存：\n'+str(folder/'error.log')+'\n\n'+details)
        layout.addWidget(text);close=W.QPushButton('Close / 关闭');close.clicked.connect(box.close);layout.addWidget(close)
        box.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        box.destroyed.connect(lambda:setattr(app,'_fiber_error_box',None));app._fiber_error_box=box;box.show()
    sys.excepthook=report
    return report
