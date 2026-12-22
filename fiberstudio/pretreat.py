"""Stepwise photometry pretreatment; all time values are seconds, ΔF/F is fractional."""
from dataclasses import dataclass, field, asdict
from pathlib import Path
import json
import copy
import re
import warnings

import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy import sparse
from scipy.sparse.linalg import spsolve

from .core import read_table, detect_events, safe_name


@dataclass
class Level:
    method: str = "manual"
    value: float = 0.
    window: list[float] = field(default_factory=lambda: [0., 30.])


@dataclass
class Channel:
    name: str
    region: str = ""
    enabled: bool = True
    offset: Level = field(default_factory=Level)
    baseline: Level = field(default_factory=lambda: Level(value=1.))
    levels_confirmed: bool = False
    model: str = "double"
    form: str = "additive"
    fixed_constant: bool = False
    fixed_parameters: dict = field(default_factory=dict)
    fit_regions: list[list[float]] = field(default_factory=list)
    motion: str = "none"
    reference: str = ""
    ratio_output: str = "replace"
    ratio_channel_name: str = ""
    derived_from: str = ""
    derived_reference: str = ""
    weight: float | None = None
    beta: float = 8.
    smoothing_s: float = 120.


@dataclass
class Config:
    path: str
    time_col: str
    event_col: str = ""
    unit: str = "s"
    sheet: str | int | None = None
    channels: list[Channel] = field(default_factory=list)
    excluded_events: list[int] | None = None
    motion_exclude: bool = True
    bleach_exclude: bool = False
    exclude_before: float = 5.
    exclude_after: float = 60.
    normalize: bool = True
    zscore: bool = False
    f0_window: list[float] = field(default_factory=lambda: [0., 30.])
    curve: dict = field(default_factory=dict)
    import_options: dict = field(default_factory=dict)


def config_from_dict(data):
    values = dict(data)
    values["channels"] = [Channel(**{**c, "offset": Level(**c["offset"]), "baseline": Level(**c["baseline"])})
                          for c in values.get("channels", [])]
    return Config(**values)


def wave_region(name):
    match = re.search(r"(?<!\d)(470|475|488|410|405|560|640|561|555)(?!\d)", name)
    if not match:
        return "", name.strip()
    region = name[:match.start()] + " " + name[match.end():]
    region = re.sub(r"^\s*\d+\s+", "", region)
    region = re.sub(r"[\s_\-/()]+", " ", region).strip().casefold()
    return match[1], region or "recording"


