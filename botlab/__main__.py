"""Entry point for running Botlab via `python -m botlab [list|run|campaign|probe|summary]`."""

import os
import sys

# Ensure the parent directory is in sys.path so execution works
# both from the repository root and from inside botlab/.
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_PARENT_DIR = os.path.dirname(_CURRENT_DIR)
if _PARENT_DIR not in sys.path:
    sys.path.insert(0, _PARENT_DIR)

from botlab.cli import main

if __name__ == "__main__":
    sys.exit(main())
