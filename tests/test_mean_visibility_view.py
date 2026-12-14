import numpy as np
import pytest
from test_multi_preview import view,app,settle
from test_aligned_analysis import aligned_result


@pytest.mark.parametrize('initial_mean',[True,False])
def test_layer_toggles_preserve_axes_limits_styles_and_heatmap(view,app,initial_mean):
    window,pre,_,errors=view
    window.show_mean.setChecked(initial_mean)
    window.analysis_done(aligned_result(pre));window.tabs.setCurrentWidget(window.pages['mean_tab']);settle(app)
    axes=list(window.mean_fig.axes);heat_axes=list(window.heat_fig.axes)
    for index,axis in enumerate(axes):
        axis.set_xscale('symlog');axis.set_xlim(-1+index,3+index);axis.set_ylim(2+index,-.5-index)
    window.mean_canvas.draw();settle(app)
    before=[(ax.get_xlim(),ax.get_ylim(),ax.get_xscale()) for ax in axes]
    line=next(line for line in axes[0].lines if line.get_gid()=='alignment-mean');line.set_color('#123456')
    toolbar=window.mean_canvas.plot_navigation.toolbar;history=len(toolbar._nav_stack)
    for box,gid in ((window.individual,'alignment-individual'),(window.show_mean,'alignment-mean'),(window.show_sem,'alignment-sem')):
        for checked in (False,True,False,True):
            box.setChecked(checked);settle(app);window.mean_canvas.draw()
            assert list(window.mean_fig.axes)==axes and list(window.heat_fig.axes)==heat_axes
            assert [(ax.get_xlim(),ax.get_ylim(),ax.get_xscale()) for ax in axes]==before
            artists=[artist for ax in axes for artist in list(ax.lines)+list(ax.collections) if artist.get_gid()==gid]
            assert artists and all(artist.get_visible()==checked for artist in artists)
            assert line.get_color()=='#123456' and len(toolbar._nav_stack)==history
    assert not errors
