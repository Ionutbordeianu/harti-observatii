@echo off
setlocal
title Prognoza operationala si radar pe D
echo Pastreaza pe D: prognoza publicata 0-8 h si volume radar ANM. Nu publica nimic si nu sterge nimic. Pastreaza cel putin 50 GB liberi.
if not exist "%~dp0colector_radar.py" goto incomplet
if not exist "%~dp0colector_anm.py" goto incomplet
call "%~dp0pregateste.cmd"
if errorlevel 1 goto gata
"%PY%" "%~dp0colector_radar.py" %*
set "COD=%errorlevel%"
echo.
echo Cod: %COD%   (0 = bine, 1 = au ramas fisiere, 2 = disc sau dosar, 3 = un server nu raspunde, 4 = spatiu sau buget, 5 = date pierdute sau stricate, 6 = emiteri pierdute azi, 8 = nimic pastrat inca)
if not defined COLECTOR_FARA_PAUZA pause
exit /b %COD%
:incomplet
echo Lipsesc fisiere: dezarhiveaza tot dosarul, nu porni din arhiva zip.
:gata
if not defined COLECTOR_FARA_PAUZA pause
exit /b 9
