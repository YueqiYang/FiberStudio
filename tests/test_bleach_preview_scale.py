import numpy as np
from test_multi_preview import view,app,settle


def test_bleaching_fit_does_not_change_home_or_optimize_y(view,app):
    _,pre,_,errors=view;pre.tabs.setCurrentWidget(pre.preview)
    pre.draw();settle(app)
    original=pre.figure.axes[0].get_ylim()
    pre.canvas.cursors.optimize_y();optimized=pre.figure.axes[0].get_ylim()
    record=pre.record();name=pre.channel().name
    record['bleach_result']=record['bleach_result'].copy()
    record['bleach_result'][name+' | fit']=1e9
    pre.navigation.edited.clear();pre.draw();settle(app)
    ax=pre.figure.axes[0]
    np.testing.assert_allclose(ax.get_ylim(),original)
    assert any(getattr(line,'_fiber_autoscale_exclude',False) for line in ax.lines)
    ax.set_ylim(-1e10,1e10);pre.canvas.cursors.optimize_y()
    np.testing.assert_allclose(ax.get_ylim(),optimized)
    pre.toolbar.home();np.testing.assert_allclose(ax.get_ylim(),original)
    assert not errors
