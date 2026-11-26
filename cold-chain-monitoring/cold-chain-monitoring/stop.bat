@echo off
cd /d "%~dp0"
echo Stopping Cold Chain services (data is preserved)...
docker compose --profile sim --profile mqtt down
echo Done.
pause
