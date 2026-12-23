from test_multi_preview import view,app,settle
import numpy as np
from pathlib import Path
import os,time
from PyQt5 import QtCore as Q

def wait(p,app):
    end=time.time()+30
    while p.worker is not None and time.time()<end:
        app.processEvents()
        time.sleep(.02)
    settle(app)
    assert p.worker is None and p.batch,p.note.text()

def test_spectrum_pages(view,app):
    w,pre,_,errors=view
    w.resize(1500,950)
    pre.file_panel.set_expanded(False)
    w.language.setCurrentIndex(w.language.findData('zh'))
    p=pre.bench.spectrum
    pre.tabs.setCurrentWidget(p)
    settle(app)
    assert not errors
    t=np.arange(0,480,.1)
    rng=np.random.default_rng(40)
    wave=lambda x:np.sin(2*np.pi*.18*x)+np.sin(2*np.pi*.65*x)*np.exp(-((x-270)/75)**2)*2
    a=wave(t)+rng.normal(0,.6,len(t))
    b=.6*wave(t-.8)+rng.normal(0,.65,len(t))
    import pandas as pd
    p.inputs={'CH1-470':(t,pd.Series(a)),'CH2-470':(t,pd.Series(b))}
    from fiberstudio.spectral_ui import replace
    replace(p.channel,p.inputs,'CH1-470')
    replace(p.other,p.inputs,'CH2-470')
    p.data=lambda i:(p.inputs,[])
    out=os.getenv('SPECTRAL_SHOTS')
    for mode,method,name in [(0,'Welch','psd'),(1,'CWT','wavelet'),(2,'Coherence / CSD','pair'),(2,'WTC','wtc')]:
        p.mode.setCurrentIndex(mode)
        p.method.setCurrentText(method)
        p.compare.setCurrentIndex(2)
        p.fields['high'].setValue(2)
        p.fields['low'].setValue(.02)
        p.fields['bands'].setPlainText('.1,.3,Low\n.4,.9,High')
        p.fields['window'].setValue(50)
        p.calculate()
        wait(p,app)
        assert p.batch['options']['method']==method and not errors
        if mode==2:
            assert any(k.startswith('coherence_') for k in p.frames)
            if out and name=="pair":
                p.chart.draw();settle(app)
                assert p.grab().save(str(Path(out)/"matrix.png"))
            p.result_box.setCurrentIndex(p.result_box.count()-1)
            p.plot()
        p.chart.draw()
        settle(app)
        if out:
            Path(out).mkdir(exist_ok=True)
            assert p.grab().save(str(Path(out)/(name+'.png')))
        assert 'spectrum' in p.frames
        from fiberstudio.spectral_batch import decode
        r=decode(p.stored)['results'][0]
        assert len(r['spectrum'])>2
        if mode==1:
            assert p.create.isEnabled()
            assert r['traces'][0].shape[1]==3


def test_pairing_and_restore(view,app,tmp_path,monkeypatch):
    from test_trial_batch import sources
    from fiberstudio.core import get_arrays,detect_events
    import copy,json
    w,_,_,errors=view
    w.set_project_mode('files')
    w.sources=sources(tmp_path)
    a,b=w.sources
    a.frame.attrs['file_identity']={'condition':'drug'}
    b.frame.attrs['file_identity']={'condition':'control'}
    b.animal=a.animal
    missing=copy.deepcopy(a)
    missing.animal='missing'
    missing.path='missing.csv'
    w.sources.append(missing)
    w.refresh_files()
    p=w.bench.spectrum
    w.tabs.setCurrentWidget(p)
    settle(app)
    assert not errors and p.current is a
    p.scope.setCurrentIndex(2)
    p.compare.setCurrentIndex(3)
    p.control.setCurrentText('control')
    p.fields['window'].setValue(10)
    p.fields['bands'].setPlainText('.1,.9')
    p.intervals.setPlainText('0,35,test')
    p.apply_ranges('checked_all')
    assert p.ranges_for(1,'A')=='0,35,test'
    p.calculate()
    wait(p,app)
    assert len(p.batch['results'])==1
    assert p.batch['issues'][0]['animal']=='missing'
    assert p.batch['results'][0]['meta']['reference_source']==b.path
    snap=json.loads(json.dumps(w.session_snapshot()))['view']['spectra'][0]
    p.restore(snap)
    assert 'diff' in p.frames['spectrum']
    assert p.control.currentText()=='control'
    w.set_project_mode('trials')
    w.trial_batch.setChecked(True)
    w.tabs.setCurrentWidget(p)
    p.refresh()
    p.mode.setCurrentIndex(1)
    p.scope.setCurrentIndex(0)
    p.calculate()
    wait(p,app)
    assert p.batch['options']['method']=='STFT'
    created=[]
    original=w.new_project
    def opening(mode):
        child=original(mode)
        created.append(child)
        return child
    monkeypatch.setattr(w,'new_project',opening)
    p.new_project()
    try:
        s=created[0].sources[0]
        time_axis,ev=get_arrays(s)
        assert np.allclose(np.diff(time_axis),5)
        assert [e['time'] for e in detect_events(time_axis,ev)]==[10,20]
        assert created[0].input_kind.currentData()=="power"
        assert created[0].step.value()==5
        assert s.animal==a.animal
        from fiberstudio.core import analyze,Settings
        from fiberstudio.aligned_analysis import aligned_records
        power=analyze([s],Settings(input_kind='power',window_start=-5,window_end=10,step=5))
        assert power.channels and all(c.metric=='power' for c in power.channels.values())
        assert aligned_records(power)[0]
    finally:
        created[0]._restarting=True
        created[0].close()
    assert not errors


def test_spectral_popup(view,app,monkeypatch):
    from PyQt5 import QtWidgets as W
    w,pre,_,errors=view
    p=pre.bench.spectrum
    pre.tabs.setCurrentWidget(p)
    settle(app)
    assert not errors
    p.mode.setCurrentIndex(1)
    p.fields['window'].setValue(10)
    p.fields['bands'].setPlainText('.1,1')
    p.calculate()
    wait(p,app)
    monkeypatch.setattr(W.QMessageBox,'warning',lambda *args:errors.append(str(args[-1])))
    pop=p.chart.plot_popup.open(p.heat_ax)
    assert pop is not None,errors
    assert 'map_1' in pop.csv_tables()
    pop.close()
    settle(app)
    for idx in (2,3,4,0):
        p.layout_mode.setCurrentIndex(idx)
        p.plot()
        p.chart.draw()
    assert not errors


def test_narrow_spectrum(view,app):
    w,pre,_,errors=view
    w.language.setCurrentIndex(w.language.findData("en"))
    w.apply_fonts(16,10)
    w.resize(1070,800)
    pre.file_panel.set_expanded(False)
    p=pre.bench.spectrum
    pre.tabs.setCurrentWidget(p)
    settle(app)
    p.fields["window"].setValue(10)
    p.fields["bands"].setPlainText(".1,1")
    p.calculate()
    wait(p,app)
    assert "spectrum" in p.frames and not errors
    out=os.getenv("SPECTRAL_SHOTS")
    if out:
        assert p.grab().save(str(Path(out)/"english.png"))
