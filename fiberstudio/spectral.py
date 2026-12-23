"""One-sided spectra on contiguous observations, in seconds and Hz."""
import numpy as np
from scipy import signal, ndimage
from scipy.integrate import trapezoid
import pandas as pd


def ranges(text):
    out = []
    for i, row in enumerate(text.replace(';', '\n').splitlines()):
        if not row.strip():
            continue
        fields = row.split(',')
        if len(fields) not in (2, 3):
            raise ValueError('起点,终点,名称 / start,end,name')
        lo, hi = map(float, fields[:2])
        name = fields[2].strip() if len(fields)==3 else ''
        name = name or str(i+1)
        if not np.isfinite([lo,hi]).all() or hi<=lo or any(name==k for k,_,_ in out):
            raise ValueError('请检查范围或重复名称 / Invalid range or duplicate label: '+row)
        out.append((name,lo,hi))
    return out


def split(t, a, b, bounds, notes):
    t = np.asarray(t,float)
    if len(t)<4 or not np.isfinite(t).all() or np.any(np.diff(t)<=0):
        raise ValueError('时间轴必须有限且递增 / Require increasing finite time')
    dt = np.median(np.diff(t))
    x = np.column_stack([a] if b is None else [a,b]).astype(float)
    valid = np.isfinite(x).all(axis=1)
    if bounds is not None:
        lo,hi = bounds
        valid &= (t>=lo)&(t<=hi)
        if lo<t[0]-dt or hi>t[-1]+dt:
            notes.append('区间超出记录 / Interval clipped')
    ids = np.flatnonzero(valid)
    blocks = np.split(ids, np.flatnonzero(np.diff(t[ids])>dt*1.5)+1)
    if len(blocks)>1 or (len(ids) and ids[-1]-ids[0]+1!=len(ids)):
        notes.append('已按缺失段拆分 / Gaps split')
    runs = []
    for ix in blocks:
        if len(ix)<4:
            continue
        if np.any(np.diff(ix)!=1) or np.max(abs(np.diff(t[ix])/dt-1))>.05:
            raise ValueError('采样不规则，请先重采样 / Irregular sampling, resample first')
        runs.append((t[ix],x[ix]))
    if not runs:
        raise ValueError('区间内有效数据不足 / Insufficient valid samples')
    return 1/dt, runs


def bins(fs,n,o,notes):
    f = np.fft.rfftfreq(n,1/fs)
    if o['high']>fs/2+1e-8:
        notes.append('已限制至 Nyquist / Limited to Nyquist')
    if o['low']<fs/n-1e-9:
        notes.append('低频分辨率不足 / Low-frequency resolution limited')
    keep = (f>0)&(f>=o['low']-1e-10)&(f<=o['high']+1e-10)
    if keep.sum()<2:
        raise ValueError('范围内不足两个频点，增加窗长或调整频率 / Increase window or adjust frequencies')
    return f,keep


