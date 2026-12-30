"""
ColdChain Guardian - model training
Trains 3 models on the shipment dataset, picks the best one on validation data,
chooses an alert threshold that keeps recall >= 90%, evaluates ONCE on the test set,
and saves everything the cloud pipeline needs.

Run:  python train.py            (works on a laptop, Cloud Shell or an Azure ML notebook)
"""
import json
import os

import joblib
import matplotlib
import numpy as np
import pandas as pd
import sklearn

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score,
                             precision_recall_curve, precision_score, recall_score,
                             roc_auc_score, roc_curve)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

DATA = os.environ.get("DATA_CSV", "data/shipment-sensor-dataset.csv")
FIG = "report_assets"
SEED = 42
MIN_RECALL = 0.90
TARGET = "silent_failure"

# 15 sensor / shipment features. ID-like category codes (carrier, zones, package type)
# and the anonymous feature_x columns were dropped: they added nothing in cross-validation.
FEATURES = ["transit_days", "door_opens", "temp_mean_c", "temp_max_c", "temp_min_c",
            "temp_std_c", "temp_recovery_rate", "rh_mean", "rh_std", "rh_max",
            "product_volume_l", "fill_ratio", "leg_count", "sensor_gap_hours",
            "vibration_index"]

for d in (FIG, "model", "results", "powerbi"):
    os.makedirs(d, exist_ok=True)

# ------------------------------------------------------------------ 1. load + split
df = pd.read_csv(DATA)
print("rows:", len(df), "| positive rate: %.1f%%" % (100 * df[TARGET].mean()))
X, y = df[FEATURES], df[TARGET]
X_tmp, X_te, y_tmp, y_te = train_test_split(X, y, test_size=0.20, stratify=y, random_state=SEED)
X_tr, X_va, y_tr, y_va = train_test_split(X_tmp, y_tmp, test_size=0.25, stratify=y_tmp, random_state=SEED)
print("train/val/test:", len(X_tr), len(X_va), len(X_te))

# ------------------------------------------------------------------ 2. models
def pipe(clf, scale=False):
    steps = [("imputer", SimpleImputer(strategy="median"))]
    if scale:
        steps.append(("scaler", StandardScaler()))
    return Pipeline(steps + [("clf", clf)])

candidates = {
    "Logistic Regression": pipe(LogisticRegression(class_weight="balanced", max_iter=2000), scale=True),
    "Random Forest": pipe(RandomForestClassifier(n_estimators=300, min_samples_leaf=3,
                                                 class_weight="balanced_subsample",
                                                 n_jobs=-1, random_state=SEED)),
    "Gradient Boosting": pipe(HistGradientBoostingClassifier(max_depth=4, learning_rate=0.05,
                                                             max_iter=300, class_weight="balanced",
                                                             random_state=SEED)),
}


def pick_threshold(y_true, p, min_recall=MIN_RECALL):
    """Highest-precision threshold that still catches >= min_recall of failures."""
    prec, rec, thr = precision_recall_curve(y_true, p)
    ok = np.where(rec[:-1] >= min_recall)[0]
    if len(ok) == 0:
        return 0.30
    return float(thr[ok[np.argmax(prec[:-1][ok])]])


