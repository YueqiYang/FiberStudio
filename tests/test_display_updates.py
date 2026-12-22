from types import SimpleNamespace
import numpy as np
import pytest

from fiberstudio.core import ChannelResult, parse_marker_selection, export_analysis, Settings
from fiberstudio.plots import heat_row_labels, mean_figure, result_panels


@pytest.mark.parametrize("text,expected", [("1,2,3", [0,1,2]), ("1-5", [0,1,2,3,4]),
    ("1-2,4-5", [0,1,3,4]), ("2,1-3,2", [0,1,2]), ("", []), ("all", list(range(8)))])
def test_marker_ranges(text, expected):
    assert parse_marker_selection(text, 8) == expected


@pytest.mark.parametrize("text", ["0", "9", "4-2", "1,,2", "a", "-1"])
def test_invalid_marker_ranges_do_not_silently_clip(text):
    with pytest.raises(ValueError):
        parse_marker_selection(text, 8)


def test_heat_labels_do_not_expose_event_ids_or_codes():
    channel = SimpleNamespace(labels=["a · E1 [1]", "a · E3 [2]"],
        metadata=[dict(file="a.csv", animal="Mouse A"), dict(file="a.csv", animal="Mouse A")])
    assert heat_row_labels(channel, "en", "trials") == ["Trial 1", "Trial 2"]
    assert heat_row_labels(channel, "en", "files") == ["Mouse A", "Mouse A"]


def test_mean_figure_has_no_valid_n_subplot():
    channel = ChannelResult(name="Ratio", metric="dff", time=np.array([-1.,0.,1.]),
        metadata=[{}], sd=np.zeros(3), n=np.ones(3,dtype=int),
        matrix=np.array([[0.,1.,0.]]), mean=np.array([0.,1.,0.]), sem=np.array([.1,.1,.1]), labels=["a"])
    figure = mean_figure(channel, lang="en")
    assert len(figure.axes) == 1
    assert figure.axes[0].get_xlabel() == "Time (s)"


@pytest.mark.parametrize("unit,factor", [("ms", .001), ("s", 1), ("min", 60), ("h", 3600)])
def test_export_time_units_preserve_signal_and_source_times(tmp_path, unit, factor):
    import json
    import pandas as pd
    channel = SimpleNamespace(time=np.array([-60., 0., 120.]), labels=["Animal A"],
        matrix=np.array([[.1, .2, .3]]), mean=np.array([.1, .2, .3]), sem=np.array([.01]*3),
        sd=np.array([.02]*3), n=np.array([4]*3),
        metadata=[dict(onset_s=120., baseline_start_s=90., baseline_end_s=120., event_code=2, f0=100.)])
    result = SimpleNamespace(channels={"Ratio | dff": channel}, settings=Settings(), sources=[], warnings=[])
    folder = tmp_path / unit
    export_analysis(result, folder, time_unit=unit)
    aligned = pd.read_csv(next(folder.glob("*_aligned.csv")))
    summary = pd.read_csv(next(folder.glob("*_summary.csv")))
    metadata = pd.read_csv(next(folder.glob("*_metadata.csv")))
    np.testing.assert_allclose(aligned[f"Time({unit})"], channel.time / factor)
    np.testing.assert_allclose(summary[f"time_{unit}"], channel.time / factor)
    np.testing.assert_allclose(summary["mean"], channel.mean)
    assert metadata[f"onset_{unit}"][0] == pytest.approx(120 / factor)
    assert metadata[f"baseline_start_{unit}"][0] == pytest.approx(90 / factor)
    assert metadata["event_code"][0] == 2 and metadata["f0"][0] == 100
    assert channel.metadata[0]["onset_s"] == 120
    np.testing.assert_equal(channel.time, [-60., 0., 120.])
    assert json.loads((folder / "analysis.json").read_text(encoding="utf-8"))["export_time_unit"] == unit


def test_mean_panels_stack_in_channel_order_and_convert_axis_units():
    from matplotlib.figure import Figure
    channel = ChannelResult(name="Ratio", metric="dff", time=np.array([-1.,0.,1.]),
        metadata=[{}], sd=np.zeros(3), n=np.ones(3,dtype=int),
        matrix=np.array([[0.,1.,0.]]), mean=np.array([0.,1.,0.]), sem=np.array([.1,.1,.1]), labels=["a"])
    fig = result_panels({"second": channel, "first": channel}, Figure(), unit="ms")
    assert [ax._channel_key for ax in fig.axes] == ["second", "first"]
    assert fig.axes[0].get_subplotspec().rowspan.start == 0
    assert fig.axes[1].get_subplotspec().rowspan.start == 1
    assert all(ax.get_subplotspec().get_gridspec().ncols == 1 for ax in fig.axes)
    np.testing.assert_equal(fig.axes[0].lines[0].get_xdata(), [-1000., 0., 1000.])
