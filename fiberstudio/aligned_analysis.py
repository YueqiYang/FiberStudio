"""Reuse post-processing analysis panels on event-aligned matrices, without re-normalizing."""
import json
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pandas as pd
from PyQt5 import QtCore,QtWidgets as W
from matplotlib.widgets import SpanSelector
from .pretreat import Config,Channel
from .statistics_ui import StatisticsPanel
from .display import WrappingLabel, CollapsiblePanel, WrappingPushButton, WrappingChannelChoices, WrappingCheckBox
from .research_ui import ResearchPanel
from .cursor_fields import CursorValueSpinBox
from .display import NoWheelComboBox


def aligned_records(result,grand_mean=False):
    units={};time=next(iter(result.channels.values())).time if result.channels else np.array([])
    for channel in result.channels.values():
        base=channel.name
        for suffix in (' | dF_F0',' | dR_R0',' | zscore'):
            if base.endswith(suffix):base=base[:-len(suffix)];break
        column=base+(' | processed' if channel.metric=='power' else ' | zscore' if channel.metric=='z' else ' | dR_R0' if 'dR_R0' in channel.name else ' | dF_F0')
        if grand_mean:
            source=channel.metadata[0]['file'] if result.settings.trial_batch and channel.metadata else 'grand'
            units.setdefault(('grand',source),dict(metadata=dict(animal='Grand mean (descriptive only)',file=source,event_number=1,event_code=1,event_label='Mean',onset_s=0),columns={}))['columns'][column]=channel.mean
        else:
            for row,metadata in zip(channel.matrix,channel.metadata):
                key=(metadata['file'],metadata.get('sheet'),metadata['animal'],metadata['event_number'],metadata['onset_s'])
                units.setdefault(key,dict(metadata=metadata,columns={}))['columns'][column]=row
    records=[];metadata=[]
    for i,unit in enumerate(units.values()):
        m=unit['metadata'];prefix='Mean_all' if grand_mean else re.sub(r'[^\w-]+','_',str(m['animal']))[:40]+f"_E{m['event_number']}";identity=prefix+'_'+hashlib.sha256(repr((m['file'],m['animal'],m['event_number'],m['onset_s'])).encode()).hexdigest()[:12];path=identity+'.csv';events=np.zeros(len(time),int)
        if len(time) and np.isclose(time[int(np.argmin(abs(time)))],0):events[int(np.argmin(abs(time)))]=max(1,int(m.get('event_code',1)))
        columns={'Time(s)':time,'Events':events,**unit['columns']};table=pd.DataFrame(columns,copy=False)
        table.attrs["spectral_power"]=result.settings.input_kind=="power"
        names=list(dict.fromkeys(c.rsplit(' | ',1)[0] for c in unit['columns']));config=Config(path,'Time(s)','Events',unit='s',channels=[Channel(name,region='aligned') for name in names])
        config.curve={}
        records.append(dict(config=config,frame=table,result=table,details={'curve_processing':{'statistics_max_gap_s':float(np.median(np.diff(time)))*5 if len(time)>1 else None}},statistics=None,status='',descriptive_only=grand_mean,aligned_identity=m,analysis_events=[dict(index=int(m.get('event_number',1))-1,code=int(m.get('event_code',1)),label=m.get('event_label',''),time=0.)]))
        condition=(str(m.get('event_label') or m.get('event_code',1)) if result.settings.mode=='trials' else 'A')
        if m.get('condition') is not None:condition=m['condition']
        metadata.append(dict(file=identity,animal=m['animal'],session=m.get('session',m['file']),condition=condition))
    return records,metadata


