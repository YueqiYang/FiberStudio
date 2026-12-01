# Fiber Studio 0.6.4

- Independent projects: File > New project opens a blank window. Switching trial/file analysis asks to create a new project and retains the original window and files. Pretreatment coexists with either analysis mode. Mode binding persists even when visiting pretreatment.
- Projects save independently; restart/update saves and restores all open project windows. Alignment can rebuild while retaining the pretreatment view.
- Native window-class fallback icons are assigned before the window is shown, in addition to Qt window icons, fixing a remaining generic-taskbar-icon path.
- Total AUC is explicitly named and placed after mean; positive/negative components remain available.
- Interval tables grow/shrink by the actual number of rows, accounting for headers and scrollbars.
- Kinetics permits From=0%; reference crossings use a shaded band with percentage labels. T1/T2/t50 dashed markers are removed from the plot; fitted tau is marked at fit origin + tau.

Validation: 242 source tests passed, including seven project-window and restart tests. Frozen self/workflow/update/pretreatment checks passed, and layout checks passed at exact 100%,125%,150%,175%. Native Windows class-icon handles were verified before showing a source window. Actual installed taskbar appearance must still be confirmed after updating.
