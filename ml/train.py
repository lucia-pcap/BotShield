# TRAINS THE MODEL: feature CSV (hg_features) -> P(bot) between 0 and 1
#
# Usage (from the repo root):
#   python ml/train.py                                   # ml/datasets/synthetic.csv -> ml/artifacts/model.joblib
#   python ml/train.py --csv data/features.csv           # with real data once there is enough
#
# What it saves (ml/artifacts/model.joblib), everything the prediction needs:
#   model             scikit-learn Pipeline (NaN imputation + RandomForest)
#   feature_columns   exact order of the columns the model expects
#   features_version  hg_features version it was trained with (if it changes, retrain)
#   metrics           metrics on the test set
# plus a readable summary in ml/artifacts/model_card.json

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (average_precision_score, brier_score_loss, classification_report,
                             confusion_matrix, roc_auc_score)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from hg_features import FEATURES_VERSION, META_COLUMNS  # noqa: E402

# the same thresholds as api/decision/engine.py, to see what the API would decide
VERIFY_THRESHOLD = 0.3
BLOCK_THRESHOLD = 0.7


def feature_columns(df: pd.DataFrame) -> list[str]:
    """Columns that go into the model: all except metadata and flags (flag_*)."""
    return [c for c in df.columns if c not in META_COLUMNS and not c.startswith("flag_")]


def build_model(seed: int) -> Pipeline:
    return Pipeline([
        # NaN = feature that could not be computed (e.g. no mouse). The median is used and
        # add_indicator adds a 0/1 "was missing" column: having no mouse is information too
        ("impute", SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True)),
        ("clf", RandomForestClassifier(n_estimators=200, min_samples_leaf=3, max_depth=12,
                                       class_weight="balanced", n_jobs=-1, random_state=seed)),
    ])


def decision(p: np.ndarray) -> np.ndarray:
    return np.where(p >= BLOCK_THRESHOLD, "block", np.where(p >= VERIFY_THRESHOLD, "verify", "allow"))


def main() -> None:
    ap = argparse.ArgumentParser(description="Trains the P(bot) model")
    ap.add_argument("--csv", default=str(ROOT / "ml" / "datasets" / "synthetic.csv"))
    ap.add_argument("--out", default=str(ROOT / "ml" / "artifacts" / "model.joblib"))
    ap.add_argument("--test-size", type=float, default=0.25)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    # 1. data: only labelled rows (human / bot)
    df = pd.read_csv(args.csv)
    df = df[df["label"].isin(["human", "bot"])].reset_index(drop=True)
    cols = feature_columns(df)
    X = df[cols].apply(pd.to_numeric, errors="coerce")
    y = (df["label"] == "bot").astype(int)
    print(f"{len(df)} sessions ({y.sum()} bots, {len(y) - y.sum()} humans), {len(cols)} features")

    versions = set(df["features_version"].astype(str))
    if versions != {FEATURES_VERSION}:
        print(f"WARNING: the CSV has features_version {versions}, current hg_features is {FEATURES_VERSION}")

    # 2. stratified train / test split (same share of bots in each part)
    X_tr, X_te, y_tr, y_te, src_tr, src_te = train_test_split(
        X, y, df["source"], test_size=args.test_size, stratify=y, random_state=args.seed)

    # 3. training and evaluation on test
    model = build_model(args.seed).fit(X_tr, y_tr)
    p = model.predict_proba(X_te)[:, 1]
    pred = (p >= 0.5).astype(int)

    cv = cross_val_score(build_model(args.seed), X, y, scoring="roc_auc",
                         cv=StratifiedKFold(5, shuffle=True, random_state=args.seed))
    metrics = {
        "roc_auc": round(roc_auc_score(y_te, p), 4),
        "average_precision": round(average_precision_score(y_te, p), 4),
        "brier": round(brier_score_loss(y_te, p), 4),
        "cv_roc_auc_mean": round(cv.mean(), 4),
        "cv_roc_auc_std": round(cv.std(), 4),
        "n_train": len(X_tr),
        "n_test": len(X_te),
    }

    print("\n== Test ==")
    for k, v in metrics.items():
        print(f"  {k:18s} {v}")
    print("\nConfusion matrix (threshold 0.5)  rows = actual [human, bot], columns = predicted")
    print(confusion_matrix(y_te, pred))
    print(classification_report(y_te, pred, target_names=["human", "bot"], digits=3))

    # what the API would decide with the current thresholds in engine.py
    dec = pd.crosstab(np.where(y_te == 1, "bot", "human"), decision(p), normalize="index").round(3)
    print("API decision per actual class (share):")
    print(dec, "\n")

    # mean score per profile (useful with synthetic data: which bots slip through?)
    by_src = pd.DataFrame({"source": src_te.values, "p_bot": p}).groupby("source")["p_bot"].agg(["count", "mean", "min", "max"])
    print("P(bot) per profile:")
    print(by_src.round(3), "\n")

    # 4. feature importance (the _missing columns are the NaN indicators)
    imp = model.named_steps["impute"]
    names = list(cols) + [f"{cols[i]}_missing" for i in imp.indicator_.features_]
    importances = pd.Series(model.named_steps["clf"].feature_importances_, index=names).sort_values(ascending=False)
    print("Top 15 features:")
    print(importances.head(15).round(4).to_string(), "\n")

    # 5. final model with all the data, then saved
    final = build_model(args.seed).fit(X, y)
    bundle = {
        "model": final,
        "feature_columns": cols,
        "features_version": FEATURES_VERSION,
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "train_csv": Path(args.csv).name,
        "sklearn_version": sklearn.__version__,
        "metrics": metrics,
        # typical values of each feature per class, so explain.py can compare a session
        "class_medians": {
            "human": X[y == 0].median().round(4).to_dict(),
            "bot": X[y == 1].median().round(4).to_dict(),
        },
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, out, compress=3)

    card = {k: v for k, v in bundle.items() if k not in ("model", "class_medians")}
    card["top_features"] = importances.head(15).round(4).to_dict()
    (out.parent / "model_card.json").write_text(json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Model saved to {out} ({out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
