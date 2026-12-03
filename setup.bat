@echo off
REM FORTRESS - one-command setup (Windows)
echo FORTRESS setup
python -m venv .venv
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
if not exist protected_data mkdir protected_data
if not exist fortress_backups mkdir fortress_backups
if not exist face_data mkdir face_data
echo.
echo Done. Next:
echo   .venv\Scripts\activate
echo   python fortress_simulation.py            (no-hardware demo, works now)
echo   python FORTRESS_PHONE_i_think_fina.py    (phone controller)
echo   python FORTRESS_NEXUS.py                 (laptop HUD)
