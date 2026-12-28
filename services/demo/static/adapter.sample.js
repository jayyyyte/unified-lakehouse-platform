'use strict';
/* Sample data for `mosaic.py demo --sample`: the prototype's own small store, no stack behind it. */
const PACK = 'Backpack', CHAIR = 'Office chair', STROLL = 'Stroller', GEAR = 'Outdoor gear';
const STORE_ROWS = [
['p1','Kestrel Heavy-duty Backpack',PACK,2370684,160,940,'Waterproof and packable. Made from ripstop nylon, this backpack is designed for wet-weather hiking.'],
['p2','Ironwood Compact Backpack',PACK,4976362,48,390,'Compact and padded. Made from waxed canvas, this backpack is designed for multi-day treks.'],
['p3','Vantage Minimalist Backpack',PACK,1381288,212,720,'Simple and roomy. Made from recycled polyester, this backpack is designed for backcountry camping.'],
['p4','Meridian Durable Backpack',PACK,7275705,35,480,'Lightweight and close-fitting. Made from woven nylon, this backpack is designed for trail running.'],
['p5','Alder Lightweight Backpack',PACK,1894500,87,560,'Lightweight and breathable. Made from thin ripstop, this backpack is designed for day hiking.'],
['p6','Summit Weatherproof Backpack',PACK,3249000,64,455,'Weatherproof and stable. Made from coated nylon, this backpack is designed for alpine hiking.'],
['p7','Harbour Packable Backpack',PACK,990000,130,510,'Packable and light. Made from soft nylon, this backpack is designed for travel and short walks.'],
['c1','Harbour Versatile Ergonomic Chair',CHAIR,7658979,22,530,'Ergonomic and adjustable. Made with a mesh back, this chair is designed for dual-monitor setups.'],
['c2','Alder Adjustable Office Chair',CHAIR,4290000,57,690,'Adjustable and supportive. Made with a padded seat, this chair is designed for long work days.'],
['c3','Meridian Mesh Ergonomic Chair',CHAIR,5840000,31,610,'Ergonomic and cool. Made with a woven mesh, this chair is designed for full days at a desk.'],
['c4','Vantage Compact Desk Chair',CHAIR,1975000,94,410,'Compact and simple. Made with a steel base, this chair is designed for small home offices.'],
['c5','Ironwood High-back Office Chair',CHAIR,6120000,18,440,'High-backed and firm. Made with a wooden frame, this chair is designed for long meetings.'],
['c6','Kestrel Kneeling Ergonomic Chair',CHAIR,3380000,26,400,'Ergonomic and open. Made with thick foam, this chair is designed for better posture at work.'],
['s1','Rookline Minimalist Stroller',STROLL,3965353,41,630,'Compact-folding and light. Made with an aluminium frame, this stroller is designed for city trips.'],
['s2','Alder Compact Stroller',STROLL,2890000,73,710,'Compact and easy to lift. Made with a one-hand fold, this stroller is designed for small flats.'],
['s3','Harbour Lightweight Stroller',STROLL,3150000,38,540,'Lightweight and smooth. Made with soft wheels, this stroller is designed for daily walks.'],
['s4','Meridian All-terrain Stroller',STROLL,8450000,14,420,'Strong and stable. Made with large wheels, this stroller is designed for rough paths.'],
['s5','Vantage Folding Travel Stroller',STROLL,2475000,66,580,'Folding and slim. Made with a carry strap, this stroller is designed for flights and trains.'],
['s6','Kestrel Twin Stroller',STROLL,6990000,19,430,'Wide and comfortable. Made with two seats, this stroller is designed for twins.'],
['g1','Summit Packable Dry Bag',GEAR,620000,145,140,'Waterproof and packable. Made from sealed fabric, this bag is designed for wet-weather hiking.'],
['g2','Meridian Folding Trekking Poles',GEAR,1150000,82,120,'Folding and strong. Made from carbon, these poles are designed for steep trails.'],
['g3','Ironwood Compact Camp Stove',GEAR,890000,59,110,'Compact and quick to light. Made from steel, this stove is designed for camping.']
];
const JOB_ROWS = [
['j1','Data engineer','Engineering','Northlake Logistics',1,210,'Build streaming data pipelines with Kafka and Spark. Keep data tables correct and on time.'],
['j2','Analytics engineer','Analytics','Sao Bien Retail',1,180,'Build data models with dbt and SQL. Give teams metrics and dashboards they can trust.'],
['j3','Platform engineer','Engineering','Delta Orchard Health',1,150,'Run the cloud platform with Kubernetes. Help engineers ship data services safely.'],
['j4','Researcher','Research','Lantern Bay Lab',1,95,'Study machine learning and search ranking. Run experiments and publish research.'],
['j5','Machine learning engineer','Engineering','Tamarind Pay',1,190,'Train and serve machine learning models. Build data features and monitor quality.'],
['j6','Business intelligence analyst','Analytics','Northlake Logistics',1,140,'Make dashboards and reports. Explain metrics to sales and finance teams.'],
['j7','Backend developer','Engineering','Tamarind Pay',1,170,'Write services and APIs for payments. Work with PostgreSQL and streaming events.'],
['j8','Database administrator','Engineering','Delta Orchard Health',1,80,'Look after MySQL and PostgreSQL. Plan backups, upgrades and data access.'],
['j9','Data scientist','Analytics','Sao Bien Retail',1,200,'Use data and machine learning to forecast demand. Run experiments with product teams.'],
['j10','Site reliability engineer','Engineering','Lantern Bay Lab',1,110,'Keep cloud services running with Kubernetes. Improve alerts and recovery.']
];
const NEW_CONTENT = {
stroller: { kind: 'a stroller', name: 'Lightweight Stroller', category: STROLL, desc: 'Lightweight and foldable. Made with an aluminium frame, this stroller is designed for travel with a baby.' },
chair: { kind: 'an office chair', name: 'Swivel Office Chair', category: CHAIR, desc: 'Swivelling and padded. Made with a steel base, this chair is designed for home offices.' },
job: { kind: 'an office job', name: 'Office administrator', category: 'Operations', desc: 'Welcome visitors, order supplies and arrange travel for a busy office.' }
};
const CONCEPTS = ['waterproof weatherproof wet rain sealed','hiking hike treks trek trekking alpine walks walking trails trail camping backcountry outdoor','running run runner','lightweight light thin slim ultralight','compact small minimalist folding compact-folding foldable packable','backpack rucksack bag pack knapsack','chair seat office desk','stroller pram pushchair buggy baby twins','ergonomic adjustable supportive posture comfortable','long full days day work office meetings desk','streaming kafka spark pipelines pipeline events','dashboards dashboard metrics reports models dbt sql','learning ai ml machine research experiments','cloud kubernetes platform reliability','database mysql postgresql','engineer developer engineering engineers','analyst analytics scientist'].map((s) => s.split(' '));
const HEAD = { backpack: 4, rucksack: 4, knapsack: 4, chair: 4, stroller: 4, pram: 4, pushchair: 4, buggy: 4 };
const STOP = 'a an and are at for from in is it made made of on or that the this to with designed i need want'.split(' ');
const words = (t) => t.toLowerCase().replace(/[^a-z0-9\- ]/g, ' ').split(/\s+/).filter((w) => w.length > 1 && !STOP.includes(w)).map((w) => (/(packs|chairs|strollers|engineers|jobs)$/.test(w) ? w.slice(0, -1) : w));
const WEIGHT = { confirmed: 1, changed: 61 / 110, refuted: 0, unchecked: 0.5 };
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const GOLD_STEPS = ['Reading new events from Bronze', 'Building Silver', 'Checking data quality', 'Publishing Gold'];
const INDEX_STEPS = ['Reading the latest Gold', 'Checking for private data', 'Turning text into vectors', 'Switching to the new index'];

