import json
from test_multi_preview import view,app,settle


def test_processed_identity_import_and_missing_row_snapshot(view,tmp_path):
    window,pre,_,errors=view
    path=tmp_path/'saved_pretreat.csv'
    pre.record()['frame'].to_csv(path,index=False)
    path.with_suffix('.manifest.json').write_text(json.dumps({
        'format':'fiberstudio-processed','time_unit':'s',
        'file_identity':{'animal':'175','session':'Stress','condition':'Male','file':'old-key'}
    }),encoding='utf-8')
    pre.import_paths([path],interactive=False)
    assert not errors
    assert len(pre.records)==pre.files.count()==2
    metadata=pre.research.saved_metadata[pre.research.file_key(pre.records[-1])]
    assert metadata['animal']=='175' and metadata['condition']=='Male'
    assert metadata['file']!='old-key'
    # A missing UI row must not prevent saving all data or refreshing results.
    pre.files.blockSignals(True)
    pre.files.takeItem(1)
    pre.files.blockSignals(False)
    state=pre.snapshot(commit=False)
    assert len(state['records'])==2 and not state['records'][1]['checked']
    pre.research.refresh();pre.statistics.render()
    window.session_snapshot()
    assert not errors


def test_invalid_import_keeps_existing_records(view,tmp_path):
    _,pre,_,errors=view
    before=list(pre.records)
    path=tmp_path/'broken.csv';path.write_text('one\ninvalid\n',encoding='utf-8')
    pre.import_paths([path],interactive=False)
    assert errors and pre.records==before and pre.files.count()==len(before)
