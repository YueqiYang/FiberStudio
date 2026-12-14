"""Selectable named interval overlays, with edge and whole-region dragging."""
import numpy as np
from PyQt5 import QtCore

COLORS={'offset':'#bf963c','baseline':'#5483ad','fit':'#72977c'}


class IntervalEditor:
    def __init__(self,workspace,sidebar_gestures=True):
        self.workspace=workspace;self.canvas=workspace.canvas;self.regions=[];self.active=None;self.scope=None;self.drag=None;self.handles=[];self.ax=None
        self.canvas.interval_editor=self
        for name,callback in (('button_press_event',self.press),('motion_notify_event',self.motion),('button_release_event',self.release)):
            self.canvas.mpl_connect(name,callback)
        self.gestures=IntervalGestures(self)
        self.canvas.installEventFilter(self.gestures)
        if sidebar_gestures:workspace.fit_list.installEventFilter(self.gestures)
        self.canvas.setFocusPolicy(QtCore.Qt.StrongFocus)
    def clear(self,scope):
        if self.drag is not None:self.cancel_drag()
        if scope!=self.scope:self.active=None
        for item in self.regions:
            if item.get('visibility_callback') is not None:item['patch'].axes.callbacks.disconnect(item['visibility_callback'])
        self.scope=scope;self.regions=[];self.handles=[];self.ax=None
    def add(self,ax,key,index,start,end,label,y):
        self.ax=ax
        patch=ax.axvspan(start,end,color=COLORS[key],alpha=.15 if key!='fit' else .07,zorder=0)
        if key!='fit':y=1.035
        text=ax.text((start+end)/2,y,label,transform=ax.get_xaxis_transform(),ha='center',va='bottom' if key!='fit' else 'top',fontsize=8,
            color=COLORS[key],bbox=dict(facecolor='white',edgecolor=COLORS[key],alpha=.9,boxstyle='round,pad=.18'),clip_on=key=='fit',in_layout=True,zorder=8)
        patch.set_gid('processing-interval');text.set_gid('processing-interval-label')
        item=dict(key=key,index=index,start=start,end=end,patch=patch,text=text)
        if key!='fit':
            def update_visibility(axis):
                lo,hi=sorted(axis.get_xlim());text.set_visible(lo<=text.get_position()[0]<=hi)
            item['update_visibility']=update_visibility
            item['visibility_callback']=ax.callbacks.connect('xlim_changed',update_visibility)
            update_visibility(ax)
        self.regions.append(item)
        if self.active==(key,index):self.show_handles(item)
    def deselect(self):
        self.active=None
        self.workspace.fit_list.setCurrentRow(-1)
        for handle in self.handles:
            try:handle.remove()
            except ValueError:pass
        self.handles=[]
        for item in self.regions:item['patch'].set_alpha(.15 if item['key']!='fit' else .07)
        self.canvas.unsetCursor();self.canvas.draw_idle()

    def select(self,key,index):
        item=next((item for item in self.regions if (item['key'],item['index'])==(key,index)),None)
        if item is None:return False
        self.deselect();self.active=(key,index);self.show_handles(item);self.canvas.draw_idle()
        self.sync_sidebar(key,index)
        return True

    def sync_sidebar(self,key,index):
        pre=self.workspace
        if key=='fit':
            pre.fit_list.setCurrentRow(index)
            if pre.fit_list.currentItem():pre.fit_list.scrollToItem(pre.fit_list.currentItem())
        pre.side_tabs.setCurrentIndex(2)
        pre.channel_tabs.setCurrentIndex(1 if key=='fit' else 0)
        if key in ('offset','baseline'):pre.ctrl_level_target.setCurrentIndex(pre.ctrl_level_target.findData(key))

    def show_handles(self,item):
        for handle in self.handles:
            try:handle.remove()
            except ValueError:pass
        self.handles=[self.ax.axvline(x,color=COLORS[item['key']],lw=1.6,zorder=9) for x in (item['start'],item['end'])]
        for handle in self.handles:handle.set_gid('processing-interval-handle')
        item['patch'].set_alpha(.24)
    def pick(self,event):
        for item in reversed(self.regions):
            if item['text'].contains(event)[0]:return item
        if event.inaxes!=self.ax:return None
        active=next((item for item in self.regions if (item['key'],item['index'])==self.active),None)
        if active:
            pixels=self.ax.transData.transform([(active['start'],0),(active['end'],0)])[:,0]
            tolerance=9*self.canvas.devicePixelRatioF()
            if min(abs(event.x-pixels[0]),abs(event.x-pixels[1]))<=tolerance:return active
        candidates=[item for item in self.regions if item['start']<=event.xdata<=item['end']]
        pre=self.workspace
        preferred=(pre.ctrl_level_target.currentData() if pre.channel_tabs.currentIndex()==0 else 'fit' if pre.channel_tabs.currentIndex()==1 else None) if pre.side_tabs.currentIndex()==2 else None
        return min(candidates,key=lambda item:((item['key']!=preferred) if preferred else item['key']=='fit',item is not active,abs(event.xdata-(item['start']+item['end'])/2))) if candidates else None
    def press(self,event):
        pre=self.workspace
        if event.button!=1 or pre.toolbar.mode or pre.busy() or not self.regions:return
        if not self.canvas.widgetlock.available(self):return
        item=self.pick(event)
        if item is None:
            self.deselect();return
        identity=(item['key'],item['index']);preview=pre.preview_channel.currentText()
        if pre.selection_target:
            # While creating a new interval, only a label click switches to editing.
            if not item['text'].contains(event)[0]:return
            pre.selection_target=None
            if pre.selector:pre.selector.set_active(False);pre.selector.disconnect_events();pre.selector=None
        if pre.channel().name!=preview:
            pre.edit_channel.setCurrentText(preview)
            item=next((r for r in self.regions if (r['key'],r['index'])==identity),None)
            if item is None:return
        self.active=identity
        self.sync_sidebar(*identity)
        item=next((region for region in self.regions if (region['key'],region['index'])==identity),None)
        if item is None:return
        self.canvas.setFocus()
        for region in self.regions:region['patch'].set_alpha(.15 if region['key']!='fit' else .07)
        self.show_handles(item)
        x=float(self.ax.transData.inverted().transform((event.x,event.y))[0])
        edges=self.ax.transData.transform([(item['start'],0),(item['end'],0)])[:,0]
        tolerance=9*self.canvas.devicePixelRatioF()
        mode='left' if abs(event.x-edges[0])<=tolerance else 'right' if abs(event.x-edges[1])<=tolerance else 'move'
        from .pretreat import arrays
        t,_=arrays(pre.record()['frame'],pre.config());dt=np.median(np.diff(t))
        self.drag=dict(item=item,origin=(item['start'],item['end']),x=x,pixel=event.x,mode=mode,bounds=(float(t[0]),float(t[-1]+dt*.5)),changed=False)
        self.canvas.widgetlock(self);self.canvas.draw_idle()
    def motion(self,event):
        if self.drag is None:
            if self.active and event.inaxes==self.ax and not self.workspace.toolbar.mode:
                item=next((r for r in self.regions if (r['key'],r['index'])==self.active),None)
                if item:
                    edges=self.ax.transData.transform([(item['start'],0),(item['end'],0)])[:,0]
                    if min(abs(event.x-edges[0]),abs(event.x-edges[1]))<=9*self.canvas.devicePixelRatioF():self.canvas.setCursor(QtCore.Qt.SizeHorCursor)
                    elif item['start']<=event.xdata<=item['end']:self.canvas.setCursor(QtCore.Qt.OpenHandCursor)
            return
        if event.x is None or event.y is None:return
        drag=self.drag
        if abs(event.x-drag['pixel'])<2 and not drag['changed']:return
        x=float(self.ax.transData.inverted().transform((event.x,event.y))[0]);a,b=drag['origin'];lo,hi=drag['bounds'];epsilon=max((hi-lo)*1e-9,1e-9)
        if drag['mode']=='left':a=float(np.clip(x,lo,b-epsilon))
        elif drag['mode']=='right':b=float(np.clip(x,a+epsilon,hi))
        else:
            delta=float(np.clip(x-drag['x'],lo-a,hi-b));a+=delta;b+=delta
        item=drag['item'];item['start']=a;item['end']=b;drag['changed']=True
        patch=item['patch']
        if hasattr(patch,'set_x'):patch.set_x(a);patch.set_width(b-a)
        else:
            vertices=patch.get_xy();vertices[:,0]=np.where(vertices[:,0]==vertices[:,0].min(),a,b);patch.set_xy(vertices)
        item['text'].set_x((a+b)/2)
        if 'update_visibility' in item:item['update_visibility'](self.ax)
        for line,value in zip(self.handles,(a,b)):line.set_xdata([value,value])
        self.canvas.setCursor(QtCore.Qt.ClosedHandCursor if drag['mode']=='move' else QtCore.Qt.SizeHorCursor);self.canvas.draw_idle()
    def cancel_drag(self):
        self.drag=None
        if self.canvas.widgetlock.isowner(self):self.canvas.widgetlock.release(self)
        self.canvas.unsetCursor()
    def release(self,event):
        if event.button!=1 or self.drag is None:return
        drag=self.drag;self.cancel_drag()
        if drag['changed']:
            item=drag['item'];self.workspace.edit_plot_interval(item['key'],item['index'],item['start'],item['end'])
        self.canvas.draw_idle()


