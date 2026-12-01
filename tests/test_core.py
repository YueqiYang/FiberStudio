from dataclasses import replace
import json

import numpy as np
import pandas as pd
import pytest

from fiberstudio.core import (Settings, Source, analyze, detect_events, export_analysis,
                              interpolate, read_table, summarize)


def source(name="animal", dt=.1, end=30, events=None, signal=None):
    t = np.round(np.arange(0, end + dt / 2, dt), 8)
    ev = np.zeros(len(t), dtype=int)
    for start, stop, code in events or [(10, 10.5, 1), (20, 20.5, 2)]:
        ev[(t >= start) & (t < stop)] = code
    y = np.full(len(t), 100.) if signal is None else signal(t)
    frame = pd.DataFrame({"clock": t, "470": y, "ttl": ev})
    return Source(f"{name}.csv", frame, "clock", "ttl", ["470"], animal=name)


def settings(**kw):
    return Settings(baseline_start=-2, baseline_end=0, window_start=-2, window_end=4, step=.1, **kw)


def test_event_runs_and_code_changes():
    t = np.arange(9.)
    ev = np.array([0, 1, 1, 2, 2, 0, 1, 1, 0])
    result = detect_events(t, ev)
    assert [e["row"] for e in result] == [1, 3, 6]
    assert [e["code"] for e in result] == [1, 2, 1]


def test_trial_dff_exact_baseline_and_sem():
    def signal(t):
        y = np.full(len(t), 100.)
        y[(t >= 10) & (t < 14)] = 110
        y[(t >= 20) & (t < 24)] = 130
        return y
    result = analyze([source(signal=signal)], settings())
    c = result.channels["470 | dff"]
    zero = np.flatnonzero(c.time == 0)[0]
    np.testing.assert_allclose(c.matrix[:, zero], [.1, .3])
    assert c.mean[zero] == pytest.approx(.2)
    assert c.sem[zero] == pytest.approx(.1)
    assert c.n[zero] == 2
    assert c.metadata[0]["baseline_n"] == 20  # End at event is excluded.


def test_trial_and_shared_baseline():
    src = source(signal=lambda t: np.where(t < 15, 100., 200.))
    own = analyze([src], settings()).channels["470 | dff"]
    shared = analyze([src], replace(settings(), baseline_mode="shared")).channels["470 | dff"]
    full = analyze([src], replace(settings(), baseline_mode="pre_first")).channels["470 | dff"]
    assert [x["f0"] for x in own.metadata] == [100., 200.]
    assert [x["f0"] for x in shared.metadata] == [100., 100.]
    assert [x["baseline_n"] for x in full.metadata] == [100, 100]


def test_shared_anchor_does_not_change_when_first_event_unchecked():
    src = source(signal=lambda t: np.where(t < 15, 100., 200.))
    src.selected_events = [1]
    c = analyze([src], replace(settings(), baseline_mode="shared")).channels["470 | dff"]
    assert c.metadata[0]["f0"] == 100
    assert c.metadata[0]["onset_s"] == 20


def test_file_mode_first_matching_selected_event_and_pass_through():
    a = source("a", signal=lambda t: t)
    b = source("b", dt=.2, signal=lambda t: t)
    s = settings(mode="files", input_kind="dff", event_codes="2")
    c = analyze([a, b], s).channels["470 | dff"]
    assert len(c.labels) == 2
    assert [m["onset_s"] for m in c.metadata] == [20, 20]
    np.testing.assert_allclose(c.mean, 20 + c.time)
    np.testing.assert_allclose(c.sem, 0, atol=1e-12)


def test_z_pass_through_does_not_need_baseline():
    src = source(signal=lambda t: t / 3)
    s = settings(mode="files", input_kind="z")
    s.baseline_start, s.baseline_end = 99, -99  # Irrelevant for already normalized z-score.
    c = analyze([src], s).channels["470 | z"]
    np.testing.assert_allclose(c.matrix[0], (10 + c.time) / 3)
    assert np.isnan(c.sem).all()


def test_optional_z_uses_sample_sd_of_input_baseline():
    src = source(signal=lambda t: 100 + t)
    c = analyze([src], settings(calculate_z=True)).channels["470 | z"]
    baseline = src.frame.loc[(src.frame.clock >= 8) & (src.frame.clock < 10), "470"].to_numpy()
    zero = np.flatnonzero(c.time == 0)[0]
    assert c.matrix[0, zero] == pytest.approx((110 - baseline.mean()) / baseline.std(ddof=1))


