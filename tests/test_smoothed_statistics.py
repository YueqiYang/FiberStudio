import copy
import numpy as np
import pandas as pd
import pytest
from PyQt5 import QtWidgets as W
from fiberstudio.curves import process_curves
from fiberstudio.pretreat_stats import calculate_statistics
from fiberstudio.statistics_ui import StatisticsWorker
from fiberstudio.smoothing_ui import StatisticsSmoothingDialog
from test_multi_preview import view,app,await_work
from test_multi_preview import settle


@pytest.mark.parametrize('method',['mean','savgol','butterworth'])
def test_worker_smooths_before_windowing_preserving_source_and_events(method):
    t=np.arange(0,20,.1);y=np.sin(t)+np.where(np.arange(len(t))%2,1.,-1.)
    y[80:85]=np.nan
    table=pd.DataFrame({'Time(s)':t,'Events':np.zeros(len(t),int),'A | dF_F0':y,'A | zscore':2*y})
    original=table.copy(deep=True);events=[dict(index=0,code=2,label='custom',time=7.07)]
    options=dict(codes='all',dff=True,z=True,channels=['A'],windows=[dict(label='w',start=-1,end=2)],time_mode='event',smoothing=dict(method=method,window_s=1.,polynomial=2,cutoff_hz=1.))
    worker=StatisticsWorker([(0,table,events,{},'A.csv')],options);captured=[]
    worker.completed.connect(lambda rows,error:captured.append((rows,error)));worker.run()
    rows,error=captured[0];assert error is None
    actual=rows[0][1]
    smooth,_=process_curves(table,dict(options['smoothing'],smooth=True))
    expected=calculate_statistics(smooth,options['windows'],metrics=['dff','z'],events_override=events)
    for col in ['mean','maximum','minimum','sd','auc','maximum_time_s','n']:
        np.testing.assert_allclose(actual[col],expected[col],equal_nan=True)
    assert actual.event_time_s.eq(7.07).all() and actual.note.str.contains('Smoothed statistics').all()
    pd.testing.assert_frame_equal(table,original)


def test_statistics_smoothing_dialog_cancel_and_confirm_persist(view,app,monkeypatch):
    _,pre,_,errors=view;stats=pre.statistics;record=pre.record()
    stats.time_mode.setCurrentIndex(stats.time_mode.findData('absolute'))
    stats.windows.item(0,1).setText('5');stats.windows.item(0,2).setText('15')
    before=record['result'].copy(deep=True);config=copy.deepcopy(record['config'].curve)
    monkeypatch.setattr(StatisticsSmoothingDialog,'exec_',lambda self:W.QDialog.Rejected)
    stats.calculate_smoothed();assert stats.worker is None
    def choose(dialog):
        dialog.fields.method.setCurrentIndex(dialog.fields.method.findData('mean'));dialog.fields.window.setValue(2.)
        dialog.accept();return W.QDialog.Accepted
    monkeypatch.setattr(StatisticsSmoothingDialog,'exec_',choose)
    stats.calculate_smoothed();await_work(pre,app)
    assert not errors and not stats.frame.empty and stats.frame.note.str.contains('window_s=2').all()
    assert stats.snapshot()['smoothing']['window_s']==2
    state=stats.snapshot();stats.restore_options(state);assert stats.smoothing['window_s']==2
    assert record['config'].curve==config
    pd.testing.assert_frame_equal(record['result'],before)
    stats.calculate();await_work(pre,app)
    assert stats.smoothing is None and not stats.frame.note.str.contains('Smoothed statistics').any()


def test_dialog_fields_match_curve_processing_and_method_enabling(view):
    _,pre,_,_=view;dialog=StatisticsSmoothingDialog(pre.statistics,dict(method='savgol',window_s=3.,polynomial=3))
    assert dialog.fields.options()['method']=='savgol' and dialog.fields.order.value()==3
    assert dialog.fields.order.isEnabled() and not dialog.fields.cutoff.isEnabled()
    dialog.fields.method.setCurrentIndex(dialog.fields.method.findData('butterworth'))
    assert dialog.fields.cutoff.isEnabled() and not dialog.fields.window.isEnabled()
    dialog.fields.method.setCurrentIndex(0)
    assert dialog.fields.window.isEnabled() and not dialog.fields.order.isEnabled()
    assert [dialog.fields.method.itemText(i) for i in range(3)]==[pre.curves.method.itemText(i) for i in range(3)]
    dialog.close()


@pytest.mark.parametrize('lang',['zh','en'])
def test_statistics_action_rows_do_not_overlap_after_font_and_width_changes(view,app,lang):
    window,pre,_,_=view;stats=pre.statistics
    window.language.setCurrentIndex(window.language.findData(lang));window.apply_fonts(16,10)
    pre.tabs.setCurrentWidget(pre.research);pre.research.tabs.setCurrentIndex(0)
    for width in (1280,880,1280):
        window.resize(width,850);settle(app)
        buttons=stats.actions_widget.buttons
        for i,button in enumerate(buttons):
            assert stats.actions_widget.rect().contains(button.geometry())
            for other in buttons[i+1:]:assert not button.geometry().intersects(other.geometry())
        parent=stats.controls_scroll.widget()
        save=next(b for b in parent.findChildren(W.QPushButton) if 'CSV' in b.text())
        assert stats.actions_widget.geometry().bottom()<save.geometry().top()
