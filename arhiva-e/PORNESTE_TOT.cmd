@echo off
setlocal
title Arhiva NOWCAST pe D
echo Verific ce este nevoie. Programul nu sterge nimic si pastreaza cel putin 20 GB liberi pe D:.
if not exist "%~dp0porneste.cmd" goto incomplet
if not exist "%~dp0arhiva_e.ps1" goto incomplet
if not exist "%~dp0asteptate.json" goto incomplet
if not exist D:\ goto fara_d
where gh >nul 2>&1
if errorlevel 1 goto fara_gh
where git >nul 2>&1
if errorlevel 1 goto fara_git
gh auth status --hostname github.com >nul 2>&1
if not errorlevel 1 goto conectat
echo Nu esti conectat la GitHub. Se deschide browserul: introdu acolo codul afisat aici si aproba.
gh auth login --hostname github.com --git-protocol https --web
gh auth status --hostname github.com >nul 2>&1
if errorlevel 1 goto neconectat
:conectat
gh api repos/Ionutbordeianu/harti-observatii -q .full_name
if errorlevel 1 goto fara_acces
if exist "%LocalAppData%\Python\bin\python.exe" set "PATH=%LocalAppData%\Python\bin;%PATH%"
python -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 14) else 1)" >nul 2>&1
if errorlevel 1 goto numai_arhiva
echo Python 3.14: gasit. Fac arhiva, apoi probez restaurarea celor cinci copii complete.
call "%~dp0porneste.cmd" -Restaurare %*
exit /b %errorlevel%
:numai_arhiva
echo Python 3.14 nu a fost gasit. Fac arhiva si verific SHA-256; proba de restaurare ramane pentru mai tarziu.
call "%~dp0porneste.cmd" %*
exit /b %errorlevel%
:incomplet
echo Lipsesc fisiere: dezarhiveaza tot dosarul, nu porni din arhiva zip.
goto gata
:fara_d
echo Partitia D: nu este disponibila.
goto gata
:fara_gh
echo Lipseste GitHub CLI. In Command Prompt: winget install --id GitHub.cli -e
goto gata
:fara_git
echo Lipseste Git. In Command Prompt: winget install --id Git.Git -e
goto gata
:neconectat
echo Conectarea la GitHub nu s-a incheiat.
goto gata
:fara_acces
echo Contul conectat nu poate citi depozitul sau nu este internet.
:gata
echo Nu s-a descarcat nimic. Trimite textul din fereastra.
pause
exit /b 9
