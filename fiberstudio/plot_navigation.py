"""Axis wheel zoom and non-conflicting pan while selecting raw intervals."""
import numpy as np
from types import SimpleNamespace
from PyQt5 import QtCore


class AxisWheelGuard(QtCore.QObject):
    """Consume axis zoom events before Qt can scroll an enclosing page."""
    def __init__(self,navigation):
        super().__init__(navigation.canvas);self.navigation=navigation
    def eventFilter(self,watched,event):
        if event.type()==QtCore.QEvent.MouseButtonDblClick and event.button()==QtCore.Qt.LeftButton:
            nav=self.navigation;ratio=nav.canvas.devicePixelRatioF();position=event.pos()
            if nav.edit_axis(SimpleNamespace(x=position.x()*ratio,y=(nav.canvas.height()-position.y())*ratio)):
                event.accept();return True
        if event.type()!=QtCore.QEvent.Wheel:return False
        nav=self.navigation;ratio=nav.canvas.devicePixelRatioF();position=event.pos()
        pointer=SimpleNamespace(x=position.x()*ratio,y=(nav.canvas.height()-position.y())*ratio)
        ax,direction=nav.hit(pointer)
        if ax is None:return False
        delta=event.angleDelta().y()
        if not delta:return False
        nav.scroll(SimpleNamespace(x=pointer.x,y=pointer.y,step=delta/120.,button='up' if delta>0 else 'down'))
        event.accept();return True


