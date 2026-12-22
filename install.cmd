@echo off
title VoiceYourAI installer
if not exist "%~dp0install.ps1" (
  echo Extract the whole ZIP first, then run install.cmd from the extracted folder.
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
set RESULT=%ERRORLEVEL%
echo.
pause
exit /b %RESULT%
