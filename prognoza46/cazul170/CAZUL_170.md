# Cele 170 de puncte cu ploaie, toate ratate

**Sursa.** Jurnalul rulării 50027802390 (17.12.2026, 10:09 UTC): `IMGW recent 4-6 h … ANM [59349, 170, 0, 1, 0] mix [59349, 170, 0, 0, 0]`: 59 349 de verificări, 170 cu ploaie, 0 detectate, 1 alarmă falsă. Descompunerea pe cazuri: `IMGW46H.txt`, din jurnalele aceleiași zile. Suma pe cazuri dă exact 170.

## Demonstrat

- **Nu sunt 170 de locuri și nici mai multe episoade.** Sunt 25 de perechi oră–termen dintr-o singură dimineață, 17.12, 7 ore valabile între 03 și 10 UTC. Aceleași câteva puncte (1–19 pe oră) se numără din nou la fiecare termen.
- **Nu era nimic de deplasat.** În cele 131 de cazuri cu diagnostic complet, 130 erau uscate la emitere.
- **Niciun scenariu nu le atingea.** Algoritmul de atunci cerea 3 voturi din 5 deplasări ale ecoului: 121 aveau 0 voturi, 10 aveau 1 vot.
- **Corecția IMGW nu putea ajuta.** Ea schimba numai punctele cu 2 sau 3 voturi.
- **Nici modelele IMGW nu vedeau ploaia:** ALARO 4 km 0 din 218, AROME 0 din 170, ICON 2,5 km 0 din 130; ultimele două aveau 17 și 153 de alarme false în alte locuri.
- **Ploaie foarte slabă:** 116 din 131 erau sub 1 mm/h, la pragul de 0,1 mm/h.
- **Coborârea pragului nu era o soluție:** cu un singur vot, 14 detecții în plus și 1 787 de alarme false în plus (`IMGW46R`, 185 de puncte ploioase).

## Ipoteză, nedemonstrată

O parte pot fi ecouri radar parazite, nu ploaie: puncte izolate, slabe, pe care nu le vedea niciun model. Pluviometrele din acele puncte nu au fost verificate.

## Ce înseamnă pentru algoritmul nou

Extrapolarea nu poate produce ploaie acolo unde nu există ecou. Pentru formare este nevoie de model și de mediul atmosferic, într-o ramură separată. Cazul în sine nu poate valida un algoritm: are o singură dimineață și nicio sursă care să fi semnalat ploaia. Pentru validare trebuie multe zile.
