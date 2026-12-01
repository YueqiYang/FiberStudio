from PyQt5 import QtCore, QtWidgets as W
from .display import WrappingLabel, NoWheelComboBox, ClickWheelSpinBox
from .curves import settings, DEFAULTS


class CurvePanel(W.QWidget):
    def __init__(self,workspace):
        super().__init__();self.workspace=workspace;self.loading=False;self.bindings=[]
        root=W.QVBoxLayout(self);root.setContentsMargins(0,0,0,0)
        self.scroll=W.QScrollArea();self.scroll.setWidgetResizable(True);self.scroll.setFrameShape(W.QFrame.NoFrame)
        content=W.QWidget();self.scroll.setWidget(content);root.addWidget(self.scroll)
        layout=W.QVBoxLayout(content);form=W.QFormLayout();form.setRowWrapPolicy(W.QFormLayout.WrapLongRows);form.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);form.setFormAlignment(QtCore.Qt.AlignTop)
        layout.addLayout(form)
        self.sampling_label=WrappingLabel();self.sampling_label.setWordWrap(True);form.addRow(self.sampling_label)
        self.enabled=W.QCheckBox();self.bindings.append((self.enabled,"启用平滑","Enable smoothing"))
        form.addRow(self.enabled)
        self.method=NoWheelComboBox()
        self.method.setSizeAdjustPolicy(W.QComboBox.AdjustToMinimumContentsLengthWithIcon);self.method.setMinimumContentsLength(14)
        for name in ("mean","savgol","butterworth"):self.method.addItem("",name)
        form.addRow(self.label("平滑方法","Smoothing method"),self.method)
        self.window=workspace.number(1.,.001,1e6)
        self.order=ClickWheelSpinBox();self.order.setRange(1,5);self.order.setValue(2)
        self.cutoff=workspace.number(2.,.00001,1e6)
        form.addRow(self.label("居中时间窗 (s)","Centered time window (s)"),self.window)
        form.addRow(self.label("SG 多项式阶数","SG polynomial order"),self.order)
        form.addRow(self.label("低通截止频率 (Hz)","Low-pass cutoff (Hz)"),self.cutoff)
        self.downsample=W.QCheckBox();self.bindings.append((self.downsample,"启用降采样／抽点","Enable downsampling / decimation"));form.addRow(self.downsample)
        self.stride=ClickWheelSpinBox();self.stride.setRange(1,1000000);self.stride.setValue(2)
        self.stride_label=self.label("每 N 点保留 1 点","Keep one in every N points")
        self.stride_label.setWordWrap(False)
        form.addRow(self.stride_label,self.stride)
        self.keep_events=W.QCheckBox();self.keep_events.setChecked(True)
        self.bindings.append((self.keep_events,"额外保留事件状态变化点，防止 Marker 丢失","Also retain event transitions to preserve markers"));form.addRow(self.keep_events)
        form.addRow(self.label("顺序：归一化 → 平滑 → 抽点 → 区间统计／导出。默认方法为每点邻近时间窗的平均值，边缘使用可用点。SG 保留局部曲线形状；低通采用二阶 Butterworth 双向零相位滤波。滤波不跨缺失段；短片段可能保持原值并记录提示。",
            "Order: normalize → smooth → decimate → statistics / export. The default method averages each point's centered time neighborhood, using available points at edges. SG preserves local polynomial shape; the low-pass is a second-order zero-phase Butterworth filter. Filters never cross gaps; short segments may be kept unchanged with a recorded note."))
        form.addRow(self.label("Z-score 在平滑前已定义，平滑后不重新计算基线标准差。抽点不是区间平均，也不自动抗混叠；时间与 Events 不平滑，缺失标记始终保留。原始预览和 Offset／Baseline 拖选仍使用未加工原始数据。",
            "Z-score is defined before smoothing; its baseline SD is not recalculated afterwards. Decimation is not bin averaging and does not automatically filter aliases. Time and Events are not smoothed; gap boundaries are retained. Raw preview and Offset / Baseline selection still use original data."))
        self.trim=W.QCheckBox();self.bindings.append((self.trim,"仅保留指定输出时间范围","Limit output time range"));form.addRow(self.trim)
        self.trim_start=workspace.number(0.);self.trim_end=workspace.number(86400.)
        form.addRow(self.label('输出开始 (s)','Output start (s)'),self.trim_start);form.addRow(self.label('输出结束 (s)','Output end (s)'),self.trim_end)
        form.addRow(self.label('平滑、抽点后按记录原始时间裁剪，含两端点；原始预览与校准数据仍保留完整记录。','Crop after filtering/decimation using original recording seconds, including endpoints. Raw preview and calibration retain the full recording.'))
        self.trim.toggled.connect(self.changed);self.trim_start.valueChanged.connect(self.changed);self.trim_end.valueChanged.connect(self.changed)
        self.bad=W.QPlainTextEdit();self.bad.setMinimumHeight(max(90,self.bad.fontMetrics().lineSpacing()*3+16));self.bad.setPlaceholderText("10,20,artifact\n100,105,dropout")
        form.addRow(self.label("无效输出区间：开始秒,结束秒,原因（每行一段）","Invalid output intervals: start s,end s,reason (one per line)"))
        form.addRow(self.bad)
        self.antialias=W.QCheckBox();self.bindings.append((self.antialias,"抽点前抗混叠低通（规则采样）","Anti-alias low-pass before decimation (uniform sampling)"));form.addRow(self.antialias)
        self.bad.textChanged.connect(self.changed);self.antialias.toggled.connect(self.changed)
        self.apply=workspace.button("应用曲线加工（勾选文件）","Apply curve processing to checked files",self.apply_checked)
        self.apply.setSizePolicy(W.QSizePolicy.Minimum,W.QSizePolicy.Fixed)
        form.addRow(self.apply)
        self.status=self.label("修改后点击应用；统计和导出只使用已应用结果。","Apply edits before statistics / export. Only applied results are used.");form.addRow(self.status)
        layout.addStretch()
        for widget in (self.enabled,self.downsample,self.keep_events):widget.toggled.connect(self.changed)
        self.method.currentIndexChanged.connect(self.changed)
        for widget in (self.window,self.order,self.cutoff,self.stride):widget.valueChanged.connect(self.changed)
        self.translate();self.refresh_enabled()

    def tx(self,zh,en):return self.workspace.tx(zh,en)

    def label(self,zh,en):
        item=WrappingLabel();item.setWordWrap(True);self.bindings.append((item,zh,en));return item

    def translate(self):
        for widget,zh,en in self.bindings:widget.setText(self.tx(zh,en))
        for i,(zh,en) in enumerate((("邻近时间窗均值（默认）","Centered time-window mean (default)"),("Savitzky–Golay","Savitzky–Golay"),("Butterworth 零相位低通","Butterworth zero-phase low-pass"))):self.method.setItemText(i,self.tx(zh,en))
        self.refresh_sampling()

    def refresh_sampling(self):
        from .sampling import sampling_text
        record=self.workspace.record()
        if not record:self.sampling_label.setText(self.tx('采样率：导入数据后显示','Sampling rate: import data first'));return
        cfg=record['config'];lang=self.workspace.host.lang
        text=self.tx('输入采样率：','Input sampling rate: ')+sampling_text(record['frame'][cfg.time_col],cfg.unit,lang)
        output=record.get('result')
        if output is not None and 'Time(s)' in output:
            text+='\n'+self.tx('已应用输出采样率：','Applied output sampling rate: ')+sampling_text(output['Time(s)'],'s',lang)
        self.sampling_label.setText(text)

    def refresh_enabled(self):
        enabled=self.enabled.isChecked();method=self.method.currentData()
        self.method.setEnabled(enabled);self.window.setEnabled(enabled and method!="butterworth")
        self.order.setEnabled(enabled and method=="savgol");self.cutoff.setEnabled(enabled and method=="butterworth")
        self.stride.setEnabled(self.downsample.isChecked());self.keep_events.setEnabled(self.downsample.isChecked())
        if hasattr(self,'trim_start'):self.trim_start.setEnabled(self.trim.isChecked());self.trim_end.setEnabled(self.trim.isChecked())

    def changed(self,*_):
        self.refresh_enabled()
        if not self.loading:self.status.setText(self.tx("曲线设置尚未应用。","Curve settings have not been applied."))

    def options(self):
        return settings(dict(smooth=self.enabled.isChecked(),method=self.method.currentData(),window_s=self.window.value(),
                             polynomial=self.order.value(),cutoff_hz=self.cutoff.value(),downsample=self.downsample.isChecked(),
                             stride=self.stride.value(),preserve_events=self.keep_events.isChecked(),trim=self.trim.isChecked(),trim_start_s=self.trim_start.value(),trim_end_s=self.trim_end.value(),antialias=self.antialias.isChecked(),bad_intervals=self.bad_intervals()))

    def bad_intervals(self):
        rows=[]
        for line in self.bad.toPlainText().splitlines():
            if line.strip():
                parts=line.split(",",2);rows.append([float(parts[0]),float(parts[1]),parts[2] if len(parts)>2 else ""])
        return rows

    def load(self,values):
        values=settings(values);self.loading=True
        self.bad.setPlainText("\n".join(",".join(map(str,v)) for v in values["bad_intervals"]));self.antialias.setChecked(values["antialias"])
        self.enabled.setChecked(values["smooth"]);self.method.setCurrentIndex(self.method.findData(values["method"]))
        self.window.setValue(values["window_s"]);self.order.setValue(values["polynomial"]);self.cutoff.setValue(values["cutoff_hz"])
        self.downsample.setChecked(values["downsample"]);self.stride.setValue(values["stride"]);self.keep_events.setChecked(values["preserve_events"])
        self.trim.setChecked(values['trim']);self.trim_start.setValue(values['trim_start_s']);self.trim_end.setValue(values['trim_end_s'])
        self.loading=False;self.refresh_enabled()
        record=self.workspace.record()
        self.refresh_sampling()
        info=(record.get("details") or {}).get("curve_processing",{}) if record else {}
        if record and record["result"] is not None:
            self.status.setText(self.tx("已应用，采样行数：","Applied; sample rows: ")+f"{info.get('input_rows','–')} → {info.get('output_rows','–')}")
        else:self.status.setText(self.tx("先运行预处理，再应用曲线加工。","Run pretreatment, then apply curve processing."))

    def commit_current(self):
        config=self.workspace.config()
        if not config:return
        values=self.options()
        if settings(config.curve)!=values:
            config.curve=values
            record=self.workspace.record();record["result"]=None;record["statistics"]=None
            self.workspace.statistics.render()

    def apply_checked(self):
        try:
            self.workspace.run_curves(self.options())
        except Exception as exc:self.workspace.host.message(str(exc))