class MockAdapter {
  constructor() { this.fail = null; this.hang = false; this.job = null; this.run = 0; this.fill(); }
  fill() {
    const now = Date.now();
    const make = (rows, jobs) => {
      const live = {};
      rows.forEach((r) => { live[r[0]] = jobs
        ? { id: r[0], name: r[1], category: r[2], company: r[3], available: r[4], sales: r[5], desc: r[6], checked: r[0] !== 'j8' }
        : { id: r[0], name: r[1], category: r[2], price: r[3], available: r[4], sales: r[5], desc: r[6], checked: r[0] !== 'g1' }; });
      return { live, silver: live, gold: live, indexed: live, goldAt: now - 4 * 60000, indexAt: now - 24 * 60000, change: null };
    };
    this.db = { store: make(STORE_ROWS, false), jobs: make(JOB_ROWS, true) };
  }
  /* --- public functions: keep these five names --- */
  async getFreshness() {
    if (this.fail === 'offline') throw new Error('offline');
    const out = { job: this.job && { ...this.job }, domains: {} };
    for (const k of Object.keys(this.db)) out.domains[k] = this.view(k);
    return out;
  }
  async search(domain, text, method) {
    if (this.hang) return new Promise(() => {});
    await wait(this.quick ? 0 : 320);
    if (this.fail) throw new Error(this.fail);
    return this.rank(domain, text, method);
  }
  async changeEntity(domain, id, action) {
    if (this.fail === 'offline') throw new Error('offline');
    this.apply(domain, id, action, Date.now());
  }
  async runUpdate(stage) {
    if (this.fail === 'offline') throw new Error('offline');
    if (this.job) return;
    const steps = stage === 'gold' ? GOLD_STEPS : INDEX_STEPS, run = ++this.run;
    this.job = { stage, steps, step: 0, startedAt: Date.now() };
    for (let i = 0; i < steps.length; i++) {
      this.job = { ...this.job, step: i };
      await wait(1100);
      if (run !== this.run) return;
      if (stage === 'gold' && i === 1) for (const d of Object.values(this.db)) d.silver = d.live;
    }
    this.build(stage); this.job = null;
  }
  async reset() { this.run++; this.job = null; this.fill(); }
  /* --- internals --- */
  apply(domain, id, action, at) {
    const d = this.db[domain], old = d.live[id];
    const c = domain === 'jobs' ? NEW_CONTENT.job : old.category === STROLL ? NEW_CONTENT.chair : NEW_CONTENT.stroller;
    const rec = action === 'sellout' ? { ...old, available: 0 } : { ...old, name: domain === 'jobs' ? c.name : old.name.split(' ')[0] + ' ' + c.name, category: c.category, desc: c.desc };
    d.live = { ...d.live, [id]: rec };
    d.change = { id, action, at, kind: c.kind, oldName: old.name, name: rec.name, oldAvailable: old.available, oldCategory: old.category, category: rec.category };
  }
  build(stage) {
    for (const d of Object.values(this.db)) {
      if (stage === 'gold') { d.silver = d.live; d.gold = d.silver; d.goldAt = Date.now(); }
      else { d.indexed = d.gold; d.indexAt = Date.now(); }
    }
  }
  view(k) {
    const d = this.db[k], now = Date.now(), c = d.change, since = c ? now - c.at : 1e9;
    const diff = (a, b) => Object.keys(a).some((i) => a[i] !== b[i]);
    const phase = diff(d.live, d.gold) ? 1 : diff(d.gold, d.indexed) ? 2 : c ? 3 : 0;
    const same = (m) => !c || m[c.id] === d.live[c.id];
    const g = (now - d.goldAt) / 1000, x = (now - d.indexAt) / 1000;
    return { phase, change: c, travelling: since < 2600, live: d.live,
      stages: [['source', 0, true], ['kafka', 1, since > 900], ['bronze', 12, since > 2000], ['silver', this.job && d.silver === d.live && this.job.stage === 'gold' ? 1 : g, same(d.silver)], ['gold', g, same(d.gold)], ['index', x, same(d.indexed)]].map(([id, age, knows]) => ({ id, age, knows })),
      datasets: this.datasets(k, phase, g, x, c ? since / 1000 : null) };
  }
  datasets(k, phase, g, x, since) {
    const st = (behind, age, sla, last) => (behind && age > sla ? 'stalled' : last > sla ? 'idle' : 'fresh');
    const row = (name, layer, age, sla, behind, last) => ({ name, layer, last, through: age, sla, state: st(behind, age, sla, last) });
    const n = k === 'store', L = since === null ? 11 * 60 : since;
    const base = n ? [
      row('PostgreSQL: products, inventory', 'Source', 0, null, false, L),
      row('MySQL: orders, payments', 'Source', 0, null, false, 2),
      row('bronze.cdc_events', 'Bronze', 12, 60, false, 14),
      row('silver.products', 'Silver', g, 300, phase === 1, L),
      { name: 'silver.orders', layer: 'Silver', last: 560, through: 560, sla: 300, state: 'stalled' },
      { name: 'silver.categories', layer: 'Silver', last: 11 * 86400, through: g, sla: 300, state: 'idle' },
      row('gold.product_catalog', 'Gold', g, 300, phase === 1, L),
      { name: 'gold.user_category_affinity', layer: 'Gold', last: null, through: null, sla: 300, state: 'unproven' },
      row('product_embeddings', 'Semantic index', x, 1800, phase === 2, Math.max(L, 60))
    ] : [
      row('PostgreSQL: job postings', 'Source', 0, null, false, L),
      row('bronze.cdc_events', 'Bronze', 12, 60, false, 14),
      row('silver.job_postings', 'Silver', g, 300, phase === 1, L),
      row('gold.job_catalog', 'Gold', g, 300, phase === 1, L),
      { name: 'gold.job_applications', layer: 'Gold', last: null, through: null, sla: 300, state: 'unproven' },
      row('job_embeddings', 'Semantic index', x, 1800, phase === 2, Math.max(L, 60))
    ];
    return base.map((r) => (r.layer === 'Source' ? { ...r, state: 'fresh' } : r));
  }
  score(q, rec) {
    const name = words(rec.name + ' ' + rec.category), all = words(rec.name + ' ' + rec.category + ' ' + rec.desc);
    let s = 0;
    q.forEach((w) => {
      const base = HEAD[w] || 1.5;
      if (all.includes(w)) s += base + (name.includes(w) ? 0.3 : 0);
      else if (CONCEPTS.some((c) => c.includes(w) && (HEAD[w] ? words(rec.category).some((n) => c.includes(n)) : all.some((n) => c.includes(n))))) s += base * 0.6;
    });
    return s;
  }
  rank(domain, text, method) {
    const d = this.db[domain], q = words(text);
    const near = Object.values(d.indexed).filter((r) => r.available > 0).map((r) => ({ id: r.id, s: this.score(q, r) + r.sales / 1e5 })).sort((a, b) => b.s - a.s);
    if (!near.length || near[0].s < 1) return { results: [], demoted: [] };
    const pool = near.filter((r, i) => i < 8 || (i < 10 && r.s >= near[0].s * 0.35));
    const sql = pool.map((r) => d.gold[r.id]).filter((r) => r.available > 0).sort((a, b) => b.sales - a.sales).map((r) => r.id);
    const rows = pool.map((p, i) => {
      const live = d.live[p.id], gold = d.gold[p.id], index = d.indexed[p.id], sr = sql.indexOf(p.id) + 1;
      const evidence = gold.available <= 0 ? 'refuted' : gold.desc !== index.desc ? 'changed' : !gold.checked ? 'unchecked' : 'confirmed';
      const annW = method === 'mosaic' ? WEIGHT[evidence] : 1, sqlW = method === 'semantic' ? 0 : 1;
      const annAdd = annW / (61 + i), sqlAdd = sr ? sqlW / (60 + sr) : 0;
      const wrong = live.available <= 0 ? 'soldout' : live.desc !== index.desc && this.score(q, live) < p.s * 0.5 ? 'content' : null;
      return { id: p.id, live, gold, index, evidence, wrong, annRank: i + 1, sqlRank: sr || null, annW, sqlW, annAdd, sqlAdd, score: annAdd + sqlAdd };
    }).filter((r) => r.score > 0 || method === 'mosaic').sort((a, b) => b.score - a.score || a.annRank - b.annRank);
    rows.forEach((r, i) => { r.rank = r.score > 0 ? i + 1 : null; });
    const results = rows.filter((r) => r.rank && r.rank <= 5);
    return { results, demoted: method === 'mosaic' ? rows.filter((r) => !results.includes(r) && (r.evidence === 'refuted' || r.evidence === 'changed')) : [] };
  }
}

