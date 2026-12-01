from test_multi_preview import view,app,settle


def test_sidebars_collapse_restore_without_changing_parameters(view,app):
    window,pre,_,errors=view
    for splitter in (pre.splitter,window.main_splitter):
        if splitter is window.main_splitter:window.set_project_mode('trials')
        settle(app);original=splitter.sizes()[0]
        splitter.sidebar_toggle.click();settle(app)
        assert splitter.sizes()[0]==0 and splitter.sidebar_toggle.isVisible()
        assert splitter.fractions()[0]==0
        splitter.sidebar_toggle.click();settle(app)
        assert abs(splitter.sizes()[0]-original)<=2
    assert not errors
