"""Spectral workbench shared by pretreatment, trial and file modes."""
from pathlib import Path
from itertools import combinations
import copy
import numpy as np
import pandas as pd
from PyQt5 import QtCore as Q, QtWidgets as W
from matplotlib.figure import Figure
from .appearance import FigureCanvasQTAgg
from .display import WrappingPushButton, NoWheelComboBox, PaletteCombo, ClickWheelDoubleSpinBox
from .trace_ui import trace_controls, TraceTable, FrameModel, number
from .core import get_arrays, detect_events, Source
from .plots import heat_colormap, reduce_trace, style_axis
from .line_widths import plot_trace
from .event_display import draw_records
from .figure_export import install_heatmap_export
from . import spectral as sp, spectral_batch as batch


class Worker(Q.QThread):
    def run(self):
        try:
            self.batch=batch.compute(self.jobs,self.options,self.isInterruptionRequested)
            self.tables=batch.tables(self.batch)
            self.snapshot=batch.encode(self.batch)
        except InterruptedError:self.error='已取消 / Cancelled'
        except Exception as exc:self.error=str(exc)
        finally:self.jobs=[]


def choices():
    c=NoWheelComboBox()
    c.setSizeAdjustPolicy(c.AdjustToMinimumContentsLengthWithIcon)
    c.setMinimumContentsLength(6)
    c.currentTextChanged.connect(c.setToolTip)
    return c


def replace(c,items,value=None):
    old=c.currentText() if value is None else value
    c.blockSignals(True)
    c.clear()
    c.addItems(list(items))
    c.setCurrentText(old)
    c.blockSignals(False)
    c.setToolTip(c.currentText())


