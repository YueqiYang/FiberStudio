"""Animal-level inference, transient detection and within-recording region relationships."""
import numpy as np
import pandas as pd
from scipy import stats
from scipy.signal import find_peaks, peak_widths
from .curves import segments


def adjust_p(values):
    p=np.asarray(values,float); out=np.full(len(p),np.nan); valid=np.flatnonzero(np.isfinite(p))
    order=valid[np.argsort(p[valid])]; n=len(order)
    if n:out[order]=np.minimum(1,np.minimum.accumulate((p[order]*n/np.arange(1,n+1))[::-1])[::-1])
    return out


def animal_summary(frame, metadata, measure):
    """Equal session weights within animal/condition; trials averaged within session."""
    if measure not in frame:raise ValueError('Missing statistic / 缺少统计指标')
    meta=pd.DataFrame(metadata)
    if meta.empty:raise ValueError('Enter animal metadata / 请填写动物信息')
    if meta.file.duplicated().any():raise ValueError('File labels must be unique / 文件标签须唯一')
    data=frame.merge(meta,on='file',how='left',validate='many_to_one')
    if data[['animal','condition','session']].isna().any().any() or (data[['animal','condition','session']]=='').any().any():raise ValueError('Every file needs animal, session and condition / 每个文件须填写动物、实验及条件')
    data[measure]=pd.to_numeric(data[measure],errors='coerce')
    event_keys=['event_label'] if 'event_label' in data and data.event_label.fillna('').ne('').any() else (['event_code'] if 'event_code' in data else [])
    keys=['animal','condition','signal','metric','window']+event_keys
    sessions=data.groupby(keys+['session'],dropna=False)[measure].mean().reset_index()
    return sessions.groupby(keys,dropna=False)[measure].mean().reset_index()


def compare_conditions(summary,measure,a,b,paired=True):
    rows=[]
    group_keys=['signal','metric','window']+[k for k in ('event_label','event_code') if k in summary]
    for keys,part in summary.groupby(group_keys,dropna=False):
        x=part[part.condition==a].set_index('animal')[measure].dropna(); y=part[part.condition==b].set_index('animal')[measure].dropna()
        if a==b:raise ValueError('Choose different conditions / 请选择不同条件')
        if not paired and set(x.index)&set(y.index):raise ValueError('Shared animals require paired analysis / 相同动物请用配对分析')
        if paired:
            common=x.index.intersection(y.index); xx=x.loc[common].to_numpy(); yy=y.loc[common].to_numpy(); d=yy-xx; n=len(d)
            diff=float(np.mean(d)) if n else np.nan; se=stats.sem(d) if n>1 else np.nan; df=n-1
            p=float(stats.ttest_rel(yy,xx).pvalue) if n>1 and np.std(d)>0 else np.nan
            effect=diff/np.std(d,ddof=1) if n>1 and np.std(d)>0 else np.nan; na=nb=n
        else:
            xx=x.to_numpy(); yy=y.to_numpy(); na,nb=len(xx),len(yy); diff=float(np.mean(yy)-np.mean(xx)) if na and nb else np.nan
            va=np.var(xx,ddof=1)/na if na>1 else np.nan; vb=np.var(yy,ddof=1)/nb if nb>1 else np.nan; se=np.sqrt(va+vb)
            df=(va+vb)**2/(va**2/(na-1)+vb**2/(nb-1)) if na>1 and nb>1 and va+vb>0 else np.nan
            p=float(stats.ttest_ind(yy,xx,equal_var=False).pvalue) if na>1 and nb>1 and se>0 else np.nan
            pooled=np.sqrt(((na-1)*np.var(xx,ddof=1)+(nb-1)*np.var(yy,ddof=1))/(na+nb-2)) if na>1 and nb>1 else np.nan
            effect=diff/pooled*(1-3/(4*(na+nb)-9)) if pooled>0 else np.nan
        margin=stats.t.ppf(.975,df)*se if df>0 else np.nan
        rows.append(dict(zip(group_keys,keys),condition_A=a,condition_B=b,N_A=na,N_B=nb,difference_B_minus_A=diff,CI95_low=diff-margin,CI95_high=diff+margin,effect=effect,effect_type='Cohen dz' if paired else 'Hedges g',p=p))
    result=pd.DataFrame(rows)
    if len(result):result['q_BH']=adjust_p(result.p)
    return result


