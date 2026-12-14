"""Signal and behaviour measurements in recording seconds."""
import uuid
import numpy as np
import pandas as pd
from scipy.signal import find_peaks, peak_widths
from .core import interpolate


def runs(t, y, mask):
    idx = np.flatnonzero(mask & np.isfinite(y))
    if not len(idx):
        return
    gap = 1.5*np.median(np.diff(t))
    yield from np.split(idx, np.flatnonzero((np.diff(idx)>1)|(np.diff(t[idx])>gap))+1)


def quality(t, signals):
    dt = np.diff(t)
    step = np.median(dt)
    for name, y in signals.items():
        if name.endswith((' | raw',' | offset')):continue
        good = np.isfinite(y)
        bad = ~good
        yield dict(channel=name, metric='Valid %', value=100*good.mean(),
                   status='Check' if bad.any() else 'OK', time_s=t[bad.argmax()] if bad.any() else None,times_s=t[bad].tolist())
        if not good.any():
            continue
        d = np.diff(y)
        valid = np.isfinite(d)&(dt<=1.5*step)
        noise = np.median(abs(d[valid]-np.median(d[valid])))*1.4826 if valid.any() else np.nan
        flat = (d==0)&valid
        plateau = np.zeros(len(t),bool)
        if len(d)>=9:
            plateau[9:] = np.convolve(flat.astype(int),np.ones(9),'valid')==9
        tests = {'Time gap':np.r_[False,dt>1.5*step],
                 'Flat ≥10 samples':plateau,
                 'Jump >8 MAD-SD':np.r_[False,valid&(abs(d)>8*noise)] if noise>0 else np.zeros(len(t),bool)}
        if name.endswith(' | fit'):
            tests={'Fit ≤0':y<=0}
            source = signals.get(name[:-6]+' | offset')
            if source is not None:
                pair = good & np.isfinite(source)
                if pair.any():
                    yield dict(channel=name,metric='Fit RMSE',value=np.mean((source[pair]-y[pair])**2)**.5,status='Info')
        for key, hit in tests.items():
            if hit.any():
                yield dict(channel=name,metric=key,value=int(hit.sum()),status='Check',time_s=t[hit.argmax()],times_s=t[hit].tolist())
        yield dict(channel=name,metric='Median Δt (s)',value=step,status='Info')
        if noise>0:
            yield dict(channel=name,metric='SD / noise estimate',value=np.std(y[good])*np.sqrt(2)/noise,status='Info')


def windows(text,t,events=()):
    if not text.strip():
        return [(t[0],t[-1])]
    out=[]
    for line in text.replace(';','\n').splitlines():
        if not line.strip():continue
        a,b,*code=line.split(',')
        a,b=float(a),float(b)
        if not np.isfinite([a,b]).all() or a>=b or len(code)>1:
            raise ValueError(line)
        for origin in ([e['time'] for e in events if str(e['code'])==code[0].strip()] if code else [0]):
            lo,hi=max(t[0],a+origin),min(t[-1],b+origin)
            if hi>lo:out.append((lo,hi))
    if not out:raise ValueError('无匹配区间 / No matching interval')
    return out