class AlignedWorkspace(W.QWidget):
    aligned=True
    def __init__(self,host):
        super().__init__();self.host=host;self.records=[];self.current=-1;self.result=None;self.loading=False;self.selector=None;self.selection_buttons={};self.pending_state=None;self._selection_state=(True,False)
        self.canvas=host.mean_canvas;self.multi_preview=SimpleNamespace(canvas=host.mean_canvas)
        # The shared statistics panel needs operation controls, not a second preprocessing UI.
        for name in ('side_tabs','mode','run_button','levels_button','motion_button','export_button','cancel_button'):setattr(self,name,W.QWidget(self));getattr(self,name).hide()
        self.curves=W.QWidget(self);self.curves.hide();self.curves.commit_current=lambda:None
        shell=W.QVBoxLayout(self);shell.setContentsMargins(0,0,0,0)
        self.scroll=W.QScrollArea();self.scroll.setWidgetResizable(True);self.scroll.setFrameShape(W.QFrame.NoFrame);shell.addWidget(self.scroll)
        content=W.QWidget();self.scroll.setWidget(content);outer=W.QVBoxLayout(content);outer.setContentsMargins(3,3,3,3)
        selection=W.QWidget();root=W.QVBoxLayout(selection);root.setContentsMargins(0,0,0,0)
        self.note=WrappingLabel();self.note.setWordWrap(True);root.addWidget(self.note)
        source_choices=WrappingChannelChoices();row=source_choices.layout();self.individual=WrappingCheckBox();self.individual.setChecked(True);self.mean=WrappingCheckBox();row.addWidget(self.individual);row.addWidget(self.mean);self.info=WrappingPushButton();self.info.clicked.connect(lambda:self.research.edit_metadata());row.addWidget(self.info);root.addWidget(source_choices)
        self.files=W.QListWidget();self.files.setMinimumHeight(65);self.files.setMaximumHeight(115);root.addWidget(self.files)
        self.selection_panel=CollapsiblePanel(selection);outer.addWidget(self.selection_panel)
        self.statistics=StatisticsPanel(self);self.statistics.time_mode.setCurrentIndex(self.statistics.time_mode.findData('absolute'))
        self.research=ResearchPanel(self);self.research.setMinimumHeight(500);outer.addWidget(self.research,1)
        self.individual.toggled.connect(self.rebuild);self.mean.toggled.connect(self.rebuild);self.files.currentRowChanged.connect(self.select_file);self.files.itemChanged.connect(lambda *_:self.statistics.render() if not self.loading else None)
        self.translate()
    def tx(self,z,e):return z if self.host.lang=='zh' else e
    def number(self,value=0.,minimum=-1e12,maximum=1e12,cursor_kind='any'):
        widget=CursorValueSpinBox(self.host.cursor_entries,cursor_kind);widget.setRange(minimum,maximum);widget.setDecimals(5);widget.setValue(value);widget.setKeyboardTracking(False);return widget
    def button(self,z,e,callback):
        button=WrappingPushButton(self.tx(z,e));button.clicked.connect(callback);return button
    def register_selection_button(self,key,button):button.setCheckable(True);self.selection_buttons[key]=button;return button
    def channel(self):return None
    def apply_channel(self):return True
    def record(self):return self.records[self.current] if 0<=self.current<len(self.records) else None
    def config(self):return self.record()['config'] if self.record() else None
    def ensure_current(self):
        if self.result is None or self.host.result is not self.result:raise ValueError("Alignment is stale; run alignment first / 对齐结果已失效，请先运行对齐")

    def choose_analysis_scope(self):
        checked=[i for i in range(len(self.records)) if self.files.item(i) is not None and self.files.item(i).checkState()==QtCore.Qt.Checked]
        if self.result is None or self.result.settings.mode!='trials' or not self.result.settings.trial_batch:return checked
        source=self.host.current_source()
        box=W.QMessageBox(self);box.setWindowTitle(self.tx('计算范围','Calculation scope'))
        box.setText(self.tx('选择计算当前文件或勾选文件。','Calculate the current file or checked files.'))
        if source:box.setInformativeText(self.tx('当前文件：','Current file: ')+source.path)
        current=box.addButton(self.tx('当前文件','Current file'),W.QMessageBox.ActionRole);current.setEnabled(source is not None)
        selected=box.addButton(self.tx('勾选文件','Checked files'),W.QMessageBox.ActionRole)
        cancel=box.addButton(self.tx('取消','Cancel'),W.QMessageBox.RejectRole);box.setDefaultButton(cancel);box.exec_()
        if box.clickedButton() is current:paths={source.path}
        elif box.clickedButton() is selected:paths={s.path for s in self.host.sources if s.included}
        else:return None
        return [i for i in checked if self.records[i]['aligned_identity']['file'] in paths]
    def annotate_frame(self,frame):
        if frame.empty or 'file' not in frame:return frame
        frame=frame.copy();identities={Path(r['config'].path).stem:r['aligned_identity'] for r in self.records}
        keys=frame.file.map(lambda value:Path(str(value)).stem)
        for column,field,default in [('event_code','event_code',1),('event_label','event_label','')]:
            frame[column]=keys.map(lambda key:identities.get(key,{}).get(field,default))
        if 'event_time_s' in frame:frame['event_time_s']=0.
        return frame
    def busy(self):return self.statistics.busy() or (self.research.worker is not None and self.research.worker.isRunning()) or (self.research.kinetic.worker is not None and self.research.kinetic.worker.isRunning())
    def translate(self):
        self.selection_panel.set_title(self.tx('选择分析曲线','Curves to analyze'))
        self.note.setText(self.tx('使用对齐后的单trial／文件曲线，不重复计算ΔF/F0。trial与原动物、原文件及事件保持对应；总体均值仅作描述性分析。时间0为对齐事件。','Analyze aligned trial/file curves without repeating normalization. Trials retain animal, source-file and event identities. Grand means are descriptive only. Time zero is the alignment event.'))
        self.individual.setText(self.tx('单条曲线（trial／文件）','Individual curves (trials / files)'));self.mean.setText(self.tx('平均曲线（仅描述）','Mean curves (descriptive only)'));self.info.setText(self.tx('动物／条件与试次信息…','Animal / condition / trial information…'));self.statistics.translate();self.research.translate()
    def load_result(self,result):
        if self.busy():raise ValueError('Finish aligned analyses before changing inputs / 请先结束对齐后分析')
        self.result=result;self.rebuild()
    def rebuild(self,*_):
        if self.loading or self.result is None:return
        if self.busy():
            self.loading=True;self.individual.setChecked(self._selection_state[0]);self.mean.setChecked(self._selection_state[1]);self.loading=False;return
        self._selection_state=(self.individual.isChecked(),self.mean.isChecked())
        self.statistics._last_analysis_scope=None
        old_meta={m['file']:m for m in self.research.metadata()};self.records=[];meta=[]
        for enabled,mean in [(self.individual.isChecked(),False),(self.mean.isChecked(),True)]:
            if enabled:
                records,metadata=aligned_records(self.result,mean);self.records.extend(records);meta.extend(metadata)
        self.loading=True;self.files.clear()
        for i,r in enumerate(self.records):
            m=r['aligned_identity'];item=W.QListWidgetItem(f"{m['animal']} · E{m['event_number']} · {m.get('event_label') or m.get('event_code')}");item.setCheckState(QtCore.Qt.Checked);self.files.addItem(item)
        self.loading=False;self.current=0 if self.records else -1;self.files.setCurrentRow(self.current)
        available={c.metric for c in self.result.channels.values()};self.statistics.loading=True;self.statistics.dff.setText("Band power" if "power" in available else "ΔF/F0 / ΔR/R0");self.statistics.dff.setChecked(bool({"dff","power"} & available));self.statistics.z.setChecked("z" in available and not {"dff","power"} & available);self.statistics.loading=False
        self.research.correlation_metric.blockSignals(True);self.research.correlation_metric.setCurrentIndex(self.research.correlation_metric.findData("processed" if "power" in available else "dff" if "dff" in available else "z"));self.research.correlation_metric.blockSignals(False)
        self.research.meta.setRowCount(0);self.research.saved_metadata={m['file']:old_meta.get(m['file'],m) for m in meta};self.research.frames={};self.research.kinetic.summary=pd.DataFrame();self.research.kinetic.fits=pd.DataFrame();self.research.refresh();self.research.kinetic.refresh();self.statistics.refresh_channels();self.statistics.refresh_events();self.statistics.render();self.research.refresh_results()
        if self.pending_state is not None:
            state=self.pending_state;self.pending_state=None;self.research.restore(state.get('research',{}))
            if 'checked' in state:
                for i,r in enumerate(self.records):self.files.item(i).setCheckState(QtCore.Qt.Checked if Path(r['config'].path).stem in state['checked'] else QtCore.Qt.Unchecked)
            if state.get('statistics_options'):self.statistics.restore_options(state['statistics_options'])
            for r,rows in zip(self.records,state.get('statistics',[])):r['statistics']=pd.DataFrame(rows) if rows is not None else None
            self.statistics.render()
            from .activity_log import restore_legacy_analysis_summary
            restore_legacy_analysis_summary(self)
    def select_file(self,index):
        if self.loading:return
        self.current=index;self.statistics.refresh_events()
    def arm_selection(self,target):
        if self.selector is not None:self.selector.set_active(False);self.selector=None;return
        if self.result is None or not self.host.mean_fig.axes:return
        self.host.tabs.setCurrentWidget(self.host.pages['mean_tab']);axis=self.host.mean_fig.axes[0]
        self.selector=SpanSelector(axis,self.selected_span,'horizontal',useblit=False,button=1,props={'alpha':.2,'facecolor':'#748b77'})
    def selected_span(self,start,end):
        factor=self.canvas.cursors.factor;self.statistics.accept_span(start*factor,end*factor)
        if self.selector:self.selector.set_active(False);self.selector=None
        for button in self.selection_buttons.values():button.setChecked(False)
        self.host.tabs.setCurrentWidget(self);self.research.tabs.setCurrentIndex(0)
    def snapshot(self):
        return dict(selection_expanded=self.selection_panel.toggle.isChecked(),checked=[Path(r['config'].path).stem for i,r in enumerate(self.records) if (self.files.item(i) is not None and self.files.item(i).checkState()==QtCore.Qt.Checked)],individual=self.individual.isChecked(),mean=self.mean.isChecked(),research=self.research.snapshot(),statistics_options=self.statistics.snapshot(),statistics=[json.loads(r['statistics'].to_json(orient='records')) if r.get('statistics') is not None else None for r in self.records])
    def restore(self,state):
        self.selection_panel.set_expanded(state.get('selection_expanded',True))
        self.pending_state=state;self.loading=True;self.individual.setChecked(state.get('individual',not state.get('grand_mean',False)));self.mean.setChecked(state.get('mean',state.get('grand_mean',False)));self.loading=False
    def clear(self):
        if self.busy():
            self.result=None;self.note.setText(self.tx("对齐结果已失效，请先重新对齐。","Alignment is stale; run alignment again."));return
        self.result=None;self.records=[];self.loading=True;self.files.clear();self.loading=False;self.current=-1;self.research.refresh();self.statistics.render()
