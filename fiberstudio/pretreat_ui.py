"""Independent pretreatment workspace sharing Fiber Studio's visual controls."""
from dataclasses import asdict
from pathlib import Path
from datetime import datetime
import copy
import json

from .line_widths import plot_trace
import numpy as np
import pandas as pd
from .adaptive import AutoTable, FileHeight
from PyQt5 import QtCore, QtWidgets as W
from matplotlib.figure import Figure
from matplotlib.widgets import SpanSelector
from .appearance import FigureCanvasQTAgg
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT

from .display import WrappingLabel, NoWheelComboBox, ClickWheelDoubleSpinBox, WorkspaceSplitter, HorizontalStrip, WrappingPushButton, WrappingCheckBox
from .core import read_table, guess_columns, detect_events
from .plots import apply_plot_font, style_axis, reduce_trace
from .curves import process_curves
from .pretreat import Config, Level, config_from_dict, default_channels, arrays, level_value, process, export_results, bleach_signature, apply_channel_intervals, ratio_channel_name, processing_channels, remap_columns


class PretreatWorker(QtCore.QThread):
    progress = QtCore.pyqtSignal(str)
    completed = QtCore.pyqtSignal(object, object)

    def __init__(self, jobs):
        super().__init__()
        self.jobs = jobs
        self.checkpoint=None
        self.timings={}

    def run(self):
        import time
        started=time.perf_counter();successes, failures = [], []
        if self.checkpoint is not None:
            from .result_cache import resolve_results
            from .updating import atomic_json
            def check():
                if self.isInterruptionRequested():raise InterruptedError()
            try:
                self.progress.emit('Saving recovery checkpoint / 正在保存恢复点')
                path,snapshot=self.checkpoint
                value=resolve_results(snapshot,check);check()
                from .checkpoint_store import write_checkpoint
                write_checkpoint(path,value);check()
                self.timings['checkpoint_s']=time.perf_counter()-started
            except InterruptedError:
                self.completed.emit([],[]);return
            except Exception as error:
                self.completed.emit([],[(self.jobs[0][0],'Recovery checkpoint failed; processing not started / 恢复点保存失败，未开始处理: '+str(error))]);return
            finally:self.checkpoint=None
        processing=time.perf_counter()
        for job in self.jobs:
            index,frame,config,previous_details=job[:4]
            stage=job[4] if len(job)>4 else "all"
            selected=job[5] if len(job)>5 else None
            if self.isInterruptionRequested():
                break
            try:
                if stage=='bypass':
                    from .pretreat_skip import bypass_preprocessing
                    base,details=bypass_preprocessing(frame,config,previous_details,self.isInterruptionRequested)
                elif stage=='normalize':
                    from .pretreat import calculate_normalized
                    base,details=calculate_normalized(previous_details[0],config,previous_details[1],selected)
                elif stage in ('motion','motion_only'):
                    base,details=process(frame,config,cancelled=self.isInterruptionRequested,stage='motion' if previous_details is not None else 'all',previous=previous_details,selected_channels=selected,normalize_result=stage!='motion_only')
                elif stage=='bleach' and selected is not None:
                    base,details=process(frame,config,cancelled=self.isInterruptionRequested,stage='bleach',previous=previous_details,selected_channels=selected)
                elif previous_details is None:
                    base, details = process(frame, config,
                        lambda i,n,name: self.progress.emit(f"{Path(config.path).name} · {i+1}/{n} · {name}"),
                        self.isInterruptionRequested,stage=stage)
                else:
                    base,details=frame,copy.deepcopy(previous_details)
                    self.progress.emit(Path(config.path).name+" · curve processing")
                if previous_details is None or stage in ('motion','motion_only','normalize','bleach','bypass'):config=config_from_dict(details["config"])
                result,curve_info=(base,{}) if stage=="bleach" else process_curves(base,config.curve)
                details["config"]=asdict(config);details["curve_processing"]=curve_info
                if frame.attrs.get("import_info"):details["import_info"]=frame.attrs["import_info"]
                if stage!='bleach':
                    from .trace_tools import qc_snapshot
                    qc_snapshot(result,config,details)
                successes.append((index,result,details,base))
            except InterruptedError:
                break
            except Exception as exc:
                failures.append((index, str(exc)))
        self.timings["processing_s"]=time.perf_counter()-processing
        self.completed.emit(successes, failures)


