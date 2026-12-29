"""Pasul cu cheia: numele acoperirilor fiecărei rulări păstrate; arată dacă toate ciclurile au aceeași listă. Din el s-a scris acoperiri.json."""
import json
from client import Client, S005, S01
from monitor import lista
C = Client()
for n, s in (("005", S005), ("01", S01)):
    R = lista(C.cere(s, "GetCapabilities", [("language", "eng")])[1]); z = sorted(R); U = max(R.values(), key=len); print("AL|", n, {q[5:13]: len(R[q]) for q in z}, "aceeași listă la rulările cu numărul maxim:", all(R[q] == U for q in z if len(R[q]) == len(U)), flush=True)
    L = sorted(U)
    for k in range(0, len(L), 12): print("AL:%s:%s" % (n, json.dumps(L[k:k + 12])))
