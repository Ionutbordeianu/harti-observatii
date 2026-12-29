@echo off
setlocal
title Programeaza colectorul ANM
echo Se creeaza o sarcina Windows numai pentru contul tau, fara drepturi de administrator:
echo   nume: Colector ANM Open Data
echo   la fiecare 30 de minute, cat timp esti conectat in Windows; reia dupa repornire
echo   scrie numai in D:\Meteo_Arhiva\ANM_OpenData_2027; se opreste la 30 GB sau cand raman 50 GB liberi
echo Se opreste oricand cu OPRESTE.cmd.
echo.
if defined COLECTOR_FARA_PAUZA goto da
set "R="
set /p "R=Scrie DA pentru a o crea: "
if /i not "%R%"=="DA" echo Nu s-a schimbat nimic.& pause & exit /b 0
:da
call "%~dp0pregateste.cmd"
if errorlevel 1 goto gata
"%PY%" "%~dp0programeaza.py" %*
:gata
set "COD=%errorlevel%"
if not defined COLECTOR_FARA_PAUZA pause
exit /b %COD%
