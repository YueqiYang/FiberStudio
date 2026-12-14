from pathlib import Path
from datetime import datetime
import json
from PyQt5 import QtCore,QtWidgets as W
from .display import ChannelChoices,DraggableChannel,WrappingPushButton,WrappingCheckBox
from .pretreat_export import ordered_channels,select_export,quality_summary


class VerticalChoices(ChannelChoices):
    def dropEvent(self,event):
        key=bytes(event.mimeData().data(DraggableChannel.mime_type)).decode('utf-8')
        widgets=self.channel_widgets();dragged=next((w for w in widgets if w.channel_key==key),None)
        if dragged is None:return
        others=[w for w in widgets if w is not dragged];index=sum(event.pos().y()>w.geometry().center().y() for w in others)
        self.layout().removeWidget(dragged);self.layout().insertWidget(index,dragged);event.acceptProposedAction()
        self.orderChanged.emit([w.channel_key for w in self.channel_widgets()])


class ExportOptions(W.QWidget):
    def __init__(self,workspace):
        super().__init__();self.workspace=workspace;self.custom_order=False;self.orders=[];self.selected={};self.checks={};self.bindings=[]
        layout=W.QVBoxLayout(self)
        self.processed=WrappingCheckBox('Final signal');self.dff=WrappingCheckBox('ΔF/F0 / ΔR/R0');self.z=WrappingCheckBox('Z-score')
        self.dff.setChecked(True);self.z.setChecked(True)
        for box in (self.processed,self.dff,self.z):layout.addWidget(box)
        self.all=WrappingCheckBox();self.all.setChecked(True);layout.addWidget(self.all)
        self.choices=VerticalChoices();self.row=W.QVBoxLayout(self.choices);self.row.setContentsMargins(0,0,0,0);self.choices.orderChanged.connect(self.reorder)
        layout.addWidget(self.choices);self.all.toggled.connect(self.toggle_all)
        self.preview=WrappingPushButton();self.preview.clicked.connect(self.show_preview);layout.addWidget(self.preview)
        self.trials=WrappingPushButton();self.files=WrappingPushButton();layout.addWidget(self.trials);layout.addWidget(self.files)
        self.trials.clicked.connect(lambda:self.handoff('trials'));self.files.clicked.connect(lambda:self.handoff('files'))
        self.translate()
    def tx(self,zh,en):return self.workspace.tx(zh,en)
    def translate(self):
        self.processed.setText(self.tx('最终处理信号','Final processed signal'));self.all.setText(self.tx('导出所有通道（取消后指定通道）','All channels (uncheck to select channels)'))
        self.preview.setText(self.tx('预览导出列与质量摘要','Preview export columns and quality'))
        self.trials.setText(self.tx('将所选结果用于单文件分析','Use selected results in trial analysis'));self.files.setText(self.tx('将所选结果用于多文件分析','Use selected results in multi-file analysis'))
    def refresh(self):
        config=self.workspace.config()
        if not config:return
        names=list(dict.fromkeys(name for record in self.workspace.records for name in ordered_channels(record['config'])))
        if set(names)==set(self.checks) and (self.custom_order or names==self.orders):return
        self.orders=([name for name in self.orders if name in names]+[name for name in names if name not in self.orders]) if self.custom_order else names
        while self.row.count():
            item=self.row.takeAt(0)
            if item.widget():item.widget().hide();item.widget().deleteLater()
        self.checks={}
        for name in self.orders:
            box=DraggableChannel(name,name,self.choices);box.setChecked(self.selected.get(name,True));box.toggled.connect(lambda checked,n=name:self.channel_checked(n,checked))
            self.row.addWidget(box);self.checks[name]=box
        self.row.addStretch();self.enabled()
    def channel_checked(self,name,checked):
        self.selected[name]=checked
        if not checked:
            self.all.blockSignals(True);self.all.setChecked(False);self.all.blockSignals(False)
    def toggle_all(self,checked):
        for box in self.checks.values():box.setChecked(checked)
    def enabled(self,*_):
        if self.all.isChecked():
            for box in self.checks.values():box.setChecked(True)
    def reorder(self,order):self.custom_order=True;self.orders=list(order)
    def options(self):
        self.refresh();metrics=[key for key,box in (('processed',self.processed),('dff',self.dff),('z',self.z)) if box.isChecked()]
        if not metrics:raise ValueError(self.tx('请选择导出数据类型','Select an export data type'))
        return metrics,[name for name in self.orders if self.all.isChecked() or self.checks[name].isChecked()]
    def snapshot(self):return dict(custom_order=self.custom_order,order=self.orders,selected={n:b.isChecked() for n,b in self.checks.items()},all=self.all.isChecked(),metrics=[k for k,b in (('processed',self.processed),('dff',self.dff),('z',self.z)) if b.isChecked()])
    def restore(self,state):
        self.all.blockSignals(True);self.all.setChecked(state.get('all',True));self.all.blockSignals(False)
        self.custom_order=state.get('custom_order',False)
        self.orders=state.get('order',[]);self.selected=state.get('selected',{});self.checks={};self.refresh()
        for key,box in (('processed',self.processed),('dff',self.dff),('z',self.z)):box.setChecked(key in state.get('metrics',['dff','z']))
    def show_preview(self):
        try:
            if self.workspace.channel() and not self.workspace.apply_channel():return
            record=self.workspace.record()
            if not record or record['result'] is None:raise ValueError(self.tx('请先完成处理','Complete processing first'))
            table,_=select_export(record['result'],record['details'],*self.options())
            dialog=W.QDialog(self);dialog.setWindowTitle(self.tx('导出预览','Export preview'));dialog.resize(850,500);layout=W.QVBoxLayout(dialog)
            tabs=W.QTabWidget();layout.addWidget(tabs)
            text=W.QPlainTextEdit();text.setReadOnly(True);text.setPlainText('\n'.join(table.columns));tabs.addTab(text,self.tx('导出列（按顺序）','Export columns (ordered)'))
            from .statistics_ui import CopyTable
            summary=quality_summary(table);fields=['signal','samples','valid','missing','missing_fraction','first_valid_time_s','last_valid_time_s','mean','sd','minimum','maximum','flat']
            quality=CopyTable(len(summary),len(fields));quality.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
            quality.setHorizontalHeaderLabels([self.tx(zh,en) for zh,en in [('信号','Signal'),('点数','Samples'),('有效','Valid'),('缺失','Missing'),('缺失比例','Missing fraction'),('首个有效时间 (s)','First valid time (s)'),('末个有效时间 (s)','Last valid time (s)'),('均值','Mean'),('标准差','SD'),('最小值','Minimum'),('最大值','Maximum'),('恒定信号','Flat signal')]])
            for row,record in enumerate(summary):
                for col,key in enumerate(fields):
                    value=record[key];label='' if value is None else format(value,'.6g') if isinstance(value,float) else str(value)
                    item=W.QTableWidgetItem(label);item.setData(QtCore.Qt.UserRole,label);quality.setItem(row,col,item)
            quality.resizeColumnsToContents();tabs.addTab(quality,self.tx('质量摘要','Quality summary'))
            def copy_all():
                import pandas as pd
                value=text.toPlainText() if tabs.currentIndex()==0 else pd.DataFrame(summary)[fields].to_csv(sep='\t',index=False)
                W.QApplication.clipboard().setText(value)
            button=WrappingPushButton(self.tx('复制当前页全部','Copy current page'));button.clicked.connect(copy_all);layout.addWidget(button);dialog.exec_()
        except Exception as exc:self.workspace.host.message(str(exc))
    def handoff(self,mode):
        try:
            from .pretreat import export_results
            pre=self.workspace
            if pre.channel() and not pre.apply_channel():return
            metrics,channels=self.options()
            # Alignment modes use a single input scale; prefer normalized fluorescence, then Z, then final signal.
            kind=next((key for key in ('dff','z','processed') if key in metrics),None)
            records=[r for i,r in enumerate(pre.records) if (pre.files.item(i) is not None and pre.files.item(i).checkState()==QtCore.Qt.Checked)]
            if mode=='trials':records=[pre.record()]
            if not records or any(r['result'] is None for r in records):raise ValueError(self.tx('请先完成处理','Complete processing first'))
            target=pre.host.analysis_target_project(mode)
            if target is None:return
            destination=pre.host.preference_path.parent/'analysis-inputs'/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
            info={m['file']:m for m in pre.research.metadata()}
            file_information={r['config'].path:info.get(pre.research.file_key(r),{}) for r in records}
            export_results([(r['config'].path,r['result'],r['details']) for r in records],destination,save_records=True,stages=False,metrics=metrics,channels=channels,file_information=file_information)
            target.sources=[];target._analysis_selection=None
            target.import_paths(sorted(destination.glob('*_pretreat.csv')),interactive=False)
        except Exception as exc:self.workspace.host.message(str(exc))
