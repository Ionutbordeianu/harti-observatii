@echo off
setlocal
title Colector ANM Open Data pe D
echo Aduce prognozele ANM Open Data pe D:. Nu publica nimic si nu sterge nimic. Pastreaza cel putin 50 GB liberi.
if not exist "%~dp0colector_anm.py" goto incomplet
if not exist "%~dp0surse.json" goto incomplet
call "%~dp0pregateste.cmd"
if errorlevel 1 goto gata
"%PY%" "%~dp0colector_anm.py" %*
set "COD=%errorlevel%"
echo.
echo Cod: %COD%   (0 = bine, 1 = au ramas fisiere, 3 = serverul ANM nu raspunde, 4 = spatiu sau buget)
if not defined COLECTOR_FARA_PAUZA pause
exit /b %COD%
:incomplet
echo Lipsesc fisiere: dezarhiveaza tot dosarul, nu porni din arhiva zip.
:gata
if not defined COLECTOR_FARA_PAUZA pause
exit /b 9
