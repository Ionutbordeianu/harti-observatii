# Ghiduri de Analiză Meteorologică & Satelit NRT

Documentație operațională pentru interpretarea produselor satelitare în timp real, analiza sinoptico-dinamică și nowcasting-ul pe România (cu accent pe Galați, Lunca Dunării, Dobrogea și Carpații de Curbură), precum și citirea profilurilor verticale.

---

## 1. Canale și Compozite RGB (Catalog NRT)

| Produs / Canal | Ce evidențiază | Utilizare operațională (Nowcasting) |
| :--- | :--- | :--- |
| **IR 10.8 µm** | Temperatura vârfului norilor (BT) | Identifică nucleele convective reci (< -55°C), rata de răcire a vârfurilor și structurile de tip *overshooting top*. |
| **WV 6.2 / 7.3 µm** | Umezeala în troposfera medie și superioară | Urmărește intruziunile de aer uscat (benzi întunecate), poziția curentului jet, talvegurile de altitudine și anomaliile PV. |
| **HRV / VIS 0.6 µm** | Textură fină, umbre, albedou (doar ziua) | Detectează inițierea convectivă (linii de convergență, Cu congestus), topografia domurilor CB și limitele ceții/stratusului. |
| **Airmass RGB** | Mase de aer, anomalii PV, jet stream | Roșu/portocaliu = aer stratosferic uscat (forțaj dinamic); verde = aer polar/rece; albastru/alb = nori înalți, groși. |
| **Severe Storms / Convection RGB** | Curenți ascendenți intenși cu particule mici de gheață | Galben intens = convecție severă (risc de grindină mare, vijelii). |
| **Night Microphysics RGB** | Ceață, stratus jos vs. nori înalți (noaptea) | Turcoaz/verde deschis = ceață sau stratus jos (Lunca Dunării / Galați); roșu/roz = cirrus subțire. |
| **Sandwich (HRV + IR 10.8)** | Textură vizibilă suprapusă pe temperatura IR | Corelează domurile convective (*overshooting tops*) și inelele reci (*cold-U / cold-ring*) cu severitatea furtunii. |

---

## 2. Analiză Sinoptico-Dinamică & Nowcasting — România

### Regim de Vară (Convecție)
* **Carpații de Curbură & Subcarpați:** Inițiere orografică timpurie; propagare spre est/sud-est (Câmpia Siretului, Galați) în flux de VNV/V la 500 hPa.
* **Lunca Dunării & Bălțile Brăilei/Galați:** Aport local de umezeală în stratul limită (crește CAPE, coboară LCL), favorizând intensificarea QLCS și MCS.
* **Dobrogea & Marea Neagră:** Frontul de briză marină generează linii de convergență locale care declanșează celule izolate intense chiar și la forțaj sinoptic slab.
* **Semnale de severitate:** Forfecare 0–6 km > 15–20 m/s + MLCAPE > 1000 J/kg + intruziune uscată în WV 6.2 → risc de supercelule, grindină și *downburst*.

### Regim de Iarnă (Sinoptic & Strat Limită)
* **Cuplaj Ciclon Mediteranean + Anticiclon Est-European:** Gradient baric strâns pe estul/sud-estul țării → Crivăț și viscol sever în Moldova de Sud, Galați și Bărăgan.
* **Polei / Ploaie înghețată:** Advecție caldă în altitudine (850 hPa > 0°C) peste o pernă de aer rece blocată la sol (*cold air damming*).
* **Ceață și stratus jos pe Dunăre:** În regim anticiclonic cu inversiune termică, monitorizează **Night Microphysics RGB** pentru persistența ceții pe culoarul Dunării și Siretului.

---

## 3. Interpretarea Profilurilor Verticale

* **Skew-T (T și Td):** Ecartul `T - Td` mic indică straturi saturate; panta curbei T arată stabilitatea (inversiuni, izotermii, straturi instabile).
* **Temperatura termometrului umed ($T_w$):** Dacă $T_w \le 0^\circ	ext{C}$ pe toată coloana, precipitațiile rămân solide (ninsoare) chiar și la $T = +1\dots+2^\circ	ext{C}$ la sol.
* **DGZ (Dendritic Growth Zone, -12°C … -18°C):** Dacă mișcarea ascendentă ($\omega$) și saturația coincid cu DGZ → ninsori abundente cu fulgi mari.
* **„Nas cald” (Warm Nose):** Strat cu $T > 0^\circ	ext{C}$ deasupra unui strat sub-îngheț la sol. Nas cald pronunțat (> +2…+3°C) + strat rece subțire la sol → **polei**; strat rece mai gros la sol → **măzăriche (ice pellets)**.
* **$	heta_e$ (Temp. potențială echivalentă):** Scăderea $	heta_e$ cu înălțimea indică instabilitate convectivă/potențială.
* **Hodograf:** Curbură în sens orar (0–3 km) = advecție caldă + helicitate (SRH) ridicată → risc de rotație mezociclonică. Hodograf drept → risc de *splitting storms*.
* **Secțiune transversală A–A':** Evidențiază panta fronturilor (izoterme $	heta_e$), poziția curentului jet, adâncimea stratului umed și viteza verticală ($\omega$) față de orografia Carpaților.
