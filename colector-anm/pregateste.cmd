rem Gaseste Python si pregateste mediul propriu, in dosarul programului. Nu cere drepturi de administrator. Seteaza PY.
set "PY="
if exist "%~dp0mediu\Scripts\python.exe" set "PY=%~dp0mediu\Scripts\python.exe"
if defined PY goto are_mediu
set "BAZA="
for %%P in ("%LocalAppData%\Python\bin\python.exe" "%LocalAppData%\Programs\Python\Python314\python.exe" "%LocalAppData%\Programs\Python\Python313\python.exe" "%LocalAppData%\Programs\Python\Python312\python.exe" "%ProgramFiles%\Python314\python.exe" "%ProgramFiles%\Python313\python.exe") do if not defined BAZA if exist %%P set "BAZA=%%~P"
if not defined BAZA for %%P in (python.exe) do if not "%%~$PATH:P"=="" echo "%%~$PATH:P" | find /i "WindowsApps" >nul || set "BAZA=%%~$PATH:P"
if not defined BAZA goto fara_python
"%BAZA%" -c "import sys; sys.exit(0 if sys.version_info[:2] >= (3, 10) else 1)" >nul 2>&1
if errorlevel 1 goto fara_python
echo Pregatesc mediul propriu, o singura data...
"%BAZA%" -m venv "%~dp0mediu"
if errorlevel 1 goto fara_python
set "PY=%~dp0mediu\Scripts\python.exe"
"%PY%" -m pip install --quiet --disable-pip-version-check --only-binary=:all: numpy eccodes h5py
if errorlevel 1 echo Nu s-au putut instala ecCodes si h5py. Merg mai departe: fisierele se verifica dupa structura, nu si prin decodare completa.
:are_mediu
"%PY%" -c "import h5py, numpy, eccodes" >nul 2>&1
if not errorlevel 1 exit /b 0
echo Completez mediul cu h5py, numpy si ecCodes...
"%PY%" -m pip install --quiet --disable-pip-version-check --only-binary=:all: numpy eccodes h5py
exit /b 0
:fara_python
echo Lipseste Python 3.10 sau mai nou. In Command Prompt scrie:
echo    winget install --id Python.Python.3.14 -e
echo apoi inchide fereastra si porneste din nou acest fisier.
exit /b 9