def scores(y_true, p, thr):
    pred = (p >= thr).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, pred).ravel()
    return {"threshold": round(float(thr), 4), "precision": precision_score(y_true, pred),
            "recall": recall_score(y_true, pred), "f1": f1_score(y_true, pred),
            "roc_auc": roc_auc_score(y_true, p), "pr_auc": average_precision_score(y_true, p),
            "tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}


rows, probs = [], {}
for name, model in candidates.items():
    model.fit(X_tr, y_tr)
    p_va = model.predict_proba(X_va)[:, 1]
    thr = pick_threshold(y_va, p_va)
    p_te = model.predict_proba(X_te)[:, 1]
    probs[name] = p_te
    s = scores(y_te, p_te, thr)
    s.update({"model": name, "val_pr_auc": average_precision_score(y_va, p_va)})
    s["precision_at_0.5"] = precision_score(y_te, p_te >= 0.5)
    s["recall_at_0.5"] = recall_score(y_te, p_te >= 0.5)
    rows.append(s)
    print("%-20s val PR-AUC %.3f | test AUC %.3f | recall %.3f precision %.3f (thr %.3f)" %
          (name, s["val_pr_auc"], s["roc_auc"], s["recall"], s["precision"], thr))

res = pd.DataFrame(rows).set_index("model")
best_name = res["val_pr_auc"].idxmax()          # chosen on VALIDATION data only
best = candidates[best_name]
best_row = res.loc[best_name].to_dict()
THRESHOLD = float(best_row["threshold"])
print("\nBEST MODEL:", best_name, "| alert threshold:", THRESHOLD)

res.round(4).to_csv("results/model_comparison.csv")

# ------------------------------------------------------------------ 3. figures
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
C0, C1, GREY = "#2b6cb0", "#c53030", "#718096"

# 3a. class balance + top correlations
fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
vc = df[TARGET].value_counts().sort_index()
ax[0].bar(["No failure (0)", "Silent failure (1)"], vc.values, color=[C0, C1])
for i, v in enumerate(vc.values):
    ax[0].text(i, v, f"{v:,}\n({100*v/len(df):.1f}%)", ha="center", va="bottom")
ax[0].set_title("Class balance"); ax[0].set_ylim(0, vc.max() * 1.2)
corr = df[FEATURES + [TARGET]].corr()[TARGET].drop(TARGET).sort_values()
ax[1].barh(corr.index, corr.values, color=[C1 if v > 0 else C0 for v in corr.values])
ax[1].set_title("Correlation of each feature with silent_failure")
plt.tight_layout(); plt.savefig(f"{FIG}/01_class_balance_correlation.png", dpi=160); plt.close()

# 3b. key features by class
fig, ax = plt.subplots(1, 4, figsize=(13, 3.6))
for a, c in zip(ax, ["transit_days", "temp_max_c", "door_opens", "temp_std_c"]):
    a.boxplot([df.loc[df[TARGET] == 0, c].dropna(), df.loc[df[TARGET] == 1, c].dropna()],
              tick_labels=["OK", "Failure"], patch_artist=True,
              boxprops=dict(facecolor="#e2e8f0"), medianprops=dict(color=C1))
    a.set_title(c)
plt.tight_layout(); plt.savefig(f"{FIG}/02_features_by_class.png", dpi=160); plt.close()

# 3c. missing values
miss = (df[FEATURES].isna().mean() * 100)
miss = miss[miss > 0].sort_values()
fig, a = plt.subplots(figsize=(5.5, 2.6))
a.barh(miss.index, miss.values, color=GREY)
for i, v in enumerate(miss.values):
    a.text(v, i, f" {v:.1f}%", va="center")
a.set_title("Missing values (%)"); a.set_xlim(0, miss.max() * 1.3)
plt.tight_layout(); plt.savefig(f"{FIG}/03_missing_values.png", dpi=160); plt.close()

# 3d. ROC + PR curves
fig, ax = plt.subplots(1, 2, figsize=(11, 4))
for (name, p), col in zip(probs.items(), [GREY, C0, C1]):
    fpr, tpr, _ = roc_curve(y_te, p)
    ax[0].plot(fpr, tpr, color=col, label=f"{name} (AUC {roc_auc_score(y_te, p):.3f})")
    pr, rc, _ = precision_recall_curve(y_te, p)
    ax[1].plot(rc, pr, color=col, label=f"{name} (AP {average_precision_score(y_te, p):.3f})")
ax[0].plot([0, 1], [0, 1], "--", color="#cbd5e0"); ax[0].set_xlabel("False positive rate"); ax[0].set_ylabel("True positive rate")
ax[0].set_title("ROC curve (test set)"); ax[0].legend(loc="lower right")
ax[1].axvline(MIN_RECALL, ls=":", color="#a0aec0"); ax[1].set_xlabel("Recall"); ax[1].set_ylabel("Precision")
ax[1].set_title("Precision-recall curve (test set)"); ax[1].legend(loc="upper right")
plt.tight_layout(); plt.savefig(f"{FIG}/04_roc_pr_curves.png", dpi=160); plt.close()

# 3e. model comparison
fig, a = plt.subplots(figsize=(7, 3.6))
w = 0.25; xs = np.arange(len(res))
for i, (m, col) in enumerate([("roc_auc", C0), ("pr_auc", GREY), ("recall", C1)]):
    a.bar(xs + (i - 1) * w, res[m], w, label=m.replace("_", " ").upper() if "auc" in m else "Recall (at threshold)", color=col)
a.set_xticks(xs); a.set_xticklabels(res.index); a.set_ylim(0, 1.05); a.legend(loc="lower right")
a.set_title("Model comparison on the test set")
plt.tight_layout(); plt.savefig(f"{FIG}/05_model_comparison.png", dpi=160); plt.close()

# 3f. confusion matrix of the best model
p_best = probs[best_name]
cm = confusion_matrix(y_te, (p_best >= THRESHOLD).astype(int))
fig, a = plt.subplots(figsize=(4.2, 3.8))
a.imshow(cm, cmap="Blues")
for (i, j), v in np.ndenumerate(cm):
    a.text(j, i, f"{v:,}", ha="center", va="center", color="white" if v > cm.max() / 2 else "black", fontsize=13)
a.set_xticks([0, 1]); a.set_xticklabels(["Predicted OK", "Predicted failure"])
a.set_yticks([0, 1]); a.set_yticklabels(["Actual OK", "Actual failure"])
a.set_title(f"{best_name}\nthreshold {THRESHOLD:.2f}")
for s in a.spines.values(): s.set_visible(False)
plt.tight_layout(); plt.savefig(f"{FIG}/06_confusion_matrix.png", dpi=160); plt.close()

# 3g. permutation importance (works for any model)
pi = permutation_importance(best, X_te, y_te, scoring="average_precision", n_repeats=10, random_state=SEED, n_jobs=-1)
imp = pd.Series(pi.importances_mean, index=FEATURES).sort_values()
fig, a = plt.subplots(figsize=(6.5, 4.2))
a.barh(imp.index, imp.values, xerr=pd.Series(pi.importances_std, index=FEATURES)[imp.index].values, color=C0)
a.set_title("Feature importance (drop in PR-AUC when shuffled)")
plt.tight_layout(); plt.savefig(f"{FIG}/07_feature_importance.png", dpi=160); plt.close()
imp.sort_values(ascending=False).round(4).to_csv("results/feature_importance.csv", header=["importance"])

# 3h. risk score distribution
fig, a = plt.subplots(figsize=(7, 3.6))
bins = np.linspace(0, 1, 41)
a.hist(p_best[y_te == 0], bins, alpha=.75, color=C0, label="Actual OK")
a.hist(p_best[y_te == 1], bins, alpha=.75, color=C1, label="Actual failure")
a.axvline(THRESHOLD, color="black", ls="--"); a.text(THRESHOLD, a.get_ylim()[1] * .92, f" alert threshold {THRESHOLD:.2f}")
a.set_xlabel("Predicted risk"); a.set_ylabel("Shipments"); a.legend(); a.set_title("Risk score distribution (test set)")
plt.tight_layout(); plt.savefig(f"{FIG}/08_risk_distribution.png", dpi=160); plt.close()

# ------------------------------------------------------------------ 4. save artefacts
joblib.dump(best, "model/model.joblib", compress=3)
meta = {"model_name": best_name, "features": FEATURES, "threshold": THRESHOLD,
        "sklearn_version": sklearn.__version__, "numpy_version": np.__version__,
        "split": {"train": len(X_tr), "validation": len(X_va), "test": len(X_te)},
        "test_metrics": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in best_row.items()
                         if k not in ("val_pr_auc",)}}
