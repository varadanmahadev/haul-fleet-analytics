"""Train a model that flags trips likely to run 10+ minutes late, and test it on the last two days."""
import json
import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler
from config import DATA, MODELS, engine
from features import CATEGORICAL, NUMERIC, build, typical_minutes

LATE_MIN, VALID_FROM, TEST_FROM = 10, "2020-07-25", "2020-07-26"
db = engine()
trips = pd.read_sql("SELECT cycle_id, truck, source, destination, route, start_time, end_time, minutes, tonnes FROM trips ORDER BY start_time, cycle_id", db)
trips["minutes"] = trips.minutes.astype(float)
cycles, delays = pd.read_sql("SELECT * FROM cycles", db), pd.read_sql("SELECT * FROM delays", db)


def prepare(cutoff):
    """Typical times and labels are set from trips that finished before the cutoff."""
    t = trips.copy()
    train = (t.end_time < cutoff).to_numpy()
    t["typical_min"] = typical_minutes(t, train)
    return t, build(t, cycles, delays), (t.minutes - t.typical_min > LATE_MIN).astype(int), train


def boosted(leaves, leaf_size, rounds):
    enc = ColumnTransformer([("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=np.nan, min_frequency=20), CATEGORICAL)], remainder="passthrough")
    return make_pipeline(enc, HistGradientBoostingClassifier(learning_rate=0.04, max_iter=rounds, max_leaf_nodes=leaves, min_samples_leaf=leaf_size,
                                                            l2_regularization=5, categorical_features=[0, 1], random_state=0))


def logistic():
    num = make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler())
    enc = ColumnTransformer([("num", num, NUMERIC), ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=20), CATEGORICAL)])
    return make_pipeline(enc, LogisticRegression(C=0.3, max_iter=2000))


candidates = {"Logistic regression": logistic} | {
    f"Gradient boosting ({l} leaves, {r} rounds)": (lambda l=l, m=m, r=r: boosted(l, m, r)) for l, m, r in [(6, 80, 150), (6, 80, 300), (12, 80, 150), (12, 80, 300)]}

# choose the model on 25 July, without looking at the test days
t, x, y, train = prepare(VALID_FROM)
valid = ((t.start_time >= VALID_FROM) & (t.start_time < TEST_FROM)).to_numpy()
val_scores = {k: average_precision_score(y[valid], f().fit(x[train], y[train]).predict_proba(x[valid])[:, 1]) for k, f in candidates.items()}
best = max(val_scores, key=val_scores.get)

# refit on 20 to 25 July, then score the last two days once
t, x, y, train = prepare(TEST_FROM)
test = (t.start_time >= TEST_FROM).to_numpy()
model = candidates[best]().fit(x[train], y[train])
p, yt = model.predict_proba(x[test])[:, 1], y[test].to_numpy()
rate = y[train].groupby(t.route[train]).agg(["mean", "size"])
rule = t.route[test].map(rate["mean"][rate["size"] >= 20]).fillna(y[train].mean()).to_numpy()


def scores(name, s):
    top = np.argsort(-s, kind="stable")[: len(s) // 10]
    return {"model": name, "auc": roc_auc_score(yt, s), "average_precision": average_precision_score(yt, s),
            "late_rate_in_top_10pct": yt[top].mean(), "late_trips_found_in_top_10pct": yt[top].sum() / yt.sum()}


other = "Logistic regression" if best != "Logistic regression" else max((k for k in val_scores if k != best), key=val_scores.get)
compare = pd.DataFrame([scores("Route late rate (no model)", rule), scores(other, candidates[other]().fit(x[train], y[train]).predict_proba(x[test])[:, 1]), scores(best, p)])
rng = np.random.default_rng(0)
boot = [roc_auc_score(yt[i], p[i]) for i in (rng.integers(0, len(yt), len(yt)) for _ in range(500))]

imp = permutation_importance(model, x[test], yt, scoring="roc_auc", n_repeats=10, random_state=0)
importance = pd.DataFrame({"feature": x.columns, "auc_drop": imp.importances_mean}).sort_values("auc_drop", ascending=False)
o = np.argsort(-p, kind="stable")
lost = np.clip((t.minutes - t.typical_min)[test].to_numpy(), 0, None) * yt
gains = pd.DataFrame([{"trips_flagged_pct": q, "late_trips_found_pct": 100 * yt[o[: int(len(o) * q / 100)]].sum() / yt.sum(),
                       "lost_time_covered_pct": 100 * lost[o[: int(len(o) * q / 100)]].sum() / lost.sum()} for q in range(0, 101, 5)])
frac, mean_p = calibration_curve(yt, p, n_bins=8, strategy="quantile")

pred = t.loc[test, ["cycle_id", "truck", "route", "source", "destination", "start_time", "minutes", "typical_min"]].assign(risk=p, late=yt)
pred["risk_band"] = np.select([pred.risk.rank(ascending=False, method="first") <= len(pred) * 0.1, pred.risk.rank(ascending=False, method="first") <= len(pred) * 0.3], ["High", "Medium"], "Low")
pred = pd.concat([pred, x.loc[test, [c for c in NUMERIC if c != "typical_min"]]], axis=1)

metrics = {"chosen_model": best, "validation_average_precision": val_scores, "train_trips": int(train.sum()), "test_trips": int(test.sum()), "test_late_rate": float(yt.mean()),
           "auc_95_interval": [float(v) for v in np.quantile(boot, [0.025, 0.975])], "brier": brier_score_loss(yt, p), "brier_no_model": brier_score_loss(yt, np.full(len(yt), y[train].mean())),
           "mean_predicted": float(p.mean()), "calibration": [{"predicted": float(a), "actual": float(b)} for a, b in zip(mean_p, frac)]}
high_cut = float(pred.loc[pred.risk_band == "High", "risk"].min()); medium_cut = float(pred.loc[pred.risk_band == "Medium", "risk"].min())
metrics |= {"high_cut": high_cut, "medium_cut": medium_cut}
r = t[train].groupby(["source", "destination"]).agg(typical_min=("typical_min", "first"), trips=("minutes", "size")).reset_index()
typical_row = x[train][NUMERIC].median().to_dict()
MODELS.mkdir(exist_ok=True)
joblib.dump({"model": model, "routes": r[r.trips >= 20], "defaults": typical_row, "high_cut": high_cut, "medium_cut": medium_cut}, MODELS / "late_trip_model.joblib", compress=3)
(MODELS / "metrics.json").write_text(json.dumps(metrics, indent=2))
compare.round(4).to_csv(MODELS / "comparison.csv", index=False); importance.round(5).to_csv(MODELS / "importance.csv", index=False)
gains.round(1).to_csv(MODELS / "gains.csv", index=False); pred.round({c: 4 for c in pred.select_dtypes("number").columns}).to_csv(DATA / "test_predictions.csv", index=False)
print(compare.round(3).to_string(index=False)); print(importance.to_string(index=False)); print(json.dumps(metrics, indent=1)); print(gains.iloc[:8].round(1).to_string(index=False))
