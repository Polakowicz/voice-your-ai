@echo off
title Uninstall VoiceYourAI
rem One line, because this file deletes itself while running
cd /d "%TEMP%" & powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0uninstall.ps1" %* & pause & exit
