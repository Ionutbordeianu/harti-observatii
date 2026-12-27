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
|52100782850|2026-12-27 11:20|reușită|`b040511ce4daabd8cac13ff121b85737ad14858e`|test_cumule.py, cumule-ploaie `078cc19`|26 de teste, Python 3.14, codul dinaintea corecțiilor B43|
|52108144848|2026-12-27 12:25|reușită|`9c05a9a4b36d5dbd1829647a38bae2a2fe3b1787`|audit_nowcast.cjs, audit_refacere.cjs, audit_memorie.cjs, testele autorului; testele `caf68f6`; h40b_test.cjs; proba27/amprente.py<br>audit_memorie.cjs `48a00cdd2c333ad1f201c38f74eed7d9533813d9`<br>audit_nowcast.cjs `730e915aa4ffa4bd1541c63e6c422a400c0d1782`<br>audit_refacere.cjs `660eb56272ab48eb81b57b4f3b893a4158f2eabb`<br>exemple/h40b_test.cjs `0ee17207a6a81c6bea19991835807f7c67c0b9d6`<br>proba27/amprente.py `522521d36364dabccf9f36be5eb1aad9ba3f36df`|interfața `c1e6666`; gh-pages `7c763658700c0f4cb535ccce696f17b7644e9c5e`; celule `2c39d0aac9712f8e8384e0498256ed187e31b924`|
|52109050821|2026-12-27 12:32|oprită|`fd587e81a6e14b95818efac848df5b74c868acfb`|proba27/cumule_real.py<br>proba27/cumule_real.py `5774b66009ec86c0c22edd680c90592ee71316fc`|oprită corect de cod: proba folosea un moment din viitor|
|52109184240|2026-12-27 12:33|reușită|`378dfbd79f1df552ae5c6da4311a20107b94bdb9`|proba27/cumule_real.py<br>proba27/cumule_real.py `1c2dc308af8f984fdbf4529a0cd01ae33e840118`|copia stării, 27 de ore, SHA-256 `02efb59a212b6239e0a7493bcfa26df530df08c2544c5b76132d2f2743574b10`; main `178aeff`, cod `caf68f6`|
|52109639302|2026-12-27 12:43|reușită|`38b430a51b60cbcf8a3959e5f90b08f1e624cd7f`|testele PR #43 și `exemple/h40b_test.cjs`|cod `e224f870e852af73bafa5c0984c8d1530c27427d`; față de `caf68f6` se adaugă numai geometria grilei în cumul și manifest|

**52095314708 nu este integral reușită:** jobul `coloane` a eșuat, iar rezultatul radar vine din 52096422573. Celelalte joburi ale ei au reușit.

## Amprente SHA-256 întregi

Jurnalele inițiale le aveau prescurtate. La 27.12, 12:25 UTC, fișierele au fost recitite de la sursă; toate încep cu amprenta din jurnal, deci sunt aceleași.

