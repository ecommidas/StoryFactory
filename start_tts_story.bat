@echo off
setlocal
set "TTS_DIR=%~dp0engines\tts-story"
if not exist "%TTS_DIR%\run.bat" (
  echo TTS-Story is not installed. Run setup_tts_story.bat first.
  pause
  exit /b 1
)
pushd "%TTS_DIR%"
call run.bat
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%
