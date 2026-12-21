# LOADS THE MODEL ONCE AND GIVES P(bot) FOR EACH TELEMETRY
#
# The model is trained by ml/train.py and saved to ml/artifacts/model.joblib (see config.MODEL_PATH).
# Features are computed with hg_features, the same code used for training.
# If there is no model or something fails, score() returns None and decide() answers ABSTAIN:
# the API never goes down because of the model.

import logging
import math

import joblib
import pandas as pd
from hg_features import FEATURES_VERSION, extract_features

from config import MODEL_PATH

log = logging.getLogger("botshield.scoring")


def _load(path: str) -> dict | None:
    """Loads the model bundle (model + column order + versions). None if it cannot."""
    try:
        bundle = joblib.load(path)
    except Exception as e:
        log.warning("could not load the model (%s): %s", path, e)
        return None
    # one row per request: faster without splitting the work across threads
    bundle["model"].named_steps["clf"].n_jobs = 1
    if bundle.get("features_version") != FEATURES_VERSION:
        log.warning("model trained with features %s, current hg_features is %s: retrain needed",
                    bundle.get("features_version"), FEATURES_VERSION)
    log.warning("model loaded: %s (trained %s)", path, bundle.get("trained_at"))
    return bundle


# loaded only once, when the module is imported (at API startup)
_bundle = _load(MODEL_PATH)


def is_loaded() -> bool:
    return _bundle is not None


def score(data: dict) -> float | None:
    """
    Probability that the session belongs to a bot.

    Params:
        data: telemetry JSON as a dict, with the SDK names ("pass", not "pass_")
    Returns:
        float between 0 (human) and 1 (bot), or None if there is no model or the computation fails
    """
    if _bundle is None:
        return None
    try:
        feats = extract_features(data)
        cols = _bundle["feature_columns"]
        # same column order as in training; anything missing stays NaN and the model imputes it
        row = pd.DataFrame([[feats.get(c, math.nan) for c in cols]], columns=cols, dtype=float)
        return float(_bundle["model"].predict_proba(row)[0, 1])
    except Exception:
        log.exception("error computing the score")
        return None
