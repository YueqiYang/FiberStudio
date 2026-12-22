"""Copyable, project-persisted research tools on processed results."""
import json
import textwrap
from pathlib import Path
import pandas as pd
from .line_widths import plot_trace
import numpy as np
from .adaptive import AutoTable
from PyQt5 import QtCore, QtWidgets as W
from matplotlib.figure import Figure
from .appearance import FigureCanvasQTAgg
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
from .statistics_ui import CopyTable
from .display import WrappingLabel, NoWheelComboBox, HorizontalStrip, WorkspaceSplitter, WrappingPushButton, WrappingCheckBox, WrappingChannelChoices, FlowLayout
from .plot_navigation import PlotNavigation
from .plots import draggable_legend
from .research import animal_summary, compare_conditions, relationships, average_lag_curves, summarize_conditions
from .group_statistics import compare_groups

class ResearchWorker(QtCore.QThread):
    done=QtCore.pyqtSignal(object,object)
    def __init__(self,task):super().__init__();self.task=task
    def run(self):
        try:self.done.emit(self.task(),None)
        except Exception as e:self.done.emit(None,str(e))

class ResearchPanel(W.QWidget):
    def __init__(self,workspace):
        super().__init__();self.workspace=workspace;self.bindings=[];self.frames={};self.saved_metadata={};self.worker=None
        shell=W.QVBoxLayout(self);shell.setContentsMargins(0,0,0,0)
        self.workspace_scroll=W.QScrollArea();self.workspace_scroll.setWidgetResizable(True);self.workspace_scroll.setFrameShape(W.QFrame.NoFrame);shell.addWidget(self.workspace_scroll)
        content=W.QWidget();self.workspace_scroll.setWidget(content);root=W.QVBoxLayout(content)
        self.tabs=W.QTabWidget();root.addWidget(self.tabs)
        self.meta=AutoTable(0,4);self.meta.horizontalHeader().setSectionResizeMode(W.QHeaderView.Interactive)
        page=W.QWidget();box=W.QVBoxLayout(page);box.addWidget(self.label('同一动物跨文件请填写相同ID；session标识一次实验。条件A/B用于比较。默认文件名只是占位，请核对后计算。','Use the same animal ID across files; session identifies a recording. Verify filename placeholders before analysis.'))
        box.addWidget(self.button('批量填写选中行','Fill selected rows',self.fill_metadata));box.addWidget(self.meta);self.metadata_page=page
        self.metadata_dialog=W.QDialog(workspace);self.metadata_dialog.resize(760,420);W.QVBoxLayout(self.metadata_dialog).addWidget(page)
        self.tabs.addTab(workspace.statistics,'')
        page=W.QWidget();box=W.QVBoxLayout(page);form=W.QFormLayout();form.setRowWrapPolicy(W.QFormLayout.WrapLongRows);form.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);form.setFormAlignment(QtCore.Qt.AlignTop);form.setVerticalSpacing(6);box.addLayout(form)
        self.measure=NoWheelComboBox();[self.measure.addItem(key,key) for key in ['mean','auc','maximum','minimum','sd','time_weighted_mean']]
        self.a=W.QLineEdit('A');self.b=W.QLineEdit('B');self.a.hide();self.b.hide();self.paired=WrappingCheckBox();self.paired.setChecked(True)
        self.group_source=NoWheelComboBox();self.group_source.addItem('', 'interval');self.group_source.addItem('', 'kinetics');form.addRow(self.label('统计结果来源','Summary source'),self.group_source)
        form.addRow(self.label('统计指标','Statistic'),self.measure)
        self.condition_source=NoWheelComboBox()
        for key in ('metadata','windows','events'):self.condition_source.addItem('',key)
        form.addRow(self.label('条件来自','Conditions from'),self.condition_source)
        self.conditions=W.QListWidget();self.conditions.setMinimumHeight(75);self.conditions.setMaximumHeight(150);form.addRow(self.label('参与比较的条件','Conditions to compare'),self.conditions)
        self.bindings.append((self.paired,'重复测量（同一动物跨条件）','Repeated measures (same animals across conditions)'));form.addRow(self.paired)
        self.comparison_method=NoWheelComboBox();form.addRow(self.label('检验方法','Test'),self.comparison_method)
        self.only_control=WrappingCheckBox();self.bindings.append((self.only_control,'仅与指定对照比较','Compare against a control only'));self.control=NoWheelComboBox();form.addRow(self.only_control,self.control)
        self.stratify=WrappingCheckBox();self.stratify.setChecked(not getattr(workspace,'aligned',False));self.bindings.append((self.stratify,'按事件类型分别统计','Stratify by event type'));form.addRow(self.stratify)
        box.addWidget(self.label('先计算区间统计或动力学指标。trial先在session内平均，再在动物/条件内等权平均session。重复测量只使用所选条件均完整的动物；总体检验与事后比较分别显示，输出校正p值及校正范围。','Calculate interval or kinetic summaries first. Average trials within sessions, then sessions equally within animal/condition. Repeated measures use complete subjects only. Omnibus and post-hoc tables report adjusted p-values and their correction scope.'))
        self.conditions.itemChanged.connect(self.update_methods);self.paired.toggled.connect(self.update_methods);self.only_control.toggled.connect(lambda value:self.control.setEnabled(value));self.control.setEnabled(False)
        self.group_source.currentIndexChanged.connect(self.group_controls_changed);self.condition_source.currentIndexChanged.connect(self.refresh_conditions)
        self.group_controls_changed()
        box.addWidget(self.button('查看／编辑文件信息','View / edit file information',self.edit_metadata))
        box.addWidget(self.button('计算动物汇总与条件比较','Calculate animal summaries and comparisons',self.groups));box.addStretch();self.tabs.addTab(page,'')
        from .kinetics_ui import KineticsPanel
        self.kinetic=KineticsPanel(workspace);self.tabs.addTab(self.kinetic,'')
        page=W.QWidget();box=W.QVBoxLayout(page);form=W.QFormLayout();form.setRowWrapPolicy(W.QFormLayout.WrapLongRows);form.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);form.setFormAlignment(QtCore.Qt.AlignTop);form.setVerticalSpacing(6);box.addLayout(form)
        self.correlation_metric=NoWheelComboBox()
        for label,key in [('ΔF/F0 / ΔR/R0','dff'),('Z-score','z'),('最终处理信号','processed'),('全部数据类型','all')]:self.correlation_metric.addItem(label,key)
        form.addRow(self.label('结果类型','Result type'),self.correlation_metric);self.correlation_metric.currentIndexChanged.connect(self.refresh)
        self.correlation_layout=box;self.correlation_form=form
        self.correlation_choices=WrappingChannelChoices();self.correlation_checks={}
        self.correlation_all=W.QCheckBox();self.bindings.append((self.correlation_all,'全部通道','All channels'));self.correlation_all.toggled.connect(self.select_channels)
        form.addRow(self.label('参与分析的通道','Channels to analyze'));form.addRow(self.correlation_choices)
        self.lag=workspace.number(5.,0,1000);self.method=NoWheelComboBox();self.method.addItems(['pearson','spearman'])
        form.addRow(self.label('最大滞后 (s)','Maximum lag (s)'),self.lag);form.addRow(self.label('相关方法','Correlation method'),self.method)
        box.addWidget(self.label('仅比较同一文件内的同步通道。正滞后表示B晚于A；间隔取加工后时间步长，不跨缺失段插值。不提供基于采样点独立假设的p值；相关不代表因果。','Synchronized channels within each file only. Positive lag means B follows A. Uses processed sample spacing; never interpolates across gaps. No sample-independent p-values; correlation is not causation.'))
        self.correlation_run=self.button('计算交叉相关','Calculate cross-correlation',self.regions);box.addWidget(self.correlation_run);box.setAlignment(QtCore.Qt.AlignTop);self.tabs.addTab(page,'')
        self.analysis_pages=[self.tabs.widget(i) for i in range(self.tabs.count())]
        for i in (1,3):
            page=self.analysis_pages[i];self.tabs.removeTab(i);scroll=W.QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(page);self.tabs.insertTab(i,scroll,"")
        common=W.QWidget();self.common_controls=common
        common_layout=W.QVBoxLayout(common);common_layout.setContentsMargins(0,0,0,0)
        common_layout.addWidget(self.button('刷新通道','Refresh channels',self.refresh))
        times=W.QFormLayout();times.setRowWrapPolicy(W.QFormLayout.WrapLongRows);times.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);times.setFormAlignment(QtCore.Qt.AlignTop);times.setVerticalSpacing(6)
        times.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow)
        self.start=workspace.number(0.);self.end=workspace.number(100.)
        aligned=getattr(workspace,'aligned',False)
        times.addRow(self.label('开始 (事件相对秒)' if aligned else '开始 (记录秒)','Start (event-relative seconds)' if aligned else 'Start (recording seconds)'),self.start)
        times.addRow(self.label('结束 (事件相对秒)' if aligned else '结束 (记录秒)','End (event-relative seconds)' if aligned else 'End (recording seconds)'),self.end)
        common_layout.addLayout(times)
        root.addWidget(W.QWidget());self.channel_label=self.label("参与分析的通道","Channels to analyze");root.addWidget(self.channel_label);self.channels=W.QListWidget();self.channels.setMinimumHeight(160);root.addWidget(self.channels)
        self.result_label=self.label("结果表","Result table");root.addWidget(self.result_label)
        self.result=NoWheelComboBox();self.result.currentTextChanged.connect(self.render);root.addWidget(self.result)
        self.pair_label=self.label("滞后曲线的通道对","Channel pair for lag curve");root.addWidget(self.pair_label)
        self.pair=NoWheelComboBox();self.pair.currentTextChanged.connect(self.render);root.addWidget(self.pair)
        self.status=self.label('结果随项目保存，可直接复制；修改参数后请重新计算。','Results are saved with the project and can be copied. Recalculate after edits.');root.addWidget(self.status)
        self.table=CopyTable();self.table.setMinimumHeight(100);self.table.setEditTriggers(W.QAbstractItemView.NoEditTriggers);root.addWidget(self.table,1)
        self.figure=Figure(figsize=(6,2));self.canvas=FigureCanvasQTAgg(self.figure);self.canvas.setMinimumHeight(240);root.addWidget(self.canvas,1)
        self.canvas.setMinimumWidth(260)
        root.addWidget(self.button('复制当前结果（含表头）','Copy current result with headers',self.copy));self.shared_widgets=[root.itemAt(i).widget() for i in range(1,root.count()) if root.itemAt(i).widget() is not None]
        self.result_area=W.QWidget();result_layout=W.QVBoxLayout(self.result_area);result_layout.setContentsMargins(0,0,0,0)
        items=[]
        while root.count()>1:items.append(root.takeAt(1).widget())
        self.common_strip=items[0];self.correlation_form.insertRow(3,self.common_controls);self.common_strip.hide()
        self.channel_area=W.QWidget();channel_layout=W.QVBoxLayout(self.channel_area);channel_layout.setContentsMargins(0,0,0,0);channel_layout.addWidget(self.channel_label)
        buttons=W.QHBoxLayout();buttons.addWidget(self.button('全选','Select all',lambda:self.select_channels(True)));buttons.addWidget(self.button('全不选','Select none',lambda:self.select_channels(False)));channel_layout.addLayout(buttons);channel_layout.addWidget(self.channels,1)
        output=W.QWidget();output_layout=W.QVBoxLayout(output);output_layout.setSizeConstraint(W.QLayout.SetMinimumSize);output_layout.setContentsMargins(0,0,0,0)
        self.result_tabs=W.QTabWidget();self.preview_page=W.QWidget();preview_layout=W.QVBoxLayout(self.preview_page);preview_layout.setContentsMargins(0,0,0,0)
        from .correlation_preview import CorrelationOverview
        self.overview=CorrelationOverview(self);self.overlay_file=self.overview.file_choice

        self.toolbar=NavigationToolbar2QT(self.canvas,output);self.navigation=PlotNavigation(self.canvas,self.toolbar,auto_bind=True)
        lag_panel=W.QWidget();lag_layout=W.QVBoxLayout(lag_panel);lag_layout.setContentsMargins(0,0,0,0)
        lag_layout.addWidget(self.pair_label);lag_layout.addWidget(self.pair);lag_layout.addWidget(self.toolbar);lag_layout.addWidget(self.canvas,1)
        self.pair_identity=WrappingLabel();self.pair_identity.setWordWrap(True);lag_layout.addWidget(self.pair_identity)
        from .figure_export import compact_region_toolbar
        self.lag_toolbar_strip=compact_region_toolbar(self.toolbar)
        from .plot_navigation import PlotShortcutTarget
        self.region_shortcut_targets=[]
        for graph,toolbar in ((self.overview.overlay_canvas,self.overview.overlay_navigation.toolbar),(self.overview.matrix_canvas,self.overview.matrix_navigation.toolbar),(self.canvas,self.toolbar)):
            target=PlotShortcutTarget(graph,toolbar);self.region_shortcut_targets.append(target)
            graph.mpl_connect('button_press_event',lambda event,target=target:self.activate_plot_shortcuts(target))
        self.overview.splitter.addWidget(lag_panel);self.overview.splitter.setSizes([400,400,400]);preview_layout.addWidget(self.overview.build_display_header(lag_panel));preview_layout.addWidget(self.overview,1)
        self.table_page=W.QWidget();table_layout=W.QVBoxLayout(self.table_page);table_layout.setContentsMargins(0,0,0,0);table_layout.addWidget(self.result_label);table_layout.addWidget(self.result);table_layout.addWidget(self.table,1)
        self.result_tabs.addTab(self.preview_page,'');self.result_tabs.addTab(self.table_page,'');output_layout.addWidget(self.status);output_layout.addWidget(self.result_tabs,1);table_layout.addWidget(items[-1]);table_layout.addWidget(self.button('保存 CSV…','Save CSV…',self.save_csv))
        self.content_splitter=WorkspaceSplitter();self.content_splitter.addWidget(self.channel_area);self.output_container=output;self.content_splitter.addWidget(output);self.content_splitter.setSizes([270,720]);result_layout.addWidget(self.content_splitter,1)
        root.removeWidget(self.tabs);self.panel_splitter=WorkspaceSplitter(QtCore.Qt.Vertical);self.panel_splitter.addWidget(self.tabs);self.panel_splitter.addWidget(self.result_area);root.addWidget(self.panel_splitter)
        self.tabs.setMinimumHeight(120);self.result_area.setMinimumHeight(200);self.panel_splitter.setSizes([220,540]);self._previous_mode=0;self._mode_sizes={}
        self._correlation_stale=True
        self.start.valueChanged.connect(self.correlation_changed);self.end.valueChanged.connect(self.correlation_changed);self.lag.valueChanged.connect(self.correlation_changed);self.method.currentTextChanged.connect(self.correlation_changed)
        self.channels.itemChanged.connect(self.correlation_changed)
        self.tabs.currentChanged.connect(self.analysis_changed);self.translate();self.analysis_changed()

    def tx(self,z,e):return self.workspace.tx(z,e)
    def populate_correlation_choices(self):
        layout=self.correlation_choices.layout()
        while layout.count():
            item=layout.takeAt(0)
            if item.widget() and item.widget() is not self.correlation_all:item.widget().hide();item.widget().deleteLater()
        layout.addWidget(self.correlation_all)
        self.correlation_checks={}
        for i in range(self.channels.count()):
            item=self.channels.item(i)
            if not item.flags() & QtCore.Qt.ItemIsUserCheckable:continue
            box=W.QCheckBox(item.text().replace('dF_F0','ΔF/F0').replace('dR_R0','ΔR/R0'))
            box.setChecked(item.checkState()==QtCore.Qt.Checked);layout.addWidget(box);self.correlation_checks[item.text()]=box
            box.toggled.connect(lambda checked,row=i:self.channels.item(row).setCheckState(QtCore.Qt.Checked if checked else QtCore.Qt.Unchecked))
        self.correlation_choices.sync_height()
        self.sync_correlation_all()

    def sync_correlation_all(self):
        self.correlation_all.blockSignals(True);self.correlation_all.setChecked(bool(self.correlation_checks) and all(box.isChecked() for box in self.correlation_checks.values()));self.correlation_all.setEnabled(bool(self.correlation_checks));self.correlation_all.blockSignals(False)

    def correlation_changed(self,*_):
        self._correlation_stale=True
        for name,box in self.correlation_checks.items():
            item=next((self.channels.item(i) for i in range(self.channels.count()) if self.channels.item(i).text()==name),None)
            if item:
                box.blockSignals(True);box.setChecked(item.checkState()==QtCore.Qt.Checked);box.blockSignals(False)
        self.sync_correlation_all()
        if self.tabs.currentIndex()==3:
            self.status.setText(self.tx('参数已改变；左侧预览已更新，请重新计算相关性。','Parameters changed; input preview updated. Recalculate correlations.'));self.render()

    def correlation_signature(self):
        selected=tuple(self.channels.item(i).text() for i in range(self.channels.count()) if self.channels.item(i).checkState()==QtCore.Qt.Checked)
        return (selected,self.start.value(),self.end.value(),self.lag.value(),self.method.currentText(),tuple((r['config'].path,id(r.get('result'))) for i,r in enumerate(self.workspace.records) if (self.workspace.files.item(i) is not None and self.workspace.files.item(i).checkState()==QtCore.Qt.Checked)))
    def label(self,z,e):
        w=WrappingLabel();w.setWordWrap(True);self.bindings.append((w,z,e));return w
    def button(self,z,e,cb):
        w=WrappingPushButton();w.clicked.connect(cb);self.bindings.append((w,z,e));return w
    def translate(self):
        for w,z,e in self.bindings:w.setText(self.tx(z,e))
        for i,(z,e) in enumerate([('区间统计','Interval statistics'),('条件比较','Condition comparison'),('动力学分析','Kinetic properties'),('多脑区关系','Region relationships')]):self.tabs.setTabText(i,self.tx(z,e))
        for i in range(self.measure.count()):
            key=self.measure.itemData(i)
            self.measure.setItemText(i,self.tx(*{'mean':('均值','Mean'),'auc':('总AUC','Total AUC'),'maximum':('最大值','Maximum'),'minimum':('最小值','Minimum'),'sd':('标准差','SD'),'time_weighted_mean':('时间加权均值','Time-weighted mean'),'latency_s':('Latency','Latency'),'rise_time_s':('Rise time','Rise time'),'fall_time_s':('Fall time','Fall time'),'t50_s':('t50','t50'),'tau_s':('τ','τ')}[key]))
        self.correlation_metric.setItemText(2,self.tx('最终处理信号','Final processed signal'));self.correlation_metric.setItemText(3,self.tx('全部数据类型','All data types'))
        self.result_tabs.setTabText(0,self.tx("曲线预览","Curve preview"));self.result_tabs.setTabText(1,self.tx("结果表","Result table"))
        self.group_source.setItemText(0,self.tx('区间统计','Interval statistics'));self.group_source.setItemText(1,self.tx('动力学分析','Kinetic properties'))
        for i,(z,e) in enumerate([('文件／试次信息','File / trial metadata'),('分析区间','Analysis windows'),('事件标签／编码','Event label / code')]):self.condition_source.setItemText(i,self.tx(z,e))
        self.overview.translate();self.update_methods();self.kinetic.translate();self.refresh_results()
        self.metadata_dialog.setWindowTitle(self.tx('文件信息','File information'))
        self.meta.setHorizontalHeaderLabels([self.tx('文件','File'),self.tx('动物ID','Animal ID'),self.tx('实验/session','Session'),self.tx('条件','Condition')])
    def activate_plot_shortcuts(self,target):
        self._active_region_plot=target;target.canvas.setFocus();self.workspace.host.update_cursor_shortcuts()

    def active_plot_shortcuts(self):
        if self.tabs.currentIndex()!=3 or self.result_tabs.currentWidget() is not self.preview_page:return None
        visible=[target for target in self.region_shortcut_targets if target.canvas.isVisible()]
        if not visible:return None
        focus=W.QApplication.focusWidget()
        for target in visible:
            if focus is target.canvas or (focus is not None and target.canvas.parentWidget().isAncestorOf(focus)):return target
        previous=getattr(self,'_active_region_plot',None)
        return previous if previous in visible else visible[0]

    def analysis_changed(self,*_):
        mode=self.tabs.currentIndex()
        if self._previous_mode in (1,3) and not self.result_area.isHidden():self._mode_sizes[self._previous_mode]=self.panel_splitter.fractions()
        if mode==3:
            self.correlation_layout.addWidget(self.result_area,1)
            self.result_area.setVisible(True);self.result_area.setMinimumHeight(380);self.canvas.setMinimumHeight(180)
            for widget in self.shared_widgets:widget.setVisible(True)
            self.common_strip.hide();self.common_controls.show();self.channel_area.hide();self.channels.hide();self.channel_label.hide()
            self.tabs.setMinimumHeight(700);self.refresh();self.refresh_results();self.result_tabs.setTabVisible(0,True)
            if self._previous_mode!=3:self.result_tabs.setCurrentWidget(self.preview_page)
            self._previous_mode=mode;return
        self.canvas.setMinimumHeight(240)
        if self.result_area.parentWidget() is not self.panel_splitter:self.panel_splitter.addWidget(self.result_area)
        interval=mode in (0,2)
        self.result_area.setVisible(not interval)
        self.result_area.setMinimumHeight(470 if mode==3 else 200)
        for widget in self.shared_widgets:widget.setVisible(not interval)
        self.common_controls.setVisible(mode==3);self.common_strip.setVisible(mode==3);self.channel_area.setVisible(mode==3);self.channels.setVisible(mode==3);self.channel_label.setVisible(mode==3)
        if not interval:
            page=self.tabs.widget(mode);content=page.widget() if isinstance(page,W.QScrollArea) else page
            preferred=min(max(200,self.fontMetrics().height()*18),max(200,int(self.height()*.45)))
            self.tabs.setMinimumHeight(240)
            self.refresh();self.common_controls.setVisible(mode==3);self.common_strip.setVisible(mode==3);self.channel_area.setVisible(mode==3);self.channels.setVisible(mode==3);self.channel_label.setVisible(mode==3);self.refresh_results()
            fraction=min(.7,max(.55,preferred/max(self.height(),1)));self.panel_splitter.set_fractions(self._mode_sizes.get(mode,[fraction,1-fraction]))
        if interval:self.tabs.setMinimumHeight(620 if mode==2 else 360)
        if mode==2:self.kinetic.refresh()
        self.result_tabs.setTabVisible(0,mode==3)
        if mode==1:self.result_tabs.setCurrentWidget(self.table_page)
        elif mode==3 and self._previous_mode!=3:self.result_tabs.setCurrentWidget(self.preview_page)
        self._previous_mode=mode

    def select_channels(self,checked):
        self.channels.blockSignals(True)
        for i in range(self.channels.count()):
            item=self.channels.item(i)
            if item.flags() & QtCore.Qt.ItemIsUserCheckable:item.setCheckState(QtCore.Qt.Checked if checked else QtCore.Qt.Unchecked)
        self.channels.blockSignals(False);self.correlation_changed()

    def result_key(self):return self.result.currentData() or ""

    def refresh_results(self,preferred=None):
        mode=self.tabs.currentIndex()
        allowed={1:("animal_summary","group_descriptives","omnibus_tests","posthoc_tests","condition_comparison"),3:("region_summary","lag_curves")}.get(mode,())
        names=[name for name in allowed if name in self.frames];current=preferred or self.result_key()
        self.result.blockSignals(True);self.result.clear()
        labels={'group_descriptives':('条件描述统计','Condition descriptives'),'omnibus_tests':('总体检验','Omnibus tests'),'posthoc_tests':('事后比较','Post-hoc tests'),'animal_summary':('动物汇总','Animal summary'),'condition_comparison':('条件比较','Condition comparison'),'transients':('瞬变明细','Transient details'),'transient_summary':('瞬变汇总','Transient summary'),'region_summary':('通道关系汇总','Channel relationship summary'),'lag_curves':('滞后曲线','Lag curves')}
        for key in names:self.result.addItem(self.tx(*labels[key]),key)
        if not names:
            self.result.addItem(self.tx("尚无结果，请先计算","No results yet; calculate first"),None);self.result.setCurrentIndex(0)
        self.result.setEnabled(bool(names))
        self.result.setPlaceholderText(self.tx('尚无结果，请先计算','No results yet; calculate first'))
        if current in names:self.result.setCurrentIndex(self.result.findData(current))
        self.result.blockSignals(False);self.render()

    def edit_metadata(self):
        self.refresh();self.metadata_dialog.exec_();self.refresh_conditions()
        self.workspace.statistics.render();self.kinetic.render_table();self.render()

    def fill_metadata(self):
        rows=sorted({i.row() for i in self.meta.selectedIndexes()})
        if not rows:return
        keys=[self.tx('动物ID','Animal ID'),self.tx('实验/session','Session'),self.tx('条件','Condition')]
        key,ok=W.QInputDialog.getItem(self.metadata_dialog,self.tx('批量填写','Batch fill'),self.tx('字段','Field'),keys,0,False)
        if not ok:return
        value,ok=W.QInputDialog.getText(self.metadata_dialog,key,self.tx('填写值','Value'))
        if ok:
            for row in rows:self.meta.setItem(row,keys.index(key)+1,W.QTableWidgetItem(value.strip()))

    def metadata(self):
        return [dict(zip(['file','animal','session','condition'],[(self.meta.item(r,c).data(QtCore.Qt.UserRole) if c==0 and self.meta.item(r,c).data(QtCore.Qt.UserRole) is not None else self.meta.item(r,c).text().strip()) if self.meta.item(r,c) else '' for c in range(4)])) for r in range(self.meta.rowCount())]
    def file_key(self,record):
        path=record['config'].path
        return Path(path).stem if getattr(self.workspace,'aligned',False) else str(Path(path).resolve())
    def refresh(self):
        current={m['file']:m for m in self.metadata()};self.saved_metadata.update(current);self.meta.setRowCount(0)
        names=[]
        for r,record in enumerate(self.workspace.records):
            name=Path(record['config'].path).stem;identity=self.file_key(record)
            legacy=self.saved_metadata.get(name) if sum(Path(r['config'].path).stem==name for r in self.workspace.records)==1 else None
            m=dict(self.saved_metadata.get(identity) or legacy or dict(file=identity,animal=name,session=name,condition='A'));m['file']=identity
            self.meta.insertRow(r)
            for c,key in enumerate(['file','animal','session','condition']):
                item=W.QTableWidgetItem(m[key]);self.meta.setItem(r,c,item)
                if c==0:
                    item.setFlags(item.flags()&~QtCore.Qt.ItemIsEditable)
                    item.setData(QtCore.Qt.UserRole,identity);item.setText(name);item.setToolTip(record['config'].path)
                    if record.get('aligned_identity'):
                        source=record['aligned_identity'];item.setData(QtCore.Qt.UserRole,m[key]);item.setText(f"{source['animal']} · E{source['event_number']} · {source.get('event_label') or source.get('event_code')}");item.setToolTip(source['file'])
            if record['result'] is not None:
                suffixes={'dff':(' | dF_F0',' | dR_R0'),'z':(' | zscore',),'processed':(' | processed',),'all':(' | dF_F0',' | dR_R0',' | zscore',' | processed')}[self.correlation_metric.currentData()]
                names.extend(c for c in record['result'] if c.endswith(suffixes))
        previous={self.channels.item(i).text():self.channels.item(i).checkState() for i in range(self.channels.count())};self.channels.blockSignals(True);self.channels.clear()
        for name in dict.fromkeys(names):
            item=W.QListWidgetItem(name);item.setCheckState(previous.get(name,QtCore.Qt.Checked if self.correlation_metric.currentData()!='all' or name.endswith((' | dF_F0',' | dR_R0')) else QtCore.Qt.Unchecked));self.channels.addItem(item)
        if not self.channels.count():
            item=W.QListWidgetItem(self.tx('尚无已处理通道，请先完成预处理','No processed channels; complete pretreatment first'));item.setFlags(QtCore.Qt.NoItemFlags);self.channels.addItem(item)
        self.channels.blockSignals(False);self.populate_correlation_choices();self.overview.refresh_files()
        if getattr(self,'_calculated_signature',None)!=self.correlation_signature():self._correlation_stale=True
        self.render()
        self.refresh_conditions()
    def jobs(self,indices=None):
        if hasattr(self.workspace,"ensure_current"):self.workspace.ensure_current()
        selected=[self.channels.item(i).text() for i in range(self.channels.count()) if self.channels.item(i).checkState()==QtCore.Qt.Checked]
        jobs=[]
        for i,r in enumerate(self.workspace.records):
            if indices is not None and i not in indices:continue
            if not (self.workspace.files.item(i) is not None and self.workspace.files.item(i).checkState()==QtCore.Qt.Checked):continue
            if r['result'] is None:raise ValueError(self.tx('请完成勾选文件的预处理','Complete pretreatment for checked files'))
            cols=[c for c in selected if c in r['result']]
            if cols:jobs.append((self.file_key(r),r['result'].copy(),cols))
        if not jobs:raise ValueError(self.tx('请刷新并勾选结果通道','Refresh and select result channels'))
        return jobs
    def launch(self,task,action="relationships"):
        if self.worker and self.worker.isRunning():return
        self.running_action=action
        self.worker=ResearchWorker(task);self.worker.done.connect(self.completed);self.setEnabled(False);self.worker.start()
    def completed(self,frames,error):
        self.setEnabled(True)
        if error:
            from .activity_log import record_analysis
            record_analysis(self.workspace,self.running_action,error=error)
            self.workspace.host.message(error);return
        from .activity_log import record_analysis
        action='relationships' if 'lag_curves' in frames else 'conditions'
        parameters=dict(start_s=self.start.value(),end_s=self.end.value(),maximum_lag_s=self.lag.value(),method=self.method.currentText(),channels=[name for name,box in self.correlation_checks.items() if box.isChecked()]) if action=='relationships' else dict(source=self.group_source.currentData(),metric=self.measure.currentData(),test=self.comparison_method.currentData(),paired=self.paired.isChecked(),conditions=[self.conditions.item(i).text() for i in range(self.conditions.count()) if self.conditions.item(i).checkState()==QtCore.Qt.Checked])
        record_analysis(self.workspace,action,parameters,{key:len(frame) for key,frame in frames.items()})
        if action=='relationships' and getattr(self.workspace,'aligned',False) and getattr(getattr(self.workspace.result,'settings',None),'trial_batch',False):
            for key,frame in list(frames.items()):
                old=self.frames.get(key)
                if old is not None and not old.empty and 'file' in old:
                    frames[key]=pd.concat([old[~old.file.isin(getattr(self,'_calculation_files',set()))],frame],ignore_index=True)
        self.frames.update(frames);self.refresh_results("lag_curves" if "lag_curves" in frames else None)
        if "lag_curves" in frames:self._correlation_stale=False;self._calculated_signature=self.correlation_signature();self.render();self.result_tabs.setCurrentWidget(self.preview_page)
        self.status.setText(self.tx('计算完成；结果对应最近一次计算的参数与数据。','Complete; results refer to the last calculated parameters and data.'))
    def group_frame(self,indices=None):
        if self.group_source.currentData()=='kinetics':
            data=self.kinetic.summary.copy()
            if len(data):
                data['file']=data['file'].map(lambda p:Path(p).stem if getattr(self.workspace,'aligned',False) else str(Path(p).resolve()));data['metric']=data.signal.map(lambda s:s.rsplit(' | ',1)[-1])
                if 'tau_s' in data and 'fit_reliable' in data:data.loc[~data.fit_reliable.fillna(False),'tau_s']=np.nan
            if len(data):
                allowed={self.file_key(r) for i,r in enumerate(self.workspace.records) if not r.get('descriptive_only') and (self.workspace.files.item(i) is not None and self.workspace.files.item(i).checkState()==QtCore.Qt.Checked)};data=data[data.file.isin(allowed)]
            if indices is not None and len(data):data=data[data.file.isin({self.file_key(self.workspace.records[i]) for i in indices})]
            return data
        frames=[r['statistics'].assign(file=self.file_key(r)) for i,r in enumerate(self.workspace.records) if r.get('statistics') is not None and not r.get('descriptive_only') and (self.workspace.files.item(i) is not None and self.workspace.files.item(i).checkState()==QtCore.Qt.Checked)]
        data=pd.concat(frames,ignore_index=True) if frames else pd.DataFrame()
        if indices is not None and len(data):data=data[data.file.isin({self.file_key(self.workspace.records[i]) for i in indices})]
        return data
    def group_controls_changed(self,*_):
        selected=self.measure.currentData();self.measure.clear()
        keys=['mean','auc','maximum','minimum','sd','time_weighted_mean'] if self.group_source.currentData()=='interval' else ['latency_s','rise_time_s','fall_time_s','t50_s','tau_s']
        for key in keys:self.measure.addItem(self.tx(*{'mean':('均值','Mean'),'auc':('总AUC','Total AUC'),'maximum':('最大值','Maximum'),'minimum':('最小值','Minimum'),'sd':('标准差','SD'),'time_weighted_mean':('时间加权均值','Time-weighted mean'),'latency_s':('Latency (s)','Latency (s)'),'rise_time_s':('Rise time (s)','Rise time (s)'),'fall_time_s':('Fall time (s)','Fall time (s)'),'t50_s':('t50 (s)','t50 (s)'),'tau_s':('τ (s)','τ (s)')}[key]),key)
        if selected in keys:self.measure.setCurrentIndex(self.measure.findData(selected))
        self.refresh_conditions()
    def refresh_conditions(self,*_):
        if not hasattr(self,'conditions'):return
        selected={self.conditions.item(i).text():self.conditions.item(i).checkState() for i in range(self.conditions.count())};source=self.condition_source.currentData()
        if source=='metadata':
            valid={self.file_key(r) for r in self.workspace.records if not r.get('descriptive_only')};names=[r['condition'] for r in self.metadata() if r['condition'] and r['file'] in valid]
        else:
            data=self.group_frame()
            if source=='windows':names=list(data.window.unique()) if 'window' in data else []
            else:names=list(data.event_label.fillna('').where(data.event_label.fillna('').ne(''),data.event_code.astype(str)).unique()) if 'event_label' in data and 'event_code' in data else list(data.event_code.astype(str).unique()) if 'event_code' in data else []
        self.conditions.blockSignals(True);self.conditions.clear();control=self.control.currentText();self.control.clear()
        for name in dict.fromkeys(names):
            item=W.QListWidgetItem(str(name));item.setCheckState(selected.get(str(name),QtCore.Qt.Checked));self.conditions.addItem(item);self.control.addItem(str(name))
        self.control.setCurrentText(control);self.conditions.blockSignals(False);self.update_methods()
    def update_methods(self,*_):
        if not hasattr(self,'comparison_method'):return
        previous=self.comparison_method.currentData();n=sum(self.conditions.item(i).checkState()==QtCore.Qt.Checked for i in range(self.conditions.count()));two=n==2
        if self.paired.isChecked():options=[('配对t检验 + Holm','Paired t + Holm','paired_t'),('Wilcoxon + Holm','Wilcoxon + Holm','wilcoxon')] if two else [('重复测量ANOVA（GG）+ 配对t-Holm','Repeated ANOVA (GG) + paired t-Holm','rm'),('Friedman + 配对Wilcoxon-Holm','Friedman + paired Wilcoxon-Holm','friedman')]
        else:options=[('Welch t + Holm','Welch t + Holm','welch_t'),('Student t + Holm','Student t + Holm','student'),('Mann–Whitney U + Holm','Mann–Whitney U + Holm','mannwhitney')] if two else [('Welch ANOVA + Games–Howell','Welch ANOVA + Games–Howell','welch'),('单因素ANOVA + Tukey／Dunnett','One-way ANOVA + Tukey / Dunnett','anova'),('Kruskal–Wallis + Dunn-Holm','Kruskal–Wallis + Dunn-Holm','kruskal')]
        self.comparison_method.clear()
        for z,e,key in options:self.comparison_method.addItem(self.tx(z,e),key)
        if self.comparison_method.findData(previous)>=0:self.comparison_method.setCurrentIndex(self.comparison_method.findData(previous))
    def groups(self):
        self.refresh()
        try:
            if hasattr(self.workspace,"ensure_current"):self.workspace.ensure_current()
            from .analysis_scope import analysis_indices
            indices=analysis_indices(self.workspace)
            if indices is None:return
            data=self.group_frame(indices);meta=self.metadata();measure=self.measure.currentData();method=self.comparison_method.currentData();conditions=[self.conditions.item(i).text() for i in range(self.conditions.count()) if self.conditions.item(i).checkState()==QtCore.Qt.Checked];control=self.control.currentText() if self.only_control.isChecked() else None;source=self.condition_source.currentData();stratify=self.stratify.isChecked()
            if data.empty:raise ValueError(self.tx('请先计算相应的区间或动力学统计','Calculate the selected interval or kinetic summaries first'))
            def task():
                summary=summarize_conditions(data,meta,measure,source,stratify);overall,pairs,descriptive=compare_groups(summary,measure,conditions,method,control)
                return {'animal_summary':summary,'omnibus_tests':overall,'posthoc_tests':pairs,'group_descriptives':descriptive}
            self.launch(task,'conditions')
        except Exception as e:self.workspace.host.message(str(e))
    def events(self):
        from .pretreat import arrays
        from .core import detect_events
        rows=[]
        for i,r in enumerate(self.workspace.records):
            if not (self.workspace.files.item(i) is not None and self.workspace.files.item(i).checkState()==QtCore.Qt.Checked):continue
            t,e=arrays(r["frame"],r["config"])
            rows.extend(dict(file=self.file_key(r),**event) for event in detect_events(t,e))
        self.completed({"event_durations":pd.DataFrame(rows)},None)

    def regions(self):
        try:
            from .analysis_scope import analysis_indices
            indices=analysis_indices(self.workspace)
            if indices is None:return
            jobs=self.jobs(indices);a,b=self.start.value(),self.end.value();lag=self.lag.value();method=self.method.currentText();types={self.file_key(r):('mean_curve' if r.get('descriptive_only') else 'individual_curve') for r in self.workspace.records};aligned=getattr(self.workspace,'aligned',False)
            self._calculation_files={job[0] for job in jobs}
            if any(len(cols)<2 for _,_,cols in jobs):raise ValueError(self.tx('每个文件至少选择两个通道','Select at least two channels per file'))
            def task():
                frames=[]
                for name,table,cols in jobs:
                    frame=relationships(table,cols,a,b,lag,method=method);frame['file']=name
                    if aligned:frame['curve_type']=types[name]
                    frames.append(frame)
                curves=pd.concat(frames,ignore_index=True);best=[]
                for _,part in curves.groupby(['file','channel_A','channel_B']):
                    valid=part.dropna(subset=['r']);zero=part.iloc[np.argmin(abs(part.lag_s))].to_dict();zero['zero_lag_r']=zero.pop('r');zero.pop('lag_s',None)
                    zero['peak_abs_r']=valid.loc[valid.r.abs().idxmax(),'r'] if len(valid) else np.nan;zero['peak_lag_s']=valid.loc[valid.r.abs().idxmax(),'lag_s'] if len(valid) else np.nan;best.append(zero)
                return {'region_summary':pd.DataFrame(best),'lag_curves':curves}
            self.launch(task)
        except Exception as e:self.workspace.host.message(str(e))
    def display_frame(self):
        from .table_identity import identity_first
        return identity_first(self.frames.get(self.result_key(),pd.DataFrame()),self.workspace)

    def render(self,*_):
        if getattr(self.workspace.host,"_restoring_project",False):return
        if "region_summary" in self.frames:self.frames["region_summary"]=self.frames["region_summary"].drop(columns=["lag_s"],errors="ignore")
        frame=self.frames.get(self.result_key(),pd.DataFrame());self.table.setRowCount(len(frame));self.table.setColumnCount(len(frame.columns));headers={'file':('文件','File'),'signal':('信号','Signal'),'animal':('动物ID','Animal ID'),'condition':('条件','Condition'),'metric':('指标','Metric'),'window':('区间','Window'),'mean':('均值','Mean'),'auc':('总AUC','Total AUC'),'maximum':('最大值','Maximum'),'minimum':('最小值','Minimum'),'sd':('标准差','SD'),'time_weighted_mean':('时间加权均值','Time-weighted mean'),'channel_A':('通道A','Channel A'),'channel_B':('通道B','Channel B'),'lag_s':('滞后 (s)','Lag (s)'),'valid_pairs':('有效配对点数','Valid pairs'),'zero_lag_r':('零滞后相关','Zero-lag r'),'peak_abs_r':('绝对值最大时的相关','r at maximum |r|'),'peak_lag_s':('对应滞后 (s)','Lag at maximum |r| (s)'),'time_s':('峰时间 (s)','Peak time (s)'),'amplitude':('峰值振幅','Peak amplitude'),'count':('峰数量','Peak count'),'rate_per_min':('每分钟频率','Rate per minute'),'threshold':('阈值','Threshold'),'prominence':('突出度','Prominence'),'half_prominence_width_s':('半突出度宽度 (s)','Half-prominence width (s)'),'above_median':('高于中位数的幅度','Amplitude above median'),'valid_duration_s':('有效时长 (s)','Valid duration (s)'),'note':('备注','Note'),'event_label':('事件标签','Event label'),'event_code':('事件编码','Event code'),'difference_B_minus_A':('差值 B−A','Difference B−A'),'CI95_low':('95%CI下限','95% CI lower'),'CI95_high':('95%CI上限','95% CI upper'),'effect':('效应量','Effect size'),'effect_type':('效应量类型','Effect size type')}
        headers.update({'method':('检验方法','Test method'),'statistic':('统计量','Statistic'),'p':('p值','p-value'),'p_raw':('未校正p值','Unadjusted p-value'),'p_adjusted':('组内比较校正p值','Within-stratum adjusted p'),'p_across_strata_Holm':('跨分层Holm校正p值','Across-strata Holm p'),'n_subjects':('动物数','Subjects'),'n_conditions':('条件数','Conditions'),'excluded_incomplete_subjects':('排除的不完整配对动物数','Incomplete subjects excluded'),'effect_size':('效应量','Effect size'),'correction':('校正方法','Correction'),'CI_scope':('置信区间范围','CI scope'),'condition_A':('条件A','Condition A'),'condition_B':('条件B','Condition B'),'epsilon_GG':('GG epsilon','GG epsilon'),'p_uncorrected':('未作GG校正p值','p without GG correction'),'curve_type':('曲线类型','Curve type')})
        frame=self.display_frame();self.table.setColumnCount(len(frame.columns))
        headers.update(animal=('动物 ID','Animal ID'),session=('实验名称','Session'))
        self.table.setHorizontalHeaderLabels([self.tx(*headers.get(c,(c,c))) for c in frame.columns])
        for i,row in enumerate(frame.itertuples(index=False,name=None)):
            for j,value in enumerate(row):
                item=W.QTableWidgetItem(format(value,".6g") if isinstance(value,(float,np.floating)) and np.isfinite(value) else str(value));item.setToolTip(str(value));item.setData(QtCore.Qt.UserRole,str(value));self.table.setItem(i,j,item)
        self.overview.draw()
        plot_frame=self.frames.get('lag_curves',pd.DataFrame()) if self.tabs.currentIndex()==3 and not self._correlation_stale else pd.DataFrame()
        plot_frame=self.overview.filter_file(plot_frame)
        self.canvas.setVisible(self.tabs.currentIndex()==3);self.pair.setVisible(len(plot_frame)>0);self.pair_label.setVisible(len(plot_frame)>0)
        self.figure.clear();self.figure.set_layout_engine("constrained");ax=self.figure.add_subplot(111)
        if len(plot_frame):
            frame=plot_frame
            pair_groups=list(frame.groupby(['channel_A','channel_B']+(['curve_type'] if 'curve_type' in frame else [])));had_items=self.pair.count()>0;selected=self.pair.currentData();self.pair.blockSignals(True);self.pair.clear();self.pair.addItem(self.tx('全部通道对','All channel pairs'),None)
            for key,_ in pair_groups:self.pair.addItem(f'A: {key[0]} → B: {key[1]}'+(' · '+key[2] if len(key)>2 else ''),list(key))
            if selected is not None:self.pair.setCurrentIndex(max(1,self.pair.findData(selected)))
            elif not had_items and pair_groups:self.pair.setCurrentIndex(1)
            self.pair.blockSignals(False);choice=self.pair.currentData()
            if choice is not None:self.pair_identity.setText(f'A: {choice[0]}\nB: {choice[1]}'.replace('dF_F0','ΔF/F0').replace('dR_R0','ΔR/R0'))
            else:self.pair_identity.setText(self.tx('各曲线的 A → B 对应关系见图例；正滞后表示 B 晚于 A。','See the legend for each A → B pair; positive lag means B follows A.'))
            for key,part in pair_groups:
                if choice is not None and list(key)!=choice:continue
                grid,mean,sem,n=average_lag_curves(part)
                if choice is not None and part.file.nunique()>1:
                    for _,curve in part.groupby('file'):plot_trace(ax,curve.lag_s,curve.r,lw=.6,alpha=.25)
                pair_label='\n'.join(textwrap.fill(value.replace('dF_F0','ΔF/F0').replace('dR_R0','ΔR/R0'),32) for value in (f'A: {key[0]}',f'B: {key[1]}'))
                line=plot_trace(ax,grid,mean,lw=1.7,label=pair_label)[0]
                if part.file.nunique()>1:ax.fill_between(grid,mean-sem,mean+sem,alpha=.13,color=line.get_color())
                if np.isfinite(mean).any():
                    i=int(np.nanargmax(abs(mean)));ax.axvline(grid[i],ls=':',color=line.get_color(),alpha=.7,lw=.8)
                    if choice is not None or len(pair_groups)==1:ax.annotate(f'{grid[i]:.3g} s',xy=(grid[i],mean[i]),xytext=(6,-16),textcoords='offset points',color=line.get_color())
            ax.axvline(0,color='#777777',lw=.7,ls='--');ax.axhline(0,color='#999999',lw=.6);ax.set_xlabel(self.tx('Δ时间 (s)\n正值表示B晚于A','ΔTime (s)\nPositive means B follows A'));ax.set_ylabel(self.tx('交叉相关系数','Cross-correlation'));ax.set_ylim(-1.05,1.05)
            if frame.file.nunique()>1:ax.text(.02,.97,self.tx('实线：文件均值；阴影：文件间SEM','Line: mean across files; band: SEM across files'),transform=ax.transAxes,va='top',fontsize=7)
            draggable_legend(ax,fontsize=7)
        elif self.tabs.currentIndex()==3:
            self.pair_identity.setText(self.tx('计算后显示 A、B 通道。正滞后表示 B 晚于 A。','A and B channels appear after calculation. Positive lag means B follows A.'))
            ax.text(.5,.5,self.tx('选择通道与时间范围后计算交叉相关','Select channels and a time range, then calculate cross-correlation'),ha='center',va='center',transform=ax.transAxes,color='#8fa3b2',wrap=True,in_layout=False);ax.set_axis_off()
        self.canvas.draw_idle()
    def save_csv(self):
        from .table_export import save_csv
        save_csv(self,self.display_frame(),self.tx,
                 (self.result_key() or 'analysis')+'.csv',
                 [self.table.horizontalHeaderItem(i).text() for i in range(self.table.columnCount())])

    def copy(self):W.QApplication.clipboard().setText(self.display_frame().to_csv(sep='\t',index=False))
    def snapshot(self):
        return dict(overview=self.overview.snapshot(),group_options=dict(source=self.group_source.currentData(),condition_source=self.condition_source.currentData(),method=self.comparison_method.currentData(),selected=[self.conditions.item(i).text() for i in range(self.conditions.count()) if self.conditions.item(i).checkState()==QtCore.Qt.Checked],control=self.control.currentText(),only_control=self.only_control.isChecked(),stratify=self.stratify.isChecked()),correlation_metric=self.correlation_metric.currentData(),correlation_stale=self._correlation_stale,correlation_file=self.overview.file_choice.currentData(),kinetics=self.kinetic.snapshot(),panel_fractions=self.panel_splitter.fractions(),channels=[self.channels.item(i).text() for i in range(self.channels.count()) if self.channels.item(i).checkState()==QtCore.Qt.Checked],metadata=self.metadata(),frames={k:json.loads(v.to_json(orient='split',double_precision=15)) for k,v in self.frames.items()},start=self.start.value(),end=self.end.value(),lag=self.lag.value(),method=self.method.currentText(),condition_a=self.a.text(),condition_b=self.b.text(),paired=self.paired.isChecked(),measure=self.measure.currentData())
    def restore(self,state):
        self.overview.restore(state.get("overview",{}))
        self.correlation_metric.blockSignals(True);self.correlation_metric.setCurrentIndex(max(0,self.correlation_metric.findData(state.get("correlation_metric","all" if state.get("channels") else "dff"))));self.correlation_metric.blockSignals(False)
        self.kinetic.restore(state.get("kinetics",{}))
        self.meta.setRowCount(0);self.saved_metadata={m['file']:m for m in state.get('metadata',[])};self.refresh();self.frames={k:pd.DataFrame(v['data'],columns=v['columns']) for k,v in state.get('frames',{}).items()};self.refresh_results()
        for name in ['start','end','lag']:
            if name in state:getattr(self,name).setValue(state[name])
        for i in range(self.channels.count()):
            if 'channels' in state:self.channels.item(i).setCheckState(QtCore.Qt.Checked if self.channels.item(i).text() in state['channels'] else QtCore.Qt.Unchecked)
        if state.get('panel_fractions'):self.panel_splitter.set_fractions(state['panel_fractions'])
        self.method.setCurrentText(state.get('method','pearson'));self.measure.setCurrentIndex(max(0,self.measure.findData(state.get('measure','mean'))));self.a.setText(state.get('condition_a','A'));self.b.setText(state.get('condition_b','B'));self.paired.setChecked(state.get('paired',True))
        options=state.get('group_options',{});self.group_source.setCurrentIndex(max(0,self.group_source.findData(options.get('source','interval'))));self.condition_source.setCurrentIndex(max(0,self.condition_source.findData(options.get('condition_source','metadata'))));self.stratify.setChecked(options.get('stratify',not getattr(self.workspace,'aligned',False)));self.only_control.setChecked(options.get('only_control',False));self.refresh_conditions()
        for i in range(self.conditions.count()):
            if options.get('selected') is not None:self.conditions.item(i).setCheckState(QtCore.Qt.Checked if self.conditions.item(i).text() in options['selected'] else QtCore.Qt.Unchecked)
        self.control.setCurrentText(options.get('control',''));self.comparison_method.setCurrentIndex(max(0,self.comparison_method.findData(options.get('method',''))))
        self.measure.setCurrentIndex(max(0,self.measure.findData(state.get('measure','mean'))))
        self._correlation_stale=state.get('correlation_stale',False) or 'lag_curves' not in self.frames
        self._calculated_signature=self.correlation_signature() if not self._correlation_stale else None
        self.overview.file_choice.setCurrentIndex(max(0,self.overview.file_choice.findData(state.get('correlation_file'))))
        self.populate_correlation_choices();self.render()
