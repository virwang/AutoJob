@echo off
cd /d "%~dp0"
docker compose --profile share rm --stop --force tunnel
echo The public link is closed.
pause
