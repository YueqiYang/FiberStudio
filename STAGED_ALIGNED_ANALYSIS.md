# Staged aligned analysis and group comparisons

Included in the 0.6.2 release prepared on 2026-11-07. Installed-app handoff occurs when the user selects Restart Fiber Studio.

## Aligned analysis

Single-file trials and multiple-file alignments now expose a shared downstream analysis workspace. Independent checkboxes enable individual curves, the grand mean, or both. Each individual curve retains its source file, animal and alignment-event identity. Statistics use aligned time in seconds and existing normalized matrices without repeating normalization.

The workspace reuses interval statistics (typed/cursor boundaries), kinetic properties with fit previews, condition comparisons and cross-correlation previews. Grand-mean outputs are descriptive and excluded from inferential group comparisons. Individual-curve cross-correlations and mean-curve cross-correlations remain separate. Check states, metadata, statistics, kinetic results and comparison settings persist in projects.

## Group comparisons

- Independent groups: Welch ANOVA with Games–Howell; one-way ANOVA with Tukey–Kramer or Dunnett against a selected control; Kruskal–Wallis with Dunn–Holm.
- Repeated measures: one-factor repeated-measures ANOVA with Greenhouse–Geisser correction and paired t–Holm; Friedman with paired Wilcoxon–Holm.
- Two conditions: Welch/Student t, Mann–Whitney U, paired t or Wilcoxon as appropriate.
- Conditions can come from metadata, analysis windows or event labels/codes. Interval summaries and kinetic summaries are supported; unreliable tau estimates are excluded.
- Trials average within a session; sessions receive equal weight within each animal/condition. Repeated measures use complete subjects, report exclusions and reject insufficient N. Shared animals cannot be passed as independent groups.
- Omnibus, post-hoc, effect-size, confidence-interval and descriptive tables are separate and copyable. Correction scope is explicit, including additional Holm correction across strata. This implements one-factor designs, not factorial interactions or mixed-effects models.

## Validation

The final full regression passed 213 tests. Tests cover simultaneous individual/mean selection, project restoration, file-mode animal identity, preserved event identities, one-animal inference rejection and unestimable variance. Numerical references include SciPy and independent statsmodels calculations. The frozen self, workflow, update and pretreatment checks all passed.

The A78 pretreatment export was read without modification: 6 channels, 3 aligned trials plus mean (24 interval-statistic rows), and file-mode trace plus mean (12 rows). Subject N remained 1.

## Preliminary package-size audit

Published 0.6.1 ZIP: 119,113,950 bytes (113.6 MiB). Portable folder: 268.39 MiB. Qt contributes 75.70 MiB; SciPy 59.09 MiB plus its BLAS library 19.22 MiB; NumPy BLAS 19.89 MiB; pandas 17.24 MiB. Application Python source is approximately 0.60 MiB before compression.

Business-code cleanup alone cannot halve the archive. Dependency pruning requires a separate build and full frozen validation; no dependencies have been removed. The requested post-update size reduction remains an audit target, not an achieved reduction.
