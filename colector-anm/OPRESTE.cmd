@echo off
echo Se scot numai cele doua sarcini ale colectorului. Datele de pe D: raman.
schtasks /End /TN "Colector ANM Open Data" >nul 2>&1
schtasks /Delete /TN "Colector ANM Open Data" /F
schtasks /End /TN "Colector radar si prognoze" >nul 2>&1
schtasks /Delete /TN "Colector radar si prognoze" /F
if not defined COLECTOR_FARA_PAUZA pause
