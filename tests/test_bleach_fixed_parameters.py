import numpy as np
import pytest
from fiberstudio.pretreat import Channel,fit_curve
from test_multi_preview import view,app,settle


@pytest.mark.parametrize('model,held,function',[('linear',{'m':-.1},lambda t:100-.1*t),('single',{'A':20,'tau':5},lambda t:100+20*np.exp(-t/5)),('double',{'A1':20,'A2':10,'tau1':5,'tau2':30},lambda t:100+20*np.exp(-t/5)+10*np.exp(-t/30))])
def test_bleach_fixed_parameters_are_exact(model,held,function):
    time=np.linspace(0,100,501);y=function(time);channel=Channel('470',model=model,fixed_parameters=held)
    curve,info=fit_curve(time,y,100,channel,np.ones(len(time),bool))
    np.testing.assert_allclose(curve,y,atol=1e-6)
    assert all(info['named_parameters'][key]==value for key,value in held.items())
    assert info['named_parameters']['C']==pytest.approx(100,abs=1e-6)


def test_bleach_parameter_panel_formula_per_channel_and_fixed_c(view,app):
    _,pre,_,errors=view;pre.side_tabs.setCurrentIndex(2)
    pre.model.setCurrentIndex(pre.model.findData('double'));pre.fit_parameters.set_expanded(True);settle(app)
    assert 'tau' not in pre.fit_parameters.formula.text() and 'τ1' in pre.fit_parameters.formula.text()
    _,box,value=pre.fit_parameters.fields['tau1'];box.setChecked(True);value.setValue(12)
    assert pre.apply_channel() and pre.channel().fixed_parameters=={'tau1':12}
    pre.fixed.setChecked(True);assert pre.fit_parameters.fields['C'][1].isEnabled() is False
    assert pre.fit_parameters.options()=={'tau1':12}
    assert not errors

def test_bleach_inputs_visible_disabled_and_populated(view,app):
    window,pre,_,errors=view;pre.side_tabs.setCurrentIndex(2)
    pre.model.setCurrentIndex(pre.model.findData('double'));pre.fit_parameters.set_expanded(True)
    name=pre.channel().name
    pre.record()['bleach_details']['channels'][name]['fit']={'model':'double','named_parameters':{'A1':5.,'A2':3.,'tau1':10.,'tau2':50.,'C':100.}}
    pre.fit_parameters.refresh();settle(app)
    for key,expected in {'A1':5.,'A2':3.,'tau1':10.,'tau2':50.,'C':100.}.items():
        row,box,field=pre.fit_parameters.fields[key]
        assert field.width()>60 and field.height()>15
        assert field.value()==pytest.approx(expected) and not field.isEnabled()
        box.setChecked(True);assert field.isEnabled() and not field.isReadOnly()
    assert not errors
