from PyQt5 import QtCore,QtGui,QtWidgets as W
from fiberstudio.app import Window
from test_multi_preview import view,app


def test_drop_filters_and_routes_batch(view,tmp_path,monkeypatch):
    window,_,_,_=view
    window.set_project_mode('files')
    data=tmp_path/'a.CSV';data.write_text('Time,Events,Signal\n0,0,1\n1,1,2')
    ignored=tmp_path/'a.png';ignored.write_bytes(b'')
    folder=tmp_path/'folder';folder.mkdir()
    mime=QtCore.QMimeData();mime.setUrls([QtCore.QUrl.fromLocalFile(str(p)) for p in (data,data,ignored,folder)]+[QtCore.QUrl('https://example.org/a.csv')])
    assert Window.dropped_paths(mime)==[str(data),str(folder)]
    calls=[]
    class FolderDialog:
        def __init__(self,parent,lang,initial):assert initial==str(folder);self.paths=[str(data)]
        def exec_(self):return W.QDialog.Accepted
    monkeypatch.setattr('fiberstudio.importing.FolderImportDialog',FolderDialog)
    monkeypatch.setattr(window,'import_paths',lambda paths:calls.append(paths))
    window.import_dropped_paths([str(data),str(folder)])
    assert calls==[[str(data)]] and not window._drop_import_pending
    window.set_project_mode('pretreat')
    monkeypatch.setattr(window.pretreat_workspace,'import_paths',lambda paths:calls.append(('pretreat',paths)))
    window.import_dropped_paths([str(data)])
    assert calls[-1]==('pretreat',[str(data)])


def test_drop_is_deferred_copy_and_busy_guard(view,tmp_path,monkeypatch):
    window,_,_,_=view;path=tmp_path/'a.txt';path.write_text('a')
    mime=QtCore.QMimeData();mime.setUrls([QtCore.QUrl.fromLocalFile(str(path))])
    calls=[];monkeypatch.setattr(window,'import_dropped_paths',lambda paths:calls.append(paths))
    event=QtGui.QDropEvent(QtCore.QPointF(10,10),QtCore.Qt.CopyAction|QtCore.Qt.MoveAction,mime,QtCore.Qt.LeftButton,QtCore.Qt.NoModifier)
    assert window.eventFilter(window,event) and event.isAccepted() and event.dropAction()==QtCore.Qt.CopyAction
    assert calls==[]
    W.QApplication.processEvents();assert calls==[[str(path)]]
    event=QtGui.QDragEnterEvent(QtCore.QPoint(10,10),QtCore.Qt.CopyAction,mime,QtCore.Qt.LeftButton,QtCore.Qt.NoModifier)
    assert window.eventFilter(window,event) and not event.isAccepted()
