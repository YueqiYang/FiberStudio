# Release notes

[Archived release notes (0.6.0–0.6.4)](docs/releases/)

## Unreleased

## 0.6.26 · 2026-12-23

- Added spectra, time–frequency maps and connectivity in all three modes with FFT, Welch, multitaper, STFT, Morlet wavelets, coherence, cross-spectra, phase and wavelet coherence.
- Analyze intervals, pair by animal ID, compare reference spectra and export band statistics or maps. Open band-power traces in a separate analysis window.

## 0.6.25 · 2026-12-23

- All four preprocessing steps now support the current channel, selected or all channels in the current file, and selected or all channels in checked files. Step 4 identifies the file missing step 3 results.
- Apply intervals to all channels in the current file. Apply curve processing to the current, checked or all files with batch validation. Scope menus highlight hovered items.

## 0.6.24 · 2026-12-22

- Keep result types visible and wrap long bleaching and kinetics formulas in narrow panels.

## 0.6.23 · 2026-12-18

- Synchronize handover, migration and version information when building.

- Choose Light, Dark or Follow system under Display settings. Set trace, axis and event line widths independently. Saved preferences are restored on startup.

- Choose selected channels in the current file, selected channels in checked files, or all channels in checked files when copying intervals or running the first three pretreatment steps. Offset and fitting baseline means update in disabled value fields as intervals change.

## 0.6.22 · 2026-12-13

- Wrapped the cross-correlation prompt to prevent layout failures in narrow windows.

- File lists adapt to the number of files. Table columns fit their headers and data, and keep manual widths when refreshed.

- Set minimum transient prominence independently in signal units, sample SD or 1.4826 × MAD. View and export the applied minimum.
- Automatic import and processed QC, channel summaries and grouped issue timestamps. Added multi-trace previews, plot controls and table copying.
- Logs appear last and cover video, event edits and analysis. Click the disabled video tab to link a video. Hover event labels for timing or right-click for details.

## 0.6.21 · 2026-12-13

- Added QC, interval transient detection, linked video playback with event marking and behavior table alignment. Video stays disabled until linked.
- Latency supports a baseline window and independent upper and lower SD multipliers.

- Empty projects close without a save prompt and reuse their window when opening another project. Nonempty projects remain open independently.
- Added interval statistics after smoothing, sharing curve-processing smoothing controls. Only a copy is smoothed; source values, events and timestamps remain unchanged. Parameters and result notes are retained.
- Added current-step and full-preprocessing skip actions. Full skipping opens multi-channel preview and preserves existing ΔF/F0, ΔR/R0 and Z-score without repeated normalization.
- Added batch operation for independent single-file trials. Align checked files separately; choose current or checked files for aligned statistics, kinetics, condition comparisons and region analyses.

## 0.6.20 - 2026-12-12

- Added an optional absolute-Y final reference, overriding the low level for falling signals or high level for rising signals. t50 remains measurable when the half-amplitude level is crossed even if the final reference is never reached.

- Falling t50 now starts at the selected window's peak and searches for the half-amplitude crossing after that peak. Corrected the falling 100% start marker; results include peak time and t50 origin.

- Kinetic “Apply to” now offers selected channels in the current file, selected channels in checked files, or all channels in checked files.

- Apply kinetic windows to selected channels across all checked files. All-channel mode includes channels unique to other files and only replaces windows for the active analysis type.

- Latency thresholds now use the selected ΔF/F0, ΔR/R0 or Z-score signal directly. Z-score is no longer required. Results record the threshold and signal used.

## 0.6.18 - 2026-12-12

- Fixed reimporting processed CSV files with identity metadata failing on a duplicate condition field and leaving an incomplete file list. Missing file-list entries no longer break project snapshots, closing, or analysis refreshes.

- Enable Offset, Baseline and bleaching interval editing in raw-fluorescence subplot windows, including selection, edge/whole-interval dragging, Ctrl-drag additions and Delete removal. Synchronize the originating file/channel and sidebar while preserving the popup view.

- Open Project and Recent Projects always open an independent window, retaining the original project's data and unsaved changes whether or not it has previously been saved.

- Toggle aligned individual traces, mean and SEM through layer visibility, preserving X/Y limits, axis scales, edited colors and navigation history without rebuilding the heatmap.
- Show original source filenames in aligned-analysis tables and exports while retaining internal identifiers for data association.

## 0.6.17 · 2026-12-07

- Transfer only signal tables into trial or multi-file analysis instead of importing `_events.csv` attachments as signal data. Folder imports recognize generated event sidecars with matching metadata, while preserving manual event records through signal metadata.