class IntervalGestures(QtCore.QObject):
    """Handle Ctrl-drag before plot cursors and existing interval handles."""
    def __init__(self,editor):
        super().__init__(editor.canvas);self.editor=editor;self.drag=None

    def eventFilter(self,watched,event):
        editor=self.editor;pre=editor.workspace;canvas=editor.canvas
        if pre.busy():return False
        if event.type()==QtCore.QEvent.KeyPress and event.key()==QtCore.Qt.Key_Escape and self.drag:
            self.drag['patch'].remove();self.drag=None;canvas.draw_idle();return True
        if event.type()==QtCore.QEvent.KeyPress and event.key()==QtCore.Qt.Key_Delete:
            if watched is pre.fit_list or (editor.active and editor.active[0]=='fit'):
                if editor.active and editor.active[0]=='fit':pre.fit_list.setCurrentRow(editor.active[1])
                pre.remove_fit_region();event.accept();return True
        if watched is not canvas:return False
        kind=event.type()
        if kind==QtCore.QEvent.MouseButtonPress and event.button()==QtCore.Qt.LeftButton and event.modifiers()&QtCore.Qt.ControlModifier:
            if pre.side_tabs.currentIndex()!=2 or pre.channel_tabs.currentIndex()>1 or not pre.channel():return False
            indices=getattr(pre,'_preview_axis_indices',[])
            if 0 not in indices:return False
            ax=canvas.figure.axes[indices.index(0)]
            ratio=canvas.devicePixelRatioF();x=event.pos().x()*ratio;y=(canvas.height()-event.pos().y())*ratio
            if not ax.bbox.contains(x,y):return False
            if pre.toolbar.mode:
                if 'zoom' in str(pre.toolbar.mode).lower():pre.toolbar.zoom()
                else:pre.toolbar.pan()
            editor.deselect();canvas.setFocus()
            start=float(ax.transData.inverted().transform((x,y))[0])
            patch=ax.axvspan(start,start,color='#405f80',alpha=.22)
            self.drag=dict(ax=ax,start=start,pixel=x,patch=patch,target=pre.ctrl_level_target.currentData() if pre.channel_tabs.currentIndex()==0 else 'fit')
            event.accept();return True
        if self.drag and kind in (QtCore.QEvent.MouseMove,QtCore.QEvent.MouseButtonRelease):
            drag=self.drag;ratio=canvas.devicePixelRatioF();x=event.pos().x()*ratio
            ax=drag['ax'];end=float(ax.transData.inverted().transform((np.clip(x,ax.bbox.x0,ax.bbox.x1),0))[0])
            a,b=sorted((drag['start'],end));patch=drag['patch']
            if hasattr(patch,'set_x'):patch.set_x(a);patch.set_width(b-a)
            else:patch.set_xy([[a,0],[a,1],[b,1],[b,0],[a,0]])
            if kind==QtCore.QEvent.MouseButtonRelease:
                self.drag=None;patch.remove()
                if abs(x-drag['pixel'])>=3:pre.selected_span(a,b,target=drag['target'])
            canvas.draw_idle();event.accept();return True
        return False
