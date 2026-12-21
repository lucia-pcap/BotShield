# Rebuilds the CSV from a folder of JSON files (useful when the features change).
# Usage: python -m hg_features.cli <json_folder> <output.csv>

import json
import sys
from pathlib import Path

from . import append_csv, build_row


def main(src: str, dst: str) -> None:
    out = Path(dst)
    if out.exists():
        out.unlink()
    files = sorted(Path(src).glob("*.json"))
    for p in files:
        data = json.loads(p.read_text(encoding="utf-8"))
        append_csv(out, build_row(data, received_at=p.stem.split("_")[0]))
    print(f"{len(files)} sessions -> {out}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