def windows(runs,fs,o,notes):
    longest = max(len(x) for _,x in runs)
    n = longest if o['method']=='FFT' else round(fs*o['window'])
    if n>longest:
        n=longest
        notes.append('窗长已缩短 / Window shortened')
    if n<8:
        raise ValueError('窗长不足 8 点 / Window shorter than 8 samples')
    step=max(1,round(n*(1-o['overlap']/100)))
    if any(len(x)<n for _,x in runs):
        notes.append('短于窗长的片段已排除 / Short blocks excluded')
    if o['method']=='FFT' and len(runs)>1:
        raise ValueError('FFT 要求连续区间，请改用 Welch / Select a contiguous interval or use Welch')
    count=sum(max(0,1+(len(x)-n)//step) for _,x in runs)
    if count*n>150_000_000:
        raise ValueError('请降低重叠率 / Reduce overlap')
    return n,step,count


def fourier(fs,runs,o,notes):
    n,step,count=windows(runs,fs,o,notes)
    f,keep=bins(fs,n,o,notes)
    tf=o['method']=='STFT'
    pair=runs[0][1].shape[1]==2
    if pair and count<2:
        raise ValueError('相干性至少需要两段，请缩短窗长 / Coherence requires multiple windows')
    if pair and count<5:
        notes.append('窗数少，相干性可能偏高 / Few windows, coherence may be inflated')
    if o['method']=='Multitaper':
        nw=o['nw']
        if not 1<=nw<n/2 or n*nw>1e7:
            raise ValueError('请调整 NW 或窗长 / Check NW and window length')
        tapers=signal.windows.dpss(n,nw,Kmax=int(2*nw)-1)
    else:
        tapers=[signal.get_window(o['taper'],n)]
    if tf and keep.sum()*count>2500000:
        raise ValueError('时频矩阵过大，请减少重叠或缩短区间 / Reduce overlap or interval length')
    def transform(x,w):
        z=np.fft.rfft(x*w[:,None],axis=0)/np.sqrt(fs*np.dot(w,w))
        z[1:None if n%2 else -1]*=np.sqrt(2)
        return z
    power=0
    cross=0
    maps=[]
    for time,x in runs:
        cols=[]
        ts=[]
        for i in range(0,len(x)-n+1,step):
            v=x[i:i+n]
            if o['detrend']!='none':
                v=signal.detrend(v,axis=0,type=o['detrend'])
            for w in tapers:
                z=transform(v,w)
                p=abs(z)**2
                power=power+p
                if pair:
                    # A * conjugate(B): positive phase corresponds to delayed B.
                    cross=cross+z[:,0]*z[:,1].conj()
                if tf:
                    cols.append(p[:,0][keep])
                    ts.append((time[i]+time[i+n-1])/2)
        if cols:
            maps.append((np.array(ts),np.array(cols).T))
    total=count*len(tapers)
    power=power/total
    data={'Hz':f[keep],'PSD':power[keep,0]}
    if pair:
        z=cross[keep]/total
        denom=power[keep,0]*power[keep,1]
        valid=denom>0
        if not valid.any():
            raise ValueError('信号无功率 / No signal power')
        data.update(PSD_B=power[keep,1],CSD_real=z.real,CSD_imag=z.imag,
                    CSD_abs=abs(z),phase_deg=np.where(abs(z)>0,np.angle(z,deg=True),np.nan),
                    coherence=np.clip(np.divide(abs(z)**2,denom,out=np.full(len(z),np.nan),where=valid),0,1))
    return pd.DataFrame(data),maps,dict(window_samples=n,windows=count,step_s=step/fs,df_Hz=fs/n,tapers=len(tapers))


def wavelet(fs,runs,o,notes):
    pair=o['method']=='WTC'
    low,high=o['low'],min(o['high'],fs/2)
    if not 0<low<high:
        raise ValueError('小波频率范围无效 / Invalid wavelet frequencies')
    if high<o['high']:
        notes.append('已限制至 Nyquist / Limited to Nyquist')
    cycles=o['cycles']
    if high*(1+2/cycles)>fs/2:
        notes.append('高频小波接近 Nyquist / Upper wavelet near Nyquist')
    f=np.geomspace(low,high,o['scales'])
    stride=max(1,round(fs*o['hop']))
    if stride/fs>cycles/(2*np.pi*high):
        notes.append('时间步长偏大 / Coarse wavelet time step')
    if sum(len(x)//stride+1 for _,x in runs)*len(f)>1500000:
        raise ValueError('请增大时间步长或减少频点 / Increase time step or reduce frequencies')
    maps=[]
    for t,x in runs:
        if o['detrend']!='none':
            x=signal.detrend(x,axis=0,type=o['detrend'])
        times=t[::stride]
        raw=np.zeros((4 if pair else 1,len(f),len(times)))
        mask=np.zeros(raw.shape[1:],bool)
        for k,hz in enumerate(f):
            sd=cycles*fs/(2*np.pi*hz)
            edge=int(np.ceil(np.sqrt(2)*sd))
            if 2*edge>=len(t):
                continue
            grid=np.arange(-int(np.ceil(4*sd)),int(np.ceil(4*sd))+1)
            wave=np.exp(-.5*(grid/sd)**2)*(np.exp(2j*np.pi*hz*grid/fs)-np.exp(-.5*cycles**2))
            wave*=np.sqrt(2/(fs*np.vdot(wave,wave).real))
            a=signal.fftconvolve(x[:,0],wave,mode='same')
            mask[k]=(times>=t[0]+edge/fs)&(times<=t[-1]-edge/fs)
            if pair:
                b=signal.fftconvolve(x[:,1],wave,mode='same')
                z=a*b.conj()
                for j,v in enumerate((abs(a)**2,abs(b)**2,z.real,z.imag)):
                    # Smooth in time at the scale of this wavelet, then across log frequency.
                    kernel=signal.windows.gaussian(len(grid),sd)
                    raw[j,k]=signal.fftconvolve(v,kernel/kernel.sum(),mode='same')[::stride]
            else:
                raw[0,k]=abs(a[::stride])**2
        if pair:
            u,v,re,im=ndimage.gaussian_filter1d(raw*mask,1,axis=1)
            d=u*v
            m=np.clip(np.divide(re**2+im**2,d,out=np.full_like(d,np.nan),where=d>0),0,1)
        else:
            m=raw[0]
        m[~mask]=np.nan
        if np.isfinite(m).any():
            maps.append((times,m))
    if not maps:
        raise ValueError('有效小波区域为空，请延长区间或提高最低频率 / No usable wavelet support')
    notes.append('边缘影响区已屏蔽 / Cone of influence masked')
    return pd.DataFrame({'Hz':f}),maps,dict(step_s=stride/fs)


def normalize(f,p,o,ref=None):
    mode=o['norm']
    if mode=='none':
        return p.copy()
    if mode=='total':
        den=trapezoid(p,f)
    elif mode=='frequency':
        if not f[0]<=o['anchor']<=f[-1]:
            raise ValueError('参考频率超出范围 / Reference frequency outside spectrum')
        den=np.interp(o['anchor'],f,p)
    elif mode=='reference':
        if ref is None:
            raise ValueError('请指定对照 / Reference required')
        den=max(ref)
    else:
        den=max(p)
    if not np.isfinite(den) or den<=0:
        raise ValueError('归一化分母为零 / Cannot normalize zero power')
    return p/den


def baseline(maps,o):
    if o['base']=='none':
        return maps
    a,b=o['baseline']
    sample=np.hstack([m[:,(t>=a)&(t<=b)] for t,m in maps])
    if b<=a or not np.isfinite(sample).any():
        raise ValueError('基线内没有有效时频数据 / No valid baseline bins')
    df=pd.DataFrame(sample)
    mu=df.mean(axis=1).to_numpy()[:,None]
    sd=df.std(axis=1).to_numpy()[:,None]
    def adjust(m):
        with np.errstate(divide='ignore',invalid='ignore'):
            v={'difference':lambda:m-mu,'ratio':lambda:m/mu,'percent':lambda:100*(m-mu)/mu,
               'dB':lambda:10*np.log10(m/mu),'z':lambda:(m-mu)/sd}[o['base']]()
        return np.where(np.isfinite(v),v,np.nan)
    out=[(t,adjust(m)) for t,m in maps]
    if not any(np.isfinite(m).any() for _,m in out):
        raise ValueError('基线无效或方差为零 / Invalid baseline or zero variance')
    return out


def band(f,v,lo,hi):
    if lo<f[0]-1e-9 or hi>f[-1]+1e-9:
        return None
    ix=(f>lo)&(f<hi)
    grid=np.r_[lo,f[ix],hi]
    def interp(h):
        j=np.clip(np.searchsorted(f,h),1,len(f)-1)
        if np.isclose(h,f[j],rtol=1e-10):return v[j]
        if np.isclose(h,f[j-1],rtol=1e-10):return v[j-1]
        return v[j-1]+(v[j]-v[j-1])*((h-f[j-1])/(f[j]-f[j-1]))
    vals=np.concatenate(([interp(lo)],v[ix],[interp(hi)]),axis=0)
    return grid,vals,trapezoid(vals,grid,axis=0)


DEFAULTS=dict(method='Welch',window=100.,overlap=50.,taper='hann',detrend='constant',nw=3.,
              low=.01,high=10.,norm='none',anchor=.01,base='none',baseline=[0.,60.],
              bands='0.02,1',cycles=6.,scales=64,hop=.2,mode='PSD',smooth=1)


def analyze(t,a,o,b=None,bounds=None,reference=None):
    """reference is (seconds, signal, interval) for paired PSD subtraction."""
    notes=[]
    fs,runs=split(t,a,b,bounds,notes)
    if not 0<=o['low']<o['high']:
        raise ValueError('频率范围无效 / Check frequency range')
    if (o['mode']=='Pair') != (b is not None):
        raise ValueError('请指定同步通道 / Select a synchronous pair')
    if o['low']*max(len(x) for _,x in runs)/fs<5:
        notes.append('最低频率不足五个周期 / Fewer than five cycles at lower limit')
    calc=wavelet if o['method'] in ('CWT','WTC') else fourier
    df,maps,info=calc(fs,runs,o,notes)
    f=df.Hz.to_numpy()
    if maps:
        if o['method']!='WTC':
            maps=baseline(maps,o)
        df['mean']=pd.DataFrame(np.hstack([m for _,m in maps])).mean(axis=1)
        if df['mean'].isna().any():
            notes.append('部分频率无有效数据 / Some frequencies unavailable')
        keys=['mean']
    elif b is not None:
        keys=['coherence','CSD_abs']
    else:
        ref=None
        if reference is not None:
            rt,ra,rb=reference
            rf,rr=split(rt,ra,None,rb,notes)
            rd,_,ri=fourier(rf,rr,o,notes)
            info.update(ref_fs=rf,ref_df=ri['df_Hz'],ref_windows=ri['windows'])
            if len(rd)!=len(df) or not np.allclose(f,rd.Hz):
                notes.append('共同频段，按较粗网格插值 / Interpolated on coarser shared grid')
                lo=max(f[0],rd.Hz.iloc[0])
                hi=min(f[-1],rd.Hz.iloc[-1])
                grid=f if info['df_Hz']>=ri['df_Hz'] else rd.Hz.to_numpy()
                grid=grid[(grid>=lo)&(grid<=hi)]
                if len(grid)<2:
                    raise ValueError('无共同频率范围 / No common frequency range')
                df=pd.DataFrame({'Hz':grid,'PSD':np.interp(grid,f,df.PSD)})
                f=grid
            ref=np.interp(f,rd.Hz,rd.PSD)
            df['reference_PSD']=ref
            df['reference']=normalize(f,ref,o,ref)
        df['power']=normalize(f,df.PSD.to_numpy(),o,ref)
        keys=['PSD','power']
        if ref is not None:
            df['diff']=df.power-df.reference
            keys+=['reference_PSD','reference','diff']
    rows=[]
    traces=[pd.DataFrame({'time_s':ts}) for ts,_ in maps]
    bands=ranges(o['bands'])
    if not bands:
        raise ValueError('请添加频段 / Enter a band')
    for name,lo,hi in bands:
        for key in keys:
            values=df[key].to_numpy()
            part=band(f,values,lo,hi)
            if part is None:
                notes.append(name+' 超出频谱，未积分 / Band outside spectrum')
                break
            grid,v,area=part
            bins_in=values[(f>=lo-1e-10)&(f<=hi+1e-10)]
            if not np.isfinite(area):
                notes.append(name+' 有无效频点 / Invalid frequency bins')
                continue
            total=trapezoid(values,f)
            relative=area/total if total>0 and key in ('PSD','reference_PSD','power','reference') else np.nan
            rows.append(dict(band=name,low_Hz=lo,high_Hz=hi,metric=key,AUC=area,
                             sum=bins_in.sum() if bins_in.size else np.nan,mean=area/(hi-lo),
                             peak=max(v),peak_Hz=grid[np.argmax(v)],relative=relative))
        for trace,(_,m) in zip(traces,maps):
            part=band(f,m,lo,hi)
            if part is not None:
                trace['band_'+name]=part[2] if o['method']!='WTC' else part[2]/(hi-lo)
    info.update(fs_Hz=fs,blocks=len(runs),min_Hz=f[0],max_Hz=f[-1],
                QC=' · '.join(dict.fromkeys(notes)) or 'OK')
    return dict(spectrum=df,maps=maps,stats=pd.DataFrame(rows),traces=traces,qc=info)


def aggregate(items,key):
    """Average repeats within animal before group SEM, never extrapolate."""
    items=[(animal,df) for animal,df in items if key in df]
    if not items:return pd.DataFrame()
    lo=max(df.Hz.iloc[0] for _,df in items)
    hi=min(df.Hz.iloc[-1] for _,df in items)
    grid=min((df.Hz.to_numpy() for _,df in items),key=len)
    grid=grid[(grid>=lo)&(grid<=hi)]
    if not len(grid):return pd.DataFrame()
    groups={}
    for animal,df in items:
        groups.setdefault(animal,[]).append(np.interp(grid,df.Hz,df[key]))
    table=pd.DataFrame({a:pd.DataFrame(v).mean(axis=0) for a,v in groups.items()})
    return pd.DataFrame(dict(Hz=grid,mean=table.mean(axis=1),SEM=table.sem(axis=1),
                             SD=table.std(axis=1),n=table.count(axis=1)))

