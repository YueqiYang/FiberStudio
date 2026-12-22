"""Processed multi-channel preview with independent display selection and ordering."""
import copy
import re
import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets as W
from matplotlib.figure import Figure
from .appearance import FigureCanvasQTAgg
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
from .display import WrappingLabel, NoWheelComboBox, ChannelChoices, DraggableChannel, HorizontalStrip
from .plots import style_axis, reduce_trace, apply_plot_font
from .core import preview_color
from .plot_navigation import PlotNavigation
from .plot_cursors import CursorManager
from .plot_viewport import PlotViewport


def default_preview_order(channels):
    def natural(text):return tuple((1,int(part)) if part.isdigit() else (0,part.casefold()) for part in re.split(r'(\d+)',text))
    def wavelength(name):
        values=re.findall(r'(?<!\d)([4-7]\d{2})(?!\d)',name)
        return int(values[-1]) if values else 10000
    def key(channel):
        ratio=bool(channel.derived_from) or 'ratio' in channel.name.casefold()
        wave=wavelength(channel.derived_from) if channel.derived_from else 470 if ratio else wavelength(channel.name)
        return natural(channel.region),wave,1 if ratio else 0,natural(channel.name)
    return [c.name for c in sorted(channels,key=key)]
from .time_display import TIME_MODES, apply_time_display, TimeAxisControl


SUFFIXES={'processed':(' | processed',),'dff':(' | dF_F0',' | dR_R0'),'z':(' | zscore',)}


def final_channel_columns(table,channels):
    """Match final columns to configured channel names, including in-place Ratio names."""
    result={}
    if table is None:return result
    for channel in channels:
        metrics={}
        for metric,suffixes in SUFFIXES.items():
            match=next((name for name in table if
                (name.startswith(channel.name+' | ') or name.startswith(channel.name+' / '))
                and name.endswith(suffixes)),None)
            if match is not None:metrics[metric]=match
        if metrics:result[channel.name]=metrics
    return result


class PreviewCanvas(FigureCanvasQTAgg):
    def __init__(self,figure,panel):
        super().__init__(figure);self.panel=panel;self.setAcceptDrops(True)
    def wheelEvent(self,event):
        # AxisWheelGuard has already consumed actual axis zooms.
        bar=self.panel.scroll.verticalScrollBar()
        pixels=event.pixelDelta().y()
        movement=pixels if pixels else event.angleDelta().y()/120.*bar.singleStep()*W.QApplication.wheelScrollLines()
        if movement:
            bar.setValue(bar.value()-round(movement));event.accept()
        else:event.ignore()
    def dragEnterEvent(self,event):
        key=bytes(event.mimeData().data(DraggableChannel.mime_type)).decode('utf-8')
        if key in self.panel.order:event.acceptProposedAction()
    def dragMoveEvent(self,event):self.dragEnterEvent(event)
    def dropEvent(self,event):
        key=bytes(event.mimeData().data(DraggableChannel.mime_type)).decode('utf-8')
        if key in self.panel.order:
            self.panel.drop_at(key,(self.height()-event.pos().y())*self.devicePixelRatioF())
            event.acceptProposedAction()


class AxisChannelDrag:
    def __init__(self,panel):
        self.panel=panel;self.canvas=panel.canvas;self.drag=None
        for name,callback in (('button_press_event',self.press),('motion_notify_event',self.motion),('button_release_event',self.release)):
            self.canvas.mpl_connect(name,callback)
    def press(self,event):
        if event.button!=1 or self.panel.toolbar.mode or not self.canvas.widgetlock.available(self):return
        for ax in self.panel.figure.axes:
            if getattr(ax,'_channel_key',None) and ax.yaxis.label.contains(event)[0]:
                self.drag=(ax._channel_key,event.x,event.y,ax.yaxis.label,ax.yaxis.label.get_color())
                self.canvas.widgetlock(self);self.canvas.setCursor(QtCore.Qt.ClosedHandCursor)
                ax.yaxis.label.set_color('#a16e54');self.canvas.draw_idle();return
    def motion(self,event):
        if self.drag is not None:return
        hit=any(getattr(ax,'_channel_key',None) and ax.yaxis.label.contains(event)[0] for ax in self.panel.figure.axes)
        if hit:self.canvas.setCursor(QtCore.Qt.OpenHandCursor)
        elif not self.canvas.widgetlock.locked():self.canvas.unsetCursor()
    def release(self,event):
        if event.button!=1 or self.drag is None:return
        key,x,y,label,color=self.drag;self.drag=None
        if self.canvas.widgetlock.isowner(self):self.canvas.widgetlock.release(self)
        self.canvas.unsetCursor();label.set_color(color)
        if event.y is not None and event.x is not None and abs(event.y-y)+abs(event.x-x)>3:
            self.panel.drop_at(key,event.y)
        self.canvas.draw_idle()


