@echo off
setlocal
title Actualizarea colectorului meteo
if not exist "%~dp0actualizeaza.ps1" goto incomplet
if not exist "%~dp0masuri.py" goto incomplet
if not exist "%~dp0colector_radar.py" goto incomplet
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0actualizeaza.ps1"
set "COD=%errorlevel%"
if not defined COLECTOR_FARA_PAUZA pause
exit /b %COD%
:incomplet
echo Intai dezarhiveaza tot fisierul zip: clic dreapta pe el, apoi Extract All. Nu porni din arhiva.
if not defined COLECTOR_FARA_PAUZA pause
exit /b 9