|Fișier|Octeți|SHA-256|
|---|---|---|
|[Popis_obsahu.xlsx](https://opendata.chmi.cz/meteorology/weather/nwp_aladin/Popis_obsahu.xlsx)|25471|`60b48f6f4715099617d308689b3211909357f93ac396f2fdb7d4093dd91bda62`|
|[gribtab](https://opendata.chmi.cz/meteorology/weather/nwp_aladin/gribtab)|1914|`5f07a04fdd4390db197495789f1efeeb51d86194380df4e08283675fe1760eba`|
|[grib2table](https://opendata.chmi.cz/meteorology/weather/nwp_aladin/grib2table)|2660|`d720f793b4af1099ad776d77fd7230f00f281b3a8799aed85c0cc41d8e1b3a51`|
|[ALADIN 27.12 00 UTC SURFPREC_TOTAL](https://opendata.chmi.cz/meteorology/weather/nwp_aladin/Lambert_2.3km/00/ALADLAMB4opendata_2026122700_SURFPREC_TOTAL.grb.bz2)|132355330|`90f58e3776d1be0bf2c0223191ad8d5b1d83a03db961307dc0e494dd1fb07fb0`|
|[ALADIN 27.12 00 UTC SURFRAINFALL](https://opendata.chmi.cz/meteorology/weather/nwp_aladin/Lambert_2.3km/00/ALADLAMB4opendata_2026122700_SURFRAINFALL.grb.bz2)|122311364|`1a7af424a2715871b29d70bf0377cc51c6b0a3cedf74649cba8553a71a0dbde4`|
|[ALADIN 27.12 00 UTC SURFSNOWFALL](https://opendata.chmi.cz/meteorology/weather/nwp_aladin/Lambert_2.3km/00/ALADLAMB4opendata_2026122700_SURFSNOWFALL.grb.bz2)|51823426|`6915f3773d2f7a042c2eb4f7b3fed3a611c71a2b89f85414a5aec1719d1d5baa`|
|[ALADIN 27.12 00 UTC CLSU_RAF_MOD_XFU](https://opendata.chmi.cz/meteorology/weather/nwp_aladin/Lambert_2.3km/00/ALADLAMB4opendata_2026122700_CLSU_RAF_MOD_XFU.grb.bz2)|67663237|`695ecd7142e525d9bb773f27620bf17e2557e9ecd62dacd4215eaaee60caaa40`|
|[ALADIN 27.12 00 UTC SURFCAPE_POS_F00](https://opendata.chmi.cz/meteorology/weather/nwp_aladin/Lambert_2.3km/00/ALADLAMB4opendata_2026122700_SURFCAPE_POS_F00.grb.bz2)|42142340|`d2fac8e7a49c111aab0bdb7f273929ec7814d6cf3f05dd5ac7aece258f145f8d`|
|[radar MED 2026122700350200](https://opendata.meteoromania.ro/radar/MED/MED_2026122700350200dBZ.hdf)|828993|`ba6b3c9b56feb4ad84b6130f643c0d1cc169960a464976d1123e027d27368422`|
|[radar BAR 2026122508000200](https://opendata.meteoromania.ro/radar/BAR/BAR_2026122508000200dBZ.hdf)|987148|`5a9dea5fe66eeaad436f2bafad3441d1ebb1410afda5edb9e81a695f8e639331`|
|[radar BUC 2026122508050200](https://opendata.meteoromania.ro/radar/BUC/BUC_2026122508050200dBZ.hdf)|1065606|`2d2119a5e374dbb66632bc283af76c494f7e3dce9c8cd91a5a110e9b3593a36c`|
|[radar BOB 2026122508050200](https://opendata.meteoromania.ro/radar/BOB/BOB_2026122508050200dBZ.hdf)|636371|`46377452e197853beb976161319e58d36a559226184dc85754844a17c394d9da`|
|[radar CRA 2026122614250200](https://opendata.meteoromania.ro/radar/CRA/CRA_2026122614250200dBZ.hdf)|574831|`41f16b5b2e31b6a3b7c1094f034c4b8d9b58ae317dcb13aeaa11ba262ef7289e`|
|[radar TIM 2026122710150200](https://opendata.meteoromania.ro/radar/TIM/TIM_2026122710150200dBZ.hdf)|554341|`4f5c22287d631a544da8d3fa36f7985019a09c404eafd6cec2e02fd08b27012b`|
|[ICON database_main.pdf](https://www.dwd.de/DWD/forschung/nwv/fepub/icon_database_main.pdf)|7796153|`b153233608bdd9454fdf44f59da7f09db141ede169dc09b14370fb4d861417b4`|
|[LI Validation Report](https://user.eumetsat.int/s3/eup-strapi-media/LI_Level_2_Data_Operational_Dissemination_Validation_Report_pub2_bd35cd8ccf.pdf)|8360351|`ede42ee137ef78e2c15d159f0f2203bd86b3c0795368fcb4fcd15ec567589bb1`|
|[LI Format Specification](https://user.eumetsat.int/s3/eup-strapi-media/MTG_LI_Level_2_Format_Specification_12c067c926.pdf)|883545|`55ca05c79ef17c6d5f430368471972b519660385d2ec2b6736576e41980252dd`|
|[pagina harti-aladin](https://ionutbordeianu.github.io/harti-aladin/)|163961|`fd3d0caa558f5dd33559cd337164f838f1ea1e2dc1e84985c4a869cc92281197`|
|[pagina harti-icon](https://ionutbordeianu.github.io/harti-icon/)|164724|`0bf86d838c9dd6ab71723554eef6aa2e5ebc34d8809cb80bd7320f537ce2ecf9`|
|[pagina harti-ecmwf](https://ionutbordeianu.github.io/harti-ecmwf/)|163669|`4c684ec8af751e5cdc4d54e261fdc3bd24058dbba546f3d25e40bf71999ef645`|
|[pagina harti-meteo](https://ionutbordeianu.github.io/harti-meteo/)|169442|`f6a562f05cc2b416edade82dbeaf72cddd02199eb50ff7737330dad75a18f15b`|

## Dovezi arhivate

Dosarul `dovezi/` păstrează rândurile de rezultat scrise de probele proprii, pentru că jurnalele GitHub expiră. Extrasele din documentele DWD și EUMETSAT nu sunt copiate; sunt date adresa și amprenta. Fișierele meteo brute nu sunt arhivate, din cauza mărimii (ALADIN: 132 MB pe câmp).

|Rulare|Octeți|SHA-256 al arhivei|
|---|---|---|
|52088156277|11781|`e0b01898362364b20583fabc028747fdc87115e13df5d6753cbf774df2ddf1ea`|
|52088786104|11627|`223c2bc37fe21d9c4ede2f33840b2cd20b21a958cb5586b30026086056b42dc7`|
|52095314708|64125|`a693fe499b2a7a1aeac56a517b7e34eab53a1804809006f045035fca3c4f9a63`|
|52096422573|8767|`8370586dd69fe320daa75f1fa9d69545da57eb64a39970c4bc18b94b5041e9fa`|
|52099004156|4640|`37df06036dc942fae54f735d52ad2788e2830804076aa8d908d79ef74658a323`|
|52100782850|2973|`320b80ef6e88c9131a93c292b48b3b24bd0ee769f2203769b18bc4be135c5a37`|
|52108144848|33563|`b93f30b913a20a85dc34022b5ab29110f87088a0e45ce92e606136cbb703d802`|
|52109184240|3885|`7cc06a3e8266432adf36fe60a47ccc72e7c8e78e6688269b041c4225da5b52e4`|

Regulă pentru rulările viitoare: commitul, blobul scriptului și SHA-256 al datelor se scriu în prima linie a jurnalului; manifestul propus cere SHA-ul complet al codului și refuză publicarea fără el.
