import time
import numpy as np
import pandas as pd
import pytest
from PyQt5 import QtCore,QtWidgets as W
from test_multi_preview import view,app,await_work


def test_falling_100_marker_at_peak_and_exported_t50_origin(view,app,tmp_path):
    _,pre,_,errors=view;record=pre.record();t=record['result']['Time(s)'].to_numpy()
    record['result']['CH1-410 | dF_F0']=np.interp(t,[0,10,20,40,50],[.2,.1,1.,.5,0.])
    pre.tabs.setCurrentWidget(pre.research);pre.research.tabs.setCurrentIndex(2);k=pre.research.kinetic
    k.all.setChecked(False);k.channels.item(0).setCheckState(QtCore.Qt.Checked)
    k.windows.item(0,1).setText('0');k.windows.item(0,2).setText('50')
    k.windows.cellWidget(0,3).setCurrentIndex(1)
    k.level.setCurrentIndex(k.level.findData('minmax'));k.lower.setValue(50);k.upper.setValue(100)
    k.endpoint_override.setChecked(True);k.endpoint_level.setValue(0.)
    k.latency.setChecked(False);k.tau.setChecked(False);k.calculate();await_work(pre,app)
    assert not errors
    row=k.summary.iloc[0];assert row.t50_origin_s==20 and row.t50_s==20 and row.t50_time_s==40
    axis=k.figure.axes[0]
    first=next(text for text in axis.texts if text.get_gid()=='kinetic-from-percent')
    last=next(text for text in axis.texts if text.get_gid()=='kinetic-to-percent')
    assert first.get_text()=='100%' and first.xy[0]==20
    assert last.get_text()=='50%' and last.xy[0]==40
    frame=k.display_summary();assert frame.iloc[0].t50_origin_s==20
    frame.to_csv(tmp_path/'t50.csv',index=False)
    assert pd.read_csv(tmp_path/'t50.csv').iloc[0].t50_s==20
    k.figure.savefig(tmp_path/'falling-t50.png',dpi=120)
    state=k.snapshot();assert state['options']['endpoint_level']==0
    k.endpoint_override.setChecked(False);k.restore(state)
    assert k.endpoint_override.isChecked() and k.endpoint_level.value()==0


def test_zero_from_percent_shaded_reference_band_and_tau_marker(view,app,tmp_path):
    window,pre,_,errors=view;record=pre.record();t=record['result']['Time(s)'].to_numpy()
    record['result']['CH1-410 | dF_F0']=1-np.exp(-(t-10)/4)
    pre.tabs.setCurrentWidget(pre.research);pre.research.tabs.setCurrentIndex(2);k=pre.research.kinetic
    k.all.setChecked(False)
    for i in range(k.channels.count()):
        if k.channels.item(i).text()=='CH1-410':k.channels.item(i).setCheckState(QtCore.Qt.Checked)
    k.windows.item(0,1).setText('10');k.windows.item(0,2).setText('30')
    k.level.setCurrentIndex(k.level.findData('manual'));k.low.setValue(0);k.high.setValue(1)
    k.lower.setValue(0);k.upper.setValue(60);k.latency.setChecked(False);k.tau.setChecked(True)
    assert k.lower.value()==0
    k.calculate();await_work(pre,app)
    assert not errors,errors
    axis=k.figure.axes[0];labels=[line.get_label() for line in axis.lines]
    assert not set(labels).intersection({'T1','T2','t50'})
    assert any(p.get_gid()=='kinetic-transition-range' for p in axis.patches)
    assert {text.get_text() for text in axis.texts if text.get_gid() in ('kinetic-from-percent','kinetic-to-percent')}=={'0%','60%'}
    k.preview_analysis.setCurrentIndex(k.preview_analysis.findData('exponential'));axis=k.figure.axes[0]
    tau_line=next(line for line in axis.lines if line.get_gid()=='kinetic-tau')
    assert tau_line.get_xdata()[0]==pytest.approx(14,abs=.001) and tau_line.get_linestyle()=='--'
    state=k.snapshot();k.restore(state)
    assert k.lower.value()==0 and any(line.get_gid()=='kinetic-tau' for line in k.figure.axes[0].lines)
    k.figure.savefig(tmp_path/'kinetic-range-preview.png',dpi=120)

def test_kinetic_preview_latency_disabled_and_cursor_assignment(view,app):
    window,pre,_,errors=view;rp=pre.research;pre.tabs.setCurrentWidget(rp);rp.tabs.setCurrentIndex(2);k=rp.kinetic;app.processEvents()
    assert k.channels.count()==3 and k.preview.count()==3 and k.latency.isEnabled()
    assert window.active_cursor_manager() is k.canvas.cursors
    k.canvas.cursors.fetch('v',0);entries=window.cursor_entries('v');assert entries
    k.windows.item(0,1).setText(str(entries[0]['value']))
    k.windows.item(0,1).setText('15');k.windows.item(0,2).setText('30');k.tau.setChecked(True)
    k.calculate();await_work(pre,app);assert not errors,errors
    assert len(k.summary)==3 and not k.fits.empty
    k.preview_analysis.setCurrentIndex(k.preview_analysis.findData('exponential'))
    assert any(line.get_label()=='指数拟合' for line in k.figure.axes[0].lines)
    state=k.snapshot();k.restore(state);assert len(k.summary)==3
    table=pre.record()['result'];pre.record()['result']=table.drop(columns=[c for c in table if c.endswith(' | zscore')]);k.refresh();assert k.latency.isEnabled() and k.threshold.isEnabled()
    k.channels.item(0).setCheckState(QtCore.Qt.Unchecked);assert k.preview.count()==2
    pre.record()['result']=table

def test_region_crosscorrelation_preview_and_channel_space(view,app):
    _,pre,_,errors=view;rp=pre.research;pre.tabs.setCurrentWidget(rp);rp.tabs.setCurrentIndex(3);rp.start.setValue(0);rp.end.setValue(50);rp.lag.setValue(2);rp.regions()
    deadline=time.monotonic()+15
    while rp.worker and rp.worker.isRunning() and time.monotonic()<deadline:app.processEvents();time.sleep(.01)
    for _ in range(4):app.processEvents()
    assert not errors,errors
    assert rp.result_key()=='lag_curves' and len(rp.frames['region_summary'])==3
    assert not rp.canvas.isHidden() and rp.channels.maximumHeight()>100
    assert len(rp.figure.axes[0].lines)>=3 and rp.figure.axes[0].get_ylabel()=='交叉相关系数'
    assert rp.pair.count()==4
