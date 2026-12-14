from pathlib import Path
import pandas as pd
from PyQt5 import QtWidgets as W
from test_multi_preview import view,app
from test_aligned_analysis import aligned_result
from fiberstudio.pretreat_stats import COLUMNS
import copy
from PyQt5 import QtCore


def test_aligned_identity_leads_statistics_kinetics_relationships_and_exports(view,tmp_path,monkeypatch):
    w,pre,_,errors=view;result=aligned_result(pre)
    for channel in result.channels.values():
        for row in channel.metadata:
            row['animal']='M01' if row['event_number']==1 else 'M02'
            row['session']='session A' if row['event_number']==1 else 'session B'
    w.result=result;panel=w.aligned_workspace;panel.load_result(result)
    expected=[('M01','session A'),('M02','session B')]
    for record in panel.records:
        row={c:0 for c in COLUMNS};row.update(file=Path(record['config'].path).stem,signal='test',note='')
        record['statistics']=pd.DataFrame([row])
    stats=panel.statistics;stats.render()
    assert list(stats.frame.columns[:2])==['animal','session']
    assert list(stats.frame[['animal','session']].itertuples(index=False,name=None))==expected
    assert all('animal' not in r['statistics'] for r in panel.records)
    stats.copy_all();assert W.QApplication.clipboard().text().splitlines()[0].startswith('动物 ID\t实验名称\t')
    path=tmp_path/'statistics.csv';monkeypatch.setattr(W.QFileDialog,'getSaveFileName',lambda *a,**k:(str(path),'CSV (*.csv)'))
    stats.save_csv();saved=pd.read_csv(path)
    assert list(saved.columns[:2])==['动物 ID','实验名称'] and saved.iloc[:,0].tolist()==['M01','M02']
    kinetics=panel.research.kinetic;kinetics.active_analysis='latency'
    kinetics.summary=pd.DataFrame([dict(file=r['config'].path,signal='test',analysis='latency',latency_s=1.) for r in panel.records])
    kinetics.render_table();assert list(kinetics.display_summary().columns[:2])==['animal','session']
    assert list(kinetics.display_summary()[['animal','session']].itertuples(index=False,name=None))==expected
    research=panel.research;research.tabs.setCurrentIndex(3)
    research.frames['region_summary']=pd.DataFrame([dict(file=research.file_key(r),channel_A='A',channel_B='B',zero_lag_r=.8) for r in panel.records])
    research.refresh_results('region_summary')
    assert list(research.display_frame().columns[:2])==['animal','session']
    assert research.table.horizontalHeaderItem(0).text()=='动物 ID'
    research.copy();assert W.QApplication.clipboard().text().startswith('animal\tsession\t')
    assert not errors


def test_pretreatment_interval_table_uses_full_path_identity_for_same_names(view,tmp_path,monkeypatch):
    _,pre,_,errors=view
    pre.records[0]['config'].path=str(tmp_path/'mouse1'/'Fluorescence.csv')
    other=copy.deepcopy(pre.records[0]);other['config'].path=str(tmp_path/'mouse2'/'Fluorescence.csv');pre.records.append(other)
    item=W.QListWidgetItem('Fluorescence.csv');item.setCheckState(QtCore.Qt.Checked);pre.files.addItem(item)
    pre.research.refresh()
    for row,values in enumerate([('001','Day A'),('002','Day B')]):
        for column,value in enumerate(values,1):pre.research.meta.item(row,column).setText(value)
    for record in pre.records:
        data={c:0 for c in COLUMNS};data.update(file='Fluorescence',signal='test',note='')
        record['statistics']=pd.DataFrame([data])
    pre.statistics.render();frame=pre.statistics.frame
    assert list(frame.columns[:2])==['animal','session']
    assert list(frame[['animal','session']].itertuples(index=False,name=None))==[('001','Day A'),('002','Day B')]
    path=tmp_path/'pretreatment-statistics.csv';monkeypatch.setattr(W.QFileDialog,'getSaveFileName',lambda *a,**k:(str(path),'CSV (*.csv)'))
    pre.statistics.save_csv();saved=pd.read_csv(path,dtype=str)
    assert saved.iloc[:,0].tolist()==['001','002'] and saved.iloc[:,1].tolist()==['Day A','Day B']
    assert not errors


def test_animal_summary_session_uses_only_participating_files(app):
    from types import SimpleNamespace
    from fiberstudio.table_identity import identity_first
    files=W.QListWidget()
    for state in (QtCore.Qt.Checked,QtCore.Qt.Unchecked):
        item=W.QListWidgetItem('file');item.setCheckState(state);files.addItem(item)
    metadata=[dict(file='one',animal='M01',session='Day A',condition='A'),dict(file='two',animal='M01',session='Day B',condition='A')]
    research=SimpleNamespace(metadata=lambda:metadata,file_key=lambda r:r['key'])
    workspace=SimpleNamespace(aligned=True,research=research,files=files,records=[dict(key='one'),dict(key='two')])
    result=identity_first(pd.DataFrame([dict(animal='M01',condition='A',mean=1.)]),workspace)
    assert result.iloc[0]['session']=='Day A' and list(result.columns[:2])==['animal','session']
    files.close()


def test_aligned_result_tables_show_original_filenames_not_internal_ids(view,app,tmp_path,monkeypatch):
    w,pre,_,errors=view;result=aligned_result(pre)
    for channel in result.channels.values():
        for row in channel.metadata:
            row['file']=str(tmp_path/('01_175_pretreat.csv' if row['event_number']==1 else '02_176_pretreat.csv'))
            row['animal']='Male';row['session']='Acute Stress'
    w.result=result;panel=w.aligned_workspace;panel.load_result(result)
    expected=['01_175_pretreat.csv','02_176_pretreat.csv']
    for record in panel.records:
        row={c:0 for c in COLUMNS};row.update(file=Path(record['config'].path).stem,signal='test',note='')
        record['statistics']=pd.DataFrame([row])
    panel.statistics.render()
    assert panel.statistics.frame.file.tolist()==expected
    assert all(record['statistics'].iloc[0]['file'].startswith('Male_E') for record in panel.records)
    panel.research.frames['region_summary']=pd.DataFrame([dict(file=panel.research.file_key(record),channel_A='A',channel_B='B',zero_lag_r=.8) for record in panel.records])
    panel.research.tabs.setCurrentIndex(3);panel.research.refresh_results('region_summary')
    assert panel.research.display_frame().file.tolist()==expected
    output=tmp_path/'statistics.csv';monkeypatch.setattr(W.QFileDialog,'getSaveFileName',lambda *a,**k:(str(output),'CSV (*.csv)'))
    panel.statistics.save_csv()
    assert pd.read_csv(output).iloc[:,2].tolist()==expected and not errors
