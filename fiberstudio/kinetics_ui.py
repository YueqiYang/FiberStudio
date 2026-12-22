"""Kinetic-property controls and processed-curve preview with local cursors."""
import json
import copy
from pathlib import Path
from .line_widths import plot_trace
import numpy as np
import pandas as pd
from .adaptive import AutoTable
from PyQt5 import QtCore, QtGui, QtWidgets as W
from matplotlib.figure import Figure
from .appearance import FigureCanvasQTAgg
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
from .display import FormulaLabel, WrappingLabel, NoWheelComboBox, WorkspaceSplitter, ClickWheelSpinBox, WrappingPushButton, WrappingCheckBox, ResponsiveFormScroll, FlowLayout
from .statistics_ui import CopyTable
from .multi_preview import final_channel_columns
from .plot_cursors import CursorManager
from .plot_navigation import PlotNavigation
from .plots import reduce_trace, style_axis, draggable_legend
from .kinetics import kinetics,kinetics_separate
from .time_display import TIME_MODES, apply_time_display, TimeAxisControl

class BoundaryDelegate(W.QStyledItemDelegate):
    def paint(self,painter,option,index):
        super().paint(painter,option,index)
        if index.column() in (1,2):
            painter.save();painter.setPen(QtGui.QColor('#748b77'));painter.drawText(option.rect.adjusted(0,0,-3,-1),QtCore.Qt.AlignBottom|QtCore.Qt.AlignRight,'▾');painter.restore()
    def editorEvent(self,event,model,option,index):
        if index.column() in (1,2) and event.type()==QtCore.QEvent.MouseButtonRelease and option.rect.right()-event.pos().x()<18:
            menu=W.QMenu();panel=self.panel
            entries=panel.workspace.host.cursor_entries('v')
            if not entries:menu.addAction(panel.tx('暂无时间Cursor','No time cursors')).setEnabled(False)
            for entry in entries:menu.addAction(entry['label'],lambda _,v=entry['value']:model.setData(index,format(v,'.12g')))
            menu.exec_(self.parent().viewport().mapToGlobal(option.rect.bottomRight()));return True
        return super().editorEvent(event,model,option,index)

class KineticWorker(QtCore.QThread):
    done=QtCore.pyqtSignal(object,object)
    def __init__(self,jobs,options):super().__init__();self.jobs=jobs;self.options=options
    def run(self):
        rows=[];curves=[]
        try:
            for job in self.jobs:
                path,table,columns=job[:3];options=dict(self.options)
                separate=len(job)>3 and any(isinstance(value,dict) for value in job[3].values())
                if len(job)>3 and not separate:options['channel_windows']=job[3]
                if self.isInterruptionRequested():raise InterruptedError('Cancelled / 已取消')
                if separate:summary,fits=kinetics_separate(table,columns,job[3],cancelled=self.isInterruptionRequested,**options)
                else:summary,fits=kinetics(table,columns,cancelled=self.isInterruptionRequested,**options)
                summary['file']=path;fits['file']=path;rows.append(summary);curves.append(fits)
            self.done.emit((pd.concat(rows,ignore_index=True),pd.concat(curves,ignore_index=True)),None)
        except Exception as e:self.done.emit(None,str(e))

