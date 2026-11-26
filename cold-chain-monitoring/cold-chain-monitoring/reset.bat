@echo off
cd /d "%~dp0"
echo This will DELETE all telemetry, alerts and Grafana settings (Docker volumes).
set /p confirm=Type YES to continue: 
if /i not "%confirm%"=="YES" (echo Cancelled. & pause & exit /b 0)
docker compose --profile sim --profile mqtt down -v
echo All data removed. Run start.bat for a fresh start.
pause
