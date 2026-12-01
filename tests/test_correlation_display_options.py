import time
import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from matplotlib.backend_bases import MouseEvent
from PyQt5 import QtWidgets as W
from test_multi_preview import view,app,settle
from fiberstudio.plots import draggable_legend
from fiberstudio.plot_navigation import PlotNavigation

@pytest.mark.parametrize('mode',['none','pan','zoom'])
def test_long_legend_drag_never_changes_axes(app,mode):
    fig=Figure(figsize=(5,4),layout='constrained');canvas=FigureCanvasQTAgg(fig);canvas.resize(500,400)
    host=W.QWidget();toolbar=NavigationToolbar2QT(canvas,host);nav=PlotNavigation(canvas,toolbar,auto_bind=True)
    ax=fig.subplots();ax.plot([0,1],[0,1],label='ROI-1_sig_470 / ROI-1_sig_410 | Ratio | processed | normalized fluorescence with a long source channel name')
    legend=draggable_legend(ax,loc='upper right');canvas.draw();canvas.draw()
    assert not legend.get_in_layout() and ax.get_position().width>.65
    assert any('\n' in t.get_text() for t in legend.get_texts())
    limits=(ax.get_xlim(),ax.get_ylim());position=ax.get_position().bounds
    if mode!='none':getattr(toolbar,mode)()
    bbox=legend.get_window_extent(canvas.get_renderer());x=bbox.x0+bbox.width*.5;y=bbox.y0+bbox.height*.5
    for kind,dx,dy in [('button_press_event',0,0),('motion_notify_event',-20,-15),('button_release_event',-20,-15)]:
        event=MouseEvent(kind,canvas,x+dx,y+dy,button=1);canvas.callbacks.process(kind,event)
    canvas.draw()
    assert ax.get_xlim()==limits[0] and ax.get_ylim()==limits[1]
    np.testing.assert_allclose(ax.get_position().bounds,position,atol=1e-6)
    assert legend._draggable.got_artist is False
    if mode!='none':assert canvas.widgetlock.isowner(toolbar)
    canvas.close();host.close()


def test_overview_normalize_palette_csv_and_project_state(view,app,tmp_path,monkeypatch):
    w,pre,_,errors=view;pre.tabs.setCurrentWidget(pre.research);p=pre.research;p.tabs.setCurrentIndex(3);p.start.setValue(0);p.end.setValue(100);settle(app);overview=p.overview
    originals=[r['result'].copy(deep=True) for r in pre.records]
    assert overview.overlay_figure.axes[0].get_xlim()[1]==pytest.approx(59.8)
    initial=[line.get_ydata().copy() for line in overview.overlay_figure.axes[0].lines]
    p.regions();deadline=time.monotonic()+15
    while p.worker.isRunning() and time.monotonic()<deadline:app.processEvents();time.sleep(.01)
    settle(app);frames={k:v.copy(deep=True) for k,v in p.frames.items()}
    overview.normalize.setChecked(True);overview.draw();settle(app)
    for before,line in zip(initial,overview.overlay_figure.axes[0].lines):
        divisor=np.nanmax(np.abs(before))
        np.testing.assert_allclose(line.get_ydata(),before/divisor if divisor!=0 else before)
        np.testing.assert_array_equal(np.sign(line.get_ydata()),np.sign(before))
    for old,r in zip(originals,pre.records):pd.testing.assert_frame_equal(old,r['result'])
    for name,old in frames.items():pd.testing.assert_frame_equal(old,p.frames[name])
    overview.palette.setCurrentIndex(overview.palette.findData('blue_yellow'));settle(app)
    assert overview.matrix_figure.axes[0].images[0].get_cmap().name=='blue_yellow'
    target=tmp_path/'matrix.csv';monkeypatch.setattr(W.QFileDialog,'getSaveFileName',lambda *a,**kw:(str(target),'CSV (*.csv)'));overview.save_matrix_csv()
    exported=pd.read_csv(target,index_col=0);np.testing.assert_allclose(exported,overview.matrix_frame,equal_nan=True);assert list(exported.columns)==list(overview.matrix_frame.columns)
    state=p.snapshot();overview.normalize.setChecked(False);overview.palette.setCurrentIndex(0);p.restore(state);settle(app)
    assert overview.normalize.isChecked() and overview.snapshot()['normalization']=='maxabs' and overview.palette.currentData()=='blue_yellow'
    from pathlib import Path
    out=Path(r'C:\Users\83598\Documents\Codex\2026-11-05\new-chat\work\correlation-options');out.mkdir(exist_ok=True);w.resize(1450,950);settle(app);w.grab().save(str(out/'overview.png'))
    assert not errors,errors


def test_overlay_distinct_colors_and_normalize_keeps_manual_colors(view,app):
    from matplotlib.colors import to_hex
    _,pre,_,errors=view;pre.tabs.setCurrentWidget(pre.research);p=pre.research;p.tabs.setCurrentIndex(3);settle(app);o=p.overview
    lines=o.overlay_figure.axes[0].lines
    assert len({to_hex(line.get_color()) for line in lines})==len(lines)
    assert all(line.get_linestyle()=='-' for line in lines)
    first=lines[0];key=first._fiber_curve_key;first.set_color('#ff1493')
    expected={line._fiber_curve_key:to_hex(line.get_color()) for line in lines}
    for value in (True,False,True):
        o.normalize.setChecked(value);settle(app)
        assert {line._fiber_curve_key:to_hex(line.get_color()) for line in o.overlay_figure.axes[0].lines}==expected
    state=o.snapshot();o.restore(state);o.draw();settle(app)
    assert {line._fiber_curve_key:to_hex(line.get_color()) for line in o.overlay_figure.axes[0].lines}==expected
    assert o.overlay_colors[key]=='#ff1493' and not errors
