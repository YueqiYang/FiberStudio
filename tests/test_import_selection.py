import pytest
from PyQt5 import QtCore,QtWidgets as W
from test_multi_preview import view,app,settle
from fiberstudio.core import read_table,analyze
from fiberstudio.pretreat import export_results


@pytest.mark.parametrize('metric,suffix,kind',[('dff','dF_F0','dff'),('z','zscore','z')])
def test_interactive_processed_batch_preserves_selected_channels(view,tmp_path,monkeypatch,metric,suffix,kind):
    window,pre,_,errors=view;r=pre.record()
    r['result'].loc[50,'Events']=1
    export_results([(r['config'].path,r['result'],r['details'])],tmp_path/'inputs',stages=False,metrics=['dff','z'])
    first=next((tmp_path/'inputs').glob('*.csv'));second=first.with_name('second.csv');second.write_bytes(first.read_bytes())
    chosen=['CH1-470 | '+suffix];calls=[]
    def choose(parent,path,sheet,lang,no_events,template):
        frame=read_table(path);selection=dict(time='Time(s)',event='Events',signals=chosen,unit='s',options={})
        calls.append(template)
        return frame,selection,selection
    monkeypatch.setattr('fiberstudio.import_preview.choose_import',choose)
    window.mode.setCurrentIndex(window.mode.findData('files'));window.sources=[];window._analysis_selection=None
    window.import_paths([first,second])
    assert not errors,errors
    assert calls[0] is None and calls[1]['signals']==chosen
    assert len(window.sources)==2 and all(s.signals==chosen for s in window.sources)
    assert window.input_kind.currentData()==kind
    assert [window.signal_list.item(i).text() for i in range(window.signal_list.count()) if window.signal_list.item(i).checkState()==QtCore.Qt.Checked]==chosen
    result=analyze(window.sources,window.settings())
    assert {c.name for c in result.channels.values()}==set(chosen)


def test_toolbar_geometry_does_not_change_when_pan_or_zoom_selected(view,app):
    window,_,_,_=view
    window.mode.setCurrentIndex(window.mode.findData('files'));window.tabs.setCurrentWidget(window.pages['raw_tab']);settle(app)
    toolbar=window.raw_canvas.plot_navigation.toolbar
    buttons=[b for b in toolbar.findChildren(W.QToolButton) if b.defaultAction() and b.defaultAction().isCheckable()]
    assert len(buttons)>=2
    for button in buttons:
        before=(toolbar.size(),button.size(),button.sizeHint())
        button.defaultAction().trigger();settle(app)
        assert (toolbar.size(),button.size(),button.sizeHint())==before
        button.defaultAction().trigger();settle(app)


def test_list_selection_preserves_text_and_checkbox_positions(view,app):
    window,_,_,_=view
    listing=W.QListWidget(window.root);listing.resize(320,100)
    item=W.QListWidgetItem('CH2-Ratio | dR_R0');item.setCheckState(QtCore.Qt.Unchecked);listing.addItem(item);listing.show();settle(app)
    class Delegate(W.QStyledItemDelegate):
        def option(self):
            option=W.QStyleOptionViewItem();self.initStyleOption(option,listing.model().index(0,0));option.widget=listing;option.rect=listing.visualItemRect(item);return option
    delegate=Delegate(listing);style=listing.style()
    option=delegate.option();option.state&=~W.QStyle.State_Selected
    before=[style.subElementRect(key,option,listing) for key in (W.QStyle.SE_ItemViewItemText,W.QStyle.SE_ItemViewItemCheckIndicator)]
    listing.setCurrentRow(0);item.setCheckState(QtCore.Qt.Checked);settle(app)
    option=delegate.option();option.state|=W.QStyle.State_Selected
    after=[style.subElementRect(key,option,listing) for key in (W.QStyle.SE_ItemViewItemText,W.QStyle.SE_ItemViewItemCheckIndicator)]
    assert before==after
    listing.deleteLater()