json.dump(meta, open("model/meta.json", "w"), indent=2)

# test shipments, scored (used for the live replay demo and for Power BI)
test_df = df.loc[X_te.index].copy()
test_df["risk"] = p_best.round(4)
test_df["status"] = np.where(test_df.risk >= THRESHOLD, "CRITICAL",
                             np.where(test_df.risk >= THRESHOLD / 2, "WARNING", "OK"))
test_df["predicted_failure"] = (test_df.risk >= THRESHOLD).astype(int)
test_df.sort_values("shipment_id").to_csv("powerbi/shipment_predictions.csv", index=False)

stream = test_df.drop(columns=["risk", "status", "predicted_failure"]).sample(frac=1, random_state=SEED)
stream.to_csv("data/stream_sample.csv", index=False)

bad = test_df[(test_df[TARGET] == 1)].nlargest(5, "risk").assign(demo_label="BAD")
good = test_df[(test_df[TARGET] == 0)].nsmallest(5, "risk").assign(demo_label="GOOD")
pd.concat([bad, good]).drop(columns=["risk", "status", "predicted_failure"]).to_csv("data/demo_shipments.csv", index=False)

json.dump({"best_model": best_name, "metrics": meta["test_metrics"],
           "all_models": res.round(4).reset_index().to_dict(orient="records")},
          open("results/metrics.json", "w"), indent=2)
print("\nSaved model/, results/, powerbi/, data/stream_sample.csv, data/demo_shipments.csv, report_assets/*.png")
