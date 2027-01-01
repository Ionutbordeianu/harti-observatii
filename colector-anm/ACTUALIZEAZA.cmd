@echo off
setlocal
title Actualizarea colectorului meteo
if not exist "%~dp0actualizeaza.py" goto incomplet
if not exist "%~dp0masuri.py" goto incomplet
if not exist "%~dp0colector_radar.py" goto incomplet
set "PYA="
for %%P in ("D:\colector-anm\mediu\Scripts\python.exe" "%LocalAppData%\Python\bin\python.exe" "%LocalAppData%\Programs\Python\Python314\python.exe" "%LocalAppData%\Programs\Python\Python313\python.exe" "%LocalAppData%\Programs\Python\Python312\python.exe" "%ProgramFiles%\Python314\python.exe" "%ProgramFiles%\Python313\python.exe") do if not defined PYA if exist %%P set "PYA=%%~P"
if not defined PYA for %%P in (python.exe) do if not "%%~$PATH:P"=="" echo "%%~$PATH:P" | find /i "WindowsApps" >nul || set "PYA=%%~$PATH:P"
if not defined PYA echo Nu gasesc Python. Nu s-a schimbat nimic. Trimite o poza.& set "COD=9"& goto gata
echo Folosesc %PYA%
"%PYA%" "%~dp0actualizeaza.py"
set "COD=%errorlevel%"
:gata
if not defined COLECTOR_FARA_PAUZA pause
exit /b %COD%
:incomplet
echo Intai dezarhiveaza tot fisierul zip: clic dreapta pe el, apoi Extract All. Nu porni din arhiva.
if not defined COLECTOR_FARA_PAUZA pause
exit /b 9
