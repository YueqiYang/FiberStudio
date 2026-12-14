"""Adopt existing signals without correction or repeated normalization."""
import copy
from dataclasses import asdict
import numpy as np
import pandas as pd
from .pretreat import arrays,Level


METRICS={'dF_F0':'dff','dR_R0':'ratio','zscore':'z','processed':'processed'}


def recognized_input(frame,config):
    names=[c.name for c in config.channels if c.enabled and c.name in frame]
    return bool(names) and all(name.rsplit(' | ',1)[-1] in METRICS for name in names)


def bypass_preprocessing(frame,config,kind='auto',cancelled=None):
    if kind not in ('auto','processed','dff','ratio','z'):raise ValueError('Unknown input signal type')
    config=copy.deepcopy(config);time,events=arrays(frame,config)
    output={'Time(s)':time,'Events':events};channels={};info={};aliases={}
    for channel in config.channels:
        if cancelled and cancelled():raise InterruptedError('Cancelled / 已取消')
        if not channel.enabled or channel.name not in frame:continue
        source=channel.name;parts=source.rsplit(' | ',1)
        named=len(parts)==2 and parts[1] in METRICS
        name=parts[0] if named else source;metric=METRICS[parts[1]] if named else kind
        if metric=='auto':raise ValueError('Select input signal type / 请选择输入信号类型')
        values=pd.to_numeric(frame[source],errors='coerce').to_numpy(float,copy=True)
        if name not in channels:
            c=copy.deepcopy(channel);c.name=name;c.offset=Level(value=0.);c.baseline=Level(value=1.)
            c.levels_confirmed=True;c.model='none';c.fixed_parameters={};c.motion='none';c.derived_from='';c.derived_reference=''
            channels[name]=c;aliases[name]=source
            for suffix in ('raw','offset','bleach','processed'):output[name+' | '+suffix]=values.copy()
            output[name+' | fit']=np.ones(len(time))
            info[name]=dict(offset=0.,offset_samples=0,fitting_baseline=1.,fitting_baseline_samples=0,scale=1.,fit=dict(model='none',skipped=True),motion=dict(mode='none',skipped=True),imported_metrics=[])
        if metric!='processed':
            suffix={'dff':'dF_F0','ratio':'dR_R0','z':'zscore'}[metric]
            output[name+' | '+suffix]=values;info[name]['imported_metrics'].append(suffix)
    if not channels:raise ValueError('No enabled input channels / 没有已启用的输入通道')
    config.channels=list(channels.values());config.curve={}
    normalized=any(c.endswith((' | dF_F0',' | dR_R0',' | zscore')) for c in output)
    if normalized:
        config.normalize=any(c.endswith((' | dF_F0',' | dR_R0')) for c in output);config.zscore=any(c.endswith(' | zscore') for c in output)
    config.import_options=dict(config.import_options,bypassed_preprocessing=True,bypass_input_kind=kind,bypass_normalized=normalized)
    details=dict(stage='bypass',config=asdict(config),channels=info,warnings=[],skipped_stages=['levels','bleach','motion','normalize'],input_aliases=aliases)
    return pd.DataFrame(output),details
