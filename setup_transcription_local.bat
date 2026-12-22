@echo off
setlocal
cd /d "%~dp0"
echo Installing optional CPU transcription engine in engines\transcription\.venv
where py >nul 2>nul
if errorlevel 1 (
  echo Python Launcher was not found. Install Python 3.11 or 3.12 and enable the py launcher.
  pause
  exit /b 1
)
if not exist "engines\transcription\.venv\Scripts\python.exe" (
  py -3.12 -m venv "engines\transcription\.venv"
  if errorlevel 1 py -3.11 -m venv "engines\transcription\.venv"
)
if not exist "engines\transcription\.venv\Scripts\python.exe" (
  echo Could not create the isolated environment.
  pause
  exit /b 1
)
"engines\transcription\.venv\Scripts\python.exe" -m pip install --upgrade pip
"engines\transcription\.venv\Scripts\python.exe" -m pip install -r "engines\transcription\requirements.txt"
if errorlevel 1 (
  echo Installation failed. The main StoryFactory app was not modified.
  pause
  exit /b 1
)
echo {"version":"1.0","engine":"faster-whisper"}> "engines\transcription\.storyfactory-engine.json"
echo Local transcription engine installed. The model downloads on first transcription.
pause
