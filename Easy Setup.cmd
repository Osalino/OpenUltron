@echo off
rem Reomo edition: double-click this once. It installs what Ultron needs, then starts it.
title Ultron - Reomo edition setup
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\easy-setup.ps1" %*
if errorlevel 1 (
  echo.
  echo Setup stopped. The reason is above. Fix it and double-click this file again:
  echo it carries on from where it stopped.
)
echo.
pause
