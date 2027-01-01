@echo off
setlocal
title Colectorul meteo: toti pasii dintr-o data
if not exist "%~dp0ACTUALIZEAZA.cmd" goto incomplet
if not exist "%~dp0actualizeaza.py" goto incomplet
if not exist "%~dp0copie.py" goto incomplet
echo Acest fisier face singur, pe rand:
echo   1. pune versiunea noua a colectorului; datele adunate raman neatinse
echo   2. copiaza arhiva meteo pe stick si verifica fiecare fisier
echo   3. creeaza o sarcina Windows care reia copia o data pe zi, pentru contul tau
echo   4. pregateste fisierul de trimis
echo Nu sterge nimic. Poate dura o ora. Lasa laptopul la priza si stickul conectat.
echo.
set "LIT=%~1"
if not defined LIT for %%L in (F G H I J K L M) do if not defined LIT if exist "%%L:\Backup_Meteo\" set "LIT=%%L"
if not defined LIT set /p "LIT=Conecteaza stickul si scrie litera lui (de exemplu F): "
if not defined LIT echo Nu s-a schimbat nimic.& pause & exit /b 0
echo Copia se face pe discul %LIT%.
if defined COLECTOR_FARA_PAUZA goto da
set "R="
set /p "R=Scrie DA si apasa Enter: "
if /i not "%R%"=="DA" echo Nu s-a schimbat nimic.& pause & exit /b 0
:da
set "FARA=%COLECTOR_FARA_PAUZA%"
set "COLECTOR_FARA_PAUZA=1"
set "COLECTOR_DOSAR_TXT=%TEMP%\colector_dosar.txt"
del "%COLECTOR_DOSAR_TXT%" >nul 2>&1
echo.
echo ===== PASUL 1 din 4: versiunea noua =====
call "%~dp0ACTUALIZEAZA.cmd"
if errorlevel 1 set "PAS=1, versiunea noua"& goto oprit
set "D="
if exist "%COLECTOR_DOSAR_TXT%" set /p D=<"%COLECTOR_DOSAR_TXT%"
if not defined D set "PAS=1, dosarul colectorului"& goto oprit
schtasks /Run /TN "Colector ANM Open Data" >nul 2>&1
schtasks /Run /TN "Colector radar si prognoze" >nul 2>&1
echo.
echo ===== PASUL 2 din 4: copia pe stick. Dureaza cel mai mult; nu inchide fereastra =====
call "%D%\COPIE.cmd" %LIT%
set "KC=%errorlevel%"
if not "%KC%"=="0" if not "%KC%"=="6" set "PAS=2, copia"& goto oprit
echo.
echo ===== PASUL 3 din 4: copia zilnica =====
call "%D%\PROGRAMEAZA_COPIA.cmd"
if errorlevel 1 set "PAS=3, copia zilnica"& goto oprit
echo.
echo ===== PASUL 4 din 4: fisierul de trimis =====
call "%D%\VEZI_RAPORT.cmd"
echo.
echo *****************************************************
echo   GATA. TOTI CEI 4 PASI AU REUSIT.
if "%KC%"=="6" echo   Copia este buna, dar dovada nu este completa; motivul este in raport.
echo   Trimite-i lui Claude: D:\Meteo_Arhiva\DOVEZI_AUDIT.zip
echo *****************************************************
if not defined FARA explorer /select,"D:\Meteo_Arhiva\DOVEZI_AUDIT.zip"
if not defined FARA pause
exit /b 0
:oprit
echo.
echo *****************************************************
echo   S-A OPRIT LA PASUL %PAS%. Nu s-a sters nimic.
echo   Fa o poza la fereastra si trimite-i-o lui Claude.
echo *****************************************************
if not defined FARA pause
exit /b 5
:incomplet
echo Intai dezarhiveaza fisierul zip: clic dreapta pe el, apoi Extract All. Nu porni din arhiva.
if not defined COLECTOR_FARA_PAUZA pause
exit /b 9