- Add the missing “Add event” action to vertical Cursor menus in channel pretreatment, using cursor time in seconds and the current file's sampling interval. Events synchronize with the Events table; corresponding subplot windows inherit the action.

## 0.6.16 · 2026-12-02

- Add “Open in pop-out window” to plot context menus. Pop out one X/Y subplot at a time, with multiple independent windows supported. Resize or maximize the window; retain figure editing, palettes, cursors and image/CSV export. Restore using the placeholder context menu or close the window. Keep local edits and synchronize shared X limits and cursors to linked subplots and other open windows.

- Fix horizontal overflow in the narrow Events action row and recalculate wrapped button heights after language or font changes. Preserve minimum plot heights in short/high-scale pretreatment previews, with vertical scrolling and a fixed bottom time scrollbar.

- Reuse unchanged bleaching fits with a bounded content-verified cache. Coalesce preview refreshes, defer hidden-page drawing, and select visible original samples when zooming. Reduce redundant copies during project decoding.
- Use FFT for long Pearson lag calculations while preserving missing-data pairing and lag direction. Keep the existing Spearman algorithm.
- Share identical data blocks between automatic recovery checkpoints. Formally saved project JSON files remain self-contained; recovery records require their sibling `_blobs` folder.
- Refresh light surfaces, green accents and soft borders while retaining page layout. Check Chinese/English, narrow panels and larger fonts.

- Fit independent bleaching channels concurrently with up to four workers and a memory budget, preserving Ratio dependency order. Reuse exponential terms and selected arrays without reducing fit samples, starts or robust-loss settings. Support iteration cancellation and isolate failed channels.

- Encode and atomically write pre-processing recovery checkpoints in the processing thread rather than blocking the UI. Start calculation only after a successful checkpoint; failure or cancellation prevents processing. Reuse shared-frame encoding checks within each save and record checkpoint/processing timings.

## 0.6.15 · 2026-11-25

- Fit correlation-matrix labels and values to rendered cell sizes. Use numbered single-line channel labels without repeated metric suffixes; shorten labels or hide cell values when needed. Hover shows full channel names and coefficients; CSV data is unchanged.

- Enable view shortcuts for all three region-preview plots, targeting the clicked/focused plot for Back, Forward, zoom, automatic Y limits and copy. Text fields retain normal undo behavior.

- Use distinct high-contrast colors and solid lines for region overlay curves. Keep per-curve colors, including manual edits, when toggling Normalize and restoring projects.

- Wrap vertical axis titles to the available subplot height, reduce text size in very tight spaces, and restore it when space grows. Do not save default mean/SEM colors as manual overrides; migrate the generic default blue in legacy projects to channel colors.

- Add events from vertical Cursor context menus in Multi-channel preview or the Events page. Reuse names/codes and Cursor times; derive the third timing value from onset, offset and duration. Delete selected event rows and mark new events in Remarks. Changes are project-local and exported with a companion event CSV; source CSVs and existing curves are retained. Refit to apply changed event-exclusion windows.

- Disabled Min/Max fields show rendered automatic color limits. For multiple heatmaps, show their overall range and list individual limits on hover without triggering redraws.

- Show numeric codes with full event names in Select Code, including complete Inper Marker column names. Numeric-only events remain unchanged.

- Add file-list context menus for Remove, Open with the default app, Open with, Open file location and Copy path. Identical filenames are distinguished by full paths; removing a record does not delete its source file.
- Provide English release notes when the application language is English.

## 0.6.14 · 2026-11-25

- Double-click an axis line or tick label to edit its displayed range, or an axis title to edit its text. Shared axes update together; range validation and navigation history are supported.
- Separate SEM fill editing into a base color and 0–100% opacity, with a live preview composited over the plot background. Color and opacity are retained independently.
- Keep individual aligned traces gray. Mean curves and SEM bands inherit the original channel color by default; manual colors take priority. Preview and export use the same colors.
- Remove the innermost vertical scrolling container from region previews and reduce the minimum plot heights so plots resize with the result area. Outer page scrolling remains available.
- Add Help → Release notes, listing published updates from 0.6.11 onward in reverse chronological and version order. Unreleased changes are excluded.
- Give the region-preview file selector half the row and use the other half for Region alignment, Correlation heatmap and Lag curve checkboxes. All are enabled by default; remaining plots expand when others are hidden. Visibility is saved with the project.
- Add File → Update from ZIP. Validate the version and archive paths, stage the complete package, replace the current executable directory after exit, and restore open projects. Failures retain the current window; finish running calculations before updating.
- Add Select Code after First only in single-file event selection. List distinct detected codes, support Select all and multiple selection, and select every matching event. Selections are saved with the project.
- Hide Offset, Fitting Baseline and bleaching-fit intervals and their labels on the Calculate ΔF/F0 and Z-score page without changing parameters or other pages' visibility settings.
- Embed single-file and multi-file analysis input data in projects. Both synchronous and background opening prefer embedded data; pretreatment no longer reads the original CSV first. Original paths are retained for provenance. Older projects without snapshots still require their source files.

