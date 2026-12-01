"""Drag kinetic analysis-window edges in the processed-curve preview."""
import numpy as np
from PyQt5 import QtCore


class KineticWindowEditor:
    def __init__(self,panel):
        self.panel=panel;self.canvas=panel.canvas;self.region=None;self.drag=None
        for event,callback in (('button_press_event',self.press),('motion_notify_event',self.motion),('button_release_event',self.release)):
            self.canvas.mpl_connect(event,callback)
    def clear(self):
        if self.canvas.widgetlock.isowner(self):self.canvas.widgetlock.release(self)
        self.region=None;self.drag=None;self.canvas.unsetCursor()
    def attach(self,ax,patch,index,start,end,bounds):
        self.region=dict(ax=ax,patch=patch,index=index,start=start,end=end,bounds=bounds)
        self.region['edges']=[ax.axvline(value,color='#748b77',lw=.8,alpha=.65) for value in (start,end)]
        for line in self.region['edges']:line.set_gid('kinetic-window-edge')
    def hit(self,event):
        r=self.region
        if not r or event.inaxes is not r['ax'] or event.x is None:return None
        pixels=r['ax'].transData.transform([(r['start'],0),(r['end'],0)])[:,0]
        tolerance=9*self.canvas.devicePixelRatioF()
        if abs(event.x-pixels[0])<=tolerance:return 'left'
        if abs(event.x-pixels[1])<=tolerance:return 'right'
        return 'move' if event.xdata is not None and r['start']<=event.xdata<=r['end'] else None
    def press(self,event):
        if event.button!=1 or event.dblclick or self.panel.toolbar.mode or self.canvas.cursors.drag or not self.canvas.widgetlock.available(self):return
        mode=self.hit(event)
        if mode:
            r=self.region;self.drag=dict(mode=mode,x=event.xdata,start=r['start'],end=r['end'],changed=False)
            self.canvas.widgetlock(self)
    def motion(self,event):
        if not self.drag:
            mode=self.hit(event)
            if not self.panel.toolbar.mode:self.canvas.setCursor(QtCore.Qt.SizeHorCursor if mode in ('left','right') else QtCore.Qt.OpenHandCursor if mode=='move' else QtCore.Qt.ArrowCursor)
            return
        if event.x is None or event.y is None:return
        r=self.region;d=self.drag;x=float(r['ax'].transData.inverted().transform((event.x,event.y))[0]);a,b=d['start'],d['end'];lo,hi=r['bounds'];eps=max((hi-lo)*1e-9,1e-9)
        if d['mode']=='left':a=float(np.clip(x,lo,b-eps))
        elif d['mode']=='right':b=float(np.clip(x,a+eps,hi))
        else:
            delta=float(np.clip(x-d['x'],lo-a,hi-b));a+=delta;b+=delta
        r['start'],r['end']=a,b;d['changed']=True
        patch=r['patch']
        if hasattr(patch,'set_x'):patch.set_x(a);patch.set_width(b-a)
        else:
            points=patch.get_xy();points[:,0]=np.where(points[:,0]==points[:,0].min(),a,b);patch.set_xy(points)
        for line,value in zip(r['edges'],(a,b)):line.set_xdata([value,value])
        self.canvas.draw_idle()
    def release(self,event):
        if event.button!=1 or not self.drag:return
        r=self.region;changed=self.drag['changed'];limits=(r['ax'].get_xlim(),r['ax'].get_ylim())
        if self.canvas.widgetlock.isowner(self):self.canvas.widgetlock.release(self)
        self.drag=None;self.canvas.unsetCursor()
        if changed:
            panel=self.panel;panel.windows.blockSignals(True)
            panel.windows.item(r['index'],1).setText(format(r['start'],'.12g'));panel.windows.item(r['index'],2).setText(format(r['end'],'.12g'))
            panel.windows.blockSignals(False);panel.invalidate()
            if panel.figure.axes:
                ax=panel.figure.axes[0];ax.set_xlim(limits[0]);ax.set_ylim(limits[1]);self.canvas.draw_idle()
