"""View-local Spike2-style cursors; time coordinates are stored in seconds."""
import copy
import numpy as np
from PyQt5 import QtCore,QtWidgets as W
from .display import WrappingLabel
from matplotlib.lines import Line2D
from matplotlib.transforms import ScaledTranslation
from .time_display import format_time,parse_time

PALETTE=['#7461a0','#347e90','#a46745','#718b44','#af617b','#4e709b','#a28a36','#548c75','#936b9f','#766b61']


def visible_y_bounds(ax):
    left,right=sorted(ax.get_xlim());values=[]
    def collect(vertices):
        vertices=np.asarray(vertices,float)
        if vertices.ndim!=2 or vertices.shape[1]!=2 or not len(vertices):return
        x,y=vertices.T;finite=np.isfinite(x)&np.isfinite(y)
        keep=finite&(x>=left)&(x<=right);values.extend(y[keep].tolist())
        if len(x)>1:
            good=finite[:-1]&finite[1:]&(x[:-1]!=x[1:])
            for boundary in (left,right):
                mask=good&(np.minimum(x[:-1],x[1:])<=boundary)&(np.maximum(x[:-1],x[1:])>=boundary)
                values.extend((y[:-1][mask]+(y[1:][mask]-y[:-1][mask])*(boundary-x[:-1][mask])/(x[1:][mask]-x[:-1][mask])).tolist())
    for line in ax.lines:
        if getattr(line,'_fiber_autoscale_exclude',False):continue
        if line.get_visible() and not (line.get_gid() or '').startswith('cursor-') and line.get_transform()==ax.transData:collect(line.get_xydata())
    for collection in ax.collections:
        if collection.get_visible() and collection.get_transform()==ax.transData:
            for path in collection.get_paths():collect(path.vertices)
    for image in ax.images:
        if image.get_visible():values.extend(image.get_extent()[2:])
    values=np.asarray(values,float);values=values[np.isfinite(values)]
    if ax.get_yscale()=='log':values=values[values>0]
    return (float(values.min()),float(values.max())) if len(values) else None


