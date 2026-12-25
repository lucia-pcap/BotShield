#!/usr/bin/env bash
set -e

# Base directory of the script
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "Setting up the virtual environment"

# Create the virtual environment if it does not exist
if [ ! -d ".venv" ]; then
    echo "Creating virtual environment in .venv"
    python3 -m venv .venv
else
    echo "The .venv virtual environment already exists"
fi

# Upgrade pip and install requirements.txt
echo "Installing requirements.txt"
./.venv/bin/pip install --upgrade pip
./.venv/bin/pip install -r requirements.txt

# Add the parent directory to the virtualenv so botlab can be imported directly
SITE_PACKAGES=$(./.venv/bin/python -c "import site; print(site.getsitepackages()[0])")
echo "$(dirname "$SCRIPT_DIR")" > "$SITE_PACKAGES/botlab.pth"

# Install Chromium, Firefox, and Chrome browsers for Playwright
echo "Installing Playwright browsers (Chromium, Firefox, and Chrome)"
./.venv/bin/playwright install chromium firefox
./.venv/bin/playwright install chrome || true

echo ""
echo "Setup finished successfully!"
