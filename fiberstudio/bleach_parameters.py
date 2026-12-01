"""Per-channel bleaching formulas, fitted values and optional fixed parameters."""
from PyQt5 import QtCore,QtWidgets as W
from .display import WrappingLabel, CollapsiblePanel,FlowLayout,WrappingCheckBox
from .pretreat import BLEACH_PARAMETERS


class BleachParameters(CollapsiblePanel):
    def __init__(self,workspace):
        self.workspace=workspace;content=W.QWidget();self.form=W.QFormLayout(content)
        self.form.setRowWrapPolicy(W.QFormLayout.WrapAllRows);self.form.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);self.form.setFormAlignment(QtCore.Qt.AlignTop)
        self.formula=WrappingLabel();self.formula.setWordWrap(True);self.form.addRow(self.formula)
        self.status=WrappingLabel();self.status.setWordWrap(True);self.form.addRow(self.status)
        self.fields={}
        for name in ('m','A','A1','A2','tau','tau1','tau2','C'):
            row=W.QWidget();layout=W.QFormLayout(row);layout.setContentsMargins(0,0,0,0);layout.setRowWrapPolicy(W.QFormLayout.WrapLongRows);layout.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);layout.setFormAlignment(QtCore.Qt.AlignTop);layout.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow);label=name.replace('tau','τ')
            fixed=WrappingCheckBox();workspace.text_bindings.append((fixed,'固定 '+label,'Fix '+label))
            value=workspace.number(1. if name.startswith('tau') else 0.,1e-8 if name.startswith('tau') else -1e12,1e12);value.setDecimals(8);value.setReadOnly(True);value.setEnabled(False)
            fixed.toggled.connect(lambda checked,v=value:(v.setReadOnly(not checked),v.setEnabled(checked)))
            layout.addRow(fixed,value);self.form.addRow(row);self.fields[name]=(row,fixed,value)
        super().__init__(content,'Fitting parameters');self.set_expanded(False)

    def refresh(self,*_):
        pre=self.workspace;model=pre.model.currentData();names=BLEACH_PARAMETERS.get(model,[])
        self.set_title(pre.tx('拟合参数 · Fitting parameters','Fitting parameters'))
        formula={'linear':'y = m·x + C','single':'y = A·exp(−x/τ) + C','double':'y = A1·exp(−x/τ1) + A2·exp(−x/τ2) + C','none':pre.tx('不进行漂白拟合。','No bleaching fit.'),'pls':pre.tx('PLS：非参数平滑，无独立的指数系数。','PLS: nonparametric smoothing, without exponential coefficients.')}[model]
        if names:formula+='\n'+pre.tx('y 为扣 Offset 后信号；x 为距记录起点的秒数。','y is the offset-subtracted signal; x is seconds from the recording start.')
        self.formula.setText(formula)
        channel=pre.channel();record=pre.record();info={}
        if channel and record:
            details=record.get('bleach_details') or record.get('details') or {}
            info=details.get('channels',{}).get(channel.name,{}).get('fit',{})
            if info.get('model')!=model:info={}
        values=dict(info.get('named_parameters',{}))
        if not values and info.get('parameters') is not None:
            order=BLEACH_PARAMETERS.get(model,[])
            if info.get('fixed_constant'):order=order[:-1]
            values=dict(zip(order,info['parameters']))
        self.status.setText(pre.tx('显示最近一次拟合值；勾选后可指定固定值。','Latest fitted values; check a parameter to specify a fixed value.') if values else pre.tx('尚无该模型的拟合结果；勾选后可先指定固定值。','No fitted values for this model yet; checked parameters can be specified before fitting.'))
        for name,(row,fixed,value) in self.fields.items():
            row.setVisible(name in names)
            stored=(channel.fixed_parameters if channel else {})
            fixed.blockSignals(True);value.blockSignals(True)
            fixed.setChecked(name in stored);fixed.setEnabled(not(name=='C' and pre.fixed.isChecked()))
            number=stored.get(name,values.get(name,1. if name.startswith('tau') else 0.))
            if name=='C' and pre.fixed.isChecked():
                number=pre.level_controls['baseline'][1].value()-pre.level_controls['offset'][1].value()
            value.setValue(number);value.setReadOnly(not fixed.isChecked() or not fixed.isEnabled());value.setEnabled(fixed.isChecked() and fixed.isEnabled())
            value.blockSignals(False);fixed.blockSignals(False)

    def options(self):
        model=self.workspace.model.currentData()
        return {name:value.value() for name,(row,fixed,value) in self.fields.items() if name in BLEACH_PARAMETERS.get(model,[]) and fixed.isChecked() and fixed.isEnabled()}

    def update_constant(self,checked):
        pre=self.workspace;row,fixed,value=self.fields['C']
        if checked:
            self._constant_before_lock=value.value();value.setValue(pre.level_controls['baseline'][1].value()-pre.level_controls['offset'][1].value())
        elif hasattr(self,'_constant_before_lock'):value.setValue(self._constant_before_lock)
        fixed.setEnabled(not checked);value.setReadOnly(checked or not fixed.isChecked());value.setEnabled(not checked and fixed.isChecked())
