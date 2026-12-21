# EXPLAINS WHY THE MODEL GIVES A SESSION ITS SCORE
#
# Usage (from the repo root):
#   python ml/explain.py data/raw/<session>.json           # explanation of one session
#   python ml/explain.py data/raw/<session>.json --all     # plus the table with every feature
#   python ml/explain.py data/raw                          # one-line summary for each JSON
#
# How each feature's contribution is computed (tree decomposition, no extra libraries):
#   every tree starts at the root with the share of bots in training (the "base") and, at each
#   question it asks ("dd_cv <= 0.31?"), the node's share of bots changes. That change is credited
#   to the feature in the question. At the leaf, the sum of changes + base = what the tree says.
#   Averaging the 200 trees:   score = base + sum(contributions)   (exact, not approximate)

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "packages"), str(ROOT / "ml"), str(ROOT / "api")]

from hg_features import extract_features  # noqa: E402
from predict import DEFAULT_MODEL, load_model  # noqa: E402
from decision.engine import BLOCK_THRESHOLD, VERIFY_THRESHOLD, decide  # noqa: E402  (the same logic as the API)


def _row(bundle: dict, feats: dict) -> pd.DataFrame:
    cols = bundle["feature_columns"]
    return pd.DataFrame([[feats.get(c, math.nan) for c in cols]], columns=cols, dtype=float)


def _input_names(bundle: dict) -> list[str]:
    """Column names after the imputer: the features + the 'was missing' indicators."""
    cols = bundle["feature_columns"]
    imp = bundle["model"].named_steps["impute"]
    return list(cols) + [cols[i] for i in imp.indicator_.features_]   # the indicator counts for its feature


def explain(bundle: dict, data: dict) -> dict:
    """Score, tree votes and the contribution of each feature for one session."""
    feats = extract_features(data)
    row = _row(bundle, feats)
    X = bundle["model"].named_steps["impute"].transform(row)
    forest = bundle["model"].named_steps["clf"]
    names = _input_names(bundle)

    contrib = np.zeros(len(names))
    bias, votes = 0.0, []
    for tree in forest.estimators_:
        t = tree.tree_
        # share of bots at each node (normalized: sklearn may store counts or fractions)
        val = t.value[:, 0, :]
        p_bot = val[:, 1] / val.sum(axis=1)
        path = tree.decision_path(X).indices          # visited nodes, from root to leaf
        bias += p_bot[path[0]]
        for parent, child in zip(path, path[1:]):
            contrib[t.feature[parent]] += p_bot[child] - p_bot[parent]
        votes.append(p_bot[path[-1]])

    n = len(forest.estimators_)
    by_feature = pd.Series(contrib / n, index=names).groupby(level=0, sort=False).sum()
    score = float(bundle["model"].predict_proba(row)[0, 1])
    return {"score": score, "base": bias / n, "votes": np.array(votes), "feats": feats,
            "contrib": by_feature, "check": bias / n + contrib.sum() / n}


def _fmt(v) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "NaN"
    return f"{v:.3f}" if isinstance(v, float) and abs(v) < 10 else f"{v:.0f}" if isinstance(v, float) else str(v)


def _n_keys(data: dict) -> int:
    keys = data.get("keys", {}) or {}
    return len(keys.get("user", []) or []) + len(keys.get("pass", []) or [])


def print_report(bundle: dict, path: Path, data: dict, top: int, show_all: bool) -> None:
    r = explain(bundle, data)
    med = bundle.get("class_medians", {"human": {}, "bot": {}})
    n_keys = _n_keys(data)
    outcome = decide(r["score"], n_keys)
    src = (data.get("_collect", {}) or {}).get("source", "") or "-"
    votes = r["votes"]

    print(f"\n=== {path.name}")
    print(f"sid={data.get('sid', '')}   source={src}   sdk={(data.get('meta') or {}).get('sdk', '?')}")
    print(f"\nP(bot) = {r['score']:.3f}   ->  API decision: {outcome.value.upper()}"
          f"   (thresholds verify {VERIFY_THRESHOLD} / block {BLOCK_THRESHOLD}, user+pass keys = {n_keys})")
    print("         (does not include the UA/browser consistency check, which needs the HTTP headers)")
    print(f"\nVotes of the {len(votes)} trees: {int((votes > 0.5).sum())} say bot, {int((votes <= 0.5).sum())} say human"
          f"   (deviation {votes.std():.2f}: {'confident' if votes.std() < 0.2 else 'uncertain'})")
    print(f"Starting point (training base) = {r['base']:.3f}   + contributions = {r['check']:.3f}")

    c = r["contrib"]
    def line(name):
        h, b = med["human"].get(name, math.nan), med["bot"].get(name, math.nan)
        v = r["feats"].get(name, math.nan)
        return f"  {c[name]:+.3f}  {name:22s} {_fmt(v):>9s}   (humans {_fmt(h):>8s} | bots {_fmt(b):>8s})"

    up = c[c > 0].sort_values(ascending=False).head(top)
    down = c[c < 0].sort_values().head(top)
    print(f"\nWhat pushes it towards BOT:")
    print("\n".join(line(n) for n in up.index) or "  (nothing)")
    print(f"\nWhat pushes it towards HUMAN:")
    print("\n".join(line(n) for n in down.index) or "  (nothing)")

    if show_all:
        print("\nAll features (sorted by weight in this session):")
        for n in c.abs().sort_values(ascending=False).index:
            print(line(n))
    print("\n  NaN value = could not be computed (e.g. no mouse); the model fills it with the median")
    print("  and also takes into account that it was missing.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Explains the model score for SDK sessions")
    ap.add_argument("paths", nargs="+", help="JSON files or folders")
    ap.add_argument("--model", default=str(DEFAULT_MODEL))
    ap.add_argument("--top", type=int, default=6, help="features to show in each direction")
    ap.add_argument("--all", action="store_true", help="show every feature")
    args = ap.parse_args()

    bundle = load_model(args.model)
    if "class_medians" not in bundle:
        print("WARNING: old model without typical values per class; run ml/train.py again", file=sys.stderr)

    files = []
    for p in map(Path, args.paths):
        files += sorted(p.glob("*.json")) if p.is_dir() else [p]

    if len(files) == 1:
        data = json.loads(files[0].read_text(encoding="utf-8"))
        print_report(bundle, files[0], data, args.top, args.all)
        return

    # several sessions: one line each with the feature that weighs most in each direction
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        r = explain(bundle, data)
        c = r["contrib"]
        src = (data.get("_collect", {}) or {}).get("source", "") or "-"
        print(f"{r['score']:.3f} {decide(r['score'], _n_keys(data)).value:8s} {src:20s} "
              f"bot+ {c.idxmax():18s} human+ {c.idxmin():18s} {f.name}")


if __name__ == "__main__":
    main()
