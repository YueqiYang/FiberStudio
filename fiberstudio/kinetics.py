"""Processed-signal kinetics with explicit state levels and gap-safe crossings."""
import warnings
import numpy as np
import pandas as pd
from scipy.optimize import curve_fit, OptimizeWarning


def crossing(t,y,level,direction,after=None):
    """First directed threshold crossing, linearly interpolated; never bridge gaps."""
    dt=np.median(np.diff(t)); sign=1 if direction=='rise' else -1
    for i in range(len(t)):
        if after is not None and t[i]<after-1e-10:continue
        if not np.isfinite(y[i]):continue
        if i==0 and sign*(y[i]-level)>=0:return float(t[i])
        if i and np.isfinite(y[i-1]) and t[i]-t[i-1]<=5*dt and sign*(y[i-1]-level)<0<=sign*(y[i]-level):
            x=t[i-1]+(level-y[i-1])*(t[i]-t[i-1])/(y[i]-y[i-1])
            if after is None or x>=after-1e-10:return float(x)
    return np.nan


def state_levels(y,method='endpoints',edge_percent=1.,low=None,high=None,bins=256):
    finite=y[np.isfinite(y)]
    if len(finite)<3:raise ValueError('Too few valid samples / 有效点不足')
    if method=='manual':lo,hi=float(low),float(high)
    elif method=='endpoints':
        n=max(1,int(np.ceil(len(y)*edge_percent/100)))
        head,tail=y[:n],y[-n:]
        if not np.isfinite(head).any() or not np.isfinite(tail).any():raise ValueError('Missing endpoint samples / 端点区间缺少数据')
        lo,hi=sorted([float(np.nanmean(head)),float(np.nanmean(tail))])
    elif method=='minmax':lo,hi=float(finite.min()),float(finite.max())
    elif method=='histogram':
        counts,edges=np.histogram(finite,bins=int(bins));n=max(1,int(bins*.4));indices=[int(np.argmax(counts[:n])),int(bins)-n+int(np.argmax(counts[-n:]))]
        levels=[]
        for i in indices:
            selected=finite[(finite>=edges[i])&(finite<=edges[i+1])];levels.append(float(np.mean(selected)))
        lo,hi=levels
    else:raise ValueError('Unknown state-level method / 未知水平估计方法')
    if not np.isfinite([lo,hi]).all() or hi-lo<=max(1e-12,np.max(abs(finite))*1e-10):raise ValueError('No resolvable step height / 无可分辨阶跃幅度')
    return lo,hi


def exponential_fit(t,y,direction='rise',model='saturating',fixed_parameters=None):
    valid=np.isfinite(y);x=t[valid]-t[0];v=y[valid];duration=t[-1]-t[0]
    if len(v)<5 or duration<=0:raise ValueError('Exponential fit needs at least five valid points / 指数拟合至少需要5个有效点')
    if np.ptp(v)<=max(1e-12,np.max(abs(v))*1e-10):raise ValueError('Flat signal / 信号无变化')
    sign=1 if direction=='rise' else -1
    if model=='saturating':
        def fun(x,c,a,tau):return c+sign*a*(-np.expm1(-x/tau))
        initial=[v[0],np.ptp(v),duration/3]
    elif model=='growth':
        def fun(x,c,a,tau):return c+sign*a*np.exp(np.minimum(x/tau,500))
        initial=[v[0]-sign*np.ptp(v)*.1,np.ptp(v)*.1,duration]
    else:raise ValueError('Unknown exponential model')
    minimum=max(float(np.min(np.diff(t)))*.05,1e-9);maximum=duration*1000
    fixed=dict(fixed_parameters or {})
    if set(fixed)-{'c','a','tau'} or any(not np.isfinite(value) for value in fixed.values()):raise ValueError('Invalid fixed parameters / 固定参数无效')
    if fixed.get('a',0)<0 or fixed.get('tau',1)<=0:raise ValueError('A must be nonnegative and tau positive / A须非负，τ须为正')
    names=['c','a','tau'];free=[i for i,name in enumerate(names) if name not in fixed]
    parameters=np.array([fixed.get(name,initial[i]) for i,name in enumerate(names)],float)
    def expand(values):
        result=parameters.copy();result[free]=values;return result
    if free:
        def reduced(x,*values):return fun(x,*expand(values))
        lower=np.array([-np.inf,0,minimum]);upper=np.array([np.inf,np.inf,maximum])
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',OptimizeWarning)
            fitted,cov=curve_fit(reduced,x,v,p0=parameters[free],bounds=(lower[free],upper[free]),maxfev=20000)
        parameters=expand(fitted)
    else:cov=np.empty((0,0))
    c,a,tau=map(float,parameters);prediction=fun(x,*parameters);residual=v-prediction;ss=float(np.sum((v-v.mean())**2))
    r2=1-float(np.sum(residual**2))/ss if ss>0 else np.nan
    error=np.nan
    if 'tau' not in fixed:
        variance=cov[free.index(2),free.index(2)];error=float(np.sqrt(max(0,variance))) if np.isfinite(variance) else np.nan
    reliable=r2>.5 and ('tau' in fixed or (np.isfinite(cov).all() and np.isfinite(error) and error<tau*.5 and minimum*1.01<tau<maximum*.99))
    note='' if reliable else 'Poorly constrained fit / 拟合约束不足'
    if 'tau' in fixed:note+=('; ' if note else '')+'Tau fixed; SE not estimated / τ已固定，未估计标准误'
    fit=np.full(len(t),np.nan);fit[valid]=prediction
    return dict(fit_fixed_parameters=','.join(f'{name}={value:g}' for name,value in fixed.items()),fit_free_parameters=len(free),fit_reliable=bool(reliable),fit_origin_s=float(t[0]),tau_s=tau,tau_se_s=error,model_half_time_s=tau*np.log(2) if model=='saturating' else np.nan,fit_offset=c,fit_amplitude=sign*a,fit_r2=1-float(np.sum(residual**2))/ss if ss>0 else np.nan,fit_rmse=float(np.sqrt(np.mean(residual**2))),fit_note=note),fit


