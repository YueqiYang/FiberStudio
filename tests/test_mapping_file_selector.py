import copy
from pathlib import Path
from PyQt5 import QtCore,QtWidgets as W
from test_multi_preview import view,app,settle
from fiberstudio.core import Source


def test_analysis_columns_file_selector_syncs_both_directions(view,app):
    window,pre,_,errors=view;frame=pre.record()['frame']
    window.mode.setCurrentIndex(window.mode.findData('files'))
    window.sources=[Source('first.csv',frame,'Time','Events',['CH1-410'],animal='First'),Source('second.csv',frame,'Time','Events',['CH1-470'],animal='Second')]
    window.refresh_files(0);window.file_panel.set_expanded(False);settle(app)
    assert window.files_combo.count()==2 and window.files_combo.currentIndex()==0
    window.files_combo.setCurrentIndex(1);settle(app)
    assert window.file_list.currentRow()==window.current_index==1 and window.animal.text()=='Second'
    window.file_list.setCurrentRow(0);settle(app)
    assert window.files_combo.currentIndex()==0 and window.animal.text()=='First'
    assert window.sources[0].signals==['CH1-410'] and window.sources[1].signals==['CH1-470']
    window.animal.setText('Renamed');window.mapping_changed()
    assert window.files_combo.currentText()=='Renamed'
    assert not errors,errors


def test_pretreatment_columns_file_selector_keeps_independent_settings(view,app):
    _,pre,_,errors=view;record=copy.deepcopy(pre.record());record['config'].path=str(Path(record['config'].path).with_name('second.csv'))
    record['config'].channels[0].offset.value=3.;pre.records.append(record)
    item=W.QListWidgetItem('second.csv');item.setCheckState(QtCore.Qt.Checked);pre.files.addItem(item);pre.select_file(0)
    pre.file_panel.set_expanded(False);pre.files_combo.setCurrentIndex(1);settle(app)
    assert pre.current==pre.files.currentRow()==1 and pre.config().channels[0].offset.value==3.
    pre.files.setCurrentRow(0);settle(app)
    assert pre.files_combo.currentIndex()==0 and pre.config().channels[0].offset.value==0.
    assert not errors,errors
