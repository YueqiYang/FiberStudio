"""One-factor group inference on subject-level summaries (SciPy 1.15 compatible)."""
from itertools import combinations
import numpy as np
import pandas as pd
from scipy import stats


def holm(p):
    p=np.asarray(p,float);out=np.full(len(p),np.nan);ids=np.flatnonzero(np.isfinite(p));order=ids[np.argsort(p[ids])]
    if len(order):out[order]=np.minimum(1,np.maximum.accumulate(p[order]*(len(order)-np.arange(len(order)))))
    return out


def welch_anova(samples):
    n=np.array([len(v) for v in samples],float);var=np.array([np.var(v,ddof=1) for v in samples]);means=np.array([np.mean(v) for v in samples]);k=len(samples)
    if np.any(var<=0):raise ValueError('Welch requires positive within-group variance / Welch需要组内方差为正')
    w=n/var;W=w.sum();mu=np.sum(w*means)/W;term=np.sum((1-w/W)**2/(n-1));df1=k-1;df2=(k*k-1)/(3*term)
    F=np.sum(w*(means-mu)**2)/(df1*(1+2*(k-2)*term/(k*k-1)))
    return float(F),float(stats.f.sf(F,df1,df2)),df1,float(df2)


def rm_anova(matrix):
    n,k=matrix.shape;grand=matrix.mean();condition_ss=n*np.sum((matrix.mean(axis=0)-grand)**2);subject_ss=k*np.sum((matrix.mean(axis=1)-grand)**2);total_ss=np.sum((matrix-grand)**2);error_ss=max(0.,total_ss-condition_ss-subject_ss)
    if error_ss<=np.finfo(float).eps*max(1,total_ss):raise ValueError('No estimable repeated-measures residual variance / 重复测量残差方差不足')
    df1,df2=k-1,(k-1)*(n-1);F=(condition_ss/df1)/(error_ss/df2)
    C=np.eye(k)-np.ones((k,k))/k;cov=C@np.cov(matrix,rowvar=False)@C;epsilon=float(np.clip(np.trace(cov)**2/((k-1)*np.trace(cov@cov)),1/(k-1),1))
    return dict(statistic=float(F),p=float(stats.f.sf(F,df1*epsilon,df2*epsilon)),df1=df1*epsilon,df2=df2*epsilon,epsilon_GG=epsilon,p_uncorrected=float(stats.f.sf(F,df1,df2)),effect_size=float(condition_ss/(condition_ss+error_ss)),effect_type='partial eta squared')


def _pair(x,y,paired=False,nonparam=False):
    diff=float(np.mean(y)-np.mean(x));n,m=len(x),len(y)
    if nonparam:
        if paired:
            d=y-x;r=None if np.all(d==0) else stats.wilcoxon(y,x,method='auto');p=1. if r is None else float(r.pvalue);stat=0. if r is None else float(r.statistic)
            effect=float(np.mean(np.sign(d)));kind='mean sign of paired difference'
        else:
            r=stats.mannwhitneyu(y,x,alternative='two-sided');stat,p=float(r.statistic),float(r.pvalue);effect=2*stat/(n*m)-1;kind='rank-biserial correlation (B>A)'
        return dict(statistic=stat,p_raw=p,difference_B_minus_A=diff,effect_size=effect,effect_type=kind,CI95_low=np.nan,CI95_high=np.nan)
    if paired:
        d=y-x;sd=np.std(d,ddof=1);se=sd/np.sqrt(n);df=n-1
        if sd==0:p=1. if np.all(d==0) else np.nan;stat=0. if np.all(d==0) else np.nan
        else:r=stats.ttest_rel(y,x);stat,p=float(r.statistic),float(r.pvalue)
        effect=diff/sd if sd>0 else np.nan;kind='Cohen dz'
    else:
        va,vb=np.var(x,ddof=1)/n,np.var(y,ddof=1)/m;se=np.sqrt(va+vb)
        df=(va+vb)**2/(va*va/(n-1)+vb*vb/(m-1)) if va+vb>0 else np.nan
        r=stats.ttest_ind(y,x,equal_var=False);stat,p=float(r.statistic),float(r.pvalue)
        pooled=np.sqrt(((n-1)*np.var(x,ddof=1)+(m-1)*np.var(y,ddof=1))/(n+m-2));effect=diff/pooled*(1-3/(4*(n+m)-9)) if pooled>0 else np.nan;kind='Hedges g'
    margin=stats.t.ppf(.975,df)*se if np.isfinite(df) and se>0 else 0. if diff==0 else np.nan
    return dict(statistic=stat,p_raw=p,difference_B_minus_A=diff,effect_size=effect,effect_type=kind,CI95_low=diff-margin,CI95_high=diff+margin)


