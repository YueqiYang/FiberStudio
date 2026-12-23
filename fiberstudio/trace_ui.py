"""File-scoped trace workbench. Video paths and sync anchors travel with source metadata."""
from pathlib import Path
import time
from functools import partial
from .line_widths import plot_trace
import numpy as np
import pandas as pd
from .adaptive import AutoView
from PyQt5 import QtCore as Q, QtGui as G, QtWidgets as W
from .appearance import FigureCanvasQTAgg
from matplotlib.figure import Figure
from . import trace_tools as tt
from .core import get_arrays,detect_events
from .event_editor import event_edit_context, update_events


def combo(items=()):
    box=W.QComboBox()
    box.addItems(items)
    box.setSizeAdjustPolicy(box.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(6)
    return box


def number(value=0,low=0):
    box=W.QDoubleSpinBox()
    box.setDecimals(6)
    box.setRange(low,1e9)
    box.setValue(value)
    return box


class FrameModel(Q.QAbstractTableModel):
    def __init__(self,df,parent):
        super().__init__(parent)
        self.df=df

    def rowCount(self,parent=Q.QModelIndex()):return len(self.df)
    def columnCount(self,parent=Q.QModelIndex()):return len(self.df.columns)
    def data(self,index,role):
        if role in (Q.Qt.DisplayRole,Q.Qt.ToolTipRole) and index.isValid() and 0<=index.row()<len(self.df) and 0<=index.column()<len(self.df.columns):
            v=self.df.iat[index.row(),index.column()]
            return '' if pd.isna(v) else f'{v:.7g}' if isinstance(v,float) else str(v)

    def headerData(self,i,orientation,role):
        if role!=Q.Qt.DisplayRole:return
        if orientation==Q.Qt.Vertical:return str(i+1)
        if 0<=i<len(self.df.columns):return str(self.df.columns[i])


class TraceTable(AutoView):
    def copy_data(self,all_rows=False):
        if self.model() is None:return
        df=self.model().df
        if not all_rows:
            rows=self.selectionModel().selectedRows()
            if not rows:return
            df=df.iloc[sorted(i.row() for i in rows)]
        W.QApplication.clipboard().setText(df.to_csv(index=False,sep='\t',header=all_rows))

    def keyPressEvent(self,event):
        if event.matches(G.QKeySequence.Copy):self.copy_data();return
        super().keyPressEvent(event)

    def contextMenuEvent(self,event):
        menu=W.QMenu(self)
        zh=getattr(self.window(),'lang','zh')=='zh'
        menu.addAction('复制选中行' if zh else 'Copy rows',lambda:self.copy_data(False))
        menu.addAction('复制全部（含表头）' if zh else 'Copy all with headers',lambda:self.copy_data(True))
        menu.addAction('保存 CSV…' if zh else 'Save CSV…',self.save_csv)
        menu.exec_(event.globalPos())

    def save_csv(self):
        if not self.model() or self.model().df.empty:return
        path=W.QFileDialog.getSaveFileName(self,'CSV','','CSV (*.csv)')[0]
        if path:
            try:self.model().df.to_csv(path,index=False,encoding='utf-8-sig')
            except OSError as exc:W.QMessageBox.warning(self,'CSV',str(exc))


def trace_controls(p,bench):
    from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
    from .plot_navigation import PlotNavigation
    from .plot_cursors import CursorManager
    p.toolbar=NavigationToolbar2QT(p.chart,p,coordinates=False)
    p.toolbar.setIconSize(Q.QSize(15,15))
    p.toolbar.setMinimumWidth(0)
    p.nav=PlotNavigation(p.chart,p.toolbar,auto_bind=True)
    p.chart.cursors=CursorManager(p.chart,p.toolbar,lambda:bench.host.lang)
    p.chart.cursors.add_toolbar_menu()
    p.right.addWidget(p.toolbar)
    p.area=W.QScrollArea()
    p.area.setWidgetResizable(True)
    p.area.setFrameShape(W.QFrame.NoFrame)
    p.area.setWidget(p.chart)
    p.area.setMinimumHeight(132)
    p.right.addWidget(p.area,3)
    p.extra=W.QToolButton()
    p.extra.setPopupMode(W.QToolButton.InstantPopup)
    p.extra.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Fixed)
    p.extra.setMenu(W.QMenu(p.extra))
    bench.labels.append((p.extra,'同时显示其他通道','Show other channels'))
    p.form.addRow(p.extra)
    p.extra.menu().triggered.connect(lambda *_:bench.safe(bench.plot))


def add_time_cursor(ax,x):
    line=ax.axvline(x,color='#c66a36',ls='--')
    label=ax.annotate('',(x,.03),xycoords=ax.get_xaxis_transform(),xytext=(4,2),textcoords='offset points',
                      fontsize=9,color='#984b23',bbox=dict(fc='white',ec='none',alpha=.85),clip_on=True)
    label.set_in_layout(False)
    def move(value):
        line.set_visible(value is not None)
        label.set_visible(value is not None)
        if value is None:return
        line.set_xdata([value,value])
        label.xy=(value,.03)
        label.set_text(f'{value:.5f}'.rstrip('0').rstrip('.')+' s')
        left,right=ax.get_xlim()
        near=(value-left)/(right-left)>.72
        label.set_ha('right' if near else 'left')
        label.set_position((-4 if near else 4,2))
    move(x)
    return line,move