def detect(t,y,intervals,reference=None,exclude=(),direction=0,method='SD',threshold=3,
           prominence=0,distance=0,width=0,smoothing=0,prominence_mode='Absolute'):
    if prominence_mode not in ('Absolute','SD','MAD') or not np.isfinite(prominence) or prominence<0:
        raise ValueError('突出度设置无效 / Invalid prominence')
    allowed=np.ones(len(t),bool)
    for a,b in exclude:allowed &= (t<a)|(t>b)
    z=np.array(y,dtype=float,copy=True)
    if smoothing:
        n=max(1,round(smoothing/np.median(np.diff(t))))
        for ix in runs(t,y,allowed):
            z[ix]=pd.Series(y[ix]).rolling(n,center=True,min_periods=1).mean()
    peaks=[]
    summary=[]
    for i,(a,b) in enumerate(intervals,1):
        use=allowed&(t>=a)&(t<=b)
        base=np.zeros(len(t),bool)
        for lo,hi in reference or [(a,b)]:base|=(t>=lo)&(t<=hi)
        v=z[allowed&base&np.isfinite(z)]
        if method!='Absolute' and (len(v)<2 or threshold<0):
            raise ValueError('参考点不足或阈值无效 / Check reference and threshold')
        center,scale=(0,0)
        if method=='SD':center,scale=v.mean(),v.std(ddof=1)
        if method=='MAD':center,scale=np.median(v),1.4826*np.median(abs(v-np.median(v)))
        minimum=prominence
        if prominence_mode!='Absolute' and prominence:
            if len(v)<2:
                raise ValueError(f'#{i} 突出度参考点不足 / Insufficient prominence reference samples')
            spread=scale if prominence_mode==method else (
                v.std(ddof=1) if prominence_mode=='SD' else 1.4826*np.median(abs(v-np.median(v))))
            if not np.isfinite(spread) or spread<=0:
                raise ValueError(f'#{i} 参考区间 {prominence_mode} 为零或无效，请更换区间或使用 Absolute / Invalid reference spread')
            minimum=prominence*spread
        settings=dict(prominence_mode=prominence_mode,prominence_input=prominence,min_prominence=minimum,smoothing_s=smoothing)
        duration=0
        start=len(peaks)
        for ix in runs(t,z,use):
            x=t[ix]
            duration+=x[-1]-x[0]
            for sign in ((1,-1) if direction==2 else (1,) if direction==0 else (-1,)):
                cutoff=center+sign*threshold*scale if method!='Absolute' else threshold
                u=sign*z[ix]
                p,props=find_peaks(u,height=sign*cutoff,prominence=minimum)
                _,_,l,r=peak_widths(u,p)
                left,right=np.interp([l,r],np.arange(len(x)),x)
                kept=[]
                for j in np.argsort(-u[p]):
                    k=p[j]
                    if right[j]-left[j]<width or any(abs(x[k]-q)<distance for q in kept):continue
                    kept.append(x[k])
                    h=props['prominences'][j]
                    xx=np.r_[left[j],x[(x>left[j])&(x<right[j])],right[j]]
                    area=np.sum(np.diff(xx)*((np.interp(xx,x,u)[:-1]+np.interp(xx,x,u)[1:])/2-u[k]+h))
                    peaks.append(dict(interval=i,time_s=x[k],value=sign*u[k],threshold=cutoff,
                                      sign=sign,prominence=h,width_s=right[j]-left[j],
                                      rise_half_s=x[k]-left[j],fall_half_s=right[j]-x[k],auc_half=area,**settings))
        summary.append(dict(interval=i,start_s=a,end_s=b,valid_s=duration,count=len(peaks)-start,**settings))
    return sorted(peaks,key=lambda r:r['time_s']),summary


def sync(x,anchors,inverse=False):
    if not anchors:return x
    pts=np.array(anchors,float)
    if not np.isfinite(pts).all() or (np.diff(pts,axis=0)<=0).any():
        raise ValueError('同步点须递增 / Non-increasing anchors')
    a,b=pts.T
    if inverse:a,b=b,a
    if len(a)==1:return x+b[0]-a[0]
    i=np.clip(np.searchsorted(a,x)-1,0,len(a)-2)
    return b[i]+(x-a[i])*(b[i+1]-b[i])/(a[i+1]-a[i])


def read_behavior(path):
    df=pd.read_csv(path,sep=None,engine='python',encoding='utf-8-sig')
    if str(df.columns[0]).lower()=='scorer':
        df=pd.read_csv(path,header=[0,1,2])
        df.columns=['frame']+['.'.join(c[1:]) for c in df.columns[1:]]
    if str(df.columns[0]).lower()=='scorer':raise ValueError('Check DLC headers')
    if str(df.columns[0]).startswith('Unnamed:'):df.rename(columns={df.columns[0]:'frame'},inplace=True)
    return df


def behavior(df,tc,xc,yc,ec,endc,fps,offset,t,y,anchors=()):
    def num(c):return pd.to_numeric(df[c],errors='coerce').to_numpy(float)
    times=num(tc) if tc else np.arange(len(df),dtype=float)
    def convert(v):return sync(v/(fps or 1),anchors)+offset
    s=convert(times)
    if not np.isfinite(s).all() or (np.diff(s)<0).any():raise ValueError('时间列需递增 / Sort by time')
    if not len(s):raise ValueError('Empty behavior table')
    out=pd.DataFrame(dict(time_s=s,signal=interpolate(s,t,y,1.5*np.median(np.diff(t)))))
    if xc and yc:
        x,z=num(xc),num(yc)
        with np.errstate(divide='ignore',invalid='ignore'):
            speed=np.hypot(np.diff(x),np.diff(z))/np.diff(s)
        out['x'],out['y'],out['speed']=x,z,np.r_[np.nan,np.where(np.isfinite(speed),speed,np.nan)]
    events=[]
    if ec:
        labels=df[ec].fillna('').astype(str).str.strip().to_numpy()
        out['behavior']=labels
        ends=convert(num(endc)) if endc else None
        step=np.median(np.diff(t))
        for i,label in enumerate(labels):
            if label in ('','0','0.0'):continue
            j=i+1
            if ends is None:
                if i and labels[i-1]==label:continue
                while j<len(s) and labels[j]==label:j+=1
            stop=ends[i] if ends is not None else s[j] if j<len(s) else s[-1]+(np.median(np.diff(s)) if len(s)>1 else step)
            if ends is not None and np.isnan(stop):stop=s[i]+step
            if not np.isfinite(stop) or stop<s[i]:raise ValueError('Invalid offset')
            if t[0]<=s[i]<=t[-1]:
                events.append((label,float(s[i]),float(min(t[-1]+step,stop if stop>s[i] else s[i]+step))))
    return out,events


