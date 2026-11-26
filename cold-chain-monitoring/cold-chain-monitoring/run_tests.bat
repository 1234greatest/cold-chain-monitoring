@echo off
REM Runs the automated tests inside the backend container (stack must be running).
cd /d "%~dp0"
docker compose exec -e API_URL=http://localhost:8000 backend python -m pytest tests -v
pause
