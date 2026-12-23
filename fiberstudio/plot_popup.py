"""Per-axes plot windows; edits return to their originating subplot."""
import copy
from types import SimpleNamespace
import numpy as np
from PyQt5 import QtCore,QtGui,QtWidgets as W
from matplotlib.figure import Figure
from .appearance import FigureCanvasQTAgg
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
from matplotlib.cbook import CallbackRegistry


def copy_style(source,target):
    for name in ('label','visible','alpha','zorder','color','linestyle','linewidth','drawstyle','marker','markersize','markeredgecolor','markeredgewidth','markerfacecolor','facecolor','edgecolor','hatch','cmap','clim','interpolation'):
        get=getattr(source,'get_'+name,None);put=getattr(target,'set_'+name,None)
        if get is not None and put is not None:put(get())


def apply_axis(source,target):
    for direction in ('x','y'):
        getattr(target,'set_'+direction+'scale')(getattr(source,'get_'+direction+'scale')())
        getattr(target,'set_'+direction+'lim')(getattr(source,'get_'+direction+'lim')())
        original=getattr(source,direction+'axis');axis=getattr(target,direction+'axis')
        for kind in ('major','minor'):
            getattr(axis,'set_'+kind+'_locator')(copy.copy(getattr(original,'get_'+kind+'_locator')()))
            getattr(axis,'set_'+kind+'_formatter')(copy.copy(getattr(original,'get_'+kind+'_formatter')()))
        getattr(target,'set_'+direction+'label')(getattr(source,'get_'+direction+'label')())
        axis.label.set_fontproperties(original.label.get_fontproperties().copy());axis.label.set_color(original.label.get_color())
    target.set_title(source.get_title());target.title.set_fontproperties(source.title.get_fontproperties().copy());target.title.set_color(source.title.get_color());target.set_facecolor(source.get_facecolor())
    for group in ('lines','collections','images','patches','texts'):
        left=[item for item in getattr(source,group) if not str(item.get_gid()).startswith(('cursor-','processing-interval'))]
        right=[item for item in getattr(target,group) if not str(item.get_gid()).startswith(('cursor-','processing-interval'))]
        for artist,original in zip(left,right):
            copy_style(artist,original)
            if hasattr(artist,'get_text'):original.set_text(artist.get_text());original.set_fontproperties(artist.get_fontproperties().copy())
    legend=source.get_legend();old=target.get_legend()
    if legend is not None and old is not None:
        old.set_loc(legend._loc);old.set_visible(legend.get_visible());old.get_frame().set_facecolor(legend.get_frame().get_facecolor());old.get_frame().set_alpha(legend.get_frame().get_alpha())


