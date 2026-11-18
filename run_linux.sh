#!/usr/bin/env bash
# RCE Toolbox launcher for Linux and macOS.
cd "$(dirname "$0")" || exit 1
PY=python3
command -v "$PY" >/dev/null 2>&1 || { echo "Python 3 was not found. Install Python 3.10 or newer from https://www.python.org/downloads/"; read -r -p "Press Enter to close."; exit 1; }
if [ ! -x ".venv/bin/python" ]; then
  echo "First start: installing the required packages. This takes a few minutes."
  "$PY" -m venv .venv && .venv/bin/python -m pip install --upgrade pip \
    && .venv/bin/python -m pip install -r requirements.txt \
    || { rm -rf .venv; echo "The installation failed. Check the internet connection and start again."; read -r -p "Press Enter to close."; exit 1; }
fi
echo "Starting RCE Toolbox. A browser tab opens. Close this window to stop the program."
exec .venv/bin/python -m streamlit run app.py --browser.gatherUsageStats false