class CursorManager(QtCore.QObject):
    changed=QtCore.pyqtSignal(str,int,float)
    def __init__(self,canvas,toolbar,language=lambda:'zh'):
        super().__init__(canvas);self.canvas=canvas;self.toolbar=toolbar;self.language=language
        self.states={};self.scope='empty';self.factor=1.;self.unit='s';self.axis_keys=[];self.time_view=True
        self.artists=[];self.signature=None;self.last_mouse=None;self.drag=None;self.rendering=False;self.position_history={}
        self.visibility={'v':True,'h':True}
        for name,callback in (('draw_event',self.on_draw),('motion_notify_event',self.motion),('button_press_event',self.press),('button_release_event',self.release),('figure_leave_event',self.leave)):
            canvas.mpl_connect(name,callback)
        canvas.setFocusPolicy(QtCore.Qt.StrongFocus)
    def axes(self):return [ax for ax in self.canvas.figure.axes if ax.axison and (ax.get_visible() or getattr(ax,'_fiber_popped_out',False)) and ax.get_navigate() and (getattr(ax,"_fiber_time_axis",False) or ax.get_xlabel().startswith("Time"))]
    def state(self):return self.states.setdefault(self.scope,{'v':{},'h':{}})
    def set_context(self,scope,factor=1.,unit='s',axis_keys=None,time_view=True):
        keys=list(axis_keys or [])
        changed=(scope,self.factor,self.unit,self.axis_keys)!=(self.scope,float(factor),unit,keys)
        if changed:self.release_drag()
        self.scope=str(scope);self.factor=float(factor);self.unit=unit;self.axis_keys=keys;self.time_view=time_view
        if changed:self.signature=None
    def axis_key(self,index):return self.axis_keys[index] if index<len(self.axis_keys) else str(index)
    def on_draw(self,*_):
        signature=(self.scope,self.factor,tuple(id(ax) for ax in self.axes()),tuple(self.axis_keys))
        if signature!=self.signature and not self.rendering:self.render()
    def clear_artists(self):
        for item in self.artists:
            if item.get('visibility_callback') is not None:item['ax'].callbacks.disconnect(item['visibility_callback'])
            for artist in item['artists']:
                try:artist.remove()
                except (ValueError,NotImplementedError):pass
        self.artists=[]
    def render(self):
        if self.rendering:return
        self.rendering=True
        try:
            self.clear_artists();axes=self.axes();state=self.state()
            for direction in ('v','h'):
                if not self.visibility[direction]:continue
                for number,record in state[direction].items():
                    number=int(number)
                    if direction=='v' and number==0 and not self.time_view:continue
                    targets=axes if direction=='v' else [ax for i,ax in enumerate(axes) if self.axis_key(i)==record['axis']]
                    for ax in targets:self.add_artists(ax,direction,number,record)
            self.signature=(self.scope,self.factor,tuple(id(ax) for ax in axes),tuple(self.axis_keys))
        finally:self.rendering=False
        self.canvas.draw_idle()
    def add_artists(self,ax,direction,number,record):
        value=record['value']/self.factor if direction=='v' else record['value'];color=PALETTE[number]
        if direction=='v':
            transform=ax.get_xaxis_transform();line=Line2D([value,value],[0,1],transform=transform,color=color,ls='--',lw=1,zorder=11)
            labels=[ax.text(value,0,str(number),transform=transform+ScaledTranslation(4/72,3/72,ax.figure.dpi_scale_trans),ha='left',va='bottom'),ax.text(value,1.10,f'{number}  x='+format_time(record['value'],self.unit)+('' if self.unit=='hh:mm:ss' else ' '+self.unit),transform=transform,ha='left',va='bottom')]
        else:
            transform=ax.get_yaxis_transform();line=Line2D([0,1],[value,value],transform=transform,color=color,ls='--',lw=1,zorder=11)
            labels=[ax.text(.01,value,str(number),transform=transform,ha='left',va='center'),ax.text(.99,value,str(number),transform=transform,ha='right',va='center'),ax.text(.12,value,f'y={value:.6g}',transform=transform,ha='left',va='bottom')]
        line.set_gid(f'cursor-{direction}{number}');ax.add_artist(line);line.set_clip_path(ax.patch)
        for text in labels:
            text.set(color=color,fontsize=8,zorder=12,clip_on=direction=='h',in_layout=False,bbox=dict(facecolor='white',edgecolor='none',alpha=.8,pad=.4));text.set_gid(f'cursor-{direction}{number}')
        item=dict(ax=ax,direction=direction,number=number,line=line,labels=labels,artists=[line]+labels)
        if direction=='v':
            # Reserve a fixed header height. Moving data-coordinate labels must
            # never make constrained_layout resize the plotting area.
            anchor=ax.text(.5,1.10,'0',transform=ax.transAxes,ha='center',va='bottom',fontsize=9,alpha=0,in_layout=True)
            item['artists'].append(anchor)
            def update_visibility(axis):
                lo,hi=sorted(axis.get_xlim());visible=lo<=line.get_xdata()[0]<=hi
                for label in labels:label.set_visible(visible)
                self.align_vertical_labels(item)
            item['visibility_callback']=ax.callbacks.connect('xlim_changed',update_visibility)
            update_visibility(ax)
        self.artists.append(item)

    def align_vertical_labels(self,item):
        ax=item['ax'];x=item['line'].get_xdata()[0]
        pixel=ax.get_xaxis_transform().transform((x,0))[0]
        right=pixel>(ax.bbox.x0+ax.bbox.x1)*.5
        item['labels'][-1].set_ha('right' if right else 'left')
        item['labels'][0].set_ha('right' if right else 'left')
        item['labels'][0].set_transform(ax.get_xaxis_transform()+ScaledTranslation((-4 if right else 4)/72,3/72,ax.figure.dpi_scale_trans))
    def leave(self,event):self.last_mouse=None

    def mouse_position(self,ax):
        if self.last_mouse is not None and ax.bbox.contains(self.last_mouse.x,self.last_mouse.y):
            return ax.transData.inverted().transform((self.last_mouse.x,self.last_mouse.y))
        return np.array([np.mean(ax.get_xlim()),np.mean(ax.get_ylim())])
    def fetch(self,direction,number):
        if direction not in ('v','h') or not 0<=number<=9 or (direction=='v' and number==0 and not self.time_view):return False
        axes=self.axes()
        if not axes:return False
        ax=next((item for item in axes if self.last_mouse is not None and item.bbox.contains(self.last_mouse.x,self.last_mouse.y)),axes[0])
        x,y=self.mouse_position(ax);value=float(x*self.factor if direction=='v' else y)
        if not np.isfinite(value):return False
        record=dict(value=value)
        if direction=='h':record['axis']=self.axis_key(axes.index(ax))
        self.state()[direction][str(number)]=record;self.render();self.changed.emit(direction,number,value);return True
    def hit_cursor(self,event):
        tolerance=8*self.canvas.devicePixelRatioF();hits=[]
        for item in self.artists:
            label_hit=any(label.contains(event)[0] for label in item['labels'])
            if item['ax'] is not event.inaxes and not label_hit:continue
            record=self.state()[item['direction']][str(item['number'])]
            value=record['value']/self.factor if item['direction']=='v' else record['value']
            pixel=item['ax'].transData.transform((value,0) if item['direction']=='v' else (0,value))[0 if item['direction']=='v' else 1]
            distance=abs((event.x if item['direction']=='v' else event.y)-pixel)
            if (item['ax'] is event.inaxes and distance<=tolerance) or label_hit:hits.append((distance,item))
        return min(hits,key=lambda x:x[0])[1] if hits else None

    def press(self,event):
        if event.button not in (1,3) or self.toolbar.mode or not self.canvas.widgetlock.available(self):return
        item=self.hit_cursor(event)
        if item is None:return
        if event.button==3:
            menu=W.QMenu(self.canvas)
            menu.addAction('Set Position…' if self.language()!='zh' else '设置位置 Set Position…',lambda:self.position_dialog(item['direction'],item['number']))
            if item['direction']=='v' and hasattr(self,'add_event_callback'):
                menu.addAction('新增事件…' if self.language()=='zh' else 'Add event…',lambda:self.add_event_callback(float(self.state()['v'][str(item['number'])]['value'])))
            menu.addAction('Remove cursor' if self.language()!='zh' else '删除Cursor',lambda:self.remove(item['direction'],item['number']))
            popup=getattr(self.canvas,'plot_popup',None)
            if popup is not None:menu.addSeparator();popup.add_action(menu)
            point=QtCore.QPoint(round(event.x/self.canvas.devicePixelRatioF()),round(self.canvas.height()-event.y/self.canvas.devicePixelRatioF()))
            menu.exec_(self.canvas.mapToGlobal(point));return
        self.drag=item;self.canvas.widgetlock(self);self.canvas.setFocus()

    def set_position(self,direction,number,text):
        record=self.state()[direction].get(str(number))
        if record is None:return False
        value=parse_time(text,self.unit) if direction=='v' else float(text)
        if not np.isfinite(value):raise ValueError('Position must be finite')
        record['value']=float(value);self.render();self.changed.emit(direction,number,float(value));return True

    def position_dialog(self,direction,number):
        record=self.state()[direction].get(str(number))
        if record is None:return
        dialog=W.QDialog(self.canvas.window());dialog.setWindowTitle(('设置Cursor位置 ' if self.language()=='zh' else 'Set cursor position ')+direction.upper()+str(number))
        layout=W.QVBoxLayout(dialog);row=W.QHBoxLayout();layout.addLayout(row)
        row.addWidget(W.QLabel('Cursor Position'))
        editor=W.QComboBox();editor.setEditable(True);editor.setMinimumWidth(230)
        history=self.position_history.get((direction,self.unit),[]);editor.addItems(history)
        editor.setEditText(format_time(record['value'],self.unit) if direction=='v' else f"{record['value']:.12g}")
        row.addWidget(editor);row.addWidget(W.QLabel(self.unit if direction=='v' else 'Y'))
        error=WrappingLabel();error.setWordWrap(True);layout.addWidget(error)
        buttons=W.QDialogButtonBox(W.QDialogButtonBox.Ok|W.QDialogButtonBox.Cancel);layout.addWidget(buttons)
        def accept():
            try:
                self.set_position(direction,number,editor.currentText())
                self.position_history[direction,self.unit]=list(dict.fromkeys([editor.currentText()]+history))[:10];dialog.accept()
            except (ValueError,KeyError):error.setText(('请输入有效数值；时分秒可用34:55.9或00:34:55.9。' if self.language()=='zh' else 'Enter a finite number; hms accepts 34:55.9 or 00:34:55.9.'))
        buttons.accepted.connect(accept);buttons.rejected.connect(dialog.reject)
        dialog.exec_()
    def motion(self,event):
        self.last_mouse=event
        if self.drag is None or event.x is None or event.y is None:return
        item=self.drag;ax=item['ax'];x,y=ax.transData.inverted().transform((event.x,event.y))
        direction=item['direction'];value=float(np.clip(x,*sorted(ax.get_xlim()))*self.factor if direction=='v' else np.clip(y,*sorted(ax.get_ylim())))
        if not np.isfinite(value):return
        self.state()[direction][str(item['number'])]['value']=value
        for artist in self.artists:
            if artist['direction']!=direction or artist['number']!=item['number']:continue
            displayed=value/self.factor if direction=='v' else value
            if direction=='v':
                artist['line'].set_xdata([displayed,displayed])
                for text in artist['labels']:text.set_x(displayed)
                artist['labels'][-1].set_text(str(item['number'])+'  x='+format_time(value,self.unit)+('' if self.unit=='hh:mm:ss' else ' '+self.unit))
                self.align_vertical_labels(artist)
            else:
                artist['line'].set_ydata([displayed,displayed])
                for text in artist['labels']:text.set_y(displayed)
                artist['labels'][-1].set_text(f'y={displayed:.6g}')
        self.changed.emit(direction,item['number'],value);self.canvas.draw_idle()
    def release_drag(self):
        self.drag=None
        if self.canvas.widgetlock.isowner(self):self.canvas.widgetlock.release(self)
    def release(self,event):
        if event.button==1:self.release_drag()
    def entries(self,kind='any'):
        result=[];axes=self.axes();visible_keys=[self.axis_key(i) for i in range(len(axes))]
        for direction in ('v','h'):
            if kind not in ('any',direction):continue
            for number,record in sorted(self.state()[direction].items(),key=lambda item:int(item[0])):
                if direction=='v' and int(number)==0 and not self.time_view:continue
                if direction=='h' and record['axis'] not in visible_keys:continue
                label=f'{direction.upper()}{number} = {record["value"]:.10g}'+(' s' if direction=='v' else f' [{record["axis"]}]')
                result.append(dict(label=label,value=record['value'],direction=direction,number=int(number),scope=self.scope))
        return result
    def zoom_x(self,factor,anchor):
        axes=self.axes();visited=set();self.toolbar.push_current()
        for ax in axes:
            siblings=set(ax.get_shared_x_axes().get_siblings(ax))
            if visited & siblings:continue
            visited|=siblings;left,right=ax.get_xlim();center=left if anchor=='left' else (left+right)*.5
            ax.set_xlim(center+(left-center)*factor,center+(right-center)*factor)
        self.toolbar.push_current();self.canvas.draw_idle()
    def optimize_y(self):
        self.toolbar.push_current()
        for ax in self.axes():
            bounds=visible_y_bounds(ax)
            if bounds is None:continue
            lo,hi=bounds;inverted=ax.yaxis_inverted()
            if ax.get_yscale()=='log':
                lo,hi=np.log([lo,hi]);margin=max((hi-lo)*.04,1e-6);limits=np.exp([lo-margin,hi+margin])
            else:
                margin=max((hi-lo)*.04,abs(lo)*1e-6,1e-9);limits=[lo-margin,hi+margin]
            ax.set_ylim(limits[::-1] if inverted else limits)
        self.toolbar.push_current();self.canvas.draw_idle()
    def copy_image(self):W.QApplication.clipboard().setPixmap(self.canvas.grab())
    def populate_menu(self,menu):
        menu.clear()
        for direction,title in (('v','纵向 Cursor' if self.language()=='zh' else 'Vertical cursors'),('h','横向 Cursor' if self.language()=='zh' else 'Horizontal cursors')):
            child=menu.addMenu(title)
            for number in range(10):
                if direction=='v' and number==0 and not self.time_view:continue
                shortcut=f'Ctrl+{number}' if direction=='v' else f'Alt+{number}' if number else ''
                action=child.addAction(f'{direction.upper()}{number}  {shortcut}');action.setCheckable(True);action.setChecked(str(number) in self.state()[direction])
                action.triggered.connect(lambda _,d=direction,n=number:self.fetch(d,n))
        remove=menu.addMenu('删除 Cursor' if self.language()=='zh' else 'Remove cursor')
        for direction in ('v','h'):
            for number in list(self.state()[direction]):
                action=remove.addAction(direction.upper()+number);action.triggered.connect(lambda _,d=direction,n=number:self.remove(d,n))
        action=menu.addAction('清除全部' if self.language()=='zh' else 'Clear all');action.triggered.connect(self.clear)
    def add_toolbar_menu(self):
        button=W.QToolButton();button.setText('Cursor');button.setPopupMode(W.QToolButton.InstantPopup)
        menu=W.QMenu(button);button.setMenu(menu);menu.aboutToShow.connect(lambda:self.populate_menu(menu));self.toolbar.addWidget(button);return button
    def remove(self,direction,number):
        self.state()[direction].pop(str(number),None);self.render();self.changed.emit(direction,int(number),float('nan'))
    def clear(self):
        for direction in ('v','h'):
            for number in list(self.state()[direction]):self.remove(direction,number)
    def snapshot(self):return copy.deepcopy(self.states)
    def restore(self,states):
        self.states={}
        for scope,state in (states or {}).items():
            restored={'v':{},'h':{}}
            for direction in ('v','h'):
                for number,record in state.get(direction,{}).items():
                    try:
                        if str(int(number))==str(number) and 0<=int(number)<=9 and np.isfinite(record['value']):restored[direction][str(number)]=dict(record)
                    except (ValueError,TypeError,KeyError):pass
            self.states[str(scope)]=restored
        self.signature=None;self.render()
