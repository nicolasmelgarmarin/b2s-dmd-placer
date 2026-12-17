@echo off
rem Starts B2S DMD Placer. The first time, creates the Python environment.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo Creating the Python environment, please wait...
    python -m venv .venv || goto :nopython
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto :error
)
start "" ".venv\Scripts\pythonw.exe" launcher.pyw
exit /b 0

:nopython
echo Python 3.10 or later is needed: https://www.python.org/downloads/
pause
exit /b 1

:error
echo Installing the requirements failed.
pause
exit /b 1
