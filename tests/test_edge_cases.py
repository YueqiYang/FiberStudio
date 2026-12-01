import numpy as np
import pandas as pd
import pytest

from fiberstudio.core import Settings, Source, analyze


def test_file_mode_baseline_follows_manual_alignment_override():
    t = np.arange(0., 40., .1)
    events = np.zeros(len(t), dtype=int)
    events[(t >= 10) & (t < 11)] = 1
    events[(t >= 30) & (t < 31)] = 1
    signal = np.where(t < 20, 100., 200.)
    src = Source("a.csv", pd.DataFrame(dict(t=t, e=events, f=signal)), "t", "e", ["f"], selected_events=[1])
    for mode in ("trial", "shared"):
        s = Settings(mode="files", baseline_mode=mode, baseline_start=-2, window_start=-2, window_end=3)
        c = analyze([src], s).channels["f | dff"]
        assert c.metadata[0]["onset_s"] == pytest.approx(30)
        assert c.metadata[0]["f0"] == 200
    s.baseline_mode = "pre_first"
    c = analyze([src], s).channels["f | dff"]
    assert c.metadata[0]["baseline_end_s"] == pytest.approx(30)
    assert c.metadata[0]["baseline_n"] == 300


@pytest.mark.parametrize("unit,factor", [("ms", 1000), ("s", 1), ("min", 1/60), ("h", 1/3600)])
def test_source_time_units_do_not_change_alignment(unit, factor):
    t = np.arange(0., 20., .1)
    e = np.where((t >= 10) & (t < 11), 1, 0)
    src = Source("a.csv", pd.DataFrame(dict(t=t*factor, e=e, f=t)), "t", "e", ["f"])
    s = Settings(mode="files", input_kind="dff", time_unit=unit, window_start=-2, window_end=3)
    c = analyze([src], s).channels["f | dff"]
    np.testing.assert_allclose(c.mean, 10+c.time)


def test_optional_z_baseline_failure_preserves_existing_dff():
    t = np.arange(0., 20., .1)
    e = np.where((t >= 1) & (t < 2), 1, 0)
    src = Source("a.csv", pd.DataFrame(dict(t=t, e=e, f=t/100)), "t", "e", ["f"])
    s = Settings(mode="files", input_kind="dff", baseline_start=-30, baseline_end=0,
                 window_start=0, window_end=3, calculate_z=True)
    result = analyze([src], s)
    assert list(result.channels) == ["f | dff"]
    np.testing.assert_allclose(result.channels["f | dff"].mean, (1+result.channels["f | dff"].time)/100)
    assert any("input retained" in warning for warning in result.warnings)
