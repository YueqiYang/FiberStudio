"""Project-local event editing; exact event times are stored alongside sampled markers."""
import copy,uuid
import numpy as np
from PyQt5 import QtCore,QtWidgets as W


class EventDialog(W.QDialog):
    def __init__(self,parent,events,start,step,cursors,bounds,tx):
        super().__init__(parent);self.tx=tx;self.bounds=bounds;self.setWindowTitle(tx('新增事件','Add event'));self.resize(520,320)
        form=W.QFormLayout(self);form.setRowWrapPolicy(W.QFormLayout.WrapLongRows)
        self.name=W.QComboBox();self.name.setEditable(True);self.name.addItems(list(dict.fromkeys(str(e.get('label','')) for e in events if e.get('label'))));self.name.setCurrentText('')
        self.code=W.QComboBox();self.code.setEditable(True);self.code.addItems([str(v) for v in dict.fromkeys(e['code'] for e in events)]);self.code.setCurrentText(str(max([e['code'] for e in events]+[0])+1))
        form.addRow('Name',self.name);form.addRow('Code',self.code)
        self.fields={};self.sources={};self.recent=['onset'];self.value=None
        for key,label,value in [('onset','Onset (s)',start),('offset','Offset (s)',start+step),('duration','Duration (s)',step)]:
            field=W.QLineEdit(format(value,'.15g'));self.fields[key]=field;row=W.QHBoxLayout();row.addWidget(field,1)
            if key!='duration':
                source=W.QComboBox();source.addItem(tx('手动输入','Manual'),None)
                for number,position in cursors:source.addItem(f'Cursor {number}: {position:.6g} s',position)
                source.currentIndexChanged.connect(lambda _,key=key,source=source:self.from_cursor(key,source));row.addWidget(source);self.sources[key]=source
            field.textEdited.connect(lambda _,key=key:self.edited(key));form.addRow(label,row)
        self.name.activated.connect(lambda *_:self.choose_name(events));self.code.activated.connect(lambda *_:self.choose_code(events))
        self.error=W.QLabel();self.error.setWordWrap(True);form.addRow(self.error)
        buttons=W.QDialogButtonBox(W.QDialogButtonBox.Ok|W.QDialogButtonBox.Cancel);buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);form.addRow(buttons)
    def choose_name(self,events):
        event=next((e for e in events if e.get('label')==self.name.currentText()),None)
        if event:self.code.setCurrentText(str(event['code']))
    def choose_code(self,events):
        event=next((e for e in events if str(e['code'])==self.code.currentText()),None)
        if event:self.name.setCurrentText(event.get('label',''))
    def from_cursor(self,key,source):
        if source.currentData() is not None:self.fields[key].setText(format(source.currentData(),'.15g'));self.edited(key)
    def edited(self,key):
        self.recent=[k for k in self.recent if k!=key]+[key];self.recent=self.recent[-2:]
        if len(self.recent)<2:self.recent=["duration",key]
        try:
            values={k:float(self.fields[k].text()) for k in self.recent}
            if not np.isfinite(list(values.values())).all():return
            missing=next(k for k in self.fields if k not in values)
            result=values['offset']-values['onset'] if missing=='duration' else values['onset']+values['duration'] if missing=='offset' else values['offset']-values['duration']
            self.fields[missing].setText(format(result,'.15g'))
        except ValueError:pass
    def accept(self):
        try:
            code=int(self.code.currentText());name=self.name.currentText().strip();values={k:float(v.text()) for k,v in self.fields.items()}
            if not name or code<=0 or code>np.iinfo(np.int64).max or not np.isfinite(list(values.values())).all() or values['duration']<=0:raise ValueError()
            if not np.isclose(values['offset']-values['onset'],values['duration'],rtol=1e-9,atol=1e-9):raise ValueError()
            if values['onset']<self.bounds[0] or values['onset']>self.bounds[1] or values['offset']>self.bounds[2]:raise ValueError()
            self.value=dict(code=code,label=name,time=values['onset'],end_time=values['offset'],duration_s=values['duration'],created=True,event_id=uuid.uuid4().hex)
        except ValueError:
            self.error.setText(self.tx('请填写名称、正整数 Code 和有效时间；事件需在记录范围内，持续时间须大于零。','Enter a name, positive integer code and valid times within the recording; duration must be positive.'));return
        super().accept()


