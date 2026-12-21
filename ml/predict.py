# PREDICTION: SDK JSON -> P(bot) between 0 and 1
#
# This is what the API uses instead of FAKE_SCORE:
#   bundle = load_model()            # only once, at startup
#   p = score(bundle, data_dict)     # for each /v1/telemetry
#
# Command-line usage (from the repo root):
#   python ml/predict.py data/raw                     # every JSON in a folder
#   python ml/predict.py session.json other.json

import math
import sys
from pathlib import Path

import joblib
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from hg_features import FEATURES_VERSION, extract_features  # noqa: E402

DEFAULT_MODEL = ROOT / "ml" / "artifacts" / "model.joblib"


def load_model(path: str | Path = DEFAULT_MODEL) -> dict:
    bundle = joblib.load(path)
    if bundle["features_version"] != FEATURES_VERSION:
        print(f"WARNING: model trained with features {bundle['features_version']}, "
              f"current hg_features is {FEATURES_VERSION}: retrain needed", file=sys.stderr)
    return bundle


def score(bundle: dict, data: dict) -> float:
    """SDK JSON (dict) -> bot probability (0 = surely human, 1 = surely bot)."""
    feats = extract_features(data)
    # same column order as in training; anything missing stays NaN and the model imputes it
    row = pd.DataFrame([[feats.get(c, math.nan) for c in bundle["feature_columns"]]],
                       columns=bundle["feature_columns"], dtype=float)
    return float(bundle["model"].predict_proba(row)[0, 1])


def main(paths: list[str]) -> None:
    import json
    bundle = load_model()
    files = []
    for p in map(Path, paths):
        files += sorted(p.glob("*.json")) if p.is_dir() else [p]
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        src = (data.get("_collect", {}) or {}).get("source", "")
        print(f"{score(bundle, data):.3f}  {src or '-':22s} {f.name}")


if __name__ == "__main__":
    main(sys.argv[1:] or [str(ROOT / "data" / "raw")])
