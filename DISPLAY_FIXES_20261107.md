# Display fixes in 0.6.3

Included in the 0.6.3 release. Installed-app replacement occurs through the user restart/update handoff.

- Compact header: smaller logo/title, tagline on the title's lower right. High-resolution transparent logo used for all app/window/tray/taskbar/EXE resources; header sampling follows the screen's actual device pixel ratio.
- Independent parameter-page scrolling keeps the compact Columns / Analysis / Save options tabs fixed. Narrow forms stack labels above fields. Long button and checkbox captions wrap; dropdown contents no longer dictate panel width.
- Fixed import selection being overwritten when recognizing processed files. The selected result columns determine the input scale; mixed scales are rejected explicitly. Batch selection is retained.
- Checked list items retain the same text/indicator geometry. Toolbar pan/zoom checked states retain the same border and padding as their unchecked states.
- Aligned curve selection can collapse and release space below it; expansion state persists in projects.
- Interval-statistic controls and results have a draggable divider and scrollable controls. Actions/notes no longer overlap the interval table.
- Kinetic controls are grouped into Channels / Windows / Parameters. Scrollable parameter forms reflow when the splitter narrows. Readable aligned animal/event labels replace internal synthetic filenames in the recording selector. Plot/table minimum usable sizes and enclosing workspace scrolling prevent collapsed plots.
- Condition comparisons and channel relationships reserve usable parameter/result areas and preserve splitter adjustment. Cross-correlation previews retain a minimum plot height.
- Multi-channel heatmaps and aligned means stack vertically with sufficient plot height and UI scrolling. Heat titles no longer repeat the generic page name. Heatmap image aspect remains automatic.
- Horizontal cursor fetch targets the subplot under the pointer; reusing an ID replaces its previous subplot/value. Vertical cursor IDs remain global to the view and reuse the existing cursor, shared across time subplots.
- Plot labels use Fluo. and the final-axis label follows Final signal / dF/F0 / dR/R0 / Z-score. Export All channels can clear/select all explicitly. Curve-processing points label stays on one line; invalid-interval editor has a usable minimum height.

Validation: complete source regression passed 230 tests. Focused checks include bilingual narrow sidebars, frozen tabs, collapsed-selection geometry, statistical controls, three heatmaps, kinetic parameter widths, cursor reuse and native Windows icon handles. Scale-sweep artifacts and per-scale test logs are in `C:/Users/YOUR_USER/Documents/Codex/2026-11-05/new-chat/work/responsive-scale-audit-20261107`; they cover 100%, 125%, 150% and 175% in offscreen Qt. The release also passed frozen self, workflow, update, pretreatment and four exact-scale layout checks.

Final scale sweep after the kinetic-width fixes: 37 checks passed at each of the four scales, with 34 bilingual screenshots per scale (136 total). Reviewed representative heatmap, interval-statistic, comparison, relationship and kinetic parameter screenshots, including the 175% narrow kinetic controls. Source validation ran before publication. See release-validation.json and frozen-layout-validation.json in the release for the packaged-program checks.
