"""Input overlay and zero-lag correlation matrix next to lag curves."""
from pathlib import Path
import re
from .line_widths import plot_trace
import numpy as np
import pandas as pd
from PyQt5 import QtCore,QtWidgets as W
from matplotlib.figure import Figure
from .appearance import FigureCanvasQTAgg
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
from .display import NoWheelComboBox,WorkspaceSplitter,WrappingChannelChoices,WrappingCheckBox
from .plots import reduce_trace,style_axis,draggable_legend,heat_colormap
from .plot_navigation import PlotNavigation


class CorrelationOverview(W.QWidget):
    def __init__(self,panel):
        super().__init__();self.panel=panel;layout=W.QVBoxLayout(self);layout.setContentsMargins(0,0,0,0)
        self._show_timer=QtCore.QTimer(self);self._show_timer.setSingleShot(True);self._show_timer.timeout.connect(lambda:panel.render() if self.isVisible() else None)
        self.file_choice=NoWheelComboBox();self.file_choice.currentIndexChanged.connect(lambda *_:panel.render())
        self.matrix_canvas_hover=None
        self.overlay_colors={}
        self.matrix_frame=pd.DataFrame()
        self.splitter=WorkspaceSplitter();layout.addWidget(self.splitter)
        for key in ('overlay','matrix'):
            box=W.QWidget();column=W.QVBoxLayout(box);column.setContentsMargins(0,0,0,0)
            figure=Figure(figsize=(4,4));canvas=FigureCanvasQTAgg(figure);canvas.setMinimumSize(300 if key=='matrix' else 260,180)
            toolbar=NavigationToolbar2QT(canvas,box);toolbar.setMinimumWidth(0)
            column.addWidget(toolbar)
            controls=WrappingChannelChoices()
            if key=="overlay":column.addWidget(controls)
            if key=='overlay':
                self.normalize=WrappingCheckBox('Normalize');controls.layout().addWidget(self.normalize)
                self.normalize.toggled.connect(lambda *_:self.draw())
            else:
                from .display import PaletteCombo
                palette_group=W.QWidget();palette_row=W.QHBoxLayout(palette_group);palette_row.setContentsMargins(0,0,0,0);palette_row.setSpacing(6)
                palette_row.addWidget(panel.label('热图色板','Heatmap palette'))
                self.palette=PaletteCombo();self.palette.setCurrentIndex(self.palette.findData('RdBu_r'));palette_row.addWidget(self.palette);controls.layout().addWidget(palette_group)
                self.color_controls=controls
                self.auto_color=W.QCheckBox();self.auto_color.setChecked(True);panel.bindings.append((self.auto_color,'自动色阶','Auto color scale'));controls.layout().addWidget(self.auto_color)
                self.color_min=panel.workspace.number(-1.,-1e9,1e9,cursor_kind="h");self.color_max=panel.workspace.number(1.,-1e9,1e9,cursor_kind="h")
                for field,zh,en in ((self.color_min,'最小','Min'),(self.color_max,'最大','Max')):
                    field.setDecimals(4);field.setMaximumWidth(100);field.setEnabled(False)
                    group=W.QWidget();row=W.QHBoxLayout(group);row.setContentsMargins(0,0,0,0);row.setSpacing(6)
                    row.addWidget(panel.label(zh,en));row.addWidget(field);controls.layout().addWidget(group);field.valueChanged.connect(lambda *_:self.draw())
                self.auto_color.toggled.connect(lambda checked:[field.setEnabled(not checked) for field in (self.color_min,self.color_max)])
                self.auto_color.toggled.connect(lambda *_:self.draw())
                self.palette.currentIndexChanged.connect(lambda *_:self.draw())
            column.addWidget(canvas,1)
            if key=="matrix":column.addWidget(controls)
            self.splitter.addWidget(box)
            from .figure_export import compact_region_toolbar
            setattr(self,key+'_toolbar',compact_region_toolbar(toolbar))
            setattr(self,key+'_figure',figure);setattr(self,key+'_canvas',canvas)
            setattr(self,key+'_navigation',PlotNavigation(canvas,toolbar,auto_bind=True))
            if key=='matrix':
                canvas._fiber_popup_heat_controls=lambda:(self.palette,self.auto_color,self.color_min,self.color_max)
                from .figure_export import install_heatmap_export
                self.matrix_export_menu=install_heatmap_export(self.matrix_toolbar,box,figure,lambda:{'correlation':self.matrix_frame.rename_axis('Channel')},panel.tx,'correlation_heatmap')
            else:canvas._fiber_popup_normalize=self.normalize
    def matrix_hover(self,event):
        if event.inaxes is None or not getattr(event.inaxes,'_fiber_corr_labels',None) or event.xdata is None or event.ydata is None:
            W.QToolTip.hideText();return
        row,col=int(np.floor(event.ydata+.5)),int(np.floor(event.xdata+.5))
        if not (0<=row<len(self.matrix_frame) and 0<=col<len(self.matrix_frame.columns)):return
        value=self.matrix_frame.iloc[row,col]
        text=f'{self.matrix_frame.index[row]}\n{self.matrix_frame.columns[col]}\nr = {value:.6g}'
        point=QtCore.QPoint(round(event.x/self.matrix_canvas.devicePixelRatioF()),round(self.matrix_canvas.height()-event.y/self.matrix_canvas.devicePixelRatioF()))
        W.QToolTip.showText(self.matrix_canvas.mapToGlobal(point),text,self.matrix_canvas)

    def build_display_header(self,lag_panel):
        self.matrix_canvas.mpl_connect('motion_notify_event',self.matrix_hover)
        self.plot_panels=[self.splitter.widget(0),self.splitter.widget(1),lag_panel]
        self.plot_checks=[]
        header=W.QWidget();row=W.QHBoxLayout(header);row.setContentsMargins(0,0,0,0);row.setSpacing(8)
        left=W.QWidget();left_row=W.QHBoxLayout(left);left_row.setContentsMargins(0,0,0,0);left_row.addWidget(self.file_choice)
        self.file_choice.setMinimumWidth(0);self.file_choice.setSizeAdjustPolicy(W.QComboBox.AdjustToMinimumContentsLengthWithIcon);self.file_choice.setMinimumContentsLength(4)
        choices=WrappingChannelChoices()
        for zh,en in (('脑区对齐','Region alignment'),('相关系数热图','Correlation heatmap'),('滞后曲线','Lag curve')):
            check=WrappingCheckBox();check.setChecked(True);self.panel.bindings.append((check,zh,en));choices.layout().addWidget(check);self.plot_checks.append(check)
            check.toggled.connect(self.apply_plot_visibility)
        row.addWidget(left,1);row.addWidget(choices,1)
        self.display_header=header
        return header

    def apply_plot_visibility(self,*_):
        for panel,check in zip(self.plot_panels,self.plot_checks):panel.setVisible(check.isChecked())
        self.splitter.setSizes([1000 if check.isChecked() else 0 for check in self.plot_checks])
        self.panel.render()

    def translate(self):
        self.normalize.setText(self.panel.tx('Normalize · 最大绝对值','Normalize · max |x|'))
        self.normalize.setToolTip(self.panel.tx('仅改变左图显示：每条曲线除以所选分析窗口内的最大绝对值，保留正负方向；全零曲线保持不变。','Left preview only: divide each curve by its maximum absolute value in the selected analysis window. Signs are preserved; all-zero curves remain unchanged.'))
        self.palette.translate_labels(self.panel.workspace.host.lang)
    def capture_overlay_colors(self):
        from matplotlib.colors import to_hex
        for ax in self.overlay_figure.axes:
            for line in ax.lines:
                key=getattr(line,'_fiber_curve_key',None)
                if key is not None:self.overlay_colors[key]=to_hex(line.get_color())

    def snapshot(self):
        self.capture_overlay_colors()
        return dict(overlay_colors=dict(self.overlay_colors),visible_plots=[check.isChecked() for check in self.plot_checks],normalize=self.normalize.isChecked(),normalization="maxabs",palette=self.palette.currentData(),auto_color=self.auto_color.isChecked(),color_min=self.color_min.value(),color_max=self.color_max.value())
    def restore(self,state):
        self.overlay_colors=dict(state.get('overlay_colors',{}))
        self.overlay_figure.clear()
        values=state.get("visible_plots",[True,True,True])
        for i,check in enumerate(self.plot_checks):
            check.blockSignals(True);check.setChecked(bool(values[i]) if i<len(values) else True);check.blockSignals(False)
        self.apply_plot_visibility()
        for widget,value in ((self.normalize,state.get('normalize',False)),(self.palette,state.get('palette','RdBu_r')),(self.auto_color,state.get('auto_color',True)),(self.color_min,state.get('color_min',-1.)),(self.color_max,state.get('color_max',1.))):
            widget.blockSignals(True)
            if isinstance(widget,W.QCheckBox):widget.setChecked(value)
            elif isinstance(widget,W.QDoubleSpinBox):widget.setValue(value)
            else:widget.setCurrentIndex(max(0,widget.findData(value)))
            widget.blockSignals(False)
        for field in (self.color_min,self.color_max):field.setEnabled(not self.auto_color.isChecked())
    def save_matrix_csv(self):
        from .table_export import save_csv
        frame=self.matrix_frame.rename_axis('Channel').reset_index() if not self.matrix_frame.empty else self.matrix_frame
        save_csv(self,frame,self.panel.tx,'correlation_heatmap.csv')

    def showEvent(self,event):
        super().showEvent(event);self._show_timer.start(0)

    def refresh_files(self):
        old=self.file_choice.currentData();had=self.file_choice.count()>0;self.file_choice.blockSignals(True);self.file_choice.clear()
        p=self.panel;self.file_choice.addItem(p.tx('全部勾选文件','All checked files'),None)
        for i,record in enumerate(p.workspace.records):
            if (p.workspace.files.item(i) is not None and p.workspace.files.item(i).checkState()==QtCore.Qt.Checked):
                self.file_choice.addItem(f"{i+1}. {Path(record['config'].path).name}",i)
        self.file_choice.setCurrentIndex(max(0,self.file_choice.findData(old)) if had else min(1,self.file_choice.count()-1));self.file_choice.blockSignals(False)
    def records(self):
        p=self.panel;choice=self.file_choice.currentData()
        return [r for i,r in enumerate(p.workspace.records) if (p.workspace.files.item(i) is not None and p.workspace.files.item(i).checkState()==QtCore.Qt.Checked) and (choice is None or choice==i)]
    def filter_file(self,frame):
        if frame.empty or self.file_choice.currentData() is None:return frame
        names={self.panel.file_key(r) for r in self.records()}
        return frame[frame.file.isin(names)] if 'file' in frame else frame
    def draw(self):
        p=self.panel
        if p.tabs.currentIndex()!=3 or not self.isVisible():return
        selected=[p.channels.item(i).text() for i in range(p.channels.count()) if p.channels.item(i).checkState()==QtCore.Qt.Checked]
        records=self.records();a,b=p.start.value(),p.end.value()
        self.capture_overlay_colors()
        self.overlay_figure.clear();self.overlay_figure.set_layout_engine('constrained');ax=self.overlay_figure.add_subplot(111)
        # Fixed high-contrast colors identify curves, independent of normalization.
        colors=['#1f77b4','#d62728','#2ca02c','#9467bd','#ff7f0e','#17becf','#000000','#e377c2','#8c564b','#bcbd22']
        import colorsys
        for record in p.workspace.records:
            for name in sorted(p.channels.item(i).text() for i in range(p.channels.count())):
                key=record['config'].path+'\n'+name
                if key not in self.overlay_colors:
                    index=len(self.overlay_colors)
                    if index<len(colors):color=colors[index]
                    else:
                        from matplotlib.colors import to_hex
                        color=to_hex(colorsys.hsv_to_rgb((index*.61803398875)%1,.75,.75))
                    self.overlay_colors[key]=color
        extents=[];skipped=[]
        for record in records:
            table=record.get('result')
            if table is None:continue
            t=table['Time(s)'].to_numpy(float);keep=(t>=a)&(t<=b)
            for i,name in enumerate(selected):
                if name not in table:continue
                x=t[keep];y=table[name].to_numpy(float)[keep];raw_y=y.copy();finite=np.isfinite(y)
                if finite.any():extents.append((float(x[finite][0]),float(x[finite][-1])))
                if self.normalize.isChecked() and finite.any():
                    divisor=float(np.max(np.abs(y[finite])))
                    if divisor==0.:skipped.append(name)
                    else:y=y/divisor
                x,y=reduce_trace(x,y)
                label=name.replace('dF_F0','ΔF/F0').replace('dR_R0','ΔR/R0')
                if len(records)>1:label=Path(record['config'].path).stem+' · '+label
                key=record['config'].path+'\n'+name
                line=plot_trace(ax,x,y,color=self.overlay_colors[key],ls='-',lw=.9,alpha=.8,label=label)[0];line._fiber_curve_key=key
                line._fiber_raw_trace=reduce_trace(t[keep],raw_y)
        if extents and max(v[1] for v in extents)>min(v[0] for v in extents):ax.set_xlim(min(v[0] for v in extents),max(v[1] for v in extents))
        elif b>a:ax.set_xlim(a,b)
        ax.set_title(p.tx('所选区间 · 通道叠加','Selected window\nChannel overlay'),fontsize=10)
        ax.set_xlabel(p.tx('时间 (s)','Time (s)'));ax.set_ylabel(('Normalized' if p.workspace.host.lang=='en' else '按极值缩放') if self.normalize.isChecked() else p.correlation_metric.currentText());style_axis(ax)
        if ax.lines:
            legend=draggable_legend(ax,fontsize=6,loc='best');legend.set_in_layout(False)
        if skipped:ax.text(.01,.99,p.tx('零分母未缩放：','Zero divisor, unchanged: ')+', '.join(skipped),transform=ax.transAxes,va='top',fontsize=7,wrap=True,in_layout=False)
        if not ax.lines:ax.text(.5,.5,p.tx('请选择通道与有效时间范围','Select channels and a valid time window'),ha='center',transform=ax.transAxes)
        self.overlay_canvas.draw_idle()
        self.matrix_frame=pd.DataFrame()
        self.matrix_figure.clear();self.matrix_figure.set_layout_engine('constrained');ax=self.matrix_figure.add_subplot(111)
        summary=self.filter_file(p.frames.get('region_summary',pd.DataFrame()))
        if not p._correlation_stale and len(summary) and selected:
            matrix=np.full((len(selected),len(selected)),np.nan)
            for (left,right),part in summary.groupby(['channel_A','channel_B']):
                if left in selected and right in selected:
                    i,j=selected.index(left),selected.index(right);matrix[i,j]=matrix[j,i]=part.zero_lag_r.mean()
                    matrix[i,i]=matrix[j,j]=1.
            self.matrix_frame=pd.DataFrame(matrix,index=selected,columns=selected)
            vmin,vmax=(-1.,1.) if self.auto_color.isChecked() else (self.color_min.value(),self.color_max.value())
            if vmin>=vmax:
                ax.text(.5,.5,p.tx('色阶最小值须小于最大值','Color minimum must be below maximum'),ha='center',transform=ax.transAxes);ax.set_axis_off();self.matrix_canvas.draw_idle();return
            image=ax.imshow(np.ma.masked_invalid(matrix),cmap=heat_colormap(self.palette.currentData()),vmin=vmin,vmax=vmax,aspect='equal')
            if self.auto_color.isChecked():
                from .color_limits import show_auto_limits
                show_auto_limits(self.color_min,self.color_max,[image])
            ax.set_box_aspect(1);ax._fiber_corr_labels=list(selected);labels=[f'{i+1}: '+name.split(' | ')[0] for i,name in enumerate(selected)]
            ax.set_xticks(range(len(selected)),labels,rotation=90,ha='right',fontsize=6);ax.set_yticks(range(len(selected)),labels,fontsize=6)
            if len(selected)<=10:
                for i,j in np.ndindex(matrix.shape):
                    if np.isfinite(matrix[i,j]):ax.text(j,i,f'{matrix[i,j]:.2f}',ha='center',va='center',fontsize=7,color='white' if abs(matrix[i,j])>.65 else '#292d32').set_gid('correlation-value')
            self.matrix_figure.colorbar(image,ax=ax,fraction=.046,pad=.03,label='r')
        else:
            ax.text(.5,.5,p.tx('请计算交叉相关','Calculate cross-correlation'),ha='center',va='center',transform=ax.transAxes);ax.set_axis_off()
        ax.set_title(p.tx('零滞后相关系数','Zero-lag correlation'),fontsize=10);self.matrix_canvas.draw_idle()
