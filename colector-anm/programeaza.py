"""Creeaza sarcina Windows a colectorului, numai pentru contul curent, cu drepturi obisnuite. Argumentele se dau mai departe colectorului."""
import os, subprocess, sys, tempfile
from xml.sax.saxutils import escape as x
A = os.path.dirname(os.path.abspath(__file__)); NUME = "Colector ANM Open Data"; W = os.path.join(os.path.dirname(sys.executable), "pythonw.exe"); W = W if os.path.isfile(W) else sys.executable
arg = subprocess.list2cmdline([os.path.join(A, "colector_anm.py"), "--jurnal"] + sys.argv[1:]); eu = subprocess.run(["whoami"], capture_output=True, text=True).stdout.strip()
T = f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
<RegistrationInfo><Description>Aduce prognozele ANM Open Data pe D:, pentru cercetare. Nu publica nimic.</Description></RegistrationInfo>
<Triggers><TimeTrigger><Repetition><Interval>PT30M</Interval></Repetition><StartBoundary>2026-12-29T00:07:00</StartBoundary><Enabled>true</Enabled></TimeTrigger></Triggers>
<Principals><Principal id="Author"><UserId>{x(eu)}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>true</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable><RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable><ExecutionTimeLimit>PT4H</ExecutionTimeLimit><Priority>8</Priority></Settings>
<Actions Context="Author"><Exec><Command>{x(W)}</Command><Arguments>{x(arg)}</Arguments><WorkingDirectory>{x(A)}</WorkingDirectory></Exec></Actions></Task>"""
f = os.path.join(tempfile.gettempdir(), "colector_anm_sarcina.xml"); open(f, "w", encoding="utf-16").write(T); r = subprocess.run(["schtasks", "/Create", "/TN", NUME, "/XML", f, "/F"], capture_output=True, text=True); os.remove(f); print(r.stdout.strip() or r.stderr.strip())
if r.returncode: print("Sarcina NU a fost creata."); sys.exit(1)
print("Sarcina este creata. Prima rulare vine in cel mult 30 de minute, cu laptopul la priza. Rapoartele: D:\\Meteo_Arhiva\\ANM_OpenData_2027\\rapoarte")