def event(label,code,a,b,t):
    return dict(label=label,code=int(code),time=float(a),end_time=float(b),duration_s=float(b-a),
                row=int(np.argmin(abs(t-a))),end_row=int(np.argmin(abs(t-b))),created=True,event_id=uuid.uuid4().hex)


def qc_snapshot(frame,config,details=None,unit=None):
    """Cache small, serializable reports with the exact data they describe."""
    processed=details is not None
    stage='processed' if processed else 'import'
    try:
        if processed:
            t=frame['Time(s)'].to_numpy(float)
            names=[c for c in frame if ' | ' in c]
        else:
            factor={'ms':.001,'s':1.,'min':60.,'h':3600.}[unit or config.unit]
            t=pd.to_numeric(frame[config.time_col],errors='coerce').to_numpy(float)*factor
            names=config.signals if unit else [c.name for c in config.channels if not c.derived_from and c.name in frame]
        if len(t)<2 or not np.isfinite(t).all() or (np.diff(t)<=0).any():
            raise ValueError('Invalid time axis / 时间轴无效')
        signals={k:pd.to_numeric(frame[k],errors='coerce').to_numpy(float) for k in names}
        rows=list(quality(t,signals))
        if processed:
            for name,info in details.get('channels',{}).items():
                for key,value in (info.get('normalization') or {}).items():
                    if key in ('f0','baseline_dff_sd'):
                        rows.append(dict(channel=name,metric=key,value=value,status='Check' if abs(value)<1e-10 else 'Info'))
            for ch in config.channels:
                ref=signals.get(ch.reference+' | bleach')
                if ref is None or not ch.reference:continue
                for suffix in (' | bleach',' | processed'):
                    key=ch.name+suffix
                    if key not in signals:continue
                    y=signals[key]
                    ok=np.isfinite(y)&np.isfinite(ref)
                    if ok.sum()>2 and np.std(y[ok]) and np.std(ref[ok]):
                        rows.append(dict(channel=key,metric='Reference r',value=np.corrcoef(y[ok],ref[ok])[0,1],status='Info'))
        rows=[dict(r,stage=stage) for r in rows]
        for row in rows:
            for k,v in row.items():
                if isinstance(v,(float,np.number)):row[k]=float(v) if np.isfinite(v) else None
    except (ValueError,KeyError,TypeError,IndexError) as exc:
        rows=[dict(stage=stage,channel='',metric=str(exc),status='Check',value=None)]
    frame.attrs['trace_quality']=rows
    return rows


def log_quality(log,path,rows,section='pretreatment'):
    if rows:
        log.add(section,'qc',dict(files=[path],parameters=dict(stage=rows[0]['stage']),
                result=dict(metrics=len(rows),warnings=sum(r['status']=='Check' for r in rows))))


def qc_tables(rows):
    """One summary per trace, one detail per exact recording time across stages."""
    summary={}
    points={}
    for row in rows:
        stage,name,metric=row['stage'],row['channel'],row['metric']
        base,_,kind=name.rpartition(' | ')
        if stage=='processed' and kind in ('fit','offset','bleach','raw'):
            if metric not in ('Fit RMSE','Fit ≤0','Reference r'):continue
            if metric=='Reference r':metric='Reference r (before)'
            name=base+' | processed'
        elif stage=='processed' and not base and metric in ('f0','baseline_dff_sd'):
            name+=' | processed'
        item=summary.setdefault((stage,name),dict(channel=name,stage=stage,status='OK'))
        item[metric]=row['value']
        if metric=='Median Δt (s)' and row['value'] and row['value']>0:
            item['Sampling (Hz)']=1./row['value']
        if row['status']=='Check':item['status']='Check'
        for stamp in row.get('times_s',()):
            point=points.setdefault(stamp,{})
            entry=point.setdefault((stage,name),[])
            reason='Missing' if metric=='Valid %' else metric
            if reason not in entry:entry.append(reason)
    details=[]
    by_trace={k:set() for k in summary}
    for stamp,items in sorted(points.items()):
        for k in items:by_trace[k].add(stamp)
        details.append(dict(number=len(details)+1,time_s=stamp,channel='; '.join(dict.fromkeys(name for stage,name in items)),
                            issues='; '.join(f"{stage} · {name}: {', '.join(reasons)}" for (stage,name),reasons in items.items())))
    frame=pd.DataFrame(summary.values())
    if not frame.empty:
        frame['Issue times']=[len(v) for v in by_trace.values()]
        priority=['channel','stage','status','Valid %','Median Δt (s)','Sampling (Hz)','Issue times']
        frame=frame[[c for c in priority if c in frame]+[c for c in frame if c not in priority]]
    return frame,pd.DataFrame(details,columns=['number','time_s','channel','issues'])

