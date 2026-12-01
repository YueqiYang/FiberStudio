import numpy as np
import pytest
from fiberstudio.kinetics import exponential_fit
from test_multi_preview import view,app


@pytest.mark.parametrize('fixed',[{'c':2.},{'a':3.},{'tau':4.},{'c':2.,'a':3.},{'c':2.,'a':3.,'tau':4.}])
def test_fixed_exponential_parameters(fixed):
    t=np.linspace(5,35,301);y=2+3*(1-np.exp(-(t-5)/4))
    info,fit=exponential_fit(t,y,fixed_parameters=fixed)
    assert info['fit_offset']==pytest.approx(2,abs=1e-6)
    assert info['fit_amplitude']==pytest.approx(3,abs=1e-6)
    assert info['tau_s']==pytest.approx(4,abs=1e-6)
    np.testing.assert_allclose(fit,y,atol=1e-6)
    assert info['fit_free_parameters']==3-len(fixed)
    if 'tau' in fixed:assert np.isnan(info['tau_se_s'])


def test_fixed_exponential_ui_defaults_and_restore(view,app):
    _,pre,_,_=view;k=pre.research.kinetic
    assert k.options()['fixed_parameters']=={}
    box,value=k.fixed_controls['tau'];value.setValue(7);box.setChecked(True)
    state=k.snapshot();k.restore(state)
    assert k.options()['fixed_parameters']=={'tau':7}
    assert 't₀' in k.fit_formula.text()


def test_fixed_falling_growth_and_invalid_tau():
    t=np.linspace(5,11,101);y=5-2*np.exp((t-5)/3)
    info,fit=exponential_fit(t,y,'fall','growth',{'a':2.,'tau':3.})
    assert info['fit_offset']==pytest.approx(5) and info['fit_amplitude']==-2
    np.testing.assert_allclose(fit,y)
    with pytest.raises(ValueError):exponential_fit(t,y,fixed_parameters={'tau':0})

def test_fit_inputs_show_latest_values_without_changing_fixed_values(view,app):
    _,pre,_,_=view;k=pre.research.kinetic
    k.update_fit_fields({'fit_offset':3.,'fit_amplitude':-4.,'tau_s':12.})
    for key,expected in [('c',3.),('a',4.),('tau',12.)]:
        box,field=k.fixed_controls[key]
        assert field.value()==pytest.approx(expected) and not field.isEnabled()
        box.setChecked(True);assert field.isEnabled()
    k.fixed_controls['a'][1].setValue(8.)
    k.update_fit_fields({'fit_amplitude':5.})
    assert k.fixed_controls['a'][1].value()==8.