class PretreatWorkspace(W.QWidget):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.records = []
        self.current = -1
        self.channel_index = -1
        self.loading = False
        self.worker = None
        self._draw_timer=QtCore.QTimer(self);self._draw_timer.setSingleShot(True);self._draw_timer.timeout.connect(self.draw)
        self._pending=False
        self.selector = None
        self.selection_target = None
        self.selection_buttons={}
        self.text_bindings = []
        self._build()
        self.translate()

    def tx(self, zh, en):
        return zh if self.host.lang == "zh" else en

    def label(self, zh, en):
        label = WrappingLabel()
        label.setWordWrap(True)
        self.text_bindings.append((label, zh, en))
        return label

    def button(self, zh, en, callback):
        button = WrappingPushButton()
        self.text_bindings.append((button, zh, en))
        button.clicked.connect(callback)
        return button

    def check(self, zh, en, checked=False):
        box = WrappingCheckBox()
        box.setChecked(checked)
        self.text_bindings.append((box, zh, en))
        return box

    def combo(self, options):
        widget = NoWheelComboBox()
        widget.setMinimumWidth(0);widget.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Fixed)
        for zh,en,data in options:
            widget.addItem(self.tx(zh,en), data)
        widget.setProperty("pretreat_options", options)
        return widget

    def number(self, value=0., minimum=-1e12, maximum=1e12, cursor_kind="any"):
        from .cursor_fields import CursorValueSpinBox
        widget = CursorValueSpinBox(self.host.cursor_entries,cursor_kind)
        widget.setRange(minimum, maximum)
        widget.setDecimals(5)
        widget.setValue(value)
        widget.setKeyboardTracking(False)
        widget.setButtonSymbols(W.QAbstractSpinBox.NoButtons)
        widget.setMinimumWidth(0);widget.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Fixed)
        return widget

    def scroll(self, widget):
        area = W.QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(widget)
        return area

    def _build(self):
        root = W.QHBoxLayout(self)
        root.setContentsMargins(0,0,0,0)
        self.splitter = WorkspaceSplitter()
        root.addWidget(self.splitter)
        left = W.QWidget()
        left.setObjectName("sidePanel")
        left.setMinimumWidth(270)
        ll = W.QVBoxLayout(left)
        ll.setContentsMargins(0,0,8,0)
        outer=ll
        file_content=W.QWidget();ll=W.QVBoxLayout(file_content);ll.setContentsMargins(0,0,0,0)
        ll.addWidget(self.label("实验模式", "Experiment mode"))
        self.mode = self.combo([("单文件 · 多 trials","Single file · Multiple trials","trials"),
                               ("多文件 · 一文件一动物","Multiple files · One animal per file","files"),
                               ("数据预处理","Data pretreatment","pretreat")])
        self.mode.setCurrentIndex(2)
        self.mode.currentIndexChanged.connect(lambda: self.host.mode.setCurrentIndex(self.host.mode.findData(self.mode.currentData())))
        ll.addWidget(self.mode)
        from .display import WrappingChannelChoices
        file_actions=WrappingChannelChoices();actions=file_actions.layout()
        actions.addWidget(self.button("导入文件…","Import files…",self.add_files))
        actions.addWidget(self.button("文件夹…","Folder…",self.add_folder))
        actions.addWidget(self.button("移除","Remove",self.remove_current))
        self.select_all_files_button=self.button('全选','Select all',self.select_all_files)
        actions.addWidget(self.select_all_files_button)
        ll.addWidget(file_actions)
        self.files = W.QListWidget()
        from .file_menu import install_file_menu
        install_file_menu(self.files,lambda i:self.records[i]['config'].path,self.remove_file_at,lambda:self.host.lang,self.host.message,self.busy)
        self.files.setMinimumHeight(65)
        self.files.setMaximumHeight(16777215)
        self.files.currentRowChanged.connect(self.select_file)
        self.files.itemChanged.connect(lambda *_: self.statistics.render() if hasattr(self,"statistics") and not self.loading else None)
        ll.addWidget(self.files)
        ll.addWidget(self.button("文件信息…","File information…",lambda:self.research.edit_metadata()))
        from .display import CollapsiblePanel
        self.file_panel=CollapsiblePanel(file_content,self.tx("实验模式与文件","Experiment mode and files"),scrollable=True)
        self.left_splitter=WorkspaceSplitter(QtCore.Qt.Vertical)
        self.left_splitter.addWidget(self.file_panel)
        self.file_height=FileHeight(self.file_panel,self.files)
        ll=outer;ll.addWidget(self.left_splitter,1)
        self.side_tabs = W.QTabWidget()
        self.side_tabs.tabBar().setStyleSheet("QTabBar::tab { padding:8px 9px; margin-right:1px; } QTabBar QToolButton { min-width: 24px; } QTabBar::scroller { width: 52px; }")
        self.mapping = W.QWidget()
        mf = W.QFormLayout(self.mapping)
        mf.setRowWrapPolicy(W.QFormLayout.WrapLongRows);mf.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);mf.setFormAlignment(QtCore.Qt.AlignTop)
        self.files_combo=NoWheelComboBox();self.files_combo.currentIndexChanged.connect(self.select_mapping_file)
        mf.addRow(self.label("文件","Files"),self.files_combo)
        mf.addRow(self.button("修改动物 ID／文件信息…","Edit animal ID / file information…",lambda:self.research.edit_metadata()))
        self.time_col = NoWheelComboBox()
        self.event_col = NoWheelComboBox()
        self.unit = NoWheelComboBox()
        self.unit.addItems(["ms","s","min","h"])
        self.unit.setCurrentText("s")
        mf.addRow(self.label("Time 列","Time column"),self.time_col)
        mf.addRow(self.label("Events 列（可选）","Events column (optional)"),self.event_col)
        mf.addRow(self.label("输入时间单位","Input time unit"),self.unit)
        mf.addRow(self.button("应用列与时间单位","Apply columns and time unit",self.apply_mapping))
        mf.addRow(self.label("确认本文件的时间列、事件列及时间单位；保留已有通道的预处理参数。",
                            "Apply this file's time/event columns and input time unit; keep existing channel settings."))
        mf.addRow(self.label("勾选要处理的通道；点击名称编辑其独立参数。脑区可手动修改。",
                            "Check channels to process; select a name to edit its settings. Regions are editable."))
        self.channels = W.QTreeWidget()
        self.channels.setColumnCount(3)
        self.channels.setRootIsDecorated(False)
        self.channels.setMinimumHeight(120)
        self.channels.currentItemChanged.connect(self.select_channel)
        self.channels.itemChanged.connect(self.channel_checked)
        mf.addRow(self.channels)
        mf.addRow(self.button("将设置复制到勾选文件","Copy settings to checked files",self.copy_settings))
        self.channel_form = W.QWidget()
        cf = W.QFormLayout(self.channel_form)
        cf.setRowWrapPolicy(W.QFormLayout.WrapLongRows);cf.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);cf.setFormAlignment(QtCore.Qt.AlignTop)
        cf.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow)
        cf.setSizeConstraint(W.QLayout.SetMinimumSize)
        self.edit_channel=NoWheelComboBox()
        self.edit_channel.setMinimumWidth(0);self.edit_channel.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Fixed)
        self.edit_channel.currentIndexChanged.connect(self.editing_channel_changed)
        cf.addRow(self.label("编辑通道","Editing channel"),self.edit_channel)
        self.channel_title = self.label("先选择通道","Select a channel first")
        self.channel_title.hide()
        self.region = W.QLineEdit()
        cf.addRow(self.label("脑区／采集通道","Brain region / acquisition channel"),self.region)
        self.channel_page=W.QWidget();channel_layout=W.QVBoxLayout(self.channel_page);channel_layout.setContentsMargins(0,0,0,0);channel_layout.setSpacing(3)
        self.channel_tabs=W.QTabBar();self.channel_tabs.setExpanding(False);self.channel_tabs.setUsesScrollButtons(True)
        self.channel_tabs.setStyleSheet(self.side_tabs.tabBar().styleSheet())
        self.channel_stack=W.QStackedWidget();self.channel_scrolls=[]
        for title in ('Offset','Bleaching','Motion'):
            self.channel_tabs.addTab(title)
            page=W.QWidget();form=W.QFormLayout(page)
            form.setRowWrapPolicy(W.QFormLayout.WrapAllRows);form.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);form.setFormAlignment(QtCore.Qt.AlignTop)
            form.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow);form.setSizeConstraint(W.QLayout.SetMinimumSize)
            area=self.scroll(page);area.setFrameShape(W.QFrame.NoFrame)
            self.channel_scrolls.append(area);self.channel_stack.addWidget(area)
        self.channel_tabs.currentChanged.connect(self.channel_stack.setCurrentIndex)
        channel_layout.addWidget(self.channel_tabs);channel_layout.addWidget(self.channel_form);channel_layout.addWidget(self.channel_stack,1)
        self.ctrl_level_target=self.combo([('Offset','Offset','offset'),('Fitting Baseline','Fitting Baseline','baseline')])
        self.channel_scrolls[0].widget().layout().addRow(self.label('Ctrl 拖选目标','Ctrl-drag target'),self.ctrl_level_target)
        self.level_controls = {}
        for key,title in (("offset","Offset"),("baseline","Fitting Baseline")):
            group = W.QGroupBox(title)
            form = W.QFormLayout(group)
            form.setRowWrapPolicy(W.QFormLayout.WrapAllRows);form.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);form.setFormAlignment(QtCore.Qt.AlignTop)
            form.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow)
            form.setSizeConstraint(W.QLayout.SetMinimumSize)
            method = self.combo([("手填","Manual","manual"),("原始信号选区均值","Raw interval mean","mean")])
            value = self.number(cursor_kind="h")
            start,end = self.number(),self.number(30.)
            form.addRow(method)
            form.addRow(self.label("值（原始荧光单位）","Value (raw fluorescence units)"),value)
            limits = W.QHBoxLayout(); limits.addWidget(start);limits.addWidget(end)
            form.addRow(self.label("均值区间 (s)","Mean interval (s)"),limits)
            form.addRow(self.selection_button(key,"在原始图上拖选","Select on raw plot"))
            def level_state(*_,m=method,v=value,a=start,b=end):
                mean=m.currentData()=="mean"
                v.setEnabled(not mean);a.setEnabled(mean);b.setEnabled(mean)
                if mean and not self.loading:
                    self.preview_level_mean(v,a,b)
            start.valueChanged.connect(level_state)
            end.valueChanged.connect(level_state)
            method.currentIndexChanged.connect(level_state);level_state()
            form.addRow(self.interval_actions(key))
            self.level_controls[key]=(method,value,start,end)
            self.channel_scrolls[0].widget().layout().addRow(group)
        cf=self.channel_scrolls[0].widget().layout()
        cf.addRow(self.label("两项均为原始数值。Fitting Baseline 必须大于 Offset；初值为记录末段均值，请核对。",
                            "Both levels use raw units. Fitting Baseline must exceed Offset. Its initial value is the tail mean; verify it."))
        cf=self.channel_scrolls[1].widget().layout()
        self.model = self.combo([("不去漂白","None","none"),("线性","Linear","linear"),
            ("单指数","Single exponential","single"),("双指数","Double exponential","double"),("PLS","PLS","pls")])
        self.form = self.combo([("加法型","Additive","additive"),("乘法型","Multiplicative","multiplicative")])
        self.fixed = self.check("固定常数项 C","Fix constant C")
        self.beta = self.number(8,5,12)
        self.smoothing = self.number(120,.001,1e6)
        cf.addRow(self.label("漂白拟合模型","Bleaching fit model"),self.model)
        from .bleach_parameters import BleachParameters
        self.fit_parameters=BleachParameters(self);cf.addRow(self.fit_parameters)
        cf.addRow(self.label("漂白矫正方式","Bleaching correction"),self.form)
        cf.addRow(self.fixed)
        cf.addRow(self.label("C = Fitting Baseline − Offset","C = Fitting Baseline − Offset"))
        self.beta_label=self.label("PLS beta (5–12)","PLS beta (5–12)");self.fit_parameters.form.addRow(self.beta_label,self.beta)
        self.smoothing_label=self.label("PLS 平滑时间尺度 (s)","PLS smoothing timescale (s)");self.fit_parameters.form.addRow(self.smoothing_label,self.smoothing)
        def model_state(*_):
            pls=self.model.currentData()=="pls"
            for w in (self.beta,self.smoothing,self.beta_label,self.smoothing_label):w.setVisible(pls)
            self.fixed.setEnabled(self.model.currentData() not in ("none","pls"))
            self.fit_parameters.refresh()
        self.model.currentIndexChanged.connect(model_state);model_state()
        self.fixed.toggled.connect(self.fit_parameters.update_constant)
        self.fit_list = W.QListWidget()
        self.fit_list.itemClicked.connect(self.select_fit_interval)
        self.fit_list.setMinimumHeight(70)
        self.fit_list.setMaximumHeight(120)
        cf.addRow(self.label("漂白拟合区间（默认整段）","Bleaching fit intervals (whole trace by default)"),self.fit_list)
        fr = W.QVBoxLayout()
        fr.addWidget(self.selection_button("fit","拖选添加","Drag to add"))
        fr.addWidget(self.button("删除选区","Remove",self.remove_fit_region))
        fr.addWidget(self.button("整段","Whole trace",self.reset_fit_regions))
        cf.addRow(fr)
        cf.addRow(self.interval_actions("fit"))
        self.fit_start,self.fit_end = self.number(),self.number(30.)
        bounds = W.QHBoxLayout();bounds.addWidget(self.fit_start);bounds.addWidget(self.fit_end)
        cf.addRow(self.label("输入待添加的漂白拟合时段 (s)","New bleaching fit interval (s)"),bounds)
        cf.addRow(self.button("添加上述拟合区间","Add fitting interval",self.add_fit_region))
        cf=self.channel_scrolls[2].widget().layout()
        self.motion = self.combo([("关闭","Off","none"),("Ratio","Ratio","ratio"),
                                  ("稳健线性回归","Robust linear regression","robust"),("加权差分","Weighted difference","difference")])
        self.ratio_output=self.combo([("在470通道上处理","Process 470 in place","replace"),("建立独立Ratio通道","Create separate Ratio channel","channel")])
        self.ratio_output.setCurrentIndex(self.ratio_output.findData("channel"))
        self.ratio_name=W.QLineEdit()
        self.ratio_output_label=self.label("Ratio输出方式","Ratio output")
        self.ratio_name_label=self.label("新Ratio通道名称","New Ratio channel name")
        self.motion.currentIndexChanged.connect(self.ratio_controls_changed)
        self.motion.activated.connect(self.motion_mode_changed)
        self.ratio_output.currentIndexChanged.connect(self.ratio_controls_changed)
        self.reference = NoWheelComboBox()
        self.reference.setMinimumWidth(0);self.reference.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Fixed)
        self.weight = W.QLineEdit()
        cf.addRow(self.label("Motion／Ratio","Motion / Ratio"),self.motion)
        cf.addRow(self.ratio_output_label,self.ratio_output)
        cf.addRow(self.ratio_name_label,self.ratio_name)
        self.reference_label=self.label("同脑区参考列","Reference in same region")
        cf.addRow(self.reference_label,self.reference)
        self.weight_label=self.label("差分权重","Difference weight")
        cf.addRow(self.weight_label,self.weight)
        self.weight_hint=self.label("留空时使用稳健估计。","Leave blank to estimate the weight robustly.")
        cf.addRow(self.weight_hint)
        self.ratio_controls_changed()
        cf.addRow(self.label("编辑当前通道的参考与输出设置，点击本页底部按钮执行运动矫正／Ratio。",
                            "Edit the current channel's reference and output settings, then run motion correction / Ratio using the button below."))
        self.batch_settings = W.QWidget()
        bf = W.QFormLayout(self.batch_settings)
        bf.setRowWrapPolicy(W.QFormLayout.WrapLongRows);bf.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);bf.setFormAlignment(QtCore.Qt.AlignTop)
        self.event_table=AutoTable(0,8);self.event_table.setMinimumHeight(150)
        self.event_table.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        self.event_table.horizontalHeader().setSectionResizeMode(W.QHeaderView.Interactive)
        self.event_table.cellChanged.connect(self.event_selection_changed);bf.addRow(self.event_table)
        self.event_table.setSelectionBehavior(W.QAbstractItemView.SelectRows)
        self.event_table.setSelectionMode(W.QAbstractItemView.SingleSelection)
        from .event_editor import add_event,delete_event
        event_actions=W.QWidget();event_actions.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Fixed);event_row=W.QHBoxLayout(event_actions);event_row.setContentsMargins(0,0,0,0)
        self.add_event_button=self.button('新增事件','Add event',lambda:add_event(self))
        self.delete_event_button=self.button('删除事件','Delete event',lambda:delete_event(self));self.delete_event_button.setEnabled(False)
        self.copy_event_button=self.button('复制事件表','Copy event table',self.copy_event_table)
        for button in (self.add_event_button,self.delete_event_button,self.copy_event_button):button.setMinimumWidth(0);button.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Fixed);event_row.addWidget(button,1)
        self.event_table.itemSelectionChanged.connect(lambda:self.delete_event_button.setEnabled(bool(self.event_table.selectionModel().selectedRows()) and not self.busy()))
        bf.addRow(event_actions)
        self.event_selection=W.QLineEdit();self.event_selection.setPlaceholderText('1,2,3 / 1-5 / 1-2,4-5')
        bf.addRow(self.event_selection);bf.addRow(self.button('选择上述事件用于排除','Select events for exclusion',self.select_exclusion_events))
        self.motion_exclude = self.check("Motion 拟合排除事件响应区间","Exclude event windows from motion fit",True)
        self.bleach_exclude = self.check("漂白拟合也排除事件区间","Also exclude event windows from bleaching fit")
        self.pre,self.post = self.number(5,0),self.number(60,0)
        bf.addRow(self.motion_exclude);bf.addRow(self.bleach_exclude)
        bf.addRow(self.label("事件前排除 (s)","Exclude before event (s)"),self.pre)
        bf.addRow(self.label("事件后排除 (s)","Exclude after event (s)"),self.post)
        bf.addRow(self.label("表中勾选的事件用于排除；漂白拟合仍以各通道手选区间为准。Ratio 不拟合系数，排除窗仅影响回归／自动差分权重。",
                            "Checked events define exclusions. Bleaching uses each channel's chosen intervals. Ratio has no fitted coefficients; exclusions affect regression and automatic difference weights."))
        self.normalization=W.QWidget();bf=W.QFormLayout(self.normalization);bf.setRowWrapPolicy(W.QFormLayout.WrapLongRows);bf.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);bf.setFormAlignment(QtCore.Qt.AlignTop)
        self.dff = self.check("计算 ΔF/F0／ΔR/R0（小数）","Calculate ΔF/F0 / ΔR/R0 (fraction)",True)
        self.z = self.check("计算 Z-score","Calculate Z-score")
        self.f0_start,self.f0_end = self.number(),self.number(30.)
        bf.addRow(self.dff);bf.addRow(self.z)
        row = W.QHBoxLayout();row.addWidget(self.f0_start);row.addWidget(self.f0_end)
        bf.addRow(self.label("F0 基线区间 (s)","F0 baseline interval (s)"),row)
        bf.addRow(self.selection_button("f0","拖选 F0 区间","Select F0 on raw plot"))
        bf.addRow(self.label("F0=最终处理信号的选区均值；Z=(ΔF/F0或ΔR/R0)/该基线时段内的样本标准差。",
                            "F0 is the interval mean of the final signal; Z divides ΔF/F0 or ΔR/R0 by its baseline sample SD."))
        self.save = W.QWidget()
        sf = W.QVBoxLayout(self.save)
        self.save_csv = self.check("CSV 数据＋读取说明","CSV data + read-back metadata",True)
        self.save_stages = self.check("CSV 额外包含未加工的中间步骤","Also include unprocessed intermediate stages in CSV",False)
        self.save_images = self.check("结果图片（PNG）","Result figures (PNG)")
        self.save_records = self.check("完整处理参数记录（JSON）","Full processing parameters (JSON)")
        sf.addWidget(self.save_csv);sf.addWidget(self.save_stages);sf.addWidget(self.save_images);sf.addWidget(self.save_records)
        from .export_options import ExportOptions
        self.export_options=ExportOptions(self);sf.addWidget(self.export_options)
        sf.addWidget(self.button('查看／恢复自动恢复点','Browse / restore automatic checkpoints',self.restore_checkpoint))
        self.export_unit = NoWheelComboBox();self.export_unit.addItems(["ms","s","min","h"]);self.export_unit.setCurrentText("s")
        sf.addWidget(self.label("导出时间单位","Export time unit"));sf.addWidget(self.export_unit)
        sf.addWidget(self.label("原文件只读。导出结果可直接用于单文件／多文件分析，已有归一化数据会被识别。导出图片遵循所选的数据类型、通道和顺序。",
                               "Sources are read-only. Exported results can feed trial or multi-file analysis; existing normalization is recognized. Figures follow selected metrics, channels and order."));sf.addStretch()
        for widget in (self.mapping,self.batch_settings,self.channel_form,self.normalization,self.save):
            self.side_tabs.addTab(self.channel_page if widget is self.channel_form else self.scroll(widget),"")
        self.left_splitter.addWidget(self.side_tabs)
        self.left_splitter.setSizes([210,550]);self.left_splitter.setStretchFactor(1,1)
        self.levels_button=self.scope_button("① 确认 Offset／Baseline","1. Confirm Offset / Baseline",self.confirm_levels,stage=True)
        self.run_button = self.scope_button("② 执行漂白矫正","2. Apply bleaching correction",self.run_bleach,stage=True)
        self.motion_button=self.scope_button("③ 执行运动矫正／Ratio","3. Apply motion correction / Ratio",self.run_motion,stage=True)
        self.normalize_button=self.scope_button("④ 计算 ΔF/F0 和 Z-score","4. Calculate ΔF/F0 and Z-score",self.run_normalization,stage=True)

        self.cancel_button = self.button("取消处理","Cancel processing",self.cancel_work)
        self.cancel_button.setEnabled(False)
        self.export_button = self.button("导出预处理结果…","Export pretreated results…",self.export)
        self.offset_levels_button=self.levels_button
        self.cancel_buttons=[self.cancel_button]
        self.skip_buttons=[]
        def action_page(area,action,cancel=None):
            page=W.QWidget();box=W.QVBoxLayout(page);box.setContentsMargins(0,0,0,0);box.setSpacing(4)
            action.setSizePolicy(W.QSizePolicy.Minimum,W.QSizePolicy.Fixed)
            if cancel is not None:cancel.setSizePolicy(W.QSizePolicy.Minimum,W.QSizePolicy.Fixed)
            box.addWidget(area,1);box.addWidget(action)
            if cancel is not None:box.addWidget(cancel)
            area.show()
            return page
        for i,action in enumerate((self.levels_button,self.run_button,self.motion_button)):
            cancel=self.cancel_button if i==0 else self.button('取消处理','Cancel processing',self.cancel_work)
            if cancel is not self.cancel_button:self.cancel_buttons.append(cancel)
            cancel.setEnabled(False)
            area=self.channel_scrolls[i];self.channel_stack.removeWidget(area)
            page=action_page(area,action,cancel)
            skip=self.button('跳过…','Skip…',lambda checked=False,step=i:self.skip_preprocessing(step))
            page.layout().insertWidget(page.layout().count()-1,skip);self.skip_buttons.append(skip)
            self.channel_stack.insertWidget(i,page)
        self.channel_stack.setCurrentIndex(0)
        for i,action in ((3,self.normalize_button),(4,self.export_button)):
            area=self.side_tabs.widget(i);self.side_tabs.removeTab(i)
            cancel=None
            if i==3:
                cancel=self.button('取消处理','Cancel processing',self.cancel_work);cancel.setEnabled(False);self.cancel_buttons.append(cancel)
            self.side_tabs.insertTab(i,action_page(area,action,cancel),'')
        self.splitter.addWidget(left)
        right = W.QWidget();rl=W.QVBoxLayout(right);rl.setContentsMargins(6,0,0,0)
        self.tabs=W.QTabWidget();rl.addWidget(self.tabs)
        self.preview=W.QWidget();pl=W.QVBoxLayout(self.preview);pl.setContentsMargins(3,3,3,3)
        preview_controls=W.QWidget()
        top=W.QHBoxLayout(preview_controls)
        top.setContentsMargins(0,0,0,0)
        top.addWidget(self.label("结果类型","Result type"))
        self.metric=self.combo([("最终信号","Final signal","processed"),("ΔF/F0／ΔR/R0","ΔF/F0 / ΔR/R0","dff"),("Z-score","Z-score","z")])
        # This control must keep its text width instead of yielding all space to the channel selector.
        self.metric.setMinimumContentsLength(16);self.metric.setSizeAdjustPolicy(W.QComboBox.AdjustToContents);self.metric.setSizePolicy(W.QSizePolicy.Minimum,W.QSizePolicy.Fixed)
        top.addWidget(self.metric)
        top.addWidget(self.label("预览通道","Preview channel"))
        self.preview_channel=NoWheelComboBox();top.addWidget(self.preview_channel,1)
        self.preview_buttons=W.QWidget();self.preview_buttons_layout=W.QHBoxLayout(self.preview_buttons)
        self.preview_buttons_layout.setContentsMargins(0,0,0,0);self.preview_checks={}
        top.addWidget(self.preview_buttons,1)
        self.show_offset=self.check("扣Offset曲线","Offset trace")
        top.addWidget(self.show_offset);self.show_offset.toggled.connect(self.schedule_draw)
        self.visibility_button=W.QToolButton();self.visibility_button.setPopupMode(W.QToolButton.InstantPopup)
        self.text_bindings.append((self.visibility_button,'显示与隐藏','Show / hide'))
        visibility_menu=W.QMenu(self.visibility_button);self.visibility_button.setMenu(visibility_menu);top.addWidget(self.visibility_button)
        self.preview_visibility={}
        for key,zh,en in (('baseline','Fitting Baseline','Fitting Baseline'),('offset','Offset','Offset'),('fit','漂白拟合区间','Bleaching fit intervals'),('h','横向 Cursor','Horizontal cursors'),('v','纵向 Cursor','Vertical cursors')):
            action=visibility_menu.addAction('');action.setCheckable(True);action.setChecked(True)
            self.text_bindings.append((action,zh,en));self.preview_visibility[key]=action;action.toggled.connect(self.schedule_draw)
        self.selection_note=self.label("按住 Ctrl 在第一幅原始图上拖选，按当前子页及拖选目标设置区间；也可先点拖选按钮。横轴单位为秒。",
                                       "Ctrl-drag on the first raw plot using the current subtab and drag target, or use a selection button. Time is in seconds.")
        self.preview_strip=HorizontalStrip(preview_controls)
        pl.addWidget(self.preview_strip)
        panel_controls=W.QWidget();panel_row=W.QHBoxLayout(panel_controls);panel_row.setContentsMargins(0,0,0,0)
        self.show_events=self.check('显示事件','Show events',False);self.preview_visibility['events']=self.show_events
        self.show_events.toggled.connect(self.schedule_draw);panel_row.addWidget(self.show_events)
        for key,zh,en in (('raw','原始荧光','Raw Fluo.'),('bleach','漂白矫正','Bleach corrected'),('final','最终信号','Final signal')):
            box=self.check(zh,en,True);self.preview_visibility[key]=box;box.toggled.connect(self.schedule_draw);panel_row.addWidget(box)
        panel_row.addStretch();pl.addWidget(panel_controls);pl.addWidget(self.selection_note)
        self.figure=Figure(figsize=(10,8),facecolor="white")
        self.canvas=FigureCanvasQTAgg(self.figure)
        self.toolbar=NavigationToolbar2QT(self.canvas,self)
        from .plot_navigation import PlotNavigation
        self.navigation=PlotNavigation(self.canvas,self.toolbar)
        from .plot_cursors import CursorManager
        self.canvas.cursors=CursorManager(self.canvas,self.toolbar,lambda:self.host.lang);self.canvas.cursors.add_toolbar_menu()
        self.canvas.cursors.add_event_callback=lambda onset:add_event(self,onset)
        from .time_display import TIME_MODES,TimeAxisControl
        self.preview_unit=NoWheelComboBox();self.preview_unit.addItems(TIME_MODES);self.preview_unit.setCurrentText("s")
        self.preview_unit.currentTextChanged.connect(self.schedule_draw)
        self.toolbar.addWidget(self.preview_unit)
        self.time_axis_control=TimeAxisControl(self.canvas,self.preview_unit.currentText,self.preview_unit.setCurrentText,lambda:self.host.lang)
        from .interval_editor import IntervalEditor
        self.interval_editor=IntervalEditor(self)
        pl.addWidget(self.toolbar)
        from .plot_viewport import PlotViewport
        self.plot_viewport=PlotViewport(self.canvas,lambda:self.host.lang)
        self.preview_plot_scroll=W.QScrollArea();self.preview_plot_scroll.setWidgetResizable(True);self.preview_plot_scroll.setFrameShape(W.QFrame.NoFrame)
        self.preview_plot_scroll.setWidget(self.plot_viewport);pl.addWidget(self.preview_plot_scroll,1)
        self.plot_viewport.dock_horizontal(pl)
        self.table=AutoTable();self.table.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        from .multi_preview import MultiChannelPreview
        self.multi_preview=MultiChannelPreview(self)
        from .statistics_ui import StatisticsPanel
        self.statistics=StatisticsPanel(self)
        from .research_ui import ResearchPanel
        self.research=ResearchPanel(self)
        filters=self.batch_settings.layout()
        filters.addRow(self.label("区间统计的事件筛选（不改变拟合排除勾选）","Event filters for interval statistics (separate from fit exclusions)"))
        filters.addRow(self.label("最短事件时长 (s)","Minimum event duration (s)"),self.statistics.min_duration)
        filters.addRow(self.statistics.reject_overlap)
        self.multi_preview.canvas.cursors.changed.connect(lambda d,n,v:self.statistics.cursor_changed(d,n,v,self.multi_preview.canvas.cursors))
        from .curve_ui import CurvePanel
        self.curves=CurvePanel(self)
        from .activity_log import ActivityLogTabs
        self.log=ActivityLogTabs([('pretreatment','预处理','Pretreatment'),('curves','曲线加工','Curve processing'),('analysis','分析与统计','Analysis / statistics')],lambda:self.host.lang)
        self.tabs.addTab(self.table,"");self.tabs.addTab(self.preview,"");self.tabs.addTab(self.multi_preview,"");self.tabs.addTab(self.curves,"");self.tabs.addTab(self.research,"");self.tabs.addTab(self.log,"")
        self.splitter.addWidget(right);self.splitter.setSizes([350,1050])
        self.splitter.enable_sidebar_toggle(lambda:self.host.lang)
        self.preview_channel.currentIndexChanged.connect(self.preview_channel_changed)
        self.metric.currentIndexChanged.connect(self.schedule_draw)
        self.channel_tabs.currentChanged.connect(self.schedule_draw)
        self.side_tabs.currentChanged.connect(self.schedule_draw)
        self.tabs.currentChanged.connect(self.schedule_draw)
        for widget in (self.motion_exclude,self.bleach_exclude,self.dff,self.z):
            widget.toggled.connect(self.apply_global)
        for widget in (self.pre,self.post,self.f0_start,self.f0_end):
            widget.valueChanged.connect(self.apply_global)
        self.weight.textChanged.connect(self.update_exclusion_controls)
        self.region.editingFinished.connect(self.refresh_references)
        self.draw()

    def translate(self):
        if hasattr(self,'bench'):self.bench.translate()
        self.log.retranslate()
        self.splitter.update_sidebar_toggle()
        self.fit_parameters.refresh()
        for widget,zh,en in self.text_bindings:
            widget.setText(self.tx(zh,en))
        for widget in self.findChildren(NoWheelComboBox):
            options=widget.property("pretreat_options")
            if options:
                for i,(zh,en,_) in enumerate(options):widget.setItemText(i,self.tx(zh,en))
        if self.reference.count():self.reference.setItemText(0,self.tx("无","None"))
        if self.event_col.count():self.event_col.setItemText(0,self.tx("无","None"))
        self.channels.setHeaderLabels([self.tx("处理通道","Process channel"),self.tx("脑区","Region"),"Motion"])
        for i,(zh,en) in enumerate((("数据列","Columns"),("Events","Events"),("通道预处理","Pretreatment"),("计算 ΔF/F0 和 Z-score","Calculate ΔF/F0 and Z-score"),("保存选项","Save options"))):
            self.side_tabs.setTabText(i,self.tx(zh,en))
        for i,(zh,en) in enumerate((('背景扣除','Offset'),('漂白矫正','Bleaching'),('运动矫正','Motion'))):
            self.channel_tabs.setTabText(i,self.tx(zh,en))
        for i,(zh,en) in enumerate((("数据预览","Data preview"),("分通道预处理","Channel pretreatment"),("多通道预览","Multi-channel preview"),("曲线加工","Curve processing"),("分析与统计","Analysis / statistics"),("处理记录","Processing log"))):
            self.tabs.setTabText(i,self.tx(zh,en))
        self.fixed.setToolTip(self.tx("固定线性／指数模型中的常数C为Fitting Baseline−Offset；不勾选时C自由拟合。它不是ΔF/F0的F0基线区间。",
            "Fix the linear / exponential model constant C to Fitting Baseline minus Offset. Otherwise C is fitted freely. This is separate from the F0 interval used for ΔF/F0."))
        if self.channel():self.channel_title.setText(self.channel().name)
        self.research.translate();self.statistics.translate();self.curves.translate();self.multi_preview.translate();self.export_options.translate()
        self.refresh_file_title()
        self.refresh_event_table()
        self.selection_note.setText(self.tx("轴上滚轮缩放，右键拖动平移；拖选使用第一幅原始图。","Wheel over an axis to zoom; right-drag to pan; select intervals on the first raw panel."))
        self.draw()

    def refresh_file_title(self):
        record=self.record()
        self.file_panel.set_title(self.tx("实验与文件 · ","Experiment / files · ")+Path(record["config"].path).name if record else self.tx("实验模式与文件","Experiment mode and files"))

    def refresh_status(self):
        complete=sum(r["result"] is not None for r in self.records)
        self.host.status.setText(self.tx("预处理已完成文件：","Pretreated files: ")+f"{complete}/{len(self.records)}")

    def record(self):
        return self.records[self.current] if 0<=self.current<len(self.records) else None

    def config(self):
        record=self.record()
        return record["config"] if record else None

    def channel(self):
        config=self.config()
        return config.channels[self.channel_index] if config and 0<=self.channel_index<len(config.channels) else None

    def busy(self):
        return (hasattr(self,"research") and self.research.kinetic.worker is not None and self.research.kinetic.worker.isRunning()) or (hasattr(self,"research") and self.research.worker is not None and self.research.worker.isRunning()) or self._pending or (self.worker is not None and self.worker.isRunning()) or (hasattr(self,"statistics") and self.statistics.busy())

    def add_files(self):
        paths,_=W.QFileDialog.getOpenFileNames(self,self.tx("导入原始荧光","Import raw fluorescence"),"","Data (*.csv *.txt *.xlsx)")
        self.import_paths(paths)

    def load_demo(self):
        import sys
        base=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parents[1]))/"demo"/"pretreat"
        if not base.exists():return
        self.loading=True;self.records=[];self.files.clear();self.current=-1;self.channel_index=-1;self.loading=False
        self.import_paths(sorted(base.glob("*.csv")),interactive=False)
        self.run_selected()

    def add_folder(self):
        from .importing import FolderImportDialog
        dialog=FolderImportDialog(self,self.host.lang,"")
        if dialog.exec_()==W.QDialog.Accepted:self.import_paths(dialog.paths)

    def import_paths(self, paths, interactive=True, selections=None):
        if self.busy():return
        errors=[];template=None
        for path in paths:
            from .importing import is_event_sidecar
            if is_event_sidecar(path):continue
            try:
                if any(r["config"].path==str(Path(path).resolve()) for r in self.records):continue
                sheet=None
                if Path(path).suffix.lower()==".xlsx":
                    names=pd.ExcelFile(path,engine="openpyxl").sheet_names
                    sheet=names[0]
                    if len(names)>1:
                        sheet,ok=W.QInputDialog.getItem(self,"Sheet",Path(path).name,names,0,False)
                        if not ok:continue
                selection=(selections or {}).get(str(path))
                if selection:
                    frame=read_table(path,sheet,min_columns=2,options=selection["options"])
                    tc,ec,signals=selection["time"],selection["event"],selection["signals"];unit=selection["unit"]
                elif interactive:
                    from .import_preview import choose_import
                    chosen=choose_import(self,path,sheet,self.host.lang,True,template)
                    if chosen is None:continue
                    frame,selection,template=chosen
                    tc,ec,signals=selection["time"],selection["event"],selection["signals"]
                    unit=selection["unit"]
                else:
                    frame=read_table(path,sheet,min_columns=2)
                    tc,ec,signals=guess_columns(frame)
                    if not any(x in ec.casefold() for x in ("event","marker","ttl","事件","打标")):
                        signals=[c for c in frame if c!=tc and pd.to_numeric(frame[c],errors="coerce").notna().any()];ec=""
                    unit=frame.attrs.get("import_info",{}).get("time_unit","s")
                config=Config(str(Path(path).resolve()),tc,ec,sheet=sheet,unit=unit,import_options=frame.attrs.get("read_options",{}))
                time,_=arrays(frame,config)
                config.f0_window=[float(time[0]),min(float(time[-1]),float(time[0])+30.)]
                config.channels=default_channels(frame,signals,time)
                record=dict(frame=frame,config=config,result=None,details=None,status="")
                identity=frame.attrs.get('file_identity')
                metadata=None
                if identity:
                    name=self.research.file_key(record)
                    metadata=dict(condition='A');metadata.update(identity);metadata['file']=name
                item=W.QListWidgetItem(Path(path).name);item.setToolTip(config.path);item.setCheckState(QtCore.Qt.Checked)
                blocker=QtCore.QSignalBlocker(self.files)
                try:
                    self.files.addItem(item)
                    self.records.append(record)
                    from .trace_tools import qc_snapshot,log_quality
                    log_quality(self.log,config.path,qc_snapshot(frame,config))
                    if metadata is not None:self.research.saved_metadata[name]=metadata
                finally:del blocker
            except Exception as exc:errors.append(f"{Path(path).name}: {exc}")
        if self.records:
            self.files.setCurrentRow(len(self.records)-1);self.file_panel.set_expanded(False)
        if errors:self.host.message("\n".join(errors))

    def select_all_files(self):
        if self.busy():return
        count=self.files.count()
        if not count:return
        state=QtCore.Qt.Unchecked if all((self.files.item(i) is not None and self.files.item(i).checkState()==QtCore.Qt.Checked) for i in range(count)) else QtCore.Qt.Checked
        self.files.blockSignals(True)
        try:
            for index in range(count):self.files.item(index).setCheckState(state)
        finally:self.files.blockSignals(False)
        self.statistics.render();self.research.refresh()

    def remove_file_at(self,index):
        if self.busy():return
        self.files.setCurrentRow(index)
        self.remove_current()

    def remove_current(self):
        if self.busy() or self.current<0:return
        index=self.current
        self.loading=True;self.records.pop(index);self.files.takeItem(index);self.current=-1;self.channel_index=-1;self.loading=False
        self.select_file(min(index,len(self.records)-1))

    def select_mapping_file(self,index):
        if not self.loading and 0<=index<len(self.records):self.files.setCurrentRow(index)

    def refresh_mapping_files(self):
        if hasattr(self,'bench'):self.bench.defer()
        self.files_combo.blockSignals(True);self.files_combo.clear()
        for index,record in enumerate(self.records):
            path=record['config'].path;self.files_combo.addItem(Path(path).name,index);self.files_combo.setItemData(index,path,QtCore.Qt.ToolTipRole)
        self.files_combo.setCurrentIndex(self.current);self.files_combo.blockSignals(False)

    def select_file(self,index):
        if self.loading:return
        if index != self.current and self.channel() and not self.apply_channel():
            self.files.blockSignals(True);self.files.setCurrentRow(self.current);self.files.blockSignals(False)
            self.refresh_mapping_files()
            return
        if index!=self.current and self.config():self.curves.commit_current()
        if index!=self.current:self.selection_target=None
        # Rebuilding the same file after a worker must retain both channel choices.
        editing_name=self.edit_channel.currentText() if index==self.current else ''
        preview_name=self.preview_channel.currentText() if index==self.current else ''
        self.current=index;self.channel_index=-1;record=self.record();self.loading=True
        self.refresh_mapping_files()
        self.channels.clear();self.edit_channel.clear();self.preview_channel.clear();self.time_col.clear();self.event_col.clear()
        while self.preview_buttons_layout.count():
            item=self.preview_buttons_layout.takeAt(0)
            if item.widget():item.widget().hide();item.widget().deleteLater()
        self.preview_checks={}
        if record:
            config=record["config"];columns=list(record["frame"].columns)
            self.time_col.addItems(columns);self.event_col.addItem(self.tx("无","None"),"")
            for name in columns:self.event_col.addItem(name,name)
            self.time_col.setCurrentText(config.time_col);self.event_col.setCurrentIndex(max(0,self.event_col.findData(config.event_col)))
            self.unit.setCurrentText(config.unit)
            self.curves.load(config.curve)
            for c in config.channels:
                item=W.QTreeWidgetItem([c.name,c.region,c.motion]);item.setCheckState(0,QtCore.Qt.Checked if c.enabled else QtCore.Qt.Unchecked)
                self.channels.addTopLevelItem(item);self.edit_channel.addItem(c.name);self.preview_channel.addItem(c.name)
            direct=len(config.channels)<=5
            self.preview_buttons.setVisible(direct);self.preview_channel.setVisible(not direct)
            if direct:
                for c in config.channels:
                    button=W.QRadioButton(c.name,self.preview_buttons)
                    button.clicked.connect(lambda _,n=c.name:self.preview_channel.setCurrentText(n))
                    self.preview_buttons_layout.addWidget(button);self.preview_checks[c.name]=button
                self.preview_buttons_layout.addStretch(1)
            self.motion_exclude.setChecked(config.motion_exclude);self.bleach_exclude.setChecked(config.bleach_exclude)
            self.pre.setValue(config.exclude_before);self.post.setValue(config.exclude_after)
            self.dff.setChecked(config.normalize);self.z.setChecked(config.zscore)
            self.f0_start.setValue(config.f0_window[0]);self.f0_end.setValue(config.f0_window[1])
            frame=record["result"] if record["result"] is not None else record["frame"]
            self.table.setRowCount(min(100,len(frame)));self.table.setColumnCount(len(frame.columns));self.table.setHorizontalHeaderLabels(list(frame.columns))
            for i in range(self.table.rowCount()):
                for j in range(len(frame.columns)):self.table.setItem(i,j,W.QTableWidgetItem(str(frame.iloc[i,j])))
            self.log.setPlainText(json.dumps(record["details"],ensure_ascii=False,indent=2) if record["details"] else record["status"])
        self.loading=False
        self.file_panel.set_title(self.tx("实验与文件 · ","Experiment / files · ")+Path(config.path).name if record else self.tx("实验模式与文件","Experiment mode and files"))
        if record and record["config"].channels:
            editing_index=max(0,self.edit_channel.findText(editing_name))
            item=self.channels.topLevelItem(editing_index)
            self.channels.blockSignals(True);self.channels.setCurrentItem(item);self.channels.blockSignals(False)
            # Qt may already have selected this item while signals were ignored.
            # Always load the new record explicitly, without committing stale fields.
            self.select_channel(item,commit=False)
            if self.preview_channel.findText(preview_name)>=0:self.preview_channel.setCurrentText(preview_name)
        else:self.draw()
        self.statistics.refresh_channels();self.statistics.refresh_events();self.statistics.render()
        self.refresh_event_table();self.export_options.refresh();self.research.refresh()

    def refresh_event_table(self):
        if not hasattr(self,'event_table'):return
        self.event_table.blockSignals(True)
        self.event_table.setHorizontalHeaderLabels([self.tx('排除','Exclude'),self.tx('序号','No.'),self.tx('名称','Name'),self.tx('编码','Code'),self.tx('开始 (s)','Onset (s)'),self.tx('结束 (s)','Offset (s)'),self.tx('持续时间 (s)','Duration (s)'),self.tx('备注','Remark')])
        events=[]
        if self.record():
            try:
                t,e=arrays(self.record()['frame'],self.config());events=detect_events(t,e)
            except Exception:pass
        self.event_table.setRowCount(len(events))
        self.event_table.setFixedHeight(min(300,max(100,(len(events)+1)*max(24,round(self.host.ui_font_size*2.2))+12)))
        for row,event in enumerate(events):
            item=W.QTableWidgetItem();item.setFlags(QtCore.Qt.ItemIsEnabled|QtCore.Qt.ItemIsUserCheckable)
            item.setCheckState(QtCore.Qt.Checked if self.config().excluded_events is None or row+1 in self.config().excluded_events else QtCore.Qt.Unchecked)
            self.event_table.setItem(row,0,item)
            for col,value in enumerate((row+1,event.get('label',''),event['code'],f"{event['time']:.6f}",'' if event.get('end_time') is None else f"{event['end_time']:.6f}",'' if event.get('duration_s') is None else f"{event['duration_s']:.6f}",self.tx('新建事件','New event') if event.get('created') else ''),1):self.event_table.setItem(row,col,W.QTableWidgetItem(str(value)))
        self.event_table.clearSelection();self.delete_event_button.setEnabled(False)
        self.event_table.blockSignals(False)

    def copy_event_table(self):
        lines=['\t'.join(self.event_table.horizontalHeaderItem(c).text() for c in range(self.event_table.columnCount()))]
        for row in range(self.event_table.rowCount()):
            lines.append('\t'.join([str(self.event_table.item(row,0).checkState()==QtCore.Qt.Checked)]+[self.event_table.item(row,c).text() for c in range(1,self.event_table.columnCount())]))
        W.QApplication.clipboard().setText('\n'.join(lines))

    def restore_checkpoint(self):
        if self.busy():return
        try:
            folder=self.host.preference_path.parent/'recovery'
            files=sorted(folder.glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True)
            if not files:raise ValueError(self.tx('尚无自动恢复点','No recovery checkpoints yet'))
            name,ok=W.QInputDialog.getItem(self,self.tx('恢复工作区','Restore workspace'),self.tx('选择恢复点（当前设置也会备份）','Choose a checkpoint (current settings will also be backed up)'),[p.name for p in files],0,False)
            if not ok:return
            current=self.host.session_snapshot()
            (folder/('before-restore-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')).write_text(json.dumps(current,ensure_ascii=False,indent=2),encoding='utf-8')
            from .checkpoint_store import read_project_json
            self.host.restore_project(read_project_json(folder/name))
        except Exception as exc:self.host.message(str(exc))

    def event_selection_changed(self,*_):
        if self.loading or not self.config():return
        self.config().excluded_events=[r+1 for r in range(self.event_table.rowCount()) if self.event_table.item(r,0).checkState()==QtCore.Qt.Checked]
        self.invalidate();self.draw()

    def select_exclusion_events(self):
        try:
            from .core import parse_marker_selection
            indices=parse_marker_selection(self.event_selection.text(),self.event_table.rowCount())
            self.event_table.blockSignals(True)
            for r in range(self.event_table.rowCount()):self.event_table.item(r,0).setCheckState(QtCore.Qt.Checked if r in indices else QtCore.Qt.Unchecked)
            self.event_table.blockSignals(False);self.event_selection_changed()
        except Exception as exc:self.event_table.blockSignals(False);self.host.message(str(exc))

    def editing_channel_changed(self,index):
        if self.loading:return
        item=self.channels.topLevelItem(index)
        if item is not None:self.channels.setCurrentItem(item)
        self.edit_channel.blockSignals(True);self.edit_channel.setCurrentIndex(self.channel_index);self.edit_channel.blockSignals(False)

    def preview_channel_changed(self,*_):
        if self.loading or getattr(self,'_syncing_preview',False):return
        index=self.edit_channel.findText(self.preview_channel.currentText())
        if index>=0 and index!=self.channel_index:
            self._syncing_preview=True
            try:self.channels.setCurrentItem(self.channels.topLevelItem(index))
            finally:self._syncing_preview=False
            # Invalid edits keep both selectors on the original channel.
            if self.channel() and self.preview_channel.currentText()!=self.channel().name:
                self.preview_channel.blockSignals(True);self.preview_channel.setCurrentText(self.channel().name);self.preview_channel.blockSignals(False)
                self.draw()
            return
        self.draw()

    def select_channel(self,item,*_,commit=True):
        if self.loading:return
        index=self.channels.indexOfTopLevelItem(item) if item else -1
        if commit and index != self.channel_index and self.channel() and not self.apply_channel():
            self.channels.blockSignals(True);self.channels.setCurrentItem(self.channels.topLevelItem(self.channel_index));self.channels.blockSignals(False)
            return
        if index!=self.channel_index:self.selection_target=None
        self.channel_index=self.channels.indexOfTopLevelItem(item) if item else -1
        channel=self.channel()
        if not channel:return
        self.loading=True
        self.edit_channel.setCurrentIndex(self.channel_index)
        self.channel_title.setText(channel.name);self.region.setText(channel.region)
        for key,widgets in self.level_controls.items():
            spec=getattr(channel,key);method,value,start,end=widgets
            method.setCurrentIndex(method.findData(spec.method));value.setValue(spec.value)
            start.setValue(spec.window[0]);end.setValue(spec.window[1])
            if spec.method=="mean":self.preview_level_mean(value,start,end)
        self.model.setCurrentIndex(self.model.findData(channel.model));self.form.setCurrentIndex(self.form.findData(channel.form))
        self.fixed.setChecked(channel.fixed_constant);self.beta.setValue(channel.beta);self.smoothing.setValue(channel.smoothing_s)
        self.motion.setCurrentIndex(self.motion.findData(channel.motion))
        self.ratio_output.setCurrentIndex(self.ratio_output.findData(channel.ratio_output));self.ratio_name.setText(channel.ratio_channel_name or ratio_channel_name(channel.name));self.ratio_controls_changed()
        self.weight.setText("" if channel.weight is None else str(channel.weight))
        self.refresh_references();self.reference.setCurrentIndex(max(0,self.reference.findData(channel.reference)))
        self.fill_fit_list();self.preview_channel.setCurrentText(channel.name)
        self.loading=False;self.fit_parameters.refresh();self.draw()

    def ratio_controls_changed(self,*_):
        ratio=self.motion.currentData()=="ratio"
        difference=self.motion.currentData()=="difference"
        for widget in (self.weight_label,self.weight,self.weight_hint):widget.setVisible(difference)
        for widget in (self.ratio_output,self.ratio_output_label):widget.setVisible(ratio)
        if hasattr(self,"motion_exclude"):self.update_exclusion_controls()
        separate=ratio and self.ratio_output.currentData()=="channel"
        for widget in (self.ratio_name,self.ratio_name_label):widget.setVisible(separate)

    def update_exclusion_controls(self,*_):
        if not hasattr(self,"motion_exclude"):return
        mode=self.motion.currentData();fitting=mode=="robust" or (mode=="difference" and not self.weight.text().strip())
        self.motion_exclude.blockSignals(True)
        self.motion_exclude.setEnabled(fitting)
        self.motion_exclude.setChecked(self.config().motion_exclude if fitting and self.config() else False)
        self.motion_exclude.blockSignals(False)
        needed=(fitting and self.motion_exclude.isChecked()) or self.bleach_exclude.isChecked()
        self.pre.setEnabled(needed);self.post.setEnabled(needed)
        self.motion_exclude.setToolTip(self.tx("Ratio不拟合系数；此项仅适用于运动回归或自动差分权重。","Ratio has no fitted coefficients; this option applies only to regression or automatically estimated difference weights."))

    def motion_mode_changed(self,*_):
        self.ratio_controls_changed()
        if self.loading or self.motion.currentData()!="ratio" or not self.channel():return
        answer=W.QMessageBox.question(self,self.tx("Ratio输出方式","Ratio output"),
            self.tx("是否建立独立Ratio通道？是：保留470荧光，并新建CHxx-Ratio；否：在470通道上做Ratio。",
                "Create a separate Ratio channel? Yes keeps the 470 fluorescence and adds CHxx-Ratio. No applies Ratio to 470 in place."),
            W.QMessageBox.Yes|W.QMessageBox.No,W.QMessageBox.Yes)
        self.ratio_output.setCurrentIndex(self.ratio_output.findData("channel" if answer==W.QMessageBox.Yes else "replace"))
        if answer==W.QMessageBox.Yes and not self.ratio_name.text().strip():self.ratio_name.setText(ratio_channel_name(self.channel().name))

    def preview_level_mean(self,value,start,end):
        channel=self.channel()
        if not channel:return
        frame=self.record()['frame']
        try:
            time,_=arrays(frame,self.config())
            raw=pd.to_numeric(frame[channel.name],errors='coerce').to_numpy(float)
            spec=Level('mean',0.,[start.value(),end.value()])
            average,_=level_value(spec,time,raw)
        except (KeyError,ValueError):
            value.clear()
            return
        value.setValue(average)

    def interval_actions(self,key):
        row=W.QVBoxLayout()
        apply=self.scope_button("应用区间到…","Apply intervals to…",lambda scope:self.choose_interval_targets(key,scope));apply.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Preferred);row.addWidget(apply)
        reuse=W.QToolButton();reuse.setPopupMode(W.QToolButton.InstantPopup)
        self.text_bindings.append((reuse,"复用区间…","Reuse intervals…"))
        menu=W.QMenu(reuse);reuse.setMenu(menu)
        menu.aboutToShow.connect(lambda:self.populate_interval_sources(menu,key))
        reuse.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Fixed);row.addWidget(reuse);return row

    def populate_interval_sources(self,menu,key):
        menu.clear()
        if not self.config() or not self.channel():return
        for source in self.config().channels:
            if source.name==self.channel().name:continue
            if key!="fit" and getattr(source,key).method!="mean":continue
            action=menu.addAction(source.name)
            action.triggered.connect(lambda _,name=source.name:self.copy_intervals(key,name,[self.channel().name]))
        if not menu.actions():menu.addAction(self.tx("没有可复用的区间","No saved intervals")).setEnabled(False)

    def scope_button(self,zh,en,callback,*,stage=False):
        options=(
                ('仅当前通道','Current channel only','current_only'),
                ('当前文件所选通道','Selected channels in current file','current_selected'),
                ('当前文件全部通道','All channels in current file','current_all'),
                ('勾选文件所选通道','Selected channels in checked files','checked_selected'),
                ('勾选文件全部通道','All channels in checked files','checked_all'))
        return self.scope_menu_button(zh,en,callback,options if stage else options[1:])

    def scope_menu_button(self,zh,en,callback,options):
        button=WrappingPushButton()
        self.text_bindings.append((button,zh,en))
        menu=W.QMenu(button)
        button.setMenu(menu)
        menu.setStyleSheet('QMenu::item:selected { background-color: #15594D; color: white; }')
        for cn,english,scope in options:
            action=menu.addAction(self.tx(cn,english))
            action.setData(scope)
            menu.aboutToShow.connect(lambda a=action,z=cn,e=english:a.setText(self.tx(z,e)))
            action.triggered.connect(lambda checked=False,value=scope:callback(value))
        return button

    def scope_files(self,scope):
        if self.busy() or not self.record():return []
        if scope in ('current_only','current_selected','current_all'):return [self.current]
        if not self.ensure_processing_file_scope():return []
        return [i for i in range(len(self.records)) if self.files.item(i) is not None
                and self.files.item(i).checkState()==QtCore.Qt.Checked]

    def scope_channels(self,scope,names,interval=False):
        if not names:
            self.host.message(self.tx('没有可用的目标通道。','No eligible target channels.'))
            return []
        if scope in ('current_all','checked_all'):return names
        if scope=='current_only':
            channel=self.channel()
            if channel and channel.name in names:return [channel.name]
            self.host.message(self.tx('当前通道未启用。','The current channel is disabled.'))
            return []
        dialog=W.QDialog(self)
        dialog.setWindowTitle(self.tx('选择目标通道','Select target channels'))
        dialog.resize(380,340)
        layout=W.QVBoxLayout(dialog)
        note=self.tx('仅复制时间区间，各文件和通道独立计算。','Copy time intervals only. Each file and channel is calculated independently.') if interval else self.tx('使用各文件中所选通道自己的参数。','Use each selected channel’s own settings in each file.')
        label=W.QLabel(note);label.setWordWrap(True);layout.addWidget(label)
        all_channels=W.QCheckBox(self.tx("全部通道","All channels"));layout.addWidget(all_channels)
        choices=W.QListWidget();layout.addWidget(choices)
        for name in names:
            item=W.QListWidgetItem(name)
            item.setCheckState(QtCore.Qt.Checked if name==self.channel().name else QtCore.Qt.Unchecked)
            choices.addItem(item)
        all_channels.toggled.connect(lambda checked:[choices.item(i).setCheckState(QtCore.Qt.Checked if checked else QtCore.Qt.Unchecked) for i in range(choices.count())])
        buttons=W.QDialogButtonBox(W.QDialogButtonBox.Ok|W.QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
        if dialog.exec_()!=W.QDialog.Accepted:return []
        return [choices.item(i).text() for i in range(choices.count()) if choices.item(i).checkState()==QtCore.Qt.Checked]

    def choose_interval_targets(self,key,scope='current_selected'):
        indices=self.scope_files(scope)
        if not indices or not self.channel() or not self.apply_channel():return
        source=self.channel()
        targets={i:[c.name for c in self.records[i]['config'].channels
                    if (i!=self.current or c.name!=source.name)
                    and (key=='fit' or c.name in self.records[i]['frame'])] for i in indices}
        names=list(dict.fromkeys(name for group in targets.values() for name in group))
        selected=self.scope_channels(scope,names,interval=True)
        if not selected:return
        updates={}
        try:
            for i in indices:
                record=self.records[i]
                chosen=[name for name in targets[i] if name in selected]
                if not chosen:continue
                candidate=copy.copy(record['config'])
                apply_channel_intervals(record['frame'],candidate,key,source.name,chosen,external=source)
                if candidate.channels!=record['config'].channels:updates[i]=candidate.channels
        except Exception as exc:
            self.host.message(f"{record['config'].path}: {exc}")
            return
        for i,channels in updates.items():
            record=self.records[i]
            record['config'].channels=channels
            self.invalidate_record(record)
        self.selection_target=None
        self.statistics.render()
        self.select_channel(self.channels.topLevelItem(self.channel_index),commit=False)
        self.host.status.setText(self.tx("区间已更新，请重新执行对应步骤。更改文件数 ","Intervals updated. Rerun the relevant step. Files changed ")+str(len(updates)))

    def copy_intervals(self,key,source_name,target_names):
        if self.busy() or not self.apply_channel():return False
        try:
            targets=apply_channel_intervals(self.record()["frame"],self.config(),key,source_name,target_names)
            self.selection_target=None;self.invalidate()
            self.select_channel(self.channels.topLevelItem(self.channel_index),commit=False)
            self.host.status.setText(self.tx("已共享区间；请重新确认并执行相应步骤：","Intervals shared; confirm and execute the relevant step again: ")+", ".join(targets))
            return True
        except Exception as exc:self.host.message(str(exc));return False

    def refresh_references(self):
        channel=self.channel();config=self.config()
        previous=self.reference.currentData()
        self.reference.clear();self.reference.addItem(self.tx("无","None"),"")
        if channel and config:
            for c in config.channels:
                if c.name!=channel.name and c.region.strip().casefold()==self.region.text().strip().casefold():self.reference.addItem(c.name,c.name)
        self.reference.setCurrentIndex(max(0,self.reference.findData(previous)))

    def invalidate(self):
        if self.loading:return
        self.invalidate_record(self.record())
        self.statistics.render()

    def invalidate_record(self,record):
        if record:
            cached=record.get("bleach_details")
            if cached and bleach_signature(record["config"])!=bleach_signature(config_from_dict(cached["config"])):
                before=bleach_signature(config_from_dict(cached['config']));after=bleach_signature(record['config'])
                old_channels={c['name']:c for c in before.pop('channels')};new_channels={c['name']:c for c in after.pop('channels')}
                changed=set(old_channels)|set(new_channels) if before!=after else {name for name in set(old_channels)|set(new_channels) if old_channels.get(name)!=new_channels.get(name)}
                for c in processing_channels(record['config']):
                    if c.derived_from in changed or c.derived_reference in changed:changed.add(c.name)
                table=record['bleach_result']
                record['bleach_result']=table.drop(columns=[col for col in table if any(col.startswith(name+' | ') for name in changed)])
                record['bleach_details']=copy.deepcopy(cached)
                for name in changed:record['bleach_details']['channels'].pop(name,None)
                record['bleach_details']['config']=asdict(record['config'])
                derived_columns=[c.name for c in record["config"].channels if c.derived_from and c.name in changed and c.name in record["frame"]]
                if derived_columns:record["frame"]=record["frame"].drop(columns=derived_columns)
            record['motion_result']=None;record['motion_details']=None
            record["result"]=None;record["base_result"]=None;record["details"]=None;record["statistics"]=None;record["status"]=self.tx("设置已更改，请重新运行预处理。","Settings changed; run pretreatment again.")
            if record is self.record():self.log.setPlainText(record["status"])

    def channel_checked(self,item,column):
        if self.loading:return
        config=self.config();i=self.channels.indexOfTopLevelItem(item)
        if config and i>=0:config.channels[i].enabled=item.checkState(0)==QtCore.Qt.Checked;self.invalidate();self.draw()

    def apply_mapping(self):
        record=self.record()
        if not record:return
        requested=(self.time_col.currentText(),self.event_col.currentData(),self.unit.currentText())
        current=(record['config'].time_col,record['config'].event_col,record['config'].unit)
        if requested==current:
            self.host.status.setText(self.tx('列与单位未变化，已保留现有设置和结果。','Columns and unit unchanged; existing settings and results kept.'))
            return
        try:
            # Validate the new roles before committing any pending channel edit.
            remap_columns(record['frame'],record['config'],*requested)
            if self.channel() and not self.apply_channel():return
            record['config']=remap_columns(record['frame'],record['config'],*requested)
            self.invalidate();self.select_file(self.current)
            self.host.status.setText(self.tx('已更新列与时间单位；通道参数已保留，请重新执行处理。','Columns and time unit updated; channel settings kept. Rerun processing.'))
        except Exception as exc:self.host.message(str(exc))

    def apply_channel(self):
        channel=self.channel()
        if not channel:return True
        try:
            new=copy.deepcopy(channel);new.region=self.region.text().strip()
            if not new.region:raise ValueError(self.tx("请填写脑区／采集通道分组。","Enter a brain region / acquisition channel group."))
            for key,widgets in self.level_controls.items():
                method,value,start,end=widgets
                previous=getattr(channel,key)
                def entered(widget,stored):
                    # Retain full precision when a displayed, rounded field was not edited.
                    return stored if widget.value()==round(stored,widget.decimals()) else widget.value()
                spec=Level(method.currentData(),entered(value,previous.value),[entered(start,previous.window[0]),entered(end,previous.window[1])])
                time,_=arrays(self.record()["frame"],self.config())
                if channel.name in self.record()["frame"]:
                    raw=pd.to_numeric(self.record()["frame"][channel.name],errors="coerce").to_numpy(float)
                    computed,_=level_value(spec,time,raw);spec.value=computed
                elif not channel.derived_from:raise ValueError("Missing raw channel / 缺少原始通道")
                setattr(new,key,spec)
            if new.baseline.value<=new.offset.value:raise ValueError("Fitting Baseline must exceed Offset / Fitting Baseline须大于Offset")
            new.model=self.model.currentData();new.form=self.form.currentData();new.fixed_constant=self.fixed.isChecked()
            new.fixed_parameters=self.fit_parameters.options()
            new.beta=self.beta.value();new.smoothing_s=self.smoothing.value()
            new.motion=self.motion.currentData();new.reference=self.reference.currentData() or ""
            new.ratio_output=self.ratio_output.currentData();new.ratio_channel_name=self.ratio_name.text().strip() if new.motion=="ratio" and new.ratio_output=="channel" else channel.ratio_channel_name
            if new.motion=="ratio" and new.ratio_output=="channel" and not new.ratio_channel_name:
                new.ratio_channel_name=ratio_channel_name(new.name)
            if new.reference!=channel.reference:
                for dependent in self.config().channels:
                    if dependent.derived_from==new.name:dependent.derived_reference=new.reference
            if new.motion=="difference":
                new.weight=float(self.weight.text()) if self.weight.text().strip() else None
                if new.weight is not None and not np.isfinite(new.weight):raise ValueError("Invalid weight / 无效权重")
            changed=asdict(new)!=asdict(channel)
            self.config().channels[self.channel_index]=new
            if new.offset!=channel.offset or new.baseline!=channel.baseline:new.levels_confirmed=False
            if changed:self.invalidate()
            item=self.channels.topLevelItem(self.channel_index)
            self.loading=True;item.setText(1,new.region);item.setText(2,new.motion);self.loading=False
            preview_name=self.preview_channel.currentText()
            self.select_channel(item,commit=False)
            if self.preview_channel.findText(preview_name)>=0:self.preview_channel.setCurrentText(preview_name)
            self.draw()
            return True
        except Exception as exc:
            self.host.message(str(exc));return False

    def apply_global(self,*_):
        if self.loading or not self.config():return
        config=self.config();before=asdict(config)
        if self.motion_exclude.isEnabled():config.motion_exclude=self.motion_exclude.isChecked()
        config.bleach_exclude=self.bleach_exclude.isChecked()
        config.exclude_before=self.pre.value();config.exclude_after=self.post.value();config.normalize=self.dff.isChecked();config.zscore=self.z.isChecked()
        config.f0_window=[self.f0_start.value(),self.f0_end.value()];self.update_exclusion_controls()
        after=asdict(config)
        for key in ('normalize','zscore','f0_window'):before.pop(key,None);after.pop(key,None)
        record=self.record()
        if before==after and record.get('motion_result') is not None:
            record.update(result=None,base_result=None,details=None,statistics=None)
        else:self.invalidate()
        self.draw()

    def fill_fit_list(self):
        self.fit_list.clear();channel=self.channel()
        if channel:
            for index,(a,b) in enumerate(channel.fit_regions,1):self.fit_list.addItem(f"{index}.  {a:.4f} – {b:.4f} s")
            active=getattr(self.interval_editor,'active',None)
            if self.interval_editor.scope==(self.config().path,channel.name) and active and active[0]=='fit' and active[1]<self.fit_list.count():self.fit_list.setCurrentRow(active[1])

    def select_fit_interval(self,item):
        if self.loading or self.busy() or not self.channel():return
        index=self.fit_list.row(item)
        if not 0<=index<len(self.channel().fit_regions):return
        self.selection_target=None
        if self.toolbar.mode:
            if 'zoom' in str(self.toolbar.mode).lower():self.toolbar.zoom()
            else:self.toolbar.pan()
        self.tabs.setCurrentWidget(self.preview)
        self.preview_channel.setCurrentText(self.channel().name)
        self.draw()
        self.interval_editor.select('fit',index)

    def add_fit_region(self):
        channel=self.channel()
        if channel and self.fit_end.value()>self.fit_start.value():
            if self.add_fit_interval(self.fit_start.value(),self.fit_end.value()):self.draw()

    def choose_interval_overlap(self):
        dialog=W.QDialog(self);dialog.setWindowTitle(self.tx('区间重叠','Overlapping intervals'));dialog.resize(480,220)
        layout=W.QVBoxLayout(dialog)
        layout.addWidget(WrappingLabel(self.tx('新选区与已有区间重叠。请选择处理方式。','The new interval overlaps existing intervals. Choose how to proceed.')))
        layout.addWidget(WrappingLabel(self.tx('覆盖：以新范围替换重叠区间。\n合并：保留新旧区间的联合范围。\n取消：不修改区间。',
                                              'Replace: use the new range instead of overlapping intervals.\nMerge: keep the combined range.\nCancel: keep all intervals unchanged.')))
        for label in dialog.findChildren(WrappingLabel):label.setWordWrap(True)
        buttons=W.QDialogButtonBox();layout.addWidget(buttons)
        replace=buttons.addButton(self.tx('覆盖','Replace'),W.QDialogButtonBox.ActionRole)
        merge=buttons.addButton(self.tx('合并','Merge'),W.QDialogButtonBox.ActionRole)
        cancel=buttons.addButton(self.tx('取消','Cancel'),W.QDialogButtonBox.RejectRole);cancel.setDefault(True)
        replace.clicked.connect(lambda:dialog.done(1));merge.clicked.connect(lambda:dialog.done(2));cancel.clicked.connect(dialog.reject)
        result=dialog.exec_()
        return {1:'replace',2:'merge'}.get(result)

    def resolve_interval_overlap(self,start,end,regions):
        overlap=[i for i,(a,b) in enumerate(regions) if start<b and end>a]
        if not overlap:return start,end,[]
        choice=self.choose_interval_overlap()
        if choice is None:return None
        if choice=='merge':
            while True:
                start=min([start]+[regions[i][0] for i in overlap]);end=max([end]+[regions[i][1] for i in overlap])
                expanded=[i for i,(a,b) in enumerate(regions) if start<b and end>a]
                if expanded==overlap:break
                overlap=expanded
        return start,end,overlap

    def add_fit_interval(self,start,end):
        channel=self.channel()
        if not channel or self.busy():return False
        regions=[list(v) for v in channel.fit_regions]
        time,_=arrays(self.record()['frame'],self.config())
        # The initial whole-trace placeholder is replaced by the first explicit interval.
        if len(regions)==1 and regions[0][0]<=time[0] and regions[0][1]>=time[-1]:regions=[]
        resolved=self.resolve_interval_overlap(float(start),float(end),regions)
        if resolved is None:return False
        start,end,overlap=resolved;position=overlap[0] if overlap else len(regions)
        remaining=[v for i,v in enumerate(regions) if i not in overlap]
        remaining.insert(position,[start,end]);channel.fit_regions=remaining
        self.interval_editor.active=('fit',position);self.invalidate();self.fill_fit_list()
        return True

    def clear_default_fit_region(self,channel):
        time,_=arrays(self.record()["frame"],self.config())
        if len(channel.fit_regions)==1 and channel.fit_regions[0][0]<=time[0] and channel.fit_regions[0][1]>=time[-1]:
            channel.fit_regions=[]

    def remove_fit_region(self):
        channel=self.channel();index=self.fit_list.currentRow()
        if self.busy():return
        if channel and 0<=index<len(channel.fit_regions):
            self.interval_editor.deselect()
            channel.fit_regions.pop(index);self.invalidate();self.fill_fit_list();self.draw()

    def reset_fit_regions(self):
        channel=self.channel()
        if channel:
            time,_=arrays(self.record()["frame"],self.config());channel.fit_regions=[[float(time[0]),float(time[-1])+np.median(np.diff(time))*.5]]
            self.invalidate();self.fill_fit_list();self.draw()

    def register_selection_button(self,target,button):
        button.setCheckable(True);self.selection_buttons.setdefault(target,[]).append(button)
        button.setChecked(self.selection_target==target)
        return button

    def selection_button(self,target,zh,en):
        return self.register_selection_button(target,self.button(zh,en,lambda:self.arm_selection(target)))

    def sync_selection_buttons(self):
        for target,buttons in self.selection_buttons.items():
            for button in buttons:
                button.blockSignals(True);button.setChecked(self.selection_target==target);button.blockSignals(False)

    def arm_selection(self,target):
        if target in ('offset','baseline'):self.ctrl_level_target.setCurrentIndex(self.ctrl_level_target.findData(target))
        if not self.channel():self.sync_selection_buttons();return
        if self.selection_target==target:
            self.selection_target=None;self.sync_selection_buttons();self.draw()
            self.selection_note.setText(self.tx("拖选已取消。","Interval selection cancelled."));return
        if self.channel().name not in self.record()["frame"]:
            self.sync_selection_buttons()
            self.host.message(self.tx("该Ratio的来源已变化，请先重新执行来源的漂白矫正。","Ratio sources changed; rerun source bleaching before selecting its raw interval."));return
        self.tabs.setCurrentWidget(self.preview)
        self.preview_channel.setCurrentText(self.channel().name)
        self.selection_target=target
        for key in ('raw',target):
            if key in self.preview_visibility:self.preview_visibility[key].setChecked(True)
        # Start a new selection without the toolbar's zoom/pan handlers competing for the drag.
        if self.toolbar.mode:
            if "zoom" in str(self.toolbar.mode).lower():self.toolbar.zoom()
            else:self.toolbar.pan()
        self.draw()
        self.selection_note.setText(self.tx("轴上滚轮缩放，右键拖动平移；在第一幅图左键拖选：","Wheel over an axis to zoom; right-drag to pan; left-drag on the first panel: ")+{"offset":"Offset","baseline":"Fitting Baseline","fit":self.tx("拟合区间","Fitting interval"),"f0":self.tx("F0基线区间","F0 baseline interval"),"statistics":self.tx("统计区间","Statistics interval")}[target])

    def selected_span(self,start,end,target=None):
        if not self.channel() or end<=start:return
        if self.preview_channel.currentText()!=self.channel().name:
            self.selection_target=None
            self.host.message(self.tx("编辑与预览通道不一致，请重新选择区间。","Editing and preview channels differ; select the interval again."));return
        target=target or self.selection_target;self.selection_target=None
        if target in self.level_controls:
            previous=getattr(self.channel(),target)
            if previous.method=='mean':
                resolved=self.resolve_interval_overlap(start,end,[previous.window])
                if resolved is None:self.sync_selection_buttons();return
                start,end,_=resolved
            method,value,a,b=self.level_controls[target]
            method.setCurrentIndex(method.findData("mean"));a.setValue(start);b.setValue(end)
            time,_=arrays(self.record()["frame"],self.config())
            raw=pd.to_numeric(self.record()["frame"][self.channel().name],errors="coerce").to_numpy(float)
            try:
                average,count=level_value(Level("mean",0.,[start,end]),time,raw)
                value.setValue(average)
                channel=self.channel()
                setattr(channel,target,Level("mean",average,[float(start),float(end)]))
                channel.levels_confirmed=False
                self.invalidate()
                self.selection_note.setText(self.tx("原始选区均值","Raw interval mean")+f": {average:.6g}; n={count}.")
            except Exception as exc:self.host.message(str(exc))
        elif target=="fit":
            if not self.add_fit_interval(start,end):self.sync_selection_buttons();return
        elif target=="statistics":
            self.statistics.accept_span(start,end);self.tabs.setCurrentWidget(self.research);self.research.tabs.setCurrentIndex(0)
        elif target=="f0":
            self.loading=True;self.f0_start.setValue(start);self.f0_end.setValue(end);self.loading=False;self.apply_global()
        self.draw()

    def edit_plot_interval(self,key,index,start,end):
        channel=self.channel()
        if not channel or self.preview_channel.currentText()!=channel.name:return
        try:
            if key=="fit":channel.fit_regions[index]=[float(start),float(end)]
            else:
                t,_=arrays(self.record()["frame"],self.config())
                raw=pd.to_numeric(self.record()["frame"][channel.name],errors="coerce").to_numpy(float)
                spec=Level("mean",0,[float(start),float(end)]);spec.value,_=level_value(spec,t,raw)
                offset=spec.value if key=="offset" else channel.offset.value
                baseline=spec.value if key=="baseline" else channel.baseline.value
                if baseline<=offset:raise ValueError("Baseline must exceed Offset / Baseline须大于Offset")
                setattr(channel,key,spec);channel.levels_confirmed=False
            self.invalidate();self.select_channel(self.channels.topLevelItem(self.channel_index),commit=False)
        except Exception as exc:self.host.message(str(exc));self.draw()

    def copy_settings(self):
        config=self.config()
        if not config or not self.apply_channel():return
        self.curves.commit_current()
        config=self.config()
        for i,record in enumerate(self.records):
            if i==self.current or not (self.files.item(i) is not None and self.files.item(i).checkState()==QtCore.Qt.Checked):continue
            old=record["config"];new=copy.deepcopy(config);new.path=old.path;new.sheet=old.sheet;new.import_options=copy.deepcopy(old.import_options)
            if new.time_col not in record["frame"] or (new.event_col and new.event_col not in record["frame"]):
                self.host.message(Path(old.path).name+": "+self.tx("缺少同名Time／Events列，未复制。","Matching Time / Events columns missing; not copied."));continue
            new.channels=[c for c in new.channels if c.name in record["frame"] or c.derived_from]
            record.update(config=new,result=None,base_result=None,details=None,bleach_result=None,bleach_details=None,statistics=None,status=self.tx("已复制设置，请运行。","Settings copied; run pretreatment."))
        self.host.status.setText(self.tx("已复制到勾选文件；均值和拟合将按各文件重新计算。","Copied to checked files; means and fits will be recomputed per file."))

    def choose_stage_channels(self):
        if not self.channel():return None
        dialog=W.QDialog(self);dialog.setWindowTitle(self.tx('执行通道范围','Channels to process'))
        layout=W.QVBoxLayout(dialog)
        layout.addWidget(W.QLabel(self.tx('使用各通道自己的参数，作用于勾选文件中的同名通道。','Use each channel’s own settings in checked files.')))
        scope=NoWheelComboBox();scope.addItems([self.tx('仅当前通道','Current channel only'),self.tx('指定通道','Selected channels'),self.tx('全部通道','All channels')]);layout.addWidget(scope)
        choices=W.QListWidget();layout.addWidget(choices)
        names=list(dict.fromkeys(c.name for i,r in enumerate(self.records) if (self.files.item(i) is not None and self.files.item(i).checkState()==QtCore.Qt.Checked) for c in r['config'].channels if c.enabled))
        for name in names:
            item=W.QListWidgetItem(name);item.setCheckState(QtCore.Qt.Checked if name==self.channel().name else QtCore.Qt.Unchecked);choices.addItem(item)
        choices.setVisible(False);scope.currentIndexChanged.connect(lambda index:choices.setVisible(index==1))
        buttons=W.QDialogButtonBox(W.QDialogButtonBox.Ok|W.QDialogButtonBox.Cancel);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
        if dialog.exec_()!=W.QDialog.Accepted:return None
        selected=([self.channel().name] if scope.currentIndex()==0 else names if scope.currentIndex()==2 else [choices.item(i).text() for i in range(choices.count()) if choices.item(i).checkState()==QtCore.Qt.Checked])
        if not selected:self.host.message(self.tx('请至少选择一个通道。','Select at least one channel.'))
        return selected or None

    def ask_unchecked_processing_file(self):
        dialog=W.QDialog(self);dialog.setWindowTitle(self.tx('当前文件未勾选','Current file is not checked'));dialog.resize(620,240)
        layout=W.QVBoxLayout(dialog)
        layout.addWidget(WrappingLabel(self.tx('当前查看的文件没有勾选。请选择本次处理范围。','The file being viewed is not checked. Choose the processing scope.')))
        layout.addWidget(WrappingLabel(self.config().path))
        for label in dialog.findChildren(WrappingLabel):label.setWordWrap(True)
        buttons=W.QDialogButtonBox();layout.addWidget(buttons)
        select=buttons.addButton(self.tx('勾选并处理','Select and process'),W.QDialogButtonBox.ActionRole)
        checked=buttons.addButton(self.tx('仅处理其他已勾选文件','Process other checked files only'),W.QDialogButtonBox.ActionRole)
        checked.setEnabled(any((self.files.item(i) is not None and self.files.item(i).checkState()==QtCore.Qt.Checked) for i in range(self.files.count())))
        cancel=buttons.addButton(self.tx('取消','Cancel'),W.QDialogButtonBox.RejectRole);cancel.setDefault(True)
        select.clicked.connect(lambda:dialog.done(1));checked.clicked.connect(lambda:dialog.done(2));cancel.clicked.connect(dialog.reject)
        return {1:'select',2:'checked'}.get(dialog.exec_())

    def ensure_processing_file_scope(self):
        if self.busy() or not self.record():return False
        if (self.files.item(self.current) is not None and self.files.item(self.current).checkState()==QtCore.Qt.Checked):return True
        choice=self.ask_unchecked_processing_file()
        if choice=='select':self.files.item(self.current).setCheckState(QtCore.Qt.Checked);return True
        return choice=='checked' and any((self.files.item(i) is not None and self.files.item(i).checkState()==QtCore.Qt.Checked) for i in range(self.files.count()))

    def stage_targets(self,scope):
        indices=self.scope_files(scope)
        if not indices or not self.channel():return [],[]
        if self.current in indices and not self.apply_channel():return [],[]
        names=list(dict.fromkeys(c.name for i in indices for c in self.records[i]['config'].channels if c.enabled))
        selected=self.choose_stage_channels() if scope is None else self.scope_channels(scope,names)
        return indices,selected

    def confirm_levels(self,scope=None):
        indices,selected=self.stage_targets(scope)
        if not selected:return
        confirmed=[]
        try:
            for i,r in enumerate(self.records):
                if not (i in indices):continue
                t,_=arrays(r["frame"],r["config"])
                for c in processing_channels(r["config"]):
                    if c.name not in selected:continue
                    if c.derived_from and c.name not in r["frame"]:continue
                    raw=pd.to_numeric(r["frame"][c.name],errors="coerce").to_numpy(float)
                    off,_=level_value(c.offset,t,raw);base,_=level_value(c.baseline,t,raw)
                    confirmed.append(dict(file=r['config'].path,channel=c.name,offset=off,fitting_baseline=base,offset_window=c.offset.window if c.offset.method=='mean' else None,baseline_window=c.baseline.window if c.baseline.method=='mean' else None))
                    if base<=off:raise ValueError(c.name+": Baseline must exceed Offset / Baseline须大于Offset")
            for i,r in enumerate(self.records):
                if (i in indices):
                    for c in processing_channels(r["config"]):
                        if c.name in selected:c.levels_confirmed=True
            self.log.add('pretreatment','levels',dict(files=[r['config'].path for i,r in enumerate(self.records) if (i in indices)],channels=selected,parameters=confirmed))
            self.draw();self.host.status.setText(self.tx("基线已确认，可执行漂白矫正。","Levels confirmed; bleaching correction is ready."))
        except Exception as exc:self.host.message(str(exc))

    def ask_skip_mode(self):
        box=W.QMessageBox(self);box.setWindowTitle(self.tx('跳过预处理','Skip preprocessing'))
        box.setText(self.tx('选择跳过范围。操作仅应用于勾选文件。','Choose what to skip. Only checked files are affected.'))
        current=box.addButton(self.tx('跳过当前步骤','Skip current step'),W.QMessageBox.ActionRole)
        all_steps=box.addButton(self.tx('跳过全部预处理','Skip all preprocessing'),W.QMessageBox.ActionRole)
        cancel=box.addButton(self.tx('取消','Cancel'),W.QMessageBox.RejectRole);box.setDefaultButton(cancel);box.exec_()
        return 'all' if box.clickedButton() is all_steps else 'current' if box.clickedButton() is current else None

    def ask_bypass_kind(self,records):
        from .pretreat_skip import recognized_input
        if all(recognized_input(r['frame'],r['config']) for r in records):return 'auto'
        dialog=W.QDialog(self);dialog.setWindowTitle(self.tx('输入信号类型','Input signal type'));layout=W.QVBoxLayout(dialog)
        label=WrappingLabel(self.tx('选择文件中现有信号的类型，保留数值，不再计算归一化。','Choose the existing signal type. Values are preserved without normalization.'));label.setWordWrap(True);layout.addWidget(label)
        kind=self.combo([('已处理荧光值','Processed fluorescence','processed'),('ΔF/F0','ΔF/F0','dff'),('ΔR/R0','ΔR/R0','ratio'),('Z-score','Z-score','z')]);layout.addWidget(kind)
        buttons=W.QDialogButtonBox(W.QDialogButtonBox.Ok|W.QDialogButtonBox.Cancel);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
        return kind.currentData() if dialog.exec_()==W.QDialog.Accepted else None

    def skip_preprocessing(self,step):
        if not self.ensure_processing_file_scope():return
        mode=self.ask_skip_mode()
        if mode is None:return
        records=[(i,r) for i,r in enumerate(self.records) if self.files.item(i) is not None and self.files.item(i).checkState()==QtCore.Qt.Checked]
        if mode=='all':
            kind=self.ask_bypass_kind([r for _,r in records])
            if kind is None:return
            self.start_worker([(i,r['frame'],copy.deepcopy(r['config']),kind,'bypass') for i,r in records]);return
        selected=self.choose_stage_channels()
        if not selected:return
        jobs=[]
        for i,r in records:
            config=copy.deepcopy(r['config']);names=[c.name for c in processing_channels(config) if c.name in selected]
            if not names:continue
            if step==1 and not all(c.levels_confirmed for c in processing_channels(config) if c.name in names):self.host.message(self.tx('请先确认或跳过背景扣除。','Confirm or skip background subtraction first.'));return
            if step==2 and r.get('bleach_result') is None:self.host.message(self.tx('请先执行或跳过漂白矫正。','Apply or skip bleaching correction first.'));return
            for channel in processing_channels(config):
                if channel.name not in names:continue
                if step==0:
                    channel.offset=Level(value=0.);channel.levels_confirmed=True
                    raw=pd.to_numeric(r['frame'][channel.name],errors='coerce').to_numpy(float) if channel.name in r['frame'] else np.array([]);finite=raw[np.isfinite(raw)]
                    baseline=float(np.median(finite)) if len(finite) else 1.
                    channel.baseline=Level(value=baseline if baseline>0 else 1.)
                elif step==1:channel.model='none';channel.fixed_parameters={}
                else:channel.motion='none'
            if step==0:
                r.update(config=config,result=None,base_result=None,details=None,bleach_result=None,bleach_details=None,motion_result=None,motion_details=None,statistics=None)
            else:
                previous=(r['motion_result'],r['motion_details']) if step==2 and r.get('motion_result') is not None else (r['bleach_result'],r['bleach_details']) if r.get('bleach_result') is not None else None
                jobs.append((i,r['frame'],config,previous,'motion_only' if step==2 else 'bleach',names))
        self.log.add('pretreatment','skip',dict(step=['levels','bleach','motion'][step],files=[r['config'].path for _,r in records],channels=selected))
        if jobs:self.start_worker(jobs)
        else:self.select_file(self.current);self.statistics.render();self.channel_tabs.setCurrentIndex(1)

    def run_bleach(self,scope=None):
        indices,selected=self.stage_targets(scope)
        if not selected:return
        jobs=[]
        for i,r in enumerate(self.records):
            if not (i in indices):continue
            names=[c.name for c in processing_channels(r['config']) if c.name in selected]
            if not names:continue
            if not all(c.levels_confirmed for c in processing_channels(r["config"]) if c.name in names):
                self.host.message(self.tx("请先确认所选通道的 Offset 和 Fitting Baseline。","Confirm Offset and Fitting Baseline for selected channels first."));return
            previous=(r['bleach_result'],r['bleach_details']) if r.get('bleach_result') is not None else None
            jobs.append((i,r["frame"],copy.deepcopy(r["config"]),previous,"bleach",names))
        self.start_worker(jobs)

    def run_motion(self,scope=None):
        indices,selected=self.stage_targets(scope)
        if not selected:return
        self.curves.commit_current();jobs=[]
        for i,r in enumerate(self.records):
            if not (i in indices):continue
            names=[c.name for c in processing_channels(r['config']) if c.name in selected]
            if not names:continue
            if r.get("bleach_result") is None:
                self.host.message(self.tx("请先执行并检查漂白矫正。","Run and review bleaching correction first."));return
            previous=(r['motion_result'],r['motion_details']) if r.get('motion_result') is not None else (r['bleach_result'],r['bleach_details'])
            jobs.append((i,r["frame"],copy.deepcopy(r["config"]),previous,"motion_only",names))
        self.start_worker(jobs)

    def run_normalization(self,scope=None):
        indices,selected=self.stage_targets(scope)
        if not selected:return
        self.curves.commit_current();jobs=[]
        for i in indices:
            r=self.records[i]
            prefix=f"[{i+1}] {r['config'].path}\n"
            names=[c.name for c in processing_channels(r['config']) if c.name in selected]
            if not names:continue
            if r['config'].import_options.get('bypass_normalized'):
                self.host.message(prefix+self.tx('跳过预处理时已保留输入的归一化指标，请直接预览、分析或导出，避免重复归一化。','Normalized input was preserved when preprocessing was skipped. Preview, analyze or export it directly to avoid repeated normalization.'));return
            if not (r['config'].normalize or r['config'].zscore):
                self.host.message(prefix+self.tx('请勾选 ΔF/F0 或 Z-score。','Select ΔF/F0 or Z-score.'));return
            if r.get('motion_result') is None:
                self.host.message(prefix+self.tx('请先执行第三步：运动矫正／Ratio。','Run step 3: motion correction / Ratio first.'));return
            previous=(r['base_result'],r['details']) if r.get('base_result') is not None else (r['motion_result'],r['motion_details'])
            jobs.append((i,r['frame'],copy.deepcopy(r['config']),previous,'normalize',names))
        self.start_worker(jobs)

    def run_selected(self):
        if not self.ensure_processing_file_scope():return
        if self.channel() and not self.apply_channel():return
        self.curves.commit_current()
        for i,r in enumerate(self.records):
            if not (self.files.item(i) is not None and self.files.item(i).checkState()==QtCore.Qt.Checked):continue
            for c in r["config"].channels:c.levels_confirmed=True
        jobs=[(i,r["frame"],copy.deepcopy(r["config"]),None) for i,r in enumerate(self.records) if (self.files.item(i) is not None and self.files.item(i).checkState()==QtCore.Qt.Checked)]
        self.start_worker(jobs)

    def run_curves(self,values,scope='checked'):
        if self.busy() or not self.record():return
        if scope=='current':indices=[self.current]
        elif scope=='all':indices=list(range(len(self.records)))
        elif scope=='checked':indices=self.scope_files('checked_all')
        else:raise ValueError(scope)
        if not indices or (self.current in indices and self.channel() and not self.apply_channel()):return
        for i in indices:
            record=self.records[i]
            if record.get("base_result") is None or record.get("details") is None:
                raise ValueError(f"[{i+1}] {record['config'].path}\n"+self.tx("请先运行预处理。","Run pretreatment first."))
        jobs=[]
        for i in indices:
            record=self.records[i]
            record["config"].curve=copy.deepcopy(values)
            jobs.append((i,record["base_result"],copy.deepcopy(record["config"]),record["details"]))
        self.start_worker(jobs)

    def cancel_work(self):
        if self.worker and self.worker.isRunning():self.worker.requestInterruption()
        elif hasattr(self,"statistics") and self.statistics.busy():self.statistics.worker.requestInterruption()

    def start_worker(self,jobs):
        if not jobs:return
        try:
            checkpoint=self.host.preference_path.parent/'recovery'
            checkpoint.mkdir(parents=True,exist_ok=True)
            recovery=checkpoint/('before-processing-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
            from .result_cache import defer_results
            with defer_results():snapshot=self.host.session_snapshot(commit=False)
        except Exception as exc:
            self.host.message(self.tx('无法创建恢复点，尚未启动处理：','Could not create a recovery checkpoint; processing was not started: ')+str(exc));return
        self._statistics_recompute=any(r.get("statistics") is not None for r in self.records)
        self._pending=True
        self.worker=PretreatWorker(jobs)
        self.worker.checkpoint=(recovery,snapshot)
        self.worker.curves_only=all(job[3] is not None and len(job)==4 for job in jobs)
        for widget in (self.files,self.mapping,self.batch_settings,self.channel_form,self.normalization,self.save,*self.channel_scrolls,self.mode,self.host.mode,self.host.file_menu_button,self.curves,self.statistics):widget.setEnabled(False)
        self.offset_levels_button.setEnabled(False)
        self.levels_button.setEnabled(False);self.motion_button.setEnabled(False);self.normalize_button.setEnabled(False)
        self.run_button.setEnabled(False);self.export_button.setEnabled(False);self.cancel_button.setEnabled(True)
        for button in self.cancel_buttons:button.setEnabled(True)
        for button in self.skip_buttons:button.setEnabled(False)
        self.worker.progress.connect(self.host.status.setText);self.worker.completed.connect(self.finished)
        self.worker.start()

    def finished(self,successes,failures):
        for index,result,details,base in successes:
            record=self.records[index]
            job=next((job for job in getattr(self.worker,'jobs',[]) if job[0]==index),None)
            curves_only=getattr(self.worker,'curves_only',False)
            stage=job[4] if job is not None and len(job)>4 else details.get('stage','pretreat')
            action='curves' if curves_only else stage if stage in ('bleach','motion_only','normalize','bypass') else 'pretreat'
            self.log.add('curves' if curves_only else 'pretreatment',action,dict(files=[record['config'].path],channels=job[5] if job is not None and len(job)>5 else [c.name for c in record['config'].channels if c.enabled],parameters=details.get('curve_processing',{}) if curves_only else details['config'],result={'rows':len(result)},warnings=details.get('warnings',[])))
            record["config"]=config_from_dict(details["config"])
            if details.get('input_aliases'):
                frame_copy=record['frame'].copy()
                for name,source in details['input_aliases'].items():frame_copy[name]=record['frame'][source].to_numpy()
                record['frame']=frame_copy
                record.update(motion_result=None,motion_details=None)
            derived=[c for c in record["config"].channels if c.derived_from]
            if derived:
                frame_copy=record["frame"].copy()
                for c in derived:
                    if c.name+" | raw" in base:frame_copy[c.name]=base[c.name+" | raw"].to_numpy()
                record["frame"]=frame_copy
            if details.get("stage")!='bleach':
                from .trace_tools import log_quality
                log_quality(self.log,record['config'].path,result.attrs.get('trace_quality'))
            if details.get("stage")=="bleach":
                record.update(motion_result=None,motion_details=None)
                record.update(bleach_result=base,bleach_details=details,result=None,base_result=None,details=None,statistics=None,status="")
            else:
                if details.get('stage')=='motion_only':record.update(motion_result=base,motion_details=copy.deepcopy(details))
                elif record.get('motion_result') is None:
                    motion=base.drop(columns=[c for c in base if c.endswith((' | dF_F0',' | dR_R0',' | zscore'))]).copy()
                    motion_info=copy.deepcopy(details);motion_info['stage']='motion_only'
                    for info_channel in motion_info['channels'].values():info_channel.pop('normalization',None)
                    record.update(motion_result=motion,motion_details=motion_info)
                record.update(result=result,base_result=base,details=details,statistics=None,status="")
                columns=[c for c in base if c in ("Time(s)","Events","Events_RWD") or c.endswith((" | raw"," | offset"," | fit"," | bleach"))]
                record["bleach_result"]=base[columns].copy();record["bleach_details"]=copy.deepcopy(details)
                record["bleach_details"]["stage"]="bleach"
            for channel in record["config"].channels:
                info=details["channels"].get(channel.name)
                if info:
                    if channel.offset.method=="mean":channel.offset.value=info["offset"]
                    if channel.baseline.method=="mean":channel.baseline.value=info["fitting_baseline"]
        for index,error in failures:
            self.log.add('curves' if getattr(self.worker,'curves_only',False) else 'pretreatment','curves' if getattr(self.worker,'curves_only',False) else 'pretreat',dict(files=[self.records[index]['config'].path],error=error),'failed')
            self.records[index].update(result=None,statistics=None,status=error)
            if not self.worker.curves_only:self.records[index].update(details=None,base_result=None)
        for widget in (self.files,self.mapping,self.batch_settings,self.channel_form,self.normalization,self.save,*self.channel_scrolls,self.mode,self.host.mode,self.host.file_menu_button,self.curves,self.statistics):widget.setEnabled(True)
        self.offset_levels_button.setEnabled(True)
        self.levels_button.setEnabled(True);self.motion_button.setEnabled(True);self.normalize_button.setEnabled(True)
        self.run_button.setEnabled(True);self.export_button.setEnabled(True);self.cancel_button.setEnabled(False)
        for button in self.cancel_buttons:button.setEnabled(False)
        for button in self.skip_buttons:button.setEnabled(True)
        self.select_file(self.current)
        bypass=any(item[2].get('stage')=='bypass' for item in successes)
        if bypass:
            result=self.record().get('result') if self.record() else None
            metric='dff' if result is not None and any(c.endswith((' | dF_F0',' | dR_R0')) for c in result) else 'z' if result is not None and any(c.endswith(' | zscore') for c in result) else 'processed'
            self.multi_preview.metric.setCurrentIndex(self.multi_preview.metric.findData(metric))
        self.tabs.setCurrentWidget(self.multi_preview if self.worker.curves_only or bypass else self.preview)
        if self.worker.curves_only:
            step_message=self.tx("曲线加工完成","Curve processing complete")
        else:
            stages={item[2].get('stage') for item in successes}
            step_message=self.tx("漂白矫正完成，请检查后执行第三步","Bleaching correction complete; review it, then run step 3") if stages=={'bleach'} else self.tx('运动矫正／Ratio 完成，可执行第四步计算 ΔF/F0 和 Z-score','Motion correction / Ratio complete; run step 4 to calculate ΔF/F0 and Z-score') if stages=={'motion_only'} else self.tx("预处理完成","Pretreatment complete")
        self.host.status.setText(step_message+f": {len(successes)}; "+self.tx("未完成","Not completed")+f": {len(failures)}")
        if self.worker.isInterruptionRequested():self.host.status.setText(self.tx("预处理已取消，未完成文件不能导出。","Pretreatment cancelled; incomplete files cannot be exported."))
        restored=getattr(self,"_restored_statistics",None)
        if restored is not None:
            for index,frame in restored.items():
                if index<len(self.records) and self.records[index]["result"] is not None:self.records[index]["statistics"]=frame
            self._restored_statistics=None;self._statistics_recompute=False;self.statistics.render()
        if getattr(self,"_statistics_recompute",False) and not failures and all(r["result"] is not None for i,r in enumerate(self.records) if (self.files.item(i) is not None and self.files.item(i).checkState()==QtCore.Qt.Checked)):
            QtCore.QTimer.singleShot(50,lambda:self.statistics.calculate(quiet=True,smoothing=self.statistics.smoothing))
        self._pending=False
        channel_errors=[Path(self.records[index]['config'].path).name+' · '+name+': '+error for index,_,details,_ in successes for name,error in details.get('channel_errors',{}).items()]
        if channel_errors:
            self.host.status.setText(self.host.status.text()+self.tx('；失败通道数：','; Failed channels: ')+str(len(channel_errors)))
            self.host.message(self.tx('以下通道未完成，其他通道的成功结果已保留：\n','These channels failed; successful results for the other channels were retained:\n')+'\n'.join(channel_errors))
        if failures:self.host.message("\n".join(Path(self.records[i]["config"].path).name+": "+error for i,error in failures))

    def schedule_draw(self,*_):
        if hasattr(self,'preview') and not self.preview.isVisible():
            self._preview_dirty=True
            if hasattr(self,'multi_preview'):self.multi_preview.refresh()
            return
        if not self._draw_timer.isActive():self._draw_timer.start(0)

    def draw(self,*_):
        self._draw_timer.stop();self._preview_dirty=False
        if getattr(self.host,"_restoring_project",False):return
        if self.loading:return
        if hasattr(self,'multi_preview'):self.multi_preview.refresh()
        self.sync_selection_buttons()
        if self.selector:self.selector.disconnect_events();self.selector=None
        record=self.record()
        key=(record["config"].path,self.preview_channel.currentText()) if record else None
        self.interval_editor.clear(key)
        view_key=key
        positions=getattr(self,'_legend_positions',{})
        old_key=self.navigation.key
        for i,ax in enumerate(self.figure.axes):
            legend=ax.get_legend()
            if legend is not None and isinstance(legend._loc,tuple):positions[old_key,i]=legend._loc
        self._legend_positions=positions
        views=self.navigation.prepare(key)
        previous_indices=getattr(self,'_preview_axis_indices',[0,1,2])
        views={(previous_indices[i],direction):value for (i,direction),value in views.items() if i<len(previous_indices)}
        self.figure.clear()
        if not record or not record["config"].channels:
            ax=self.figure.add_subplot(111);ax.set_axis_off();ax.text(.5,.5,self.tx("导入原始荧光并选择通道","Import raw Fluo. and select a channel"),ha="center",va="center",transform=ax.transAxes,color="#8fa3b2")
            self.canvas.draw_idle();return
        config=record["config"];name=self.preview_channel.currentText()
        channel=next((c for c in config.channels if c.name==name),config.channels[0])
        if channel.name in self.preview_checks:self.preview_checks[channel.name].setChecked(True)
        self.preview_strip.sync_height()
        try:time,events=arrays(record["frame"],config)
        except Exception:return
        if channel.name not in record["frame"]:
            ax=self.figure.add_subplot(111);ax.set_axis_off()
            ax.text(.5,.5,self.tx("来源参数已改变；请重新执行漂白和Motion/Ratio以更新该通道。","Source settings changed; rerun bleaching and Motion / Ratio to update this channel."),ha="center",wrap=True,transform=ax.transAxes)
            self.canvas.draw_idle();return
        raw=pd.to_numeric(record["frame"][channel.name],errors="coerce").to_numpy(float)
        result=record["result"];base=record.get("bleach_result")
        info=record.get("bleach_details")
        if base is None and result is not None:base=record.get("base_result",result);info=record["details"]
        count=3 if result is not None else (2 if channel.levels_confirmed else 1)
        self.canvas.setMinimumHeight(190*count)
        self.figure.set_layout_engine("constrained");axes=np.atleast_1d(self.figure.subplots(count,1,sharex=True))
        from .core import preview_color
        trace_color=preview_color(record["frame"],channel.name) or "#405f80"
        def plot(ax,y,label,color=None,alpha=1,times=None,autoscale=True):
            bounds=ax.dataLim.frozen()
            from .plots import adaptive_line
            line=adaptive_line(ax,time if times is None else times,y,label=label,color=color or trace_color,lw=.8,alpha=alpha,scalex=autoscale,scaley=autoscale)
            if not autoscale:
                line._fiber_autoscale_exclude=True
                ax.dataLim.set(bounds)
        plot(axes[0],raw,self.tx("原始","Raw"))
        if self.show_offset.isChecked() and channel.levels_confirmed:
            offset,_=level_value(channel.offset,time,raw);plot(axes[0],raw-offset,self.tx("扣Offset","Offset adjusted"),"#748b77",.7)
        if base is not None and channel.name+" | fit" in base:
            offset=info["channels"][channel.name]["offset"]
            plot(axes[0],base[channel.name+" | fit"].to_numpy()+offset,self.tx("漂白拟合＋Offset","Bleaching fit + Offset"),"#a16e54",autoscale=False)
            if count>1:
                plot(axes[1],base[channel.name+" | bleach"].to_numpy(),self.tx("去漂白","Bleach corrected"))
                if channel.motion!="none" and channel.reference+" | bleach" in base:
                    plot(axes[1],base[channel.reference+" | bleach"].to_numpy(),channel.reference,preview_color(record["frame"],channel.reference) or "#748b77",.7)
        elif count>1:
            axes[1].text(.5,.5,self.tx("基线已确认，点击②执行漂白矫正","Levels confirmed; click step 2 to correct bleaching"),transform=axes[1].transAxes,ha="center",color="#8fa3b2")
        if count==3:
            suffixes={"processed":(" | processed",),"dff":(" | dF_F0"," | dR_R0",),"z":(" | zscore",)}[self.metric.currentData()]
            final=[c for c in result if (c.startswith(channel.name+" | ") or c.startswith(channel.name+" / ")) and c.endswith(suffixes)]
            if final:plot(axes[2],result[final[0]].to_numpy(),final[0],times=result["Time(s)"].to_numpy())
            else:axes[2].text(.5,.5,self.tx("该结果未计算","This result was not calculated"),transform=axes[2].transAxes,ha="center",color="#8fa3b2")
        hide_processing_intervals=self.side_tabs.currentIndex()==3
        interval_page=self.channel_tabs.currentIndex() if self.side_tabs.currentIndex()==2 else None
        active=self.interval_editor.active
        if active and (hide_processing_intervals or (interval_page==0 and active[0]=='fit') or (interval_page==1 and active[0] in ('offset','baseline'))):
            self.interval_editor.active=None;self.fit_list.setCurrentRow(-1)
        if not hide_processing_intervals and interval_page!=0 and self.preview_visibility['fit'].isChecked():
            for i,(a,b) in enumerate(channel.fit_regions):self.interval_editor.add(axes[0],"fit",i,a,b,str(i+1),.54)
        for key,label,y in (("offset","Offset",.98),("baseline","Fitting Baseline",.90)):
            spec=getattr(channel,key)
            if not hide_processing_intervals and interval_page!=1 and spec.method=="mean" and self.preview_visibility[key].isChecked():self.interval_editor.add(axes[0],key,0,*spec.window,label,y)
        if count==3 and (config.normalize or config.zscore):axes[2].axvspan(*config.f0_window,color="#748b77",alpha=.08)
        if self.show_events.isChecked():
            from .event_display import draw_events
            draw_events(axes,time,events)
        for i,ax in enumerate(axes):
            style_axis(ax)
            if ax.lines:
                from .plots import draggable_legend
                draggable_legend(ax,loc=positions.get((view_key,i),'upper right'),frameon=False,fontsize=8)
        axes[0].set_title(channel.name,loc="left",fontsize=11,pad=26);axes[0].set_ylabel(self.tx("原始荧光","Raw Fluo."))
        if count>1:axes[1].set_ylabel(self.tx("漂白矫正后","Bleach corrected"))
        if count==3:
            metric=self.metric.currentData()
            ratio=bool(channel.derived_from) or (channel.motion=="ratio" and channel.ratio_output!="channel")
            axes[2].set_ylabel("Z-score" if metric=="z" else ("ΔR/R0" if ratio else "ΔF/F0") if metric=="dff" else self.tx("最终信号","Final signal"))
        original_axes=list(axes)
        indices=[i for i in range(count) if self.preview_visibility[('raw','bleach','final')[i]].isChecked()]
        if 0 not in indices:self.interval_editor.clear(self.interval_editor.scope)
        for i,ax in enumerate(original_axes):
            if i not in indices:self.figure.delaxes(ax)
        axes=[original_axes[i] for i in indices]
        if axes:
            grid=self.figure.add_gridspec(len(axes),1)
            for i,ax in enumerate(axes):ax.set_subplotspec(grid[i]);ax.tick_params(labelbottom=True)
            axes[0].set_title(channel.name,loc='left',fontsize=11,pad=26)
            axes[-1].set_xlabel("Time (s)")
        else:
            placeholder=self.figure.add_subplot(111);placeholder.set_axis_off()
            placeholder.text(.5,.5,self.tx('请勾选要看的子图。','Check a panel to display.'),ha='center',va='center',transform=placeholder.transAxes)
        apply_plot_font(self.figure,self.host.plot_font_size)
        filtered_views={(j,d):value for j,i in enumerate(indices) for (old,d),value in views.items() if old==i}
        self.navigation.attach(axes,filtered_views,[["raw","bleach",self.metric.currentData()][i] for i in indices])
        self._preview_axis_indices=indices
        scope="pretreat:"+config.path+"|"+config.unit+"|"+config.time_col
        from .time_display import apply_time_display
        apply_time_display(axes,self.preview_unit.currentText(),force=True)
        self.canvas.cursors.visibility={direction:self.preview_visibility[direction].isChecked() for direction in ('h','v')}
        self.canvas.cursors.signature=None
        self.canvas.cursors.set_context(scope,unit=self.preview_unit.currentText(),axis_keys=[["raw:"+channel.name,"bleach:"+channel.name,"final:"+channel.name+":"+str(self.metric.currentData())][i] for i in indices])
        if self.selection_target and 0 in indices:self.selector=SpanSelector(original_axes[0],self.selected_span,"horizontal",useblit=False,props=dict(alpha=.25,facecolor="#405f80"),button=1)
        self.canvas.draw_idle()

    def snapshot(self,commit=True):
        from .result_cache import pack
        if commit and self.host.mode.currentData()=="pretreat" and not self.busy():
            if self.channel() and not self.apply_channel():raise ValueError("Invalid pending channel settings / 通道设置无效")
            self.curves.commit_current()
        return dict(activity_log=self.log.snapshot(),records=[dict(stage=(r.get('details') or {}).get('stage','motion') if r["result"] is not None else ('motion_only' if r.get('motion_result') is not None else "bleach" if r.get("bleach_result") is not None else "raw"),config=asdict(r["config"]),checked=(self.files.item(i) is not None and self.files.item(i).checkState()==QtCore.Qt.Checked),
                              computed={key:pack(r.get(key)) for key in ("frame","result","base_result","bleach_result","motion_result","details","bleach_details","motion_details")},statistics=__import__("json").loads(r["statistics"].to_json(orient="records",double_precision=15)) if r.get("statistics") is not None else None) for i,r in enumerate(self.records)],
                    channel_tab=self.channel_tabs.currentIndex(),channel_tabs_layout='combined_offset',ctrl_level_target=self.ctrl_level_target.currentData(),research=self.research.snapshot(),preview_visibility={key:action.isChecked() for key,action in self.preview_visibility.items()},preview_time_unit=self.preview_unit.currentText(),cursors=self.canvas.cursors.snapshot(),multi_preview=self.multi_preview.snapshot(),statistics_settings=self.statistics.snapshot(),current=self.current,export_unit=self.export_unit.currentText(),save_csv=self.save_csv.isChecked(),
                    export_selection=self.export_options.snapshot(),save_stages=self.save_stages.isChecked(),save_images=self.save_images.isChecked(),save_records=self.save_records.isChecked(),
                    file_expanded=self.file_panel.toggle.isChecked(),left_fractions=self.left_splitter.fractions(),sidebar_fractions=self.splitter.fractions(),
                    rerun=any(r["result"] is not None or r.get("bleach_result") is not None for r in self.records))

    def restore(self,state,prepared=None):
        tab=state.get('channel_tab',0)
        if state.get('channel_tabs_layout')!='combined_offset':tab={0:0,1:0,2:1,3:2}.get(tab,0)
        self.channel_tabs.setCurrentIndex(max(0,min(2,tab)))
        target=state.get('ctrl_level_target','baseline' if state.get('channel_tab')==1 and state.get('channel_tabs_layout')!='combined_offset' else 'offset')
        self.ctrl_level_target.setCurrentIndex(max(0,self.ctrl_level_target.findData(target)))
        self.log.restore(state.get("activity_log",{}))
        self._restored_statistics={i:pd.DataFrame(entry["statistics"]) for i,entry in enumerate(state.get("records",[])) if entry.get("statistics") is not None}
        if prepared is not None:records=prepared
        else:
            records=[]
            for entry in state.get("records",[]):
                config=config_from_dict(entry["config"])
                from .result_cache import unpack
                encoded=entry.get('computed',{}).get('frame')
                frame=unpack(encoded,frame=True) if encoded is not None else read_table(config.path,config.sheet,min_columns=2,options=config.import_options)
                arrays(frame,config)
                records.append(dict(restore_stage=entry.get("stage","motion" if state.get("rerun") else "raw"),config=config,frame=frame,result=None,details=None,status="",statistics=pd.DataFrame(entry["statistics"]) if entry.get("statistics") is not None else None))
            from .result_cache import unpack
            for entry,record in zip(state.get("records",[]),records):
                for key,value in entry.get("computed",{}).items():
                    record[key]=unpack(value,frame=key in ("frame","result","base_result","bleach_result","motion_result"))
        self.loading=True;self.records=records;self.files.clear()
        for entry in state.get("records",[]):
            item=W.QListWidgetItem(Path(entry["config"]["path"]).name);item.setToolTip(str(Path(entry['config']['path']).resolve()));item.setCheckState(QtCore.Qt.Checked if entry.get("checked",True) else QtCore.Qt.Unchecked);self.files.addItem(item)
        self.loading=False;self.files.setCurrentRow(min(max(state.get("current",0),0),len(records)-1))
        self.export_unit.setCurrentText(state.get("export_unit","s"));self.save_csv.setChecked(state.get("save_csv",True));self.save_stages.setChecked(state.get("save_stages",False));self.save_images.setChecked(state.get("save_images",False));self.save_records.setChecked(state.get("save_records",False))
        self.export_options.restore(state.get('export_selection',{}))
        self.preview_unit.setCurrentText(state.get("preview_time_unit","s"))
        for key,checked in state.get('preview_visibility',{}).items():
            if key in self.preview_visibility:
                action=self.preview_visibility[key];action.blockSignals(True);action.setChecked(checked);action.blockSignals(False)
        self.draw()
        self.canvas.cursors.restore(state.get("cursors",{}))
        self.multi_preview.restore(state.get("multi_preview",{}))
        self.research.restore(state.get("research",{}))
        from .activity_log import restore_legacy_analysis_summary
        restore_legacy_analysis_summary(self)
        self.statistics.refresh_channels()
        if state.get("statistics_settings"):self.statistics.restore_options(state["statistics_settings"])
        self.file_panel.set_expanded(state.get("file_expanded",False))
        if state.get("left_fractions"):self.left_splitter.set_fractions(state["left_fractions"])
        if state.get('sidebar_fractions'):self.splitter.set_fractions(state['sidebar_fractions'])
        # Older projects contain parameters only. Recompute explicitly, never on open.
        if state.get("rerun") and records and not any(entry.get("computed") for entry in state.get("records",[])):
            self.host.status.setText(self.tx("旧项目未保存曲线结果，请按步骤重新计算并保存。","This older project contains settings only. Recalculate explicitly and save to retain results."))

    def restore_computed_stages(self):
        jobs=[]
        for i,r in enumerate(self.records):
            stage=r.pop("restore_stage","raw")
            if stage=="raw":continue
            for c in r["config"].channels:c.levels_confirmed=True
            jobs.append((i,r["frame"],copy.deepcopy(r["config"]),None,stage if stage in ('bleach','motion_only') else 'all'))
        self.start_worker(jobs)

    def choose_export_files(self):
        if not self.records:return []
        if len(self.records)==1:return [0]
        choices=[self.tx('当前文件','Current file'),self.tx('指定文件…','Choose files…'),self.tx('全部文件','All files')]
        choice,ok=W.QInputDialog.getItem(self,self.tx('导出文件范围','Files to export'),self.tx('请选择要导出的文件','Choose which files to export'),choices,0,False)
        if not ok:return []
        if choice==choices[0]:return [self.current] if 0<=self.current<len(self.records) else []
        if choice==choices[2]:return list(range(len(self.records)))
        dialog=W.QDialog(self);dialog.setWindowTitle(choices[1]);dialog.resize(560,380)
        layout=W.QVBoxLayout(dialog)
        note=WrappingLabel(self.tx('勾选要导出的文件（不改变处理文件的勾选状态）。','Select files to export. Processing selections are kept.'));layout.addWidget(note)
        all_files=W.QCheckBox(self.tx('全部文件','All files'));layout.addWidget(all_files)
        files=W.QListWidget();layout.addWidget(files,1)
        for i,record in enumerate(self.records):
            path=record['config'].path;item=W.QListWidgetItem(Path(path).name,files);item.setToolTip(path)
            item.setCheckState(QtCore.Qt.Checked if (self.files.item(i) is not None and self.files.item(i).checkState()==QtCore.Qt.Checked) else QtCore.Qt.Unchecked)
        all_files.toggled.connect(lambda checked:[files.item(i).setCheckState(QtCore.Qt.Checked if checked else QtCore.Qt.Unchecked) for i in range(files.count())])
        buttons=W.QDialogButtonBox(W.QDialogButtonBox.Ok|W.QDialogButtonBox.Cancel);layout.addWidget(buttons)
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject)
        if dialog.exec_()!=W.QDialog.Accepted:return []
        return [i for i in range(files.count()) if files.item(i).checkState()==QtCore.Qt.Checked]

    def export(self):
        if self.busy():return
        if self.channel() and not self.apply_channel():return
        self.curves.commit_current()
        selected=self.choose_export_files()
        if not selected:return
        ready=[(r['config'].path,r['result'],r['details']) for i in selected for r in [self.records[i]] if r['result'] is not None]
        if len(ready)!=len(selected):
            self.host.message(self.tx("请先完成所有所选文件的预处理，未完成／过期结果不会导出。","Finish processing every selected file first; incomplete or stale results cannot be exported."));return
        if not self.save_csv.isChecked() and not self.save_images.isChecked() and not self.save_records.isChecked():
            self.host.message(self.tx("请选择 CSV、图片或参数记录。","Select CSV, figures or parameter records."));return
        from .export_folder import choose_export_folder
        folder=choose_export_folder(self,self.tx,'FiberStudio_pretreat_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        if folder is None:return
        try:
            metrics,channels=self.export_options.options()
            metadata={m['file']:m for m in self.research.metadata()}
            file_information={self.records[i]['config'].path:metadata.get(self.research.file_key(self.records[i]),{}) for i in selected}
            export_results(ready,folder,self.export_unit.currentText(),self.save_stages.isChecked(),self.save_csv.isChecked(),self.save_records.isChecked(),metrics=metrics,channels=channels,file_information=file_information)
            lines=['Fiber Studio · 预处理导出文件信息 / Pretreatment file information','']
            for number,index in enumerate(selected,1):
                record=self.records[index];path=record['config'].path
                info=metadata.get(self.research.file_key(record),{})
                lines.extend([f'[{number:02d}] {Path(path).name}',f'原始路径 / Source: {path}',
                              f'动物 ID / Animal ID: {info.get("animal","")}',f'实验 / Session: {info.get("session","")}',
                              f'条件 / Condition: {info.get("condition","")}',''])
            (folder/'file_information.txt').write_text('\n'.join(lines),encoding='utf-8-sig')
            if self.save_images.isChecked():
                from .plots import mean_figure
                # Draw every final channel on its own panel, in physical export units.
                for i,(path,table,details) in enumerate(ready,1):
                    from .pretreat_export import select_export
                    table,_=select_export(table,details,metrics,channels)
                    cols=[c for c in table if c.endswith((" | processed"," | dF_F0"," | dR_R0"," | zscore"))]
                    for j,name in enumerate(cols,1):
                        fig=Figure(figsize=(10,4),facecolor="white");ax=fig.add_subplot(111)
                        factor={"ms":.001,"s":1.,"min":60.,"h":3600.}[self.export_unit.currentText()]
                        tx,ty=reduce_trace(table["Time(s)"].to_numpy()/factor,table[name].to_numpy())
                        plot_trace(ax,tx,ty,color="#405f80",lw=.8);ax.set_title(name,fontsize=10);ax.set_xlabel(f"Time ({self.export_unit.currentText()})");style_axis(ax);fig.set_layout_engine("constrained");apply_plot_font(fig,self.host.plot_font_size)
                        fig.savefig(folder/f"{i:02d}_{j:02d}_pretreat.png",dpi=200);fig.clear()
            self.host.status.setText(self.tx("已导出：","Exported: ")+str(folder))
            W.QMessageBox.information(self,"Fiber Studio",str(folder))
        except Exception as exc:self.host.message(str(exc)+"\n"+str(folder))
