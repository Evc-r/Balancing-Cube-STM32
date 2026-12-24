@echo off
setlocal
pushd "%~dp0" || exit /b 1
".venv\Scripts\python.exe" a9_check.py
pause
popd
