import json
import numpy as np
import pandas as pd
from PyQt5 import QtCore
from test_multi_preview import view,app,settle
from fiberstudio.core import Source
from fiberstudio.pretreat import Channel,Config,export_results
from fiberstudio.pretreat_export import quality_summary
from dataclasses import asdict


def test_raw_channels_stacked_scrollable_and_select_all(view,app,tmp_path):
    w,pre,_,errors=view;t=np.arange(0,120,.2);f=pd.DataFrame({'Time':t,'Events':0})
    names=[f'CH{r}-{wave}' for r in range(1,5) for wave in ('410','470','Ratio')]
    for i,name in enumerate(names):f[name]=np.sin(t)+i
    path=tmp_path/'many.csv';f.to_csv(path,index=False)
    w.set_project_mode('files');w.sources=[Source(str(path),f,'Time','Events',names,animal='test')];w.refresh_files();w.tabs.setCurrentWidget(w.pages['raw_tab']);settle(app);w.draw_raw();settle(app);w.raw_canvas.draw();settle(app)
    assert len(w.raw_fig.axes)==12 and w.preview_all.isChecked()
    assert [ax._channel_key for ax in w.raw_fig.axes]==names
    assert all(ax.bbox.height>100 and ax.get_legend() is None for ax in w.raw_fig.axes)
    assert w.raw_plot_scroll.verticalScrollBar().maximum()>0
    first=w.raw_fig.axes[0];first.set_xlim(10,20)
    assert all(ax.get_xlim()==(10,20) for ax in w.raw_fig.axes)
    assert all(ax.get_xticklabels() and any(label.get_visible() for label in ax.get_xticklabels()) for ax in w.raw_fig.axes)
    w.preview_all.setChecked(False);settle(app)
    assert not any(box.isChecked() for box in w.preview_actions.values()) and w.current_source().signals==names
    w.preview_all.setChecked(True);settle(app)
    assert all(box.isChecked() for box in w.preview_actions.values()) and len(w.raw_fig.axes)==12
    w.raw_plot_scroll.verticalScrollBar().setValue(w.raw_plot_scroll.verticalScrollBar().maximum());settle(app)
    from pathlib import Path
    out=Path(r'C:\Users\83598\Documents\Codex\2026-11-05\new-chat\work\raw-stack-nov10');out.mkdir(exist_ok=True);w.grab().save(str(out/'last-channels.png'))
    w.raw_plot_scroll.verticalScrollBar().setValue(0);settle(app);w.grab().save(str(out/'first-channels.png'))
    assert not errors,errors


def test_ratio_export_preserves_valid_values_and_missing_prefix(tmp_path):
    t=np.arange(100,dtype=float);table=pd.DataFrame({'Time(s)':t,'Events':0})
    channels=[]
    for i in range(1,5):
        name=f'CH{i}-Ratio';channels.append(Channel(name,f'ch{i}',derived_from=f'CH{i}-470',derived_reference=f'CH{i}-410'))
        v=np.sin(t/20);v[:20 if i==1 else 10 if i==3 else 0]=np.nan
        table[name+' | dR_R0']=v;table[name+' | zscore']=v*2
    details={'config':asdict(Config('raw.csv','Time','Events',channels=channels)),'warnings':[]}
    folder=tmp_path/'out';export_results([('raw.csv',table,details)],folder,stages=False,save_records=False,metrics=['dff','z'])
    restored=pd.read_csv(next(folder.glob('*.csv')))
    pd.testing.assert_frame_equal(restored,table,check_dtype=False,atol=1e-14)
    quality=quality_summary(table)
    assert next(r for r in quality if r['signal']=='CH1-Ratio | dR_R0')['first_valid_time_s']==20
    assert next(r for r in quality if r['signal']=='CH2-Ratio | dR_R0')['missing']==0