class Bench(Q.QObject):
    def __init__(self,owner,pre):
        super().__init__(owner)
        self.o=owner
        self.pre=pre
        self.host=owner.host if pre else owner
        self.tabs=owner.tabs
        self.files=owner.files if pre else owner.file_list
        self.files.video_menu=self.menu
        self.pages=[]
        self.labels=[]
        self.cap=None
        self.timer=Q.QTimer(owner)
        self.timer.timeout.connect(lambda:self.safe(self.tick))
        self.qc=self.page('质量检查','QC')
        self.stage=self.row(self.qc,'检查阶段','QC stage',combo(['All','Import','Processed']))
        self.stage.activated.connect(lambda *_:self.safe(self.show_quality))
        self.stage.setEnabled(self.pre)
        self.qc_view=self.row(self.qc,'报告内容','Report',combo(['Summary','Issues']))
        self.qc_view.activated.connect(lambda *_:self.safe(self.show_quality))
        self.button(self.qc,'刷新报告','Refresh',self.report)
        self.button(self.qc,'保存 PDF','Save PDF',self.pdf)
        self.peaks=p=self.page('瞬变检测','Transients')
        self.intervals=W.QPlainTextEdit()
        self.intervals.setMaximumHeight(78)
        self.intervals.setPlaceholderText('10,100\n-5,30,1 (Event Code)')
        self.row(p,'检测区间 (s) · 空为全程','Windows (s) · blank = all',self.intervals)
        self.reference=self.row(p,'参考区间 (s)','Reference (s)',W.QLineEdit())
        self.exclude=self.row(p,'排除区间 (s)','Exclude (s)',W.QLineEdit())
        for w in (self.exclude,self.reference):w.setPlaceholderText('0,10;20,30')
        self.direction=self.row(p,'方向','Direction',combo(['+','−','±']))
        self.method=self.row(p,'阈值模式','Threshold mode',combo(['SD','MAD','Absolute']))
        self.fields={}
        for k,cn,en in [('threshold','阈值','Threshold'),('prominence','突出度','Prominence'),('distance','最小间距 (s)','Min distance (s)'),('width','最小半峰宽 (s)','Min width (s)'),('smoothing','移动平均 (s)','Moving mean (s)')]:
            if k=='prominence':
                self.prominence_mode=self.row(p,'突出度模式','Prominence mode',combo(['Absolute','SD','MAD']))
            self.fields[k]=self.row(p,cn,en,number(3,-1e9) if k=='threshold' else number())
        self.prominence_values={'Absolute':0.,'SD':2.,'MAD':2.}
        self.prominence_unit='Absolute'
        self.prominence_mode.currentTextChanged.connect(self.set_prominence_unit)
        self.button(p,'检测','Detect',self.detect)
        self.button(p,'添加光标处峰','Add at cursor',self.manual)
        self.button(p,'删除选中峰','Remove selected peaks',self.remove)
        self.button(p,'保存区间汇总 CSV','Summary CSV',lambda:self.csv(self.summary()))
        self.video=v=self.page('视频与信号','Video & trace')
        self.camera=self.row(v,'视频','Video',combo())
        self.camera.activated.connect(lambda *_:self.safe(self.open))
        self.anchors=W.QPlainTextEdit()
        self.anchors.setMaximumHeight(86)
        self.anchors.setPlaceholderText('0,300\n600,900.5')
        self.row(v,'视频秒, 记录秒','Video s, trace s',self.anchors)
        self.button(v,'应用同步点','Apply anchors',self.apply)
        self.rate=self.row(v,'倍速','Speed',combo(['0.25','0.5','1','2','4']))
        self.rate.setCurrentIndex(2)
        self.button(v,'播放 / 暂停 (Space)','Play / pause (Space)',self.play,'Space')
        self.button(v,'上一帧 (←)','Previous frame (←)',lambda:self.step(-1),'Left')
        self.button(v,'下一帧 (→)','Next frame (→)',lambda:self.step(1),'Right')
        self.name=self.row(v,'行为','Behavior',W.QLineEdit('Event'))
        self.code=self.row(v,'代码','Code',W.QSpinBox())
        self.code.setRange(1,2147483647)
        self.button(v,'标记事件 (F6)','Point event (F6)',lambda:self.mark(False),'F6')
        self.button(v,'开始 / 结束 (F7)','Start / stop (F7)',lambda:self.mark(True),'F7')
        self.picture=W.QLabel()
        self.picture.setAlignment(Q.Qt.AlignCenter)
        self.picture.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Ignored)
        v.right.insertWidget(0,self.picture,3)
        self.slider=W.QSlider(Q.Qt.Horizontal)
        self.slider.setRange(0,1000000)
        self.slider.sliderMoved.connect(lambda n:self.safe(self.seek,self.t[0]+np.ptp(self.t)*n/1e6))
        v.right.insertWidget(3,self.slider)
        self.behavior=b=self.page('行为联合分析','Behavior')
        self.button(b,'导入行为表…','Import behavior…',self.load)
        self.columns=[self.row(b,cn,en,combo()) for cn,en in [('时间或帧','Time or frame'),('X 坐标','X'),('Y 坐标','Y'),('行为 / 分类','Behavior / class'),('结束时间','Stop')]]
        self.fps=self.row(b,'帧率 (秒列填 0)','FPS (0 for seconds)',number())
        self.shift=self.row(b,'偏移 (s)','Offset (s)',number(0,-1e9))
        self.link=self.row(b,'使用视频同步','Video sync',combo(['—']))
        self.zone=self.row(b,'区域 x1,y1,x2,y2','ROI x1,y1,x2,y2',W.QLineEdit())
        self.button(b,'联合分析','Join traces',self.join)
        self.button(b,'空间均值热图','Spatial mean map',self.map)
        self.button(b,'写入事件表','Add to Events',self.commit)
        from .spectral_ui import SpectralPanel
        self.spectrum=SpectralPanel(self)
        self.bar=self.tabs.tabBar()
        self.bar.installEventFilter(self)
        self.tabs.currentChanged.connect(self.refresh)
        self.files.currentRowChanged.connect(self.defer)
        self.translate()
        self.refresh()

    def eventFilter(self,watched,event):
        if event.type()==Q.QEvent.MouseButtonPress and event.button()==Q.Qt.LeftButton:
            index=watched.tabAt(event.pos())
            if index>=0 and self.tabs.widget(index) is self.video and not self.tabs.isTabEnabled(index):
                Q.QTimer.singleShot(0,self.offer_video)
                return True
        return False

    def offer_video(self):
        config=self.config()
        box=W.QMessageBox(self.o)
        box.setWindowTitle(self.tx('视频与信号','Video & trace'))
        box.setText(self.tx('暂未关联视频','No video linked yet'))
        link=box.addButton(self.tx('关联视频…','Link video…'),W.QMessageBox.AcceptRole)
        box.addButton(self.tx('取消','Cancel'),W.QMessageBox.RejectRole)
        if config is None or self.host.project_busy():
            link.setEnabled(False)
            box.setInformativeText(self.tx('请先选择数据文件并等待处理完成。','Select a data file and wait for processing to finish.'))
        box.exec_()
        if box.clickedButton() is link and config is not None and config is self.config() and not self.host.project_busy():
            index=self.o.current if self.pre else self.o.current_index
            self.safe(self.change,index,None,False)
            if config.import_options.get('videos'):self.tabs.setCurrentWidget(self.video)

    def log(self,action,parameters=None,result=None,config=None,error=None):
        config=config or self.config()
        if config is None:return
        fields=dict(files=[config.path])
        if action in ('detect','manual','remove','join','map') and self.p in self.pages:
            fields['channels']=[self.p.channel.currentText()]
        if parameters is not None:fields['parameters']=parameters
        if result is not None:fields['result']=result
        if error is not None:fields['error']=str(error)
        self.o.log.add('analysis',action,fields,'failed' if error is not None else 'completed')

    def defer(self,*_):
        Q.QTimer.singleShot(0,self.refresh)

    def tx(self,cn,en):return cn if self.host.lang=='zh' else en

    def set_prominence_unit(self,mode):
        field=self.fields['prominence']
        self.prominence_values[self.prominence_unit]=field.value()
        self.prominence_unit=mode
        label=self.peaks.form.labelForField(field)
        label.setText(self.tx('突出度','Prominence')+{'Absolute':'','SD':' (× SD)','MAD':' (× 1.4826 × MAD)'}[mode])
        field.setValue(self.prominence_values[mode])

    def translate(self):
        self.fields['prominence'].setToolTip(self.tx('Absolute 使用信号原单位。SD 和 MAD 使用参考区间，留空时使用各检测区间。0 表示不限制。','Absolute uses signal units. SD and MAD use the reference or each detection window if blank. Zero disables filtering.'))
        self.fields['smoothing'].setToolTip(self.tx('居中移动平均窗口（秒）。0 表示关闭。平滑后计算参考值和峰，不跨缺失或排除段。','Centered moving mean in seconds, 0 disables. Reference and peaks use smoothed values without crossing gaps or exclusions.'))
        self.qc_view.setItemText(0,self.tx('通道汇总','Channel summary'))
        self.qc_view.setItemText(1,self.tx('异常时间点','Issue times'))
        for i,pair in enumerate([('全部','All'),('导入时','Import'),('预处理后','Processed')]):
            self.stage.setItemText(i,self.tx(*pair))
        self.spectrum.translate()
        for p in self.pages:self.tabs.setTabText(self.tabs.indexOf(p),self.tx(*p.title))
        for widget,cn,en in self.labels:widget.setText(self.tx(cn,en))
        self.set_prominence_unit(self.prominence_unit)

    def safe(self,fn,*args):
        if fn!=self.change and (not self.config() or self.config() is not getattr(self,'bound',None)):return
        try:fn(*args)
        except Exception as exc:
            self.timer.stop()
            action=getattr(fn,'__name__','')
            if action in ('detect','manual','remove','load','join','map','commit','mark','apply','report'):
                self.log('qc' if action=='report' else action,error=exc)
            self.host.message(str(exc))

    def page(self,cn,en):
        p=W.QWidget()
        p.title=(cn,en)
        self.pages.append(p)
        self.tabs.insertTab(self.tabs.indexOf(self.o.log),p,en)
        layout=W.QHBoxLayout(p)
        scroll=W.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(235)
        scroll.setMaximumWidth(315)
        box=W.QWidget()
        scroll.setWidget(box)
        p.form=W.QFormLayout(box)
        p.form.setRowWrapPolicy(W.QFormLayout.WrapAllRows)
        p.form.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow)
        layout.addWidget(scroll,1)
        p.right=W.QVBoxLayout()
        layout.addLayout(p.right,3)
        p.toggle=W.QToolButton()
        p.toggle.setArrowType(Q.Qt.LeftArrow)
        p.toggle.setCheckable(True)
        p.toggle.toggled.connect(lambda hide:(scroll.setVisible(not hide),p.toggle.setArrowType(Q.Qt.RightArrow if hide else Q.Qt.LeftArrow)))
        layout.insertWidget(1,p.toggle)
        p.channel=self.row(p,'主信号（用于计算）','Primary signal for analysis',combo())
        p.channel.currentTextChanged.connect(p.channel.setToolTip)
        p.channel.activated.connect(lambda *_:self.safe(self.draw))
        p.chart=FigureCanvasQTAgg(Figure(figsize=(5,3),tight_layout=True))
        p.chart.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Ignored)
        p.chart.setMinimumHeight(116)
        trace_controls(p,self)
        p.chart.mpl_connect('button_press_event',lambda e:self.safe(self.click,e))
        p.chart.mpl_connect('motion_notify_event',lambda e:self.safe(self.motion,e))
        p.chart.mpl_connect('button_release_event',lambda e:self.safe(self.release,e))
        p.note=W.QLabel()
        p.note.setWordWrap(True)
        p.right.addWidget(p.note)
        p.table=TraceTable()
        p.table.setSelectionBehavior(W.QAbstractItemView.SelectRows)
        p.table.clicked.connect(lambda index:self.safe(self.locate,index.row()))
        p.right.addWidget(p.table,2)
        self.button(p,'复制选中行','Copy selected rows',p.table.copy_data)
        self.button(p,'复制全部（含表头）','Copy all with headers',lambda:p.table.copy_data(True))
        self.button(p,'保存表格 CSV','Save table CSV',lambda:self.csv(p.df))
        return p

    def row(self,p,cn,en,w):
        label=W.QLabel()
        label.setWordWrap(True)
        self.labels.append((label,cn,en))
        p.form.addRow(label,w)
        return w

    def button(self,p,cn,en,fn,shortcut=None):
        from .display import WrappingPushButton
        w=WrappingPushButton()
        self.labels.append((w,cn,en))
        w.clicked.connect(lambda *_:self.safe(fn))
        if shortcut:
            key=W.QShortcut(G.QKeySequence(shortcut),p)
            key.setContext(Q.Qt.WidgetWithChildrenShortcut)
            key.activated.connect(lambda:self.safe(fn))
        p.form.addRow(w)

    def config(self,i=None):
        if self.pre:return self.o.config() if i is None else self.o.records[i]['config']
        return self.o.current_source() if i is None else self.o.sources[i]

    def menu(self,menu,i):
        videos=self.config(i).import_options.get('videos',[])
        menu.addSeparator()
        menu.addAction(self.tx('关联视频…','Link video…'),lambda:self.safe(self.change,i,None,False))
        for j,v in enumerate(videos):
            m=menu.addMenu(Path(v['path']).name)
            m.addAction(self.tx('更换视频…','Relink…'),partial(self.safe,self.change,i,j,False))
            m.addAction(self.tx('解除关联','Unlink'),partial(self.safe,self.change,i,j,True))
            m.addAction(self.tx('打开视频目录','Open folder'),partial(G.QDesktopServices.openUrl,Q.QUrl.fromLocalFile(str(Path(v['path']).parent))))

    def change(self,i,j,remove):
        config=self.config(i)
        items=list(config.import_options.get('videos',[]))
        previous=items[j]['path'] if j is not None else None
        if remove:items.pop(j)
        else:
            path=W.QFileDialog.getOpenFileName(self.o,'Video','','Video (*.mp4 *.avi *.mov *.mkv *.m4v);;All (*)')[0]
            if not path:return
            cap=self.capture(path)
            cap.release()
            if j is None:items.append(dict(path=path,anchors=[]))
            else:items[j]=dict(items[j],path=path)
        config.import_options['videos']=items
        self.log('video_remove' if remove else 'video_link' if j is None else 'video_change',
                 dict(previous=previous,path=None if remove else path),config=config)
        self.refresh()

    def stop(self):
        self.timer.stop()
        if self.cap is not None:self.cap.release()
        self.cap=None

    def refresh(self,*_):
        if not hasattr(self,'video'):return
        self.stop()
        config=self.config()
        self.videos=config.import_options.get('videos',[]) if config else []
        self.tabs.setTabEnabled(self.tabs.indexOf(self.video),bool(self.videos))
        self.qc_points={}
        self.bound=config
        self.signals={}
        self.p=self.tabs.currentWidget()
        if self.p is self.spectrum:
            self.spectrum.safe(self.spectrum.refresh)
            return
        if self.p not in self.pages:return
        p=self.p
        self.start=None
        self.drag=None
        self.pending=[]
        self.data=None
        self.listing([])
        p.note.clear()
        p.chart.figure.clear()
        p.chart.draw_idle()
        self.picture.clear()
        old=p.channel.currentText()
        p.channel.clear()
        if not config:p.extra.menu().clear()
        for w in [self.camera,self.link]:
            w.clear()
            if w==self.link:w.addItem('—')
            w.addItems([Path(v['path']).name for v in self.videos])
        if config:self.safe(self.bind,config,old)

    def bind(self,c,old):
        self.signals={}
        if self.pre:
            from .pretreat import arrays
            record=self.o.record()
            f=record['frame']
            self.t,ev=arrays(f,c)
            for ch in c.channels:
                if not ch.derived_from and ch.name in f:self.signals[ch.name]=pd.to_numeric(f[ch.name],errors='coerce').to_numpy(float)
            r=record.get('result')
            if r is not None:
                from .multi_preview import SUFFIXES
                for suffixes in SUFFIXES.values():
                    for k in r:
                        if k.endswith(suffixes):self.signals[k]=pd.to_numeric(r[k],errors='coerce').to_numpy(float)
                self.processed_time=r['Time(s)'].to_numpy(float)
                self.processed=set(r.columns)
            else:self.processed=set()
        else:
            self.t,ev=get_arrays(c,self.o.time_unit.currentText())
            self.processed=set()
            for k in c.signals:self.signals[k]=pd.to_numeric(c.frame[k],errors='coerce').to_numpy(float)
        for name in list(self.signals):
            base,sep,part=name.rpartition(' | ')
            if sep and (part in ('offset','fit','bleach') or part=='raw' and base in self.signals):
                del self.signals[name]
        self.rawtime=self.t
        self.events=detect_events(self.t,ev)
        self.p.channel.addItems(list(self.signals))
        menu=self.p.extra.menu()
        checked={a.data() for a in menu.actions() if a.isChecked()}
        menu.clear()
        for name in self.signals:
            a=menu.addAction(name)
            a.setData(name)
            a.setCheckable(True)
            a.setChecked(name in checked)
        self.p.channel.setCurrentText(old)
        self.pos=self.t[0]
        if not self.signals:return
        self.draw()
        if self.p==self.video:self.open()
        if self.p==self.qc:self.report(automatic=True)

    def listing(self,rows):
        p=self.p
        p.df=rows if isinstance(rows,pd.DataFrame) else pd.DataFrame(rows)
        model=p.table.model()
        p.table.setModel(FrameModel(p.df,p.table))
        if model:model.deleteLater()
        if p==self.qc:
            p.table.verticalHeader().setVisible('issues' not in p.df)

    def draw(self):
        p=self.p
        k=p.channel.currentText()
        self.t=self.processed_time if k in self.processed else self.rawtime
        self.y=self.signals[k]
        self.plot(reset=True)
        if p==self.peaks:
            self.stats=[]
            self.hits=[]
            self.listing([])
            p.note.clear()
        if p==self.behavior:
            self.listing([])
            self.pending=[]
        p.chart.draw_idle()

    def plot(self,reset=False):
        from .plots import reduce_trace,style_axis
        from .event_display import draw_records
        p=self.p
        k=p.channel.currentText()
        if k not in self.signals:return
        self.spatial=False
        keys=[k]+[a.data() for a in p.extra.menu().actions() if a.isChecked() and a.data()!=k]
        p.chart.setMinimumHeight((232 if any(len(n)>30 for n in keys) or p==self.video else 180)*len(keys))
        p.chart.figure.clear()
        axes=p.chart.figure.subplots(len(keys),1,sharex=True,squeeze=False)[:,0]
        self.moves=[]
        self.ax=axes[0]
        for ax,name in zip(axes,keys):
            t=self.processed_time if name in self.processed else self.rawtime
            plot_trace(ax,*reduce_trace(t,self.signals[name]),color='#28796b',lw=.9,label=name)
            style_axis(ax)
            ax._channel_key=name
            ax.set_title(name,fontsize=9,loc='left',parse_math=False)._trace_original=name
            ax.tick_params(labelbottom=True)
            if p==self.video:ax.set_xlim(self.t[0],self.t[-1])
            line,move=add_time_cursor(ax,self.pos)
            if ax is self.ax:self.cursor=line
            self.moves.append(move)
        axes[-1].set_xlabel('Time (s)')
        if p==self.qc:
            for move in self.moves:move(None)
            self.mark_issues()
        if p==self.video:draw_records(axes,self.events)
        p.chart.cursors.set_context(self.config().path,axis_keys=keys)
        if not reset and p==self.peaks and self.hits:self.review()
        if not reset and p==self.behavior and 'speed' in p.df:self.draw_speed(p.df)
        p.chart.draw_idle()

    def csv(self,df):
        if df.empty:return
        path=W.QFileDialog.getSaveFileName(self.o,'CSV','','CSV (*.csv)')[0]
        if path:
            df.to_csv(path,index=False,encoding='utf-8-sig')
            self.log('export_trace',dict(path=path,page=self.p.title[1]),dict(rows=len(df)))

    def locate(self,i):
        row=self.p.df.iloc[i]
        if self.p==self.qc:
            names=row.channel.split('; ')
            current=self.qc.channel.currentText()
            name=current if current in names else names[0]
            if name not in self.signals:
                base=name.rsplit(' | ',1)[0]
                name=next((k for k in (base,base+' | processed') if k in self.signals),None)
                if not name:return
            if current!=name:
                self.p.channel.setCurrentText(name)
                self.draw()
            if 'time_s' not in row:
                for move in self.moves:move(None)
                self.p.chart.draw_idle()
                return
            lo,hi=self.ax.get_xlim()
            if not min(lo,hi)<=row.time_s<=max(lo,hi):
                self.ax.set_xlim(row.time_s-(hi-lo)/2,row.time_s+(hi-lo)/2)
        if self.p==self.video and 'time' in row:self.seek(row.time)
        if 'time_s' in row and pd.notna(row.time_s):self.seek(row.time_s)

    def report(self,automatic=False):
        if self.pre:
            record=self.o.record()
            rows=[]
            for frame,info in ((record['frame'],None),(record.get('result'),record.get('details') or {})):
                if frame is None:continue
                cached=frame.attrs.get('trace_quality')
                if not automatic or cached is None:cached=tt.qc_snapshot(frame,self.config(),info)
                rows.extend(cached)
        else:
            rows=self.config().frame.attrs.get('trace_quality') if automatic else None
            if rows is None:rows=tt.qc_snapshot(self.config().frame,self.config(),unit=self.o.time_unit.currentText())
        self.quality_rows=rows
        self.show_quality()
        if not automatic:self.log('qc',result=dict(metrics=len(rows),warnings=sum(r['status']=='Check' for r in rows)))


    def mark_issues(self):
        from .qc_markers import annotate_issues
        for ax in self.qc.chart.figure.axes:
            annotate_issues(ax,self.qc_points.get(getattr(ax,'_channel_key',None),[]))

    def show_quality(self):
        stage=('all','import','processed')[self.stage.currentIndex()] if self.pre else 'all'
        summary,issues=tt.qc_tables([r for r in self.quality_rows if stage=='all' or r.get('stage')==stage])
        self.qc_points={}
        for issue in issues.itertuples():
            for name in issue.channel.split('; '):
                self.qc_points.setdefault(name,[]).append((issue.time_s,issue.number))
        self.mark_issues()
        self.listing(issues if self.qc_view.currentIndex() else summary)
        for move in self.moves:move(None)
        self.qc.chart.draw_idle()
        self.qc.note.setText(self.tx(f'共 {len(issues)} 个异常时间点。点击异常明细可定位。',f'{len(issues)} issue times. Select an issue to locate it.')
                             if self.qc_view.currentIndex() else self.tx('每行汇总一个通道。切换至「异常时间点」查看具体时间。','One row per trace. Choose Issue times for timestamps.'))

    def pdf(self):

        path=W.QFileDialog.getSaveFileName(self.o,'PDF','','PDF (*.pdf)')[0]
        if not path:return
        printer=G.QPdfWriter(path)
        printer.setResolution(96)
        doc=G.QTextDocument()
        doc.setHtml('<h2>Fiber Studio QC</h2>'+self.qc.df.to_html(index=False,na_rep='',border=0))
        doc.print_(printer)
        self.log('export_trace',dict(path=path,page='QC'))

    def click(self,e):
        if e.xdata is None or e.button!=1 or e.dblclick or self.p.toolbar.mode or self.spatial:return
        if self.p.chart.cursors.hit_cursor(e) is not None:return
        if not self.signals:return
        self.drag=e.xdata
        self.seek(e.xdata)

    def motion(self,e):
        if self.drag is not None and e.xdata is not None and e.button==1:self.seek(e.xdata)

    def release(self,e):
        a,self.drag=self.drag,None
        if a is not None and e.xdata is not None and self.p==self.peaks and abs(a-e.xdata)>np.median(np.diff(self.t)):
            self.intervals.appendPlainText('%.8g,%.8g'%tuple(sorted([a,e.xdata])))

    def detect(self):
        t=self.t
        def optional(s):return tt.windows(s,t,self.events) if s.strip() else []
        args={key:w.value() for key,w in self.fields.items()}
        args['prominence_mode']=self.prominence_unit
        self.hits,self.stats=tt.detect(t,self.y,tt.windows(self.intervals.toPlainText(),t,self.events),
            optional(self.reference.text()),optional(self.exclude.text()),self.direction.currentIndex(),self.method.currentText(),**args)
        self.detection_method=self.method.currentText()
        self.review()
        self.log('detect',dict(args,windows=self.intervals.toPlainText(),reference=self.reference.text(),exclude=self.exclude.text(),
                              direction=self.direction.currentText(),method=self.detection_method),dict(peaks=len(self.hits),intervals=len(self.stats),min_prominence=[r['min_prominence'] for r in self.stats]))

    def summary(self):
        for row in self.stats:
            group=[h for h in self.hits if h['interval']==row['interval']]
            n=row['count']=len(group)
            row['per_min']=60*n/row['valid_s'] if row['valid_s'] else np.nan
            row['mean_value']=np.mean([h['value'] for h in group]) if n else np.nan
            row['mean_interval_s']=np.mean(np.diff(sorted(h['time_s'] for h in group))) if n>1 else np.nan
            for key in ('prominence','width_s'):
                vals=[h[key] for h in group if key in h]
                row['mean_'+key]=np.mean(vals) if vals else np.nan
        return pd.DataFrame(self.stats).assign(signal=self.peaks.channel.currentText())

    def review(self):
        for artist in list(self.ax.collections):artist.remove()
        self.ax.scatter([h['time_s'] for h in self.hits],[h['value'] for h in self.hits],color='#d56a3c')
        self.peaks.chart.draw_idle()
        self.listing([dict(h,signal=self.peaks.channel.currentText(),method=self.detection_method) for h in self.hits])
        self.summary()
        label=self.tx('最小突出度','Min prominence')
        self.peaks.note.setText(' · '.join(f"#{r['interval']}   n={r['count']}   {r['per_min']:.3g}/min   {label} {r['min_prominence']:.5g}" for r in self.stats[:8]))

    def manual(self):
        before=len(self.hits)
        i=np.argmin(abs(self.t-self.pos))
        for r in self.stats:
            if r['start_s']<=self.t[i]<=r['end_s'] and np.isfinite(self.y[i]):
                self.hits.append(dict(interval=r['interval'],time_s=self.t[i],value=self.y[i],manual=True))
        self.review()
        if len(self.hits)>before:self.log('manual',dict(time_s=self.t[i]),dict(added=len(self.hits)-before))

    def remove(self):
        removed=[self.hits.pop(i) for i in sorted((m.row() for m in self.peaks.table.selectionModel().selectedRows()),reverse=True)]
        if removed:self.log('remove',dict(times_s=[r['time_s'] for r in removed]))
        self.review()

    def capture(self,path):
        import cv2
        cap=cv2.VideoCapture(path)
        if not cap.isOpened() or not cap.get(5)>0 or not cap.get(7)>0 or not cap.read()[0]:
            cap.release()
            raise ValueError('视频无法解码，请重新关联 / Relink a readable video')
        cap.set(1,0)
        return cap

    def open(self):
        self.stop()
        self.picture.clear()
        self.source=self.videos[self.camera.currentIndex()]
        self.anchors.setPlainText('\n'.join(f'{a},{b}' for a,b in self.source['anchors']))
        self.cap=self.capture(self.source['path'])
        self.hz=self.cap.get(5)
        self.frames=int(self.cap.get(7))
        self.event_rows()
        self.seek(self.pos)

    def event_rows(self):
        def stamp(t):
            x=tt.sync(t,self.source['anchors'],True)
            return x if 0<=x<self.frames/self.hz else None
        self.listing([dict(label=e.get('label') or str(e['code']),code=e['code'],time=e['time'],video_s=stamp(e['time']),
                           end_time=e.get('end_time'),duration_s=e.get('duration_s'),
                           source=self.tx('新建','Added') if e.get('created') else self.tx('原始','Original')) for e in self.events])

    def apply(self):
        pts=[]
        for line in self.anchors.toPlainText().splitlines():
            if line.strip():
                a,b=map(float,line.split(','))
                pts.append([a,b])
        tt.sync(0,pts)
        self.source['anchors']=pts
        self.log('apply',self.source)
        self.event_rows()
        self.seek(self.pos)

    def seek(self,x,playing=False):
        self.pos=float(np.clip(x,self.t[0],self.t[-1]))
        if self.spatial:return
        for move in self.moves:move(self.pos)
        self.p.chart.draw_idle()
        if self.p!=self.video or self.cap is None:return
        if not playing:self.timer.stop()
        self.slider.setValue(round(1e6*(self.pos-self.t[0])/max(1e-12,np.ptp(self.t))))
        stamp=tt.sync(self.pos,self.source['anchors'],True)
        self.frame=int(np.floor(stamp*self.hz+1e-7))
        text=f'Trace {self.pos:.4f} s   ·   Video {stamp:.4f} s   ·   #{self.frame}'
        if self.start is not None:text+=f'   ● {self.start:.4f} s'
        self.video.note.setText(text)
        if not 0<=self.frame<self.frames:
            self.picture.setText(self.tx('当前时间无视频','Outside video'))
            return
        if int(self.cap.get(1))!=self.frame:self.cap.set(1,self.frame)
        ok,image=self.cap.read()
        if not ok:
            self.picture.setText('Decode error')
            return
        h,w=image.shape[:2]
        q=G.QImage(image.data,w,h,image.strides[0],G.QImage.Format_RGB888).rgbSwapped()
        self.picture.setPixmap(G.QPixmap.fromImage(q).scaled(self.picture.size(),Q.Qt.KeepAspectRatio,Q.Qt.SmoothTransformation))

    def play(self):
        if self.timer.isActive():self.timer.stop()
        elif self.cap is not None:
            self.clock=time.monotonic()
            self.timer.start(max(15,int(1000/self.hz/float(self.rate.currentText()))))

    def tick(self):
        now=time.monotonic()
        self.seek(self.pos+(now-self.clock)*float(self.rate.currentText()),True)
        self.clock=now
        if self.pos>=self.t[-1]:self.timer.stop()

    def step(self,n):
        if self.cap is not None:self.seek(tt.sync(np.clip(self.frame+n,0,self.frames-1)/self.hz,self.source['anchors']))

    def mark(self,span):
        if span and self.start is None:
            self.start=self.pos
            self.seek(self.pos)
            return
        a=self.start if span else self.pos
        b=self.pos if span else a+np.median(np.diff(self.rawtime))
        label=self.name.text().strip()
        if b<=a or not label:raise ValueError('检查名称和结束时间 / Check name and stop time')
        self.add([tt.event(label,self.code.value(),a,b,self.rawtime)])
        self.log('mark',dict(video=self.source['path'],label=label,code=self.code.value(),start_s=a,end_s=b))
        self.start=None
        self.draw()
        self.event_rows()
        self.seek(self.pos)

    def add(self,extra):
        if self.host.project_busy():raise ValueError('Busy')
        if self.pre:
            _,events,excluded=event_edit_context(self.o)
            update_events(self.o,events+extra,excluded|{e['event_id'] for e in extra})
            self.events=event_edit_context(self.o)[1]
        else:
            c=self.config()
            events=sorted(self.events+extra,key=lambda e:e['time'])
            if c.selected_events is not None:
                keep={id(self.events[i]) for i in c.selected_events if 0<=i<len(self.events)}
                c.selected_events=[i for i,e in enumerate(events) if id(e) in keep or e in extra]
            c.frame.attrs.update(event_overrides=events,event_time_column=c.time_col,
                                 event_time_factor={'ms':.001,'s':1.,'min':60.,'h':3600.}[self.o.time_unit.currentText()])
            self.events=events
            self.o.invalidate()
            self.o.populate_events()

    def load(self):
        path=W.QFileDialog.getOpenFileName(self.o,'Behavior','','Tables (*.csv *.tsv *.txt)')[0]
        if not path:return
        self.data=tt.read_behavior(path)
        self.behavior_path=path
        self.log('load',dict(path=path),dict(rows=len(self.data)))
        self.pending=[]
        self.listing(self.data)
        for w,names in zip(self.columns,[('time','time_s','start (s)','start','onset','frame','frame_idx'),('x','.x'),('y','.y'),('behavior','label','behaviour'),('stop (s)','stop','offset')]):
            w.clear()
            w.addItem('—','')
            for c in self.data:
                w.addItem(str(c),c)
                if not w.currentIndex() and (c.lower() in names or any(c.lower().endswith(n) for n in names if n.startswith('.'))):w.setCurrentIndex(w.count()-1)
        self.behavior.note.setText(self.tx('核对列映射。帧号需填 FPS，时间单位为秒。','Verify mapping. Enter FPS for frames, 0 for seconds.'))

    def join(self):
        if self.data is None:return
        cols=[w.currentData() for w in self.columns]
        if not self.fps.value() and (not cols[0] or 'frame' in cols[0].lower()):raise ValueError('请输入帧率 / Enter FPS')
        link=self.link.currentIndex()
        df,self.pending=tt.behavior(self.data,*cols,self.fps.value(),self.shift.value(),self.t,self.y,self.videos[link-1]['anchors'] if link else [])
        if self.zone.text().strip() and 'x' in df:
            x1,y1,x2,y2=map(float,self.zone.text().split(','))
            if x2<=x1 or y2<=y1:raise ValueError('Invalid ROI')
            inside=df.x.between(x1,x2)&df.y.between(y1,y2)
            valid=df.x.notna()&df.y.notna()
            df['in_roi']=inside.where(valid)
            df['roi_mean_signal']=df.signal[inside].mean()
        self.listing(df)
        self.log('join',dict(path=self.behavior_path,columns=cols,fps=self.fps.value(),offset_s=self.shift.value(),
                             video=self.videos[link-1] if link else None,roi=self.zone.text()),
                 dict(matched=int(df.signal.notna().sum()),events=len(self.pending)))
        self.behavior.note.setText(f'{df.signal.notna().sum()} / {len(df)}   ·   Events: {len(self.pending)}')
        self.plot()

    def draw_speed(self,df):
        self.spatial=False
        plot_trace(self.ax.twinx(),df.time_s,df.speed,color='#e09036',alpha=.65)
        self.ax.set_title('Signal / speed')
        self.behavior.chart.draw_idle()

    def draw_axis(self):
        fig=self.behavior.chart.figure
        fig.clear()
        self.ax=fig.subplots()
        self.cursor=self.ax.axvline(self.pos,color='#c66a36',ls='--')

    def map(self):
        df=self.behavior.df
        if not {'signal','x','y'}<=set(df):return
        d=df.replace([np.inf,-np.inf],np.nan).dropna(subset=['x','y','signal'])
        if not len(d):raise ValueError('No overlap')
        n,x,y=np.histogram2d(d.x,d.y,bins=32)
        total=np.histogram2d(d.x,d.y,bins=[x,y],weights=d.signal)[0]
        self.draw_axis()
        self.spatial=True
        self.behavior.chart.cursors.set_context('spatial',time_view=False)
        self.behavior.chart.setMinimumHeight(145)
        self.cursor.set_visible(False)
        m=self.ax.pcolormesh(x,y,(total/np.where(n,n,np.nan)).T)
        self.ax.figure.colorbar(m,ax=self.ax)
        self.ax.set_title('Mean signal per occupied bin')
        self.behavior.chart.draw_idle()

        self.log('map',dict(path=self.behavior_path,bins=32),dict(samples=len(d)))

    def commit(self):
        if not self.pending:return
        codes={e.get('label'):int(e['code']) for e in self.events}
        nxt=max((int(e['code']) for e in self.events),default=0)+1
        extra=[]
        for label,a,b in self.pending:
            if label not in codes:
                codes[label]=nxt
                nxt+=1
            extra.append(tt.event(label,codes[label],a,b,self.rawtime))
        if W.QMessageBox.question(self.o,'Events',self.tx('新增事件数量','Add events')+f' {len(extra)}?')==W.QMessageBox.Yes:
            self.add(extra)
            self.log('commit',dict(path=self.behavior_path),dict(events=len(extra)))
            self.pending=[]
            self.behavior.note.setText(self.tx('已写入事件表','Added to Events'))

