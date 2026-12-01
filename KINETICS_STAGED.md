# Kinetic properties — 0.6.2

The Transient detection UI is replaced with Kinetic properties. Legacy transient tables remain in project history but are not exposed as a current analysis.

Processed channels: choose final signal, dF/F0/dR/R0, or computed Z-score. All or selected channel names, per-file preview, multiple named recording-time windows, typed bounds or one-shot vertical-cursor assignment. The preview has normal plot navigation, cursors and time-format controls.

Definitions:
- Latency: first directed crossing of a signed Z threshold, relative to window start; rise uses >=, fall <=. Disabled when selected channels lack computed Z. A threshold met at the initial sample is flagged as left-censored. Crossings are linearly interpolated between valid adjacent observations; no bridging NaNs or long gaps.
- Rise/Fall time: low-to-high / high-to-low percentage references of state height (10/90 by default). t50 is elapsed time from window start to the 50% level, not half the 10–90 duration. State levels use first/last 1% endpoint means by default, or min/max, histogram (256 bins, editable), or manual levels. No additional hidden smoothing: inputs are already curve-processed.
- Tau: a positive single-exponential time constant, fitted with a fixed time origin at the first observed sample within the window. Approach-to-plateau uses C + sign*A*(1-exp(-t/tau)); exponential growth uses C + sign*A*exp(t/tau). Display fitted traces, R²/RMSE, parameter SE, and identifiability warning. Flat/unidentifiable signals are not reliable kinetic estimates. Model half-time is tau*ln(2) for approach/decay; this is distinct from observed t50.
- Reference: https://docs.originlab.com/origin-help/gadget-risetime/ and https://docs.originlab.com/origin-help/expdec1-fitfunc/ . These are Origin-style definitions and options, not a claim of bit-identical OriginPro implementation.

Region relationships: normalized cross-correlation r[A(t),B(t+lag)] (Pearson default, optional lagged Spearman). Positive lag means B follows A. All unique pairs among selected columns, regardless of region. Per-lag minimum usable overlap is max(3, 50% of the window grid). Missing data are not bridged. Automatically preview a single pair; all-pair overlay is optional. Mark zero and peak lag, preserve preview when viewing summary tables. Across multiple files, equal-file mean and SEM use a common lag grid and never bridge missing coefficients. No sample-independent significance claims or shuffled baseline are generated.

Layout: compact parameter panel, full-height channel selection on the left, adjustable results/plot splitters. Results, fit traces and cursor state persist in projects. Mathematical results can be copied; no change to ordinary export selection.

Each named window can independently choose Rise or Fall; multiple phases can be calculated together. Correlation preview and result tables use separate output tabs to avoid squeezing the plot; channel selection uses the full side-panel height.

Validation: 198 unit/workflow tests passed. Synthetic rise/decay with tau=2 s recovers tau, t50 and the 10–90/90–10 duration; signed inhibitory latency, gap handling and rounding-tolerant multi-file lag averaging verified. Real Fluorescence.csv: six channels × two independently directed windows produced 12 kinetic rows; 15 channel pairs produced cross-correlation curves. All 12 example-window tau estimates were flagged as poorly constrained, rather than interpreted as reliable fits. Three-mode bilingual controls audit found no residual Chinese controls in English. Included in the 0.6.2 release; installed copies update through Restart Fiber Studio.