class AxisWindow(W.QDialog):
    def __init__(self,controller,axis):
        super().__init__(controller.canvas.window(),QtCore.Qt.Window|QtCore.Qt.WindowMinMaxButtonsHint|QtCore.Qt.WindowCloseButtonHint)
        self.controller=controller;self.original=axis;self.source_figure=axis.figure;self.index=self.source_figure.axes.index(axis)
        self.axis_key=getattr(axis,'_channel_key',None);self.was_visible=axis.get_visible();self.placeholder=None
        self.heat_csv_template=None
        owner=controller.canvas.window()
        if controller.canvas is getattr(owner,'heat_canvas',None) and hasattr(owner,'heat_csv_tables'):
            template=owner.heat_csv_tables().get(self.axis_key)
            if template is not None:self.heat_csv_template=template.copy()
        source_cursors=getattr(controller.canvas,'cursors',None)
        if source_cursors is not None:source_cursors.clear_artists()
        window_links=[]
        for original_axis in self.source_figure.axes:
            if hasattr(original_axis,'_fiber_popup_window'):
                window_links.append((original_axis,original_axis._fiber_popup_window));del original_axis._fiber_popup_window
        try:self.figure=copy.deepcopy(self.source_figure)
        finally:
            for original_axis,window in window_links:original_axis._fiber_popup_window=window
            if source_cursors is not None:source_cursors.render()
        # The original draw wrapper closes over the source figure; bind a fresh one.
        self.figure.draw=Figure.draw.__get__(self.figure,Figure);self.figure._fiber_legend_sync=False
        self.axis=self.figure.axes[self.index]
        self.original_xlabel=axis.get_xlabel();self.auto_xlabel=None
        if not self.axis.get_xlabel():
            self.auto_xlabel=next((other.get_xlabel() for other in reversed(self.source_figure.axes) if other.get_xlabel()),'')
            self.axis.set_xlabel(self.auto_xlabel)
        colorbar=next((getattr(item,'colorbar',None) for item in list(self.axis.images)+list(self.axis.collections) if getattr(item,'colorbar',None) is not None),None)
        keep=[self.axis]+([colorbar.ax] if colorbar else [])
        for other in list(self.figure.axes):
            other.callbacks=CallbackRegistry(signals=['xlim_changed','ylim_changed','zlim_changed'])
            for artist in other._children:
                if artist._remove_method is not None:artist._remove_method=other._children.remove
            for direction in ('x','y'):other._shared_axes[direction].remove(other)
            if other not in keep:self.figure.delaxes(other)
        self.figure.set_layout_engine(None);self.axis.set_visible(True);self.axis.set_position([.14,.16,.68 if colorbar else .81,.72]);self.axis.set_in_layout(False)
        if colorbar:colorbar.ax.set_position([.86,.16,.035,.72])
        layout=W.QVBoxLayout(self);layout.setContentsMargins(4,4,4,4)
        self.canvas=FigureCanvasQTAgg(self.figure);self.toolbar=NavigationToolbar2QT(self.canvas,self);layout.addWidget(self.toolbar)
        from .plot_navigation import PlotNavigation
        self.navigation=PlotNavigation(self.canvas,self.toolbar,auto_bind=True);self.canvas.plot_popup.return_window=self
        self.unit=source_cursors.unit if source_cursors else 's'
        self.source_scope=source_cursors.scope if source_cursors else None
        if source_cursors is not None:
            from .plot_cursors import CursorManager
            self.canvas.cursors=CursorManager(self.canvas,self.toolbar,source_cursors.language)
            cursor_axes=source_cursors.axes();cursor_index=cursor_axes.index(axis) if axis in cursor_axes else 0
            self.canvas.cursors.states=copy.deepcopy(source_cursors.states)
            self.canvas.cursors.set_context(self.source_scope,source_cursors.factor,self.unit,[source_cursors.axis_key(cursor_index)],source_cursors.time_view)
            self.canvas.cursors.add_toolbar_menu()
            if hasattr(source_cursors,'add_event_callback'):self.canvas.cursors.add_event_callback=source_cursors.add_event_callback
        self.unit_combo=None
        if source_cursors is not None and self.unit!='Hz' and axis in source_cursors.axes():
            from .time_display import TIME_MODES,TimeAxisControl,apply_time_display
            from .display import NoWheelComboBox
            self.unit_combo=NoWheelComboBox();self.unit_combo.addItems(TIME_MODES);self.unit_combo.setCurrentText(self.unit);self.toolbar.addWidget(self.unit_combo)
            def unit_changed(unit):
                apply_time_display([self.axis],unit,source_cursors.factor,force=True)
                manager=self.canvas.cursors;manager.set_context(self.source_scope,source_cursors.factor,unit,manager.axis_keys,manager.time_view);manager.render();self.canvas.draw_idle()
            self.unit_combo.currentTextChanged.connect(unit_changed)
            self.time_control=TimeAxisControl(self.canvas,self.unit_combo.currentText,self.unit_combo.setCurrentText,source_cursors.language)
        from .plot_viewport import PlotViewport
        layout.addWidget(PlotViewport(self.canvas,lambda:'zh' if controller.tx('zh','en')=='zh' else 'en'),1)
        self.normalize_source=getattr(controller.canvas,'_fiber_popup_normalize',None);self.normalize=None
        if self.normalize_source is not None:
            self.normalize=W.QCheckBox('Normalize · max |x|');self.normalize.setChecked(self.normalize_source.isChecked());layout.addWidget(self.normalize)
            def normalize_changed(checked):
                for line in self.axis.lines:
                    raw=getattr(line,'_fiber_raw_trace',None)
                    if raw is None:continue
                    x,y=raw;finite=np.isfinite(y);divisor=np.max(np.abs(y[finite])) if finite.any() else 0
                    line.set_data(x,y/divisor if checked and divisor else y)
                self.axis.relim();self.axis.autoscale_view();self.canvas.draw_idle()
            self.normalize.toggled.connect(normalize_changed)
        self.palette=None
        meshes=[c for c in self.axis.collections if getattr(c,'_spectrum_grid',None) is not None]
        colored=list(self.axis.images) or meshes
        if colored:
            from .display import PaletteCombo
            row=W.QHBoxLayout();row.addWidget(W.QLabel(controller.tx('色板','Palette')));self.palette=PaletteCombo();image=colored[0]
            self.palette.setCurrentIndex(self.palette.findData(image.get_cmap().name));row.addWidget(self.palette)
            self.heat_controls=getattr(controller.canvas,'_fiber_popup_heat_controls',lambda:None)()
            self.auto_color=W.QCheckBox(controller.tx('自动色阶','Auto color scale'));self.auto_color.setChecked(self.heat_controls[1].isChecked() if self.heat_controls else False);row.addWidget(self.auto_color)
            self.minimum=W.QDoubleSpinBox();self.maximum=W.QDoubleSpinBox()
            for field,value in zip((self.minimum,self.maximum),image.get_clim()):field.setDecimals(6);field.setRange(-1e12,1e12);field.setValue(value);row.addWidget(field)
            def palette_changed():
                low,high=self.minimum.value(),self.maximum.value()
                if low>=high:return
                for item in colored:
                    item.set_cmap(self.palette.currentData());item.set_clim(low,high)
                self.canvas.draw_idle()
            self.palette.currentIndexChanged.connect(palette_changed);self.minimum.valueChanged.connect(palette_changed);self.maximum.valueChanged.connect(palette_changed);layout.addLayout(row)
            def auto_changed(checked):
                for field in (self.minimum,self.maximum):field.setEnabled(not checked)
                if checked:
                    values=np.concatenate([np.asarray(item.get_array()).ravel() for item in colored]);finite=values[np.isfinite(values)]
                    if len(finite):image.set_clim(float(np.min(finite)),float(np.max(finite)));self.minimum.setValue(image.get_clim()[0]);self.maximum.setValue(image.get_clim()[1])
                self.canvas.draw_idle()
            self.auto_color.toggled.connect(auto_changed)
            for field in (self.minimum,self.maximum):field.setEnabled(not self.auto_color.isChecked())
        from .figure_export import install_heatmap_export
        self.export_menu=install_heatmap_export(self.toolbar,self,self.figure,self.csv_tables,controller.tx,'subplot')
        self.shortcuts=[]
        def shortcut(sequence,callback):
            entry=W.QShortcut(QtGui.QKeySequence(sequence),self);entry.activated.connect(callback);self.shortcuts.append(entry)
        from .plot_navigation import PlotShortcutTarget
        manager=getattr(self.canvas,'cursors',None) or PlotShortcutTarget(self.canvas,self.toolbar)
        def view_action(callback,editing_sensitive=False):
            widget=W.QApplication.focusWidget()
            if editing_sensitive and isinstance(widget,(W.QLineEdit,W.QTextEdit,W.QPlainTextEdit,W.QAbstractSpinBox,W.QComboBox)):return
            callback()
        for sequence,callback in [('Ctrl+Z',self.toolbar.back),('Ctrl+Shift+Z',self.toolbar.forward),('Ctrl+C',manager.copy_image)]:
            shortcut(sequence,lambda callback=callback:view_action(callback,True))
        shortcut('Ctrl+Q',manager.optimize_y)
        for sequence,factor,anchor in [('Ctrl+E',2.,'left'),('Ctrl+I',.5,'center'),('Ctrl+R',.5,'left')]:shortcut(sequence,lambda factor=factor,anchor=anchor:manager.zoom_x(factor,anchor))
        if hasattr(self.canvas,'cursors'):
            for direction,prefix,numbers in [('v','Ctrl',range(10)),('h','Alt',range(1,10))]:
                for number in numbers:shortcut(f'{prefix}+{number}',lambda direction=direction,number=number:manager.fetch(direction,number))
        self.setProperty('fiberPlotWindow',True);owner=controller.canvas.window();root=getattr(owner,'root',owner)
        self.setStyleSheet(root.styleSheet());self.setFont(owner.font());self.setWindowIcon(owner.windowIcon())
        self.setWindowTitle((axis.get_title() or axis.get_ylabel().replace('\n',' ') or controller.tx('图表','Plot'))+' · Fiber Studio');self.resize(1000,700);self.setMinimumSize(480,320)
        self.owner=owner;owner.installEventFilter(self)
        self.placeholder=self.source_figure.add_axes(axis.get_position().bounds,label='popup-placeholder-'+str(id(self)))
        self.placeholder._fiber_popup_window=self
        self.placeholder.set_in_layout(False);self.placeholder.set_axis_off();self.placeholder.text(.5,.5,controller.tx('该图已弹窗','This plot is open in a separate window'),ha='center',va='center',wrap=True)
        axis._fiber_popped_out=True;axis.set_visible(False);controller.canvas.draw_idle()
        self.canvas.draw();self.bind_full_traces()
        from .popup_intervals import install_popup_intervals
        install_popup_intervals(self)
        self.show()
    def bind_full_traces(self):
        from .plots import reduce_trace
        for line in self.axis.lines:
            full=getattr(line,'_fiber_full_trace',None)
            if full is None:continue
            def update(*_,line=line,full=full):
                x,y=full;lo,hi=sorted(self.axis.get_xlim());a=max(0,np.searchsorted(x,lo)-1);b=min(len(x),np.searchsorted(x,hi)+1)
                line.set_data(*reduce_trace(x[a:b],y[a:b],limit=max(1000,int(self.axis.bbox.width*4))))
            self.axis.callbacks.connect('xlim_changed',update);self.canvas.mpl_connect('resize_event',update);update()
    def csv_tables(self):
        import pandas as pd
        maps={}
        for c in self.axis.collections:
            if getattr(c,'_spectrum_grid',None) is not None:
                t,f=c._spectrum_grid
                maps['map_'+str(len(maps)+1)]=pd.DataFrame(np.asarray(c.get_array()).reshape(len(f),len(t)).T,index=t,columns=f)
        if maps:return maps
        if hasattr(self.axis,'_spectrum_bars'):return {'bands':pd.DataFrame(self.axis._spectrum_bars)}
        if self.axis.images:
            image=self.axis.images[0];values=np.asarray(image.get_array())
            if values.ndim!=2:return {}
            if self.heat_csv_template is not None and self.heat_csv_template.shape==values.shape:
                frame=pd.DataFrame(values,index=self.heat_csv_template.index.copy(),columns=self.heat_csv_template.columns.copy())
            else:
                names=getattr(self.axis,'_fiber_corr_labels',None)
                frame=pd.DataFrame(values,index=names if names and len(names)==values.shape[0] else None,columns=names if names and len(names)==values.shape[1] else None)
            return {'heatmap':frame}
        columns={}
        for index,line in enumerate(self.axis.lines):
            if str(line.get_gid()).startswith('cursor-'):continue
            x,y=getattr(line,'_fiber_full_trace',(line.get_xdata(),line.get_ydata()));label=line.get_label()
            if label.startswith('_'):label=f'Curve {index+1}'
            columns[f'{index+1}: {label} · X']=pd.Series(x);columns[f'{index+1}: {label} · Y']=pd.Series(y)
        return {'trace':pd.DataFrame(columns)} if columns else {}
    def eventFilter(self,watched,event):
        if watched is self.owner and event.type()==QtCore.QEvent.Close:self.close()
        return False
    def closeEvent(self,event):
        source_cursors=getattr(self.controller.canvas,'cursors',None)
        if self.unit_combo is not None and self.unit_combo.currentText()!=self.unit:self.sync_time_unit(self.unit_combo.currentText())
        if hasattr(self.canvas,'cursors'):
            self.canvas.cursors.clear_artists()
            if source_cursors is not None:source_cursors.states[self.source_scope]=copy.deepcopy(self.canvas.cursors.state())
        if self.placeholder in self.source_figure.axes:self.placeholder.remove()
        target=self.original if self.original in self.source_figure.axes else next((ax for ax in self.source_figure.axes if self.axis_key is not None and getattr(ax,'_channel_key',None)==self.axis_key),None)
        if target is not None:
            target._fiber_popped_out=False;target.set_visible(self.was_visible);apply_axis(self.axis,target)
            if self.auto_xlabel is not None and self.axis.get_xlabel()==self.auto_xlabel:target.set_xlabel(self.original_xlabel)
            if self.normalize is not None:
                blocker=QtCore.QSignalBlocker(self.normalize_source);self.normalize_source.setChecked(self.normalize.isChecked());del blocker
                for line,original in zip(self.axis.lines,target.lines):
                    if hasattr(line,'_fiber_raw_trace'):original.set_data(line.get_xdata(),line.get_ydata())
            if self.palette is not None and self.heat_controls:
                palette,auto,low,high=self.heat_controls
                blockers=[QtCore.QSignalBlocker(widget) for widget in self.heat_controls]
                palette.setCurrentIndex(palette.findData(self.palette.currentData()));auto.setChecked(self.auto_color.isChecked());low.setValue(self.minimum.value());high.setValue(self.maximum.value())
                low.setEnabled(not auto.isChecked());high.setEnabled(not auto.isChecked());del blockers
                for sibling in self.source_figure.axes:
                    for image in list(sibling.images)+[c for c in sibling.collections if hasattr(c,'_spectrum_grid')]:image.set_cmap(self.palette.currentData());image.set_clim(self.minimum.value(),self.maximum.value())
        if source_cursors is not None:source_cursors.signature=None;source_cursors.render()
        if target is not None:
            for other in list(self.controller.windows.values()):
                if other is self:continue
                if target.get_shared_x_axes().joined(target,other.original):
                    other.axis.set_xscale(self.axis.get_xscale());other.axis.set_xlim(self.axis.get_xlim())
                    other.axis.xaxis.set_major_locator(copy.copy(self.axis.xaxis.get_major_locator()))
                    other.axis.xaxis.set_major_formatter(copy.copy(self.axis.xaxis.get_major_formatter()))
                if source_cursors is not None and other.source_scope==self.source_scope and hasattr(other.canvas,'cursors'):
                    manager=other.canvas.cursors;manager.states[self.source_scope]=copy.deepcopy(source_cursors.state())
                    if self.unit_combo is not None and other.unit_combo is not None:other.unit_combo.setCurrentText(self.unit_combo.currentText())
                    manager.signature=None;manager.render()
                other.canvas.draw_idle()
        self.controller.windows.pop(id(self.original),None);self.owner.removeEventFilter(self)
        self.controller.canvas.draw_idle();event.accept();self.deleteLater()

    def sync_time_unit(self,unit):
        from .time_display import apply_time_display
        source=self.controller.canvas;control=getattr(source,'time_axis_control',None)
        widget=getattr(getattr(control,'get_unit',None),'__self__',None)
        if not isinstance(widget,W.QComboBox):widget=getattr(self.owner,'display_unit',None)
        widgets=[widget] if isinstance(widget,W.QComboBox) else []
        widgets+=list(self.controller.toolbar.findChildren(W.QComboBox))
        canvases=[source]
        if widget is getattr(self.owner,'display_unit',None):
            widgets += [control.combo for control in getattr(self.owner,'plot_time_controls',{}).values()]
            canvases=[getattr(self.owner,name) for name in ('raw_canvas','mean_canvas','heat_canvas')]
        for box in set(widgets):
            if box.findText(unit)<0:continue
            blocker=QtCore.QSignalBlocker(box);box.setCurrentText(unit);del blocker
        for canvas in canvases:
            manager=getattr(canvas,'cursors',None);factor=manager.factor if manager else 1.
            apply_time_display(canvas.figure.axes,unit,factor)
            if manager:manager.set_context(manager.scope,factor,unit,manager.axis_keys,manager.time_view);manager.render()
            canvas.draw_idle()

    def refresh_source(self):
        if self.original in self.source_figure.axes:return
        cursor=getattr(self.controller.canvas,'cursors',None)
        if cursor is not None and cursor.scope!=self.source_scope:return
        axes=[ax for ax in self.source_figure.axes if ax.axison and not hasattr(ax,'_colorbar')]
        target=next((ax for ax in axes if self.axis_key is not None and getattr(ax,'_channel_key',None)==self.axis_key),None)
        if target is None and self.axis_key is None and self.index<len(axes):target=axes[self.index]
        if target is None:return
        previous=self.original;self.original=target;self.controller.windows.pop(id(previous),None);self.controller.windows[id(target)]=self
        self.placeholder=self.source_figure.add_axes(target.get_position().bounds,label='popup-placeholder-'+str(id(self)))
        self.placeholder.set_in_layout(False);self.placeholder.set_axis_off();self.placeholder._fiber_popup_window=self
        self.placeholder.text(.5,.5,self.controller.tx('该图已弹窗','This plot is open in a separate window'),ha='center',va='center',wrap=True)
        target._fiber_popped_out=True;target.set_visible(False);self.controller.canvas.draw_idle()


