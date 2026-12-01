"""Generate explicitly synthetic demonstrations (not experimental recordings)."""
from dataclasses import asdict
from pathlib import Path
import json
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fiberstudio.core import Settings

base = Path(__file__).resolve().parents[1] / "demo"
base.mkdir(exist_ok=True)
rng = np.random.default_rng(20261105)


def project(settings, entries, name):
    (base / name).write_text(json.dumps(dict(format="fiberstudio-project", version=1,
        settings=asdict(settings), sources=entries,
        view=dict(language="zh", display_unit="s", individuals=True, palette="slate", auto_color=True,
                  color_min=-.1, color_max=.3, formats=["png"])), ensure_ascii=False, indent=2), encoding="utf-8")


def entry(path, time, event, signals, animal):
    return dict(path=path, time_col=time, event_col=event, signals=signals, sheet=None,
                selected_events=None, included=True, animal=animal)


t = np.arange(0, 450, .1)
events = np.zeros(len(t), dtype=int)
f470 = 1000 + rng.normal(0, 3, len(t))
ratio = 2 + rng.normal(0, .007, len(t))
for i, onset in enumerate(np.arange(45, 410, 40)):
    code = 1 if i % 3 else 2
    events[(t >= onset) & (t < onset + .5)] = code
    x = t - onset
    response = np.where(x >= 0, np.exp(-np.maximum(x, 0) / 8) * (1 - np.exp(-np.maximum(x, 0) / .8)), 0)
    amplitude = rng.uniform(80, 210)
    f470 += amplitude * response
    ratio += amplitude * .0015 * response
pd.DataFrame({"Time(s)": t, "470": f470, "Ratio": ratio, "Events": events}).to_csv(base / "synthetic_trials.csv", index=False)
project(Settings(baseline_start=-10, window_start=-10, window_end=25, step=.1, calculate_z=True),
        [entry("synthetic_trials.csv", "Time(s)", "Events", ["470", "Ratio"], "Synthetic session")], "single_project.json")

entries = []
for animal in range(1, 6):
    dt = .1 if animal % 2 else .2
    t = np.arange(0, 650 - animal * 8, dt)
    onset = 80 + animal * 4
    x = t - onset
    events = np.zeros(len(t), dtype=int)
    events[(t >= onset) & (t < onset + 1)] = 1
    events[(t >= onset + 250) & (t < onset + 251)] = 2
    response = np.where(x >= 0, np.exp(-np.maximum(x, 0) / 120) * (1 - np.exp(-np.maximum(x, 0) / 10)), 0)
    dff = rng.uniform(.12, .22) * response + rng.normal(0, .003, len(t))
    file = f"synthetic_animal_{animal:02d}.csv"
    pd.DataFrame({"Time": t, "PVN": dff, "CA1": .6 * dff + rng.normal(0, .004, len(t)), "Events": events}).to_csv(base / file, index=False)
    entries.append(entry(file, "Time", "Events", ["PVN", "CA1"], f"Animal {animal:02d}"))
project(Settings(mode="files", input_kind="dff", baseline_start=-30, window_start=-60, window_end=600, step=.5), entries, "multi_project.json")
print(base)
