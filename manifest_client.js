// Cititorul manifestului, pentru interfață (EXPERIMENTAL, nefolosit de nicio pagină). Verifică SHA-256 al fiecărui octet folosit.
// Ordinea: index.json → manifestul lui; la orice abatere index.anterior.json; apoi ultima versiune bună ținută în memorie.
// Nu afișează niciodată date neverificate și nu ascunde vechimea: `rezerva` și `valabil` ajung la interfață.
(function (g) {
  const SCHEMA = 2, HEX = /^[0-9a-f]{64}$/;
  const hex = async b => [...new Uint8Array(await crypto.subtle.digest('SHA-256', b))].map(x => x.toString(16).padStart(2, '0')).join('');
  class Client {
    constructor(baza, { cere = (u, o) => fetch(u, o), termen = 20000 } = {}) { this.baza = baza.replace(/\/?$/, '/'); this.cere = cere; this.termen = termen; this.curent = null; this.bune = new Map(); this.rand = Promise.resolve(); }
    async octeti(f, { mutabil = false, ocoleste = false } = {}) {
      const r = await this.cere(this.baza + f, { cache: mutabil ? 'no-cache' : ocoleste ? 'reload' : 'default', signal: AbortSignal.timeout(this.termen) });
      if (!r.ok) throw Error(f + ': HTTP ' + r.status); return r.arrayBuffer();
    }
    // fișier imuabil; dacă nu corespunde, încă o cerere peste memoria browserului, apoi eroare
    async verificat(f, n, h) {
      if (!Number.isSafeInteger(n) || n <= 0 || !HEX.test(h) || !f.includes(h) || /\.\.|^\/|:/.test(f)) throw Error('referință greșită');
      let e; for (const ocoleste of [false, true]) { try { const b = await this.octeti(f, { ocoleste }); if (b.byteLength === n && await hex(b) === h) return b; e = Error(f + ': conținut diferit'); } catch (x) { e = x; } } throw e;
    }
    async indicator(nume, direct = false) {
      const p = JSON.parse(new TextDecoder().decode(await this.octeti(nume, { mutabil: true }))), q = p.manifest;
      if (p.schema !== SCHEMA || !Number.isSafeInteger(p.versiune) || q.fisier !== `versiuni/${p.versiune}-${q.sha256}.json`) throw Error('indicator neconform');
      if (!direct && this.curent && p.versiune === this.curent.versiune) return this.curent;
      const m = JSON.parse(new TextDecoder().decode(await this.verificat(q.fisier, q.octeti, q.sha256)));
      if (m.schema !== SCHEMA || m.versiune !== p.versiune || !Array.isArray(m.produse) || new Set(m.produse.map(x => x.id)).size !== m.produse.length) throw Error('manifest neconform');
      return m;
    }
    // {manifest, rezerva, erori}; un indicator mai vechi decât cel deja văzut (CDN întârziat) nu dă pagina înapoi. Cererile se fac pe rând.
    manifest() { return this.rand = this.rand.catch(() => 0).then(() => this._manifest()); }
    async _manifest() {
      const erori = [];
      for (const [nume, rezerva] of [['index.json', false], ['index.anterior.json', true]]) {
        try { const m = await this.indicator(nume); if (this.curent && m.versiune < this.curent.versiune) return { manifest: this.curent, rezerva: rezerva, erori: [...erori, nume + ': versiune mai veche'] }; this.curent = m; return { manifest: m, rezerva, erori }; } catch (e) { erori.push(String(e.message || e)); }
      }
      if (this.curent) return { manifest: this.curent, rezerva: true, erori }; throw Error('niciun manifest valid: ' + erori.join('; '));
    }
    // datele unui produs: din manifestul curent; dacă fișierul lipsește ori e stricat, din rezervă; apoi ultimele bune din memorie. Mereu cu metadatele LOR.
    async produs(id) {
      const { manifest, rezerva, erori } = await this.manifest(), er = [...erori], p = manifest.produse.find(x => x.id === id);
      if (!p) throw Error('produs necunoscut: ' + id); if (!p.activ) return { produs: p, octeti: null, rezerva, erori: er };
      const tinut = this.bune.get(id); if (tinut && tinut.produs.sha256 === p.sha256) return { produs: p, octeti: tinut.octeti, rezerva, erori: er };
      const ia = async (x, rz) => { const b = await this.verificat(x.fisier, x.octeti, x.sha256); this.bune.set(id, { produs: x, octeti: b }); return { produs: x, octeti: b, rezerva: rz, erori: er }; };
      try { return await ia(p, rezerva); } catch (e) { er.push(String(e.message || e)); }
      try { const m = await this.indicator('index.anterior.json', true), x = m.produse.find(y => y.id === id && y.activ); if (x && x.sha256 !== p.sha256) return await ia(x, true); } catch (e) { er.push(String(e.message || e)); }
      if (tinut) return { ...tinut, rezerva: true, erori: er }; throw Error(id + ': indisponibil; ' + er.join('; '));
    }
  }
  g.ManifestClient = Client; if (typeof module !== 'undefined') module.exports = Client;
})(typeof globalThis !== 'undefined' ? globalThis : this);
