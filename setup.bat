@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "VENV=%LOCALAPPDATA%\PhuThoEGov\venv"
if exist "%VENV%\Scripts\python.exe" goto install
where py >nul 2>&1
if errorlevel 1 goto pythonpath
py -3 -m venv "%VENV%" || goto fail
goto install
:pythonpath
python -m venv "%VENV%" || goto fail
:install
"%VENV%\Scripts\python.exe" -c "import sys; assert sys.version_info >= (3,11)" || goto fail
"%VENV%\Scripts\python.exe" -m pip install -r requirements.txt || goto fail
echo Cai dat thanh cong. Hay mo run.bat
popd
exit /b 0
:fail
echo Khong cai duoc. Kiem tra Python 3.11+ 64-bit va ket noi mang.
pause
popd
exit /b 1
