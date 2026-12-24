@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "python=.venv\Scripts\pythonw.exe"
if not exist "%python%" (
    echo Please set up the CubeScope environment as described in README.md.
    pause
    exit /b 1
)
start "" "%python%" "motor_meter.py"
popd
