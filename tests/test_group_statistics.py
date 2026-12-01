import numpy as np
import pandas as pd
import pytest
from scipy import stats
from fiberstudio.group_statistics import compare_groups,welch_anova,rm_anova,holm
from fiberstudio.research import summarize_conditions


def summary(paired=False):
    rng=np.random.default_rng(13);rows=[]
    for j,c in enumerate(['A','B','C']):
        for i in range(8):rows.append(dict(animal=str(i) if paired else f'{c}{i}',condition=c,signal='CH1',metric='dff',window='response',mean=float(rng.normal(j*.6,1+j*.3))))
    return pd.DataFrame(rows)


def test_welch_two_groups_matches_welch_t_squared():
    x=np.array([1.,2,4,6,7]);y=np.array([3.,8,9,13,17,18]);F,p,_,_=welch_anova([x,y]);r=stats.ttest_ind(x,y,equal_var=False)
    assert F==pytest.approx(r.statistic**2) and p==pytest.approx(r.pvalue)


def test_anova_and_welch_match_independent_implementation():
    from statsmodels.stats.oneway import anova_oneway
    data=summary();samples=[data[data.condition==c]['mean'].to_numpy() for c in ['A','B','C']]
    for method,use_var in [('anova','equal'),('welch','unequal')]:
        overall,pairs,desc=compare_groups(data,'mean',['A','B','C'],method);ref=anova_oneway(samples,use_var=use_var)
        assert overall.iloc[0].statistic==pytest.approx(ref.statistic) and overall.iloc[0].p==pytest.approx(ref.pvalue)
        assert len(pairs)==3 and len(desc)==3 and ((pairs.p_adjusted>=0)&(pairs.p_adjusted<=1)).all()
        assert (pairs.CI95_low<=pairs.difference_B_minus_A).all()


def test_repeated_F_matches_anovarm_and_GG_is_conservative():
    from statsmodels.stats.anova import AnovaRM
    data=summary(True);overall,pairs,_=compare_groups(data,'mean',['A','B','C'],'rm');ref=AnovaRM(data,'mean','animal',within=['condition']).fit().anova_table.iloc[0]
    assert overall.iloc[0].statistic==pytest.approx(ref['F Value'])
    assert overall.iloc[0].p>=overall.iloc[0].p_uncorrected-1e-12 and len(pairs)==3

@pytest.mark.parametrize('method,paired',[('kruskal',False),('friedman',True),('rm',True)])
def test_multi_nonparam_and_rm_complete_subjects(method,paired):
    data=summary(paired);overall,pairs,_=compare_groups(data,'mean',['A','B','C'],method)
    assert np.isfinite(overall.iloc[0].p) and len(pairs)==3
    if paired:
        data=data[~((data.animal=='0')&(data.condition=='B'))];overall,_,_=compare_groups(data,'mean',['A','B','C'],method)
        assert overall.iloc[0].n_subjects==7 and overall.iloc[0].excluded_incomplete_subjects==1


def test_dunnett_and_shared_animals_guard():
    data=summary();overall,pairs,_=compare_groups(data,'mean',['A','B','C'],'anova','A')
    assert len(pairs)==2 and (pairs.condition_A=='A').all() and (pairs.correction=='Dunnett').all()
    overall,pairs,_=compare_groups(summary(True),'mean',['A','B','C'],'welch');assert pairs.empty and 'Shared animals' in overall.iloc[0].note


def test_window_conditions_keep_subject_identity():
    rows=[]
    for animal in ['m1','m2','m3']:
        for window,value in [('before',1),('after',2)]:
            for trial in range(5):rows.append(dict(file=animal,signal='ch',metric='dff',window=window,mean=value,event_code=1))
    meta=[dict(file=a,animal=a,session=a,condition='A') for a in ['m1','m2','m3']]
    out=summarize_conditions(pd.DataFrame(rows),meta,'mean','windows',False)
    assert len(out)==6 and out.animal.nunique()==3 and set(out.condition)=={'before','after'}


def test_holm_reference():
    from statsmodels.stats.multitest import multipletests
    p=[.01,.03,.2,.001];np.testing.assert_allclose(holm(p),multipletests(p,method='holm')[1])


def test_unestimable_variance_is_reported_without_false_significance():
    data=summary();data['mean']=data.condition.map({'A':1.,'B':2.,'C':3.})
    overall,pairs,_=compare_groups(data,'mean',['A','B','C'],'anova')
    assert np.isnan(overall.iloc[0].p) and pairs.empty and 'variance' in overall.iloc[0].note
