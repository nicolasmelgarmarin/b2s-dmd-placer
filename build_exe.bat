@echo off
rem Builds dist\B2S-DMD-Placer.exe (a single file, no Python needed to run it).
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" python -m venv .venv
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements-build.txt || exit /b 1
".venv\Scripts\python.exe" build_exe.py
