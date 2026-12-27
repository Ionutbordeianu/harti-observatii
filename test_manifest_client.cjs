// node test_manifest_client.cjs — publicatorul real (Python) scrie, un server HTTP cu memorie de tip CDN servește, clientul din browser citește.
const { execFileSync } = require('child_process'), fs = require('fs'), os = require('os'), path = require('path'), http = require('http'), assert = require('assert/strict'), Client = require('./manifest_client.js');
const D = fs.mkdtempSync(path.join(os.tmpdir(), 'man-')), aici = __dirname, txt = b => new TextDecoder().decode(b);
const META = { nume: 'Precipitații 3 h', categorie: 'radar', stare: 'experimental', tip: 'estimat', sursa: 'radar ANM', licenta: 'CC BY 4.0', mentiune: 'Date: ANM', unitate: 'mm', activ: true, valabil: '2026-12-27T09:00:00Z' };
let min = 0; const pub = (id, corp, flux = 'cumule') => JSON.parse(execFileSync('python3', ['-c', `
import sys,json;sys.path.insert(0,sys.argv[1]);import publicare_manifest as M;from datetime import *
d,f,i,b,meta,t=sys.argv[2:8];v=(M.ultima_valida(d)[0] or {"versiune":0})["versiune"]
print(json.dumps(M.publica(d,f,{i:(b.encode(),"bin",json.loads(meta))},datetime(2026,12,27,9,tzinfo=timezone.utc)+timedelta(minutes=int(t)),{"commit":"a"*40,"rulare":"1","sursa_date":"proba"},v)))`, aici, D, flux, id, corp, JSON.stringify(META), String(min += 5)]).toString());
(async () => {
  const cdn = new Map(); let ttl = false, strica = new Map(), cereri = []; // ttl = CDN-ul ține indicatorii; strica: cale → funcție(octeți) | cod HTTP | funcția sleep
  const server = http.createServer(async (q, r) => {
    const f = decodeURIComponent(new URL(q.url, 'http://x').pathname).slice(1); cereri.push(f); let b = ttl && cdn.has(f) ? cdn.get(f) : fs.existsSync(path.join(D, f)) ? fs.readFileSync(path.join(D, f)) : null; if (b) cdn.set(f, b);
    const s = [...strica].find(([k]) => f.startsWith(k))?.[1]; if (typeof s === 'number') { r.writeHead(s); return r.end(); } if (s && b) b = await s(b, q); if (!b) { r.writeHead(404); return r.end(); } r.writeHead(200); r.end(b);
  }); await new Promise(z => server.listen(0, '127.0.0.1', z)); const U = 'http://127.0.0.1:' + server.address().port, nou = o => new Client(U, o), rau = b => { const c = Buffer.from(b); c[0] ^= 1; return c; }; let n = 0; const ok = (m) => { n++; console.log('ok', m); };
  try {
    pub('c3', 'unu'); pub('li', 'fulger', 'fulgere'); let m2 = pub('c3', 'doi'); const f2 = m2.produse.find(x => x.id === 'c3').fisier;
    let c = nou(), r = await c.produs('c3'); assert.deepEqual([txt(r.octeti), r.rezerva, r.erori], ['doi', false, []]); assert.equal(txt((await c.produs('li')).octeti), 'fulger'); ok('citire normală, două surse');
    cereri = []; await c.produs('c3'); assert.deepEqual(cereri, ['index.json']); ok('fără schimbare: numai indicatorul se cere din nou');
    for (const [nume, s] of [['corupt, aceeași dimensiune', rau], ['trunchiat', b => b.subarray(1)], ['404', 404], ['503', 503]]) { strica = new Map([[f2, s]]); r = await nou().produs('c3'); assert.deepEqual([txt(r.octeti), r.rezerva, r.produs.publicat], ['unu', true, '2026-12-27T09:05:00Z'], nume); assert.equal(txt((await nou().produs('li')).octeti), 'fulger'); ok('fișier de date ' + nume + ': rezerva, cu metadatele ei; celelalte produse merg'); }
    { let k = 0; strica = new Map([[f2, b => k++ ? b : rau(b)]]); r = await nou().produs('c3'); assert.deepEqual([txt(r.octeti), r.rezerva], ['doi', false]); ok('copie stricată o singură dată: se recitește'); }
    for (const [nume, s] of [['absent', 404], ['gol', () => Buffer.alloc(0)], ['HTML', () => Buffer.from('<html>')], ['null', () => Buffer.from('null')], ['trunchiat', b => b.subarray(0, 30)], ['cale străină', b => Buffer.from(b.toString().replace('versiuni/', '../x/'))]]) { strica = new Map([['index.json', s]]); r = await nou().produs('c3'); assert.deepEqual([txt(r.octeti), r.rezerva], ['unu', true], nume); ok('indicator ' + nume + ': rezerva la adresă fixă'); }
    strica = new Map([['versiuni/3-', rau]]); r = await nou().produs('c3'); assert.deepEqual([txt(r.octeti), r.rezerva], ['unu', true]); ok('manifest corupt: rezerva');
    c = nou(); strica = new Map(); await c.produs('c3'); strica = new Map([['index', 503]]); r = await c.produs('c3'); assert.deepEqual([txt(r.octeti), r.rezerva], ['doi', true]); ok('server oprit: rămân datele verificate, marcate rezervă');
    await assert.rejects(nou().produs('c3')); ok('server oprit la prima deschidere: eroare, nu date'); strica = new Map([[f2, rau], ['index.anterior', 404]]); await assert.rejects(nou().produs('c3')); ok('nimic verificabil: eroare');
    // CDN: indicatorul vechi rămâne în memorie în timp ce la origine s-a publicat
    strica = new Map(); cdn.clear(); ttl = true; await nou().produs('c3'); pub('c3', 'trei'); r = await nou().produs('c3'); assert.equal(txt(r.octeti), 'doi'); ok('indicator vechi în CDN: versiunea veche, întreagă');
    cdn.clear(); c = nou(); assert.equal(txt((await c.produs('c3')).octeti), 'trei'); const i3 = cdn.get('index.json'); pub('c3', 'patru'); cdn.clear(); assert.equal(txt((await c.produs('c3')).octeti), 'patru'); cdn.set('index.json', i3); r = await c.produs('c3'); assert.equal(txt(r.octeti), 'patru'); ok('alt nod CDN, mai vechi: pagina nu se întoarce în timp');
    // indicator nou, fișier încă nevăzut de CDN (404 memorat)
    ttl = false; const m5 = pub('c3', 'cinci'), f5 = m5.produse.find(x => x.id === 'c3').fisier; strica = new Map([[f5, 404]]); r = await nou().produs('c3'); assert.deepEqual([txt(r.octeti), r.rezerva], ['patru', true]); strica.clear(); ok('indicatorul ajunge înaintea fișierului: rezerva, apoi versiunea nouă'); assert.equal(txt((await nou().produs('c3')).octeti), 'cinci');
    // cititor în curs peste publicări
    { let gata; const p = new Promise(z => gata = z); strica = new Map([[f5, async b => { await p; return b; }]]); const q = nou().produs('c3'); await new Promise(z => setTimeout(z, 100)); pub('c3', 'sase'); pub('c3', 'sapte'); pub('c3', 'opt'); assert.ok(fs.existsSync(path.join(D, f5))); gata(); assert.equal(txt((await q).octeti), 'cinci'); ok('cititor început înaintea a trei publicări: termină versiunea lui'); }
    strica.clear(); c = nou(); r = await Promise.all(Array.from({ length: 20 }, (_, i) => c.produs(i % 2 ? 'li' : 'c3'))); assert.deepEqual(new Set(r.map(x => txt(x.octeti))), new Set(['opt', 'fulger'])); ok('20 de cereri simultane');
    execFileSync('python3', ['-c', 'import sys;sys.path.insert(0,sys.argv[1]);import publicare_manifest as M;from datetime import *;M.publica(sys.argv[2],"fulgere",{},datetime(2026,12,27,12,tzinfo=timezone.utc),{"commit":"a"*40,"rulare":"1","sursa_date":"x"},M.ultima_valida(sys.argv[2])[0]["versiune"],{"li":"Sursa este oprită"})', aici, D]); r = await nou().produs('li'); assert.deepEqual([r.octeti, r.produs.activ, r.produs.motiv], [null, false, 'Sursa este oprită']); ok('produs retras: motiv, fără date vechi');
    console.log('toate trec:', n);
  } finally { server.close(); server.closeAllConnections?.(); fs.rmSync(D, { recursive: true, force: true }); }
})().catch(e => { console.error(e); process.exit(1); });
