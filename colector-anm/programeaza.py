"""Creeaza cele doua sarcini Windows (sau, cu --copia, numai copia zilnica), numai pentru contul curent, cu drepturi obisnuite. Argumentele se dau mai departe colectorului de prognoze ANM."""
import os, subprocess, sys, tempfile
from xml.sax.saxutils import escape as x
A = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(os.path.dirname(sys.executable), "pythonw.exe"); W = W if os.path.isfile(W) else sys.executable; eu = subprocess.run(["whoami"], capture_output=True, text=True).stdout.strip()
SARCINI = (("Colector ANM Open Data", "Aduce prognozele ANM Open Data pe D:, pentru cercetare. Nu publica nimic.", "colector_anm.py", sys.argv[1:], "PT30M", "2026-12-29T00:07:00", "PT4H"),
           ("Colector radar si prognoze", "Pastreaza pe D: prognoza publicata 0-8 h si volume radar ANM, pentru cercetare. Nu publica nimic.", "colector_radar.py", ["--radacina", r"D:\Meteo_Arhiva\sarcina_radar", "--liber-gb", "1", "--minute", "1"] if os.environ.get("COLECTOR_PROBA") else [], "PT15M", "2026-12-29T00:12:00", "PT1H"))
COPIA = sys.argv[1:2] == ["--copia"]
if COPIA: SARCINI = (("Copie zilnica colector", "Copiaza ce este nou din arhiva meteo pe discul copiei, cu SHA-256. Nu sterge nimic.", "copie.py", ["--automat"], "P1D", "2027-01-01T12:20:00", "PT6H"),)
for NUME, ce, prog, a, pas, de, max_ in SARCINI:
    arg = subprocess.list2cmdline([os.path.join(A, prog)] + ([] if COPIA else ["--jurnal"]) + a)
    T = f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
<RegistrationInfo><Description>{x(ce)}</Description></RegistrationInfo>
<Triggers><TimeTrigger><Repetition><Interval>{pas}</Interval></Repetition><StartBoundary>{de}</StartBoundary><Enabled>true</Enabled></TimeTrigger></Triggers>
<Principals><Principal id="Author"><UserId>{x(eu)}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>true</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable><RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable><ExecutionTimeLimit>{max_}</ExecutionTimeLimit><Priority>8</Priority></Settings>
<Actions Context="Author"><Exec><Command>{x(W)}</Command><Arguments>{x(arg)}</Arguments><WorkingDirectory>{x(A)}</WorkingDirectory></Exec></Actions></Task>"""
    f = os.path.join(tempfile.gettempdir(), "colector_sarcina.xml"); open(f, "w", encoding="utf-16").write(T); r = subprocess.run(["schtasks", "/Create", "/TN", NUME, "/XML", f, "/F"], capture_output=True, text=True); os.remove(f); print(r.stdout.strip() or r.stderr.strip())
    if r.returncode: print("Sarcina NU a fost creata:", NUME); sys.exit(1)
print("Copia zilnica este programata, la 12:20 sau cand porneste laptopul. Rezultatul apare in VEZI_RAPORT.cmd.") if COPIA else print("Cele doua sarcini sunt create. Pornesc singure, cu laptopul la priza. Rapoartele sunt in D:\\Meteo_Arhiva, in dosarele rapoarte.")