class PlotPopup(QtCore.QObject):
    def __init__(self,canvas,toolbar):
        super().__init__(canvas);self.canvas=canvas;self.toolbar=toolbar;self.windows={};self.selected=None;self.press_position=None;self.return_window=None;canvas.installEventFilter(self)
        canvas.mpl_connect('draw_event',self.refresh_sources)
    def refresh_sources(self,*_):
        for dialog in list(self.windows.values()):
            dialog.refresh_source()
            if hasattr(dialog,'interval_workspace'):dialog.interval_workspace.refresh()
    def tx(self,zh,en):
        cursors=getattr(self.canvas,'cursors',None)
        if cursors is not None:return zh if cursors.language()=='zh' else en
        owner=self.canvas.window()
        while owner is not None:
            if hasattr(owner,'lang'):return zh if owner.lang=='zh' else en
            owner=owner.parentWidget()
        return en
    def pointer(self,position):
        ratio=self.canvas.devicePixelRatioF();x=position.x()*ratio;y=(self.canvas.height()-position.y())*ratio
        axes=[ax for ax in self.canvas.figure.axes if ax.bbox.contains(x,y) and ax.get_visible()]
        axis=next((ax for ax in axes if ax.axison),axes[0] if axes else None)
        if axis is not None and hasattr(axis,'_fiber_popup_window'):axis=axis._fiber_popup_window.original
        if axis is not None and hasattr(axis,'_colorbar'):axis=axis._colorbar.mappable.axes
        return SimpleNamespace(x=x,y=y,inaxes=axis,canvas=self.canvas)
    def eventFilter(self,watched,event):
        if event.type() in (QtCore.QEvent.ToolTip,QtCore.QEvent.MouseMove):
            from .event_display import hit_event,description
            hit=hit_event(self.pointer(event.pos()))
            if hit:
                W.QToolTip.showText(self.canvas.mapToGlobal(event.pos()),description(hit[0][hit[1]]),self.canvas)
                self.event_hover=True
                if event.type()==QtCore.QEvent.ToolTip:return True
            elif getattr(self,'event_hover',False):
                W.QToolTip.hideText()
                self.event_hover=False
        if event.type()==QtCore.QEvent.MouseButtonPress and event.button()==QtCore.Qt.RightButton:
            from .event_display import hit_event
            self.event_hit=hit_event(self.pointer(event.pos()))
            if self.event_hit:
                self.selected=self.pointer(event.pos()).inaxes
                self.press_position=event.pos()
                self.cursor_menu=False
                return True
            self.press_position=event.pos();pointer=self.pointer(event.pos());self.selected=pointer.inaxes
            cursors=getattr(self.canvas,'cursors',None);self.cursor_menu=cursors is not None and cursors.hit_cursor(pointer) is not None
        if event.type()==QtCore.QEvent.MouseButtonRelease and event.button()==QtCore.Qt.RightButton:
            click=self.press_position is not None and (event.pos()-self.press_position).manhattanLength()<=4;self.press_position=None
            if click and not getattr(self,'cursor_menu',False):
                point=self.canvas.mapToGlobal(event.pos());QtCore.QTimer.singleShot(0,lambda:self.show_menu(point))
        if event.type()==QtCore.QEvent.ContextMenu:return True
        return False
    def add_action(self,menu):
        if self.return_window is not None:return menu.addAction(self.tx('返回原位置','Return to original view'),self.return_window.close)
        existing=self.windows.get(id(self.selected))
        if existing is not None:return menu.addAction(self.tx('恢复原位置','Restore to original view'),existing.close)
        action=menu.addAction(self.tx('弹窗打开','Open in pop-out window'),lambda:self.open(self.selected));action.setEnabled(self.selected is not None);return action
    def show_menu(self,point):
        menu=W.QMenu(self.canvas)
        hit=getattr(self,'event_hit',None)
        if hit:
            from .event_display import details
            menu.addAction(self.tx('查看事件详细信息…','Event details…'),lambda:details(self.canvas,hit,self.tx))
        self.add_action(menu)
        menu.exec_(point)
    def open(self,axis=None):
        axis=axis or self.selected
        if axis is None:return None
        existing=self.windows.get(id(axis))
        if existing is not None:existing.raise_();existing.activateWindow();return existing
        try:dialog=AxisWindow(self,axis)
        except Exception as error:
            axis.set_visible(True);W.QMessageBox.warning(self.canvas.window(),self.tx('无法打开弹窗','Cannot open plot window'),str(error));return None
        self.windows[id(axis)]=dialog;return dialog


def install_plot_popup(canvas,toolbar):
    if not hasattr(canvas,'plot_popup'):canvas.plot_popup=PlotPopup(canvas,toolbar)
    return canvas.plot_popup
