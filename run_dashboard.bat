@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto run_venv

where py >nul 2>&1
if %ERRORLEVEL% equ 0 goto run_py

where python >nul 2>&1
if %ERRORLEVEL% equ 0 goto run_python

echo [ERROR] Python was not found. Install Python 3 or create .venv in this folder.
exit /b 1

:run_venv
".venv\Scripts\python.exe" run_dashboard.py --reload %*
exit /b %ERRORLEVEL%

:run_py
py -3 run_dashboard.py --reload %*
exit /b %ERRORLEVEL%

:run_python
python run_dashboard.py --reload %*
exit /b %ERRORLEVEL%
