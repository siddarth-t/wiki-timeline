@echo off
cd /d "%~dp0"
py -B timeline.py serve --host 127.0.0.1 --port 0 --open --quiet
if errorlevel 1 pause