def kinetics_separate(table,columns,analysis_windows,cancelled=None,**options):
    """Independent windows per analysis; combine metrics only for identical windows."""
    rows=[];fits=[]
    enabled={'latency':options.get('latency',True),'levels':options.get('measure_transition',True),'exponential':options.get('fit_tau',True)}
    for column in columns:
        for kind in ('latency','levels','exponential'):
            if not enabled[kind]:continue
            settings=dict(options);settings.update(windows=analysis_windows[column][kind],latency=kind=='latency',measure_transition=kind=='levels',fit_tau=kind=='exponential')
            settings.pop('channel_windows',None)
            summary,curve=kinetics(table,[column],cancelled=cancelled,**settings);summary['analysis']=kind;summary[kind+'_note']=summary['note'];rows.append(summary)
            if len(curve):fits.append(curve)
    if not rows:raise ValueError('Select at least one kinetic analysis / 请至少勾选一项动力学分析')
    table_result=pd.concat(rows,ignore_index=True)
    keys=['signal','window','start_s','end_s','direction']
    groups=table_result.groupby(keys,sort=False,dropna=False)
    combined=groups.first().reset_index()
    combined['analysis']=groups['analysis'].agg(lambda items:';'.join(dict.fromkeys(items))).to_numpy()
    combined['note']=groups['note'].agg(lambda items:'; '.join(dict.fromkeys(str(v) for v in items if str(v).strip('; ')))).to_numpy()
    return combined,pd.concat(fits,ignore_index=True) if fits else pd.DataFrame(columns=['signal','window','time_s','observed','fitted'])