class KineticsPanel(W.QWidget):
    def __init__(self,workspace):
        super().__init__();self.workspace=workspace;self.bindings=[];self.loading=False;self.worker=None;self.summary=pd.DataFrame();self.fits=pd.DataFrame()
        self.channel_windows={};self.channel_defaults={};self.channel_default_kinds={};self._window_scope=None;self.active_analysis='levels'
        root=W.QHBoxLayout(self);root.setContentsMargins(0,0,0,0);self.splitter=WorkspaceSplitter();root.addWidget(self.splitter)
        controls=W.QWidget();form=W.QVBoxLayout(controls);self.controls=form
        row=W.QHBoxLayout();row.addWidget(self.button('刷新文件／通道','Refresh files / channels',self.refresh));self.record_combo=NoWheelComboBox();row.addWidget(self.record_combo,1);form.addLayout(row)
        self.metric=NoWheelComboBox()
        for label,key in [('ΔF/F0 / ΔR/R0','dff'),('Z-score','z'),('最终处理信号','processed')]:self.metric.addItem(label,key)
        form.addWidget(self.metric);self.all=WrappingCheckBox();self.all.setChecked(True);self.bindings.append((self.all,'全部通道','All channels'));form.addWidget(self.all)
        self.channels=W.QListWidget();self.channels.setMinimumHeight(120);form.addWidget(self.channels)
        self.windows=AutoTable(0,4);self.windows.setMinimumHeight(110);self.windows.setMaximumHeight(210);self.windows.horizontalHeader().setSectionResizeMode(W.QHeaderView.Interactive)
        self.boundaries=BoundaryDelegate(self.windows);self.boundaries.panel=self;self.windows.setItemDelegate(self.boundaries);form.addWidget(self.windows)
        self.add_window(0,30)
        self.default_windows=self.windows_options()
        row=FlowLayout();row.addWidget(self.button('添加区间','Add window',lambda:self.add_window(0,30)));row.addWidget(self.button('删除区间','Remove window',lambda:self.windows.removeRow(self.windows.currentRow())))
        self.apply_windows=self.button('应用到','Apply to',lambda:None);self.apply_windows_menu=W.QMenu(self.apply_windows)
        for z,e,scope in [('当前文件所选通道','Selected channels in current file','current_selected'),('勾选文件所选通道','Selected channels in checked files','checked_selected'),('勾选文件全部通道','All channels in checked files','checked_all')]:
            action=self.apply_windows_menu.addAction(self.tx(z,e));action.setData(scope);self.bindings.append((action,z,e))
            action.triggered.connect(lambda checked=False,scope=scope:self.copy_windows_to_selected(scope))
        self.apply_windows.setMenu(self.apply_windows_menu);row.addWidget(self.apply_windows);form.addLayout(row)
        form.addWidget(self.label('区间单独保存在当前预览通道；切换右侧通道可分别编辑。时间按记录秒数；边界可从Cursor赋值，或拖动预览阴影两侧。每个区间选择一个上升或下降阶段。','Windows belong to the current preview channel; switch channels to edit independently. Times use recording seconds. Assign cursor values in boundary cells or drag the shaded preview edges. Select one rising or falling phase per window.'))
        grid=W.QFormLayout();grid.setRowWrapPolicy(W.QFormLayout.WrapLongRows);grid.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);grid.setFormAlignment(QtCore.Qt.AlignTop);form.addLayout(grid)
        self.transition=WrappingCheckBox();self.transition.setChecked(True);self.bindings.append((self.transition,'计算百分比上升／下降时间（含t50）','Calculate percent rise / fall time (including t50)'));grid.addRow(self.transition)
        self.direction=self.combo([('上升','Rise','rise'),('下降','Fall','fall')]);grid.addRow(self.label('新建区间默认方向','Default direction for new windows'),self.direction)
        self.level=self.combo([('端点均值','Endpoint means','endpoints'),('最小／最大值','Minimum / maximum','minmax'),('直方图（Origin）','Histogram (Origin)','histogram'),('手动高低水平','Manual low / high levels','manual')]);grid.addRow(self.label('高低状态水平','State levels'),self.level)
        self.bins=ClickWheelSpinBox();self.bins.setRange(2,4096);self.bins.setValue(256);self.bins_label=self.label('直方图Bins','Histogram bins');grid.addRow(self.bins_label,self.bins)
        self.edge=workspace.number(1.,.01,50);self.edge_label=self.label('首尾取点比例 (%)','Endpoint fraction (%)');grid.addRow(self.edge_label,self.edge)
        self.low=workspace.number(0.);self.high=workspace.number(1.);self.low_label=self.label('低水平','Low level');self.high_label=self.label('高水平','High level');grid.addRow(self.low_label,self.low);grid.addRow(self.high_label,self.high)
        self.lower=workspace.number(10.,0.,100.);self.upper=workspace.number(90.,0.,100.);grid.addRow(self.label('From (%)','From (%)'),self.lower);grid.addRow(self.label('To (%)','To (%)'),self.upper)
        self.endpoint_override=WrappingCheckBox();self.bindings.append((self.endpoint_override,'手动指定终点参考水平','Specify final reference level'));grid.addRow(self.endpoint_override)
        self.endpoint_level=workspace.number(0.);grid.addRow(self.label('终点参考值（纵轴绝对数值）','Final reference (absolute Y value)'),self.endpoint_level)
        self.endpoint_override.setToolTip(self.tx('下降替代低水平，上升替代高水平；无需实际到达终点即可计算已跨越的50%位置。','Overrides the low level for falling signals or the high level for rising signals. Reaching the endpoint itself is not required for a measured 50% crossing.'))
        self.latency=WrappingCheckBox();self.latency.setChecked(True);self.bindings.append((self.latency,'计算阈值Latency','Calculate threshold latency'));grid.addRow(self.latency)
        self.sd_mode=WrappingCheckBox()
        self.bindings.append((self.sd_mode,'按基线均值 ± SD 设置阈值','Use baseline mean ± SD'))
        grid.addRow(self.sd_mode)
        self.sd_boxes=[]
        for cn,en,val,low in [('基线起点 (s)','Baseline start (s)',-30.,-1e9),('基线终点 (s)','Baseline end (s)',0.,-1e9),('下降 · 减去 SD 倍数','Fall · subtract SD ×',3.,0),('上升 · 加上 SD 倍数','Rise · add SD ×',3.,0)]:
            box=workspace.number(val,low,1e9)
            grid.addRow(self.label(cn,en),box)
            self.sd_boxes.append(box)
            box.valueChanged.connect(self.invalidate)
        self.sd_mode.toggled.connect(self.update_enabled)
        self.sd_mode.toggled.connect(self.invalidate)
        self.threshold=workspace.number(2.,-1e6,1e6);grid.addRow(self.label('信号阈值（有符号）','Signal threshold (signed)'),self.threshold)
        self.tau=WrappingCheckBox();self.tau.setChecked(True);self.bindings.append((self.tau,'拟合时间常数τ','Fit time constant τ'));grid.addRow(self.tau)
        self.model=self.combo([('单指数趋稳（上升／衰减）','Single-exponential approach to plateau','saturating'),('指数增长（Origin ExpGrow1）','Exponential growth (Origin ExpGrow1)','growth')]);grid.addRow(self.label('指数模型','Exponential model'),self.model)
        form.addWidget(self.label('使用当前信号类型及其数值单位：上升达到信号≥阈值，下降达到信号≤阈值。Rise/Fall time：10%→90%或90%→10%（比例可改）。下降t50从区间内峰值计时，上升t50从区间起点计时。τ由选区拟合，独立于实测t50；显示拟合曲线、R²和RMSE。缺失段不跨越寻找阈值。','Use the selected signal and its numeric units: rise ≥ threshold; fall ≤ threshold. Rise/fall time: 10%→90% or 90%→10% (editable). Falling t50 starts at the window peak; rising t50 and latency start at the window start. τ is fitted separately, with fit curves, R² and RMSE. Crossings never bridge gaps.'))
        self.run=self.button('计算动力学特征','Calculate kinetic properties',self.calculate);form.addWidget(self.run);form.addStretch()
        items=[form.takeAt(0) for _ in range(form.count())]
        # This old explanatory label is not part of the new per-analysis pages.
        # Leaving an unmanaged visible child here would cover the file/type controls.
        items[8].widget().hide()
        form.addLayout(items[0].layout());form.addWidget(items[1].widget())
        self.parameter_tabs=W.QTabWidget();self.parameter_tabs.setMinimumHeight(260)
        self.parameter_tabs.tabBar().setStyleSheet('QTabBar::tab { padding: 4px 5px; margin-right: 0px; }')
        self.parameter_tabs.setMinimumWidth(0);self.parameter_tabs.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Expanding)
        for table in (self.channels,self.windows):table.setMinimumWidth(0);table.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Expanding)
        self.window_block=W.QWidget();window_layout=W.QVBoxLayout(self.window_block);window_layout.setContentsMargins(0,0,0,0)
        for index in (4,5,6):
            item=items[index]
            if item.widget():window_layout.addWidget(item.widget())
            elif item.layout():window_layout.addLayout(item.layout())
        self.analysis_pages={}
        channel_page=W.QWidget();channel_layout=W.QVBoxLayout(channel_page)
        for index in (2,3):channel_layout.addWidget(items[index].widget())
        channel_scroll=ResponsiveFormScroll();channel_scroll.setWidget(channel_page);self.parameter_tabs.addTab(channel_scroll,'')
        # Rehome parameter controls into the three analysis pages, in workflow order.
        def field_layout(widgets):
            page=W.QWidget();layout=W.QVBoxLayout(page)
            for widget in widgets:
                label=grid.labelForField(widget)
                if label:grid.removeWidget(label);layout.addWidget(label)
                grid.removeWidget(widget);layout.addWidget(widget)
            return page,layout
        for key,widgets in (('latency',(self.latency,self.threshold,self.sd_mode,*self.sd_boxes)),('levels',(self.transition,self.direction,self.level,self.bins,self.edge,self.low,self.high,self.lower,self.upper,self.endpoint_override,self.endpoint_level)),('exponential',(self.tau,self.model))):
            page,page_layout=field_layout(widgets);page_layout.addStretch()
            area=ResponsiveFormScroll();area.setWidget(page);self.analysis_pages[key]=(page,page_layout)
            self.parameter_tabs.addTab(area,'')
        self.analysis_pages['levels'][1].insertWidget(0,self.window_block)
        self.fit_direction=self.combo([('上升','Rise','rise'),('下降','Fall','fall')])
        exp_page=self.analysis_pages['exponential'][1]
        exp_page.insertWidget(0,self.label('所选区间拟合方向','Fit direction for selected window'))
        exp_page.insertWidget(1,self.fit_direction)
        self.fit_direction.currentIndexChanged.connect(self.change_fit_direction)
        self.windows.itemSelectionChanged.connect(self.sync_fit_direction)
        self.fit_formula=FormulaLabel()
        exp_layout=self.analysis_pages['exponential'][1];exp_layout.insertWidget(exp_layout.count()-1,self.fit_formula)
        self.fixed_controls={}
        for key,label,value,minimum in (('c','C',0.,-1e12),('a','A',1.,0.),('tau','τ',1.,1e-9)):
            widget=W.QWidget();row=W.QFormLayout(widget);row.setContentsMargins(0,0,0,0);row.setRowWrapPolicy(W.QFormLayout.WrapLongRows);row.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);row.setFormAlignment(QtCore.Qt.AlignTop);row.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow)
            fixed=WrappingCheckBox();self.bindings.append((fixed,'固定 '+label,'Fix '+label))
            number=workspace.number(value,minimum,1e12);number.setEnabled(False)
            row.addRow(fixed,number);exp_layout.insertWidget(exp_layout.count()-1,widget)
            self.fixed_controls[key]=(fixed,number)
            fixed.toggled.connect(number.setEnabled);fixed.toggled.connect(self.invalidate);number.valueChanged.connect(self.invalidate)
        self.parameter_tabs.setCurrentIndex(2)
        form.addWidget(self.parameter_tabs,1);form.addWidget(self.run)
        scroll=ResponsiveFormScroll();scroll.setWidget(controls);scroll.setMinimumWidth(250);self.left_scroll=scroll;self.splitter.addWidget(scroll)
        right=W.QWidget();layout=W.QVBoxLayout(right);layout.setSizeConstraint(W.QLayout.SetMinimumSize);layout.setContentsMargins(0,0,0,0);self.preview=NoWheelComboBox();layout.addWidget(self.preview)
        self.preview_analysis=self.combo([('Latency区间','Latency window','latency'),('高低状态水平区间','State-level window','levels'),('指数拟合区间','Exponential-fit window','exponential')]);self.preview_analysis.setCurrentIndex(1);layout.addWidget(self.preview_analysis)
        self.figure=Figure(figsize=(7,4));self.canvas=FigureCanvasQTAgg(self.figure);self.canvas.setMinimumHeight(180);self.toolbar=NavigationToolbar2QT(self.canvas,right);layout.addWidget(self.toolbar)
        self.canvas.cursors=CursorManager(self.canvas,self.toolbar,lambda:workspace.host.lang);self.canvas.cursors.add_toolbar_menu()
        self.unit=NoWheelComboBox();self.unit.addItems(TIME_MODES);self.unit.setCurrentText("s");self.toolbar.addWidget(self.unit);self.time_axis=TimeAxisControl(self.canvas,self.unit.currentText,self.unit.setCurrentText,lambda:workspace.host.lang);self.unit.currentTextChanged.connect(self.draw)
        self.navigation=PlotNavigation(self.canvas,self.toolbar,auto_bind=True)
        from .kinetic_intervals import KineticWindowEditor
        self.window_editor=KineticWindowEditor(self)
        self.output_splitter=WorkspaceSplitter(QtCore.Qt.Vertical);self.output_splitter.addWidget(self.canvas);self.table=CopyTable();self.table.setMinimumHeight(120);self.table.setEditTriggers(W.QAbstractItemView.NoEditTriggers);self.output_splitter.addWidget(self.table);self.output_splitter.setSizes([450,180]);layout.addWidget(self.output_splitter,1)
        self.canvas.setMinimumHeight(250);self.output_splitter.setMinimumHeight(380)
        self.status=self.label('选择通道和区间以预览加工后的曲线。','Select channels and windows to preview processed curves.');layout.addWidget(self.status)
        self.cancel=self.button("取消计算","Cancel calculation",lambda:self.worker.requestInterruption() if self.worker else None);self.cancel.setEnabled(False);layout.addWidget(self.cancel)
        layout.addWidget(self.button('复制结果（含表头）','Copy results with headers',self.copy_results))
        layout.addWidget(self.button('保存 CSV…','Save CSV…',self.save_csv))
        right_scroll=W.QScrollArea();right_scroll.setWidgetResizable(True);right_scroll.setFrameShape(W.QFrame.NoFrame);right_scroll.setWidget(right);self.right_scroll=right_scroll
        self.splitter.addWidget(right_scroll);self.splitter.setSizes([380,720]);self.record_combo.currentIndexChanged.connect(self.load_channels);self.metric.currentIndexChanged.connect(self.load_channels)
        self.all.toggled.connect(self.select_all);self.channels.itemChanged.connect(self.changed_channels);self.preview.currentIndexChanged.connect(self.switch_window_scope);self.windows.itemSelectionChanged.connect(self.draw);self.windows.cellChanged.connect(self.draw)
        for box in (self.level,self.direction,self.model):box.currentIndexChanged.connect(self.update_enabled)
        self.latency.toggled.connect(self.update_enabled);self.tau.toggled.connect(self.update_enabled);self.windows.cellChanged.connect(self.invalidate)
        self.endpoint_override.toggled.connect(self.update_enabled);self.endpoint_override.toggled.connect(self.invalidate);self.endpoint_level.valueChanged.connect(self.invalidate)
        for box in (self.edge,self.low,self.high,self.lower,self.upper,self.threshold,self.bins):box.valueChanged.connect(self.invalidate)
        for box in (self.level,self.direction,self.model):box.currentIndexChanged.connect(self.invalidate)
        self.tau.toggled.connect(self.invalidate);self.latency.toggled.connect(self.invalidate)
        self.transition.toggled.connect(self.update_enabled);self.transition.toggled.connect(self.invalidate)
        self.windows.model().rowsRemoved.connect(self.invalidate)
        self.parameter_tabs.currentChanged.connect(self.analysis_tab_changed);self.preview_analysis.currentIndexChanged.connect(self.preview_analysis_changed)
        self.translate();self.update_enabled()
    def tx(self,z,e):return self.workspace.tx(z,e)
    def label(self,z,e):
        item=WrappingLabel();item.setWordWrap(True);self.bindings.append((item,z,e));return item
    def button(self,z,e,callback):
        item=WrappingPushButton();item.clicked.connect(callback);self.bindings.append((item,z,e));return item
    def combo(self,items):
        box=NoWheelComboBox();box.setProperty('kinetic_options',items)
        for z,e,key in items:box.addItem(self.tx(z,e),key)
        return box
    def translate(self):
        for i,(z,e) in enumerate([('通道','Channels'),('Latency','Latency'),('高低状态水平','State levels'),('指数拟合','Exponential fit')]):self.parameter_tabs.setTabText(i,self.tx(z,e))
        self.parameter_tabs.setTabToolTip(1,self.tx('Latency参数及独立区间','Latency parameters and independent windows'))
        self.parameter_tabs.setTabToolTip(2,self.tx('高低状态水平、百分比及独立区间','State levels, percentages and independent windows'))
        for item,z,e in self.bindings:item.setText(self.tx(z,e))
        for box in (self.level,self.direction,self.model,self.preview_analysis,self.fit_direction):
            for i,(z,e,key) in enumerate(box.property('kinetic_options')):box.setItemText(i,self.tx(z,e))
        self.latency.setToolTip(self.tx('使用当前选择的信号类型（ΔF/F0、ΔR/R0 或 Z-score）；上升使用信号≥阈值，下降使用信号≤阈值。','Use the selected signal type (ΔF/F0, ΔR/R0 or Z-score); rise uses signal≥threshold, fall uses signal≤threshold.'))
        for field in (self.lower,self.upper):field.setToolTip(self.tx('参考百分比范围为0–100，两值不能相同；实际先后顺序由区间的上升／下降方向决定。','Reference percentages range from 0 to 100 and must differ. The window direction determines their temporal order.'))
        self.metric.setItemText(2,self.tx('最终处理信号','Final processed signal'));self.windows.setHorizontalHeaderLabels([self.tx('区间','Window'),self.tx('开始 (s)','Start (s)'),self.tx('结束 (s)','End (s)'),self.tx('方向','Direction')])
        for row in range(self.windows.rowCount()):
            box=self.windows.cellWidget(row,3)
            if box:
                for i,(z,e,key) in enumerate(box.property('kinetic_options')):box.setItemText(i,self.tx(z,e))
        self.draw();self.render_table();self.update_enabled()
    def add_window(self,a,b):
        row=self.windows.rowCount();labels={self.windows.item(i,0).text() for i in range(row) if self.windows.item(i,0)};number=row+1
        while f'Window {number}' in labels:number+=1
        self.windows.insertRow(row)
        for col,value in enumerate((f'Window {number}',a,b)):self.windows.setItem(row,col,W.QTableWidgetItem(str(value)))
        box=self.combo([('上升','Rise','rise'),('下降','Fall','fall')]);box.setCurrentIndex(1 if hasattr(self,'direction') and self.direction.currentData()=='fall' else 0);box.currentIndexChanged.connect(self.invalidate);self.windows.setCellWidget(row,3,box)
        self.windows.selectRow(row);self.windows.setFixedHeight(min(210,55+self.windows.rowCount()*28))
    def current_record(self):
        i=self.record_combo.currentData();return self.workspace.records[i] if i is not None and i<len(self.workspace.records) else None
    def refresh(self):
        selected=self.record_combo.currentData();self.loading=True;self.record_combo.clear()
        for i,r in enumerate(self.workspace.records):
            identity=r.get('aligned_identity');label=f"{identity['animal']} · E{identity['event_number']}" if identity else Path(r['config'].path).name
            self.record_combo.addItem(label,i)
        self.record_combo.setCurrentIndex(max(0,self.record_combo.findData(selected)));self.loading=False;self.load_channels()
    def load_channels(self):
        if self.loading:return
        selected={self.channels.item(i).text():self.channels.item(i).checkState() for i in range(self.channels.count())};self.loading=True;self.channels.clear();record=self.current_record();self.columns={}
        if record and record['result'] is not None:
            available=final_channel_columns(record['result'],record['config'].channels)
            for name,metrics in available.items():
                if self.metric.currentData() not in metrics:continue
                self.columns[name]=metrics[self.metric.currentData()];item=W.QListWidgetItem(name);item.setCheckState(QtCore.Qt.Checked if self.all.isChecked() else selected.get(name,QtCore.Qt.Unchecked));self.channels.addItem(item)
        if record and record['result'] is not None:
            available_metrics={k for values in available.values() for k in values}
            for i in range(self.metric.count()):self.metric.model().item(i).setEnabled(self.metric.itemData(i) in available_metrics)
            if available_metrics and self.metric.currentData() not in available_metrics:
                self.metric.setCurrentIndex(next(i for i in range(self.metric.count()) if self.metric.itemData(i) in available_metrics));self.loading=False;self.load_channels();return
        self.loading=False;self.changed_channels()
    def select_all(self,checked):
        self.loading=True
        for i in range(self.channels.count()):self.channels.item(i).setCheckState(QtCore.Qt.Checked if checked else QtCore.Qt.Unchecked)
        self.loading=False;self.changed_channels()
    def changed_channels(self,*_):
        if self.loading:return
        count=self.channels.count();checked=sum(self.channels.item(i).checkState()==QtCore.Qt.Checked for i in range(count));self.all.blockSignals(True);self.all.setChecked(checked==count if count else self.all.isChecked());self.all.blockSignals(False)
        name=self.preview.currentText();self.preview.blockSignals(True);self.preview.clear()
        for i in range(self.channels.count()):
            item=self.channels.item(i)
            if item.checkState()==QtCore.Qt.Checked:self.preview.addItem(item.text())
        self.preview.setCurrentText(name);self.preview.blockSignals(False);self.update_enabled();self.switch_window_scope()

    def save_channel_windows(self):
        if self.loading or self._window_scope is None:return
        try:rows=self.windows_options()
        except (ValueError,AttributeError):return
        path,name,kind=self._window_scope
        entry=self.channel_windows.setdefault(path,{}).setdefault(name,{})
        if isinstance(entry,list):entry={key:copy.deepcopy(entry) for key in ('latency','levels','exponential')};self.channel_windows[path][name]=entry
        default=self.channel_defaults.setdefault(path,{}).get(name,self.default_windows)
        if kind in entry or rows!=default:
            entry[kind]=copy.deepcopy(rows)
            first=self.channel_default_kinds.setdefault(path,{}).setdefault(name,kind)
            if first==kind:self.channel_defaults[path][name]=copy.deepcopy(rows)

    def analysis_windows(self,path,name):
        entry=self.channel_windows.get(path,{}).get(name,{})
        if isinstance(entry,list):return {key:copy.deepcopy(entry) for key in ('latency','levels','exponential')}
        default=self.channel_defaults.get(path,{}).get(name,self.default_windows)
        return {key:copy.deepcopy(entry.get(key,default)) for key in ('latency','levels','exponential')}

    def analysis_tab_changed(self,index):
        if self.loading or index==0:return
        key=('latency','levels','exponential')[index-1]
        self.preview_analysis.setCurrentIndex(self.preview_analysis.findData(key))

    def preview_analysis_changed(self,*_):
        if self.loading:return
        self.save_channel_windows();self.active_analysis=self.preview_analysis.currentData()
        index={'latency':1,'levels':2,'exponential':3}[self.active_analysis]
        self.parameter_tabs.blockSignals(True);self.parameter_tabs.setCurrentIndex(index);self.parameter_tabs.blockSignals(False)
        self.analysis_pages[self.active_analysis][1].insertWidget(0,self.window_block)
        self.switch_window_scope();self.render_table()

    def sync_fit_direction(self):
        row=self.windows.currentRow();box=self.windows.cellWidget(row,3) if row>=0 else None
        if box is not None:
            self.fit_direction.blockSignals(True)
            self.fit_direction.setCurrentIndex(self.fit_direction.findData(box.currentData()))
            self.fit_direction.blockSignals(False)
    def change_fit_direction(self,*_):
        if self.loading:return
        row=self.windows.currentRow()
        if row<0:return
        box=self.windows.cellWidget(row,3)
        if box is not None:
            box.setCurrentIndex(box.findData(self.fit_direction.currentData()))
            self.save_channel_windows();self.invalidate()

    def copy_windows_to_selected(self,scope='checked_selected'):
        record=self.current_record()
        if not record:return
        try:rows=self.windows_options()
        except ValueError as exc:self.workspace.host.message(str(exc));return
        self.save_channel_windows()
        names={self.preview.itemText(i) for i in range(self.preview.count())}
        for i,target in enumerate(self.workspace.records):
            item=self.workspace.files.item(i)
            if scope=='current_selected':
                if target is not record:continue
            elif item is None or item.checkState()!=QtCore.Qt.Checked:continue
            if target.get('result') is None:continue
            available=final_channel_columns(target['result'],target['config'].channels)
            for name,metrics in available.items():
                if self.metric.currentData() not in metrics or (scope!='checked_all' and name not in names):continue
                path=target['config'].path;entry=self.analysis_windows(path,name)
                entry[self.active_analysis]=copy.deepcopy(rows);self.channel_windows.setdefault(path,{})[name]=entry
        self.invalidate()

    def switch_window_scope(self,*_):
        if self.loading:return
        self.save_channel_windows();record=self.current_record();name=self.preview.currentText()
        scope=(record['config'].path,name,self.active_analysis) if record and name else None
        if scope!=self._window_scope:
            self._window_scope=scope
            rows=self.analysis_windows(scope[0],scope[1])[scope[2]] if scope else self.default_windows
            self.loading=True;self.windows.setRowCount(0)
            for row in rows:
                self.add_window(row['start'],row['end']);i=self.windows.rowCount()-1
                self.windows.item(i,0).setText(row['label']);self.windows.cellWidget(i,3).setCurrentIndex(1 if row.get('direction','rise')=='fall' else 0)
            self.loading=False
        self.sync_fit_direction();self.draw()
    def update_enabled(self,*_):
        self.endpoint_override.setEnabled(self.transition.isChecked());self.endpoint_level.setEnabled(self.transition.isChecked() and self.endpoint_override.isChecked())
        record=self.current_record();table=record.get('result') if record else None;selected=[self.preview.itemText(i) for i in range(self.preview.count())]
        has_signal=table is not None and bool(selected)
        self.latency.setEnabled(has_signal);self.sd_mode.setEnabled(has_signal and self.latency.isChecked())
        for box in self.sd_boxes:box.setEnabled(self.sd_mode.isEnabled() and self.sd_mode.isChecked())
        self.threshold.setEnabled(self.sd_mode.isEnabled() and not self.sd_mode.isChecked());self.low.setEnabled(self.level.currentData()=='manual');self.high.setEnabled(self.level.currentData()=='manual');self.edge.setEnabled(self.level.currentData()=='endpoints');self.bins.setEnabled(self.level.currentData()=='histogram');self.model.setEnabled(self.tau.isChecked())
        for widget in (self.level,self.lower,self.upper):widget.setEnabled(self.transition.isChecked())
        for widget in (self.low,self.high,self.edge,self.bins):widget.setEnabled(widget.isEnabled() and self.transition.isChecked())
        for widget,label,visible in ((self.bins,self.bins_label,self.level.currentData()=='histogram'),(self.edge,self.edge_label,self.level.currentData()=='endpoints'),(self.low,self.low_label,self.level.currentData()=='manual'),(self.high,self.high_label,self.level.currentData()=='manual')):
            widget.setVisible(visible);label.setVisible(visible)
        if hasattr(self,'fit_formula'):
            formula='y = C + s·A·[1 − exp(−(t−t₀)/τ)]' if self.model.currentData()=='saturating' else 'y = C + s·A·exp((t−t₀)/τ)'
            self.fit_formula.setText(formula+'\n'+self.tx('s：上升为+1，下降为−1；A≥0，τ>0；t₀为区间起点。未勾选的参数自由拟合。','s: +1 for rise, −1 for fall; A≥0, τ>0; t₀ is the window start. Unchecked parameters are fitted freely.'))
    def invalidate(self,*_):
        if self.loading:return
        self.save_channel_windows()
        self.summary=pd.DataFrame();self.fits=pd.DataFrame();self.render_table();self.draw()

    def windows_options(self):
        rows=[]
        for i in range(self.windows.rowCount()):
            a,b=float(self.windows.item(i,1).text()),float(self.windows.item(i,2).text())
            if not np.isfinite([a,b]).all() or b<=a:raise ValueError(self.tx('区间结束须大于开始','Window end must exceed start'))
            rows.append(dict(label=self.windows.item(i,0).text(),start=a,end=b,direction=self.windows.cellWidget(i,3).currentData()))
        if len({row["label"] for row in rows})!=len(rows):raise ValueError(self.tx("区间名称不能重复","Window names must be unique"))
        if not rows:raise ValueError(self.tx('请添加区间','Add at least one window'))
        return rows
    def options(self):return dict(windows=self.windows_options(),direction=self.direction.currentData(),level_method=self.level.currentData(),edge_percent=self.edge.value(),low=self.low.value(),high=self.high.value(),bins=self.bins.value(),from_percent=self.lower.value(),to_percent=self.upper.value(),latency=self.latency.isEnabled() and self.latency.isChecked(),threshold=self.threshold.value(),latency_baseline=[box.value() for box in self.sd_boxes] if self.sd_mode.isChecked() else None,endpoint_level=self.endpoint_level.value() if self.endpoint_override.isChecked() else None,fit_tau=self.tau.isChecked(),model=self.model.currentData(),measure_transition=self.transition.isChecked(),fixed_parameters={key:number.value() for key,(box,number) in self.fixed_controls.items() if box.isChecked()})
    def calculate(self):
        if self.workspace.busy():return
        try:
            if hasattr(self.workspace,"ensure_current"):self.workspace.ensure_current()
            self.save_channel_windows();options=self.options();names=[self.preview.itemText(i) for i in range(self.preview.count())];jobs=[]
            if not (options['measure_transition'] or options['latency'] or options['fit_tau']):raise ValueError(self.tx('请勾选至少一项动力学分析。','Select at least one kinetic analysis.'))
            if not names:raise ValueError(self.tx('请选择已加工通道','Select processed channels'))
            from .analysis_scope import analysis_indices
            indices=analysis_indices(self.workspace)
            if indices is None:return
            for i,r in enumerate(self.workspace.records):
                if i not in indices:continue
                if not (self.workspace.files.item(i) is not None and self.workspace.files.item(i).checkState()==QtCore.Qt.Checked):continue
                if r['result'] is None:raise ValueError(self.tx('请先完成所有勾选文件的处理','Finish processing every checked file'))
                columns=final_channel_columns(r['result'],r['config'].channels);metric=self.metric.currentData()
                selected_names=list(columns) if self.all.isChecked() else names
                selected=[columns[n][metric] for n in selected_names if n in columns and metric in columns[n]]
                windows={columns[n][metric]:self.analysis_windows(r['config'].path,n) for n in selected_names if n in columns and metric in columns[n]}
                if selected:jobs.append((r['config'].path,r['result'].copy(),selected,windows))
            if not jobs:raise ValueError(self.tx('无匹配通道','No matching channels'))
            self._calculation_files={job[0] for job in jobs}
            self._log_parameters=dict(options=options,files=[job[0] for job in jobs],channels={job[0]:job[2] for job in jobs},windows={job[0]:job[3] for job in jobs});self.worker=KineticWorker(jobs,options);self.worker.done.connect(self.completed);self.controls.parentWidget().setEnabled(False);self.cancel.setEnabled(True);self.worker.start()
        except Exception as e:self.workspace.host.message(str(e))
    def completed(self,result,error):
        self.controls.parentWidget().setEnabled(True);self.cancel.setEnabled(False)
        if error:
            from .activity_log import record_analysis
            record_analysis(self.workspace,'kinetics',getattr(self,'_log_parameters',{}),error=error)
            self.workspace.host.message(error);return
        summary,fits=result
        batch=getattr(getattr(self.workspace,'result',None),'settings',None)
        if getattr(self.workspace,'aligned',False) and getattr(batch,'trial_batch',False):
            files=getattr(self,'_calculation_files',set())
            if not self.summary.empty:summary=pd.concat([self.summary[~self.summary.file.isin(files)],summary],ignore_index=True)
            if not self.fits.empty:fits=pd.concat([self.fits[~self.fits.file.isin(files)],fits],ignore_index=True)
        self.summary,self.fits=summary,fits
        from .activity_log import record_analysis
        record_analysis(self.workspace,'kinetics',getattr(self,'_log_parameters',{}),{'rows':len(self.summary),'fitted_points':len(self.fits)})
        if hasattr(self.workspace,"annotate_frame"):self.summary=self.workspace.annotate_frame(self.summary)
        self.render_table();self.draw();self.status.setText(self.tx('动力学计算完成；修改参数后请重新计算。','Kinetic calculation complete; recalculate after parameter edits.'))
    def display_summary(self):
        frame=self.summary.copy()
        if 'analysis' in frame:
            frame=frame[frame.analysis.str.split(';').map(lambda values:self.active_analysis in values)]
        if self.active_analysis+'_note' in frame:frame['note']=frame[self.active_analysis+'_note']
        common=['file','signal','window','start_s','end_s','direction','n']
        metrics={
            'latency':['threshold','baseline_start_s','baseline_end_s','baseline_n','baseline_mean','baseline_sd','sd_lower','sd_upper','threshold_low','threshold_high','threshold_signal','z_threshold','latency_s','latency_time_s','latency_left_censored'],
            'levels':['endpoint_level','low_level','high_level','step_height','from_percent','to_percent','first_reference','last_reference','first_crossing_s','last_crossing_s','rise_time_s','fall_time_s','t50_s','t50_time_s','t50_origin_s','peak_time_s','t50_left_censored','velocity','maximum_velocity'],
            'exponential':['tau_s','tau_se_s','fit_origin_s','fit_offset','fit_amplitude','fit_fixed_parameters','fit_free_parameters','model_half_time_s','fit_r2','fit_rmse','fit_reliable','fit_note']}
        columns=common+metrics[self.active_analysis]+['note','animal','session','condition','event_code','event_label']
        from .table_identity import identity_first
        return identity_first(frame[[column for column in columns if column in frame]].copy(),self.workspace)

    def copy_results(self):
        frame=self.display_summary()
        frame.columns=[self.table.horizontalHeaderItem(i).text() for i in range(self.table.columnCount())]
        W.QApplication.clipboard().setText(frame.to_csv(sep='\t',index=False))

    def save_csv(self):
        from .table_export import save_csv
        save_csv(self,self.display_summary(),self.tx,'kinetics_'+self.active_analysis+'.csv',
                 [self.table.horizontalHeaderItem(i).text() for i in range(self.table.columnCount())])

    def update_fit_fields(self,result):
        for key,column in (('c','fit_offset'),('a','fit_amplitude'),('tau','tau_s')):
            box,field=self.fixed_controls[key]
            if box.isChecked():continue
            try:value=float(result.get(column,float('nan')))
            except (ValueError,TypeError):continue
            if np.isfinite(value):
                field.blockSignals(True);field.setValue(abs(value) if key=='a' else value);field.blockSignals(False)

    def render_table(self):
        frame=self.display_summary()
        self.table.setColumnCount(len(frame.columns));self.table.setRowCount(len(frame));labels={'analysis':('分析项目','Analysis'),'file':('文件','File'),'signal':('通道','Channel'),'window':('区间','Window'),'start_s':('区间开始 (s)','Window start (s)'),'end_s':('区间结束 (s)','Window end (s)'),'direction':('方向','Direction'),'n':('有效点数','Valid N'),'latency_s':('Latency (s，距区间起点)','Latency (s from window start)'),'latency_time_s':('阈值到达时间 (s)','Threshold crossing time (s)'),'t50_s':('t50 (s；下降自峰值，上升自区间起点)','t50 (s; fall from peak, rise from window start)'),'t50_origin_s':('t50计时起点 (s)','t50 origin (s)'),'peak_time_s':('区间峰值时间 (s)','Window peak time (s)'),'t50_time_s':('50%到达时间 (s)','50% crossing time (s)'),'rise_time_s':('Rise time (s)','Rise time (s)'),'fall_time_s':('Fall time (s)','Fall time (s)'),'tau_s':('τ (s)','τ (s)'),'tau_se_s':('τ标准误 (s)','τ SE (s)'),'fit_r2':('拟合R²','Fit R²'),'fit_rmse':('拟合RMSE','Fit RMSE'),'fit_note':('拟合备注','Fit note'),'fit_reliable':('拟合可辨识','Fit identifiable'),'note':('备注','Note'),'low_level':('低状态水平','Low state level'),'high_level':('高状态水平','High state level'),'step_height':('阶跃幅度','Step height'),'first_crossing_s':('首参考水平时间 (s)','First reference time (s)'),'last_crossing_s':('末参考水平时间 (s)','Last reference time (s)'),'first_reference':('首参考水平','First reference level'),'last_reference':('末参考水平','Last reference level'),'from_percent':('From (%)','From (%)'),'to_percent':('To (%)','To (%)'),'velocity':('平均变化速率','Average velocity'),'maximum_velocity':('最大变化速率','Maximum velocity'),'latency_left_censored':('起点时已达阈值','Threshold already met at start'),'t50_left_censored':('起点时已达50%','50% already met at start'),'fit_offset':('拟合Offset','Fit offset'),'fit_amplitude':('拟合变化幅度','Fit amplitude'),'model_half_time_s':('模型半时间 (s)','Model half-time (s)'),'endpoint_level':('终点参考值','Final reference level'),'threshold':('信号阈值','Signal threshold'),'threshold_signal':('阈值信号','Threshold signal'),'z_threshold':('Z阈值（旧结果）','Z threshold (legacy)')}
        labels.update(baseline_start_s=('基线起点 (s)','Baseline start (s)'),baseline_end_s=('基线终点 (s)','Baseline end (s)'),baseline_n=('基线有效点','Baseline N'),baseline_mean=('基线均值','Baseline mean'),baseline_sd=('基线标准差','Baseline SD'),sd_lower=('下限 SD 倍数','Lower SD factor'),sd_upper=('上限 SD 倍数','Upper SD factor'),threshold_low=('阈值下限','Lower threshold'),threshold_high=('阈值上限','Upper threshold'))
        labels['fit_origin_s']=('拟合时间原点 (s)','Fit time origin (s)')
        labels['fit_fixed_parameters']=('固定参数','Fixed parameters');labels['fit_free_parameters']=('自由参数个数','Free parameter count')
        labels.update(animal=('动物 ID','Animal ID'),session=('实验名称','Session'))
        self.table.setHorizontalHeaderLabels([self.tx(*labels.get(key,(key,key))) for key in frame.columns])
        for i,row in enumerate(frame.itertuples(index=False,name=None)):
            for j,value in enumerate(row):
                key=frame.columns[j]
                text=format(value,'.6g') if isinstance(value,(float,np.floating)) and np.isfinite(value) else ('' if pd.isna(value) else str(value))
                if key in ('note','fit_note'):
                    text='; '.join(self.tx(part.split(' / ',1)[1],part.split(' / ',1)[0]) if ' / ' in part else part for part in text.split('; '))
                if key=='analysis':text=' / '.join({'latency':'Latency','levels':self.tx('高低状态水平','State levels'),'exponential':self.tx('指数拟合','Exponential fit')}.get(part,part) for part in str(value).split(';'))
                if key=='direction':text=self.tx('上升','Rise') if value=='rise' else self.tx('下降','Fall')
                item=W.QTableWidgetItem(text);item.setData(QtCore.Qt.UserRole,str(value));item.setToolTip(str(value));self.table.setItem(i,j,item)
    def draw(self,*_):
        if getattr(self.workspace.host,"_restoring_project",False):return
        if not hasattr(self,'canvas') or self.loading:return
        self.window_editor.clear()
        record=self.current_record();self.figure.clear();ax=self.figure.add_subplot(111);ax.set_xlabel('Time (s)');ax._fiber_time_axis=True
        name=self.preview.currentText();column=getattr(self,'columns',{}).get(name)
        if record and record['result'] is not None and column:
            table=record['result'];t=table['Time(s)'].to_numpy(float);y=table[column].to_numpy(float)
            plot_trace(ax,*reduce_trace(t,y),color='#405f80',lw=.9,label=column);ax.set_ylabel(name)
            try:
                windows=self.windows_options();index=min(max(0,self.windows.currentRow()),len(windows)-1);window=windows[index];a,b=window['start'],window['end'];patch=ax.axvspan(a,b,color='#748b77',alpha=.06)
                self.window_editor.attach(ax,patch,index,a,b,(min(t[0],a),max(t[-1],b)))
                if t[0]<=a<b<=t[-1]:ax.set_xlim(max(t[0],a-(b-a)*.1),min(t[-1],b+(b-a)*.1))
                local=y[(t>=a)&(t<=b)&np.isfinite(y)]
                if len(local):
                    margin=max(float(np.ptp(local))*.1,1e-8);ax.set_ylim(float(local.min())-margin,float(local.max())+margin)
                fitted=pd.DataFrame()
                if self.active_analysis=='exponential' and not self.fits.empty:
                    fitted=self.fits[(self.fits.file==record['config'].path)&(self.fits.signal==column)&(self.fits.window==window['label'])];plot_trace(ax,fitted.time_s,fitted.fitted,color='#b66c54',lw=1.5,label=self.tx('指数拟合','Exponential fit'))
                if not self.summary.empty:
                    rows=self.summary[(self.summary.file==record['config'].path)&(self.summary.signal==column)&(self.summary.window==window['label'])]
                    rows=rows[np.isclose(rows.start_s,a)&np.isclose(rows.end_s,b)]
                    if 'analysis' in rows:rows=rows[rows.analysis.str.split(';').map(lambda values:self.active_analysis in values)]
                    if len(rows):
                        result=rows.iloc[0]
                        if self.active_analysis=='exponential' and (self.windows.currentRow()<0 or window['label']==self.windows.item(self.windows.currentRow(),0).text()):self.update_fit_fields(result)
                        def number(key,default=np.nan):
                            try:return float(result.get(key,default)) if result.get(key,default) is not None else float(default)
                            except (TypeError,ValueError):return float(default)
                        first,last=number('first_crossing_s'),number('last_crossing_s')
                        if self.active_analysis=='levels' and np.isfinite([first,last]).all() and last>=first:
                            shade=ax.axvspan(first,last,color='#7099b5',alpha=.24);shade.set_gid('kinetic-transition-range')
                            percentages=(number('from_percent',self.lower.value()),number('to_percent',self.upper.value()))
                            if result.get('direction')=='fall':percentages=percentages[::-1]
                            for edge,(position,percent) in enumerate(zip((first,last),percentages)):
                                label=ax.annotate(f'{percent:g}%',xy=(position,1),xycoords=('data','axes fraction'),xytext=(0,6),textcoords='offset points',ha='center',va='bottom',fontsize=9,annotation_clip=False,bbox=dict(facecolor='white',edgecolor='#d4d6d5',boxstyle='round,pad=.2'))
                                label.set_gid('kinetic-from-percent' if edge==0 else 'kinetic-to-percent')
                        if self.active_analysis=='latency' and np.isfinite(number('latency_time_s')):ax.axvline(number('latency_time_s'),ls='--',lw=.7,label='Latency')
                        tau=number('tau_s')
                        if self.active_analysis=='exponential' and np.isfinite(tau):
                            if len(fitted):
                                origin=number('fit_origin_s',float(fitted.time_s.min()))
                                line=ax.axvline(origin+tau,ls='--',lw=.9,color='#b66c54',label='τ');line.set_gid('kinetic-tau')
                            formula=r'$y=C+sA[1-\exp(-(t-t_0)/\tau)]$' if self.model.currentData()=='saturating' else r'$y=C+sA\exp((t-t_0)/\tau)$'
                            parameters=f"C={number('fit_offset'):.4g}, A={abs(number('fit_amplitude')):.4g}, τ={tau:.4g} s\nt0={number('fit_origin_s'):.4g} s; R²={number('fit_r2'):.4g}"
                            annotation=ax.text(.02,.98,formula+'\n'+parameters,transform=ax.transAxes,
                                               va='top',fontsize=8,in_layout=False,
                                               bbox=dict(facecolor='white',edgecolor='none',alpha=.85))
                            annotation._fit_parts=(formula,parameters)
            except (ValueError,IndexError,AttributeError):pass
            draggable_legend(ax,fontsize=8);apply_time_display([ax],self.unit.currentText(),force=True);self.canvas.cursors.set_context('kinetics:'+record['config'].path,unit=self.unit.currentText(),axis_keys=[column])
        else:ax.text(.5,.5,self.tx('请选择已加工通道','Select a processed channel'),transform=ax.transAxes,ha='center')
        style_axis(ax);self.figure.tight_layout();self.canvas.draw_idle()
    def snapshot(self):
        self.save_channel_windows()
        try:options=self.options()
        except (ValueError,AttributeError):options={}
        return dict(unit=self.unit.currentText(),options=options,active_analysis=self.active_analysis,channel_defaults=copy.deepcopy(self.channel_defaults),channel_default_kinds=copy.deepcopy(self.channel_default_kinds),channel_windows=copy.deepcopy(self.channel_windows),default_windows=copy.deepcopy(self.default_windows),metric=self.metric.currentData(),selected=[self.channels.item(i).text() for i in range(self.channels.count()) if self.channels.item(i).checkState()==QtCore.Qt.Checked],all=self.all.isChecked(),summary=json.loads(self.summary.to_json(orient='split')),fits=json.loads(self.fits.to_json(orient='split')),cursors=self.canvas.cursors.snapshot(),fractions=self.splitter.fractions())
    def restore(self,state):
        self.loading=True;options=dict(state.get('options',{}));options.setdefault('threshold',options.get('z_threshold',2.));self.windows.setRowCount(0)
        self.channel_windows=copy.deepcopy(state.get('channel_windows',{}));self.channel_defaults=copy.deepcopy(state.get('channel_defaults',{}));self.channel_default_kinds=copy.deepcopy(state.get('channel_default_kinds',{}));self._window_scope=None
        self.active_analysis=state.get('active_analysis','levels')
        self.preview_analysis.setCurrentIndex(self.preview_analysis.findData(self.active_analysis))
        self.parameter_tabs.setCurrentIndex({'latency':1,'levels':2,'exponential':3}[self.active_analysis])
        self.analysis_pages[self.active_analysis][1].insertWidget(0,self.window_block)
        self.default_windows=copy.deepcopy(state.get('default_windows',options.get('windows',[dict(label='Window 1',start=0,end=30,direction='rise')])))
        for row in options.get('windows',[dict(label='Window 1',start=0,end=30)]):
            self.add_window(row['start'],row['end']);self.windows.item(self.windows.rowCount()-1,0).setText(row['label']);self.windows.cellWidget(self.windows.rowCount()-1,3).setCurrentIndex(1 if row.get('direction',options.get('direction','rise'))=='fall' else 0)
        for box,key in [(self.direction,'direction'),(self.level,'level_method'),(self.model,'model')]:box.setCurrentIndex(max(0,box.findData(options.get(key,box.itemData(0)))))
        for box,key in [(self.edge,'edge_percent'),(self.low,'low'),(self.high,'high'),(self.lower,'from_percent'),(self.upper,'to_percent'),(self.threshold,'threshold'),(self.bins,'bins')]:
            if options.get(key) is not None:box.setValue(options[key])
        for key,(box,number) in self.fixed_controls.items():
            box.setChecked(key in options.get('fixed_parameters',{}))
            if box.isChecked():number.setValue(options['fixed_parameters'][key])
        self.sd_mode.setChecked(options.get('latency_baseline') is not None)
        for box,value in zip(self.sd_boxes,options.get('latency_baseline') or [-30,0,3,3]):box.setValue(value)
        self.endpoint_override.setChecked(options.get('endpoint_level') is not None);self.endpoint_level.setValue(options.get('endpoint_level') if options.get('endpoint_level') is not None else 0.);self.transition.setChecked(options.get('measure_transition',True));self.latency.setChecked(options.get('latency',True));self.tau.setChecked(options.get('fit_tau',True));self.all.setChecked(state.get('all',True));self.metric.setCurrentIndex(max(0,self.metric.findData(state.get('metric','dff'))));self.loading=False;self.refresh()
        if not self.all.isChecked():
            self.loading=True
            for i in range(self.channels.count()):self.channels.item(i).setCheckState(QtCore.Qt.Checked if self.channels.item(i).text() in state.get('selected',[]) else QtCore.Qt.Unchecked)
            self.loading=False;self.changed_channels()
        for key in ['summary','fits']:
            if key in state:setattr(self,key,pd.DataFrame(state[key]['data'],columns=state[key]['columns']))
        self.unit.setCurrentText(state.get('unit','s'));self.canvas.cursors.restore(state.get('cursors',{}))
        if state.get('fractions'):self.splitter.set_fractions(state['fractions'])
        self.render_table();self.draw()
