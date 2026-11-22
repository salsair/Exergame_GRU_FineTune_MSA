@echo off
rem Aplikasi Data Penelitian - klik dua kali untuk membuka.
rem Browser terbuka otomatis. Biarkan jendela hitam ini terbuka selama memakai aplikasi;
rem tutup jendela ini untuk keluar.
cd /d "%~dp0"
title Aplikasi Data Penelitian
set "PY=python"
if exist "venv\Scripts\python.exe" set "PY=venv\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" code\data_app.py
if errorlevel 1 (
  echo.
  echo Aplikasi berhenti dengan galat. Salin pesan di atas bila perlu bantuan.
  pause
)
