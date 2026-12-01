"""Post-normalization smoothing and point decimation with event/gap preservation."""
import numpy as np
from scipy.signal import savgol_filter, butter, sosfiltfilt


DEFAULTS=dict(smooth=False,method="mean",window_s=1.,polynomial=2,cutoff_hz=2.,
              downsample=False,stride=2,preserve_events=True,bad_intervals=[],antialias=False,trim=False,trim_start_s=0.,trim_end_s=86400.)


def settings(values):
    out={**DEFAULTS,**(values or {})}
    if out["method"] not in ("mean","savgol","butterworth"):
        raise ValueError("Unknown smoothing method / 未知平滑方法")
    if not np.isfinite(out["window_s"]) or out["window_s"]<=0:
        raise ValueError("Smoothing window must be positive / 平滑时间窗须为正")
    if not np.isfinite(out["cutoff_hz"]) or out["cutoff_hz"]<=0:
        raise ValueError("Cutoff must be positive / 截止频率须为正")
    if int(out["stride"])!=out["stride"] or out["stride"]<1:
        raise ValueError("Decimation stride must be a positive integer / 抽点步长须为正整数")
    if out['trim'] and (not np.isfinite([out['trim_start_s'],out['trim_end_s']]).all() or out['trim_end_s']<=out['trim_start_s']):raise ValueError('Output range end must exceed start / 输出时间范围结束须大于开始')
    out["stride"]=int(out["stride"])
    for a,b,*reason in out["bad_intervals"]:
        if not np.isfinite([a,b]).all() or b<=a:raise ValueError("Invalid bad interval / 无效剔除区间")
    if int(out["polynomial"])!=out["polynomial"] or not 1<=out["polynomial"]<=5:
        raise ValueError("Savitzky-Golay order must be 1–5 / SG多项式阶数须为1–5")
    return out


def segments(time,values):
    good=np.isfinite(values)
    dt=float(np.median(np.diff(time)))
    starts=np.flatnonzero(good & np.r_[True,(~good[:-1])|(np.diff(time)>5*dt)])
    ends=np.flatnonzero(good & np.r_[(~good[1:])|(np.diff(time)>5*dt),True])+1
    return list(zip(starts,ends))


def smooth(time,values,options):
    out=np.array(values,float,copy=True)
    notes=[]
    dt=float(np.median(np.diff(time)))
    sos=None
    if options["method"]=="butterworth":
        fs=1/dt
        if options["cutoff_hz"]>=fs/2:
            raise ValueError("Low-pass cutoff must be below Nyquist / 低通截止频率须小于采样率一半")
        sos=butter(2,options["cutoff_hz"],fs=fs,output="sos")
    for a,b in segments(time,values):
        t,y=time[a:b],values[a:b]
        if options["method"]=="mean":
            half=options["window_s"]/2
            left=np.searchsorted(t,t-half,side="left")
            right=np.searchsorted(t,t+half,side="right")
            cumulative=np.r_[0.,np.cumsum(y)]
            out[a:b]=(cumulative[right]-cumulative[left])/(right-left)
        else:
            if len(t)>2 and not np.allclose(np.diff(t),dt,rtol=.05,atol=1e-8):
                raise ValueError("SG/Butterworth require regular sampling; use time-window mean for irregular samples / SG和低通需要规则采样，不规则采样请用时间窗均值")
            if options["method"]=="savgol":
                width=max(1,int(round(options["window_s"]/dt)))
                if width%2==0:width+=1
                if width<=options["polynomial"]:
                    raise ValueError("SG window needs more samples than polynomial order / SG窗口点数须大于多项式阶数")
                if len(y)<width:
                    notes.append("Short segment left unsmoothed / 短片段未平滑");continue
                out[a:b]=savgol_filter(y,width,options["polynomial"],mode="interp")
            else:
                if len(y)<=9:
                    notes.append("Short segment left unfiltered / 短片段未低通滤波");continue
                out[a:b]=sosfiltfilt(sos,y)
    return out,list(dict.fromkeys(notes))


def process_curves(table,values=None):
    options=settings(values)
    time=table["Time(s)"].to_numpy(float)
    if len(time)<2 or not np.isfinite(time).all() or np.any(np.diff(time)<=0):
        raise ValueError("Curve processing requires strictly increasing time / 曲线加工要求时间严格递增")
    columns=[c for c in table if c.endswith((" | processed"," | dF_F0"," | dR_R0"," | zscore"))]
    stride=options["stride"] if options["downsample"] else 1
    info=dict(settings=options,order="after ΔF/F0, ΔR/R0 and Z-score normalization",
              input_rows=len(table),output_rows=len(table),warnings=[],
              source_time_gaps=[[float(time[i]),float(time[i+1])] for i in np.flatnonzero(np.diff(time)>5*np.median(np.diff(time)))],
              statistics_max_gap_s=float(np.median(np.diff(time)))*stride*5)
    if not options["smooth"] and stride==1 and not options['trim'] and not options["bad_intervals"]:
        return table,info
    out=table.copy()
    for a,b,*reason in options["bad_intervals"]:
        out.loc[(time>=a)&(time<=b),columns]=np.nan
    info["source_time_gaps"].extend([list(v[:2]) for v in options["bad_intervals"]])
    if options["antialias"] and stride>1:
        for column in columns:
            out[column],notes=smooth(time,out[column].to_numpy(float),dict(method="butterworth",cutoff_hz=.4/(float(np.median(np.diff(time)))*stride)))
            info["warnings"].extend(notes)
    if options["smooth"]:
        for column in columns:
            out[column],notes=smooth(time,out[column].to_numpy(float),options)
            info["warnings"].extend(f"{column}: {note}" for note in notes)
    if stride>1:
        indices=set(range(0,len(table),stride))
        if options["preserve_events"]:
            events=table["Events"].to_numpy(int)
            indices.update(table.attrs.get("rwd_onset_rows",[]))
            if "Events_RWD" in table:
                marked=~table["Events_RWD"].fillna("").astype(str).str.strip().isin(("","0","0.0"))
                indices.update(np.flatnonzero(marked).tolist())
            indices.update(np.flatnonzero(np.r_[events[0]!=0,events[1:]!=events[:-1]]).tolist())
        # Keep the edges of every missing run so decimation cannot hide a dropout.
        for column in columns:
            missing=~np.isfinite(out[column].to_numpy(float))
            changes=np.flatnonzero(np.r_[missing[0],missing[1:]!=missing[:-1]])
            for i in changes:
                indices.add(int(i))
                if i>0:indices.add(int(i-1))
        out=out.iloc[sorted(indices)].reset_index(drop=True)
        info["output_rows"]=len(out)
        info["extra_boundary_rows"]=len(out)-len(range(0,len(table),stride))
    if options['trim']:
        out=out.loc[(out['Time(s)']>=options['trim_start_s']) & (out['Time(s)']<=options['trim_end_s'])].reset_index(drop=True)
        if len(out)<2:raise ValueError('Output range needs at least two samples / 输出范围至少需要两个采样点')
        info['output_range_s']=[options['trim_start_s'],options['trim_end_s']];info['output_rows']=len(out)
    return out,info
