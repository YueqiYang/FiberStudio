"""Explicit export selection and round-trip metadata for processed recordings."""
import copy
import re
import numpy as np
from .multi_preview import final_channel_columns
from .pretreat import config_from_dict,wave_region


def ordered_channels(config):
    def key(c):
        wave,region=wave_region(c.name)
        rank=0 if wave in ('470','475','488') else 1 if wave in ('410','405') else 2 if c.derived_from or 'ratio' in c.name.casefold() else 3
        return (c.region.casefold() or region,rank,config.channels.index(c))
    return [c.name for c in sorted(config.channels,key=key)]


def select_export(table,details,metrics=None,channels=None):
    config=config_from_dict(details['config']);mapping=final_channel_columns(table,config.channels)
    order=ordered_channels(config) if channels is None else channels
    metrics=['dff','z'] if metrics is None else metrics
    columns=[c for c in ('Time(s)','Events','Events_RWD') if c in table]
    selected=[]
    for name in order:
        for metric in metrics:
            column=mapping.get(name,{}).get(metric)
            if column:columns.append(column);selected.append(dict(channel=name,metric=metric,column=column))
    if not selected:raise ValueError('No calculated results match the export selection / 选择的类型或通道没有已计算结果')
    report=copy.deepcopy(details);report['export_selection']=selected
    return table[columns].copy(),report


def inspect_processed(frame):
    """Recognize our exported column suffixes, without guessing from signal values."""
    time=next((c for c in frame if re.fullmatch(r'Time\((ms|s|min|h)\)',c)),None)
    if not time:return None
    groups={key:[c for c in frame if c.endswith(suffix)] for key,suffix in
            (('dff',(' | dF_F0',' | dR_R0')),('z',(' | zscore',)),('raw',(' | processed',)))}
    kind=next((key for key in ('dff','z','raw') if groups[key]),None)
    return dict(time=time,unit=time[5:-1],kind=kind,signals=groups.get(kind,[]),groups=groups) if kind else None


def quality_summary(table):
    rows=[]
    t=table['Time(s)'].to_numpy(float);dt=np.diff(t)
    for column in table:
        if not column.endswith((' | processed',' | dF_F0',' | dR_R0',' | zscore')):continue
        y=table[column].to_numpy(float);finite=y[np.isfinite(y)]
        valid_times=t[np.isfinite(y)]
        rows.append(dict(signal=column,samples=len(y),valid=len(finite),missing=int((~np.isfinite(y)).sum()),
            missing_fraction=float(1-len(finite)/max(1,len(y))),mean=float(np.mean(finite)) if len(finite) else None,
            sd=float(np.std(finite,ddof=1)) if len(finite)>1 else None,minimum=float(np.min(finite)) if len(finite) else None,
            maximum=float(np.max(finite)) if len(finite) else None,flat=bool(len(finite)>1 and np.ptp(finite)==0),
            first_valid_time_s=float(valid_times[0]) if len(valid_times) else None,
            last_valid_time_s=float(valid_times[-1]) if len(valid_times) else None,
            median_step_s=float(np.median(dt)) if len(dt) else None))
    return rows
