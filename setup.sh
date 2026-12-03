#!/usr/bin/env bash
# FORTRESS — one-command setup (Linux / macOS)
set -e
echo "FORTRESS setup"
PY=${PYTHON:-python3}
echo "1) Creating virtual environment (.venv)..."
$PY -m venv .venv
. .venv/bin/activate
echo "2) Upgrading pip..."
pip install --upgrade pip >/dev/null
echo "3) Installing dependencies..."
pip install -r requirements.txt
echo "4) Preparing folders..."
mkdir -p protected_data fortress_backups face_data
echo
echo "Done. Next:"
echo "  . .venv/bin/activate"
echo "  python fortress_simulation.py        # no-hardware demo (works now)"
echo "  python FORTRESS_PHONE_i_think_fina.py # the phone controller"
echo "  python FORTRESS_NEXUS.py             # the laptop HUD"