class MultiChannelPreview(W.QWidget):
    def __init__(self,workspace):
        super().__init__();self.workspace=workspace;self.loading=False;self.states={};self.order=[];self.checks={};self.columns={};self.signature=None;self.bindings=[]
        layout=W.QVBoxLayout(self);layout.setContentsMargins(3,3,3,3)
        from .display import WrappingChannelChoices
        controls=WrappingChannelChoices();row=controls.layout()
        label=self.label('结果类型','Result type');label.setWordWrap(False);row.addWidget(label)
        self.metric=NoWheelComboBox();self.metric.setMinimumContentsLength(16);self.metric.setSizeAdjustPolicy(W.QComboBox.AdjustToContents);self.metric.setSizePolicy(W.QSizePolicy.Minimum,W.QSizePolicy.Fixed);row.addWidget(self.metric)
        self.all_channels=W.QCheckBox();row.addWidget(self.all_channels)
        self.show_events=W.QCheckBox();self.bindings.append((self.show_events,'显示事件','Show events'));row.addWidget(self.show_events)
        self.show_events.toggled.connect(lambda *_:self.refresh(True))
        self.all_channels.toggled.connect(self.select_all_channels)
        self.choices=controls;self.choice_layout=row
        self.choices.orderChanged.connect(self.reorder)
        self.strip=controls;layout.addWidget(self.strip)
        layout.addWidget(self.label('勾选仅控制显示；拖动勾选区通道名或曲线左侧Y轴通道名调整上下顺序。','Checks control display only. Drag a channel name here or on the left Y axis to reorder panels.'))
        self.figure=Figure(figsize=(10,6),facecolor='white');self.canvas=PreviewCanvas(self.figure,self)
        self.toolbar=NavigationToolbar2QT(self.canvas,self);self.axis_drag=AxisChannelDrag(self)
        self.navigation=PlotNavigation(self.canvas,self.toolbar)
        self.canvas.cursors=CursorManager(self.canvas,self.toolbar,lambda:self.workspace.host.lang);self.canvas.cursors.add_toolbar_menu()
        from .event_editor import add_event
        self.canvas.cursors.add_event_callback=lambda onset:add_event(self.workspace,onset)
        self.unit=NoWheelComboBox();self.unit.addItems(TIME_MODES);self.unit.setCurrentText('s');self.toolbar.addWidget(self.unit)
        self.time_axis=TimeAxisControl(self.canvas,self.unit.currentText,self.unit.setCurrentText,lambda:self.workspace.host.lang)
        layout.addWidget(self.toolbar)
        self.viewport=PlotViewport(self.canvas,lambda:self.workspace.host.lang)
        self.scroll=W.QScrollArea();self.scroll.setWidgetResizable(True);self.scroll.setFrameShape(W.QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff);self.scroll.setWidget(self.viewport);layout.addWidget(self.scroll,1)
        self.viewport.dock_horizontal(layout)
        self.metric.currentIndexChanged.connect(self.metric_changed);self.unit.currentTextChanged.connect(lambda *_:self.refresh(True))
        self.translate()

    def tx(self,zh,en):return self.workspace.tx(zh,en)
    def label(self,zh,en):
        label=WrappingLabel();label.setWordWrap(True);self.bindings.append((label,zh,en));return label
    def state(self):
        record=self.workspace.record();path=record['config'].path if record else ''
        return self.states.setdefault(path,dict(order=[],checked={},metric='dff',custom_order=False))
    def translate(self):
        for widget,zh,en in self.bindings:widget.setText(self.tx(zh,en))
        self.refresh(True)
    def available_metrics(self):
        available=[key for key in ('dff','z') if any(key in cols for cols in self.columns.values())]
        return available or (['processed'] if self.columns else [])
    def metric_changed(self,*_):
        if self.loading:return
        self.state()['metric']=self.metric.currentData();self.refresh(True)
    def select_all_channels(self,checked):
        if self.loading:return
        for name,box in self.checks.items():
            if box.isEnabled():self.state()['checked'][name]=checked
        self.refresh(True)

    def checked_changed(self,*_):
        if self.loading:return
        state=self.state()
        state['checked'].update({name:box.isChecked() for name,box in self.checks.items()});self.refresh(True)
    def reorder(self,order):
        if set(order)!=set(self.order):return
        self.order=list(order);self.state()['order']=list(order);self.state()['custom_order']=True;self.refresh(True)
    def drop_at(self,key,y):
        axes=[ax for ax in self.figure.axes if getattr(ax,'_channel_key',None) and ax._channel_key!=key]
        if key not in self.order or not axes:return
        index=sum(y<(ax.bbox.y0+ax.bbox.y1)/2 for ax in axes)
        order=[name for name in self.order if name!=key]
        position=order.index(axes[index]._channel_key) if index<len(axes) else order.index(axes[-1]._channel_key)+1
        order.insert(position,key);self.reorder(order)

    def showEvent(self,event):
        super().showEvent(event);self.refresh(True)

    def refresh(self,force=False):
        if not self.isVisible():self.signature=None;return
        if getattr(self.workspace.host,"_restoring_project",False):return
        record=self.workspace.record();config=record['config'] if record else None;table=record.get('result') if record else None
        state=self.state()
        signature=(config.path if config else '',id(table),tuple((c.name,c.enabled) for c in config.channels) if config else (),
            tuple(state['order']),tuple(sorted(state['checked'].items())),state.get('metric'),self.unit.currentText(),self.workspace.host.lang,self.workspace.host.plot_font_size)
        if not force and signature==self.signature:return
        self.columns=final_channel_columns(table,config.channels) if config else {}
        default=default_preview_order(config.channels) if config else []
        self.order=[name for name in state['order'] if name in self.columns] if state.get('custom_order',bool(state['order'])) else []
        self.order += [name for name in default if name in self.columns and name not in self.order]
        if self.order:state['order']=list(self.order)
        for name in self.order:state['checked'].setdefault(name,True)
        available=self.available_metrics();metric=state.get('metric')
        if metric not in available:metric=available[0] if available else None
        if metric is not None:state['metric']=metric
        self.loading=True
        self.metric.clear()
        labels={'dff':'ΔF/F0 / ΔR/R0','z':'Z-score','processed':self.tx('最终信号','Final signal')}
        for key in available:self.metric.addItem(labels[key],key)
        self.metric.setCurrentIndex(self.metric.findData(metric));self.metric.setEnabled(len(available)>1)
        for box in self.choices.channel_widgets():
            self.choice_layout.removeWidget(box);box.hide();box.deleteLater()
        self.checks={}
        for name in self.order:
            box=DraggableChannel(name,name,self.choices);box.setChecked(state['checked'][name]);box.setEnabled(metric in self.columns[name])
            box.setToolTip(self.tx('拖动排序；勾选仅控制显示','Drag to reorder; check controls display only') if box.isEnabled() else self.tx('该通道未计算此指标','This metric was not calculated for this channel'))
            box.toggled.connect(self.checked_changed);self.choice_layout.addWidget(box);self.checks[name]=box
        self.all_channels.setText(self.tx('全部通道','All channels'))
        enabled=[box for box in self.checks.values() if box.isEnabled()]
        self.all_channels.blockSignals(True);self.all_channels.setChecked(bool(enabled) and all(box.isChecked() for box in enabled));self.all_channels.setEnabled(bool(enabled));self.all_channels.blockSignals(False)
        self.loading=False;self.strip.sync_height()
        selected=[name for name in self.order if state['checked'][name] and metric in self.columns[name]]
        self.draw(record,selected,metric)
        # Choice normalization above is part of the cached state as well.
        self.signature=(config.path if config else '',id(table),tuple((c.name,c.enabled) for c in config.channels) if config else (),
            tuple(state['order']),tuple(sorted(state['checked'].items())),state.get('metric'),self.unit.currentText(),self.workspace.host.lang,self.workspace.host.plot_font_size)

    def draw(self,record,selected,metric):
        path=record['config'].path if record else '';key=(path,'multi:'+str(metric))
        old_axes=list(self.figure.axes);old_views={getattr(ax,'_channel_key',''):ax.get_ylim() for i,ax in enumerate(old_axes) if (i,'y') in self.navigation.edited}
        x_view=next((ax.get_xlim() for i,ax in enumerate(old_axes) if (i,'x') in self.navigation.edited),None)
        same=self.navigation.key==key;self.navigation.prepare(key);self.figure.clear()
        self.canvas.setMinimumHeight(max(270,len(selected)*max(150,self.workspace.host.plot_font_size*15)))
        self.figure.set_layout_engine('constrained')
        if not selected:
            ax=self.figure.add_subplot(111);ax.set_axis_off()
            message=self.tx('请先执行③，生成最终输出结果。','Run step 3 to generate final outputs.') if not self.columns else self.tx('请勾选要显示且已计算该指标的通道。','Select channels with a calculated result for this metric.')
            ax.text(.5,.5,message,ha='center',va='center',transform=ax.transAxes,color='#8fa3b2');axes=[]
        else:
            axes=np.atleast_1d(self.figure.subplots(len(selected),1,sharex=True));table=record['result'];time=table['Time(s)'].to_numpy(float)
            for i,(ax,name) in enumerate(zip(axes,selected)):
                column=self.columns[name][metric]
                color=preview_color(record['frame'],name) or ['#405f80','#748b77','#a16e54','#887a98'][i%4]
                from .plots import adaptive_line
                adaptive_line(ax,time,table[column].to_numpy(float),color=color,lw=.85);style_axis(ax);ax.tick_params(labelbottom=True);ax._channel_key=name
                unit='Z-score' if metric=='z' else (r'$\Delta R/R_0$' if column.endswith(' | dR_R0') else r'$\Delta F/F_0$') if metric=='dff' else self.tx('最终信号','Final signal')
                ax.set_ylabel(name+'\n'+unit,rotation=0,ha='right',va='center',labelpad=12)
            axes[-1].set_xlabel('Time (s)');apply_plot_font(self.figure,self.workspace.host.plot_font_size)
            if self.show_events.isChecked():
                from .pretreat import arrays
                from .event_display import draw_events
                event_time,events=arrays(record['frame'],record['config'])
                draw_events(axes,event_time,events)
            apply_time_display(axes,self.unit.currentText(),force=True)
        self.navigation.attach(axes,{},selected)
        if same:
            # Save the actual data extent as Home before restoring the user's view.
            for ax,name in zip(axes,selected):
                if name in old_views:ax.set_ylim(old_views[name])
            if len(axes) and x_view is not None:axes[0].set_xlim(x_view)
            if old_views or x_view is not None:self.toolbar.push_current()
            self.navigation.edited.update((i,'y') for i,name in enumerate(selected) if name in old_views)
            if x_view is not None:self.navigation.edited.update((i,'x') for i in range(len(selected)))
        scope='multi:'+path+'|'+(record['config'].unit+'|'+record['config'].time_col if record else '')
        self.canvas.cursors.set_context(scope,unit=self.unit.currentText(),axis_keys=[name+':'+str(metric) for name in selected])
        self.canvas.draw_idle()

    def snapshot(self):return dict(files=copy.deepcopy(self.states),unit=self.unit.currentText(),show_events=self.show_events.isChecked(),cursors=self.canvas.cursors.snapshot())
    def restore(self,state):
        self.show_events.setChecked(state.get('show_events',False))
        self.states=copy.deepcopy(state.get('files',{}));self.unit.setCurrentText(state.get('unit','s'))
        self.canvas.cursors.restore(state.get('cursors',{}));self.signature=None;self.refresh(True)
