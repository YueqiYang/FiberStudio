<p align="center"><img src="assets/logo-header.png" width="96" alt="Fiber Studio"></p>

# Fiber Studio

**From raw fiber-photometry recordings to alignment, kinetics and channel relationships.**

Windows desktop · Local data processing · English / 简体中文  
<!-- sync:start -->
**Source version v0.6.26 · 2026-12-23** · [Changelog](CHANGELOG.en.md) · [Migration](MIGRATION.md) · [Handover](HANDOVER.md)
<!-- sync:end -->

Created by **Yueqi Yang & Codex**

### Pretreatment actions and file scope

- Offset (including Baseline), Bleaching and Motion have separate subtabs with shared channel/region fields, fixed headers and action buttons, and independently scrolling parameters. Normalization lives in its calculation page; export lives in Save options.
- Checked files participate in the four steps, curve processing, statistics and multi-file handoff. Viewing/editing does not run processing. If the viewed file is unchecked, the four steps and curve processing ask whether to include it, process other checked files only, or cancel.
- Apply intervals to channels copies time ranges within the current file only; each channel calculates its own mean. It does not run fitting.
- Ctrl-left-drag on the raw plot sets an interval for the current Offset/Baseline/Bleaching subtab. Numbered list and plot selections synchronize; Delete removes the selected bleaching interval. Overlaps offer Replace, Merge or Cancel.
- Trial handoff uses the current file; multi-file handoff uses checked files. Animal ID, session and condition survive handoff and processed-CSV reimport.
- Scrollbar bounds remain anchored to the original view after zoom/pan, including shared time axes with missing samples at a channel's start.

### Changes in this release

| Location | Behavior |
| --- | --- |
| RWD import preview | Grandparent-folder extraction is checked by default. The first space, hyphen or underscore separates animal ID from session; consecutive separators are skipped. Without a separator, session is empty. Extraction can be disabled. |
| Data columns → Edit animal ID / file information | Edit animal, session and condition per file. Full source paths distinguish identical filenames and appear as file-list tooltips. |
| Channel pretreatment / Multi-channel preview | Show events adds named, colored event lines to every subplot. Preview-channel selection also selects the editing channel. |
| Left of multi-channel plots | Wheel over channel names scrolls the page; wheel over the Y axis or ticks zooms Y. |
| Pretreatment export | Choose current, specific or all files. The output includes `file_information.txt`. |

Bleaching fit lines remain visible without affecting raw-fluorescence autoscaling. Large projects load and save in background tasks with progress. Recovery checkpoints before processing can still cause a wait.

[简体中文](README.md) · **English** · [Changelog](CHANGELOG.md)

---

## At a glance

| Prepare and preview | Align and analyze |
| --- | --- |
| Offset, bleaching fits, motion correction and separate Ratio | Multiple trials in one file or one animal per file |
| ΔF/F0, ΔR/R0 and Z-score | Individual traces, mean ± SEM and heatmaps |
| Smoothing, decimation, invalid intervals and cropping | Interval statistics, kinetics and condition comparisons |
| Editable intervals, cursors and stacked previews | Trace overlays, correlation matrices and cross-correlation |

## Quick start

1. Extract the **complete portable folder**, keep `_internal`, and run `FiberStudio.exe`.
2. Choose an experiment mode. Import or drop files/folders; confirm headers, units and signal columns.
3. Apply the four pretreatment steps to raw data, or directly align existing ΔF/F0 / Z-score results.
4. Preview the selected channels, set analysis windows and calculate. Recalculate after edits.
5. Save a project to continue editing; save CSV tables or figures for downstream work.

> **File / tray → Restart Fiber Studio** checks the published update feed and restores the workspace. Do not replace an executable while the application is running.

From source: install `requirements.txt`, then run `python main.py`.

## Contents

