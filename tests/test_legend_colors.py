from types import SimpleNamespace
import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import to_hex
from fiberstudio.legend_sync import install_legend_sync
from fiberstudio.plots import mean_figure


def test_line_fill_and_scatter_legend_colors_sync_before_render():
    fig=Figure();canvas=FigureCanvasAgg(fig);install_legend_sync(fig);ax=fig.subplots()
    line=ax.plot([0,1],[0,1],label='line')[0]
    band=ax.fill_between([0,1],[0,0],[1,1],label='band',alpha=.2)
    points=ax.scatter([.5],[.5],label='points');legend=ax.legend();canvas.draw()
    line.set_color('#ffaa00');band.set_facecolor('#ff0000');points.set_facecolor('#00ff00');canvas.draw()
    handles=legend.legend_handles
    assert to_hex(handles[0].get_color())=='#ffaa00'
    assert to_hex(handles[1].get_facecolor())=='#ff0000'
    assert to_hex(handles[2].get_facecolor()[0])=='#00ff00'


def test_mean_sem_display_and_independent_colors():
    c=SimpleNamespace(time=np.arange(3),matrix=np.array([[1,2,3],[2,3,4]]),mean=np.array([1.5,2.5,3.5]),sem=np.ones(3)*.5,metric='dff',name='test',labels=['a','b'])
    fig=mean_figure(c,individuals=False,show_mean=False,show_sem=True,sem_color='#ff0000');ax=fig.axes[0]
    assert not any(line.get_gid()=='alignment-mean' for line in ax.lines)
    assert to_hex(ax.collections[0].get_facecolor()[0])=='#ff0000'
    fig=mean_figure(c,show_mean=True,show_sem=False,mean_color='#00ff00');ax=fig.axes[0]
    assert not ax.collections
    assert to_hex(next(line for line in ax.lines if line.get_gid()=='alignment-mean').get_color())=='#00ff00'
