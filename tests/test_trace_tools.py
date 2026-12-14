import os
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from PyQt5 import QtWidgets as W
from test_multi_preview import view,app,settle
from test_trial_batch import sources
from fiberstudio import trace_tools as tt
from fiberstudio.kinetics import kinetics
from fiberstudio.result_cache import pack,unpack


def test_peaks():
    t=np.arange(60.)
    y=np.zeros(60)
    y[10],y[20],y[30]=5,-4,7
    y[40]=np.nan
    peaks,stats=tt.detect(t,y,[(0,50)],[(0,8)],[(28,35)],direction=2,prominence=1)
    assert [h['time_s'] for h in peaks]==[10,20]
    assert stats[0]['valid_s']==39
    assert peaks[0]['width_s']==1
    assert tt.windows('-5,3,4',t,[dict(time=10,code=4)])==[(5,13)]
    assert any(r['metric']=='Valid %' and r['time_s']==40 for r in tt.quality(t,{'x':y}))


def test_sync_and_formats(tmp_path):
    p=[[0,2],[10,13],[20,22]]
    np.testing.assert_allclose(tt.sync(tt.sync(np.arange(23),p),p,True),np.arange(23))
    with pytest.raises(ValueError):tt.sync(0,[[1,4],[2,3]])
    path=tmp_path/'track.csv'
    path.write_text('scorer,DLC,DLC\nbodyparts,nose,nose\ncoords,x,y\n0,0,0\n1,3,4\n')
    df=tt.read_behavior(path)
    t=np.arange(10.)
    out,_=tt.behavior(df,'frame','nose.x','nose.y','','',2,1,t,t)
    assert out.speed[1]==10 and out.signal[1]==1.5
    for header,rows,cols in [
        ('Start (s),Stop (s),Behavior','1,3,eat',('Start (s)','','','Behavior','Stop (s)')),
        ('frame,Rearing','0,0\n1,1\n2,1\n3,0',('frame','','','Rearing','')),
        ('frame_idx,nose.x,nose.y','1,0,1\n2,1,1',('frame_idx','nose.x','nose.y','','')),
        ('time,label','1,run\n2,run\n3,0',('time','','','label',''))]:
        path.write_text(header+'\n'+rows+'\n')
        out,events=tt.behavior(tt.read_behavior(path),*cols,0,0,t,t)
        if cols[3]:assert events[0][1:]==(1,3)
        else:assert out.speed[1]==1


@pytest.mark.parametrize('direction,sign,k',[('rise',1,3),('fall',-1,2)])
def test_latency(direction,sign,k):
    y=np.array([9,10,11,10,10+sign*4,10+sign*5],float)
    df=pd.DataFrame({'Time(s)':np.arange(6),'v':y,'z':y-10})
    def run(col,**kw):
        return kinetics(df,[col],[dict(label='r',start=3,end=5)],direction=direction,fit_tau=False,measure_transition=False,**kw)[0].iloc[0]
    r=run('v',latency_baseline=[0,2,2,3])
    assert r.threshold==10+sign*k and r.baseline_sd==1
    assert r.latency_s==run('z',threshold=sign*k).latency_s
    assert np.isnan(run('v',latency_baseline=[-10,-5,2,3]).latency_s)


