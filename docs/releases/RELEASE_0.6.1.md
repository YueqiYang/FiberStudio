# Fiber Studio 0.6.1

- Animal/session/condition information moved to File information in the experiment/files panel, with batch editing and access from condition comparison.
- RWD onset/offset/duration shown automatically in Events. Interval-statistics event filters moved to Events, separately from fitting exclusions.
- Analysis / statistics now contains Interval statistics, Condition comparison, Transient detection and Region relationships. Data management is no longer an analysis entry.
- Preserve prior project metadata and research results; fix metadata restore precedence. Interval-selection navigation opens the nested statistics page.
- No change to raw data or mathematical definitions.

- Resizable vertical splitter between analysis parameters and results; remove the fixed 220px parameter cap. Add explicit labels and empty states; show controls only for applicable analysis types.
- Language switching refreshes file-panel titles, None options, result/table labels and plot annotations. Three-mode en/zh/en checks cover visible controls and combo options.
- Preserve project statistics during deterministic data reconstruction instead of clearing saved tables while restoring UI controls.
