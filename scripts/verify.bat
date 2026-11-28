@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist "backend\.venv\Scripts\python.exe" goto :nosetup
"backend\.venv\Scripts\python.exe" -m pip install -q -r backend\requirements-dev.txt
cd backend
..\backend\.venv\Scripts\python.exe -m pytest tests -q
if errorlevel 1 exit /b 1
cd ..\frontend
call npm run build
if errorlevel 1 exit /b 1
echo All checks passed.
exit /b 0
:nosetup
echo Run setup.bat first.
exit /b 1