def compare_groups(summary,measure,conditions,method='welch',control=None):
    conditions=list(dict.fromkeys(conditions));k=len(conditions)
    if k<2:raise ValueError('Select at least two conditions / 至少选择两个条件')
    if control is not None and control not in conditions:raise ValueError('Control must be selected / 对照须在所选条件内')
    paired=method in ('rm','friedman','paired_t','wilcoxon');nonparam=method in ('kruskal','friedman','mannwhitney','wilcoxon')
    if k!=2 and method in ('paired_t','wilcoxon','mannwhitney','welch_t','student'):raise ValueError('This method needs exactly two conditions / 该检验仅适用两个条件')
    if method not in ('anova','welch','rm','kruskal','friedman','paired_t','wilcoxon','mannwhitney','welch_t','student'):raise ValueError('Unknown comparison method')
    keys=['signal','metric','window']+[c for c in ('event_label','event_code') if c in summary];omnibus=[];posthoc=[];descriptive=[]
    for group_key,part in summary.groupby(keys,dropna=False):
        context=dict(zip(keys,group_key));part=part[part.condition.isin(conditions)].copy();part[measure]=pd.to_numeric(part[measure],errors='coerce');part=part[np.isfinite(part[measure])]
        report=dict(context,method=method,statistic=np.nan,p=np.nan,n_conditions=k,n_subjects=int(part.animal.nunique()),note='')
        try:
            if part.duplicated(['animal','condition']).any():raise ValueError('Duplicate subject/condition summaries / 同一动物条件有重复汇总')
            if paired:
                wide=part.pivot(index='animal',columns='condition',values=measure).reindex(columns=conditions);complete=wide.dropna();report['excluded_incomplete_subjects']=len(wide)-len(complete);report['n_subjects']=len(complete)
                if len(complete)<2:raise ValueError('At least two complete subjects are required / 至少需要两个完整配对动物')
                samples=[complete[c].to_numpy(float) for c in conditions]
            else:
                for _,p in part.groupby('animal'):
                    if p.condition.nunique()>1:raise ValueError('Shared animals require repeated-measures design / 同一动物跨条件请用重复测量')
                samples=[part.loc[part.condition==c,measure].to_numpy(float) for c in conditions]
                if any(len(v)<2 for v in samples):raise ValueError('Each condition needs at least two subjects / 每条件至少需要两个动物')
            for condition,values in zip(conditions,samples):descriptive.append(dict(context,condition=condition,N=len(values),mean=float(np.mean(values)),sd=float(np.std(values,ddof=1)),median=float(np.median(values)),q25=float(np.quantile(values,.25)),q75=float(np.quantile(values,.75))))
            if method=='anova':
                if not any(np.var(x,ddof=1)>0 for x in samples):raise ValueError('No estimable within-group residual variance / 组内残差方差不足')
                r=stats.f_oneway(*samples);report.update(statistic=float(r.statistic),p=float(r.pvalue),df1=k-1,df2=sum(map(len,samples))-k)
                grand=np.mean(np.concatenate(samples));ssb=sum(len(x)*(x.mean()-grand)**2 for x in samples);sst=np.sum((np.concatenate(samples)-grand)**2);report.update(effect_size=ssb/sst if sst>0 else np.nan,effect_type='eta squared')
            elif method=='welch':
                F,p,df1,df2=welch_anova(samples);report.update(statistic=F,p=p,df1=df1,df2=df2)
            elif method=='rm':report.update(rm_anova(np.column_stack(samples)))
            elif method=='kruskal':
                r=stats.kruskal(*samples);report.update(statistic=float(r.statistic),p=float(r.pvalue))
            elif method=='friedman':
                if k<3:raise ValueError('Friedman needs at least three conditions / Friedman至少需要三个条件')
                r=stats.friedmanchisquare(*samples);report.update(statistic=float(r.statistic),p=float(r.pvalue),effect_size=float(r.statistic/(len(samples[0])*(k-1))),effect_type='Kendall W',note='Asymptotic p; use caution with small subject counts / 渐近p值，小样本需谨慎')
            else:
                pair=_pair(samples[0],samples[1],paired,nonparam)
                if method=='student':
                    r=stats.ttest_ind(samples[1],samples[0],equal_var=True);pair['statistic']=float(r.statistic);pair['p_raw']=float(r.pvalue)
                    df=len(samples[0])+len(samples[1])-2;pooled=np.sqrt(((len(samples[0])-1)*np.var(samples[0],ddof=1)+(len(samples[1])-1)*np.var(samples[1],ddof=1))/df);se=pooled*np.sqrt(1/len(samples[0])+1/len(samples[1]));margin=stats.t.ppf(.975,df)*se;pair.update(CI95_low=pair['difference_B_minus_A']-margin,CI95_high=pair['difference_B_minus_A']+margin)
                report.update(statistic=pair['statistic'],p=pair['p_raw'],effect_size=pair['effect_size'],effect_type=pair['effect_type'])
            pairs=[(i,j) for i,j in combinations(range(k),2) if control is None or control in (conditions[i],conditions[j])]
            tukey=stats.tukey_hsd(*samples) if method=='anova' and control is None else None
            dunnett=None
            if method=='anova' and control is not None:
                ci=conditions.index(control);ids=[i for i in range(k) if i!=ci];dunnett=stats.dunnett(*(samples[i] for i in ids),control=samples[ci],rng=np.random.default_rng(0));dunnett_ci=dunnett.confidence_interval();pairs=[(ci,i) for i in ids]
            all_values=np.concatenate(samples);ranks=stats.rankdata(all_values);N=len(all_values);_,counts=np.unique(all_values,return_counts=True);tie=np.sum(counts**3-counts)/(12*(N-1)) if N>1 else 0;rank_var=N*(N+1)/12-tie;rank_means=[];offset=0
            for x in samples:rank_means.append(np.mean(ranks[offset:offset+len(x)]));offset+=len(x)
            local=[]
            for index,(i,j) in enumerate(pairs):
                x,y=samples[i],samples[j];row=dict(context,condition_A=conditions[i],condition_B=conditions[j],N_A=len(x),N_B=len(y),method=method,**_pair(x,y,paired,nonparam));row['correction']='Holm';row['CI_scope']='Unadjusted pairwise 95% CI' if not nonparam else 'No parametric CI'
                if tukey is not None:
                    ci=tukey.confidence_interval();row.update(p_adjusted=float(tukey.pvalue[i,j]),CI95_low=-float(ci.high[i,j]),CI95_high=-float(ci.low[i,j]),correction='Tukey-Kramer',CI_scope='Within-stratum simultaneous 95% CI')
                elif dunnett is not None:row.update(p_adjusted=float(dunnett.pvalue[index]),CI95_low=float(dunnett_ci.low[index]),CI95_high=float(dunnett_ci.high[index]),correction='Dunnett',CI_scope='Within-stratum simultaneous 95% CI')
                elif method=='welch':
                    a,b=np.var(x,ddof=1)/len(x),np.var(y,ddof=1)/len(y);df=(a+b)**2/(a*a/(len(x)-1)+b*b/(len(y)-1));se=np.sqrt((a+b)/2);q=abs(row['difference_B_minus_A'])/se;margin=stats.studentized_range.ppf(.95,k,df)*se;row.update(p_adjusted=float(stats.studentized_range.sf(q,k,df)),CI95_low=row['difference_B_minus_A']-margin,CI95_high=row['difference_B_minus_A']+margin,correction='Games-Howell',CI_scope='Within-stratum simultaneous 95% CI')
                elif method=='kruskal':
                    se=np.sqrt(rank_var*(1/len(x)+1/len(y)));z=(rank_means[j]-rank_means[i])/se if se>0 else 0;row.update(statistic=z,p_raw=float(2*stats.norm.sf(abs(z))),correction='Dunn-Holm')
                local.append(row)
            if local and 'p_adjusted' not in local[0]:
                for row,p in zip(local,holm([r['p_raw'] for r in local])):row['p_adjusted']=float(p)
            posthoc.extend(local)
        except (ValueError,ZeroDivisionError,FloatingPointError) as e:report['note']=str(e)
        omnibus.append(report)
    overall=pd.DataFrame(omnibus);pairs=pd.DataFrame(posthoc)
    if len(overall):overall['p_across_strata_Holm']=holm(overall.p)
    if len(pairs):pairs['p_across_strata_Holm']=holm(pairs.p_adjusted)
    return overall,pairs,pd.DataFrame(descriptive)
