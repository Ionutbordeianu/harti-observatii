# Trasabilitatea probelor

Fiecare rulare, legată de commitul executat, de scriptul exact și de datele folosite. Scriptul este dat prin identificatorul git al conținutului (`git show <blob>`), deci nu depinde de modificările ulterioare. Orele sunt UTC.

Limită: sursele care publică „ultima versiune” își șterg fișierele. Rezultatul se poate reverifica din jurnal, dar nu toate descărcările se pot repeta. De la 27.12 scripturile scriu și SHA-256 al fișierelor principale.

|Rulare|Pornită|Rezultat|Commit executat|Script și blob|Date|
|---|---|---|---|---|---|
|52082807392|2026-12-27 08:40|reușită|`e7dde432e323020282a03ca9a21d8e11e2a9a776`|fez_ploaie.py `2f4a4be6a7b5372c17e7630f0fb2a5ecde8b1218`|H40B, prima citire WCS; stratul EUMETView la ora rulării|
|52083300541|2026-12-27 08:45|reușită|`2d3ad5a6e9960ee887be92eb9eb64d9b1fd1cc6a`|fez_ploaie2.py `36770d90818fa92d50bebf67c4a17b5cbafc79ae`|H40B, structura GeoTIFF; ore inexistente|
|52083484154|2026-12-27 08:46|oprită|`c6ce4f4e5c81656e8da6fb1bd485c872950cb269`|fez_ploaie3.py `d4fec60aff98e678290a7991fe726a5aedc092d1`|neterminată (limită de timp); fără rezultate folosite|
|52085796824|2026-12-27 09:07|parțial eșuată|`1b442b3d9bd76917fb3a294a129eb102cf776ac6`|fez_ploaie3.py `03a5ac379ab7623735001521bdddef80c37a94f1`|viteza WCS; pluviometre și OPERA; oprită de o eroare a scriptului, folosită numai viteza|
|52088156277|2026-12-27 09:28|reușită|`20cb16223bd47e601d784a49bce62e43b8a385ab`|fez_ploaie3.py `ad08eb0e58d0b0807ec8664932d33aa993124260`|H40B 432 de termene până la 27.12 08:00 și 24.12 15:00 înapoi; `data/stations.js` 24.12 09 – 27.12 08; cadrul radar 202612270915; OPERA ACRR 26 h|
|52088786104|2026-12-27 09:33|reușită|`480111a99e623b1ea11366e421fd1bebfdcd41b5`|fez_ploaie3.py `1395ab02fc70c85d1a51f9f0e109330bf4e793c3`|H40B 432 de termene până la 27.12 09:00; OPERA 24 h; 13 puncte la 24.12 12:50|
|52090963074|2026-12-27 09:53|reușită|`3dd9545fe24471d956e8235cbf042f00bb2e88c3`|inventar/auxiliare.py `aea365b492296c5511482445b0489e242b9e28d2`<br>inventar/comun.py `3750c163c32949886c1cc8eee3747fc61433a1a2`<br>inventar/modele.py `fe36dc86d8c3745f49cf0f10a08bb9c3749603da`<br>inventar/radar_statii.py `a28257b8141bc21aa922a03408ef5c975fbff1b1`<br>inventar/satelit.py `959302e58f9a5b1ef1d2bd9c65dc67f91381a45e`|modele, satelit, radar, stații, auxiliare: ultimele fișiere publicate la ora rulării|
|52091839493|2026-12-27 10:01|reușită|`cf386bcfed905b134791bfadd940f0517141c9ff`|inventar/runda2.py `01691a50a95fb0a11dcc7c88ff85fc6ffb738095`<br>inventar/comun.py `3750c163c32949886c1cc8eee3747fc61433a1a2`<br>inventar/modele.py `4f096e34c341404e81c7e2d9c7f49a9ff22430d7`|DWD v1, CHMI 00 și 12 UTC, IMGW|
|52092340176|2026-12-27 10:05|reușită|`1be4f5993812a7317d8834f1d12a70fdc4d43e52`|inventar/runda3.py `57e5ec67f086e36e6694b19521ae82147ee435c6`|catalog ANM, ALARO, LSA SAF, IMS|
|52092713833|2026-12-27 10:08|reușită|`3c09320a2763ac3076c14e669a8398bc83e5438f`|inventar/runda4.py `b25104e786ae9152b9cc16ff1c1e4e223636a271`|ICON-EU, COSMO IMGW, avertizări|
|52092923073|2026-12-27 10:10|reușită|`16658adf3efc11ab95833dc00a9bbaf1035ccf1c`|inventar/runda5.py `0f36533760ec888ad4c64ce5d07d5c9249738d7b`|ICON IMGW|
|52093958283|2026-12-27 10:19|reușită|`7548129a0d22030a3b543ced7500dd029c826c07`|inventar/magazin.py `a430ef1c3c65198e2310c200b0b96688afaef084`|Data Store: 0681, 0683, 0684, 0686, 0691, 0678, ultimul ciclu|
|52077944678|2026-12-27 07:55|reușită|`c8197cc4e9090cf47380b6da9270e2ab873d6e61`|.github/workflows/eum_timp.yml `7856b3226197d10d09c54cf48e6f264f31e5421e`|PR #42 `b044a54` față de main `178aeff`; EUMETNET la ora rulării|
|52080240509|2026-12-27 08:17|reușită|`205595b9bf0c974a773fe1b60ca1985789722912`|audit_nowcast.cjs `730e915aa4ffa4bd1541c63e6c422a400c0d1782`|interfața `04bd7c9`; date de probă din script|
|52095314708|2026-12-27 10:31|parțial eșuată|`11a76cf8ec92a95c1f451e1689eaa4ee7a7a6004`|proba27/coloane.py `e7fd6613bd47a268371c8eed67654f7d05e8caeb`<br>proba27/cumule_real.py `5893f66b52c7e3a35768d6303ce43631d8806771`<br>proba27/li.py `1e82911ac168cb06b64f7b98365d942c4c70335f`<br>proba27/semantica.py `6d78bf2637447e32a0ce0ac802839fb0098ed5b1`|cumule_real: copia stării producției, 27 de ore, SHA-256 `f5ed738275b52a51fd0c640937f61993a16569d0c768657d4732aec43ac74ce1`, cod `cumule.py` 078cc19 și main 178aeff; ALADIN 27.12 00 UTC, SURFPREC_TOTAL SHA-256 `90f58e3776d1be0b…`; ECMWF 27.12 00 UTC; paginile publice cu SHA-256 în jurnal; H40B 24.12 12:50. Jobul `coloane` a eșuat (profil de probă incomplet) și a fost reluat|
|52096422573|2026-12-27 10:41|reușită|`8dcb3cc47510936d48aaa001fc6f07ea148878da`|proba27/coloane.py `c430a55d3d9976a8706f30104149dd7b1ffc7ab5`|6 volume radar, cu ora și SHA-256 în jurnal|
|52097721893|2026-12-27 10:53|oprită|`6a17b47abaac3b03667387554c0a71b44755659f`|proba27/semantica.py `b21451cee093d5e28c7a7a72405b697c367db9c8`|oprită: repeta rezultatul ALADIN deja obținut|
|52098785457|2026-12-27 11:02|reușită|`431a31a833db377715db3f9d543fcec15f6ad5fd`|proba27/documente.py `4652076cba343513e497b25acd7ec3bb45bc57a2`|`Popis_obsahu.xlsx` SHA-256 `60b48f6f47150996…`, `gribtab`, `grib2table`|
|52099004156|2026-12-27 11:04|reușită|`78a210d44ff4b98a3ce3053d9d5b467836ce02f6`|proba27/resurse.py `6af9433ba8a1f7ceb9c2274b9fa77e180e48735b`|ultimele fișiere ale fiecărei surse la ora rulării; LI, un ciclu|

Regulă pentru rulările viitoare: commitul, blobul scriptului și SHA-256 al datelor se scriu în prima linie a jurnalului; manifestul propus cere SHA-ul complet al codului și refuză publicarea fără el.
