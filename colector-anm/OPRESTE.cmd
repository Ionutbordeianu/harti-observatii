@echo off
echo Se scot numai sarcinile ale colectorului. Datele de pe D: raman.
schtasks /End /TN "Colector ANM Open Data" >nul 2>&1
schtasks /Delete /TN "Colector ANM Open Data" /F
schtasks /End /TN "Colector radar si prognoze" >nul 2>&1
schtasks /Delete /TN "Colector radar si prognoze" /F
schtasks /End /TN "Copie zilnica colector" >nul 2>&1
schtasks /Delete /TN "Copie zilnica colector" /F >nul 2>&1
if not defined COLECTOR_FARA_PAUZA pause