def relationships(table,columns,start,end,max_lag=5.,step=None,method='pearson'):
    """Positive lag: B occurs later than A. Never interpolate across missing runs."""
    if not np.isfinite([start,end,max_lag]).all() or end<=start or max_lag<0:raise ValueError('Invalid interval / 区间无效')
    if method not in ('pearson','spearman'):raise ValueError('Unknown correlation method / 未知相关方法')
    columns=list(dict.fromkeys(columns))
    if len(columns)<2:raise ValueError('Select at least two distinct channels / 至少选择两个不同通道')
    time=table['Time(s)'].to_numpy(float); dt=float(np.median(np.diff(time))) if step is None else float(step)
    if dt<=0:raise ValueError('Invalid lag step')
    if len(time)<3 or not np.isfinite(time).all() or np.any(np.diff(time)<=0):raise ValueError('Increasing finite time required / 时间须递增')
    a,b=max(start,time[0]),min(end,time[-1])
    kmax=min(int(np.floor(max_lag/dt+1e-8)),int((b-a)/dt)-2)
    if kmax<0:raise ValueError('Interval too short / 区间过短')
    grid=np.arange(max(start,time[0]),min(end,time[-1])+dt*.01,dt)
    if len(grid)>2000000 or kmax>5000:raise ValueError('Reduce interval or lag range / 请缩短区间或滞后范围')
    values={}
    for c in columns:
        out=np.full(len(grid),np.nan); y=table[c].to_numpy(float)
        for lo,hi in segments(time,y):
            if hi-lo<2:continue
            keep=(grid>=time[lo])&(grid<=time[hi-1]);out[keep]=np.interp(grid[keep],time[lo:hi],y[lo:hi])
        values[c]=out
    rows=[]
    for i,a in enumerate(columns):
        for b in columns[i+1:]:
            if method=='pearson' and len(grid)*max(1,kmax)>200000:
                from .fast_correlation import pearson_lags
                correlations,counts=pearson_lags(values[a],values[b],kmax)
                rows.extend(dict(channel_A=a,channel_B=b,lag_s=k*dt,r=float(r),valid_pairs=int(n)) for k,r,n in zip(range(-kmax,kmax+1),correlations,counts))
                continue
            for k in range(-kmax,kmax+1):
                x,y=values[a],values[b]
                if k>0:x,y=x[:-k],y[k:]
                elif k<0:x,y=x[-k:],y[:k]
                good=np.isfinite(x)&np.isfinite(y); n=int(good.sum());r=np.nan
                if n>=max(3,int(np.ceil(len(grid)*.5))) and np.ptp(x[good])>1e-12 and np.ptp(y[good])>1e-12:
                    r=float(stats.spearmanr(x[good],y[good]).statistic if method=='spearman' else np.corrcoef(x[good],y[good])[0,1])
                rows.append(dict(channel_A=a,channel_B=b,lag_s=k*dt,r=r,valid_pairs=n))
    return pd.DataFrame(rows)


def transients(table,columns,start,end,mad_threshold=3.,distance_s=1.,prominence=0.):
    time=table['Time(s)'].to_numpy(float);dt=float(np.median(np.diff(time)));rows=[];summaries=[]
    if end<=start or mad_threshold<=0 or distance_s<0 or prominence<0:raise ValueError('Invalid detection settings / 检测参数无效')
    for column in columns:
        values=table[column].to_numpy(float).copy();values[(time<start)|(time>end)]=np.nan
        valid=values[np.isfinite(values)]; median=float(np.median(valid)) if len(valid) else np.nan;mad=float(np.median(np.abs(valid-median))) if len(valid) else np.nan
        threshold=median+mad_threshold*mad;count=0;duration=0.
        for a,b in segments(time,values):
            t,y=time[a:b],values[a:b]
            if len(t)<3:continue
            if not np.allclose(np.diff(t),dt,rtol=.05,atol=1e-7):raise ValueError('Transient widths require uniform sampling / 峰宽检测需要规则采样')
            duration+=t[-1]-t[0]
            if not mad>0:continue
            peaks,props=find_peaks(y,height=threshold,distance=max(1,int(np.ceil(distance_s/dt))),prominence=prominence)
            widths,_,left,right=peak_widths(y,peaks,rel_height=.5)
            for j,p in enumerate(peaks):
                rows.append(dict(signal=column,time_s=float(t[p]),amplitude=float(y[p]),above_median=float(y[p]-median),prominence=float(props['prominences'][j]),half_prominence_width_s=float(widths[j]*dt)))
            count+=len(peaks)
        summaries.append(dict(signal=column,count=count,valid_duration_s=duration,rate_per_min=count*60/duration if duration>0 else np.nan,threshold=threshold,MAD=mad,note='Zero MAD: detection undefined' if not mad>0 else ''))
    return pd.DataFrame(rows),pd.DataFrame(summaries)