def current_events(pre):
    from .pretreat import arrays
    from .core import detect_events
    time,values=arrays(pre.record()['frame'],pre.config())
    return time,detect_events(time,values)


def update_events(pre,events,excluded):
    record=pre.record();config=pre.config();time,_=current_events(pre)
    events=sorted(copy.deepcopy(events),key=lambda e:e['time'])
    for i,event in enumerate(events):
        event['index']=i;event['row']=int(np.argmin(np.abs(time-event['time'])))
        if event.get('end_time') is not None:event['end_row']=int(np.argmin(np.abs(time-event['end_time'])))
    # Keep exclusion choices attached to event identities when rows move.
    config.excluded_events=[i+1 for i,e in enumerate(events) if e.get('event_id') in excluded]
    factor={'ms':.001,'s':1.,'min':60.,'h':3600.}[config.unit]
    for key in ('frame','result','base_result','bleach_result','motion_result'):
        frame=record.get(key)
        if frame is None:continue
        column=config.time_col if key=='frame' else 'Time(s)';scale=factor if key=='frame' else 1.
        frame.attrs.update(event_overrides=copy.deepcopy(events),event_time_column=column,event_time_factor=scale)
        if key!='frame':
            from .rwd_events import event_values
            frame['Events']=np.asarray(event_values(frame,'Events'))
    for key in ('details','bleach_details','motion_details'):
        if record.get(key) is not None:record[key]['rwd_events']=copy.deepcopy(events)
    record['statistics']=None
    if hasattr(pre,'research'):pre.research.frames={};pre.research._correlation_stale=True
    pre.refresh_event_table();pre.draw();pre.multi_preview.refresh(True);pre.statistics.render()
    pre.host.status.setText(pre.tx('事件已更新；已有拟合曲线保留，如需按新事件排除窗口请重新拟合。','Events updated. Existing fits are retained; refit to apply exclusion windows for the new events.'))


def event_edit_context(pre):
    time,events=current_events(pre)
    for e in events:e.setdefault('event_id','existing-'+str(e['index']))
    excluded={e['event_id'] for e in events if pre.config().excluded_events is None or e['index']+1 in pre.config().excluded_events}
    return time,events,excluded


def _add_event(pre,onset=None):
    if pre.busy() or not pre.record():return
    time,events,excluded=event_edit_context(pre);step=float(np.median(np.diff(time)))
    state=pre.multi_preview.canvas.cursors.state()['v'];cursors=[(n,float(e['value'])) for n,e in state.items()]
    start=float(onset) if onset is not None else cursors[0][1] if cursors else float(time[0])
    dialog=EventDialog(pre,events,start,step,cursors,(float(time[0]),float(time[-1]),float(time[-1]+step)),pre.tx)
    if dialog.exec_()!=W.QDialog.Accepted:return
    event=dialog.value;events.append(event);excluded.add(event['event_id']);update_events(pre,events,excluded)
    pre.log.add('pretreatment','add_event',dict(files=[pre.config().path],parameters=event))


def _delete_event(pre):
    if pre.busy() or not pre.record():return
    rows={index.row() for index in pre.event_table.selectionModel().selectedRows()}
    if not rows:return
    if not rows:return
    _,events,excluded=event_edit_context(pre);update_events(pre,[e for i,e in enumerate(events) if i not in rows],excluded)
    pre.log.add('pretreatment','delete_event',dict(files=[pre.config().path],parameters=[events[i] for i in sorted(rows)]))


def add_event(pre,onset=None):
    try:return _add_event(pre,onset)
    except Exception as error:pre.host.message(str(error))


def delete_event(pre):
    try:return _delete_event(pre)
    except Exception as error:pre.host.message(str(error))
