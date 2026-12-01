import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import pandas as pd
from PyQt5 import QtWidgets as W
from fiberstudio.table_export import save_csv

def test_save_csv_dialog_cancel_and_precision(tmp_path,monkeypatch):
    app=W.QApplication.instance() or W.QApplication([])
    frame=pd.DataFrame({'value':[1.23456789012345],'label':['中文,结果']})
    target=tmp_path/'results'
    monkeypatch.setattr(W.QFileDialog,'getSaveFileName',lambda *args:(str(target),'CSV (*.csv)'))
    save_csv(None,frame,lambda zh,en:en,'analysis.csv',['Value','Label'])
    output=target.with_suffix('.csv');assert output.read_bytes().startswith(b'\xef\xbb\xbf')
    restored=pd.read_csv(output);assert restored.Value[0]==frame.value[0] and restored.Label[0]=='中文,结果'
    monkeypatch.setattr(W.QFileDialog,'getSaveFileName',lambda *args:('',''))
    save_csv(None,frame,lambda zh,en:en,'cancel.csv')
    assert len(list(tmp_path.iterdir()))==1
