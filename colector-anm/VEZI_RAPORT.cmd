@echo off
setlocal
call "%~dp0pregateste.cmd"
if errorlevel 1 goto gata
"%PY%" "%~dp0colector_anm.py" --raport %*
if not defined COLECTOR_PROBA "%PY%" "%~dp0colector_radar.py" --raport
if not defined COLECTOR_PROBA "%PY%" "%~dp0masuri.py"
:gata
if not defined COLECTOR_FARA_PAUZA pause
