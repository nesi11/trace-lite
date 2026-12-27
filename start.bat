@echo off
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto run
echo First start: installing libraries, please wait a few minutes...
py -3 -m venv .venv
if not exist .venv\Scripts\python.exe python -m venv .venv
if not exist .venv\Scripts\python.exe goto nopython
:run
.venv\Scripts\python.exe -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
start "" /min cmd /c "ping -n 6 127.0.0.1 >nul & start http://localhost:8501"
.venv\Scripts\python.exe app.py
pause
exit /b
:nopython
echo Python was not found. Install it from https://www.python.org/downloads/
pause
exit /b 1
:failed
echo Libraries were not installed. Check the internet and start again.
pause
exit /b 1