def average_lag_curves(frame):
    """Equal recording weights on a common lag grid, without bridging missing r."""
    curves=[c.sort_values('lag_s') for _,c in frame.groupby('file')]
    if not curves:return np.array([]),np.array([]),np.array([]),np.array([])
    spacings=[np.median(np.diff(c.lag_s)) for c in curves if len(c)>1]
    if not spacings:grid=np.array([0.])
    else:
        step=max(spacings);low=max(c.lag_s.min() for c in curves);high=min(c.lag_s.max() for c in curves)
        grid=np.arange(int(np.ceil(low/step-1e-8)),int(np.floor(high/step+1e-8))+1)*step
    stack=[]
    for curve in curves:
        x=curve.lag_s.to_numpy(float);y=curve.r.to_numpy(float);mapped=np.full(len(grid),np.nan);finite=np.isfinite(y)
        starts=np.flatnonzero(finite&np.r_[True,~finite[:-1]]);ends=np.flatnonzero(finite&np.r_[~finite[1:],True])+1
        for a,b in zip(starts,ends):
            if b-a==1:mapped[np.isclose(grid,x[a],atol=1e-9,rtol=1e-9)]=y[a];continue
            keep=(grid>=x[a]-1e-9)&(grid<=x[b-1]+1e-9);mapped[keep]=np.interp(np.clip(grid[keep],x[a],x[b-1]),x[a:b],y[a:b])
        stack.append(mapped)
    stack=np.asarray(stack);valid=np.isfinite(stack);n=valid.sum(axis=0)
    mean=np.divide(np.where(valid,stack,0).sum(axis=0),n,out=np.full(len(grid),np.nan),where=n>0)
    variance=np.divide(np.where(valid,(stack-mean)**2,0).sum(axis=0),n-1,out=np.full(len(grid),np.nan),where=n>1)
    return grid,mean,np.sqrt(variance/np.maximum(n,1)),n

def summarize_conditions(frame,metadata,measure,condition_source='metadata',stratify_events=True):
    """Convert windows or event types to a condition without treating trials as animals."""
    data=frame.copy();meta=pd.DataFrame(metadata)
    if measure not in data:raise ValueError('Statistic not calculated / 所选指标尚未计算')
    if meta.empty or meta.file.duplicated().any():raise ValueError('Unique file identifiers are required / 文件标识须唯一')
    data=data.merge(meta,on='file',how='left',validate='many_to_one')
    if data[['animal','session','condition']].isna().any().any():raise ValueError('Missing animal metadata / 缺少动物信息')
    if condition_source=='windows':data['condition']=data['window'].astype(str);data['window']='Across windows'
    elif condition_source=='events':
        if 'event_code' not in data:raise ValueError('This table has no event identities / 此表没有事件信息')
        labels=data.get('event_label',pd.Series('',index=data.index)).fillna('').astype(str);data['condition']=labels.where(labels.ne(''),data.event_code.astype(str));stratify_events=False
    elif condition_source!='metadata':raise ValueError('Unknown condition source')
    if not stratify_events:data=data.drop(columns=['event_label','event_code'],errors='ignore')
    if (data[['animal','session','condition']].astype(str).apply(lambda c:c.str.strip().eq(''))).any().any():raise ValueError('Animal, session and condition cannot be blank / 动物、实验与条件不能为空')
    data[measure]=pd.to_numeric(data[measure],errors='coerce');keys=['animal','condition','signal','metric','window']+[c for c in ('event_label','event_code') if c in data]
    sessions=data.groupby(keys+['session'],dropna=False)[measure].mean().reset_index()
    return sessions.groupby(keys,dropna=False)[measure].mean().reset_index()
