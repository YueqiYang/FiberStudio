from __future__ import annotations

from dataclasses import dataclass, asdict, field, replace
from pathlib import Path
import json
import csv
import re

import numpy as np
import pandas as pd
from . import __version__


@dataclass
class Settings:
    mode: str = "trials"
    input_kind: str = "raw"
    time_unit: str = "s"
    baseline_mode: str = "trial"
    baseline_start: float = -30.0
    baseline_end: float = 0.0
    window_start: float = -30.0
    window_end: float = 300.0
    step: float = 0.1
    event_codes: str = "all"
    calculate_z: bool = False
    coverage: str = "available"
    gap_factor: float = 5.0
    trial_batch: bool = False


@dataclass
class Source:
    path: str
    frame: pd.DataFrame
    time_col: str
    event_col: str
    signals: list[str]
    sheet: str | None = None
    selected_events: list[int] | None = None
    included: bool = True
    animal: str = ""
    import_options: dict = field(default_factory=dict)

    def manifest(self):
        return {k: getattr(self, k) for k in (
            "path", "time_col", "event_col", "signals", "sheet",
            "selected_events", "included", "animal", "import_options")}


@dataclass
class ChannelResult:
    name: str
    metric: str
    time: np.ndarray
    matrix: np.ndarray
    labels: list[str]
    metadata: list[dict]
    mean: np.ndarray
    sem: np.ndarray
    sd: np.ndarray
    n: np.ndarray
    source_label: str = ''

    @property
    def display_name(self):return self.source_label+' · '+self.name if self.source_label else self.name


@dataclass
class Analysis:
    settings: Settings
    channels: dict[str, ChannelResult]
    warnings: list[str]
    sources: list[dict]


def _rwd_header(columns):
    columns = [str(c).strip() for c in columns]
    return (len(columns) >= 3 and columns[0].casefold() in ("timestamp", "time stamp")
            and columns[1].casefold() == "events"
            and any(re.fullmatch(r"CH\d+[-_ ]\d{3}", c, re.I) for c in columns[2:]))


def _rwd_metadata(text):
    text = str(text).replace('""', '"')
    return all(re.search('"' + key + r'"\s*:', text, re.I) for key in ("Light", "Channels"))


