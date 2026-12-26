@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PY=%LOCALAPPDATA%\PhuThoEGov\venv\Scripts\python.exe"
if not exist "%PY%" call setup.bat
if errorlevel 1 exit /b 1
choice /C 12 /M "1 - VB di, 2 - VB den"
if errorlevel 3 exit /b 1
if errorlevel 2 (set "KIND=vbden") else (set "KIND=vbdi")
echo Chup 3 buoc: bang co ket qua, chi tiet co tep, popup Trich yeu.
"%PY%" -B tools\inspect_egov_dom.py --type %KIND%
pause
popd
