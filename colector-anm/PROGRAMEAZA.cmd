@echo off
setlocal
title Programeaza colectorul ANM
echo Se creeaza doua sarcini Windows numai pentru contul tau, fara drepturi de administrator:
echo   Colector ANM Open Data: prognozele ANM, la 30 de minute, cel mult 90 GB
echo   Colector radar si prognoze: prognoza publicata 0-8 h, cel mult 25 GB, si radarul ANM, cel mult 15 GB pana la 1 mai, apoi 45 GB; la 15 minute
echo   scriu numai in D:\Meteo_Arhiva; se opresc cand raman 50 GB liberi; lucreaza cat esti conectat in Windows, cu laptopul la priza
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
