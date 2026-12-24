@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\pythonw.exe" (
    echo Set up the CubeScope environment as described in README.md.
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "motor_dashboard.py"
popd
