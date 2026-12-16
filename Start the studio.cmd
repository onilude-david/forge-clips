@echo off
title Forge clip studio
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python is not on this laptop yet. Read "docs\church-laptop.md", then run setup.ps1.
  pause
  exit /b 1
)
python -c "import cv2, numpy, PIL, faster_whisper" 2>nul
if errorlevel 1 (
  python scripts\doctor.py
  echo.
  echo Put the lines marked MUST FIX right, then open the studio again.
  pause
  exit /b 1
)
python studio\server.py --open
echo.
echo The studio has closed. Anything that was being cut carries on when you open it again.
pause
