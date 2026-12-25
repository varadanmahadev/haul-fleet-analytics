"""Build model features. Every value uses only what is known when the trip starts."""
import numpy as np
import pandas as pd

HOUR = 3600
NUMERIC = ["typical_min", "hour", "hours_since_refuel", "source_queue_1h", "source_pace_1h", "route_pace_1h", "trucks_from_source",
           "trucks_to_destination", "trucks_on_route", "min_since_load", "units_loading", "units_stopped", "truck_delays_3h"]
CATEGORICAL = ["source", "destination"]
secs = lambda s: pd.to_datetime(s).to_numpy().astype("datetime64[s]").astype("int64")


def typical_minutes(trips, train):
    """Median trip time by route, learned from the training days only. Rare routes use the source median."""
    g = trips[train].groupby("route").minutes
    route = g.median()[g.size() >= 20]
    source = trips[train].groupby("source").minutes.median()
    return trips.route.map(route).fillna(trips.source.map(source)).fillna(trips[train].minutes.median())


def recent_mean(ev_key, ev_time, ev_value, key, now, window):
    """Mean of events with the same key that finished in the last `window` seconds."""
    out = np.full(len(now), np.nan)
    groups = pd.Series(np.arange(len(ev_key))).groupby(np.asarray(ev_key)).indices
    for k, ix in pd.Series(np.arange(len(now))).groupby(np.asarray(key)).indices.items():
        if k not in groups:
            continue
        o = groups[k][np.argsort(ev_time[groups[k]])]
        t, c = ev_time[o], np.r_[0, np.cumsum(ev_value[o])]
        hi, lo = np.searchsorted(t, now[ix], "right"), np.searchsorted(t, now[ix] - window, "left")
        out[ix] = np.where(hi > lo, (c[hi] - c[lo]) / np.maximum(hi - lo, 1), np.nan)
    return out


def in_progress(key, start, end):
    out = np.zeros(len(start))
    for ix in pd.Series(np.arange(len(start))).groupby(np.asarray(key)).indices.values():
        out[ix] = np.searchsorted(np.sort(start[ix]), start[ix], "left") - np.searchsorted(np.sort(end[ix]), start[ix], "right")
    return out


def build(trips, cycles, delays):
    s, e = secs(trips.start_time), secs(trips.end_time)
    x = pd.DataFrame(index=trips.index)
    x["typical_min"], x["hour"] = trips.typical_min, pd.to_datetime(trips.start_time).dt.hour
    x["source"], x["destination"] = trips.source, trips.destination

    delays = delays.assign(s=secs(delays.start_time), e=secs(delays.end_time))
    refuel = {k: np.sort(v.e.to_numpy()) for k, v in delays[delays.cause == "Refuelling"].groupby("machine")}
    starts = {k: np.sort(v.s.to_numpy()) for k, v in delays.groupby("machine")}
    x["hours_since_refuel"], x["truck_delays_3h"] = np.nan, 0.0
    for truck, ix in trips.reset_index(drop=True).groupby("truck").indices.items():
        if truck in refuel:
            j = np.searchsorted(refuel[truck], s[ix], "right") - 1
            x.iloc[ix, x.columns.get_loc("hours_since_refuel")] = np.where(j >= 0, (s[ix] - refuel[truck][np.maximum(j, 0)]) / HOUR, np.nan)
        if truck in starts:
            x.iloc[ix, x.columns.get_loc("truck_delays_3h")] = np.searchsorted(starts[truck], s[ix], "right") - np.searchsorted(starts[truck], s[ix] - 3 * HOUR, "left")

    loads = cycles[(cycles.cycle_type == "loader") & cycles.source.notna() & (cycles.payload_kg > 0)]
    x["source_queue_1h"] = recent_mean(loads.source, secs(loads.end_time), loads.queue_sec.fillna(0).to_numpy() / 60, trips.source, s, HOUR)
    pace = (trips.minutes / trips.typical_min).clip(0, 3).to_numpy()
    x["source_pace_1h"] = recent_mean(trips.source, e, pace, trips.source, s, HOUR)
    x["route_pace_1h"] = recent_mean(trips.route, e, pace, trips.route, s, HOUR)
    x["trucks_from_source"], x["trucks_to_destination"], x["trucks_on_route"] = (in_progress(trips[k], s, e) for k in ("source", "destination", "route"))

    # state of the shovels and loaders that worked at this source in the last hour
    stops = {k: v[["s", "e"]].to_numpy() for k, v in delays.groupby("machine")}
    by_source = {k: (secs(v.end_time), v.machine.to_numpy()) for k, v in loads.assign(_e=secs(loads.end_time)).sort_values("_e").groupby("source")}
    since, units, stopped = np.full(len(s), np.nan), np.zeros(len(s)), np.zeros(len(s))
    for i, (src, now) in enumerate(zip(trips.source, s)):
        if src not in by_source:
            continue
        t, m = by_source[src]
        j = np.searchsorted(t, now, "right")
        if j == 0:
            continue
        since[i] = min((now - t[j - 1]) / 60, 720)
        recent = set(m[np.searchsorted(t, now - HOUR, "left"):j])
        units[i] = len(recent)
        stopped[i] = sum(((stops[u][:, 0] <= now) & (stops[u][:, 1] > now)).any() for u in recent if u in stops)
    x["min_since_load"], x["units_loading"], x["units_stopped"] = since, units, stopped
    return x[NUMERIC + CATEGORICAL]
