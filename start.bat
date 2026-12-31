@echo off
cd /d "%~dp0"
docker compose up -d --build web scheduler || goto :fail
echo.
echo AutoJob is running on this computer: http://localhost:8001
pause
exit /b
:fail
echo Start failed. Is Docker Desktop running?
pause
