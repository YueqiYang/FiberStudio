import numpy as np
from matplotlib.figure import Figure
from matplotlib.backend_bases import MouseEvent
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from fiberstudio.plot_cursors import CursorManager
from test_multi_preview import app


def test_cursor_drag_to_edges_keeps_limits_and_plot_width(app):
    figure=Figure(figsize=(8,5),layout='constrained');canvas=FigureCanvasQTAgg(figure)
    ax=figure.subplots();ax.plot([0,100],[0,1]);ax.set_xlabel('Time (s)')
    toolbar=NavigationToolbar2QT(canvas,None);manager=CursorManager(canvas,toolbar)
    canvas.cursors=manager;manager.set_context('test',axis_keys=['trace']);manager.fetch('v',1);manager.set_position('v',1,'50')
    canvas.draw();canvas.draw();bounds=ax.bbox.bounds;limits=ax.get_xlim()
    x,y=ax.transData.transform((50,.5));manager.press(MouseEvent('button_press_event',canvas,x,y,button=1))
    assert manager.drag is not None
    for value in (99.9,100,0,-4.9,50):
        x,y=ax.transData.transform((value,.5));manager.motion(MouseEvent('motion_notify_event',canvas,x,y,button=1));canvas.draw()
        np.testing.assert_allclose(ax.get_xlim(),limits)
        np.testing.assert_allclose(ax.bbox.bounds,bounds,atol=.5)
    manager.release_drag();toolbar.close();canvas.close()
