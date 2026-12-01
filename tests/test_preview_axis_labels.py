import numpy as np
from test_multi_preview import view, app, settle


def test_result_axis_tracks_metric_and_ratio_channel(view,app):
    window,pre,_,errors=view
    window.language.setCurrentIndex(window.language.findData('en'))
    pre.tabs.setCurrentWidget(pre.preview)
    for name in ('CH1-410','CH1-Ratio'):
        pre.preview_channel.setCurrentIndex(pre.preview_channel.findText(name))
        for metric,suffix in [('processed','processed'),('dff','dR_R0' if name.endswith('Ratio') else 'dF_F0'),('z','zscore')]:
            pre.metric.setCurrentIndex(pre.metric.findData(metric));pre.draw();settle(app)
            axes=pre.figure.axes
            assert axes[0].get_ylabel()=='Raw Fluo.'
            expected={'processed':'Final signal','z':'Z-score','dff':'ΔR/R0' if name.endswith('Ratio') else 'ΔF/F0'}[metric]
            assert axes[-1].get_ylabel()==expected
            # The axis describes the data actually plotted, not just the dropdown caption.
            y=axes[-1].lines[0].get_ydata()
            np.testing.assert_allclose(y,pre.record()['result'][name+' | '+suffix])
    assert not errors,errors
