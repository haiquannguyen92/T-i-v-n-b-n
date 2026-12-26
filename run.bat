@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PY=%LOCALAPPDATA%\PhuThoEGov\venv\Scripts\python.exe"
if not exist "%PY%" call setup.bat
if errorlevel 1 exit /b 1
"%PY%" -B -m src.main
if errorlevel 1 pause
popd
