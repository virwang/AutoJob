@echo off
cd /d "%~dp0"
docker compose --profile share up -d --build || goto :fail
echo Waiting for the public link...
timeout /t 10 /nobreak >nul
docker compose logs tunnel | findstr /c:".trycloudflare.com"
echo.
echo Send the https://....trycloudflare.com link and your invite code only to people you trust.
echo Run stop_share.bat when you are done.
pause
exit /b
:fail
echo Start failed. Is Docker Desktop running?
pause
