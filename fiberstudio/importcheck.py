"""Real import dialog checks for RWD and custom row layouts."""
import json
from pathlib import Path
from PyQt5 import QtCore,QtWidgets as W
from .import_preview import ImportPreview
from .core import read_table,Source


def run_import_check(window,destination):
    path=Path(destination)/"rwd_import.csv"
    path.write_text('{"Light":{"Led470Enable":true};"Channels":[{"Name":"CH1";"ChanelColor":"#FFBB6611"};{"Name":"CH2";"ChanelColor":"#FF2277AA"}]}\nTimeStamp,Events,CH1-410,CH1-470,CH2-410,CH2-470\n0,,100,40,80,30\n200,,101,41,81,31\n400,event1*1*0;event1*1*1,100,42,80,32\n799.999,male*1*0,101,43,81,33\n999.999,male*1*1,100,44,80,34\n',encoding='utf-8')
    dialog=ImportPreview(window,str(path),lang=window.lang,allow_no_events=True);dialog.show();W.QApplication.processEvents()
    assert dialog.header.value()==2 and dialog.start.value()==3 and dialog.unit.currentText()=="ms"
    assert dialog.time.currentText()=="TimeStamp" and dialog.event.currentData()=="Events"
    assert dialog.signals.count()==6 and dialog.parsed.rowCount()==5
    dialog.rwd();dialog.tabs.setCurrentIndex(1);W.QApplication.processEvents();dialog.grab().save(str(Path(destination)/"import_preview_rwd.png"))
    for i in range(dialog.signals.count()):
        item=dialog.signals.item(i);item.setCheckState(QtCore.Qt.Checked if item.text()=="CH1-470" else QtCore.Qt.Unchecked)
    dialog.confirm();assert dialog.result()==W.QDialog.Accepted and dialog.selection()["signals"]==["CH1-470"]
    frame=dialog.result_frame
    from .rwd_events import event_values
    from .core import detect_events
    onsets=detect_events(frame.TimeStamp.to_numpy(float)*.001,event_values(frame,"Events"))
    assert [(e["label"],e["time"]) for e in onsets]==[("event1",.4),("male",.799999)]
    from .core import preview_color
    assert preview_color(frame,"CH1-470")=="#248d45"
    manifest=Source(str(path),frame,'TimeStamp','Events',['CH1-470'],import_options=dialog.options()).manifest()
    assert read_table(path,options=manifest['import_options']).equals(frame)
    dialog.close()
    # Exercise the actual interactive batch import, with a timer accepting the modal dialog.
    second=path.with_name('rwd_import_2.csv');second.write_bytes(path.read_bytes())
    def accept_modal():
        modal=W.QApplication.activeModalWidget()
        if isinstance(modal,ImportPreview):modal.confirm()
    QtCore.QTimer.singleShot(100,accept_modal)
    pre=window.pretreat_workspace;pre.import_paths([str(path),str(second)])
    assert len(pre.records)==2 and all(r['config'].unit=='ms' for r in pre.records)
    assert all(r['config'].import_options['header_row']==1 for r in pre.records)
    pre.draw();assert pre.preview_channel.currentText()=='CH1-410' and pre.figure.axes[0].lines[0].get_color()=='#1c4bb0'
    window.set_project_mode('files')
    QtCore.QTimer.singleShot(100,accept_modal)
    window.import_paths([str(path)])
    assert len(window.sources)==1 and window.time_unit.currentText()=='ms'
    assert window.sources[0].import_options['header_row']==1
    assert window.raw_fig.axes[0].lines[0].get_color()=='#1c4bb0'
    assert [e['label'] for e in window.event_cache]==['event1','male']
    assert any('male' in window.event_table.item(r,2).text() for r in range(window.event_table.rowCount()))
    window.set_project_mode('pretreat')
    custom=path.with_name('custom_import.csv');custom.write_text('notes\nmore notes\nt,sig,evt\nunits,units,units\n0,10,0\n1,20,1\n2,30,0\n',encoding='utf-8')
    dialog=ImportPreview(window,str(custom),lang='en',allow_no_events=True)
    dialog.header.setValue(3);dialog.start.setValue(5);dialog.refresh()
    dialog.event.setCurrentIndex(dialog.event.findData(''));dialog.refresh();assert dialog.event.currentData()==''
    dialog.time.setCurrentText('t');dialog.event.setCurrentIndex(dialog.event.findData('evt'))
    for i in range(dialog.signals.count()):
        item=dialog.signals.item(i);item.setCheckState(QtCore.Qt.Checked if item.text()=='sig' else QtCore.Qt.Unchecked)
    dialog.confirm();assert dialog.result()==W.QDialog.Accepted and dialog.result_frame.sig.tolist()==[10,20,30]
    dialog.close()
    (Path(destination)/'importcheck.json').write_text(json.dumps(dict(ok=True,rwd_auto=True,rwd_preset=True,row_selection=True,column_mapping=True,batch_reuse=True,persisted_read_options=True)),encoding='utf-8')
