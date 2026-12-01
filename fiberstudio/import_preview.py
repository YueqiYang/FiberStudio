"""Explicit row/mapping preview shared by both analysis and pretreatment."""
import csv
import itertools
from pathlib import Path
import pandas as pd
import numpy as np
from PyQt5 import QtCore, QtWidgets as W
from .core import read_table, guess_columns, _rwd_metadata, _rwd_header
from .display import WrappingLabel, NoWheelComboBox, ClickWheelSpinBox


def raw_preview(path,sheet=None,limit=30):
    if Path(path).suffix.lower()==".xlsx":
        return pd.read_excel(path,sheet_name=sheet if sheet is not None else 0,header=None,nrows=limit,engine="openpyxl").fillna("")
    for encoding in ("utf-8-sig","gb18030","utf-16"):
        try:
            with open(path,encoding=encoding,newline="") as stream:
                first,second=stream.readline(),stream.readline()
                sample=second if _rwd_metadata(first) else first
                try:delimiter=csv.Sniffer().sniff(sample,delimiters=",\t;").delimiter
                except csv.Error:delimiter="," 
                stream.seek(0)
                if _rwd_metadata(first):
                    stream.readline();rows=[[first.rstrip("\r\n")]]+list(itertools.islice(csv.reader(stream,delimiter=delimiter),limit-1))
                else:rows=list(itertools.islice(csv.reader(stream,delimiter=delimiter),limit))
            return pd.DataFrame(rows).fillna("")
        except UnicodeError:continue
    raise ValueError("Cannot decode file / 文件编码无法识别")


