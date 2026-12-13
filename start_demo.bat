@echo off
rem Public demo on this computer: fictional jobs, pretend Pro subscription.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe python -m venv .venv
if not exist .venv\Scripts\python.exe py -3 -m venv .venv
if not exist .venv\Scripts\python.exe goto nopython
.venv\Scripts\python.exe -m pip install -q -r requirements.txt
if errorlevel 1 goto failed
set DEMO_MODE=1
set ALLOW_UPLOAD=1
set DB_PATH=data\demo.db
set COOKIE_SECURE=
.venv\Scripts\python.exe -m flask --app jobmatch.app seed-demo
if errorlevel 1 goto failed
echo.
echo Open http://localhost:8001   (close this window to stop)
start "" /b cmd /c "ping -n 4 127.0.0.1 >nul & start http://localhost:8001"
.venv\Scripts\python.exe -m waitress --listen=127.0.0.1:8001 --call jobmatch.app:create_app
goto end
:nopython
echo Python was not found. Install Python 3.12 from python.org and tick "Add python.exe to PATH".
goto end
:failed
echo Setup failed. Read the message above.
:end
pause
