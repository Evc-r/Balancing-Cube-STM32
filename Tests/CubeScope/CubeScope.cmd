@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\pythonw.exe" (
    echo Please rebuild the environment as described in README.md.
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "viewer.py"
popd