def rwd_channel_colors(metadata):
    """RWD uses semicolons as JSON separators; leave quoted ROI strings intact."""
    if not metadata:return {}
    text=str(metadata).strip()
    if text.startswith('"') and text.endswith('"'):text=text[1:-1].replace('""','"')
    converted=[];quoted=False;escape=False
    for char in text:
        if char=='"' and not escape:quoted=not quoted
        converted.append(',' if char==';' and not quoted else char)
        escape=(char=='\\' and not escape)
    try:channels=json.loads(''.join(converted)).get('Channels',[])
    except (ValueError,AttributeError):return {}
    colors={}
    for channel in channels:
        if not isinstance(channel,dict):continue
        name=str(channel.get('Name','')).casefold()
        color=channel.get('ChanelColor',channel.get('ChannelColor',''))
        if isinstance(color,str) and re.fullmatch(r'#[0-9a-fA-F]{8}',color):
            if color[1:3]=='00':continue  # Unassigned/transparent: retain readable default.
            color='#'+color[3:]
        if re.fullmatch(r'ch\d+',name) and isinstance(color,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',color):colors[name]=color
    return colors


def preview_color(frame,signal):
    # Signal naming takes precedence over legacy RWD color preferences.
    if 'ratio' in str(signal).casefold():return '#000000'
    for number in re.findall(r'(?<!\d)\d{3}(?!\d)',str(signal)):
        wavelength=int(number)
        for low,high,color in ((400,410,'#1c4bb0'),(470,490,'#248d45'),
                               (560,570,'#c6162d'),(640,650,'#8746b5'),
                               (700,710,'#8b1e32')):
            if low<=wavelength<=high:return color
    return None


def rwd_directory_identity(path):
    name = Path(path).resolve().parent.parent.name.strip()
    parts = re.split(r"[\s_-]+", name, maxsplit=1)
    return dict(animal=parts[0], session=parts[1] if len(parts)>1 else "")


def read_table(path, sheet=None, min_columns=3, options=None, nrows=None):
    path = Path(path)
    options = options or {}
    metadata = None
    header_row = 0
    def skip_rows(h):
        start = int(options.get("data_start_row",h+1))
        if start <= h:raise ValueError("Data must start after header / 数据起始行须在表头之后")
        return lambda i:i<h or h<i<start
    if path.suffix.lower() == ".xlsx":
        selected_sheet = sheet if sheet is not None else 0
        preview = pd.read_excel(path, sheet_name=selected_sheet, header=None, nrows=2, engine="openpyxl")
        if len(preview) >= 2 and _rwd_metadata(preview.iloc[0,0]) and _rwd_header(preview.iloc[1].dropna()):
            header_row = 1
            metadata = str(preview.iloc[0,0])
        header_row = int(options.get("header_row",header_row))
        df = pd.read_excel(path, sheet_name=selected_sheet, skiprows=skip_rows(header_row), header=0, nrows=nrows, engine="openpyxl")
    else:
        errors = []
        for encoding in ("utf-8-sig", "gb18030", "utf-16"):
            try:
                with path.open(encoding=encoding, newline="") as stream:
                    first, second = stream.readline(), stream.readline()
                skip = 0
                separator = None
                if _rwd_metadata(first):
                    for delimiter in (",", "\t", ";"):
                        if _rwd_header(next(csv.reader([second], delimiter=delimiter))):
                            skip, separator = 1, delimiter
                            break
                header_row = int(options.get("header_row",skip))
                separator = options.get("delimiter") or separator
                skip_rows(header_row)  # Validate the requested data start.
                start=int(options.get("data_start_row",header_row+1))-header_row
                with path.open(encoding=encoding,newline="") as stream:
                    for _ in range(header_row):next(stream)
                    df = pd.read_csv(stream, sep=separator, skiprows=lambda i:0<i<start, header=0, nrows=nrows, engine="python")
                if skip:
                    metadata = first.rstrip("\r\n")
                break
            except (UnicodeError, pd.errors.ParserError, ValueError, csv.Error, StopIteration) as exc:
                errors.append(str(exc))
        else:
            raise ValueError("Cannot read text file: " + " | ".join(errors))
    df = df.dropna(how="all").reset_index(drop=True)
    df.columns = [str(c).strip() for c in df.columns]
    # Instrument exports can end with an empty delimiter/header field.
    # Keep named signals, including genuinely missing signal data.
    placeholder = [not c or c.casefold() == "nan" or c.startswith("Unnamed:") for c in df.columns]
    keep = [not (empty_name and (df.iloc[:, i].isna() | df.iloc[:, i].astype(str).str.strip().eq("")).all())
            for i, empty_name in enumerate(placeholder)]
    df = df.iloc[:, keep]
    if df.empty or len(df.columns) < min_columns:
        raise ValueError(f"At least {min_columns} columns and 1 data row are required / 至少需要{min_columns}列和一行数据")
    if len(set(df.columns)) != len(df.columns):
        raise ValueError("Duplicate column names / 列名重复")
    if _rwd_header(df.columns):
        event_col = df.columns[1]
        blanks = df[event_col].isna() | df[event_col].astype(str).str.strip().eq("")
        df.loc[blanks, event_col] = 0
        df.attrs["import_info"] = dict(format="RWD", time_unit="ms", header_row=header_row+1,
                                      parameters_raw=metadata, channel_colors=rwd_channel_colors(metadata), blank_events_as_zero=int(blanks.sum()))
    from .inper import is_inper,convert_inper
    if options.get('preset')=='inper' or (not options.get('preset') and is_inper(df)):
        df=convert_inper(df);options=dict(options,preset='inper')
    df.attrs["read_options"] = dict(header_row=header_row,data_start_row=int(options.get("data_start_row",header_row+1)),delimiter=options.get("delimiter"))
    if options.get("preset"):df.attrs["read_options"]["preset"]=options["preset"]
    if "rwd_directory_identity" in options:
        df.attrs["read_options"]["rwd_directory_identity"]=bool(options["rwd_directory_identity"])
    if options.get("rwd_directory_identity") and df.attrs.get("import_info",{}).get("format")=="RWD":
        df.attrs["file_identity"]=rwd_directory_identity(path)
    if "use_rwd_colors" in options:df.attrs["read_options"]["use_rwd_colors"]=bool(options["use_rwd_colors"])
    sidecar=path.with_suffix('.manifest.json')
    if sidecar.is_file():
        metadata=json.loads(sidecar.read_text(encoding='utf-8'))
        if metadata.get('format')=='fiberstudio-processed':
            df.attrs.setdefault('import_info',{}).update(format='FiberStudioProcessed',time_unit=metadata['time_unit'],parameters_raw=metadata.get('parameters_raw'))
            if 'event_overrides' in metadata:
                df.attrs.update(event_overrides=metadata['event_overrides'],event_time_column=next(c for c in df if c.startswith('Time(')),event_time_factor={'ms':.001,'s':1.,'min':60.,'h':3600.}[metadata['time_unit']])
            if metadata.get('file_identity'):df.attrs['file_identity']=dict(metadata['file_identity'])
    return df


def guess_columns(df):
    cols = list(df.columns)
    time = next((c for c in cols if re.search(r"time|时间", c, re.I)), cols[0])
    event = next((c for c in cols if re.search(r"event|marker|ttl|事件|打标", c, re.I)), cols[-1])
    if event == time:
        event = next(c for c in reversed(cols) if c != time)
    if df.attrs.get("import_info",{}).get("format")=="Inper":event="Events"
    excluded=set(df.attrs.get("import_info",{}).get("marker_columns",[]))
    signals = [c for c in cols if c not in excluded and c not in (time, event,"Events_RWD","Time_Inper") and pd.to_numeric(df[c], errors="coerce").notna().any()]
    return time, event, signals


def parse_codes(text):
    if text.strip().lower() in ("", "all", "全部"):
        return None
    codes = {int(x.strip()) for x in text.replace("，", ",").split(",")}
    if any(c <= 0 for c in codes):
        raise ValueError("Event codes must be positive integers / 事件编码必须是正整数")
    return codes


def parse_marker_selection(text, total):
    """Parse one-based marker numbers and inclusive ranges; never silently clip."""
    text = text.strip().replace("，", ",")
    if text.lower() in ("all", "全部"):
        return list(range(total))
    if not text:
        return []
    selected = set()
    for part in text.split(","):
        part = part.strip()
        match = re.fullmatch(r"(\d+)\s*(?:-\s*(\d+))?", part)
        if not match:
            raise ValueError(f"Invalid marker selection / 无效 Marker 选择: {part}")
        start = int(match[1])
        end = int(match[2] or match[1])
        if not (1 <= start <= end <= total):
            raise ValueError(f"Marker range must be within 1–{total} / Marker 编号须在 1–{total} 内: {part}")
        selected.update(range(start - 1, end))
    return sorted(selected)


def get_arrays(source, unit="s"):
    if source.time_col == source.event_col:
        raise ValueError("Time and Events must differ / 时间和事件不能是同一列")
    factor = {"ms": .001, "s": 1., "min": 60., "h": 3600.}[unit]
    time = pd.to_numeric(source.frame[source.time_col], errors="coerce").to_numpy(dtype=float) * factor
    if len(time) < 2 or not np.isfinite(time).all() or np.any(np.diff(time) <= 0):
        raise ValueError("Time must be finite and strictly increasing / 时间需为有效、严格递增的数值")
    from .rwd_events import event_values
    return time, event_values(source.frame,source.event_col)


def detect_events(time, events):
    """One onset per contiguous nonzero code run; a code change is a new onset."""
    if getattr(events,"records",None) is not None:
        return [dict(e,index=i,time=float(e.get("time",time[e["row"]])),end_time=e.get("end_time",float(time[e["end_row"]]) if "end_row" in e else None),duration_s=e.get("duration_s",float(time[e["end_row"]]-time[e["row"]]) if "end_row" in e else None)) for i,e in enumerate(events.records)]
    previous = np.r_[0, events[:-1]]
    idx = np.flatnonzero((events != 0) & (events != previous))
    return [{"index": i, "row": int(row), "time": float(time[row]), "code": int(events[row])}
            for i, row in enumerate(idx)]


def interpolate(target, time, values, max_gap):
    """Interpolate adjacent valid samples only, with no extrapolation or gap bridging."""
    pos = np.searchsorted(time, target, side="left")
    out = np.full(target.shape, np.nan)
    exact_pos = np.minimum(pos, len(time) - 1)
    exact = (pos < len(time)) & np.isclose(time[exact_pos], target, rtol=0, atol=1e-9)
    out[exact] = values[exact_pos[exact]]
    inside = (~exact) & (pos > 0) & (pos < len(time))
    j = np.flatnonzero(inside)
    right = pos[j]
    left = right - 1
    gaps = time[right] - time[left]
    valid = np.isfinite(values[left]) & np.isfinite(values[right]) & (gaps <= max_gap)
    j, left, right, gaps = j[valid], left[valid], right[valid], gaps[valid]
    out[j] = values[left] + (target[j] - time[left]) / gaps * (values[right] - values[left])
    return out


def summarize(matrix):
    n = np.isfinite(matrix).sum(axis=0)
    mean = np.divide(np.nansum(matrix, axis=0), n, out=np.full(n.shape, np.nan), where=n > 0)
    delta = np.where(np.isfinite(matrix), matrix - mean, 0.)
    variance = np.divide(np.sum(delta ** 2, axis=0), n - 1,
                         out=np.full(n.shape, np.nan), where=n > 1)
    sd = np.sqrt(variance)
    sem = np.divide(sd, np.sqrt(n), out=np.full(n.shape, np.nan), where=n > 1)
    return mean, sem, sd, n


def validate_settings(s):
    if s.mode not in ("trials", "files") or s.input_kind not in ("raw", "dff", "z", "power"):
        raise ValueError("Invalid analysis mode / 无效分析模式")
    if s.baseline_mode not in ("trial", "shared", "pre_first") or s.coverage not in ("available", "complete"):
        raise ValueError("Invalid baseline or coverage mode / 无效基线或覆盖策略")
    vals = [s.baseline_start, s.baseline_end, s.window_start, s.window_end, s.step, s.gap_factor]
    if not np.isfinite(vals).all() or s.step <= 0 or s.gap_factor <= 0:
        raise ValueError("Parameters must be finite; step must be positive / 参数须有限，步长须大于零")
    if s.window_start >= s.window_end or s.window_start > 0 or s.window_end < 0:
        raise ValueError("Alignment window must include time 0 / 对齐窗口须包含0点且起点小于终点")
    needs_baseline = s.input_kind == "raw" or (s.calculate_z and s.input_kind != "z")
    if needs_baseline and s.baseline_mode != "pre_first":
        if s.baseline_start >= s.baseline_end or s.baseline_end > 0:
            raise ValueError("Baseline must precede the event (start < end ≤ 0) / 基线须在事件前")
    parse_codes(s.event_codes)


def analyze(sources, settings, progress=None):
    s = settings
    validate_settings(s)
    active = [x for x in sources if x.included]
    if s.mode=='trials' and s.trial_batch:
        channels={};warnings=[]
        for i,source in enumerate(active):
            if progress:progress(i,len(active),Path(source.path).name)
            try:
                result=analyze([source],replace(s,trial_batch=False))
                for key,channel in result.channels.items():
                    filename=Path(source.path).name
                    channel.source_label=f'{i+1:02d}_{filename}' if sum(Path(item.path).name==filename for item in active)>1 else filename
                    channels[f'{i+1:02d}_{Path(source.path).stem} · {key}']=channel
                warnings.extend(result.warnings)
            except ValueError as exc:warnings.append(Path(source.path).name+': '+str(exc))
        if not channels:raise ValueError('; '.join(warnings) or 'Check files to analyze / 请勾选文件')
        return Analysis(s,channels,warnings,[source.manifest() for source in active])
    if not active or (s.mode == "trials" and len(active) != 1):
        raise ValueError("Trial mode: select exactly one file; file mode: at least one / 单文件模式限选一个文件")
    # Anchor the regular grid at zero even if the requested bounds are not step multiples.
    lo = int(np.ceil(s.window_start / s.step - 1e-10))
    hi = int(np.floor(s.window_end / s.step + 1e-10))
    if hi - lo + 1 > 1_000_000:
        raise ValueError("Too many time points; increase step / 时间点超过一百万，请增大步长")
    grid = np.arange(lo, hi + 1, dtype=float) * s.step
    buckets, warnings = {}, []
    codes = parse_codes(s.event_codes)
    budget = 0
    for file_no, source in enumerate(active):
        name = source.animal or Path(source.path).stem
        if progress:
            progress(file_no, len(active), name)
        try:
            time, event_values = get_arrays(source, s.time_unit)
            events = detect_events(time, event_values)
            eligible = [e for e in events if (codes is None or e["code"] in codes)]
            chosen = [e for e in eligible if source.selected_events is None or e["index"] in source.selected_events]
            if s.mode == "files":
                chosen = chosen[:1]
            if not chosen:
                warnings.append(f"{name}: no selected matching event / 无所选事件，已跳过")
                continue
            if not source.signals:
                warnings.append(f"{name}: no selected signal columns found; skipped / 未找到所选分析通道，已跳过")
                continue
            if any(c in (source.time_col, source.event_col) for c in source.signals):
                raise ValueError("Select signal columns distinct from Time/Events / 请选择独立的信号列")
            dt = float(np.median(np.diff(time)))
            gaps = np.count_nonzero(np.diff(time) > dt * s.gap_factor)
            if gaps:
                warnings.append(f"{name}: {gaps} time gaps; not interpolated / 采样中断不跨越插值")
            shared_anchor = chosen[0]["time"] if s.mode == "files" else eligible[0]["time"]
            for signal in source.signals:
                values = pd.to_numeric(source.frame[signal], errors="coerce").to_numpy(dtype=float)
                values[~np.isfinite(values)] = np.nan
                if np.isnan(values).any():
                    warnings.append(f"{name} / {signal}: {np.isnan(values).sum()} invalid signal samples / 无效信号采样点")
                for event in chosen:
                    onset = event["time"]
                    need_base = s.input_kind == "raw" or (s.calculate_z and s.input_kind != "z")
                    f0 = baseline_sd = np.nan
                    bstart = bend = np.nan
                    if need_base:
                        anchor = onset if (s.baseline_mode == "trial" or s.mode == "files") else shared_anchor
                        if s.baseline_mode == "pre_first":
                            bstart, bend = time[0], shared_anchor
                        else:
                            bstart, bend = anchor + s.baseline_start, anchor + s.baseline_end
                        bm = (time >= bstart - 1e-9) & (time < bend) & np.isfinite(values)
                        baseline = values[bm]
                        reason = None
                        if bstart < time[0] - 1e-8 or bend > time[-1] + dt or len(baseline) < 2:
                            reason = "incomplete baseline / 基线不足"
                        elif np.any(np.diff(time[bm]) > dt * s.gap_factor):
                            reason = "baseline has gaps / 基线存在缺失或中断"
                        elif int(bm.sum()) < int(((time >= bstart - 1e-9) & (time < bend)).sum()):
                            reason = "baseline contains invalid samples / 基线含无效值"
                        if reason:
                            if s.input_kind == "raw":
                                warnings.append(f"{name} / {signal} / E{event['index']+1}: {reason}; skipped / 已跳过")
                                continue
                            warnings.append(f"{name} / {signal} / E{event['index']+1}: {reason}; optional z-score unavailable, input retained / 仅跳过z-score，保留输入信号")
                        else:
                            f0 = float(np.mean(baseline))
                            baseline_sd = float(np.std(baseline, ddof=1))
                        if s.input_kind == "raw" and (not np.isfinite(f0) or abs(f0) <= np.finfo(float).eps * max(1., float(np.max(np.abs(baseline))))):
                            warnings.append(f"{name} / {signal} / E{event['index']+1}: F0 ≈ 0; skipped / 已跳过")
                            continue
                    y = interpolate(onset + grid, time, values, dt * (1.5 if s.input_kind=="power" else s.gap_factor))
                    metric = {"raw": "dff", "dff": "dff", "z": "z", "power": "power"}[s.input_kind]
                    primary = (y - f0) / f0 if s.input_kind == "raw" else y
                    variants = [(metric, primary)]
                    if s.calculate_z and s.input_kind != "z":
                        if np.isfinite(baseline_sd) and baseline_sd > 0:
                            variants.append(("z", (y - f0) / baseline_sd))
                        elif np.isfinite(baseline_sd):
                            warnings.append(f"{name} / {signal} / E{event['index']+1}: baseline SD = 0; z-score unavailable / 无法计算z-score")
                    label = f"{name} · E{event['index']+1} [{event['code']}]"
                    metadata = dict(animal=name, file=source.path, sheet=source.sheet, signal=signal,
                                    session=source.frame.attrs.get('file_identity',{}).get('session',source.path),
                                    condition=source.frame.attrs.get('file_identity',{}).get('condition'),
                                    event_number=event["index"]+1, event_code=event["code"], event_label=event.get("label",""), onset_s=onset,
                                    baseline_start_s=bstart, baseline_end_s=bend, f0=f0, baseline_sd=baseline_sd,
                                    baseline_n=int(bm.sum()) if need_base else 0)
                    for metric, row in variants:
                        if not np.isfinite(row).any():
                            warnings.append(f"{label} / {signal}: empty alignment window / 对齐窗口无有效数据")
                            continue
                        budget += len(row)
                        if budget > 20_000_000:
                            raise MemoryError("Aligned matrix too large; increase step / 对齐矩阵过大，请增大步长")
                        key = f"{signal} | {metric}"
                        b = buckets.setdefault(key, dict(name=signal, metric=metric, rows=[], labels=[], metadata=[]))
                        b["rows"].append(row)
                        b["labels"].append(label)
                        b["metadata"].append(metadata.copy())
        except MemoryError:
            raise
        except Exception as exc:
            raise ValueError(f"{name}: {exc}") from exc
    channels = {}
    for key, bucket in buckets.items():
        matrix = np.asarray(bucket["rows"])
        t = grid.copy()
        if s.coverage == "complete":
            valid = np.isfinite(matrix).all(axis=0)
            # Keep holes as NaN so line plots never connect across missing intervals.
            matrix[:, ~valid] = np.nan
            if not valid.any():
                warnings.append(f"{key}: no common valid coverage / 无共同有效时间点")
        mean, sem, sd, n = summarize(matrix)
        channels[key] = ChannelResult(bucket["name"], bucket["metric"], t, matrix,
                                      bucket["labels"], bucket["metadata"], mean, sem, sd, n)
    if not channels or not any(np.isfinite(c.mean).any() for c in channels.values()):
        raise ValueError("No valid results / 无有效结果\n" + "\n".join(warnings[:20]))
    return Analysis(s, channels, warnings, [x.manifest() for x in active])


def safe_name(value):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")
    return value[:90] or "result"


def export_analysis(result, folder, save_csv=True, save_records=True, time_unit="s"):
    """Export a new result directory; existing files are never silently overwritten."""
    factor = {"ms": .001, "s": 1, "min": 60, "h": 3600}[time_unit]
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    exported = []
    for number, (key, channel) in enumerate(result.channels.items(), 1):
        stem = f"{number:02d}_{safe_name(key)}"
        # Numbered headers remain unique even if animal names are repeated.
        columns = {f"Time({time_unit})": channel.time / factor}
        columns.update({f"{i:03d}_{label}": row for i, (label, row) in enumerate(zip(channel.labels, channel.matrix), 1)})
        if save_csv:
            pd.DataFrame(columns).to_csv(folder / f"{stem}_aligned.csv", index=False, encoding="utf-8-sig")
            pd.DataFrame({f"time_{time_unit}": channel.time / factor, **dict(mean=channel.mean, sem=channel.sem,
                              sd=channel.sd, n=channel.n)}).to_csv(folder / f"{stem}_summary.csv", index=False, encoding="utf-8-sig")
            metadata = pd.DataFrame(channel.metadata)
            for column in ("onset_s", "baseline_start_s", "baseline_end_s"):
                if column in metadata:
                    metadata[column] = metadata[column] / factor
                    metadata.rename(columns={column: column[:-2] + "_" + time_unit}, inplace=True)
            metadata.to_csv(folder / f"{stem}_metadata.csv", index=False, encoding="utf-8-sig")
        exported.append(stem)
    info = dict(version=__version__, export_time_unit=time_unit, analysis_parameter_time_unit="s",
                settings=asdict(result.settings), sources=result.sources,
                warnings=result.warnings,
                definitions={"dff": "(F - mean_baseline) / mean_baseline (fraction)",
                             "z": "(input_signal - mean_baseline) / sample_SD_baseline (ddof=1)",
                             "sem": "sample_SD / sqrt(valid_N); undefined when N < 2",
                             "baseline": "start inclusive; end exclusive; incomplete/invalid baseline excluded",
                             "alignment": "zero-anchored time grid; adjacent-sample linear interpolation; no extrapolation; gaps > 5× median dt not bridged",
                             "statistics_unit": "trial in single-file mode; file (one animal) in multi-file mode"})
    if save_records:
        (folder / "analysis.json").write_text(json.dumps(info, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
        (folder / "warnings.txt").write_text("\n".join(result.warnings) or "No warnings / 无警告", encoding="utf-8")
    return exported
