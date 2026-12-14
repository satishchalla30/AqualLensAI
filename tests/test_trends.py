import pandas as pd

from aqualens.trends import BODIES, body_summary, generate_demo_history, merge_live, trend_slope


def test_demo_history_covers_bodies_and_declines():
    df = generate_demo_history(end="2026-11-28")
    assert set(df["water_body"]) == set(BODIES) and len(df) > 1500
    assert df["time"].min().year == 2016 and df["wqi"].between(0, 100).all()
    summary = body_summary(df).set_index("water_body")
    assert (summary["slope_per_year"] < 0).all() and (summary["change"] < 0).all()
    assert trend_slope(df[df["water_body"] == "Thirumanahalli Lake"]) < trend_slope(df[df["water_body"] == "Jakkur Lake"])


def test_demo_history_is_deterministic():
    assert generate_demo_history(end="2020-01-01").equals(generate_demo_history(end="2020-01-01"))


def test_merge_live_keeps_unmatched_locations_as_own_series():
    demo = generate_demo_history(end="2017-01-01")
    live = pd.DataFrame([
        dict(location="belandur lake", captured_at="2026-11-28T08:55:00", assessed_at="2026-11-28T09:00:00+00:00", turbidity_ntu=48, ph=7.6, tds_mg_l=1900, wqi=58, status="Fair"),
        dict(location="Unknown Pond", captured_at=None, assessed_at="2026-11-28T09:00:00+00:00", turbidity_ntu=1, ph=7, tds_mg_l=100, wqi=100, status="Excellent"),
    ])
    merged = merge_live(demo, live)
    assert len(merged) == len(demo) + 2 and merged["source"].str.startswith("Live").sum() == 2
    assert "Unknown Pond" in set(merged["water_body"]) and "Belandur Lake" in set(merged["water_body"])
