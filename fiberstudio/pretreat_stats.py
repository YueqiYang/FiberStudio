"""Window statistics on normalized pretreatment results, kept separate from exports."""
import numpy as np
import pandas as pd
from .core import detect_events


COLUMNS = ["file","signal","metric","window","start_s","end_s","duration_s","mean","auc","sd","maximum","minimum",
           "maximum_time_s","minimum_time_s","positive_auc","negative_auc","median","sem","peak_to_peak","n",
           "event_number","event_code","event_label","event_time_s","integrated_duration_s","coverage","time_weighted_mean","note"]


def integrate_window(time, values, start, end, max_gap=None, forbidden=()):
    """Piecewise linear integral, clipped to boundaries, without crossing invalid samples/gaps."""
    if len(time)<2:return np.nan,np.nan,np.nan,0.
    dt=np.diff(time)
    typical=float(np.median(dt))
    keep=(np.isfinite(values[:-1]) & np.isfinite(values[1:]) & (dt<=(5*typical if max_gap is None else max_gap))
          & (time[:-1]<end) & (time[1:]>start))
    for a,b in forbidden:
        keep &= ~((time[:-1]<b)&(time[1:]>a))
    if not keep.any():
        return np.nan,np.nan,np.nan,0.
    t0,t1=time[:-1][keep],time[1:][keep]
    y0,y1=values[:-1][keep],values[1:][keep]
    left,right=np.maximum(t0,start),np.minimum(t1,end)
    yl=y0+(y1-y0)*(left-t0)/(t1-t0)
    yr=y0+(y1-y0)*(right-t0)/(t1-t0)
    width=right-left
    signed=(yl+yr)*.5*width
    positive=np.zeros(len(width))
    above=(yl>=0)&(yr>=0)
    positive[above]=signed[above]
    crossing=(yl*yr<0)
    height=np.maximum(yl[crossing],yr[crossing])
    positive[crossing]=.5*width[crossing]*height**2/(np.abs(yl[crossing])+np.abs(yr[crossing]))
    return float(signed.sum()),float(positive.sum()),float((signed-positive).sum()),float(width.sum())


def window_statistics(time, values, start, end, origin=0., max_gap=None, forbidden=()):
    if not np.isfinite([start,end]).all() or end<=start:
        raise ValueError("Statistics window end must exceed start / 统计区间结束须大于开始")
    mask=(time>=start)&(time<=end)&np.isfinite(values)
    y=values[mask];x=time[mask]
    n=len(y)
    out={name:np.nan for name in ("mean","median","sd","sem","minimum","minimum_time_s","maximum","maximum_time_s","peak_to_peak")}
    out["n"]=n
    if n:
        imin,imax=int(np.argmin(y)),int(np.argmax(y))
        out.update(mean=float(np.mean(y)),median=float(np.median(y)),minimum=float(y[imin]),
                   maximum=float(y[imax]),minimum_time_s=float(x[imin]-origin),
                   maximum_time_s=float(x[imax]-origin),peak_to_peak=float(y[imax]-y[imin]))
    if n>1:
        out["sd"]=float(np.std(y,ddof=1));out["sem"]=out["sd"]/np.sqrt(n)
    auc,positive,negative,duration=integrate_window(time,values,start,end,max_gap,forbidden)
    out.update(auc=auc,positive_auc=positive,negative_auc=negative,integrated_duration_s=duration,
               coverage=min(1.,duration/(end-start)))
    notes=[]
    if n==0:notes.append("No observed valid samples / 无有效采样点")
    elif n==1:notes.append("SD/SEM undefined for one sample / 单采样点SD和SEM无定义")
    if out["coverage"]<1-1e-8:notes.append("Partial coverage or gaps; AUC excludes gaps / 区间不完整或有缺口，AUC不跨缺口")
    out["time_weighted_mean"]=auc/duration if duration>0 else np.nan
    out["note"]="; ".join(notes)
    return out


def calculate_statistics(table, windows, time_mode="event", codes=None, metrics=("dff",),
                         channels=None, file_label="", event_number=None, events_override=None,
                         max_gap=None, forbidden=(), cancelled=None, alignment="onset", min_duration=0., max_duration=None, reject_overlap=False):
    time=table["Time(s)"].to_numpy(float)
    if len(time)<1 or not np.isfinite(time).all() or np.any(np.diff(time)<=0):
        raise ValueError("Statistics require increasing finite time / 统计需要有效且递增的时间")
    for window in windows:
        a,b=float(window["start"]),float(window["end"])
        if not np.isfinite([a,b]).all() or b<=a:
            raise ValueError("Invalid statistics interval / 统计区间无效")
    if time_mode=="event":
        events=[e for e in (detect_events(time,table["Events"].to_numpy(int)) if events_override is None else events_override)
                if (codes is None or e["code"] in codes) and (event_number is None or e["index"]+1==event_number)]
    elif time_mode=="absolute":
        events=[dict(index=None,code=None,time=0.)]
    else:
        raise ValueError("Unknown time mode / 未知时间模式")
    suffixes={"dF_F0":"dff","dR_R0":"dff","zscore":"z"}
    if table.attrs.get("spectral_power"):suffixes["processed"]="dff"
    signals=[]
    for column in table:
        suffix=column.rsplit(" | ",1)[-1]
        if suffix not in suffixes or suffixes[suffix] not in metrics:continue
        base=column.rsplit(" | ",1)[0]
        if channels is not None and not any(base==name or base.startswith(name+" | ") or base.startswith(name+" / ") for name in channels):continue
        signals.append((column,base,suffix))
    rows=[]
    for column,base,metric in signals:
        values=table[column].to_numpy(float)
        for event in events:
            if cancelled and cancelled():raise InterruptedError("Statistics cancelled / 已取消统计")
            duration=event.get("duration_s")
            if time_mode=="event" and ((duration is not None and (duration<min_duration or (max_duration is not None and duration>max_duration))) or (duration is None and min_duration>0)):continue
            if alignment=="offset" and time_mode=="event" and event.get("end_time") is None:continue
            origin=float(event["end_time"] if alignment=="offset" and time_mode=="event" else event["time"])
            for window in windows:
                start,end=float(window["start"]),float(window["end"])
                if reject_overlap and time_mode=="event" and any(other["index"]!=event["index"] and start+origin<=other["time"]<=end+origin for other in (events_override or events)):continue
                row=dict(file=file_label,signal=base,metric=metric,window=window["label"],
                         event_number=None if event["index"] is None else event["index"]+1,
                         event_code=event["code"],event_label=event.get("label",""),event_time_s=origin if time_mode=="event" else None,
                         start_s=start,end_s=end,duration_s=end-start)
                row.update(window_statistics(time,values,start+origin,end+origin,origin,max_gap,forbidden))
                rows.append(row)
    return pd.DataFrame(rows,columns=COLUMNS)
