@echo off
title VoiceYourAI update
rem One line, because this file is replaced while running
cd /d "%TEMP%" & powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0update.ps1" %* & echo. & pause & exit
