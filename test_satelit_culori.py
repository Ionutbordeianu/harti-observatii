"""Scara de temperatură și prelucrarea „sandwich" din satelit_culori.js (rulează cu node)."""
import json, os, subprocess
H = os.path.dirname(os.path.abspath(__file__))
js = """require(process.argv[1]+'/satelit_culori.js');const S=SatCulori,u=(...a)=>new Uint8ClampedArray(a);
console.log(JSON.stringify({t:[45,111,196].map(S.temp),cald:S.cul(-29),rece:S.cul(-60),
 gri:[...S.infrarosu(u(100,100,100,255))],col:[...S.infrarosu(u(209,209,209,255))],gol:[...S.infrarosu(u(0,0,0,0))],
 noapte:[...S.sandwich(u(5,5,5,255),u(209,209,209,255),1,1,[-.2,-.2,-.2,-.2])],zi:[...S.sandwich(u(120,120,120,255),u(209,209,209,255),1,1,[.5,.5,.5,.5])],
 lipsa:[...S.sandwich(u(120,120,120,255),u(0,0,0,0),1,1,[.5,.5,.5,.5])],soare:[S.cosSoare(45.9,25,Date.UTC(2026,11,21,10,20)),S.cosSoare(45.9,25,Date.UTC(2026,5,21,10,20)),S.cosSoare(45.9,25,Date.UTC(2026,11,24,22))]}))"""
r = json.loads(subprocess.check_output(["node", "-e", js, H]))
for t, m in zip(r["t"], (10.9, -17.6, -54.3)): assert abs(t - m) < .5, r["t"]      # măsurat pe datele brute
assert r["cald"] is None and r["rece"] == [255, 125, 0]
assert r["gri"] == [100, 100, 100, 255] and r["gol"][3] == 0 and r["lipsa"][3] == 0
assert r["noapte"] == r["col"] and r["zi"] != r["col"]
assert abs(r["soare"][0] - .353) < .004 and abs(r["soare"][1] - .924) < .004 and r["soare"][2] < 0
print("test_satelit_culori: în regulă")