class ImportPreview(W.QDialog):
    def __init__(self,parent,path,sheet=None,lang="zh",allow_no_events=False):
        super().__init__(parent);self.path=path;self.sheet=sheet;self.lang=lang;self.allow_no_events=allow_no_events;self.preset=None
        self.setWindowTitle(self.tx("导入预览 · ","Import preview · ")+Path(path).name);self.resize(1050,720)
        layout=W.QVBoxLayout(self)
        note=WrappingLabel(self.tx("行号从1开始。指定表头行与数据起始行；预览只显示前30行。Inper预设：第1行表头、天:时:分:秒时间、多列Marker起点合并。RWD预设：第2行表头、第3行数据、ms、空事件按0处理。",
            "Rows are numbered from 1. Choose header and first data row; previews show up to 30 rows. Inper: header row 1, day:hour:minute:second, independent marker onsets. RWD preset: header row 2, data row 3, ms, blank events = 0."));note.setWordWrap(True);layout.addWidget(note)
        row=W.QHBoxLayout();layout.addLayout(row)
        self.header=ClickWheelSpinBox();self.header.setRange(1,100000)
        self.start=ClickWheelSpinBox();self.start.setRange(2,100001);self.start.setValue(2)
        row.addWidget(W.QLabel(self.tx("表头行","Header row")));row.addWidget(self.header)
        row.addWidget(W.QLabel(self.tx("数据起始行","First data row")));row.addWidget(self.start)
        self.delimiter=NoWheelComboBox()
        for name,value in ((self.tx("自动分隔符","Auto delimiter"),None),(",",","),("Tab","\t"),(";",";")):self.delimiter.addItem(name,value)
        row.addWidget(self.delimiter)
        row.addStretch()
        presets=W.QHBoxLayout();layout.addLayout(presets)
        preset=W.QPushButton(self.tx("RWD 格式","RWD preset"));preset.clicked.connect(self.rwd);presets.addWidget(preset)
        self.inper_button=W.QPushButton(self.tx('Inper 格式','Inper preset'));self.inper_button.clicked.connect(self.inper);presets.addWidget(self.inper_button)
        refresh=W.QPushButton(self.tx("刷新预览","Refresh preview"));refresh.clicked.connect(self.refresh);presets.addWidget(refresh);presets.addStretch()
        self.directory_identity=W.QCheckBox(self.tx("RWD：自动从上上级目录名提取动物 ID 和 session","RWD: extract animal ID and session from grandparent folder"))
        self.directory_identity.setChecked(True);layout.addWidget(self.directory_identity)
        self.directory_identity_note=WrappingLabel();layout.addWidget(self.directory_identity_note)
        self.directory_identity.toggled.connect(self.refresh)
        self.tabs=W.QTabWidget();layout.addWidget(self.tabs,1)
        self.raw=W.QTableWidget();self.parsed=W.QTableWidget()
        for table,label in ((self.raw,self.tx("原文件行号预览","Original rows")),(self.parsed,self.tx("读取结果预览","Parsed data"))):
            table.setEditTriggers(W.QAbstractItemView.NoEditTriggers);table.horizontalHeader().setSectionResizeMode(W.QHeaderView.Interactive);self.tabs.addTab(table,label)
        self.populate(self.raw,raw_preview(path,sheet))
        mapping=W.QHBoxLayout();layout.addLayout(mapping)
        self.time=NoWheelComboBox();self.event=NoWheelComboBox();self.unit=NoWheelComboBox();self.unit.addItems(["ms","s","min","h"]);self.unit.setCurrentText("s")
        for label,widget in ((self.tx("时间列","Time column"),self.time),(self.tx("事件列","Events column"),self.event),(self.tx("时间单位","Time unit"),self.unit)):
            mapping.addWidget(W.QLabel(label));mapping.addWidget(widget)
        layout.addWidget(W.QLabel(self.tx("分析／预处理信号列（勾选）","Signals to analyze / pretreat (check)")))
        self.signals=W.QListWidget();self.signals.setMaximumHeight(115);layout.addWidget(self.signals)
        self.time.currentIndexChanged.connect(self.exclude_mapping);self.event.currentIndexChanged.connect(self.exclude_mapping)
        self.sampling_label=WrappingLabel();self.sampling_label.setWordWrap(True);layout.addWidget(self.sampling_label)
        self.preview_frame=None
        self.time.currentIndexChanged.connect(self.refresh_sampling);self.unit.currentIndexChanged.connect(self.refresh_sampling)
        self.reuse=W.QCheckBox(self.tx("将以上读取设置和列映射用于本批次其他文件","Reuse reading settings and column mapping for this batch"));self.reuse.setChecked(True);layout.addWidget(self.reuse)
        self.error=WrappingLabel();self.error.setWordWrap(True);layout.addWidget(self.error)
        buttons=W.QDialogButtonBox(W.QDialogButtonBox.Ok|W.QDialogButtonBox.Cancel);buttons.accepted.connect(self.confirm);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
        self.header.valueChanged.connect(self.rows_changed);self.start.valueChanged.connect(self.refresh);self.delimiter.currentIndexChanged.connect(self.refresh)
        try:
            frame=read_table(path,sheet,min_columns=2,nrows=30);options=frame.attrs["read_options"];self.preset=options.get("preset")
            self.header.blockSignals(True);self.header.setValue(options["header_row"]+1);self.header.blockSignals(False)
            self.start.setValue(options["data_start_row"]+1)
        except Exception:pass
        self.refresh()

    def tx(self,zh,en):return zh if self.lang=="zh" else en
    def options(self):return dict(header_row=self.header.value()-1,data_start_row=self.start.value()-1,delimiter=self.delimiter.currentData(),preset=self.preset,rwd_directory_identity=self.directory_identity.isChecked())
    def rows_changed(self):
        self.start.blockSignals(True);self.start.setValue(self.header.value()+1);self.start.blockSignals(False);self.refresh()
    def rwd(self):
        self.preset="rwd"
        self.header.blockSignals(True);self.header.setValue(2);self.header.blockSignals(False)
        self.start.setValue(3);self.refresh();self.unit.setCurrentText("ms")
        if self.time.count()>1:
            self.time.setCurrentIndex(0);self.event.setCurrentIndex(self.event.findData(self.time.itemText(1)))
            for i in range(self.signals.count()):
                item=self.signals.item(i);item.setCheckState(QtCore.Qt.Checked if item.text() not in (self.time.currentText(),self.event.currentData()) else QtCore.Qt.Unchecked)
    def inper(self):
        self.preset='inper'
        self.header.blockSignals(True);self.start.blockSignals(True)
        self.header.setValue(1);self.start.setValue(2)
        self.header.blockSignals(False);self.start.blockSignals(False)
        self.refresh();self.unit.setCurrentText('s')
        if self.preview_frame is not None:
            tc,ec,signals=guess_columns(self.preview_frame)
            self.time.setCurrentText(tc);self.event.setCurrentIndex(self.event.findData(ec))
            for i in range(self.signals.count()):
                item=self.signals.item(i);item.setCheckState(QtCore.Qt.Checked if item.text() in signals else QtCore.Qt.Unchecked)
            self.exclude_mapping()

    def populate(self,table,frame):
        table.clear();table.setRowCount(len(frame));table.setColumnCount(len(frame.columns));table.setHorizontalHeaderLabels([str(c) for c in frame.columns])
        for r,values in enumerate(frame.itertuples(index=False,name=None)):
            for c,value in enumerate(values):
                text="" if pd.isna(value) else str(value)
                item=W.QTableWidgetItem(text[:500]);item.setToolTip(text[:4000]);table.setItem(r,c,item)
        for c in range(len(frame.columns)):table.setColumnWidth(c,150)
    def refresh(self):
        try:
            frame=read_table(self.path,self.sheet,min_columns=2,options=self.options(),nrows=30)
            self.preview_frame=frame
            rwd=frame.attrs.get('import_info',{}).get('format')=='RWD'
            self.directory_identity.setVisible(rwd);self.directory_identity_note.setVisible(rwd)
            identity=frame.attrs.get('file_identity',{})
            self.directory_identity_note.setText(self.tx('动物 ID：','Animal ID: ')+identity.get('animal','')+' · session: '+identity.get('session','') if identity else '')
            inper=frame.attrs.get('import_info',{}).get('format')=='Inper'
            self.unit.setEnabled(not inper)
            if inper:self.unit.setCurrentText('s')
            tc,ec,signals=guess_columns(frame)
            old=(self.time.currentText(),self.event.currentData(),{self.signals.item(i).text() for i in range(self.signals.count()) if self.signals.item(i).checkState()==QtCore.Qt.Checked})
            first=not self.time.count()
            for combo in (self.time,self.event):combo.blockSignals(True);combo.clear()
            self.time.addItems(list(frame.columns))
            if self.allow_no_events:self.event.addItem(self.tx("无事件列","No events column"),"")
            for c in frame.columns:self.event.addItem(c,c)
            self.time.setCurrentText(old[0] if old[0] in frame else tc)
            choice=old[1] if not first and (old[1] in frame.columns or (old[1]=="" and self.allow_no_events)) else ec
            if self.allow_no_events and first and not any(x in ec.casefold() for x in ("event","marker","ttl","事件","打标")):choice=""
            self.event.setCurrentIndex(max(0,self.event.findData(choice)))
            for combo in (self.time,self.event):combo.blockSignals(False)
            if not choice:signals=[c for c in frame if c!=tc and pd.to_numeric(frame[c],errors="coerce").notna().any()]
            selected=signals if first or not old[2].intersection(frame.columns) else old[2]
            self.signals.clear()
            for c in frame.columns:
                item=W.QListWidgetItem(c);item.setCheckState(QtCore.Qt.Checked if c in selected else QtCore.Qt.Unchecked);self.signals.addItem(item)
            if frame.attrs.get("import_info") and first:self.unit.setCurrentText(frame.attrs["import_info"].get("time_unit","s"))
            self.populate(self.parsed,frame);self.parsed.setVerticalHeaderLabels([str(self.start.value()+i) for i in range(len(frame))]);self.exclude_mapping();self.refresh_sampling();self.error.setText("")
        except Exception as exc:self.preview_frame=None;self.sampling_label.clear();self.error.setText(str(exc))
    def refresh_sampling(self,*_):
        from .sampling import sampling_text
        frame=self.preview_frame;column=self.time.currentText()
        if frame is None or column not in frame:self.sampling_label.clear();return
        self.sampling_label.setText(self.tx('采样率（预览估算）：','Sampling rate (preview estimate): ')+sampling_text(frame[column],self.unit.currentText(),self.lang))
    def exclude_mapping(self):
        excluded={self.time.currentText(),self.event.currentData()}
        if self.preview_frame is not None and self.preview_frame.attrs.get("import_info",{}).get("format")=="Inper":excluded.update(self.preview_frame.attrs["import_info"]["marker_columns"]);excluded.update(("Events_RWD","Time_Inper"))
        for i in range(self.signals.count()):
            item=self.signals.item(i);allowed=item.text() not in excluded
            item.setFlags((QtCore.Qt.ItemIsEnabled|QtCore.Qt.ItemIsUserCheckable) if allowed else QtCore.Qt.NoItemFlags)
            if not allowed:item.setCheckState(QtCore.Qt.Unchecked)
    def selection(self):
        return dict(options=self.options(),time=self.time.currentText(),event=self.event.currentData(),unit=self.unit.currentText(),signals=[self.signals.item(i).text() for i in range(self.signals.count()) if self.signals.item(i).checkState()==QtCore.Qt.Checked])
    def confirm(self):
        try:
            self.result_frame=read_table(self.path,self.sheet,min_columns=2,options=self.options())
            selected=self.selection()
            if selected["time"]==selected["event"] or not selected["signals"]:raise ValueError(self.tx("请选择不同的时间／事件列和至少一个信号列。","Choose distinct time/events columns and at least one signal."))
            if not set([selected["time"]]+([selected["event"]] if selected["event"] else [])+selected["signals"]).issubset(self.result_frame):raise ValueError("Refresh preview / 请刷新预览")
            validate_mapping(self.result_frame,selected)
            self.accept()
        except Exception as exc:self.error.setText(str(exc))


def choose_import(parent,path,sheet,lang,allow_no_events,template=None):
    if template:
        try:
            frame=read_table(path,sheet,min_columns=2,options=template["options"])
            required=[template["time"]]+([template["event"]] if template["event"] else [])+template["signals"]
            if set(required).issubset(frame):
                validate_mapping(frame,template)
                return frame,template,template
        except (ValueError,KeyError):pass
    dialog=ImportPreview(parent,path,sheet,lang,allow_no_events)
    if dialog.exec_()!=W.QDialog.Accepted:return None
    selection=dialog.selection()
    return dialog.result_frame,selection,selection if dialog.reuse.isChecked() else None


def validate_mapping(frame,selection):
    t=pd.to_numeric(frame[selection["time"]],errors="coerce").to_numpy(float)
    if len(t)<2 or not np.isfinite(t).all() or np.any(np.diff(t)<=0):
        raise ValueError("Time must be finite and strictly increasing; decimal milliseconds are allowed / 时间需有效且严格递增，支持小数毫秒")
    if selection["event"]:
        from .rwd_events import event_values
        event_values(frame,selection["event"])