@pytest.mark.parametrize('lang',['zh','en'])
def test_workbench(view,app,tmp_path,monkeypatch,lang):
    import cv2
    w,pre,_,errors=view
    w.language.setCurrentIndex(w.language.findData(lang))
    w.apply_fonts(16,10)
    w.resize(1120,800)
    b=pre.bench
    tabs=pre.tabs
    def visit(page):
        tabs.setCurrentWidget(page);settle(app)
        assert not errors
        if os.getenv('CAPTURE21'):page.grab().save(str(Path(os.environ['CAPTURE21'])/(lang+page.title[1]+'.png')))
    assert not tabs.isTabEnabled(tabs.indexOf(b.video))
    visit(b.qc)
    assert len(b.qc.df)
    pdf=tmp_path/'qc.pdf'
    monkeypatch.setattr(W.QFileDialog,'getSaveFileName',lambda *a:(str(pdf),''))
    b.pdf()
    assert pdf.read_bytes().startswith(b'%PDF')
    visit(b.peaks)
    assert b.prominence_unit=='Absolute' and b.fields['prominence'].value()==0
    b.prominence_mode.setCurrentText('SD')
    assert b.fields['prominence'].value()==2
    b.fields['prominence'].setValue(1.5)
    b.prominence_mode.setCurrentText('Absolute')
    assert b.fields['prominence'].value()==0
    b.prominence_mode.setCurrentText('SD')
    assert b.fields['prominence'].value()==1.5
    b.intervals.setPlainText('0,30')
    b.detect()
    assert b.stats[0]['min_prominence']==pytest.approx(1.5*b.y[b.t<=30].std(ddof=1))
    assert pre.log.entries[-1]['fields']['parameters']['prominence_mode']=='SD'
    area=b.peaks.form.parentWidget().parentWidget().parentWidget()
    b.prominence_mode.setCurrentText('MAD')
    area.ensureWidgetVisible(b.fields['smoothing'])
    settle(app)
    if os.getenv('CAPTURE21'):b.peaks.grab().save(str(Path(os.environ['CAPTURE21'])/(lang+'Prominence.png')))
    b.seek(5)
    b.manual()
    assert b.stats[0]['count']>=1
    path=tmp_path/'track.csv'
    path.write_text('time,x,y,label\n1,2,3,eat\n2,3,4,0\n')
    monkeypatch.setattr(W.QFileDialog,'getOpenFileName',lambda *a:(str(path),''))
    visit(b.behavior)
    b.load();b.join();b.map()
    monkeypatch.setattr(W.QMessageBox,'question',lambda *a:W.QMessageBox.Yes)
    b.commit()
    assert b.events[0]['label']=='eat'
    path=tmp_path/'video.avi'
    writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'MJPG'),10,(160,100))
    for i in range(20):writer.write(np.full((100,160,3),i*10,np.uint8))
    writer.release()
    from PyQt5.QtTest import QTest
    from PyQt5.QtCore import Qt
    assert tabs.widget(tabs.count()-1) is pre.log
    assert w.tabs.widget(w.tabs.count()-1) is w.log
    bar=tabs.tabBar()
    pos=bar.tabRect(tabs.indexOf(b.video)).center()
    def dialog(box):
        assert box.text() in ('暂未关联视频','No video linked yet')
        box.clickedButton=lambda:box.buttons()[0]
        return 0
    with monkeypatch.context() as patch:
        patch.setattr(W.QMessageBox,'exec_',dialog)
        QTest.mouseClick(bar,Qt.LeftButton,pos=pos)
        settle(app)
    assert tabs.currentWidget() is b.video
    visit(b.video)
    b.anchors.setPlainText('0,5\n1,6')
    b.apply();b.seek(5.5)
    assert b.frame==5 and not b.picture.pixmap().isNull()
    b.play();b.clock-=.1;b.tick();assert b.frame==6
    b.step(0);assert not b.timer.isActive()
    b.mark(True);b.step(2);b.mark(True)
    assert b.video.df.iloc[1].video_s==pytest.approx(.6)
    assert len(b.video.df)==2
    assert b.events[-1]['duration_s']==pytest.approx(.2)
    b.seek(10);assert b.picture.text()
    b.change(0,0,True)
    assert not tabs.isTabEnabled(tabs.indexOf(b.video))
    actions=[e['action'] for e in pre.log.entries]
    assert {'detect','manual','load','join','map','commit','video_link','apply','mark','video_remove'}<=set(actions)
    assert actions.count('mark')==1
    w.set_project_mode('trials')
    w.sources=sources(tmp_path);w.refresh_files();settle(app)
    b=w.bench
    b.change(0,None,False)
    tabs=w.tabs
    visit(b.video)
    assert len(b.video.df)==2
    assert len([x for x in b.ax.lines if x.get_gid()=='event-line'])==2
    b.seek(.5);b.mark(False)
    assert len([x for x in b.ax.lines if x.get_gid()=='event-line'])==3
    assert len(b.video.df)==3
    b.locate(1)
    assert b.pos==10
    assert len(unpack(pack(w.sources[0].frame),frame=True).attrs['event_overrides'])==3
    w.file_list.setCurrentRow(1);settle(app)
    assert not tabs.isTabEnabled(tabs.indexOf(b.video))
    assert not errors

