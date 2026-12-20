@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" gemini_key.py
) else (
    python gemini_key.py
)
if errorlevel 1 pause
