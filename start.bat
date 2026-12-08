@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
start "" http://127.0.0.1:8300
%PY% app.py
