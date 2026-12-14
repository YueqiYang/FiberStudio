"""Shared smoothing fields for curve processing and interval statistics."""
from PyQt5 import QtCore,QtWidgets as W
from .display import NoWheelComboBox,ClickWheelSpinBox,WrappingLabel
from .curves import settings


class SmoothingFields:
    def __init__(self,form,label,number,tx):
        self.tx=tx
        self.method=NoWheelComboBox()
        self.method.setSizeAdjustPolicy(W.QComboBox.AdjustToMinimumContentsLengthWithIcon);self.method.setMinimumContentsLength(14)
        for name in ('mean','savgol','butterworth'):self.method.addItem('',name)
        form.addRow(label('平滑方法','Smoothing method'),self.method)
        self.window=number(1.,.001,1e6)
        self.order=ClickWheelSpinBox();self.order.setRange(1,5);self.order.setValue(2)
        self.cutoff=number(2.,.00001,1e6)
        form.addRow(label('居中时间窗 (s)','Centered time window (s)'),self.window)
        form.addRow(label('SG 多项式阶数','SG polynomial order'),self.order)
        form.addRow(label('低通截止频率 (Hz)','Low-pass cutoff (Hz)'),self.cutoff)
        self.translate()

    def translate(self):
        for i,(z,e) in enumerate((('邻近时间窗均值（默认）','Centered time-window mean (default)'),('Savitzky–Golay','Savitzky–Golay'),('Butterworth 零相位低通','Butterworth zero-phase low-pass'))):self.method.setItemText(i,self.tx(z,e))

    def options(self):
        return settings(dict(smooth=True,method=self.method.currentData(),window_s=self.window.value(),polynomial=self.order.value(),cutoff_hz=self.cutoff.value()))

    def load(self,values):
        values=settings(values);self.method.setCurrentIndex(self.method.findData(values['method']))
        self.window.setValue(values['window_s']);self.order.setValue(values['polynomial']);self.cutoff.setValue(values['cutoff_hz'])

    def refresh_enabled(self,enabled=True):
        method=self.method.currentData();self.method.setEnabled(enabled)
        self.window.setEnabled(enabled and method!='butterworth');self.order.setEnabled(enabled and method=='savgol');self.cutoff.setEnabled(enabled and method=='butterworth')


class StatisticsSmoothingDialog(W.QDialog):
    def __init__(self,panel,values=None):
        super().__init__(panel);self.panel=panel;self.setWindowTitle(panel.tx('平滑后统计','Statistics after smoothing'))
        self.setMinimumWidth(340);self.resize(520,380)
        layout=W.QVBoxLayout(self)
        scroll=W.QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(W.QFrame.NoFrame)
        content=W.QWidget();form=W.QFormLayout(content);form.setRowWrapPolicy(W.QFormLayout.WrapLongRows)
        form.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);scroll.setWidget(content);layout.addWidget(scroll)
        def label(z,e):
            widget=WrappingLabel(panel.tx(z,e));widget.setWordWrap(True);return widget
        self.fields=SmoothingFields(form,label,panel.workspace.number,panel.tx);self.fields.load(values)
        self.fields.method.currentIndexChanged.connect(lambda *_:self.fields.refresh_enabled())
        self.fields.refresh_enabled()
        form.addRow(label('在完整的当前已处理曲线上平滑，再计算所选区间。缺失段不跨越；不修改原曲线，不重新归一化，也不抽点。','Smooth the full current processed curve before measuring the selected intervals. Gaps are preserved. Source curves are unchanged; normalization and decimation are not repeated.'))
        self.error=WrappingLabel();self.error.setWordWrap(True);layout.addWidget(self.error)
        buttons=W.QDialogButtonBox(W.QDialogButtonBox.Ok|W.QDialogButtonBox.Cancel)
        buttons.button(W.QDialogButtonBox.Ok).setText(panel.tx('确认并统计','Calculate'));buttons.button(W.QDialogButtonBox.Cancel).setText(panel.tx('取消','Cancel'))
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)

    def accept(self):
        try:self.values=self.fields.options()
        except ValueError as exc:self.error.setText(str(exc));return
        super().accept()
