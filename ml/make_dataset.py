# BUILDS THE SYNTHETIC CSV: SDK JSON (synth.py) -> hg_features -> one row per session
#
# Usage (from the repo root):
#   python ml/make_dataset.py                       # 1000 humans + 1000 bots -> ml/datasets/synthetic.csv
#   python ml/make_dataset.py --n 500 --seed 7 --save-json ml/datasets/synthetic_json

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))
sys.path.insert(0, str(ROOT / "ml"))

from hg_features import append_csv, build_row  # noqa: E402
import synth  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description="Synthetic human/bot dataset in the SDK format")
    ap.add_argument("--n", type=int, default=1000, help="sessions per class (human and bot)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=str(ROOT / "ml" / "datasets" / "synthetic.csv"))
    ap.add_argument("--save-json", default=None, help="folder where the raw JSON files are also saved")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    out = Path(args.out)
    if out.exists():
        out.unlink()
    json_dir = Path(args.save_json) if args.save_json else None
    if json_dir:
        json_dir.mkdir(parents=True, exist_ok=True)

    counts = {}
    for i in range(2 * args.n):
        label = "human" if i % 2 == 0 else "bot"
        profile, data = (synth.human_session if label == "human" else synth.bot_session)(rng)
        # the same field the collection server uses: build_row takes source/subject from it
        data["_collect"] = {"source": f"synthetic:{profile}"}
        append_csv(out, build_row(data, received_at="synthetic", label=label))
        if json_dir:
            (json_dir / f"{i:05d}_{profile}.json").write_text(json.dumps(data), encoding="utf-8")
        counts[profile] = counts.get(profile, 0) + 1

    print(f"{2 * args.n} sessions -> {out}")
    for p, c in sorted(counts.items()):
        print(f"  {p:16s} {c}")


if __name__ == "__main__":
    main()