def test_navigation_and_qc(view,app,tmp_path):
    from types import SimpleNamespace
    from fiberstudio.event_display import hit_event,details
    w,pre,multi,errors=view
    b=pre.bench
    pre.tabs.setCurrentWidget(b.qc);settle(app)
    p=b.qc
    assert w.active_cursor_manager() is p.chart.cursors
    assert set(p.df.stage)=={'import','processed'}
    assert not any(k.endswith((' | offset',' | bleach',' | fit',' | raw')) for k in b.signals)
    assert 'CH1-410 | processed' in b.signals
    assert any(k.endswith(' | dR_R0') for k in b.signals)
    assert any(k.endswith(' | zscore') for k in b.signals)
    assert any(r['channel'].endswith(' | fit') for r in b.quality_rows)
    p.extra.menu().actions()[1].trigger()
    settle(app)
    assert len(p.chart.figure.axes)==2
    b.quality_rows=[dict(stage='import',channel=name,metric='Jump',value=2,status='Check',times_s=[2.,4.] if idx==0 else [4.,6.]) for idx,name in enumerate(list(b.signals)[:2])]
    b.qc_view.setCurrentIndex(1)
    b.show_quality()
    p.chart.draw()
    assert p.df.number.tolist()==[1,2,3]
    for j,axis in enumerate(p.chart.figure.axes):
        lines=next(a for a in axis.collections if a.get_gid()=='qc-lines')
        assert len(lines.get_segments())==2
        labels=next(a for a in axis.artists if a.get_gid()=='qc-numbers')
        assert [n for x,group in labels.groups for n in group]==[1+j,2+j]
    b.locate(1)
    assert b.pos==4
    b.seek(10.5)
    assert all(any(t.get_text()=='10.5 s' for t in ax.texts) for ax in p.chart.figure.axes)
    p.toggle.click();settle(app)
    assert p.channel.isVisible()==False
    p.toggle.click()
    p.table.selectRow(0);p.table.copy_data()
    assert p.df.iloc[0].channel in W.QApplication.clipboard().text()
    ax=b.ax
    p.chart.draw()
    lo,hi=ax.get_xlim()
    p.nav.scroll(SimpleNamespace(x=ax.bbox.x0+ax.bbox.width*.5,y=ax.bbox.y0,step=1))
    assert np.ptp(ax.get_xlim())<hi-lo
    pre.record()['frame'].loc[30,'Events']=1
    pre.record()['frame'].loc[80,'Events']=2
    pre.tabs.setCurrentWidget(multi);multi.show_events.setChecked(True);settle(app)
    multi.canvas.draw()
    ax=multi.figure.axes[0]
    rect=[t for t in ax.texts if t.get_gid()=='event-label'][1].get_window_extent(multi.canvas.get_renderer())
    hit=hit_event(SimpleNamespace(inaxes=ax,x=rect.x0+1,y=rect.y0+1,canvas=multi.canvas))
    assert hit[1]==1
    dlg=details(multi.canvas,hit,b.tx);settle(app)
    assert dlg.findChild(W.QTableView).selectionModel().selectedRows()[0].row()==1
    dlg.close()
    assert not errors


def test_auto_quality_at_import(view,app,tmp_path):
    _,pre,_,errors=view
    f=tmp_path/'another.csv'
    pre.record()['frame'].to_csv(f,index=False)
    pre.import_paths([f],interactive=False)
    assert pre.records[-1]['frame'].attrs['trace_quality'][0]['stage']=='import'
    assert pre.log.entries[-1]['action']=='qc'
    assert not errors

def test_qc_groups_metrics_and_simultaneous_hits():
    t=np.arange(8.)
    y=np.array([1,2,np.nan,4,5,np.nan,7,8])
    rows=[dict(r,stage='import') for r in tt.quality(t,{'A':y,'B':y})]
    summary,issues=tt.qc_tables(rows)
    assert len(summary)==2
    assert summary['Sampling (Hz)'].tolist()==[1,1]
    assert summary['Issue times'].tolist()==[2,2]
    assert set(summary.status)=={'Check'}
    assert issues.number.tolist()==[1,2]
    assert issues.time_s.tolist()==[2,5]
    assert issues.channel.tolist()==['A; B','A; B']


@pytest.mark.parametrize('sign',[1,-1])
def test_prominence_reference(sign):
    t=np.arange(9.)
    y=sign*np.array([-1,0,1,0,2.5,0,4,0,0])
    def peaks(mode):
        return tt.detect(t,y,[(3,8)],[(0,2)],method='Absolute',threshold=0,
                         direction=int(sign<0),prominence_mode=mode,prominence=2)
    assert [p['time_s'] for p in peaks('SD')[0]]==[4,6]
    assert [p['time_s'] for p in peaks('MAD')[0]]==[6]
    assert peaks('MAD')[1][0]['min_prominence']==pytest.approx(2*1.4826)
    with pytest.raises(ValueError):tt.detect(t,y*0,[(0,8)],prominence_mode='SD',prominence=2)
    with pytest.raises(ValueError):tt.detect(t,y,[(0,8)],[(0,.2)],method='Absolute',prominence_mode='MAD',prominence=1)


def test_prominence_uses_smoothed_window():
    t=np.arange(10.)
    y=np.array([0,0,3,0,0,0,0,9,0,0])
    _,stats=tt.detect(t,y,[(0,4),(5,9)],exclude=[(5,5)],method='MAD',
                      smoothing=3,prominence_mode='SD',prominence=2)
    assert stats[0]['min_prominence']==pytest.approx(2*np.std([0,1,1,1,0],ddof=1))
    assert stats[1]['min_prominence']==pytest.approx(2*np.std([4.5,3,3,0],ddof=1))