/* The prototype's store in the shape app.js expects from the live system. */
const SAMPLE_IDS = { ecommerce: 'store', jobmarket: 'jobs' };
class SampleAdapter {
  constructor() { this.mock = new MockAdapter(); }
  card(r) { return { ...r, description: r.desc, detail: r.company || r.price.toLocaleString('en-US') + ' VND', status: r.company ? (r.available ? 'Open' : 'Closed') : r.available + ' in stock', available: r.available > 0 }; }
  async getFreshness() {
    const { job, domains } = await this.mock.getFreshness(), out = {};
    for (const [id, old] of Object.entries(SAMPLE_IDS)) {
      const d = domains[old], c = d.change, live = c && this.card(d.live[c.id]);
      out[id] = { ...d, change: c && { ...c, live, oldStatus: old === 'jobs' ? 'Open' : c.oldAvailable + ' in stock', swappedWith: c.name } };
    }
    return { job: job && { ...job, elapsed: (Date.now() - job.startedAt) / 1000 }, error: null, domains: out };
  }
  async search(domain, text) {
    const [semantic, rrf, mosaic] = await Promise.all(['semantic', 'rrf', 'mosaic'].map((m) => this.mock.search(SAMPLE_IDS[domain], text, m)));
    const row = (r) => ({ ...r, live: this.card(r.live), gold: this.card(r.gold), index: this.card(r.index) });
    const all = (c) => ({ results: c.results.map(row), demoted: c.demoted.map(row) });
    return { semantic: all(semantic), rrf: all(rrf), mosaic: all(mosaic) };
  }
  changeEntity(domain, id, action) { return this.mock.changeEntity(SAMPLE_IDS[domain], id, action); }
  async runUpdate(domain, stage) { this.mock.runUpdate(stage); }
  reset() { return this.mock.reset(); }
}
