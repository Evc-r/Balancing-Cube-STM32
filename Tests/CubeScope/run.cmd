@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Python environment missing. Follow the rebuild instructions in README.md.
    popd
    exit /b 1
)
".venv\Scripts\python.exe" -m pytest %*
set "result=%errorlevel%"
popd
exit /b %result%
