import numpy as np
from PyQt5 import QtWidgets as W
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from fiberstudio.plot_navigation import PlotNavigation
from fiberstudio.plot_viewport import PlotViewport
from test_multi_preview import app,view,settle


def test_time_scrollbar_stays_visible_while_scrolling_channels(view,app):
    window,pre,panel,_=view
    panel.scroll.setFixedHeight(220);settle(app);panel.canvas.draw()
    bar=panel.viewport.horizontal
    before=bar.mapTo(panel,bar.rect().topLeft())
    assert bar.isVisible() and bar.height()>=16
    assert panel.rect().contains(bar.mapTo(panel,bar.rect().bottomRight()))
    for value in (panel.scroll.verticalScrollBar().maximum(),0):
        panel.scroll.verticalScrollBar().setValue(value);settle(app)
        assert bar.mapTo(panel,bar.rect().topLeft())==before
        assert bar.isVisible()
    for key in ('raw_tab','mean_tab','heat_tab'):
        controls=getattr(window,{'raw_tab':'raw_canvas','mean_tab':'mean_canvas','heat_tab':'heat_canvas'}[key]).view_controls
        assert hasattr(controls,'horizontal_dock')
        assert not controls.isAncestorOf(controls.horizontal)


def test_shared_time_scrollbar_reaches_home_edges_despite_missing_channel_start(app):
    figure=Figure();canvas=FigureCanvasQTAgg(figure);toolbar=NavigationToolbar2QT(canvas,None)
    viewport=PlotViewport(canvas);axes=figure.subplots(2,1,sharex=True)
    time=np.arange(101.);axes[0].plot(time,np.sin(time));missing=np.sin(time);missing[:35]=np.nan
    axes[1].plot(time,missing);nav=PlotNavigation(canvas,toolbar);nav.attach(axes,{},['full','missing'])
    canvas.draw();home=axes[1].get_xlim();viewport.active=axes[1]
    axes[1].set_xlim(45,55);canvas.draw()
    viewport.horizontal.setValue(0);canvas.draw()
    assert np.isclose(axes[1].get_xlim()[0],home[0])
    viewport.horizontal.setValue(viewport.horizontal.maximum());canvas.draw()
    assert np.isclose(axes[1].get_xlim()[1],home[1])
    np.testing.assert_allclose(np.diff(axes[1].get_xlim()),[10.])
    viewport.close();toolbar.close()


def test_vertical_scrollbar_uses_original_padded_view_after_pan(app):
    figure=Figure();canvas=FigureCanvasQTAgg(figure);toolbar=NavigationToolbar2QT(canvas,None)
    viewport=PlotViewport(canvas);ax=figure.subplots();ax.plot([0,10],[10,100])
    nav=PlotNavigation(canvas,toolbar);nav.attach([ax],{},['trace']);canvas.draw();home=ax.get_ylim()
    ax.set_ylim(25,40);canvas.draw();bar=viewport.vertical[0]
    bar.setValue(0);canvas.draw();assert np.isclose(ax.get_ylim()[1],home[1])
    bar.setValue(bar.maximum());canvas.draw();assert np.isclose(ax.get_ylim()[0],home[0])
    np.testing.assert_allclose(np.diff(ax.get_ylim()),[15.])
    viewport.close();toolbar.close()
