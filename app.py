import json
from pathlib import Path
import joblib
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).parent
TEAL, RUST, GREY = "#0b7a75", "#c8553d", "#b4bcb8"
st.set_page_config(page_title="Late Trip Planner", page_icon="🚚", layout="wide")


@st.cache_resource
def load_model():
    return joblib.load(ROOT / "models/late_trip_model.joblib")


@st.cache_data
def load_data():
    p = pd.read_csv(ROOT / "data/test_predictions.csv", parse_dates=["start_time"])
    return p, pd.read_csv(ROOT / "models/comparison.csv"), pd.read_csv(ROOT / "models/gains.csv"), json.loads((ROOT / "models/metrics.json").read_text())


pack = load_model()
trips, compare, gains, metrics = load_data()
band = lambda r: "High" if r >= pack["high_cut"] else "Medium" if r >= pack["medium_cut"] else "Low"
site = lambda s: str(s).replace("DS_", "").replace("_", " ")

st.title("Late trip planner")
st.write("Estimates which haul-truck trips will run 10 or more minutes over the usual time for their route, before they start.")
board, check, results = st.tabs(["Dispatch board", "Check a trip", "How good is it?"])

with board:
    st.caption("Replay of 26 and 27 July 2020. The model never saw these days in training.")
    a, b, c = st.columns([1, 1, 2])
    day = a.selectbox("Day", sorted(trips.start_time.dt.date.unique()), format_func=lambda d: d.strftime("%d %B %Y"))
    hour = b.selectbox("Hour starting", range(24), index=8, format_func=lambda h: f"{h:02d}:00")
    reveal = c.toggle("Show what really happened")
    now = trips[(trips.start_time.dt.date == day) & (trips.start_time.dt.hour == hour)].sort_values("risk", ascending=False)
    if now.empty:
        st.info("No trips started in this hour. Pick another hour.")
    else:
        k = st.columns(4)
        k[0].metric("Trips starting", len(now))
        k[1].metric("High risk", int((now.risk_band == "High").sum()))
        k[2].metric("Medium risk", int((now.risk_band == "Medium").sum()))
        k[3].metric("Late trips expected", f"{now.risk.sum():.0f}")
        view = pd.DataFrame({"Risk": now.risk_band, "Chance of running late": 100 * now.risk, "Truck": now.truck, "Start": now.start_time.dt.strftime("%H:%M"),
                             "From": now.source.map(site), "To": now.destination.map(site), "Usual minutes": now.typical_min.round(),
                             "Hours since refuel": now.hours_since_refuel.round(), "Recent queue at source (min)": now.source_queue_1h.round(1)})
        if reveal:
            view["Actual minutes"], view["Ran late"] = now.minutes.round(), now.late.map({1: "Yes", 0: "No"})
        st.dataframe(view, hide_index=True, width="stretch", height=430, column_config={
            "Chance of running late": st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=60)})

with check:
    routes = pack["routes"]
    left, right = st.columns([3, 2], gap="large")
    with left:
        c1, c2 = st.columns(2)
        src = c1.selectbox("From", sorted(routes.source.unique()), format_func=site)
        dst = c2.selectbox("To", sorted(routes[routes.source == src].destination), format_func=site)
        refuel = c1.slider("Hours since last refuel", 0, 40, 12)
        queue = c2.slider("Average queue at the source, last hour (minutes)", 0.0, 15.0, 2.0, 0.5)
        n_src = c1.slider("Trucks already working from this source", 0, 25, 6)
        n_dst = c2.slider("Trucks already heading to this destination", 0, 30, 8)
        stopped = c1.selectbox("Shovels or loaders stopped at the source", [0, 1, 2])
        hour_now = c2.slider("Hour of day", 0, 23, 9)
    usual = float(routes[(routes.source == src) & (routes.destination == dst)].typical_min.iloc[0])
    row = {**pack["defaults"], "typical_min": usual, "hours_since_refuel": refuel, "source_queue_1h": queue, "trucks_from_source": n_src,
           "trucks_to_destination": n_dst, "units_stopped": stopped, "hour": hour_now, "source": src, "destination": dst}
    risk = float(pack["model"].predict_proba(pd.DataFrame([row]))[0, 1])
    with right:
        st.metric("Chance of running 10+ minutes late", f"{risk:.0%}")
        st.write(f"**{band(risk)} risk.** The average is about {metrics['test_late_rate']:.0%}. This route usually takes {usual:.0f} minutes.")
        st.caption("Conditions not listed here are set to their usual values. The estimate shows risk, not cause: changing one input on site may not change the outcome by the same amount.")

with results:
    top = compare.iloc[-1]
    k = st.columns(3)
    k[0].metric("Late trips caught by checking the riskiest 10%", f"{top.late_trips_found_in_top_10pct:.0%}")
    k[1].metric("Late rate among those trips", f"{top.late_rate_in_top_10pct:.0%}", f"{top.late_rate_in_top_10pct / metrics['test_late_rate']:.1f}x the average", delta_color="off")
    k[2].metric("AUC on unseen days", f"{top.auc:.2f}", help="0.5 is guessing and 1.0 is perfect")
    fig = go.Figure()
    fig.add_scatter(x=gains.trips_flagged_pct, y=gains.late_trips_found_pct, name="Model", line=dict(color=TEAL, width=3), hovertemplate="Check %{x}% of trips, catch %{y:.0f}% of late ones<extra></extra>")
    fig.add_scatter(x=[0, 100], y=[0, 100], name="Picking at random", line=dict(color=GREY, width=2, dash="dash"), hoverinfo="skip")
    fig.update_layout(height=380, margin=dict(l=10, r=10, t=30, b=10), xaxis_title="Share of trips checked (%)", yaxis_title="Share of late trips caught (%)", legend=dict(orientation="h", y=1.1), plot_bgcolor="white", paper_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig, width="stretch")
    st.dataframe(compare.rename(columns={"model": "Method", "auc": "AUC", "average_precision": "Average precision", "late_rate_in_top_10pct": "Late rate in top 10%", "late_trips_found_in_top_10pct": "Late trips caught in top 10%"}).round(3), hide_index=True, width="stretch")
    st.write(f"Trained on {metrics['train_trips']:,} trips from 20 to 25 July 2020 and tested on {metrics['test_trips']:,} trips from the next two days. Most flagged trips still run on time, so use this to decide where to look first, not to cancel trips.")
    st.caption("The data covers one mine for eight days. Test the model on newer data before relying on it.")
