import os
from pathlib import Path
import pytest
from PyQt5 import QtWidgets as W
from test_multi_preview import view,app,settle


@pytest.mark.parametrize('lang',['zh','en'])
def test_trace_layout(view,app,lang,monkeypatch):
    w,pre,_,errors=view
    b=pre.bench
    w.language.setCurrentIndex(w.language.findData(lang))
    w.apply_fonts(16,10)
    w.resize(960,670)
    pre.splitter.setSizes([325,635])
    pre.config().import_options['videos']=[dict(path='demo',anchors=[])]
    monkeypatch.setattr(b,'open',lambda:None)
    b.refresh()
    for i,p in enumerate(b.pages):
        pre.tabs.setCurrentWidget(p)
        settle(app)
        name='ROI-1_very_long_fluorescence_channel_name_470_410 | processed | dR_R0'
        b.signals[name]=b.y
        p.channel.addItem(name)
        p.channel.setCurrentText(name)
        for action in p.extra.menu().actions()[:3]:action.setChecked(True)
        b.events=[dict(time=x,label='Behavior '+str(j),code=j+1) for j,x in enumerate([0,1,2,3,56,57,58,59])]
        b.draw()
        if p==b.qc:
            b.qc_points={name:[(56+j*.12,100+j) for j in range(28)]}
            b.mark_issues()
        if p==b.peaks:
            b.intervals.setPlainText('0,10;10,20;20,30;30,40;40,50;50,59')
            b.detect()
        for width in (960,1380):
            w.resize(width,670 if width==960 else 860)
            settle(app)
            p.chart.draw()
            renderer=p.chart.get_renderer()
            for ax in p.chart.figure.axes:
                bounds=ax._left_title.get_window_extent(renderer)
                if ax._left_title.get_text():
                    assert bounds.x0>=-1 and bounds.x1<=p.chart.figure.bbox.x1+1
                boxes=[t.get_window_extent(renderer) for t in ax.texts
                       if hasattr(t,'_event_row') and t.get_visible() and t.get_text()]
                for j,box in enumerate(boxes):
                    assert not any(box.overlaps(other) for other in boxes[:j])
            if os.getenv('CAPTURE21'):
                p.grab().save(str(Path(os.environ['CAPTURE21'])/f'check-{lang}-{i}-{width}.png'))
            print(lang,i,width,p.width(),p.chart.width(),p.area.height(),p.table.height(),flush=True)
    assert not errors

