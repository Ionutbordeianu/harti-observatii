@echo off
setlocal
title A doua copie a arhivei meteo
echo Copiaza arhiva D:\Meteo_Arhiva pe ALT disc fizic si dovedeste ca se poate reface din copie.
echo Nu sterge nimic. Colectarea continua in acest timp.
echo.
set "LIT=%~1"
if not defined LIT set /p "LIT=Conecteaza discul extern si scrie litera lui (de exemplu F): "
if not defined LIT echo Nu s-a copiat nimic.& pause & exit /b 0
call "%~dp0pregateste.cmd"
if errorlevel 1 goto gata
"%PY%" "%~dp0copie.py" "%LIT%" %2 %3 %4 %5
:gata
set "COD=%errorlevel%"
echo.
echo Cod: %COD%   (0 = bine, 2 = disc nepotrivit, 4 = nu este loc, 5 = fisiere cu probleme, 6 = copia este buna, dar dovada nu este completa)
if not defined COLECTOR_FARA_PAUZA pause
exit /b %COD%
