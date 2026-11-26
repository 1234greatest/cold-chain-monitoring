@echo off
setlocal EnableDelayedExpansion
title Cold Chain Fleet Monitoring - Launcher
cd /d "%~dp0"

echo.
echo  =====================================================
echo    COLD CHAIN FLEET MONITORING  -  one-click launcher
echo  =====================================================
echo.

REM ---- 1. Docker must be installed and running -------------------------------
docker --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Docker was not found. Install Docker Desktop from https://www.docker.com/products/docker-desktop
    pause & exit /b 1
)
docker info >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Docker is installed but not running. Start Docker Desktop, wait until it says "running", then run start.bat again.
    pause & exit /b 1
)

REM ---- 2. Create .env on first run --------------------------------------------
if not exist ".env" (
    echo [1/4] First run: creating .env from .env.example
    copy /y ".env.example" ".env" >nul
    echo       You can change the passwords in .env before the next fresh start.
) else (
    echo [1/4] Using existing .env
)

REM ---- 3. Build and start TimescaleDB, API and Grafana -------------------------
echo [2/4] Building and starting services ^(first run downloads images - please wait^)...
docker compose up -d --build
if errorlevel 1 (
    echo [ERROR] docker compose failed. Scroll up for the reason.
    pause & exit /b 1
)

REM ---- 4. Wait until API and Grafana answer ------------------------------------
echo [3/4] Waiting for the API and Grafana to become ready...
set /a tries=0
:wait_loop
set /a tries+=1
powershell -NoProfile -Command "try{$a=(Invoke-WebRequest -UseBasicParsing http://localhost:8000/health -TimeoutSec 3).StatusCode;$g=(Invoke-WebRequest -UseBasicParsing http://localhost:3000/api/health -TimeoutSec 3).StatusCode;if($a -eq 200 -and $g -eq 200){exit 0}else{exit 1}}catch{exit 1}" >nul 2>&1
if not errorlevel 1 goto ready
if !tries! GEQ 60 (
    echo [ERROR] Services did not become ready in time. Run: docker compose logs
    pause & exit /b 1
)
timeout /t 3 /nobreak >nul
goto wait_loop

:ready
echo [4/4] Ready! Opening the dashboard and starting the simulator...
echo.
echo    Dashboard : http://localhost:3000   ^(login: see GRAFANA_ADMIN_* in .env^)
echo    API docs  : http://localhost:8000/docs
echo.

REM Simulator runs in its own console window so you can type fault commands there.
start "Cold Chain Simulator (type 'help')" cmd /k "cd /d %~dp0 && docker compose run --rm simulator"

timeout /t 4 /nobreak >nul
start "" "http://localhost:3000/d/cold-chain-fleet/cold-chain-fleet-monitoring?orgId=1&refresh=5s"

echo Everything is running. Use stop.bat to shut down ^(data is kept^), reset.bat to wipe all data.
echo.
pause
endlocal