## 0.6.13 · 2026-11-19

- Import files containing both ΔF/F0 / ΔR/R0 and Z-score. The analysis input-signal setting selects the columns to analyze; switching metrics does not require reimporting. Check participating files for the selected metric before running.
- Allow custom folder names for batch pretreatment and alignment exports, with the previous generated name as the default. Cancel creates no folder; existing folders are not overwritten.
- Put Animal ID and Session first in per-file/trial aligned-analysis results and pretreatment interval statistics, including clipboard and CSV output. Associate identical filenames with independent records and refresh results after metadata edits.
- Show each Offset and Bleaching subpage's own interval shading and labels. Switching pages does not change parameters or global visibility settings.
- Fix vertical Cursor labels near plot edges triggering layout changes and narrowing axes. Reserve a fixed header space and adjust label alignment to preserve the view and axis width during dragging.
- Clicking Select all again deselects every file. Opening another project preserves an occupied, never-saved project in its original window.
- Move the X-axis viewport scrollbar outside vertically scrolling plots, keeping it visible at the bottom of multi-channel, raw-trace, alignment and heatmap pages.
- Combine Offset and Baseline into the Offset subpage with a shared confirmation button. Select Offset or Fitting Baseline as the Ctrl-drag target; restore legacy project subpage states compatibly.

## 0.6.12 · 2026-11-18

- Add Select all to the pretreatment file list. It changes participation only, without copying settings or calculating results.
- When the viewed file is unchecked, the four processing steps and curve processing ask whether to include it, process other checked files only, or cancel. Disable the other-files option when no other files are checked.
- Fix the legacy full-processing entry marking unchecked files' channels as confirmed. Only checked files are changed.
- Keep viewport scrollbars bounded by the original view. Shared time axes with initial NaN values can return to the full time range; original Y-axis limits and padding are preserved.
- Preserve Animal ID, Session, Condition and original path when handing pretreatment results to single/multi-file analysis or exporting and reimporting. Show Animal ID and Session in file selectors and pass metadata to aligned analyses.
- Fix file switching leaving the previous file's channel settings in the editor when the first channel was already automatically selected. Explicitly load the current file's independent settings.
- Number fit intervals, synchronize selection between plot and list, and delete selected fit intervals with Delete. Support Ctrl + left-drag on raw plots in Offset, Baseline and Bleaching pages.
- Ask whether to replace, merge or cancel when new intervals overlap existing ones, including Offset/Baseline mean windows. Cancel leaves data unchanged.
- Split channel pretreatment into Offset, Baseline, Bleaching and Motion subtabs with shared channel/region fields, fixed headers and independently scrolling parameters.
- Move processing actions to their corresponding page footers, retain cancellation controls, and move export to Save options. Subpages remain switchable during calculation while parameter editing is disabled.

## 0.6.11 · 2026-11-18

- Ignore empty placeholder columns in RWD imports. By default, extract Animal ID and Session from the grandparent folder name; this option can be disabled.
- Store independent metadata by full source path for identical filenames. Show source paths on file-list hover and add a file-information entry in Data columns.
- Export pretreatment results for the current file, selected files or all files, with a file-information TXT companion.
- Add event visibility controls to channel pretreatment and multi-channel previews, showing colored event lines and names in each subplot.
- Selecting a preview channel also selects the sidebar editing channel. The mouse wheel scrolls over channel names and zooms over the Y axis or tick labels.
- Exclude bleaching-fit curves from raw-fluorescence autoscaling, Ctrl+Q and Reset view.
- Move correlation-matrix palette controls below the plot, matching Heatmap palette previews, automatic color scaling and minimum/maximum controls.
- Give correlation-matrix and Heatmap save icons Image, CSV and Both options. Matrix CSV retains row/column labels; multi-channel heatmaps save separately and use export time settings.
- Exclude legends from automatic layout and wrap long labels to available width. Legend dragging takes priority over panning/zooming to avoid changing axis limits.
- Add per-curve maximum-absolute-value scaling over the selected window to region overlays, affecting display only. Correlation matrices support standard palettes and labeled CSV export.
- Read, decompress, encode and atomically write large projects in the background with progress and cancellation. Reuse encoded results after content checks and avoid recompression on exit. Newly saved tables use compressed numeric arrays while legacy JSON snapshots remain readable.
- Combine repeated redraws during project restoration. Closing after saving waits for the write to complete.