def kinetics(table,columns,windows,direction='rise',level_method='endpoints',edge_percent=1.,low=None,high=None,from_percent=10.,to_percent=90.,bins=256,latency=True,z_threshold=2.,fit_tau=True,model='saturating',cancelled=None,measure_transition=True,channel_windows=None,fixed_parameters=None,threshold=None,endpoint_level=None,latency_baseline=None):
    threshold=z_threshold if threshold is None else threshold
    t=table['Time(s)'].to_numpy(float)
    if len(t)<2 or not np.isfinite(t).all() or np.any(np.diff(t)<=0):raise ValueError('Increasing finite time required / 时间须有效且递增')
    if direction not in ('rise','fall') or not (0<=from_percent<=100 and 0<=to_percent<=100 and from_percent!=to_percent) or not 0<edge_percent<=50 or not np.isfinite(threshold) or not 2<=bins<=4096:raise ValueError('Invalid kinetic settings / 动力学参数无效')
    from_percent,to_percent=sorted((from_percent,to_percent))
    rows=[];fits=[];default_direction=direction
    schedule=[(window,[column]) for column in columns for window in channel_windows.get(column,windows)] if channel_windows is not None else [(window,columns) for window in windows]
    for window,window_columns in schedule:
        direction=window.get('direction',default_direction)
        if direction not in ('rise','fall'):raise ValueError('Invalid window direction / 区间方向无效')
        a,b=float(window['start']),float(window['end'])
        if not np.isfinite([a,b]).all() or b<=a:raise ValueError('Window end must exceed start / 区间结束须大于开始')
        mask=(t>=a)&(t<=b);time=t[mask]
        for column in window_columns:
            if cancelled and cancelled():raise InterruptedError("Cancelled / 已取消")
            row=dict(signal=column,window=window['label'],start_s=a,end_s=b,direction=direction,n=int(np.isfinite(table.loc[mask,column]).sum()),latency_s=np.nan,latency_time_s=np.nan,t50_s=np.nan,t50_time_s=np.nan,rise_time_s=np.nan,fall_time_s=np.nan,tau_s=np.nan,note='')
            if len(time)<3:
                row['note']='Too few observed points / 实测点不足';rows.append(row);continue
            y=table.loc[mask,column].to_numpy(float)
            if measure_transition:
                try:
                    lo,hi=state_levels(y,level_method,edge_percent,low,high,bins)
                    if endpoint_level is not None:
                        if not np.isfinite(endpoint_level):raise ValueError('Endpoint reference must be finite / 终点参考水平须为有限数值')
                        if direction=='fall':lo=float(endpoint_level)
                        else:hi=float(endpoint_level)
                    if hi<=lo:raise ValueError('High level must exceed low level / 高水平须大于低水平')
                    height=hi-lo
                    first=lo+height*(from_percent if direction=='rise' else to_percent)/100
                    last=lo+height*(to_percent if direction=='rise' else from_percent)/100
                    peak_index=int(np.nanargmax(y))
                    origin=float(time[peak_index]) if direction=='fall' else a
                    after=origin if direction=='fall' else None
                    t1=crossing(time,y,first,direction,after=after)
                    if direction=='fall' and to_percent==100 and np.isclose(y[peak_index],first,rtol=1e-12,atol=1e-14):t1=origin
                    t2=crossing(time,y,last,direction,after=t1) if np.isfinite(t1) else np.nan
                    t50=crossing(time,y,lo+height*.5,direction,after=after)
                    duration=t2-t1 if np.isfinite([t1,t2]).all() and t2>t1 else np.nan
                    row.update(t50_left_censored=bool(np.isfinite(t50) and t50==origin),t50_origin_s=origin,peak_time_s=float(time[peak_index]),endpoint_level=endpoint_level,low_level=lo,high_level=hi,step_height=height,first_reference=first,last_reference=last,first_crossing_s=t1,last_crossing_s=t2,t50_time_s=t50,t50_s=t50-origin,from_percent=from_percent,to_percent=to_percent,velocity=(last-first)/duration if duration>0 else np.nan)
                    row['rise_time_s' if direction=='rise' else 'fall_time_s']=duration
                    good=np.isfinite(y[:-1])&np.isfinite(y[1:])&(np.diff(time)<=5*np.median(np.diff(time)))&(time[:-1]>=t1)&(time[1:]<=t2)
                    slopes=np.diff(y)[good]/np.diff(time)[good]
                    row['maximum_velocity']=float(np.max(slopes) if direction=='rise' else np.min(slopes)) if len(slopes) else np.nan
                    if not np.isfinite(duration):row['note']='Reference levels not crossed / 未完整跨越参考水平'
                except ValueError as e:row['note']=str(e)
            if latency:
                target=threshold
                if latency_baseline is not None:
                    start,end,lower,upper=latency_baseline
                    if not np.isfinite(latency_baseline).all() or start>=end or min(lower,upper)<0:
                        raise ValueError('Invalid latency baseline / Latency基线设置无效')
                    values=table.loc[(t>=start)&(t<=end),column].to_numpy(float)
                    values=values[np.isfinite(values)]
                    row.update(baseline_start_s=start,baseline_end_s=end,baseline_n=len(values),sd_lower=lower,sd_upper=upper)
                    if len(values)<2 or values.std(ddof=1)==0:
                        target=np.nan
                        row['note']+='; Invalid baseline SD / 基线点不足或SD为零'
                    else:
                        mean,sd=values.mean(),values.std(ddof=1)
                        row.update(baseline_mean=mean,baseline_sd=sd,threshold_low=mean-lower*sd,threshold_high=mean+upper*sd)
                        target=row['threshold_high' if direction=='rise' else 'threshold_low']
                hit=crossing(time,y,target,direction) if np.isfinite(target) else np.nan
                row.update(latency_time_s=hit,latency_s=hit-a,threshold=target,threshold_signal=column,latency_left_censored=bool(np.isfinite(hit) and hit==time[0]))
                if not np.isfinite(hit):row['note']+='; Threshold not crossed / 未达到阈值'
            if fit_tau:
                try:
                    info,fitted=exponential_fit(time,y,direction,model,fixed_parameters);row.update(info)
                    for ti,yi,fi in zip(time,y,fitted):fits.append(dict(signal=column,window=window['label'],time_s=ti,observed=yi,fitted=fi))
                except (ValueError,RuntimeError,FloatingPointError) as e:row['note']+='; Fit failed: '+str(e)
            rows.append(row)
    return pd.DataFrame(rows),pd.DataFrame(fits,columns=['signal','window','time_s','observed','fitted'])
