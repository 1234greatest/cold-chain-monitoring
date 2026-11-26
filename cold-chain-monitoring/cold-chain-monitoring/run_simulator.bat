@echo off
REM Starts (or restarts) just the simulator. Add "--demo" to run the scripted presentation scenario:
REM     run_simulator.bat --demo
cd /d "%~dp0"
docker compose run --rm simulator python -m simulator.vehicle_simulator --api-url http://backend:8000 %*
pause
