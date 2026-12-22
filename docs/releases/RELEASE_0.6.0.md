# Fiber Studio 0.6.0

New Experiment analysis page (pretreatment mode):
- Animal/session/condition metadata, equal session weighting within animal, trial-to-session averaging.
- Paired t / independent Welch comparison, B-A difference, 95% CI, Cohen dz / Hedges g, BH q across the run. Shared animals cannot be treated as independent groups. Constant or insufficient data produce undefined inference.
- Window-based MAD transient detection with distance/prominence controls, amplitudes, half-prominence widths, counts and valid-time rates. Threshold is calculated over the chosen window (not adaptive).
- Within-recording Pearson/Spearman lag relationships, zero-lag and absolute-maximum correlation summary, overlap sample counts. Positive lag means B follows A. No sample-level p values. Select a pair to inspect its lag curve.
- RWD onset/offset/duration table. Interval statistics optionally align to offset, filter minimum duration and exclude windows with another event onset.
- Invalid OUTPUT intervals with reason in Curve processing; NaN masking before smoothing/decimation, retained gaps in integration. This does not exclude raw samples from earlier bleaching or motion fitting.
- Optional anti-alias low-pass before decimation for uniformly sampled data.
- Research tables and metadata persist in projects and can be copied. They are not added to ordinary result exports.

Validation: real A78 Fluorescence.csv (47,626 rows, three event onsets), all five bleach models, three smoothers, ratio/regression/difference, normalized export/import and subsequent trial/file workflows. Real research GUI computed 15 pairs from six normalized signals, lag curves, transients, RWD durations and project roundtrip. Animal comparison verified with synthetic known-effect data; one real animal cannot validate biological group inference.

Scope: this release does not implement mixed models/FLMM, whole-waveform significance, behavioral video synchronization or causal inference. Existing ordinary analysis modes remain unchanged; the new research tools operate on pretreatment outputs.

Final validation: frozen self/workflow/update/pretreatment checks passed. Qt DPR 1.0, 1.25, 1.5, 1.75 layout checks and real-data research UI checks passed. Fixed automatic Ratio channel-name persistence to prevent channel switching invalidating computed outputs.
