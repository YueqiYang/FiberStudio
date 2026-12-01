"""Sampling-rate estimates from observed timestamps, independent of vendor metadata."""
import numpy as np
import pandas as pd


def sampling_info(values,unit='s'):
    t=pd.to_numeric(pd.Series(values),errors='coerce').to_numpy(float)
    if len(t)<2 or not np.isfinite(t).all():return {'valid':False,'reason':'insufficient'}
    dt=np.diff(t)*{'ms':.001,'s':1.,'min':60.,'h':3600.}[unit]
    if np.any(dt<=0):return {'valid':False,'reason':'order'}
    step=float(np.median(dt));gaps=int(np.sum(dt>5*step))
    irregular=bool(np.any(np.abs(dt-step)>max(1e-9,step*.01)))
    return dict(valid=True,hz=1/step,step_s=step,irregular=irregular,gaps=gaps,samples=len(t))


def sampling_text(values,unit='s',lang='zh'):
    info=sampling_info(values,unit);zh=lang=='zh'
    if not info['valid']:
        return ('无法识别：时间列需至少两个有效且严格递增的值。' if zh else 'Unavailable: at least two finite, strictly increasing timestamps are required.')
    text=f"{info['hz']:.6g} Hz · Δt ≈ {info['step_s']:.6g} s"
    if info['irregular']:text+=(' · 非均匀采样（按中位间隔估算）' if zh else ' · irregular sampling (median-interval estimate)')
    if info['gaps']:text+=(' · 长间隔：' if zh else ' · long gaps: ')+str(info['gaps'])
    return text