class PlotNavigation:
    def __init__(self,canvas,toolbar,auto_bind=False):
        from .legend_sync import install_legend_sync
        install_legend_sync(canvas.figure)
        from .plots import guard_legend_navigation
        guard_legend_navigation(canvas,toolbar)
        if hasattr(toolbar,'_actions'):
            from .figure_editor import install_band_editor
            install_band_editor(toolbar)
        self.canvas=canvas;self.toolbar=toolbar;self.axes=[];self.key=None;self.edited=set();self.callbacks=[];self.pan=None;self.y_keys=[]
        from .plot_popup import install_plot_popup
        if isinstance(canvas,QtCore.QObject):install_plot_popup(canvas,toolbar)
        self.connections=[canvas.mpl_connect(name,callback) for name,callback in (
            ('scroll_event',self.scroll),('button_press_event',self.press),
            ('motion_notify_event',self.motion),('button_release_event',self.release))]
        self.auto_axes=()
        self.wheel_guard=None
        if isinstance(canvas,QtCore.QObject):
            self.wheel_guard=AxisWheelGuard(self);canvas.installEventFilter(self.wheel_guard)
        if auto_bind:self.connections.append(canvas.mpl_connect('draw_event',self.refresh_history))

    def refresh_history(self,event):
        axes=[ax for ax in self.canvas.figure.axes if ax.get_visible() and ax.get_navigate() and ax.axison]
        identities=tuple(id(ax) for ax in axes)
        if identities==self.auto_axes:return
        self.auto_axes=identities;self.prepare(None)
        self.attach(axes,{},[ax.get_ylabel() for ax in axes])

    def hit(self,event):
        if event.x is None or event.y is None:return None,None
        renderer=self.canvas.get_renderer();candidates=[]
        margin=10*self.canvas.devicePixelRatioF() if hasattr(self.canvas,'devicePixelRatioF') else 10
        for ax in self.canvas.figure.axes:
            if not ax.get_visible() or not ax.axison or not ax.get_navigate():continue
            box=ax.bbox
            # Y channel labels are a scrolling/reordering area, not a zoom target.
            for direction,axis in (('x',ax.xaxis),('y',ax.yaxis)):
                tight=axis.get_tightbbox(renderer)
                if direction=='x':
                    near=box.x0<=event.x<=box.x1 and abs(event.y-box.y0)<=margin
                    distance=abs(event.y-box.y0)
                else:
                    ticks=[label.get_window_extent(renderer) for label in axis.get_ticklabels() if label.get_visible()]
                    left=min([box.x0-margin]+[tick.x0 for tick in ticks])
                    right=max([box.x0+margin]+[tick.x1 for tick in ticks])
                    tight=None
                    near=box.y0<=event.y<=box.y1 and left<=event.x<=right
                    distance=abs(event.x-box.x0)
                if near or (tight is not None and tight.contains(event.x,event.y)):
                    candidates.append((distance,ax,direction))
        if not candidates:return None,None
        _,ax,direction=min(candidates,key=lambda item:item[0]);return ax,direction

    def edit_axis(self,event):
        from .axis_editor import edit_axis_at
        return edit_axis_at(self.canvas,self.toolbar,event)

    def scroll(self,event):
        ax,direction=self.hit(event)
        if ax is None or self.pan is not None:return
        step=getattr(event,'step',0) or (1 if event.button=='up' else -1)
        if not np.isfinite(step) or not step:return
        setter=ax.set_xlim if direction=='x' else ax.set_ylim
        limits=ax.get_xlim() if direction=='x' else ax.get_ylim()
        transform=(ax.xaxis if direction=='x' else ax.yaxis).get_transform()
        # Work in transformed coordinates so log and inverted axes remain valid.
        position=ax.transData.inverted().transform((event.x,event.y))[0 if direction=='x' else 1]
        points=transform.transform(np.asarray([limits[0],position,limits[1]],float))
        if not np.isfinite(points).all():return
        scale=1.25**(-float(np.clip(step,-10,10)))
        changed=transform.inverted().transform(points[1]+(points[[0,2]]-points[1])*scale)
        if not np.isfinite(changed).all() or changed[0]==changed[1]:return
        if not self.toolbar._nav_stack():self.toolbar.push_current()
        setter(changed);self.toolbar.push_current();self.canvas.draw_idle()

    def press(self,event):
        if getattr(event,"dblclick",False) and event.button==1:
            self.edit_axis(event);return
        if event.button not in (2,3) or event.inaxes is None or self.toolbar.mode:return
        from .plots import legend_at
        if legend_at(self.canvas.figure,event) is not None:return
        ax=event.inaxes
        cursors=getattr(self.canvas,"cursors",None)
        if event.button==3 and cursors is not None and cursors.hit_cursor(event) is not None:return
        if not ax.get_navigate():return
        if not self.toolbar._nav_stack():self.toolbar.push_current()
        ax.start_pan(event.x,event.y,1);self.pan=(ax,event.button)

    def motion(self,event):
        if self.pan is None or event.x is None or event.y is None:return
        self.pan[0].drag_pan(1,event.key,event.x,event.y);self.canvas.draw_idle()

    def release(self,event):
        if self.pan is None:return
        if event.button!=self.pan[1]:return
        self.pan[0].end_pan();self.pan=None;self.toolbar.push_current();self.canvas.draw_idle()

    def prepare(self,key):
        views={}
        if self.pan is not None:self.pan[0].end_pan();self.pan=None
        same_record=key is not None and self.key is not None and key[0]==self.key[0]
        if same_record:
            for i,ax in enumerate(self.axes):
                if (i,'x') in self.edited:views[i,'x']=ax.get_xlim()
                if key==self.key and (i,'y') in self.edited:views[i,'y']=(ax.get_ylim(),self.y_keys[i])
        else:self.edited.clear()
        if key!=self.key:self.edited={item for item in self.edited if same_record and item[1]=='x'}
        for ax,cid in self.callbacks:ax.callbacks.disconnect(cid)
        self.callbacks=[];self.axes=[];self.key=key
        return views

    def attach(self,axes,views,y_keys):
        self.axes=list(axes);self.y_keys=list(y_keys)
        # Force initial autoscaling before observing changes made by the user.
        for ax in axes:
            ax._fiber_original_view=dict(x=tuple(ax.get_xlim()),y=tuple(ax.get_ylim()),
                                         xscale=ax.get_xscale(),yscale=ax.get_yscale())
        self.toolbar.update();self.toolbar.push_current()
        for i,ax in enumerate(axes):
            if (i,'x') in views:ax.set_xlim(views[i,'x'])
            if (i,'y') in views and views[i,'y'][1]==y_keys[i]:ax.set_ylim(views[i,'y'][0])
        if views:self.toolbar.push_current()
        for i,ax in enumerate(axes):
            for direction in ('x','y'):
                cid=ax.callbacks.connect(direction+'lim_changed',lambda _,i=i,d=direction:self.edited.add((i,d)))
                self.callbacks.append((ax,cid))


class PlotShortcutTarget:
    """Shared view shortcuts for research plots without time Cursor controls."""
    supports_cursors=False
    def __init__(self,canvas,toolbar):
        self.canvas=canvas;self.toolbar=toolbar;canvas.setFocusPolicy(QtCore.Qt.StrongFocus)
    def axes(self):return [ax for ax in self.canvas.figure.axes if ax.get_visible() and ax.axison and ax.get_navigate() and not hasattr(ax,'_colorbar')]
    def entries(self,kind='any'):return []
    def fetch(self,*_):return False
    def zoom_x(self,*args):
        from .plot_cursors import CursorManager
        return CursorManager.zoom_x(self,*args)
    def optimize_y(self):
        from .plot_cursors import CursorManager
        return CursorManager.optimize_y(self)
    def copy_image(self):
        from PyQt5 import QtWidgets as W
        W.QApplication.clipboard().setPixmap(self.canvas.grab())
