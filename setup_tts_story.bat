@echo off
setlocal
set "ROOT=%~dp0"
set "TTS_DIR=%ROOT%engines\tts-story"

where git >nul 2>nul
if errorlevel 1 (
  echo Git for Windows is required. Install it from https://git-scm.com/download/win and run this script again.
  pause
  exit /b 1
)

if not exist "%TTS_DIR%\setup.bat" (
  if exist "%TTS_DIR%" (
    echo The TTS-Story folder exists but setup.bat is missing.
    echo Rename or remove "%TTS_DIR%" and retry.
    pause
    exit /b 1
  )
  echo Downloading TTS-Story source into the optional engines folder...
  git clone --depth 1 https://github.com/Xerophayze/TTS-Story.git "%TTS_DIR%"
  if errorlevel 1 (
    echo TTS-Story download failed.
    pause
    exit /b 1
  )
) else (
  echo Existing TTS-Story source found. This script will not overwrite or update it.
)

pushd "%TTS_DIR%"
call setup.bat
set "RESULT=%ERRORLEVEL%"
popd
if not "%RESULT%"=="0" (
  echo TTS-Story setup failed. Review the error above.
  pause
  exit /b %RESULT%
)
echo TTS-Story setup complete. Run start_tts_story.bat, then connect at http://127.0.0.1:5000 in Story Factory.
pause