class SpectralPanel(W.QWidget):
    def __init__(self,bench):
        super().__init__()
        self.bench=bench
        self.host=bench.host
        self.tx=bench.tx
        self.worker=None
        self.pending={}
        self.stored=None
        self.current=None
        self.batch=None
        self.frames={}
        self.labels=[]
        self.built=False
        self.start=None
        self.events=[]
        self.tabs=bench.tabs
        self.tabs.insertTab(self.tabs.indexOf(bench.video),self,'Spectrum')

    def safe(self,fn,*args):
        try:return fn(*args)
        except Exception as exc:self.host.message(str(exc))

    def button(self,zh,en,fn):
        b=WrappingPushButton()
        self.labels.append((b,zh,en))
        b.clicked.connect(lambda *_:self.safe(fn))
        return b

    def build(self):
        self.built=True
        layout=W.QHBoxLayout(self)
        layout.setContentsMargins(2,3,2,2)
        scroll=W.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(220)
        scroll.setMaximumWidth(300)
        layout.addWidget(scroll,1)
        self.toggle=W.QToolButton()
        self.toggle.setArrowType(Q.Qt.LeftArrow)
        self.toggle.setCheckable(True)
        self.toggle.toggled.connect(lambda hide:(scroll.setVisible(not hide),self.toggle.setArrowType(Q.Qt.RightArrow if hide else Q.Qt.LeftArrow)))
        layout.addWidget(self.toggle)
        box=W.QWidget()
        scroll.setWidget(box)
        left=W.QVBoxLayout(box)
        self.form=W.QFormLayout()
        self.form.setRowWrapPolicy(W.QFormLayout.WrapAllRows)
        self.form.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow)
        left.addLayout(self.form)
        left.addStretch()
        self.right=W.QVBoxLayout()
        layout.addLayout(self.right,4)
        self.fields={}
        self.rows={}
        self.menus={}
        def field(k,z,e,widget):
            label=W.QLabel()
            label.setWordWrap(True)
            self.labels.append((label,z,e))
            self.rows[k]=(label,widget)
            self.fields[k]=widget
            self.form.addRow(label,widget)
            return widget
        def select(k,z,e,opts):
            c=field(k,z,e,choices())
            self.menus[k]=opts
            for item in opts:c.addItem(item[-1],item[0])
            return c
        def spin(k,z,e,val,minimum=0,maximum=1e8):
            s=ClickWheelDoubleSpinBox()
            s.setDecimals(6)
            s.setRange(minimum,maximum)
            s.setValue(val)
            field(k,z,e,s)
        self.mode=select('mode','分析类型','Analysis',[('PSD','功率谱','Power spectrum'),('TF','时频分析','Time–frequency'),('Pair','频域关联','Connectivity')])
        self.scope=select('scope','文件范围','Files',[('current','仅当前文件','Current file'),('checked','勾选文件','Checked files'),('all','全部文件','All files')])
        self.channel=field('channel','主信号 A','Signal A',choices())
        self.chart=FigureCanvasQTAgg(Figure(figsize=(6,4),layout="constrained"))
        self.chart.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Ignored)
        trace_controls(self,self)
        self.extra.menu().triggered.disconnect()
        self.labels[-1]=(self.extra,'附加分析通道…','Additional signals…')
        self.compare=select('compare','对照方式','Reference',[('none','独立分析','Independent'),('interval','同通道对照区间','Reference interval'),('channel','同文件对照通道','Reference channel'),('animal','按动物 ID 配对','Pair by animal ID')])
        self.other=field('other','通道 B','Signal B',choices())
        self.control=field('control','对照条件','Reference condition',choices())
        self.condition=field('condition','本文件条件（频谱分组）','File condition (spectra)',W.QLineEdit())
        self.condition.editingFinished.connect(self.change_condition)
        self.reference=field('reference','对照起止时间 (s)','Reference start,end (s)',W.QLineEdit())
        self.reference.setPlaceholderText('0,100')
        self.intervals=field('intervals','分析区间 (s) · 留空为全程','Intervals (s) · blank for full trace',W.QPlainTextEdit())
        self.intervals.setPlaceholderText('0,120,A\n120,240,B')
        self.intervals.setFixedHeight(91)
        self.intervals.textChanged.connect(self.remember_range)
        self.drag=self.button('拖选添加 · Ctrl + 拖动','Select interval · Ctrl + drag',self.arm)
        self.drag.setCheckable(True)
        self.form.addRow(self.drag)
        self.form.addRow(self.button('删除所在行区间','Delete interval at caret',self.delete_row))
        self.apply=self.button('应用区间到…','Apply intervals to…',lambda:None)
        menu=W.QMenu(self.apply)
        self.apply.setMenu(menu)
        menu.setStyleSheet('QMenu::item:selected {background:#15594D;color:white;}')
        for key,zh,en in [('current','当前文件所选通道','Selected channels in current file'),
                          ('current_all','当前文件全部通道','All channels in current file'),
                          ('checked','勾选文件所选通道','Selected channels in checked files'),
                          ('checked_all','勾选文件全部通道','All channels in checked files')]:
            a=menu.addAction(en)
            self.labels.append((a,zh,en))
            a.triggered.connect(lambda _,k=key:self.safe(self.apply_ranges,k))
        self.form.addRow(self.apply)
        self.method=field('method','方法','Method',choices())
        spin('low','最低频率 (Hz)','Minimum (Hz)',.01)
        spin('high','最高频率 (Hz)','Maximum (Hz)',10)
        spin('window','窗长 (s)','Window (s)',100,.000001)
        spin('overlap','重叠 (%)','Overlap (%)',50,0,95)
        select('taper','窗函数','Window function',[(k,k,k) for k in ('hann','hamming','blackman','boxcar')])
        select('detrend','去趋势','Detrend',[('constant','去均值','Remove mean'),('linear','线性','Linear'),('none','无','None')])
        spin('nw','时间带宽积 NW','Time-bandwidth NW',3,1,10)
        spin('cycles','Morlet 周期数','Morlet cycles',6,3,30)
        scales=W.QSpinBox()
        scales.setRange(8,256)
        scales.setValue(64)
        field('scales','对数频点数','Log frequency bins',scales)
        spin('hop','小波时间步长 (s)','Wavelet step (s)',.2,.000001)
        spin('phase_cutoff','显示相位的最低相干性','Phase display threshold',0,0,1)
        self.norm=select('norm','功率归一化','Power normalization',[('none','无','None'),('max','各自最大值','Individual maximum'),('reference','共同对照最大值','Reference maximum'),('frequency','指定频率处功率','Power at frequency'),('total','所选范围总功率','Total in range')])
        spin('anchor','参考频率 (Hz)','Reference (Hz)',.01)
        self.base=select('base','逐频率基线校正','Baseline by frequency',[('none','无','None'),('difference','差值','Difference'),('ratio','比值','Ratio'),('percent','变化百分比','Percent change'),('dB','dB','dB'),('z','Z-score','Z-score')])
        spin('b0','基线开始 (s)','Baseline start (s)',0,-1e8)
        spin('b1','基线结束 (s)','Baseline end (s)',60,-1e8)
        bands=field('bands','频段 (Hz) · 起点,终点,名称','Bands (Hz) · low,high,name',W.QPlainTextEdit('0.02,1'))
        bands.setFixedHeight(90)
        self.form.addRow(self.button('保存本页设置到项目','Keep settings in project',self.save_settings))
        self.result_box=choices()
        self.right.insertWidget(0,self.result_box)
        self.split=W.QSplitter(Q.Qt.Vertical)
        self.split.setChildrenCollapsible(False)
        self.right.removeWidget(self.area)
        self.split.addWidget(self.area)
        self.right.addWidget(self.split,1)
        self.note=W.QLabel()
        self.note.setWordWrap(True)
        self.note.setMaximumHeight(90)
        self.right.addWidget(self.note)
        self.table=TraceTable()
        self.table.setSelectionBehavior(W.QAbstractItemView.SelectRows)
        self.table.setMinimumHeight(85)
        self.split.addWidget(self.table)
        self.split.setSizes([530,120])
        self.split.setStretchFactor(0,1)
        self.split.setStretchFactor(1,0)
        self.table_box=choices()
        self.right.addWidget(self.table_box)
        self.palette=PaletteCombo()
        field('palette','热图色板','Palette',self.palette)
        self.palette.setCurrentIndex(self.palette.findData('viridis'))
        self.auto=W.QCheckBox()
        self.auto.setChecked(True)
        field('auto','自动色阶','Auto color scale',self.auto)
        spin('vmin','色阶下限','Color minimum',0,-1e8)
        spin('vmax','色阶上限','Color maximum',1,-1e8)
        self.layout_mode=select('panels','图表布局','Plot layout',[('auto','自动排列','Automatic'),('stack','上下排列','Stacked'),('1','仅第一图','First plot'),('2','仅第二图','Second plot'),('3','仅第三图','Third plot')])
        self.layout_mode.activated.connect(lambda *_:self.safe(self.plot))
        self.log_axis=W.QCheckBox()
        self.log_axis.setChecked(True)
        field('log','对数频率轴','Log frequency axis',self.log_axis)
        self.sem=W.QCheckBox()
        self.sem.setChecked(True)
        field('sem','显示 SEM','Show SEM',self.sem)
        self.individual=W.QCheckBox()
        field('individual','显示个体曲线','Individual curves',self.individual)
        smooth=W.QSpinBox()
        smooth.setRange(1,501)
        field('smooth','曲线显示平滑（频点数）','Display smoothing (bins)',smooth)
        self.form.addRow(self.button('更新图像','Redraw',self.plot))
        self.form.addRow(self.button('复制选中行','Copy selected rows',self.table.copy_data))
        self.form.addRow(self.button('复制全部（含表头）','Copy with headers',lambda:self.table.copy_data(True)))
        self.form.addRow(self.button('保存当前表格 CSV','Save current CSV',self.table.save_csv))
        self.create=self.button('频段功率 → 新分析窗口','Band power → new analysis',self.new_project)
        self.form.addRow(self.create)
        self.run=self.button('计算频谱','Calculate spectra',self.calculate)
        self.right.insertWidget(0,self.run)
        self.mode.currentIndexChanged.connect(self.controls)
        for c in (self.compare,self.method,self.norm,self.base):c.currentIndexChanged.connect(self.controls)
        self.auto.toggled.connect(self.controls)
        self.channel.activated.connect(lambda *_:self.safe(self.switch_channel))
        self.result_box.activated.connect(lambda *_:self.safe(self.plot))
        self.table_box.currentTextChanged.connect(self.show_table)
        self.chart.mpl_connect('button_press_event',self.press)
        self.chart.mpl_connect('button_release_event',lambda e:self.safe(self.release,e))
        self.chart.mpl_connect('motion_notify_event',self.hover)
        install_heatmap_export(self.toolbar,self,self.chart.figure,lambda:self.frames,self.tx,'Spectrum')
        self.chart._fiber_popup_heat_controls=lambda:(self.palette,self.auto,self.fields['vmin'],self.fields['vmax'])
        self.controls()
        self.translate()

    def translate(self):
        self.tabs.setTabText(self.tabs.indexOf(self),self.tx('频谱分析','Spectrum'))
        if not self.built:return
        for w,z,e in self.labels:w.setText(self.tx(z,e))
        for key,items in self.menus.items():
            for i,(_,z,e) in enumerate(items):self.fields[key].setItemText(i,self.tx(z,e))
        self.palette.translate_labels(self.host.lang)
        self.controls()

    def controls(self,*_):
        mode=self.mode.currentData()
        replace(self.method,{'PSD':['Welch','FFT','Multitaper'],'TF':['STFT','CWT'],'Pair':['Coherence / CSD','WTC']}[mode])
        method=self.method.currentText()
        wave=method in ('CWT','WTC')
        cmp=self.compare.currentData() if mode=='PSD' else None
        active=dict(phase_cutoff=mode=='Pair' and not wave,compare=mode=='PSD',other=mode=='Pair' or cmp=='channel',control=cmp=='animal',
                    reference=cmp=='interval',window=not wave and method!='FFT',overlap=not wave and method!='FFT',
                    taper=not wave and method!='Multitaper',nw=method=='Multitaper',
                    norm=mode=='PSD',anchor=mode=='PSD' and self.norm.currentData()=='frequency',base=mode=='TF')
        active.update(dict.fromkeys(['cycles','scales','hop'],wave))
        active.update(dict.fromkeys(['b0','b1'],mode=='TF' and self.base.currentData()!='none'))
        active.update(dict.fromkeys(['palette','auto','vmin','vmax'],mode in ('TF','Pair')))
        for k,visible in active.items():
            for w in self.rows[k]:w.setVisible(visible)
        for k in ['vmin','vmax']:self.fields[k].setEnabled(not self.auto.isChecked())

    def index(self):
        return self.bench.o.current if self.bench.pre else self.bench.o.current_index

    def scope_indices(self,key):
        if key.startswith('current'):return [self.index()]
        files=self.bench.files
        return [i for i in range(files.count()) if key=='all' or files.item(i).checkState()==Q.Qt.Checked]

    def identity(self,i):
        c=self.bench.config(i)
        if self.bench.pre:
            research=self.bench.o.research
            key=research.file_key(self.bench.o.records[i])
            meta=next((m for m in research.metadata() if m['file']==key),research.saved_metadata.get(key,{}))
        else:
            meta=dict(c.frame.attrs.get('file_identity',{}),animal=c.animal)
        if c.import_options.get('spectral_condition'):
            meta=dict(meta,condition=c.import_options['spectral_condition'])
        return {k:str(meta.get(k) or '').strip() for k in ('animal','session','condition')}

    def change_condition(self):
        if self.current and self.current is self.bench.config():
            self.current.import_options['spectral_condition']=self.condition.text().strip()
            replace(self.control,sorted({self.identity(i)['condition'] for i in self.scope_indices('all')} - {''}))

    def data(self,i):
        c=self.bench.config(i)
        signals={}
        if self.bench.pre:
            from .pretreat import arrays
            from .multi_preview import SUFFIXES
            r=self.bench.o.records[i]
            frame=r['frame']
            t,ev=arrays(frame,c)
            for ch in c.channels:
                if not ch.derived_from and ch.name in frame:signals[ch.name]=(t,frame[ch.name])
            for stage,prefix in [('base_result',''),('result','Curve · ')]:
                df=r.get(stage)
                if df is None or 'Time(s)' not in df:continue
                for col in df:
                    if any(str(col).endswith(s) for s in SUFFIXES.values()):
                        signals[prefix+col]=(df['Time(s)'].to_numpy(float),df[col])
        else:
            t,ev=get_arrays(c,self.host.time_unit.currentText())
            signals={k:(t,c.frame[k]) for k in c.signals if k in c.frame}
        return signals,detect_events(t,ev)

    def selected(self):
        return list(dict.fromkeys([self.channel.currentText()]+[a.text() for a in self.extra.menu().actions() if a.isChecked()]))

    def refresh(self):
        if self.tabs.currentWidget()!=self:return
        if not self.built:self.build()
        self.current=self.bench.config()
        self.inputs,self.events=self.data(self.index()) if self.current else ({},[])
        replace(self.channel,self.inputs)
        replace(self.other,self.inputs)
        identities=[self.identity(i) for i in self.scope_indices('all')]
        replace(self.control,sorted({m['condition'] for m in identities if m['condition']}))
        extra=self.extra.menu()
        old=[a.text() for a in extra.actions() if a.isChecked()]
        extra.clear()
        for key in self.inputs:
            a=extra.addAction(key)
            a.setCheckable(True)
            a.setChecked(key in old)
        if self.pending:
            for k,val in self.pending.items():
                if k not in self.fields or k in ('intervals','condition'):continue
                w=self.fields[k]
                if isinstance(w,W.QComboBox):
                    if w.findData(val)>=0:w.setCurrentIndex(w.findData(val))
                    else:w.setCurrentText(str(val))
                elif isinstance(w,W.QPlainTextEdit):w.setPlainText(val)
                elif isinstance(w,W.QLineEdit):w.setText(val)
                elif isinstance(w,W.QCheckBox):w.setChecked(val)
                else:w.setValue(val)
            for a in extra.actions():a.setChecked(a.text() in self.pending.get('extra',[]))
            self.pending={}
        if self.stored and self.batch is None:
            self.batch=batch.decode(self.stored)
            self.frames=batch.tables(self.batch)
        self.condition.setText(self.identity(self.index())["condition"] if self.current else "")
        self.switch_channel()

    def switch_channel(self):
        k=self.channel.currentText()
        if self.other.currentText()==k and self.other.count()>1:self.other.setCurrentIndex((self.channel.currentIndex()+1)%self.other.count())
        self.intervals.setPlainText(self.ranges_for(self.index(),k) if self.current else '')
        self.show_results(False)

    def remember_range(self):
        if self.current and self.current is self.bench.config() and self.channel.currentText():
            text=self.intervals.toPlainText()
            try:sp.ranges(text)
            except ValueError:return
            if text!=self.ranges_for(self.index(),self.channel.currentText()):
                self.set_ranges(self.index(),self.channel.currentText(),text)

    def ranges_for(self,i,k):
        return self.bench.config(i).import_options.get('spectral_ranges',{}).get(k,'')

    def set_ranges(self,i,k,text):
        opts=self.bench.config(i).import_options
        opts.setdefault('spectral_ranges',{})[k]=text

    def settings(self):
        values={}
        for key,w in self.fields.items():
            if isinstance(w,W.QComboBox):v=w.currentData() or w.currentText()
            elif isinstance(w,W.QPlainTextEdit):v=w.toPlainText()
            elif isinstance(w,W.QLineEdit):v=w.text()
            elif isinstance(w,W.QCheckBox):v=w.isChecked()
            else:v=w.value()
            values[key]=v
        values['extra']=self.selected()[1:]
        return values

    def save_settings(self):
        if not self.current:return
        text=self.intervals.toPlainText()
        sp.ranges(text)
        self.set_ranges(self.index(),self.channel.currentText(),text)
        self.message(self.tx('设置已记录，保存项目后保留。','Settings recorded. Save project to keep them.'))

    def message(self,s):
        self.note.setText(s)
        self.note.setToolTip(s)

    def apply_ranges(self,key):
        text=self.intervals.toPlainText()
        sp.ranges(text)
        indices=self.scope_indices(key)
        targets=[]
        for i in indices:
            available=self.data(i)[0]
            for k in available:
                if key.endswith('_all') or k in self.selected():targets.append((i,k))
        for i,k in targets:self.set_ranges(i,k,text)
        self.message(self.tx('已应用区间，通道数 ','Updated intervals for signals: ')+str(len(targets)))

    def arm(self):
        self.result_box.setCurrentIndex(0)
        self.plot()

    def delete_row(self):
        c=self.intervals.textCursor()
        lines=self.intervals.toPlainText().split('\n')
        del lines[c.blockNumber()]
        self.intervals.setPlainText('\n'.join(lines))
        self.arm()

    def press(self,e):
        self.start=None
        if e.button==1 and e.inaxes is getattr(self,'raw_ax',None) and e.xdata is not None and not self.toolbar.mode:
            if self.drag.isChecked() or 'control' in str(e.key) or W.QApplication.keyboardModifiers()&Q.Qt.ControlModifier:
                self.start=e.xdata

    def release(self,e):
        x,self.start=self.start,None
        if x is None or e.inaxes is not self.raw_ax or e.xdata is None or abs(x-e.xdata)<1e-8:return
        a,b=sorted((x,e.xdata))
        text=self.intervals.toPlainText()
        rows=sp.ranges(text)
        overlap=[r for r in rows if a<r[2] and r[1]<b]
        if overlap:
            box=W.QMessageBox(self)
            box.setText(self.tx('区间重叠，请选择操作','Overlapping intervals'))
            merge=box.addButton(self.tx('合并','Merge'),box.AcceptRole)
            overwrite=box.addButton(self.tx('覆盖','Replace'),box.ActionRole)
            box.addButton(box.Cancel)
            box.exec_()
            if box.clickedButton() not in (merge,overwrite):return
            if box.clickedButton()==merge:
                a=min([a]+[r[1] for r in overlap])
                b=max([b]+[r[2] for r in overlap])
            rows=[r for r in rows if r not in overlap]
        name=next(str(i) for i in range(1,len(rows)+2) if str(i) not in [r[0] for r in rows])
        rows.append((name,a,b))
        self.intervals.setPlainText('\n'.join(f'{a:.8f},{b:.8f},{k}' for k,a,b in rows))
        self.save_settings()
        self.plot()


    def make_jobs(self,o):
        indices=self.scope_indices(o['scope'])
        cache={}
        def data(i):
            if i not in cache:cache[i]=self.data(i)
            return cache[i]
        from functools import lru_cache
        @lru_cache(None)
        def fetch(i,k):
            t,y=data(i)[0][k]
            return np.array(t,float),pd.to_numeric(y,errors='coerce').to_numpy(float,copy=True)
        compare=o['compare'] if o['mode']=='PSD' else 'none'
        identities={i:self.identity(i) for i in self.scope_indices('all')}
        if compare=='animal' and not o['control']:
            raise ValueError('请指定对照条件 / Set a reference condition')
        if compare=='interval':
            ref=sp.ranges(o['reference'])
            if len(ref)!=1:raise ValueError('请设置一个对照区间 / Set one reference interval')
        jobs=[]
        for i in indices:
            c=self.bench.config(i)
            identity=identities[i]
            if compare=='animal' and identity['condition']==o['control']:continue
            pairs=[(k,o['other']) for k in self.selected()]
            if o['mode']=='Pair':
                keys=list(dict.fromkeys([o['channel'],o['other']]+o['extra']))
                pairs=list(combinations(keys,2))
                if not pairs:raise ValueError('请选择两个不同通道 / Select distinct signals')
            for k,other in pairs:
                text=self.ranges_for(i,o['channel'] if o['mode']=='Pair' else k)
                windows=sp.ranges(text) or [('Full',None,None)]
                for name,lo,hi in windows:
                    bounds=None if lo is None else (lo,hi)
                    meta=dict(**identity,file=Path(c.path).name,source=str(c.path),channel=k,
                              interval=name,start_s=lo,end_s=hi,reference_source='',file_no=i+1)
                    job=dict(meta=meta,bounds=bounds)
                    jobs.append(job)
                    try:
                        t,x=job['data']=fetch(i,k)
                        if not len(t):raise ValueError('无采样点 / No samples')
                        if bounds is None:meta.update(start_s=float(t[0]),end_s=float(t[-1]))
                        job['events']=data(i)[1]
                        if k.startswith('Curve · '):
                            job['warning']='曲线加工可能影响高频 / Processed curve may attenuate high frequencies'
                        if o['mode']=='Pair' or compare=='channel':
                            if other==k:raise ValueError('请选择两个不同通道 / Select distinct signals')
                            tb,y=fetch(i,other)
                            meta['reference_source']=other
                            if o['mode']=='Pair':
                                if len(t)!=len(tb) or not np.allclose(t,tb,rtol=0,atol=1e-7):
                                    raise ValueError('两个通道时间轴不一致 / Time axes must match')
                                job['pair']=y
                                meta.update(signal_A=k,signal_B=other,channel=k+' → '+other)
                            else:job['ref']=(tb,y,bounds)
                        elif compare=='interval':
                            job['ref']=(t,x,ref[0][1:])
                            meta['reference_source']=o['reference']
                        elif compare=='animal':
                            matches=[j for j,d in identities.items() if d['animal']==identity['animal']
                                     and d['condition']==o['control'] and identity['animal']]
                            if not identity['condition'] or len(matches)!=1:
                                raise ValueError('缺少条件、动物 ID 或无唯一匹配对照 / Missing condition or no unique animal match')
                            j=matches[0]
                            job['ref']=(*fetch(j,k),bounds)
                            meta['reference_source']=str(self.bench.config(j).path)
                    except KeyError as e:job['error']='缺少通道 / Missing channel '+str(e)
                    except ValueError as e:job['error']=str(e)
        return jobs

    def calculate(self):
        if self.worker is not None:
            self.worker.requestInterruption()
            self.run.setEnabled(False)
            return
        if not self.current or self.current is not self.bench.config() or not self.inputs:
            raise ValueError('请先选择数据和通道 / Select a file and signal')
        self.save_settings()
        o=self.settings()
        o['baseline']=[o['b0'],o['b1']]
        jobs=self.make_jobs(o)
        if not jobs:raise ValueError('请选择实验文件 / Select experimental files')
        worker=self.worker=Worker(self)
        worker.jobs=jobs
        worker.options=o
        worker.error=None
        worker.finished.connect(self.complete)
        self.run.setText(self.tx('取消计算','Cancel calculation'))
        self.message(self.tx('计算中…','Calculating…'))
        worker.start()

    def complete(self):
        worker,self.worker=self.worker,None
        worker.deleteLater()
        self.run.setEnabled(True)
        self.run.setText(self.tx('计算频谱','Calculate spectra'))
        if worker.error:
            self.message((self.tx("仍显示上次结果 · ","Previous results shown · ") if self.batch else "")+worker.error)
            self.bench.log('spectrum',worker.options,error=worker.error)
            return
        self.batch=worker.batch
        self.frames=worker.tables
        self.stored=worker.snapshot
        self.bench.log('spectrum',worker.options,result=dict(count=len(self.batch['results']),skipped=len(self.batch['issues'])))
        self.safe(self.show_results,True)

    def snapshot(self):
        return dict(settings=self.settings() if self.built else self.pending,computed=self.stored)

    def restore(self,state):
        self.stored=state.get('computed')
        self.pending=state.get('settings',{})
        self.batch=None
        self.frames={}
        self.safe(self.refresh)

    def show_results(self,computed):
        self.views=[('input',None)]
        labels=[self.tx('输入信号 · Ctrl 拖选区间','Input · Ctrl-drag intervals')]
        if self.batch:
            if self.batch['options']['mode']=='PSD':
                labels.append(self.tx('分组均值与频段统计','Group means and band statistics'))
                self.views.append(('group',None))
            for key,frame in self.frames.items():
                if key.startswith('coherence_'):
                    labels.append(self.tx('相干性矩阵 · ','Coherence matrix · ')+key[10:])
                    self.views.append(('matrix',key))
            for i,r in enumerate(self.batch['results']):
                m=r['meta']
                labels.append(f"{i+1} · {m['animal']} · {m['file']} · {m['channel']} · {m['interval']}")
                self.views.append(('result',r))
        replace(self.result_box,labels,labels[1 if computed and len(labels)>1 else 0])
        replace(self.table_box,self.frames,'stats' if 'stats' in self.frames else 'QC')
        self.show_table()
        self.plot()

    def show_table(self,*_):
        model=self.table.model()
        self.table.setModel(FrameModel(self.frames.get(self.table_box.currentText(),pd.DataFrame()),self.table))
        if model:model.deleteLater()

    def plot(self):
        if not hasattr(self,'views'):return
        kind,r=self.views[self.result_box.currentIndex()]
        fig=self.chart.figure
        for old_ax in fig.axes:
            if old_ax.get_xscale()=='log':old_ax.set_xscale('linear')
            if old_ax.get_yscale()=='log':old_ax.set_yscale('linear')
        fig.clear()
        self.raw_ax=None
        self.heat_ax=None
        self.create.setEnabled(False)
        self.chart.setMinimumHeight(250)
        if kind=='input':
            k=self.channel.currentText()
            if k not in self.inputs:
                self.message(self.tx('请先导入数据','Import data first'))
                self.chart.draw_idle()
                return
            ax=self.raw_ax=fig.subplots()
            t,y=self.inputs[k]
            plot_trace(ax,*reduce_trace(t,np.asarray(y,float)),color='#178474',lw=.85,label=k)
            style_axis(ax)
            draw_records([ax],self.events)
            ax.set(xlabel='Time (s)',ylabel=k.split(' | ')[-1])
            for name,a,b in sp.ranges(self.intervals.toPlainText()):
                ax.axvspan(a,b,color='#269670',alpha=.16)
                ax.text((a+b)/2,.1,name,transform=ax.get_xaxis_transform(),ha='center',clip_on=True)
            if len(t)>1:
                fs=1/np.median(np.diff(t))
                self.message(f'{k}   ·   Fs {fs:.5g} Hz   ·   Nyquist {fs/2:.5g} Hz')
        else:
            o=self.batch['options']
            if kind=='matrix':
                frame=self.frames[r]
                ax=fig.subplots()
                n=len(frame)
                im=ax.imshow(frame.to_numpy(),cmap=heat_colormap(self.palette.currentData()),vmin=0,vmax=1)
                ax._fiber_corr_labels=list(frame.columns)
                names=[str(k)[:18] if n<=6 else str(i+1) for i,k in enumerate(frame.columns)]
                ax.set_xticks(range(n),names,rotation=36,ha='right',fontsize=8)
                ax.set_yticks(range(n),names,fontsize=8)
                fig.colorbar(im,ax=ax,label='Coherence')
                self.table_box.setCurrentText(r)
                r=None
            elif kind=='group':
                self.group_plot()
            elif r['maps']:
                self.map_plot(r,o)
                self.create.setEnabled(o['method']!='WTC' and any(len(d.columns)>1 for d in r['traces']))
            else:
                self.power_plot(r,o)
            plots=[ax for ax in fig.axes if not hasattr(ax,'_colorbar')]
            chosen=self.layout_mode.currentData()
            if kind!='matrix' and chosen in ('1','2','3') and int(chosen)<=len(plots):
                target=plots[int(chosen)-1]
                for ax in plots:
                    if ax is not target:ax.remove()
                target.set_subplotspec(fig.add_gridspec(1,1)[0])
                target.tick_params(labelbottom=True)
                if r and r['maps']:
                    if target is not self.heat_ax:
                        for ax in list(fig.axes):
                            if ax is not target:ax.remove()
                    target.set_xlabel('Time (s)')
                elif not target.get_xlabel() and not target.get_ylabel().endswith('AUC'):
                    target.set_xlabel('Frequency (Hz)')
                self.chart.setMinimumHeight(250)
            qc=self.frames['QC']
            n=len(self.batch['issues'])
            msg=f"{o['method']}   ·   "+self.tx('结果','Results')+f" {len(self.batch['results'])}   ·   "+self.tx('跳过','Skipped')+f' {n}'
            if r:msg+=f"   ·   {r['qc']['QC']}"
            elif (qc.QC!='OK').any():msg+=self.tx('   ·   请查看 QC 表','   ·   See QC table')
            self.message(msg)
        frequency=kind!='input' and not (r and r['maps'])
        for ax in fig.axes:
            if kind!='matrix' and not hasattr(ax,'_colorbar') and (not frequency or not ax.get_ylabel().endswith('AUC')):
                ax._fiber_time_axis=True
        keys=[kind+str(i) for i,ax in enumerate(self.chart.cursors.axes())]
        self.chart.cursors.set_context(str(self.current.path if self.current else '')+':spectrum:'+self.result_box.currentText(),unit="Hz" if frequency else "s",time_view=not frequency,axis_keys=keys)
        self.chart.draw_idle()

    def line(self,ax,f,v,label,color,sem=None):
        bins=self.fields['smooth'].value()
        def avg(y):return pd.Series(y).rolling(bins,center=True,min_periods=1).mean().to_numpy() if bins>1 else np.asarray(y)
        y=avg(v)
        plot_trace(ax,f,y,lw=1.5,label=label,color=color)
        if self.sem.isChecked() and sem is not None:
            err=avg(sem)
            ax.fill_between(f,y-err,y+err,alpha=.18,color=color)

    def finish_axes(self,axes):
        for ax in axes:
            style_axis(ax)
            if self.log_axis.isChecked():ax.set_xscale('log')
            if len(ax.lines)>1:ax.legend(fontsize=8,loc='upper right').set_in_layout(False)
        axes[-1].set_xlabel('Frequency (Hz)')

    def power_plot(self,r,o):
        df=r['spectrum']
        keys=[['coherence'],['CSD_abs'],['phase_deg']] if o['mode']=='Pair' else (
            [['power','reference'],['diff']] if 'diff' in df else [['power']])
        wide=self.layout_mode.currentData()=='auto' and self.area.width()>=len(keys)*245
        self.chart.setMinimumHeight(263 if wide else 222*len(keys))
        axes=self.chart.figure.subplots(1,len(keys),squeeze=False)[0] if wide else self.chart.figure.subplots(len(keys),1,sharex=True,squeeze=False)[:,0]
        for ax,series in zip(axes,keys):
            for key,color in zip(series,['#158774','#db7144']):
                if key=='phase_deg':
                    y=df[key].where(df.coherence>=self.fields['phase_cutoff'].value())
                    ax.plot(df.Hz,y,marker='.',markersize=3,linestyle='none',color=color,label='A − B')
                else:self.line(ax,df.Hz,df[key],key,color)
            ax.set_ylabel(dict(coherence='Coherence',CSD_abs='|CSD|',phase_deg='Phase A−B (°)',diff='Δ power',power='PSD' if o['norm']=='none' else 'Power')[series[0]])
            if 'coherence' in series:ax.set_ylim(0,1.02)
            if 'phase_deg' in series:ax.set_ylim(-180,180)
        self.finish_axes(axes)
        if wide:
            for ax in axes:ax.set_xlabel("Frequency (Hz)")

    def group_plot(self):
        if 'group' not in self.frames:raise ValueError('无公共频段 / No shared frequencies')
        import matplotlib as mpl
        from matplotlib.ticker import MaxNLocator
        df=self.frames['group']
        diff='diff' in df.metric.values
        bars='animals' in self.frames
        count=1+int(diff)+int(bars)
        wide=self.layout_mode.currentData()=='auto' and self.area.width()>=count*245
        self.chart.setMinimumHeight(285 if wide else 244*count)
        axes=self.chart.figure.subplots(1,count,squeeze=False,gridspec_kw={'width_ratios':[1]*(count-1)+[.76 if bars else 1]})[0] if wide else self.chart.figure.subplots(count,1,squeeze=False)[:,0]
        colors=mpl.colormaps['tab10'].colors
        for i,((cond,k,name),g) in enumerate(df.groupby(['condition','channel','interval'])):
            label=' · '.join([cond,k.split(' | ')[0],name]).strip(' ·')
            for metric in ('power','reference','diff'):
                part=g[g.metric==metric]
                if part.empty:continue
                ax=axes[int(metric=='diff')]
                color=colors[i%10] if metric!='reference' else '#999999'
                if self.individual.isChecked():
                    for r in self.batch['results']:
                        m=r['meta']
                        if (m['condition'],m['channel'],m['interval'])==(cond,k,name):
                            ax.plot(r['spectrum'].Hz,r['spectrum'][metric],lw=.6,color=color,alpha=.28)
                self.line(ax,part.Hz,part['mean'],label[:32]+(' · Ref' if metric=='reference' else ''),color,part.SEM)
        axes[0].set_ylabel('Power')
        if diff:axes[1].set_ylabel('Δ power')
        self.finish_axes(axes[:1+int(diff)])
        axes[0].set_xlabel('Frequency (Hz)')
        if bars:
            ax=axes[-1]
            d=self.frames['animals']
            d=d[d.metric==('diff' if diff else 'power')]
            ax._spectrum_bars=d.to_dict('records')
            labels=[]
            for i,(keys,g) in enumerate(d.groupby(['condition','channel','interval','band'])):
                s=g.AUC
                ax.bar(i,s.mean(),color=colors[i%10],alpha=.75,yerr=s.sem() if len(s)>1 else None,capsize=3)
                ax.scatter(i+np.linspace(-.1,.1,len(s)) if len(s)>1 else [i],s,s=24,facecolor='white',edgecolor='#37475a',zorder=4)
                labels.append(str(keys[-1]) if len(d.groupby(['condition','channel','interval']))==1 else ' · '.join(str(k)[:9] for k in keys if k))
            if len(labels)>5:labels=[str(i+1) for i in range(len(labels))]
            ax.set_xticks(range(len(labels)),labels,fontsize=8,rotation=18,ha='right')
            ax.set_ylabel('Δ AUC' if diff else 'Band AUC')
            style_axis(ax)

    def map_plot(self,r,o):
        fig=self.chart.figure
        self.chart.setMinimumHeight(405)
        top,ax,bottom=fig.subplots(3,1,sharex=True,gridspec_kw={'height_ratios':[1,2,1]})
        self.heat_ax=ax
        self.map_result=r
        f=r['spectrum'].Hz.to_numpy()
        for t,y in r.get('inputs',[]):
            plot_trace(top,*reduce_trace(np.asarray(t),np.asarray(y)),lw=.85)
        if not top.lines:top.set_visible(False)
        else:
            top.set_ylabel('Input')
            style_axis(top)
        minimum,maximum=[self.fields[k].value() for k in ('vmin','vmax')]
        if self.auto.isChecked():
            valid=[m for _,m in r['maps'] if np.isfinite(m).any()]
            minimum=min(np.nanmin(m) for m in valid)
            maximum=max(np.nanmax(m) for m in valid)
            if o['method']=='WTC':minimum,maximum=0,1
            self.fields['vmin'].setValue(minimum)
            self.fields['vmax'].setValue(maximum)
        elif minimum>=maximum:raise ValueError('Min < Max')
        def edges(t,step):
            a=(t[1:]+t[:-1])/2
            return np.r_[t[0]-step/2,a,t[-1]+step/2]
        if self.log_axis.isChecked():
            ax.set_yscale('log')
            log=np.log(f)
            freq=np.exp(np.r_[log[0]-(log[1]-log[0])/2,(log[1:]+log[:-1])/2,log[-1]+(log[-1]-log[-2])/2])
        else:freq=edges(f,f[1]-f[0])
        for (t,m),trace in zip(r['maps'],r['traces']):
            mesh=ax.pcolormesh(edges(t,r['qc']['step_s']),freq,m,cmap=heat_colormap(self.palette.currentData()),
                               vmin=minimum,vmax=maximum,rasterized=True)
            mesh._spectrum_grid=(t,f)
            for col in trace.columns[1:]:
                plot_trace(bottom,t,trace[col],lw=1.1,label=col)
        fig.colorbar(mesh,ax=ax,label='Coherence' if o['method']=='WTC' else o['base'] if o['base']!='none' else 'Power / Hz')
        ax.set_ylabel('Frequency (Hz)')
        bottom.set(xlabel='Time (s)',ylabel='Coherence' if o['method']=='WTC' else 'Band AUC')
        if bottom.lines:bottom.legend(fontsize=8).set_in_layout(False)
        style_axis(bottom)
        if r.get('events'):draw_records([top,ax,bottom],r['events'])

    def hover(self,e):
        if e.inaxes is None or e.inaxes is not self.heat_ax or e.xdata is None or e.ydata is None:return
        r=self.map_result
        f=r['spectrum'].Hz.to_numpy()
        for t,m in r['maps']:
            j=np.argmin(abs(t-e.xdata))
            if abs(t[j]-e.xdata)>r['qc']['step_s']/2:continue
            i=np.argmin(abs(f-e.ydata))
            self.message(f"{t[j]:.4g} s   ·   {f[i]:.5g} Hz   ·   {m[i,j]:.6g}")
            return

    def new_project(self):
        kind,r=self.views[self.result_box.currentIndex()]
        if kind!='result' or not r['traces']:return
        m=r['meta']
        frame=pd.concat(r['traces'],ignore_index=True).rename(columns={'time_s':'Time(s)'})
        cols=list(frame.columns[1:])
        frame['Events']=0
        frame.attrs.update(event_overrides=copy.deepcopy(r.get('events',[])),file_identity=dict(m),
                           spectral_settings=self.batch['options'])
        if len(frame)<2:raise ValueError('至少需要两个时间窗 / At least two time bins required')
        project=self.host.new_project('trials')
        if project is None:return
        project.sources=[Source(Path(m['file']).stem+'_band_power.csv',frame,'Time(s)','Events',cols,animal=m['animal'])]
        project.time_unit.setCurrentText('s')
        project.input_kind.setCurrentIndex(project.input_kind.findData('power'))
        project.calc_z.setChecked(False)
        project.step.setValue(r['qc']['step_s'])
        project.refresh_files()
        project.log.add('analysis','spectrum',dict(files=[m['source']],parameters=self.batch['options']))

