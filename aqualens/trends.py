"""Demonstration multi-year history for the demo water bodies, plus trend helpers.

The generated data is synthetic (seeded, deterministic) and exists only to demonstrate the dashboard.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from .schemas import Sensors, status_for_score
from .wqi import calculate_wqi

CUE_COLUMNS = ["garbage", "algae", "mud", "foam", "oil"]
# start/end sensor levels (turbidity NTU, pH, TDS mg/L), trajectory exponent, cue probabilities start -> end
BODIES: dict[str, dict] = {
    "Thirumanahalli Lake": dict(t=(8, 35), ph=(7.8, 9.2), tds=(450, 850), gamma=1.3, algae_season=True,
                                cues=dict(garbage=(.10, .70), algae=(.10, .80), mud=(.10, .30), foam=(.01, .08), oil=(.01, .12))),
    "Belandur Lake": dict(t=(10, 52), ph=(7.4, 7.6), tds=(600, 2100), gamma=1.6, algae_season=False,
                          cues=dict(garbage=(.15, .50), algae=(.10, .30), mud=(.20, .50), foam=(.02, .70), oil=(.01, .45))),
    "Jakkur Lake": dict(t=(0.8, 2.5), ph=(7.2, 7.3), tds=(200, 260), gamma=1.0, algae_season=False,
                        cues=dict(garbage=(.02, .08), algae=(.05, .12), mud=(.02, .10), foam=(.00, .02), oil=(.00, .02))),
    "Hebbal Lake": dict(t=(6, 62), ph=(7.4, 7.0), tds=(300, 480), gamma=1.2, algae_season=False,
                        cues=dict(garbage=(.10, .30), algae=(.05, .15), mud=(.15, .80), foam=(.01, .10), oil=(.01, .10))),
}
BODY_COLORS = {"Thirumanahalli Lake": "#2fae7a", "Belandur Lake": "#8a5cc7", "Jakkur Lake": "#1B9AAA", "Hebbal Lake": "#b5733a"}
CUE_LABELS = {"garbage": "Garbage", "algae": "Green water / algae", "mud": "Muddy", "foam": "Foam / soap", "oil": "Oil sheen"}
STATUS_ORDER = ["Excellent", "Good", "Fair", "Poor", "Very Poor"]
RATING_ORDER = ["Terrible", "Poor", "Fair", "Good", "Very good"]
EXTRA_COLORS = ["#d6336c", "#4263eb", "#f08c00", "#0ca678", "#7048e8", "#e8590c", "#1098ad", "#5c940d"]
LIVE_TYPES = ["Image + sensor", "Image only", "Sensor only"]


def body_color(name: str) -> str:
    if name in BODY_COLORS:
        return BODY_COLORS[name]
    return EXTRA_COLORS[sum(map(ord, name)) % len(EXTRA_COLORS)]


def generate_demo_history(start: str = "2016-01-01", end: str | date | None = None, seed: int = 42) -> pd.DataFrame:
    """Weekly readings per water body with a declining trend, monsoon turbidity peaks and recurring cue sightings."""
    rng = np.random.default_rng(seed)
    end_ts = pd.Timestamp(end or date.today())
    weeks = pd.date_range(start, end_ts, freq="7D")
    rows = []
    for body, p in BODIES.items():
        n = len(weeks)
        for i, week in enumerate(weeks):
            if rng.random() < .05:
                continue
            x = (i / max(n - 1, 1)) ** p["gamma"]
            day = week + pd.Timedelta(hours=int(rng.integers(7, 12)), minutes=int(rng.integers(0, 60)), days=int(rng.integers(0, 3)))
            monsoon = np.exp(-((week.dayofyear - 210) / 45) ** 2)
            bloom = np.exp(-((week.dayofyear - 105) / 40) ** 2) if p["algae_season"] else 0
            t = (p["t"][0] + (p["t"][1] - p["t"][0]) * x) * (1 + .45 * monsoon) * rng.lognormal(0, .18)
            tds = (p["tds"][0] + (p["tds"][1] - p["tds"][0]) * x) * (1 - .12 * monsoon) * rng.lognormal(0, .08)
            ph = p["ph"][0] + (p["ph"][1] - p["ph"][0]) * x + .25 * bloom + rng.normal(0, .12)
            sensors = Sensors(turbidity_ntu=round(float(np.clip(t, .1, 300)), 1), ph=round(float(np.clip(ph, 4, 11)), 2), tds_mg_l=round(float(np.clip(tds, 50, 5000))))
            score = calculate_wqi(sensors).index
            row = dict(water_body=body, time=day, turbidity_ntu=sensors.turbidity_ntu, ph=sensors.ph, tds_mg_l=sensors.tds_mg_l, wqi=score, status=status_for_score(score), source="Demo history")
            for cue, (a, b) in p["cues"].items():
                prob = a + (b - a) * x
                if cue == "mud":
                    prob *= 1 + .6 * monsoon
                if cue == "algae":
                    prob *= 1 + .8 * bloom
                row[cue] = bool(rng.random() < min(prob, .95))
            rows.append(row)
    return pd.DataFrame(rows).sort_values(["water_body", "time"]).reset_index(drop=True)


def merge_live(demo: pd.DataFrame, live: pd.DataFrame) -> pd.DataFrame:
    """Append the assessments saved by the app to the demo history. Names matching a demo water body join it; others form their own series."""
    if live is None or live.empty:
        return demo
    names = {b.lower(): b for b in BODIES}
    live = live.copy()
    loc = live["location"].fillna("").str.strip()
    live["water_body"] = loc.str.lower().map(names).fillna(loc).replace("", "Unlabelled sample")
    live = live.dropna(subset=["wqi"])
    if live.empty:
        return demo
    live["time"] = pd.to_datetime(live["captured_at"].fillna(live["assessed_at"]), errors="coerce", utc=True, format="ISO8601").dt.tz_localize(None)
    if "assessment_type" not in live:
        live["assessment_type"] = "Image + sensor"
    live["assessment_type"] = live["assessment_type"].fillna("Image + sensor")
    live["source"] = "Live · " + live["assessment_type"]
    live["wqi"] = live["wqi"].astype(int)
    demo = demo.copy()
    for cue in CUE_COLUMNS:
        demo[cue] = demo[cue].astype(float)
        live[cue] = np.nan
    cols = ["water_body", "time", "turbidity_ntu", "ph", "tds_mg_l", "wqi", "status", "source", *CUE_COLUMNS]
    return pd.concat([demo, live[cols].dropna(subset=["time"])], ignore_index=True).sort_values(["water_body", "time"]).reset_index(drop=True)


def trend_slope(df: pd.DataFrame, column: str = "wqi") -> float:
    """Least-squares change per year."""
    years = (df["time"] - df["time"].min()).dt.days / 365.25
    if len(df) < 2 or years.nunique() < 2:
        return 0.0
    return float(np.polyfit(years, df[column], 1)[0])


def trend_line(df: pd.DataFrame, column: str = "wqi") -> pd.DataFrame:
    years = (df["time"] - df["time"].min()).dt.days / 365.25
    if len(df) < 2 or years.nunique() < 2:
        return df[["time"]].assign(trend=df[column].mean())
    slope, intercept = np.polyfit(years, df[column], 1)
    return pd.DataFrame({"time": df["time"], "trend": slope * years + intercept})


def rolling_mean(df: pd.DataFrame, column: str, window: str = "182D") -> pd.Series:
    return df.set_index("time")[column].rolling(window, min_periods=3).mean().reset_index(drop=True)


def body_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Per water body: first-year vs latest-year average WQI and the yearly slope."""
    rows = []
    for body, g in df.groupby("water_body"):
        g = g.sort_values("time")
        first = g[g["time"] < g["time"].min() + pd.Timedelta(days=365)]["wqi"].mean()
        last = g[g["time"] > g["time"].max() - pd.Timedelta(days=365)]["wqi"].mean()
        rows.append(dict(water_body=body, first_year_avg=first, latest_year_avg=last, change=last - first, slope_per_year=trend_slope(g), readings=len(g)))
    return pd.DataFrame(rows)
