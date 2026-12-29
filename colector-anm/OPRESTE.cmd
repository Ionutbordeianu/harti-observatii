@echo off
echo Se scoate numai sarcina "Colector ANM Open Data". Datele de pe D: raman.
schtasks /End /TN "Colector ANM Open Data" >nul 2>&1
schtasks /Delete /TN "Colector ANM Open Data" /F
if not defined COLECTOR_FARA_PAUZA pause
