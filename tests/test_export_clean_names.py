import pandas as pd
from fiberstudio.pretreat import export_results

def test_normalized_export_names_remove_processed(tmp_path):
    table=pd.DataFrame({'Time(s)':[0.,1.],'CH1-470 | processed':[2.,3.],
        'CH1-470 | processed | dF_F0':[0.,.5], 'CH1-470 | processed | zscore':[0.,2.]})
    folder=tmp_path/'export'
    export_results([('a.csv',table,{})],folder,stages=False,save_records=False)
    saved=pd.read_csv(next(folder.glob('*.csv')))
    assert list(saved)==['Time(s)','CH1-470 | processed','CH1-470 | dF_F0','CH1-470 | zscore']