[Projects and import](#import) · [Pretreatment](#pretreatment) · [Curve processing](#processing) · [Alignment](#alignment) · [Analysis](#analysis) · [Navigation](#navigation) · [Export](#export) · [FAQ](#faq)

---

<a id="import"></a>

## 01 · Projects and import

**New project** opens an independent empty window. Trial and multi-file alignment modes use separate projects; switching asks whether to create one. Pretreatment can coexist with either alignment mode. **Ctrl+S** saves; **Save as** creates another project file. Unsaved changes prompt on close. Newly saved projects embed input data, settings, display order and analysis results and can be moved to another computer. Original paths are retained for provenance. Older projects without embedded data still require their sources; open and resave them on the original computer.

**File → Open recent project** lists the last 10 projects. Hover over a name to see its full path; click to open. Missing project files are disabled.

Use Display settings to change font size. Resize panes with splitters, or collapse the experiment/file and curve-selection sections.

| Input setting | Available choices |
| --- | --- |
| Files | CSV, TXT, XLSX; drag files/folders or filter folders by names and extensions |
| Table structure | Header row, first data row and delimiter in Import preview |
| Column mapping | Time, Events and multiple arbitrarily named signals |
| Time | Confirm the unit; decimal timestamps are valid and must strictly increase |
| Sampling rate | Estimated from the inverse median time difference, not the device Fps field |
| Signal selection | Only checked channels are analyzed; reuse matching mappings across a batch |

The raw preview offers analyzed channels with independent display checkboxes. Channel strips wrap when needed. **All channels** checks every channel; unchecking it clears the selection.

### RWD preset

Row 1 contains metadata; row 2 headers; data starts at row 3. TimeStamp defaults to milliseconds. CHx identifies the acquisition channel/brain region. Text event labels retain the first occurrence of each start/end pair; simultaneous labels are supported. For numeric Events, zero means no event and consecutive identical nonzero values yield one onset.

Colors come from the wavelength in the signal name, rather than RWD custom colors:

| 400–410 | 470–490 | 560–570 | 640–650 | 700–710 | Ratio |
| --- | --- | --- | --- | --- | --- |
| Blue | Green | Red | Purple | Dark red | Black |

<a id="pretreatment"></a>

## 02 · Four-step pretreatment

Settings belong to each channel. At execution, choose the current, specified or all channels. Matching names in checked files use their own settings; selecting a scope does not copy parameter values.

| Step | Action | Output |
| --- | --- | --- |
| **1 · Offset / Baseline** | Enter values or select raw intervals and confirm | Calibration levels |
| **2 · Bleaching correction** | Choose a model and one or more fitting intervals | Bleach-corrected fluorescence |
| **3 · Motion / Ratio** | Choose method and same-region reference | Final signal or a separate Ratio channel |
| **4 · ΔF/F0 and Z-score** | Set the F0 window and select metrics | Normalized results |

### Offset and Fitting Baseline

Both use raw fluorescence units. **Fitting Baseline must exceed Offset** and differs from the F0 used in step 4. Selected intervals have separate shaded colors. Click shading or its label to select, drag an edge to resize, drag the middle to move, and click blank space to deselect. Apply intervals to specified/all channels, or reuse another channel's interval. Times are shared; each channel's mean is calculated separately.

### Bleaching and fixed parameters

Choose none, linear, single exponential, double exponential or PLS. Fitting intervals are numbered in the list and plot. PLS-specific settings appear only for PLS.

Expand **Fitting parameters** to see the model formula. Every parameter has a numeric field: unchecked **Fix** means disabled, displaying the fitted value after fitting; checking Fix enables editing and holds that value for the fit. Parameters are free by default. The legacy constant option instead fixes C to Fitting Baseline−Offset and controls that field.

With `S = Fitting Baseline − Offset` and `B(t)` fitted to the offset-subtracted signal:

- Additive correction: `S + (F − Offset) − B(t)`.
- Multiplicative correction: `S × (F − Offset) / B(t)`.

### Motion / Ratio

Within a region, 470/475/488 defaults to Ratio with a 410/405 reference; other channels default to no motion correction. Ratio, robust regression and difference methods are available. Difference weights appear only when relevant.

The default creates a separate `CHxx-Ratio` from the bleach-corrected signal divided by its reference, preserving original channels. Update dependent processing results after source changes. Nonpositive reference samples become missing values.

Event-window exclusion defaults to motion fitting. Ratio has no fitted coefficients, so this option does not apply. Bleaching has its own event-exclusion option; exclusion times are disabled when neither applicable option is active. **Step 3 does not calculate ΔF/F0 or require a valid F0 window.** A separate Ratio is generated across the recording; F0 validity is checked in step 4.

### F0 and Z-score

| Metric | Definition |
| --- | --- |
| F0 | Mean final signal from step 3 within the selected baseline |
| ΔF/F0 | `(F − F0) / F0`, a fraction rather than percent |
| ΔR/R0 | The same definition applied to Ratio |
| Z-score | Fractional signal divided by its sample SD within the F0 interval, ddof=1 |

Zero baseline SD omits Z-score. Changing only F0/step-4 metrics does not require rerunning motion fitting.

<a id="processing"></a>

## 03 · Preview and curve processing

Channel pretreatment has direct checkboxes for Raw, Bleach corrected and Final signal panels. Show/hide controls interval shading and horizontal/vertical cursors; hiding retains settings.

Multi-channel preview stacks channels vertically. Default order groups regions, then ascending wavelength, with Ratio immediately after its source 470. Select calculated result types and display channels. Drag channel names in the selection strip or left Y-axis label to reorder.

| Processing | Behavior |
| --- | --- |
| Centered mean (default) | Average each point's chosen time neighborhood; use available edge points |
| Savitzky–Golay | Local polynomial smoothing |
| Low-pass | Second-order, zero-phase Butterworth filtering |
| Decimation | Keep one in every N points; optional anti-alias filtering |
| Invalid intervals / cropping | Mark artifacts or limit the exported recording-time range |

Filters never bridge gaps. Time and Events are not smoothed; gap boundaries remain, with an option to retain extra event-transition samples. Z-score is defined before smoothing; baseline SD is not recalculated afterwards.

Applying processing returns to Multi-channel preview. **Statistics and exports use the applied processed curves.** Raw preview and calibration selection use the original data. Input and applied-output sampling rates are shown.

<a id="alignment"></a>

## 04 · Alignment and heatmaps

Send selected pretreatment results to trial/file analysis from Save options, or reimport the processed CSV. Existing metrics and time units are recognized to avoid repeating normalization.

| Mode | Alignment and baseline |
| --- | --- |
| Single file · Multiple trials | Align selected events; raw data can use per-trial pre-event baselines or a shared baseline before the first matched event |
| Multiple files · One animal per file | First selected, matching event defines zero; existing ΔF/F0/Z-score can be aligned directly |

Alignment + mean independently toggles individual traces, Mean and SEM. Select all/none and drag result channels to reorder. Display options occupy a separate row. Use **Figure options → Curves** for Mean line/SEM colors and alpha; legends update and styles persist in projects/exports.

`SEM = sample SD / √N`, with variance denominator `N−1`. N is the valid curve count at each time point; SEM is undefined for N<2. No extrapolation or interpolation across missing samples/long gaps.

Heatmaps have one trial/animal per row and stack channels vertically. Palette controls appear only on the heatmap page. Selecting events changes inclusion/highlights without automatically zooming.

<a id="analysis"></a>

## 05 · Analysis and statistics

After alignment, all time windows are seconds relative to alignment event zero. Analyze checked individual curves and/or the grand mean. Grand-mean statistics are descriptive, not independent animals.

### Interval statistics

Enter times, drag a plot interval, or assign vertical time cursors. Cursor bounds may be copied once or linked live. Unaligned recordings also support event-relative windows.

Results include mean, sample SD, extrema and their first times, duration and AUC. **Total AUC = positive AUC + negative AUC**; the negative area retains its sign. Integrals use seconds and never bridge gaps.

### Kinetic properties

| Analysis | Settings and results |
| --- | --- |
| Latency | Time to a signed Z threshold; requires a calculated Z-score |
| State levels | Level estimation and From/To percentages; rise/fall time, t50 and related results |
| Exponential fit | Model formula, C/A/τ, fitted curve and fit quality; dashed τ marker |

Each has separate per-file/channel windows and a separate result table. Unedited analyses reuse that channel's first defined window. Left analysis tabs and right preview selection synchronize the table. Drag plot-window edges to edit. Fixed-parameter fields behave like bleaching: gray fitted values when unchecked; editable fixed values when checked. All are free by default.

### Channel relationships

Select result type, channels, start/end times, maximum lag and correlation method, then calculate. Channels can belong to the same or different brain regions.

| Left | Center | Right |
| --- | --- | --- |
| Selected-window overlay, shared axes | Zero-lag correlation matrix | Cross-correlation against lag |

- Positive lag means B follows A; negative lag means B precedes A. A/B identities appear below the lag plot.
- **Channel relationship summary** contains zero-lag r, signed r at maximum absolute correlation, and its lag. The redundant fixed-zero Lag column is removed.
- **Lag curves** lists each scanned lag, its r and valid pair count.
- Parameter edits refresh the input overlay; recalculate correlation results. Compare synchronous channels within files; correlation is not causation.
- The three toolbars use 17 px gray icons. Home/Back/Forward remain fixed while separate left/right arrows scroll the remaining icons without covering them.

### Condition comparison

Calculate interval or kinetic summaries first. Choose the source, metric, conditions and appropriate paired/independent parametric or nonparametric test. Multiple-condition comparisons include omnibus and post-hoc tables. Set animal/session/condition identities correctly: trials are averaged within a session, then sessions equally within animal/condition. Do not count trials as independent animals.

**Refresh files/channels** refreshes the current project's available file/result lists. It does not reload disk files or recalculate an analysis.

<a id="navigation"></a>

## 06 · Navigation and cursors

| Interaction | Action |
| --- | --- |
| Wheel over an axis | Zoom that axis around the pointer without scrolling the outer page |
| Right-drag | Pan |
| Toolbar Pan / Zoom | Click again to exit; active mode has a gray background |
| Double-click an axis | Enter limits |
| Double-click the time label | Switch ms, s, min, h, hh:mm:ss |
| Drag legend | Move it away from curves |
| Right-click cursor → Set Position | Enter a coordinate using the current time format |

Cursors are draggable dashed lines. Vertical IDs are 0–9; horizontal supports up to 10, with fetch shortcuts for 1–9. Fetching an existing ID moves it. Horizontal cursors belong to the subplot under the pointer; vertical cursors span time views. Top ID/value labels are combined to prevent their backgrounds overlapping.

| Shortcut | Action |
| --- | --- |
| Ctrl+0…9 | Fetch/create vertical cursor at the pointer, or view center outside the plot |
| Alt+1…9 | Fetch/create horizontal cursor in the pointed subplot |
| Ctrl+C | Copy the active image, or selected table cells when editing a table |
| Ctrl+Z / Ctrl+Shift+Z | View history back / forward |
| Ctrl+Q | Fit Y limits to currently visible data |
| Ctrl+E / Ctrl+R | Zoom out / in around the left edge |
| Ctrl+I | Zoom in around the center |
| Ctrl+S | Save project |

The small triangle on supported numeric fields assigns a cursor value once. Statistics time boundaries additionally offer live linking.

<a id="export"></a>

## 07 · Saving and export

| What | Where | Contents |
| --- | --- | --- |
| Project | File → Save / Save as | Editable settings, order and results |
| Processed traces | Sidebar Save options and Export | Selected metrics/channels/order/units; CSV, figures, JSON independently |
| Analysis table | **Save CSV…** | Save dialog for filename/location; current table with headers |
| Figure | Toolbar save icon | File dialog and format selection, including PNG/SVG/PDF |

Relationship **Copy current result** and **Save CSV** appear only on the Result table page. Kinetics exports the current analysis type. Table CSVs use UTF-8 BOM, preserving numeric precision for Excel.

Defaults export calculated normalized metrics and all channels. Uncheck All channels to clear, then select individually. Normalized export names omit redundant `| processed`; final-signal exports retain it.

| Sidecar | Purpose |
| --- | --- |
| `.manifest.json` | Processed-CSV time units, metrics and event-reading information; keep beside the CSV |
| Parameter `.json` | Processing settings; saving is independently selectable |

Output cropping does not modify original recordings. **All data processing stays local.**

Newly saved projects include compressed pretreatment-stage curves and aligned results, restored without recalculation. Older projects with settings only require one explicit recalculation and save; opening them does not start fitting automatically.

Raw traces are stacked by channel with a shared time range and vertical scrolling. All channels toggles preview visibility without changing analysis selection. Export quality summaries include missing counts and first/last valid times. Ratio samples with nonpositive reference signals remain missing rather than being filled with zero.

Choose **Inper preset** on import: header row 1, day:hour:minute:second.fraction timestamps converted to seconds. `Marker_` and `Input_DIO` columns produce independent 0→1 onsets, retaining simultaneous events with column-name labels. Marker columns are excluded from fluorescence signals. Reading and mapping settings can be reused across a batch.

Correlation-matrix palette and color-range controls sit below the plot, matching Heatmap. Both heatmap save icons offer **Image, CSV, or both**. CSVs retain row/column labels; aligned heatmaps export one CSV per selected channel using the configured export time unit.

### Operation history

Processing log has **Pretreatment, Curve processing, and Analysis / statistics** tabs. Analysis log has **Alignment and Analysis** tabs. Operations record their time, parameters and result summaries, saved with the project. Language changes do not duplicate entries. Older projects without operation history show a restored-results summary instead.

<a id="faq"></a>

## FAQ

**Why did changing parameters not update results?**  
Processing and statistics execute explicitly. Click the relevant step/Calculate button. Refreshing a list is not recalculation.

**Can I analyze the mean curve?**  
Yes. Enable Mean curves; its outputs describe the grand mean and do not increase animal N.

**What if a pane is too small?**  
Collapse file/curve selections, adjust splitters, and scroll parameter areas. Channel strips wrap; the relationship toolbar scrolls with its first three actions pinned.

**Does updating include the manual?**  
Yes. Releases include both README languages and the changelog. Help opens the guide in the interface language.

---

Created by **Yueqi Yang & Codex** · [中文说明](README.md) · [Changelog](CHANGELOG.md)


### Plot windows and recovery records

Right-click one subplot and choose “Open in pop-out window”. Multiple subplot windows are supported. Close the window or restore from its placeholder context menu to keep local edits and synchronize shared X limits and cursors.

Formally saved project JSON remains self-contained. Automatic recovery records share data blocks; include their sibling `_blobs` folder when backing them up.

### Recording tools in 0.6.21

QC reports show potential gaps, missing samples, flat runs and jumps. Select a row to locate the first occurrence. Flat runs alone do not establish saturation. Export reports to CSV or PDF.

Drag on the Transients chart or enter start,end in seconds per line. Append a numeric event code for event-relative windows. Blank uses the whole recording. Separate reference or exclusion windows with semicolons. Defaults use the window mean and sample SD. Width is measured at half prominence. Export before switching pages, files or signals.

Right-click a file to link local constant-frame-rate video. Enter increasing video seconds,trace seconds pairs, one per line. Apply anchors. The table shows original and added events, with video_s blank outside coverage. Space plays, arrows step, F6 marks a point and F7 starts or stops a state. Projects reference the video by path. Relink after moving.

Behavior accepts BORIS start/stop tables, SimBA classification columns, three-header DeepLabCut CSV, SLEAP coordinate tables and generic CSV. Choose one coordinate pair and one behavior column. Enter FPS for zero-based frames or row numbers. Spatial maps show mean signal per occupied bin for regularly sampled data. Confirm before adding events. Original files remain unchanged.

Latency can use independent upper and lower sample SD factors. The inclusive baseline uses seconds on the active trace. Fewer than two valid values or zero variance yields no SD-based latency.

## Spectral analysis

Open Spectral analysis in any experiment mode. Select files and signals. Leave intervals blank for full recordings or Ctrl-drag to add an interval. Check animal IDs, condition labels and unmatched entries in the QC table. Check the sampling interval and segment length before choosing frequency limits.

- Use Welch, FFT or multitaper spectra. Differences are experiment minus reference. Band AUC integrates over linear Hz even on logarithmic plots. Units depend on normalization.
- Use STFT or Morlet wavelets to inspect changes over time. Open band power in a separate analysis window with window-center timestamps and the original event times. A smaller hop does not undo averaging within a window.
- Inspect coherence, cross spectra, phase and wavelet coherence for simultaneous channels. Positive phase indicates B lags A modulo a cycle. Check segment counts and edge masks. Coherence cannot establish causality.

