@echo off
setlocal
title Copia zilnica a arhivei meteo
echo Se creeaza o sarcina Windows numai pentru contul tau, fara drepturi de administrator:
echo   Copie zilnica colector: o data pe zi copiaza ce este nou pe discul pe care ai rulat COPIE.cmd
echo   recunoaste discul dupa un semn pus de COPIE.cmd, chiar daca isi schimba litera; nu sterge nimic
echo   daca discul nu este conectat, noteaza; dupa 2 zile fara copie apare o fereastra
echo Porneste intai COPIE.cmd, o data. Se opreste cu OPRESTE.cmd, impreuna cu celelalte sarcini.
echo.
if defined COLECTOR_FARA_PAUZA goto da
set "R="
set /p "R=Scrie DA pentru a o crea: "
if /i not "%R%"=="DA" echo Nu s-a schimbat nimic.& pause & exit /b 0
:da
call "%~dp0pregateste.cmd"
if errorlevel 1 goto gata
"%PY%" "%~dp0programeaza.py" --copia
:gata
set "COD=%errorlevel%"
if not defined COLECTOR_FARA_PAUZA pause
exit /b %COD%
