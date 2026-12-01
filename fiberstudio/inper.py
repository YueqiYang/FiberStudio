"""Inper duration timestamps and independent 0/1 marker streams."""
import json,re
import numpy as np
import pandas as pd
from .rwd_events import decode_events


def is_inper(frame):
    return 'Time' in frame and any(re.match(r'ROI[-_]\d+.*sig',str(c),re.I) for c in frame) and any(re.match(r'(Marker_|Input_DIO)',str(c),re.I) for c in frame) and frame['Time'].astype(str).str.match(r'^\d+:\d{2}:\d{2}:\d{2}(?:\.\d+)?$').all()


def duration_seconds(values):
    parts=values.astype(str).str.strip().str.extract(r'^(\d+):(\d{1,2}):(\d{1,2}):(\d{1,2}(?:\.\d+)?)$')
    if parts.isna().any().any():raise ValueError('Inper time must be day:hour:minute:second.fraction / Inper时间须为天:时:分:秒.小数秒')
    numbers=parts.astype(float)
    if ((numbers[1]>=24)|(numbers[2]>=60)|(numbers[3]>=60)).any():raise ValueError('Invalid Inper time fields / Inper时间字段超出范围')
    return (numbers[0]*86400+numbers[1]*3600+numbers[2]*60+numbers[3]).to_numpy(float)


def convert_inper(frame):
    frame=frame.copy();time='Time' if 'Time' in frame else frame.columns[0]
    markers=[c for c in frame if re.match(r'(Marker_|Input_DIO)',str(c),re.I)]
    if not markers:raise ValueError('No Inper Marker/Input_DIO columns / 未找到Inper Marker/Input_DIO列')
    frame=frame.drop(columns=[c for c in frame if str(c).startswith('Unnamed:') and frame[c].isna().all()])
    if any(c in frame for c in ('Time_Inper','Events','Events_RWD')):raise ValueError('Reserved Inper import column already exists / 文件包含导入保留列名')
    frame['Time_Inper']=frame[time].astype(str);frame[time]=duration_seconds(frame[time])
    tokens=[[] for _ in range(len(frame))]
    for column in markers:
        values=pd.to_numeric(frame[column],errors='coerce').to_numpy(float)
        if not np.isfinite(values).all() or not np.isin(values,[0,1]).all():raise ValueError(f'{column}: Inper markers must be 0 or 1 / Marker须为0或1')
        active=values.astype(bool);starts=np.flatnonzero(active & ~np.r_[False,active[:-1]]);ends=np.flatnonzero(~active & np.r_[False,active[:-1]])
        if any(c in str(column) for c in '*;'):raise ValueError('Unsupported marker column label / Marker列名不能含*或;')
        for instance,start in enumerate(starts):
            tokens[start].append(f'{column}*{instance}*0')
            later=ends[ends>start]
            if len(later):tokens[later[0]].append(f'{column}*{instance}*1')
    raw=pd.Series([';'.join(row) for row in tokens],index=frame.index)
    metadata=json.dumps({'AllMarking':[{'name':c} for c in markers]})
    events=decode_events(raw,metadata)
    frame['Events']=np.asarray(events);frame['Events_RWD']=raw
    frame.attrs['import_info']=dict(format='Inper',time_unit='s',time_format='day:hour:minute:second.fraction',marker_columns=markers,parameters_raw=metadata)
    frame.attrs['rwd_onset_rows']=[e['row'] for e in getattr(events,'records',[])]
    return frame
