import json,os,time
from pathlib import Path
from PyQt5 import QtWidgets as W,QtCore
from test_multi_preview import view,app,settle
from fiberstudio import appearance
from fiberstudio.app import Window


def test_appearance(view,app,monkeypatch):
    w,pre,panel,errors=view
    folder=os.environ.get('THEME_PREVIEW')
    def shot(name):
        settle(app)
        if folder:
            path=Path(folder);path.mkdir(exist_ok=True)
            w.grab().save(str(path/(name+'.png')))
    w.resize(1560,980)
    w.language.setCurrentIndex(w.language.findData('zh'))
    w.apply_fonts(14,10)
    def select(mode,ok=True):
        def choose():
            dialog=app.activeModalWidget()
            combo=dialog.findChild(W.QComboBox,'appearanceMode')
            combo.setCurrentIndex(combo.findData(mode))
            for k,x in dict(trace=1.3,axis=.9,event=1.5).items():
                dialog.findChild(W.QDoubleSpinBox,'width_'+k).setValue(x if ok else 2.)
            if folder and mode=='dark':
                app.processEvents()
                Path(folder).mkdir(exist_ok=True)
                dialog.grab().save(str(Path(folder)/'settings.png'))
            dialog.accept() if ok else dialog.reject()
        QtCore.QTimer.singleShot(0,choose)
        w.show_display_settings()
    select('dark')
    assert w.appearance=='dark' and json.loads(w.preference_path.read_text('utf8'))['appearance']=='dark'
    panel.canvas.draw()
    assert panel.figure.get_facecolor()[:3]==(1,1,1)
    shot('channels')
    pre.tabs.setCurrentWidget(pre.bench.qc);pre.bench.refresh();shot('quality')
    pre.tabs.setCurrentIndex(1);pre.side_tabs.setCurrentIndex(2);pre.file_panel.set_expanded(False)
    shot('pretreat')
    w.mode.setCurrentIndex(w.mode.findData('trials'));w.load_demo()
    timeout=time.time()+45
    while w.worker and w.worker.isRunning() and time.time()<timeout:settle(app)
    settle(app)
    for name in ('mean','heat','raw'):
        w.tabs.setCurrentWidget(w.pages[name+'_tab'])
        settle(app)
        getattr(w,name+'_canvas').draw()
        shot(name)
    select('light',False)
    assert w.appearance=='dark'
    assert w.line_widths==dict(trace=1.3,axis=.9,event=1.5)
    ax=w.raw_fig.axes[0]
    assert ax.spines['left'].get_linewidth()==.9
    assert next(l for l in ax.lines if getattr(l,'_fiber_signal_line',False)).get_linewidth()==1.3
    assert next(l for l in ax.lines if l.get_gid()=='event-1').get_linewidth()==1.5
    assert ax.yaxis.get_gridlines()[0].get_linewidth()==.6
    app.setProperty('fiberDark',False)
    other=Window()
    assert other.appearance=='dark' and app.property('fiberDark')
    other._restarting=True;other.close()
    monkeypatch.setattr(appearance,'system_dark',lambda:False)
    select('system')
    assert not app.property('fiberDark')
    monkeypatch.setattr(appearance,'system_dark',lambda:True)
    w.check_system_theme()
    assert app.property('fiberDark')
    w.set_appearance('light')
    w.set_line_widths({})
    assert not errors

