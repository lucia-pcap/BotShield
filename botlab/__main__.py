"""Entry point for `python -m botlab [list|run|campaign|probe|summary]`."""

import os
import sys

# adds the parent directory to sys.path so it can run from the repo root or from botlab/
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_PARENT_DIR = os.path.dirname(_CURRENT_DIR)
if _PARENT_DIR not in sys.path:
    sys.path.insert(0, _PARENT_DIR)

from botlab.cli import main

if __name__ == "__main__":
    sys.exit(main())