def test_z_from_existing_dff():
    src = source(signal=lambda t: .01 * t)
    s = settings(mode="files", input_kind="dff", calculate_z=True)
    result = analyze([src], s)
    assert set(result.channels) == {"470 | dff", "470 | z"}
    baseline = src.frame.loc[(src.frame.clock >= 8) & (src.frame.clock < 10), "470"]
    c = result.channels["470 | z"]
    zero = np.flatnonzero(c.time == 0)[0]
    assert c.matrix[0, zero] == pytest.approx((.1 - baseline.mean()) / baseline.std(ddof=1))


def test_no_gap_bridging_or_extrapolation():
    t = np.array([0., 1., 2., 3., 20., 21.])
    y = np.array([0., 1., np.nan, 3., 20., 21.])
    target = np.array([-1., .5, 1.5, 2., 2.5, 10., 20., 20.5, 22.])
    out = interpolate(target, t, y, 5)
    assert np.isnan(out[[0, 2, 3, 4, 5, 8]]).all()
    np.testing.assert_allclose(out[[1, 6, 7]], [.5, 20., 20.5])


def test_coverage_and_time_varying_n():
    a = source("a", end=30)
    b = source("b", end=12)
    s = settings(mode="files", input_kind="dff")
    c = analyze([a, b], s).channels["470 | dff"]
    assert c.n[0] == 2 and c.n[-1] == 1
    assert np.isnan(c.sem[-1])
    complete = analyze([a, b], replace(s, coverage="complete")).channels["470 | dff"]
    assert complete.n[-1] == 0
    assert np.isnan(complete.matrix[:, -1]).all()


def test_invalid_or_incomplete_baselines_are_logged():
    src = source(events=[(1, 1.5, 1), (10, 10.5, 1)])
    r = analyze([src], settings())
    assert len(r.channels["470 | dff"].labels) == 1
    assert any("incomplete baseline" in w for w in r.warnings)
    src.frame.loc[src.frame.clock == 8.5, "470"] = np.nan
    with pytest.raises(ValueError, match="No valid results"):
        analyze([src], settings())


def test_zero_baseline_and_constant_z():
    zero = source(signal=lambda t: np.zeros_like(t))
    with pytest.raises(ValueError, match="F0"):
        analyze([zero], settings())
    result = analyze([source()], settings(calculate_z=True))
    assert list(result.channels) == ["470 | dff"]
    assert any("SD = 0" in w for w in result.warnings)


def test_bad_time_and_events_and_codes():
    src = source()
    src.frame.loc[1, "clock"] = 0
    with pytest.raises(ValueError, match="strictly increasing"):
        analyze([src], settings())
    src = source()
    src.frame["ttl"] = src.frame["ttl"].astype(float)
    src.frame.loc[1, "ttl"] = .5
    with pytest.raises(ValueError, match="nonnegative integers"):
        analyze([src], settings())
    with pytest.raises(ValueError):
        analyze([source()], settings(event_codes="0"))


def test_grid_includes_exact_zero_and_multiple_signals():
    src = source()
    src.frame["Ratio"] = 50.
    src.signals.append("Ratio")
    s = replace(settings(), window_start=-1.03, window_end=2.07)
    result = analyze([src], s)
    assert set(result.channels) == {"470 | dff", "Ratio | dff"}
    assert 0. in result.channels["470 | dff"].time
    assert len(result.channels["470 | dff"].time) == 31


def test_summarize_missing_values():
    mean, sem, sd, n = summarize(np.array([[1., np.nan, np.nan], [3., 4., np.nan]]))
    np.testing.assert_allclose(mean[:2], [2, 4])
    assert sem[0] == 1 and np.isnan(sem[1:]).all()
    np.testing.assert_equal(n, [2, 1, 0])


@pytest.mark.parametrize("extension,sep", [("csv", ","), ("txt", "\t"), ("xlsx", None)])
def test_import_formats_and_export(tmp_path, extension, sep):
    src = source()
    path = tmp_path / f"data.{extension}"
    if extension == "xlsx":
        src.frame.to_excel(path, index=False, sheet_name="Recording")
    else:
        src.frame.to_csv(path, sep=sep, index=False, encoding="utf-8-sig")
    frame = read_table(path)
    assert list(frame.columns) == list(src.frame.columns)
    np.testing.assert_allclose(frame.to_numpy(), src.frame.to_numpy())
    r = analyze([src], settings())
    folder = tmp_path / "export"
    stems = export_analysis(r, folder)
    aligned = pd.read_csv(folder / f"{stems[0]}_aligned.csv")
    np.testing.assert_allclose(aligned.iloc[:, 1:].to_numpy().T, r.channels["470 | dff"].matrix)
    assert json.loads((folder / "analysis.json").read_text(encoding="utf-8"))["settings"]["input_kind"] == "raw"
    with pytest.raises(FileExistsError):
        export_analysis(r, folder)
