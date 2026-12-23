"""Compute file and animal level results without touching Qt controls."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from .spectral import analyze, aggregate, ranges
from .result_cache import pack, unpack


def compute(jobs,options,stop=lambda:False):
    results=[]
    issues=[]
    cells=0
    for job in jobs:
        if stop():raise InterruptedError()
        meta=job['meta']
        try:
            if job.get('error'):raise ValueError(job['error'])
            t,x=job['data']
            r=analyze(t,x,options,job.get('pair'),job['bounds'],job.get('ref'))
            if job.get('warning'):
                r['qc']['QC']=job['warning']+' · '+r['qc']['QC']
        except ValueError as exc:
            issues.append(dict(**meta,QC=str(exc)))
            continue
        cells+=sum(m.size for _,m in r['maps'])+r['spectrum'].size
        if cells>8000000:
            raise ValueError('批量结果过大，请减少频点或文件 / Reduce bins or batch size')
        if r['maps']:
            from .plots import reduce_trace
            mask=np.ones(len(t),bool) if job['bounds'] is None else (t>=job['bounds'][0])&(t<=job['bounds'][1])
            r['inputs']=[tuple(np.asarray(z).tolist() for z in reduce_trace(t[mask],val[mask])) for val in (x,job.get('pair')) if val is not None]
            r['events']=[e for e in job.get('events',[]) if t[mask][0]<=e['time']<=t[mask][-1]]
        results.append(dict(**r,meta=meta))
    if not results:
        raise ValueError('\n'.join(str(x['file'])+' · '+str(x['channel'])+' · '+x['QC'] for x in issues[:6]) or '无目标 / No targets')
    return dict(results=results,issues=issues,options=options)


def group_frames(results):
    groups={}
    for r in results:
        m=r['meta']
        groups.setdefault((m['condition'],m['channel'],m['interval']),[]).append(r)
    for (condition,channel,interval),rs in groups.items():
        meta=dict(condition=condition,channel=channel,interval=interval)
        for key in ('power','reference','diff','coherence','mean','CSD_abs'):
            if key not in rs[0]['spectrum']:continue
            frame=aggregate([(r['meta']['animal'] or r['meta']['source'],r['spectrum']) for r in rs],key)
            if not frame.empty:
                yield frame.assign(**meta,metric=key)


def tables(batch):
    out={}
    rs=batch['results']
    out['QC']=pd.DataFrame([dict(**r['meta'],**r['qc']) for r in rs]+batch['issues'])
    out['parameters']=pd.DataFrame([{k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in batch['options'].items()}])
    groups=list(group_frames(rs))
    if groups:out['group']=pd.concat(groups,ignore_index=True)
    for name in ('spectrum','stats'):
        frames=[r[name].assign(**r['meta']) for r in rs if not r[name].empty]
        if frames:out[name]=pd.concat(frames,ignore_index=True)
    if 'stats' in out:
        s=out['stats']
        cols=['condition','channel','interval','metric','band']
        individual=s.assign(subject=s.animal.where(s.animal!='',s.source)).groupby(cols+['subject'],as_index=False).AUC.mean()
        if batch['options']['mode']=='Pair':
            co=s[s.metric==('mean' if batch['options']['method']=='WTC' else 'coherence')]
            for (file_no,name,band),part in co.groupby(['file_no','interval','band']):
                labels=list(dict.fromkeys([*part.signal_A,*part.signal_B]))
                matrix=pd.DataFrame(np.eye(len(labels)),columns=labels,index=labels)
                matrix=matrix.where(np.eye(len(labels),dtype=bool))
                for _,row in part.iterrows():
                    matrix.loc[row.signal_A,row.signal_B]=row['mean']
                    matrix.loc[row.signal_B,row.signal_A]=row['mean']
                out[f'coherence_{file_no}_{name}_{band}']=matrix
        out['animals']=individual
        out['band_group']=individual.groupby(cols).AUC.agg(['mean','std','sem','count']).reset_index()
    for i,r in enumerate(rs,1):
        for j,((t,m),trace) in enumerate(zip(r['maps'],r['traces']),1):
            key=f'{i:03}_{j}'
            out['map_'+key]=pd.DataFrame(m.T,columns=[str(float(f)) for f in r['spectrum'].Hz]).assign(time_s=t)
            out['trace_'+key]=trace.assign(**r['meta'])
    return out


def encode(batch):
    def save(r):
        return dict(meta=r['meta'],qc=r['qc'],events=r.get('events',[]),inputs=r.get('inputs',[]),spectrum=pack(r['spectrum']),stats=pack(r['stats']),
                    traces=[pack(d) for d in r['traces']],maps=[pack(pd.DataFrame(m)) for t,m in r['maps']])
    return dict(results=[save(r) for r in batch['results']],options=batch['options'],issues=batch['issues'])


def decode(snapshot):
    def read(r):
        traces=[unpack(v,frame=True) for v in r['traces']]
        return dict(meta=r['meta'],qc=r['qc'],events=r.get('events',[]),inputs=r.get('inputs',[]),spectrum=unpack(r['spectrum'],frame=True),
                    stats=unpack(r['stats'],frame=True),traces=traces,
                    maps=[(d.time_s.to_numpy(),unpack(v,frame=True).to_numpy()) for d,v in zip(traces,r['maps'])])
    return dict(results=[read(r) for r in snapshot['results']],options=snapshot['options'],issues=snapshot['issues'])

