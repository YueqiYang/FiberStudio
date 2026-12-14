"""Copyable interval statistics with project persistence and CSV export."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from .adaptive import AutoTable
from PyQt5 import QtCore, QtGui, QtWidgets as W
from .display import WrappingLabel, NoWheelComboBox, HorizontalStrip, WorkspaceSplitter, WrappingPushButton, WrappingCheckBox, WrappingChannelChoices
from .core import parse_codes, detect_events
from .pretreat import arrays
from .pretreat_stats import calculate_statistics, COLUMNS


HEADERS={
    'animal':('动物 ID','Animal ID'),'session':('实验名称','Session'),
    "event_label":("事件标签","Event label"),
    "file":("文件","File"),"signal":("信号","Signal"),"metric":("指标","Metric"),
    "window":("区间名称","Window"),"event_number":("事件编号","Event number"),"event_code":("事件编码","Event code"),
    "event_time_s":("事件原始时间 (s)","Event time (s)"),"start_s":("区间开始 (s)","Start (s)"),
    "end_s":("区间结束 (s)","End (s)"),"duration_s":("区间时长 (s)","Window duration (s)"),"n":("有效点数","Valid N"),"mean":("均值","Mean"),
    "median":("中位数","Median"),"sd":("样本标准差","Sample SD"),"sem":("SEM","SEM"),
    "minimum":("最小值","Minimum"),"minimum_time_s":("最小值时间 (s)","Minimum time (s)"),
    "maximum":("最大值","Maximum"),"maximum_time_s":("最大值时间 (s)","Maximum time (s)"),
    "peak_to_peak":("峰峰值","Peak to peak"),"auc":("总AUC (信号·s)","Total AUC (signal·s)"),
    "positive_auc":("正AUC (信号·s)","Positive AUC (signal·s)"),"negative_auc":("负AUC (信号·s)","Negative AUC (signal·s)"),
    "integrated_duration_s":("有效积分时长 (s)","Integrated duration (s)"),"coverage":("积分覆盖率","Integral coverage"),
    "time_weighted_mean":("时间加权均值","Time-weighted mean"),"note":("备注","Note")}


class StatisticsChoices(WrappingChannelChoices):
    def sizeHint(self):
        return QtCore.QSize(0,max(28,self.layout().heightForWidth(max(1,self.width()))))
    def minimumSizeHint(self):return self.sizeHint()


class StatisticsActions(W.QWidget):
    def __init__(self):
        super().__init__();self.buttons=[];self.columns=0
        grid=W.QGridLayout(self);grid.setContentsMargins(0,0,0,0);grid.setSpacing(6)
        self.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Minimum)
    def addWidget(self,button):
        self.buttons.append(button);self.reflow()
    def reflow(self):
        columns=3 if self.width()>=700 else 2 if self.width()>=440 else 1
        grid=self.layout()
        for button in self.buttons:grid.removeWidget(button)
        for i,button in enumerate(self.buttons):grid.addWidget(button,i//columns,i%columns)
        for i in range(3):grid.setColumnStretch(i,1 if i<columns else 0)
        self.columns=columns;grid.invalidate();self.updateGeometry()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        columns=3 if self.width()>=700 else 2 if self.width()>=440 else 1
        if columns!=self.columns:self.reflow()


class CopyTable(AutoTable):
    def keyPressEvent(self,event):
        if event.matches(QtGui.QKeySequence.Copy):
            self.copy_selection();event.accept();return
        super().keyPressEvent(event)

    def copy_selection(self):
        selected={(i.row(),i.column()) for i in self.selectedIndexes()}
        if not selected:return
        rows=range(min(r for r,c in selected),max(r for r,c in selected)+1)
        columns=range(min(c for r,c in selected),max(c for r,c in selected)+1)
        lines=[]
        for row in rows:
            fields=[]
            for col in columns:
                item=self.item(row,col)
                fields.append(str(item.data(QtCore.Qt.UserRole)) if (row,col) in selected and item else "")
            lines.append("\t".join(fields))
        W.QApplication.clipboard().setText("\n".join(lines))


class StatisticsWorker(QtCore.QThread):
    completed=QtCore.pyqtSignal(object,object)
    def __init__(self,jobs,options):
        super().__init__();self.jobs=jobs;self.options=options
    def run(self):
        try:
            options=self.options;codes=parse_codes(options["codes"])
            metrics=(["dff"] if options["dff"] else [])+(["z"] if options["z"] else [])
            results=[]
            for index,table,events,details,path in self.jobs:
                if self.isInterruptionRequested():raise InterruptedError("Statistics cancelled / 已取消统计")
                curve=(details or {}).get("curve_processing",{})
                smoothing=options.get('smoothing');smoothing_note=''
                if smoothing:
                    from .curves import process_curves,settings
                    values=settings(dict(smoothing,smooth=True,downsample=False,trim=False,bad_intervals=[],antialias=False))
                    table,info=process_curves(table,values)
                    parameters=(f"cutoff_hz={values['cutoff_hz']:g}" if values['method']=='butterworth' else f"window_s={values['window_s']:g}"+(f", polynomial={values['polynomial']}" if values['method']=='savgol' else ''))
                    smoothing_note=f"Smoothed statistics: {values['method']}, {parameters} / 平滑后统计：{values['method']}, {parameters}"
                    if info['warnings']:smoothing_note+='; '+'; '.join(info['warnings'])
                frame=calculate_statistics(table,options["windows"],options["time_mode"],codes,metrics,
                    options["channels"],Path(path).stem,event_number=options.get("event_number"),
                    events_override=events,max_gap=curve.get("statistics_max_gap_s"),
                    forbidden=curve.get("source_time_gaps",()),cancelled=self.isInterruptionRequested,alignment=options.get("alignment","onset"),min_duration=options.get("min_duration",0),reject_overlap=options.get("reject_overlap",False))
                if smoothing_note and not frame.empty:frame['note']=frame['note'].map(lambda note:'; '.join(filter(None,(note,smoothing_note))))
                results.append((index,frame))
            self.completed.emit(results,None)
        except Exception as exc:self.completed.emit([],str(exc))


class StatisticsPanel(W.QWidget):
    def __init__(self,workspace):
        super().__init__();self.workspace=workspace;self.loading=True;self.bindings=[];self.worker=None;self._pending=False
        self.checks={};self.frame=pd.DataFrame(columns=COLUMNS);self.cursor_bindings={};self._cursor_updating=False
        self.smoothing=None;self.smoothing_parameters=None
        self.cursor_timer=QtCore.QTimer(self);self.cursor_timer.setSingleShot(True);self.cursor_timer.timeout.connect(self.calculate_from_cursors)
        workspace.canvas.cursors.changed.connect(self.cursor_changed)
        layout=W.QVBoxLayout(self);layout.setContentsMargins(5,5,5,5)
        from .display import WrappingChannelChoices
        options=StatisticsChoices();self.options_widget=options;row=options.layout()
        self.time_mode=NoWheelComboBox();self.time_mode.addItem("", "event");self.time_mode.addItem("", "absolute")
        time_label=self.label("区间时间基准","Window time basis");row.addWidget(time_label);row.addWidget(self.time_mode)
        codes_label=self.label("事件编码","Event codes");row.addWidget(codes_label);self.codes=W.QLineEdit("all");self.codes.setMaximumWidth(120);row.addWidget(self.codes)
        self.dff=W.QCheckBox("ΔF/F0 / ΔR/R0");self.dff.setChecked(True);self.z=W.QCheckBox("Z-score")
        row.addWidget(self.dff);row.addWidget(self.z)
        self.event=NoWheelComboBox();self.event.addItem("All events",None)
        event_label=self.label("事件选择","Event selection");row.addWidget(event_label);row.addWidget(self.event)
        if getattr(workspace,'aligned',False):
            for widget in (time_label,self.time_mode,codes_label,self.codes,event_label,self.event):widget.hide()
            self.time_basis_label=self.label('时间统一相对对齐事件 0 点 (s)','Time relative to alignment event 0 (s)')
            self.time_mode.setCurrentIndex(self.time_mode.findData('absolute'))
            sources=StatisticsChoices();self.sources_widget=sources;source_row=sources.layout()
            self.source_individual=WrappingCheckBox();self.source_mean=WrappingCheckBox()
            self.bindings.extend(((self.source_individual,'单条曲线（trial／文件）','Individual curves (trials / files)'),(self.source_mean,'平均曲线（描述性统计）','Mean curves (descriptive statistics)')))
            for box,source in ((self.source_individual,workspace.individual),(self.source_mean,workspace.mean)):
                box.setChecked(source.isChecked());box.toggled.connect(source.setChecked);source.toggled.connect(box.setChecked);source_row.addWidget(box)
            layout.addWidget(sources)
            layout.addWidget(self.time_basis_label)
        layout.addWidget(options)
        filters=W.QHBoxLayout();self.alignment=NoWheelComboBox();self.alignment.addItems(["Onset", "Offset"]);alignment_label=self.label("对齐起点 / 终点","Align onset / offset");filters.addWidget(alignment_label);filters.addWidget(self.alignment)
        self.min_duration=workspace.number(0.,0,86400)
        self.reject_overlap=WrappingCheckBox();self.bindings.append((self.reject_overlap,"剔除含其他事件起点的窗口","Reject windows containing other event onsets"));filters.addStretch();layout.addLayout(filters)
        if getattr(workspace,'aligned',False):
            for widget in (alignment_label,self.alignment,self.reject_overlap,self.min_duration):widget.hide()
        from .display import WrappingChannelChoices
        self.channel_widget=StatisticsChoices();self.channel_row=self.channel_widget.layout()
        self.all_channels=W.QCheckBox();self.bindings.append((self.all_channels,'全部通道','All channels'));self.channel_row.addWidget(self.all_channels)
        self.all_channels.toggled.connect(self.select_all_channels);layout.addWidget(self.channel_widget)
        self.windows=AutoTable(1,3);self.windows.setMaximumHeight(180);self.windows.setMinimumHeight(60)
        self.windows.setItem(0,0,W.QTableWidgetItem("Response"));self.windows.setItem(0,1,W.QTableWidgetItem("0"));self.windows.setItem(0,2,W.QTableWidgetItem("30"))
        self.windows.horizontalHeader().setSectionResizeMode(W.QHeaderView.Interactive)
        from .cursor_fields import CursorBoundaryDelegate
        self.boundary_delegate=CursorBoundaryDelegate(self);self.windows.setItemDelegate(self.boundary_delegate)
        layout.addWidget(self.windows)
        actions_widget=StatisticsActions();self.actions_widget=actions_widget
        actions=actions_widget
        actions.addWidget(self.button("添加区间","Add interval",self.add_window))
        actions.addWidget(self.button("删除区间","Remove interval",self.remove_window))
        actions.addWidget(self.workspace.register_selection_button("statistics",self.button("在预览图拖选","Select interval on preview",lambda:self.workspace.arm_selection("statistics"))))
        actions.addWidget(self.button("计算勾选文件的统计","Calculate for checked files",self.calculate))
        self.smooth_button=self.button('平滑后统计','Statistics after smoothing',self.calculate_smoothed);actions.addWidget(self.smooth_button)
        actions.addWidget(self.button("复制选中单元格","Copy selected cells",lambda:self.table.copy_selection()))
        actions.addWidget(self.button("复制全部（含表头）","Copy all with headers",self.copy_all));layout.addWidget(actions_widget)
        layout.addWidget(self.button("保存 CSV…","Save CSV…",self.save_csv))
        layout.addWidget(self.label("区间包含起止采样点；均值和SD使用有效实测点，SD采用ddof=1。并列极值取最早时间。事件模式的极值时间相对事件；整段模式使用记录原始时间。AUC按实际秒数积分，可在边界内插，但不跨缺失段或长采样中断。统计随项目保存，也可单独保存为 CSV。",
            "Endpoints are included. Mean/SD use observed valid samples; SD uses ddof=1. Tied extrema use the first time. Extremum times are event-relative or recording-absolute according to the mode. AUC uses seconds, interpolates interval boundaries, and never bridges missing samples or long gaps. Statistics are saved with projects and can also be saved as CSV."))
        self.status=self.label("计算后显示表格，可用Ctrl+C复制。","Calculate to view the table; use Ctrl+C to copy.");layout.addWidget(self.status)
        self.table=CopyTable();self.table.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(W.QAbstractItemView.ExtendedSelection);self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(W.QHeaderView.Interactive);layout.addWidget(self.table,1)
        layout.removeWidget(self.table)
        controls=W.QWidget();control_layout=W.QVBoxLayout(controls);control_layout.setSizeConstraint(W.QLayout.SetMinimumSize);control_layout.setContentsMargins(0,0,0,0)
        while layout.count():
            item=layout.takeAt(0)
            if item.widget() is not None:control_layout.addWidget(item.widget())
            elif item.layout() is not None:control_layout.addLayout(item.layout())
        self.controls_scroll=W.QScrollArea();self.controls_scroll.setWidgetResizable(True);self.controls_scroll.setFrameShape(W.QFrame.NoFrame);self.controls_scroll.setWidget(controls)
        self.controls_scroll.setMinimumHeight(140);self.table.setMinimumHeight(140)
        self.content_splitter=WorkspaceSplitter(QtCore.Qt.Vertical);self.content_splitter.addWidget(self.controls_scroll);self.content_splitter.addWidget(self.table);self.content_splitter.setSizes([320,240]);layout.addWidget(self.content_splitter)
        self.time_mode.currentIndexChanged.connect(self.changed);self.codes.textChanged.connect(self.changed)
        self.event.currentIndexChanged.connect(self.changed)
        self.dff.toggled.connect(self.changed);self.z.toggled.connect(self.changed);self.windows.cellChanged.connect(self.window_cell_changed)
        self.loading=False;self.translate()

    def tx(self,zh,en):return self.workspace.tx(zh,en)

    def label(self,zh,en):
        label=WrappingLabel();label.setWordWrap(True);self.bindings.append((label,zh,en));return label

    def button(self,zh,en,callback):
        button=WrappingPushButton();button.clicked.connect(callback);self.bindings.append((button,zh,en));return button

    def translate(self):
        for widget,zh,en in self.bindings:widget.setText(self.tx(zh,en))
        self.actions_widget.reflow()
        self.time_mode.setItemText(0,self.tx("相对每个事件","Relative to each event"));self.time_mode.setItemText(1,self.tx("记录绝对时间","Absolute recording time"))
        self.windows.setHorizontalHeaderLabels([self.tx("区间名称","Window"),self.tx("开始 (s)","Start (s)"),self.tx("结束 (s)","End (s)")])
        self.alignment.setItemText(0,self.tx("开始点","Onset"));self.alignment.setItemText(1,self.tx("结束点","Offset"))
        if getattr(self.workspace,"aligned",False):self.time_mode.setItemText(1,self.tx("对齐相对时间","Aligned relative time"));self.time_mode.setItemText(0,self.tx("相对对齐事件（0）","Relative to alignment event (0)"))
        self.refresh_events();self.update_window_height();self.render()

    def refresh_channels(self):
        names=list(dict.fromkeys(c.name for r in self.workspace.records for c in r["config"].channels if c.enabled))
        if names==list(self.checks):return
        selected={name for name,box in self.checks.items() if box.isChecked()}
        previous=set(self.checks);self.loading=True
        for box in self.checks.values():self.channel_row.removeWidget(box);box.hide();box.deleteLater()
        self.checks={}
        for name in names:
            box=W.QCheckBox(name);box.setChecked(name in selected or name not in previous);box.toggled.connect(self.changed)
            self.channel_row.addWidget(box);self.checks[name]=box
        self.loading=False;self.sync_all_channels();self.channel_widget.sync_height()

    def sync_all_channels(self):
        self.all_channels.blockSignals(True);self.all_channels.setChecked(bool(self.checks) and all(box.isChecked() for box in self.checks.values()));self.all_channels.setEnabled(bool(self.checks));self.all_channels.blockSignals(False)

    def select_all_channels(self,checked):
        for box in self.checks.values():
            box.blockSignals(True);box.setChecked(checked);box.blockSignals(False)
        self.changed()

    def busy(self):
        return self._pending or (self.worker is not None and self.worker.isRunning())

    def record_events(self,record):
        if "analysis_events" in record:return record["analysis_events"]
        t,e=arrays(record["frame"],record["config"]);return detect_events(t,e)

    def refresh_events(self):
        previous=self.event.currentData();old_loading=self.loading;self.loading=True
        self.event.clear();self.event.addItem(self.tx("全部匹配事件","All matching events"),None)
        record=self.workspace.record()
        if record:
            try:
                for event in self.record_events(record):
                    self.event.addItem(f"E{event['index']+1} · {event.get('label',event['code'])} · {event['time']:.4f} s",event['index']+1)
            except Exception:pass
        self.event.setCurrentIndex(max(0,self.event.findData(previous)))
        self.loading=old_loading

    def accept_span(self,start,end):
        origin=0.
        if self.time_mode.currentData()=="event":
            record=self.workspace.record();t,e=arrays(record["frame"],record["config"])
            codes=parse_codes(self.codes.text());number=self.event.currentData()
            events=[event for event in self.record_events(record) if (codes is None or event["code"] in codes) and (number is None or event["index"]+1==number)]
            if not events:
                self.workspace.host.message(self.tx("没有匹配事件，无法确定拖选的相对零点。","No matching event to anchor the selection."));return
            origin=events[0]["time"]
        if not self.windows.rowCount():self.add_window()
        row=max(0,self.windows.currentRow())
        self.windows.setItem(row,1,W.QTableWidgetItem(f"{start-origin:.8g}"));self.windows.setItem(row,2,W.QTableWidgetItem(f"{end-origin:.8g}"))
        self.status.setText(self.tx("已填入选区；事件模式以所选事件／首个匹配事件为零点。点击计算。","Interval filled; event mode uses the selected / first matching event as zero. Click Calculate."))

    def boundary_cursor_entries(self):
        entries=self.workspace.host.cursor_entries('v');result=[]
        for entry in entries:
            try:
                origin=self.cursor_origin(self.workspace.record()['config'].path)
                entry=dict(entry);entry['label']=f"V{entry['number']} = {entry['value']-origin:.10g} s"+(self.tx('（相对事件）',' (event-relative)') if origin else '')
                result.append(entry)
            except Exception as exc:self.status.setText(str(exc))
        return result

    def cursor_origin(self,path):
        if self.time_mode.currentData()=='absolute':return 0.
        record=next((r for r in self.workspace.records if r['config'].path==path),None)
        if record is None:raise ValueError(self.tx('Cursor来源文件未加载','Cursor source file is not loaded'))
        codes=parse_codes(self.codes.text());number=self.event.currentData()
        events=[event for event in self.record_events(record) if (codes is None or event['code'] in codes) and (number is None or event['index']+1==number)]
        if not events:raise ValueError(self.tx('没有匹配事件，无法换算Cursor相对时间','No matching event for a cursor-relative boundary'))
        return float(events[0]['time'])

    def assign_cursor_boundary(self,row,column,entry,follow):
        if column not in (1,2) or row>=self.windows.rowCount():return
        try:
            path=self.workspace.record()['config'].path;value=entry['value']-self.cursor_origin(path)
            self.cursor_bindings.pop((row,column),None)
            if follow:self.cursor_bindings[row,column]=dict(row=row,column=column,number=entry['number'],scope=entry['scope'],path=path)
            self._cursor_updating=True;self.windows.setItem(row,column,W.QTableWidgetItem(f'{value:.10g}'));self._cursor_updating=False
            self.update_binding_tooltips();self.changed()
            if follow:self.cursor_timer.start(350)
        except Exception as exc:self._cursor_updating=False;self.workspace.host.message(str(exc))

    def unbind_cursor_boundary(self,row,column):
        self.cursor_bindings.pop((row,column),None);self.update_binding_tooltips()

    def update_binding_tooltips(self):
        # ToolTipRole changes emit cellChanged too; they are not user edits.
        blocked=self.windows.blockSignals(True)
        try:
            for row in range(self.windows.rowCount()):
                for column in (1,2):
                    item=self.windows.item(row,column);binding=self.cursor_bindings.get((row,column))
                    if item:item.setToolTip((self.tx('跟随 Cursor V','Following cursor V')+str(binding['number'])) if binding else self.tx('单次赋值；可点击右下角选择Cursor','One-shot value; click the lower-right corner for cursors'))
        finally:self.windows.blockSignals(blocked)

    def window_cell_changed(self,row,column):
        if self.loading:return
        if not self._cursor_updating:self.cursor_bindings.pop((row,column),None)
        self.changed()

    def refresh_cursor_bindings(self):
        if not self.cursor_bindings:return
        managers=[self.workspace.canvas.cursors,self.workspace.multi_preview.canvas.cursors]
        self._cursor_updating=True;self.windows.blockSignals(True)
        try:
            for (row,column),binding in list(self.cursor_bindings.items()):
                record=next((manager.states.get(binding['scope'],{}).get('v',{}).get(str(binding['number'])) for manager in managers if str(binding['number']) in manager.states.get(binding['scope'],{}).get('v',{})),None)
                if record is None:continue
                try:value=record['value']-self.cursor_origin(binding['path'])
                except ValueError:continue
                item=self.windows.item(row,column)
                if item:item.setText(f'{value:.10g}')
        finally:self.windows.blockSignals(False);self._cursor_updating=False
        self.update_binding_tooltips()

    def cursor_changed(self,direction,number,value,manager=None):
        if direction!='v' or self.loading:return
        scope=(manager or self.workspace.canvas.cursors).scope
        matches=[key for key,binding in self.cursor_bindings.items() if binding['scope']==scope and binding['number']==number]
        if not matches:return
        if not np.isfinite(value):
            for key in matches:self.cursor_bindings.pop(key,None)
            self.update_binding_tooltips();return
        self.refresh_cursor_bindings();self.changed();self.cursor_timer.start(350)

    def calculate_from_cursors(self):
        if not self.cursor_bindings:return
        if self.workspace.busy() or any(manager.drag is not None for manager in (self.workspace.canvas.cursors,self.workspace.multi_preview.canvas.cursors)):self.cursor_timer.start(100);return
        self.calculate(quiet=True,smoothing=self.smoothing)

    def changed(self,*_):
        self.sync_all_channels()
        if self.loading:return
        if not self._cursor_updating:self.refresh_cursor_bindings()
        for record in self.workspace.records:record["statistics"]=None
        self.frame=pd.DataFrame(columns=COLUMNS);self.render()
        self.status.setText(self.tx("统计设置已更改，请点击计算。","Statistics settings changed; click Calculate."))

    def update_window_height(self):
        header=self.windows.horizontalHeader()
        row_height=sum(self.windows.rowHeight(row) for row in range(self.windows.rowCount()))
        height=max(header.height(),header.sizeHint().height())+row_height+2*self.windows.frameWidth()+4
        if header.length()+self.windows.verticalHeader().width()+2*self.windows.frameWidth()>self.windows.width():height+=self.windows.horizontalScrollBar().sizeHint().height()
        if self.windows.height()!=height:self.windows.setFixedHeight(height)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'windows'):QtCore.QTimer.singleShot(0,self.update_window_height)

    def add_window(self):
        self.loading=True;r=self.windows.rowCount();self.windows.insertRow(r)
        for c,value in enumerate((f"Window {r+1}","0","30")):self.windows.setItem(r,c,W.QTableWidgetItem(value))
        self.loading=False;self.update_window_height();self.changed()

    def remove_window(self):
        row=self.windows.currentRow()
        if row>=0:
            self.windows.removeRow(row)
            self.cursor_bindings={(r-(r>row),c):dict(binding,row=r-(r>row)) for (r,c),binding in self.cursor_bindings.items() if r!=row}
            self.update_window_height();self.changed()

    def options(self):
        windows=[]
        for r in range(self.windows.rowCount()):
            values=[self.windows.item(r,c).text() if self.windows.item(r,c) else "" for c in range(3)]
            a,b=float(values[1]),float(values[2])
            if not np.isfinite([a,b]).all() or b<=a:raise ValueError(self.tx("统计区间结束须大于开始。","Window end must exceed start."))
            windows.append(dict(label=values[0] or f"Window {r+1}",start=a,end=b))
        aligned=getattr(self.workspace,'aligned',False)
        return dict(alignment="offset" if not aligned and self.alignment.currentIndex()==1 else "onset",min_duration=0 if aligned else self.min_duration.value(),reject_overlap=False if aligned else self.reject_overlap.isChecked(),windows=windows,time_mode='absolute' if aligned else self.time_mode.currentData(),codes='all' if aligned else self.codes.text(),event_number=None if aligned else self.event.currentData(),
                    dff=self.dff.isChecked(),z=self.z.isChecked(),channels=[n for n,b in self.checks.items() if b.isChecked()],smoothing=self.smoothing)

    def restore_options(self,state):
        self.loading=True
        self.smoothing=state.get('smoothing');self.smoothing_parameters=state.get('smoothing_parameters',self.smoothing)
        self.alignment.setCurrentIndex(1 if state.get("alignment")=="offset" else 0);self.min_duration.setValue(state.get("min_duration",0));self.reject_overlap.setChecked(state.get("reject_overlap",False))
        self.time_mode.setCurrentIndex(max(0,self.time_mode.findData('absolute' if getattr(self.workspace,'aligned',False) else state.get("time_mode","event"))))
        self.codes.setText(state.get("codes","all"));self.dff.setChecked(state.get("dff",True));self.z.setChecked(state.get("z",False))
        self.windows.setRowCount(0)
        for r,window in enumerate(state.get("windows",[dict(label="Response",start=0,end=30)])):
            self.windows.insertRow(r)
            for c,value in enumerate((window["label"],window["start"],window["end"])):self.windows.setItem(r,c,W.QTableWidgetItem(str(value)))
        for name,box in self.checks.items():box.setChecked(name in state.get("channels",list(self.checks)))
        self.event.setCurrentIndex(max(0,self.event.findData(state.get("event_number"))))
        self.cursor_bindings={(int(b["row"]),int(b["column"])):dict(b) for b in state.get("cursor_bindings",[]) if int(b["row"])<self.windows.rowCount() and int(b["column"]) in (1,2)}
        self.loading=False;self.sync_all_channels();self.refresh_cursor_bindings();self.update_window_height();self.render()

    def calculate_smoothed(self):
        if self.workspace.busy():return
        from .smoothing_ui import StatisticsSmoothingDialog
        record=self.workspace.record();values=self.smoothing_parameters or (record['config'].curve if record else None)
        dialog=StatisticsSmoothingDialog(self,values)
        if dialog.exec_()!=W.QDialog.Accepted:return
        self.smoothing_parameters=dialog.values
        self.calculate(smoothing=dialog.values)

    def calculate(self,*_,quiet=False,smoothing=None):
        pre=self.workspace
        if pre.busy():return
        if pre.channel() and not pre.apply_channel():return
        try:
            pre.curves.commit_current()
            if hasattr(self.workspace,"ensure_current"):self.workspace.ensure_current()
            options=self.options();options['smoothing']=smoothing;parse_codes(options["codes"])
            if not options["windows"] or not (options["dff"] or options["z"]) or not options["channels"]:
                raise ValueError(self.tx("请选择区间、通道和ΔF/F0或Z-score。","Select intervals, channels and ΔF/F0 or Z-score."))
            jobs=[]
            from .analysis_scope import analysis_indices
            indices=getattr(self,'_last_analysis_scope',None) if quiet else analysis_indices(pre)
            if indices is None:
                if not quiet:return
                indices=[i for i in range(len(pre.records)) if pre.files.item(i) is not None and pre.files.item(i).checkState()==QtCore.Qt.Checked]
            self._last_analysis_scope=indices
            for i,record in enumerate(pre.records):
                if i not in indices:continue
                if not (pre.files.item(i) is not None and pre.files.item(i).checkState()==QtCore.Qt.Checked):continue
                if record["result"] is None:raise ValueError(self.tx("请先完成预处理并应用曲线加工。","Complete pretreatment and apply curve processing first."))
                jobs.append((i,record["result"],self.record_events(record),record["details"],record["config"].path))
            if not jobs:raise ValueError(self.tx("请勾选文件。","Check files to analyze."))
            self.smoothing=smoothing
            self._pending=True
            self._calculation_options=options
            self.worker=StatisticsWorker(jobs,options)
            self._quiet=quiet
            for widget in (self,pre.files,pre.side_tabs,pre.mode,pre.host.mode,pre.host.file_menu_button,pre.curves,pre.run_button,pre.levels_button,pre.motion_button,pre.export_button):widget.setEnabled(False)
            pre.cancel_button.setEnabled(True)
            self.status.setText(self.tx("正在计算…","Calculating…"));pre.host.status.setText(self.tx("正在计算区间统计…","Calculating interval statistics…"))
            self.worker.completed.connect(self.calculated);self.worker.start()
        except Exception as exc:
            if not quiet:pre.host.message(str(exc))
            self.status.setText(str(exc))

    def calculated(self,results,error):
        pre=self.workspace
        for widget in (self,pre.files,pre.side_tabs,pre.mode,pre.host.mode,pre.host.file_menu_button,pre.curves,pre.run_button,pre.levels_button,pre.motion_button,pre.export_button):widget.setEnabled(True)
        pre.cancel_button.setEnabled(False)
        try:obsolete=self._calculation_options!=self.options()
        except (ValueError,TypeError):obsolete=True
        if obsolete and self.cursor_bindings:
            self._pending=False;self.cursor_timer.start(100);return
        if error:
            self._pending=False
            from .activity_log import record_analysis
            record_analysis(pre,'statistics',getattr(self,'_calculation_options',{}),error=error)
            self.status.setText(error);pre.host.status.setText(error)
            if not self._quiet and not self.worker.isInterruptionRequested():pre.host.message(error)
            return
        for index,frame in results:pre.records[index]["statistics"]=pre.annotate_frame(frame) if hasattr(pre,"annotate_frame") else frame
        self.render()
        message=self.tx("平滑后统计完成，表格行数：","Smoothed statistics complete; rows: ") if self.smoothing else self.tx("统计完成，表格行数：","Statistics complete; rows: ")
        message+=str(len(self.frame))
        if self.frame.empty:message=self.tx("没有匹配事件或已计算的指标；可改用记录绝对时间，或先计算所选ΔF/F0／Z-score。","No matching events or calculated metrics. Try absolute time or calculate the chosen ΔF/F0 / Z-score first.")
        from .activity_log import record_analysis
        record_analysis(pre,'statistics',getattr(self,'_calculation_options',{}),{'rows':len(self.frame),'files':[pre.records[index]['config'].path for index,_ in results]})
        self.status.setText(message);pre.host.status.setText(message)
        self._pending=False

    def render(self):
        from .table_identity import identity_first
        frames=[identity_first(r['statistics'],self.workspace,record=r) for i,r in enumerate(self.workspace.records) if r.get('statistics') is not None and (self.workspace.files.item(i) is not None and self.workspace.files.item(i).checkState()==QtCore.Qt.Checked)]
        self.frame=pd.concat(frames,ignore_index=True) if frames else pd.DataFrame(columns=['animal','session']+COLUMNS)
        columns=[c for c in ('animal','session') if c in self.frame]+COLUMNS
        if {'start_s','end_s'}.issubset(self.frame.columns):
            self.frame['duration_s']=self.frame['end_s']-self.frame['start_s']
        self.table.setColumnCount(len(columns));self.table.setRowCount(len(self.frame))
        self.table.setHorizontalHeaderLabels([self.tx(*HEADERS[c]) for c in columns])
        for r,row in self.frame.iterrows():
            for c,name in enumerate(columns):
                value=row[name]
                text="" if pd.isna(value) else str(value)
                if name=="note" and text:
                    text="; ".join(self.tx(*(p.split(" / ",1)[::-1] if " / " in p else (p,p))) for p in text.split("; "))
                item=W.QTableWidgetItem(format(value,".6g") if isinstance(value,(int,float,np.number)) and np.isfinite(value) else text)
                item.setData(QtCore.Qt.UserRole,text);item.setToolTip(text);self.table.setItem(r,c,item)
        for c,name in enumerate(columns):
            self.table.horizontalHeaderItem(c).setToolTip(self.tx(*HEADERS[name]))
        self.table.horizontalHeaderItem(columns.index('auc')).setToolTip(self.tx('整个选定区间的有符号积分：总AUC = 正AUC + 负AUC；不跨越缺失段。','Signed integral over the selected window: total AUC = positive AUC + negative AUC; gaps are excluded.'))

    def copy_all(self):
        columns=[c for c in ('animal','session') if c in self.frame]+COLUMNS
        frame=self.frame.reindex(columns=columns).copy()
        frame.rename(columns={c:self.tx(*HEADERS[c]) for c in columns},inplace=True)
        W.QApplication.clipboard().setText(frame.to_csv(sep="\t",index=False,na_rep=""))

    def save_csv(self):
        from .table_export import save_csv
        columns=[c for c in ('animal','session') if c in self.frame]+COLUMNS
        save_csv(self,self.frame.reindex(columns=columns),self.tx,'interval_statistics.csv',
                 [self.tx(*HEADERS[c]) for c in columns])

    def snapshot(self):
        try:return dict(self.options(),smoothing_parameters=self.smoothing_parameters,cursor_bindings=list(self.cursor_bindings.values()))
        except (ValueError,TypeError):return None


def statistics_records(frame):
    return json.loads(frame.to_json(orient="records")) if frame is not None else None
