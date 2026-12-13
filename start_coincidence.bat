@echo off
rem Starts the Coincidence interface in the browser (this computer only).
cd /d "%~dp0"
python -m streamlit run gui.py --server.port 8510 --server.address localhost --browser.gatherUsageStats false
pause
