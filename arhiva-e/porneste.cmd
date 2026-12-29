@echo off
setlocal
set "PS=powershell"
if exist "%LocalAppData%\Python\bin\python.exe" set "PATH=%LocalAppData%\Python\bin;%PATH%"
powershell -NoProfile -Command "exit 7" >nul 2>&1
if %errorlevel% equ 7 goto porneste
set "PS=%SystemRoot%\SysWOW64\WindowsPowerShell\v1.0\powershell.exe"
"%PS%" -NoProfile -Command "exit 7" >nul 2>&1
if %errorlevel% equ 7 goto rezerva
echo PowerShell nu porneste pe acest calculator. Nu s-a facut nimic.
pause
exit /b 9
:rezerva
echo PowerShell pe 64 de biti nu porneste; folosesc varianta pe 32 de biti.
:porneste
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0arhiva_e.ps1" %*
set "COD=%errorlevel%"
echo Cod: %COD%
pause
exit /b %COD%