def default_channels(frame, columns, time_s):
    result = []
    for name in columns:
        values = pd.to_numeric(frame[name], errors="coerce").to_numpy(float)
        finite = values[np.isfinite(values)]
        if not len(finite):
            continue
        _, region = wave_region(name)
        tail = finite[-max(2, len(finite) // 10):]
        result.append(Channel(name, region, baseline=Level(value=max(float(np.mean(tail)), 1e-9)),ratio_output="channel",
                              fit_regions=[[float(time_s[0]), float(time_s[-1])+float(np.median(np.diff(time_s)))*.5]]))
    for channel in result:
        if wave_region(channel.name)[0] not in ("470", "475", "488"):
            continue
        refs = [c for c in result if c.region == channel.region and wave_region(c.name)[0] in ("410", "405")]
        if len(refs) == 1:
            channel.reference, channel.motion = refs[0].name, "ratio"
    return result


def arrays(frame, config):
    time = pd.to_numeric(frame[config.time_col], errors="coerce").to_numpy(float)
    time = time * {"ms": .001, "s": 1., "min": 60., "h": 3600.}[config.unit]
    if len(time) < 3 or not np.isfinite(time).all() or np.any(np.diff(time) <= 0):
        raise ValueError("Time must be finite and strictly increasing / 时间须有效且严格递增")
    events = np.zeros(len(time), dtype=np.int64)
    if config.event_col or "event_overrides" in frame.attrs:
        from .rwd_events import event_values
        events = event_values(frame,config.event_col)
    return time, events


def remap_columns(frame,config,time_col,event_col,unit):
    """Change column roles without reinitializing existing channel parameters."""
    updated=copy.deepcopy(config)
    updated.time_col,updated.event_col,updated.unit=time_col,event_col,unit
    time,_=arrays(frame,updated)
    if (time_col,event_col,unit)==(config.time_col,config.event_col,config.unit):return updated
    roles={time_col,event_col}
    derived={c.name:c for c in config.channels if c.derived_from}
    previous_roles={config.time_col,config.event_col}
    columns=[name for name in frame if name not in roles|previous_roles and name not in derived
             and pd.to_numeric(frame[name],errors='coerce').notna().any()]
    retained={c.name for c in config.channels if not c.derived_from and c.name in frame and c.name not in roles}
    retained.update(columns)
    # Derived signals can temporarily be absent while waiting for their source stages.
    while True:
        additions={name for name,c in derived.items() if name not in roles and c.derived_from in retained and c.derived_reference in retained}
        if additions<=retained:break
        retained.update(additions)
    updated.channels=[copy.deepcopy(c) for c in config.channels if c.name in retained]
    known={c.name for c in updated.channels}
    updated.channels.extend(c for c in default_channels(frame,columns,time) if c.name not in known)
    names={c.name for c in updated.channels}
    time_changed=(time_col,unit)!=(config.time_col,config.unit)
    for channel in updated.channels:
        if channel.reference and channel.reference not in names:channel.reference='';channel.motion='none'
        if time_changed:channel.levels_confirmed=False
    return updated


def window_mask(time, windows):
    mask = np.zeros(len(time), dtype=bool)
    for start, end in windows:
        if not np.isfinite([start, end]).all() or end <= start:
            raise ValueError("Window end must exceed start / 区间结束须大于开始")
        mask |= (time >= start) & (time < end)
    return mask


def level_value(spec, time, raw):
    if spec.method == "manual":
        value = float(spec.value)
        count = None
    elif spec.method == "mean":
        keep = window_mask(time, [spec.window]) & np.isfinite(raw)
        count = int(keep.sum())
        if count < 2:
            raise ValueError("Mean window needs at least two valid samples / 均值选区至少需要两个有效点")
        value = float(np.mean(raw[keep]))
    else:
        raise ValueError("Unknown level method / 未知取值方法")
    if not np.isfinite(value):
        raise ValueError("Level must be finite / 填写值须为有效数值")
    return value, count


BLEACH_PARAMETERS={'linear':['m','C'],'single':['A','tau','C'],'double':['A1','A2','tau1','tau2','C']}


def fit_curve(time, adjusted, level, channel, mask, cancelled=None):
    from .fit_cache import cached_fit
    return cached_fit(_fit_curve_uncached,time,adjusted,level,channel,mask,cancelled)


def _fit_curve_uncached(time, adjusted, level, channel, mask, cancelled=None):
    """Robust parametric models or an asymmetric penalized smoother in log space."""
    x = time - time[0]
    valid = mask & np.isfinite(adjusted)
    if channel.model == "none":
        return np.full(len(time), level), {"model": "none", "samples": int(valid.sum())}
    if valid.sum() < 20:
        raise ValueError("Fitting needs at least 20 valid selected samples / 拟合选区至少需要20个有效点")
    if channel.model == "pls":
        invalid_nonpositive=int(np.sum(valid & (adjusted<=0)))
        valid &= adjusted>0
        finite = np.flatnonzero(np.isfinite(adjusted) & (adjusted>0))
        if len(finite) < 50:
            raise ValueError("PLS needs at least 50 valid samples / PLS 至少需要50个有效点")
        indices = finite[np.unique(np.linspace(0, len(finite)-1, min(1200, len(finite))).astype(int))]
        gx, gy = x[indices], adjusted[indices]
        if np.any(gy <= 0):
            raise ValueError("PLS log fit requires positive offset-adjusted signal / PLS 对数拟合要求扣Offset后信号为正")
        allowed = valid[indices]
        if allowed.sum() < 20:
            raise ValueError("Too few PLS grid samples in fitting regions / PLS 拟合区间内抽样点不足")
        z = np.log(gy)
        dt = float(np.median(np.diff(gx)))
        if channel.smoothing_s <= 0 or not 5 <= channel.beta <= 12:
            raise ValueError("PLS smoothing must be positive; beta must be 5–12 / PLS 平滑时间须为正，beta须在5–12")
        lam = min(1e14, max(1e-6, (channel.smoothing_s / (2*np.pi*dt))**4))
        d = sparse.diags([1., -2., 1.], [0, 1, 2], shape=(len(z)-2, len(z)), format="csc")
        penalty = lam * (d.T @ d)
        sigma = max(float(np.median(np.abs(np.diff(z)))) / .6745 / np.sqrt(2), 1e-9)
        weights = np.where(allowed, 1., 1e-8)
        baseline = z.copy()
        converged = False
        for iteration in range(100):
            if cancelled and cancelled():raise InterruptedError("Cancelled / 已取消")
            new = spsolve(sparse.diags(weights, format="csc") + penalty, weights*z)
            change = np.max(np.abs(new-baseline))
            baseline = new
            weights = np.maximum(np.exp(-channel.beta*np.maximum(z-baseline, 0)/sigma), 1e-8)
            weights[~allowed] = 1e-8
            if change < 1e-5 * max(float(np.ptp(z)), 1e-9):
                converged = True
                break
        curve = np.interp(x, gx, np.exp(baseline))
        return curve, dict(model="pls", samples=int(valid.sum()), grid_points=len(indices),
                           beta=channel.beta, smoothing_s=channel.smoothing_s, iterations=iteration+1,
                           converged=converged,excluded_nonpositive=invalid_nonpositive)
    selected = np.flatnonzero(valid)
    coarse = selected[np.unique(np.linspace(0, len(selected)-1, min(2500, len(selected))).astype(int))]
    y = adjusted[coarse]
    spread = max(float(np.ptp(y)), abs(level)*.001, 1e-6)
    noise = max(float(np.median(np.abs(np.diff(y)))), spread*1e-4)
    duration = max(float(x[-1]), 1.)
    limit = max(float(np.max(np.abs(y)))*10, spread*10, 1.)
    fixed = channel.fixed_constant
    exponential_cache=[None,None,None]
    def exponentials(p,xx):
        if exponential_cache[0] is xx and exponential_cache[1] is not None and np.array_equal(exponential_cache[1],p):return exponential_cache[2]
        terms=(np.exp(-xx/p[1]),) if channel.model=='single' else (np.exp(-xx/p[2]),np.exp(-xx/p[3]))
        exponential_cache[:]=[xx,np.array(p,copy=True),terms];return terms
    def evaluate(p, xx):
        if cancelled and cancelled():raise InterruptedError("Cancelled / 已取消")
        c = level if fixed else p[-1]
        if channel.model == "linear":
            return c + p[0]*xx
        if channel.model == "single":
            return c + p[0]*exponentials(p,xx)[0]
        e1,e2=exponentials(p,xx)
        return c + p[0]*e1 + p[1]*e2
    def jacobian(p,xx):
        if channel.model=='linear':parts=[xx]
        elif channel.model=='single':
            e=exponentials(p,xx)[0];parts=[e,p[0]*e*xx/p[1]**2]
        else:
            e1,e2=exponentials(p,xx)
            parts=[e1,e2,p[0]*e1*xx/p[2]**2,p[1]*e2*xx/p[3]**2]
        if not fixed:parts.append(np.ones_like(xx))
        return np.column_stack(parts)[:,free]
    amp = float(np.median(y[:max(2, len(y)//20)]) - level)
    tau_lo, tau_hi = max(float(np.median(np.diff(time))), .01), duration*100
    if channel.model == "linear":
        starts = [[float(np.polyfit(x[coarse], y, 1)[0])]]
        low, high = [-limit], [limit]
    elif channel.model == "single":
        starts = [[amp, max(tau_lo*2, duration*f)] for f in (.02, .2, 1., 3.)]
        low, high = [-limit, tau_lo], [limit, tau_hi]
    elif channel.model == "double":
        starts = [[amp*.5, amp*.5, max(tau_lo*2, duration*f), duration*g]
                  for f, g in ((.01,.2),(.03,1.),(.1,3.),(.3,5.))]
        low, high = [-limit,-limit,tau_lo,tau_lo], [limit,limit,tau_hi,tau_hi]
    else:
        raise ValueError("Unknown bleaching model / 未知漂白模型")
    if not fixed:
        starts = [p+[level] for p in starts]
        low += [-limit]; high += [limit]
    names=BLEACH_PARAMETERS[channel.model][:-1] if fixed else BLEACH_PARAMETERS[channel.model]
    held=dict(channel.fixed_parameters)
    if fixed:held.pop('C',None)
    if set(held)-set(names) or any(not np.isfinite(value) for value in held.values()):raise ValueError('Invalid fixed bleaching parameters / 固定漂白参数无效')
    if any(value<=0 for name,value in held.items() if name.startswith('tau')):raise ValueError('Time constants must be positive / 时间常数须为正')
    free=[i for i,name in enumerate(names) if name not in held]
    template=np.array(starts[0],float)
    for i,name in enumerate(names):
        if name in held:template[i]=held[name]
    def expand(values):
        parameters=template.copy();parameters[free]=values;return parameters
    if free:
        lower,upper=np.asarray(low)[free],np.asarray(high)[free]
        coarse_x=x[coarse];fit_x=x[valid];fit_y=adjusted[valid]
        fits=[least_squares(lambda values:evaluate(expand(values),coarse_x)-y,np.clip(np.asarray(start)[free],lower+1e-10,upper-1e-10),bounds=(lower,upper),jac=lambda values:jacobian(expand(values),coarse_x),x_scale='jac',loss='soft_l1',f_scale=noise,max_nfev=1500) for start in starts]
        best=min(fits,key=lambda fit:fit.cost)
        best=least_squares(lambda values:evaluate(expand(values),fit_x)-fit_y,best.x,bounds=(lower,upper),jac=lambda values:jacobian(expand(values),fit_x),x_scale='jac',loss='soft_l1',f_scale=noise,max_nfev=3000)
        parameters=expand(best.x);converged=bool(best.success)
    else:parameters=template;converged=True
    curve = evaluate(parameters, x)
    residual = adjusted[valid]-curve[valid]
    named=dict(zip(names,map(float,parameters)))
    if fixed:named['C']=float(level)
    return curve, dict(model=channel.model, fixed_constant=fixed, parameters=parameters.tolist(),named_parameters=named,fixed_parameters={**held,**({'C':float(level)} if fixed else {})},free_parameters=len(free),
                       samples=int(valid.sum()), converged=converged,
                       rmse=float(np.sqrt(np.mean(residual**2))))


def robust_line(reference, signal, mask, intercept=True):
    valid = mask & np.isfinite(reference) & np.isfinite(signal)
    if valid.sum() < 20 or np.ptp(reference[valid]) <= 1e-12:
        raise ValueError("Motion fit needs 20 valid points and a varying reference / 运动拟合需要20个有效点且参考信号有变化")
    x, y = reference[valid], signal[valid]
    # Centering avoids poor conditioning for bright channels with small relative changes.
    cx = float(np.mean(x)) if intercept else 0.
    cy = float(np.mean(y)) if intercept else 0.
    design = np.column_stack((x-cx, np.ones(len(x)))) if intercept else (x-cx)[:,None]
    start = np.linalg.lstsq(design, y-cy, rcond=None)[0]
    scale = max(float(np.median(np.abs(np.diff(y)))), float(np.std(y))*1e-4, 1e-12)
    fit = least_squares(lambda p: design@p-(y-cy), start, loss="soft_l1", f_scale=scale)
    slope = float(fit.x[0])
    return slope, (float(fit.x[1])+cy-slope*cx if intercept else 0.), int(valid.sum())


def normalize(values, time, window, zscore=False):
    mask = window_mask(time, [window]) & np.isfinite(values)
    if mask.sum() < 2:
        raise ValueError("F0 window needs at least two valid points / F0区间至少需要两个有效点")
    f0 = float(np.mean(values[mask]))
    if not np.isfinite(f0) or f0 <= 1e-12:
        raise ValueError("F0 must be positive / F0须为正")
    dff = (values-f0)/f0
    sd = float(np.std(dff[mask], ddof=1))
    z = None
    if zscore:
        if sd <= 1e-12 or not np.isfinite(sd):
            raise ValueError("Baseline ΔF/F standard deviation is zero / 基线ΔF/F标准差为零")
        z = dff/sd
    return dff, z, dict(f0=f0, baseline_dff_sd=sd, samples=int(mask.sum()), window=list(window))


def process(frame, config, progress=None, cancelled=None, stage="all", previous=None, selected_channels=None, normalize_result=True):
    if stage not in ("all","bleach","motion"):raise ValueError("Unknown pretreatment stage")
    config=copy.deepcopy(config)
    time, events = arrays(frame, config)
    channels = processing_channels(config)
    selected=None if selected_channels is None else set(selected_channels)
    if not channels:
        raise ValueError("Select channels to process / 请选择处理通道")
    if len({c.name for c in channels}) != len(channels):
        raise ValueError("Duplicate channels / 通道重复")
    if config.exclude_before < 0 or config.exclude_after < 0:
        raise ValueError("Event exclusion durations must be nonnegative / 事件排除时长须非负")
    keep_motion = np.ones(len(time), bool)
    if (config.motion_exclude or config.bleach_exclude) and config.exclude_before+config.exclude_after>0:
        windows = [[e["time"]-config.exclude_before,e["time"]+config.exclude_after] for e in detect_events(time,events) if config.excluded_events is None or e["index"]+1 in config.excluded_events]
        if windows:
            keep_motion &= ~window_mask(time, windows)
    output = pd.DataFrame({"Time(s)": time, "Events": np.asarray(events)})
    if getattr(events,"records",None) is not None:
        event_column="Events_RWD" if "Events_RWD" in frame else config.event_col
        if event_column in frame:output["Events_RWD"]=frame[event_column].fillna("").astype(str).to_numpy()
        if 'event_overrides' in frame.attrs:
            output.attrs.update(event_overrides=copy.deepcopy(frame.attrs['event_overrides']),event_time_column='Time(s)',event_time_factor=1.)
        output.attrs["rwd_onset_rows"]=[e["row"] for e in events.records]
        output.attrs["rwd_event_labels"]={str(e["code"]):e.get("label",str(e["code"])) for e in events.records}
    details, signals, notices = {}, {}, []
    channel_errors={}
    if selected is not None and previous is not None:
        cached,info=previous
        output=cached.copy();details=copy.deepcopy(info['channels']);notices=list(info.get('warnings',[]))
        signals={c.name:output[c.name+' | bleach'].to_numpy(float) for c in channels if c.name+' | bleach' in output}
    if stage=="motion":
        if previous is None:raise ValueError("Confirm bleaching correction first / 请先确认漂白矫正")
        cached,info=previous
        current_signature=bleach_signature(config);cached_signature=bleach_signature(config_from_dict(info['config']))
        if selected is not None:
            required=set(selected)
            for c in channels:
                if c.name in selected:
                    if c.motion!='none':required.add(c.reference)
                    if c.derived_from:required.update((c.derived_from,c.derived_reference))
            for signature in (current_signature,cached_signature):signature['channels']=[c for c in signature['channels'] if c['name'] in required]
        if current_signature!=cached_signature:
            raise ValueError("Bleaching settings changed; confirm bleaching again / 漂白参数已变化，请重新确认")
        output=cached.copy();details=copy.deepcopy(info["channels"]);notices=list(info["warnings"])
        for name,info_channel in details.items():
            if selected is None or name in selected:info_channel.pop("normalization",None);info_channel.pop("motion",None)
        if selected is not None:
            stale=[col for col in output if any(col.startswith(name+' | ') or col.startswith(name+' / ') for name in selected) and col.endswith((' | processed',' | dF_F0',' | dR_R0',' | zscore'))]
            output=output.drop(columns=stale)
        signals={c.name:output[c.name+" | bleach"].to_numpy(float) for c in channels if c.name+" | bleach" in output}
    else:
        pending={};pool=None
        independent=[c for c in channels if not c.derived_from and c.model!='none' and (selected is None or c.name in selected)]
        if len(independent)>1 and len(time)>=10000:
            from concurrent.futures import ThreadPoolExecutor
            import os
            memory_workers=max(1,(512*1024**2)//max(1,len(time)*8*20))
            pool=ThreadPoolExecutor(max_workers=min(4,len(independent),os.cpu_count() or 1,memory_workers))
            def independent_fit(channel):
                if cancelled and cancelled():raise InterruptedError('Cancelled')
                raw=pd.to_numeric(frame[channel.name],errors='coerce').to_numpy(float)
                offset,_=level_value(channel.offset,time,raw);baseline,_=level_value(channel.baseline,time,raw)
                scale=baseline-offset
                if scale<=0:raise ValueError(channel.name+': Fitting Baseline must exceed Offset / Fitting Baseline须大于Offset')
                mask=window_mask(time,channel.fit_regions) if channel.fit_regions else np.ones(len(time),bool)
                if config.bleach_exclude:mask &= keep_motion
                return fit_curve(time,raw-offset,scale,channel,mask,cancelled=cancelled)
            pending={c.name:pool.submit(independent_fit,c) for c in independent}
        try:
            for i, channel in enumerate(channels):
                if selected is not None and channel.name not in selected:continue
                if cancelled and cancelled():
                    raise InterruptedError("Cancelled / 已取消")
                if progress:
                    progress(i, len(channels)*2, channel.name)
                try:
                    if channel.derived_from and (channel.derived_from not in signals or channel.derived_reference not in signals):
                        raise ValueError(channel.name+": Run source bleaching correction first / 请先执行Ratio来源通道的漂白矫正")
                    raw = ratio_values(signals[channel.derived_from],signals[channel.derived_reference],channel.name) if channel.derived_from else pd.to_numeric(frame[channel.name], errors="coerce").to_numpy(float)
                    offset, no = level_value(channel.offset, time, raw)
                    baseline, nb = level_value(channel.baseline, time, raw)
                    scale = baseline-offset
                    if scale <= 0:
                        raise ValueError(f"{channel.name}: Fitting Baseline must exceed Offset / Fitting Baseline须大于Offset")
                    adjusted = raw-offset
                    mask = window_mask(time, channel.fit_regions) if channel.fit_regions else np.ones(len(time), bool)
                    if config.bleach_exclude:
                        mask &= keep_motion
                    curve, fit = pending.pop(channel.name).result() if channel.name in pending else fit_curve(time, adjusted, scale, channel, mask,cancelled=cancelled)
                    if channel.model != "none" and np.any(np.isfinite(curve) & (curve <= 0)):
                        raise ValueError(f"{channel.name}: fitted bleaching curve is not positive / 漂白拟合曲线非正，请调整区间或参数")
                    if channel.model == "none":
                        corrected = adjusted.copy()
                    elif channel.form == "additive":
                        corrected = scale + adjusted-curve
                    elif channel.form == "multiplicative":
                        if np.any(np.isfinite(curve) & (curve <= max(1e-12,scale*1e-9))):
                            raise ValueError(f"{channel.name}: fitted baseline is near zero / 漂白拟合接近零")
                        corrected = scale*adjusted/curve
                    else:
                        raise ValueError("Unknown correction form / 未知漂白矫正方式")
                    corrected[~np.isfinite(raw)] = np.nan
                    if fit.get("converged") is False:
                        notices.append(f"{channel.name}: fit did not converge / 拟合未收敛")
                    signals[channel.name] = corrected
                    details[channel.name] = dict(offset=offset, offset_samples=no, fitting_baseline=baseline,
                                                 fitting_baseline_samples=nb, scale=scale, fit=fit)
                    output[f"{channel.name} | raw"] = raw
                    output[f"{channel.name} | offset"] = adjusted
                    output[f"{channel.name} | fit"] = curve
                    output[f"{channel.name} | bleach"] = corrected
                except ValueError as exc:
                    if stage!='bleach':raise
                    channel_errors[channel.name]=str(exc)
                    notices.append(f"{channel.name}: {exc}")
                    signals.pop(channel.name,None);details.pop(channel.name,None)
                    output=output.drop(columns=[col for col in output if col.startswith(channel.name+' | ')])
        finally:
            if pool is not None:pool.shutdown(wait=True,cancel_futures=True)
    if stage=="bleach":
        return output,dict(stage="bleach",config=asdict(config),channels=details,warnings=notices,channel_errors=channel_errors,
            rwd_events=detect_events(time,events) if getattr(events,"records",None) is not None else [])
    # A separate Ratio is first materialized only after the Motion/Ratio step is confirmed.
    for parent in list(channels):
        if selected is not None and parent.name not in selected:continue
        if not parent.enabled or parent.motion!="ratio" or parent.ratio_output!="channel":continue
        ratio_name=parent.ratio_channel_name.strip() or ratio_channel_name(parent.name)
        parent.ratio_channel_name=ratio_name
        existing=next((c for c in config.channels if c.name==ratio_name),None)
        if existing:
            if existing.derived_from!=parent.name or existing.derived_reference!=parent.reference:
                raise ValueError(ratio_name+": channel name already exists / 通道名称已存在，请修改Ratio名称")
            if selected is not None:selected.add(ratio_name)
            if ratio_name in signals:continue
        reference=next((c for c in channels if c.name==parent.reference),None)
        if reference is None or reference.region.casefold()!=parent.region.casefold():
            raise ValueError(parent.name+": select a reference in the same region / 请选择同脑区参考通道")
        if parent.name not in signals or parent.reference not in signals:
            raise ValueError(parent.name+": Run signal and reference bleaching correction first / 请先执行信号及参考通道的漂白矫正")
        raw=ratio_values(signals[parent.name],signals[parent.reference],ratio_name)
        # Creating a Ratio is a step-3 operation and must not read step-4 F0.
        # This level only initializes the optional, disabled-by-default bleach model.
        finite=raw[np.isfinite(raw)];count=int(len(finite))
        baseline=float(np.mean(finite))
        if baseline<=0:baseline=1.
        derived=Channel(ratio_name,parent.region,model="none",baseline=Level("manual",baseline),
            levels_confirmed=True,derived_from=parent.name,derived_reference=parent.reference)
        if existing is None:config.channels.append(derived);channels.append(derived)
        signals[ratio_name]=raw.copy()
        if selected is not None:selected.add(ratio_name)
        for suffix,values in (("raw",raw),("offset",raw),("fit",np.full(len(raw),baseline)),("bleach",raw)):
            output[ratio_name+" | "+suffix]=values
        invalid=int(np.sum(np.isfinite(signals[parent.reference]) & (signals[parent.reference]<=1e-12)))
        if invalid:notices.append(f"{ratio_name}: {invalid} nonpositive reference samples marked missing / 非正参考点标为缺失")
        details[ratio_name]=dict(invalid_reference_samples=invalid,offset=0.,offset_samples=0,fitting_baseline=baseline,fitting_baseline_samples=count,
            scale=baseline,fit=dict(model="none"),derived_from=parent.name,derived_reference=parent.reference)
    for i, channel in enumerate(channels):
        if not channel.enabled:continue
        if selected is not None and channel.name not in selected:continue
        if channel.name not in signals:raise ValueError(channel.name+": Run bleaching correction first / 请先执行该通道的漂白矫正")
        if channel.motion!='none' and channel.reference not in signals:raise ValueError(channel.reference+": Run reference bleaching correction first / 请先执行参考通道的漂白矫正")
        if cancelled and cancelled():
            raise InterruptedError("Cancelled / 已取消")
        if progress:
            progress(len(channels)+i, len(channels)*2, channel.name)
        values = signals[channel.name].copy()
        name = channel.name
        motion = dict(mode=channel.motion)
        if channel.motion != "none":
            reference_config = next((c for c in channels if c.name == channel.reference), None)
            if reference_config is None or channel.reference == channel.name:
                raise ValueError(f"{name}: select an enabled, distinct reference / 请选择已启用的独立参考通道")
            if reference_config.region.strip().casefold() != channel.region.strip().casefold():
                raise ValueError(f"{name}: reference must be in the same brain region / 参考通道须在同一脑区")
            reference = signals[channel.reference]
            motion["reference"] = channel.reference
            if channel.motion == "ratio":
                invalid=int(np.sum(np.isfinite(reference) & (reference<=1e-12)))
                motion['invalid_reference_samples']=invalid
                if invalid:notices.append(f"{name}: {invalid} nonpositive Ratio reference samples marked missing / 非正Ratio参考点标为缺失")
                if channel.ratio_output=="channel":
                    motion["output"]="separate_channel";motion["derived_channel"]=channel.ratio_channel_name.strip() or ratio_channel_name(channel.name)
                else:
                    values = ratio_values(values,reference,channel.name)
                    name = f"{channel.name} / {channel.reference} | Ratio"
            elif channel.motion == "robust":
                mask = keep_motion if config.motion_exclude else np.ones(len(time), bool)
                a,b,n = robust_line(reference, values, mask)
                values = values-(a*reference+b)+details[channel.name]["scale"]
                motion.update(slope=a, intercept=b, samples=n)
                name += " | motion"
            elif channel.motion == "difference":
                w = channel.weight
                if w is None:
                    mask = keep_motion if config.motion_exclude else np.ones(len(time), bool)
                    pscale, rscale = details[channel.name]["scale"], details[channel.reference]["scale"]
                    a,_,n = robust_line(reference/rscale-1, values/pscale-1, mask, False)
                    w = a*pscale/rscale
                    motion["samples"] = n
                values = values-w*(reference-details[channel.reference]["scale"])
                motion["weight"] = w
                name += " | difference"
            else:
                raise ValueError("Unknown motion method / 未知运动矫正方式")
        output[name+" | processed"] = values
        details[channel.name]["motion"] = motion
        if normalize_result and (config.normalize or config.zscore):
            dff,_,norm = normalize(values, time, config.f0_window, False)
            z = None
            if config.zscore:
                if norm["baseline_dff_sd"] > 1e-12 and np.isfinite(norm["baseline_dff_sd"]):
                    z = dff/norm["baseline_dff_sd"]
                else:
                    notices.append(f"{name}: baseline SD is zero; Z-score omitted / 基线标准差为零，未计算Z-score")
            metric = "dR_R0" if channel.derived_from or (channel.motion == "ratio" and channel.ratio_output!="channel") else "dF_F0"
            if config.normalize:
                output[name+" | "+metric] = dff
            if z is not None:
                output[name+" | zscore"] = z
            details[channel.name]["normalization"] = norm
    if not config.event_col and config.motion_exclude:
        notices.append("No Events selected; motion fitting uses all finite points / 未选择Events，运动拟合使用全部有效点")
    return output, dict(stage="motion" if normalize_result else "motion_only",rwd_events=detect_events(time,events) if getattr(events,"records",None) is not None else [], config=asdict(config), channels=details, warnings=notices,
                        definitions=dict(dff="(processed - mean_baseline) / mean_baseline, fraction",
                                         zscore="ΔF/F0 or ΔR/R0 divided by its baseline sample SD (ddof=1)",
                                         windows="seconds; start inclusive, end exclusive",
                                         level_mean="mean of raw fluorescence before offset subtraction"))


def calculate_normalized(output, config, details, selected_channels=None):
    """Calculate normalized metrics from cached motion outputs, without refitting."""
    output=output.copy();details=copy.deepcopy(details)
    selected={c.name for c in config.channels if c.enabled} if selected_channels is None else set(selected_channels)
    time=output['Time(s)'].to_numpy(float)
    for channel in config.channels:
        if channel.name not in selected:continue
        prefix=channel.name
        columns=[c for c in output if (c.startswith(prefix+' | ') or c.startswith(prefix+' / ')) and c.endswith(' | processed')]
        if not columns:raise ValueError(prefix+': Run Motion / Ratio first / 请先执行运动矫正／Ratio')
        for col in columns:
            name=col[:-len(' | processed')]
            output=output.drop(columns=[c for c in output if c.startswith(name+' | ') and c.endswith((' | dF_F0',' | dR_R0',' | zscore'))])
            try:dff,_,norm=normalize(output[col].to_numpy(float),time,config.f0_window,False)
            except ValueError as exc:raise ValueError(f'{channel.name}: {exc}') from exc
            metric='dR_R0' if channel.derived_from or (channel.motion=='ratio' and channel.ratio_output!='channel') else 'dF_F0'
            if config.normalize:output[name+' | '+metric]=dff
            if config.zscore:
                sd=norm['baseline_dff_sd']
                if np.isfinite(sd) and sd>1e-12:output[name+' | zscore']=dff/sd
                else:details.setdefault('warnings',[]).append(name+': baseline SD is zero; Z-score omitted / 基线标准差为零，未计算Z-score')
            details['channels'][channel.name]['normalization']=norm
    details.update(config=asdict(config),stage='motion')
    return output,details


def export_results(results, folder, unit="s", stages=True, save_csv=True, save_records=True, metrics=None, channels=None, file_information=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    for i,(path, output, details) in enumerate(results, 1):
        if metrics is not None or channels is not None:
            from .pretreat_export import select_export
            table,details=select_export(output,details,metrics,channels)
            if stages:
                from .pretreat_export import ordered_channels
                order=channels if channels is not None else ordered_channels(config_from_dict(details['config']))
                columns=[c for c in table if c in ('Time(s)','Events','Events_RWD')]
                for name in order:
                    columns += [c for c in output if (c.startswith(name+' | ') or c.startswith(name+' / ')) and (c in table or c.endswith((' | raw',' | offset',' | fit',' | bleach')))]
                table=output[list(dict.fromkeys(columns))].copy()
        else:table=output.copy()
        if not stages:
            table = table[[c for c in table if c in ("Time(s)","Events","Events_RWD") or c.endswith((" | processed"," | dF_F0"," | dR_R0"," | zscore"))]]
        from .pretreat_export import quality_summary
        # Export normalized results under the original channel name, even when
        # a previously processed recording was imported for another analysis.
        if 'event_overrides' in table.attrs and 'Events_RWD' in table:
            # Original encoded strings may still contain deleted markers. The updated
            # numeric Events column and event companion table are authoritative.
            table=table.drop(columns=['Events_RWD'])
        renames={c:c.replace(' | processed','') for c in table
                 if c.endswith((' | dF_F0',' | dR_R0',' | zscore'))}
        if len(set(renames.get(c,c) for c in table)) != len(table.columns):
            raise ValueError('Duplicate normalized channel names after removing processed suffix')
        table.rename(columns=renames,inplace=True)
        if renames:
            details=copy.deepcopy(details)
            for entry in details.get('export_selection',[]):
                entry['column']=renames.get(entry['column'],entry['column'])
        export_quality=quality_summary(table)
        factor = {"ms":.001,"s":1.,"min":60.,"h":3600.}[unit]
        table["Time(s)"] /= factor
        table.rename(columns={"Time(s)":f"Time({unit})"}, inplace=True)
        stem = f"{i:02d}_{safe_name(Path(path).stem)}"
        if save_csv:
            table.to_csv(folder/(stem+"_pretreat.csv"),index=False,encoding="utf-8-sig")
            if metrics is not None or channels is not None or 'event_overrides' in table.attrs:
                from .pretreat_export import quality_summary
                manifest=dict(format='fiberstudio-processed',version=1,time_unit=unit,columns=list(table),
                    selection=details.get('export_selection',[]),quality=export_quality,
                    source=str(path),rwd_events=details.get('rwd_events',[]),parameters_raw=details.get('import_info',{}).get('parameters_raw'))
                if 'event_overrides' in table.attrs:
                    manifest['event_overrides']=table.attrs['event_overrides']
                    events_table=pd.DataFrame([dict(Name=e.get('label',''),Code=e['code'],Onset_s=e['time'],Offset_s=e.get('end_time'),Duration_s=e.get('duration_s'),Remark='New event' if e.get('created') else '') for e in table.attrs['event_overrides']])
                    events_table.to_csv(folder/(stem+'_events.csv'),index=False,encoding='utf-8-sig')
                if file_information and str(path) in file_information:
                    manifest['file_identity']={key:file_information[str(path)].get(key,'') for key in ('animal','session','condition')}
                    manifest['file_identity']['source']=str(path)
                (folder/(stem+"_pretreat.manifest.json")).write_text(json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
        if save_records:
            (folder/(stem+"_pretreat.json")).write_text(json.dumps(details,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")


def bleach_signature(config):
    channels=[]
    for channel in config.channels:
        values=asdict(channel)
        for level in ("offset","baseline"):
            if values[level]["method"]=="mean":values[level].pop("value",None)
        for key in ("motion","reference","weight","region","levels_confirmed","ratio_output","ratio_channel_name"):values.pop(key,None)
        channels.append(values)
    return dict(path=config.path,time_col=config.time_col,event_col=config.event_col,unit=config.unit,sheet=config.sheet,
        channels=channels,bleach_exclude=config.bleach_exclude,
        exclusion=(config.exclude_before,config.exclude_after,config.excluded_events) if config.bleach_exclude else None)


def apply_channel_intervals(frame,config,key,source_name,target_names,*,external=None):
    """Copy times, never calibration values; validate all targets before committing."""
    if key not in ("offset","baseline","fit"):raise ValueError("Unknown interval kind")
    names=set(target_names) if external is not None else set(target_names)-{source_name}
    available={c.name:c for c in config.channels}
    if (external is None and source_name not in available) or not names or not names.issubset(available):
        raise ValueError("Choose source and target channels / 请选择来源和目标通道")
    source=external if external is not None else available[source_name]
    if key!="fit" and getattr(source,key).method!="mean":
        raise ValueError("Source channel has no mean interval; select one first / 来源通道未设置均值区间，请先拖选或填写")
    time,_=arrays(frame,config);prepared=copy.deepcopy(config.channels)
    if key=="fit" and external is not None:
        for interval in source.fit_regions:
            if not window_mask(time,[interval]).any():
                raise ValueError("No samples in fit interval / 拟合区间内没有采样点")
    for target in prepared:
        if target.name not in names:continue
        if key=="fit":target.fit_regions=copy.deepcopy(source.fit_regions)
        else:
            spec=Level("mean",0.,list(getattr(source,key).window))
            raw=pd.to_numeric(frame[target.name],errors="coerce").to_numpy(float)
            spec.value,_=level_value(spec,time,raw);setattr(target,key,spec)
            off,_=level_value(target.offset,time,raw);base,_=level_value(target.baseline,time,raw)
            if base<=off:raise ValueError(target.name+": Baseline must exceed Offset / Baseline须大于Offset")
            target.levels_confirmed=False
    config.channels=prepared
    return [c.name for c in prepared if c.name in names]


def ratio_channel_name(source_name):
    match=re.match(r"(CH\d+)[-_ ]",source_name,re.I)
    if match:return match[1]+"-Ratio"
    return re.sub(r"(?<!\d)(470|475|488)(?!\d)","Ratio",source_name,count=1) if re.search(r"(?<!\d)(470|475|488)(?!\d)",source_name) else source_name+"-Ratio"


def ratio_values(signal,reference,name):
    good=np.isfinite(reference)&(reference>1e-12)&np.isfinite(signal)
    if not good.any():raise ValueError(name+": no positive finite Ratio reference samples / Ratio参考没有有效正值")
    return np.divide(signal,reference,out=np.full(len(signal),np.nan),where=good)


def processing_channels(config):
    available={c.name:c for c in config.channels};ordered=[];done=set();visiting=set()
    def include(name):
        if name in done:return
        if name not in available or name in visiting:raise ValueError("Missing or cyclic Ratio source / Ratio来源缺失或循环")
        visiting.add(name);channel=available[name]
        if channel.derived_from:
            include(channel.derived_from);include(channel.derived_reference)
            if available[channel.derived_from].region.casefold()!=available[channel.derived_reference].region.casefold():
                raise ValueError("Ratio sources must be in the same brain region / Ratio来源必须在同一脑区")
        visiting.remove(name);done.add(name);ordered.append(channel)
    for channel in config.channels:
        if channel.enabled:include(channel.name)
    return ordered
