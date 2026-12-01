"""Scrollbars move the visible data range, independently of scrolling the UI."""
import numpy as np
from PyQt5 import QtCore,QtWidgets as W


class PlotViewport(W.QWidget):
    def __init__(self,canvas,language=lambda:'zh'):
        super().__init__();self.canvas=canvas;self.language=language;self.vertical=[];self.active=None;self.limits={};self.refreshing=False
        grid=W.QGridLayout(self);grid.setContentsMargins(0,0,0,0);grid.setSpacing(2)
        grid.addWidget(canvas,0,0)
        self.rail=W.QWidget();self.rail.setFixedWidth(16);grid.addWidget(self.rail,0,1)
        self.horizontal=W.QScrollBar(QtCore.Qt.Horizontal);self.horizontal.valueChanged.connect(lambda value:self.move('x',self.active,value));grid.addWidget(self.horizontal,1,0)
        self.horizontal.setMinimumHeight(max(16,self.horizontal.sizeHint().height()))
        canvas.mpl_connect('draw_event',self.update_bars);canvas.mpl_connect('motion_notify_event',self.focus_axis)
    def dock_horizontal(self,layout):
        """Keep the time scrollbar outside a vertically scrolling plot stack."""
        self.layout().removeWidget(self.horizontal)
        dock=W.QWidget();row=W.QHBoxLayout(dock);row.setContentsMargins(0,0,0,0);row.setSpacing(2)
        row.addWidget(self.horizontal,1);row.addSpacing(self.rail.width())
        dock.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Fixed)
        layout.addWidget(dock);self.horizontal.show();self.horizontal_dock=dock
    def focus_axis(self,event):
        if event.inaxes in self.canvas.figure.axes and event.inaxes is not self.active:
            self.active=event.inaxes;self.update_bars()
    def update_bars(self,*_):
        if self.refreshing:return
        self.refreshing=True
        try:
            axes=[ax for ax in self.canvas.figure.axes if ax.axison and ax.get_navigate()]
            if self.active not in axes:self.active=axes[0] if axes else None
            if len(self.vertical)!=len(axes):
                for bar in self.vertical:bar.deleteLater()
                self.vertical=[]
                for i in range(len(axes)):
                    bar=W.QScrollBar(QtCore.Qt.Vertical,self.rail)
                    bar.valueChanged.connect(lambda value,i=i:self.move('y',i,value));bar.show();self.vertical.append(bar)
            self.axes=axes;self.limits={}
            self.configure(self.horizontal,self.active,'x')
            ratio=self.canvas.devicePixelRatioF()
            for i,(ax,bar) in enumerate(zip(axes,self.vertical)):
                bar.setGeometry(0,round(self.canvas.height()-ax.bbox.y1/ratio),16,max(20,round(ax.bbox.height/ratio)))
                self.configure(bar,ax,'y',i)
        finally:self.refreshing=False
    def configure(self,bar,ax,direction,index=None):
        bar.blockSignals(True)
        try:
            bar.setRange(0,10000)
            bar.setToolTip(('移动时间视野' if direction=='x' else '移动该图纵轴视野') if self.language()=='zh' else ('Pan time view' if direction=='x' else 'Pan this plot vertically'))
            if ax is None:bar.setEnabled(False);bar.setRange(0,0);return
            axis=ax.xaxis if direction=='x' else ax.yaxis
            trans=axis.get_transform();view=np.asarray(ax.get_xlim() if direction=='x' else ax.get_ylim())
            original=getattr(ax,'_fiber_original_view',None)
            if original is None:
                original=dict(x=tuple(ax.get_xlim()),y=tuple(ax.get_ylim()),xscale=ax.get_xscale(),yscale=ax.get_yscale())
                ax._fiber_original_view=original
            data=original[direction]
            scale=ax.get_xscale() if direction=='x' else ax.get_yscale()
            if original.get(direction+'scale')!=scale:
                # Scale changes invalidate the coordinates captured for the old transform.
                data=ax.dataLim.intervalx if direction=='x' else ax.dataLim.intervaly
            bounds=trans.transform(np.asarray(data));v=trans.transform(view)
            if not np.isfinite(bounds).all() or not np.isfinite(v).all():bar.setEnabled(False);return
            lo=min(bounds);hi=max(bounds);span=abs(v[1]-v[0]);travel=hi-lo-span
            if travel<=max(1e-12,abs(hi-lo)*1e-9):bar.setEnabled(False);bar.setRange(0,0);bar.setPageStep(1);bar.setValue(0);return
            bar.setEnabled(True);bar.setPageStep(max(1,min(1000000,round(10000*span/travel))))
            value=(min(v)-lo)/travel
            if direction=='y':value=1-value
            bar.setValue(round(np.clip(value,0,1)*10000))
            self.limits[direction,index if direction=='y' else None]=(ax,trans,lo,span,travel,view[0]>view[1])
        finally:bar.blockSignals(False)
    def move(self,direction,target,value):
        if self.refreshing:return
        item=self.limits.get((direction,target if direction=='y' else None))
        if item is None:return
        ax,trans,lo,span,travel,inverted=item;fraction=value/10000
        if direction=='y':fraction=1-fraction
        lower=lo+travel*fraction;limits=trans.inverted().transform([lower,lower+span])
        if inverted:limits=limits[::-1]
        (ax.set_xlim if direction=='x' else ax.set_ylim)(limits)
        self.canvas.draw_idle()
