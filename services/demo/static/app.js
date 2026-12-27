'use strict';
/* app.js: screen state and wording. Reads data only through an adapter: adapter.js (live) or adapter.sample.js.
   Every word that belongs to one domain comes from domains/<domain>/demo.json through /demo/config. */

const I = {
  check: 'M5 12.5l4.5 4.5L19 7.5', x: 'M6 6l12 12M18 6L6 18', swap: 'M4 9h14l-4-4M20 15H6l4 4', q: 'M9 9a3 3 0 1 1 4.4 2.7c-.9.5-1.4 1.1-1.4 2.1M12 18v.01',
  clock: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2', spin: 'M12 3a9 9 0 1 0 9 9', dot: 'M12 11v2', pause: 'M5 12h14', warn: 'M12 4L2.5 20h19zM12 10v4M12 17v.01',
  item: 'M3 8h18v12H3zM9 8V4h6v4M3 13h18'
};
const EV = { confirmed: ['Confirmed', I.check], changed: ['Content changed', I.swap], refuted: ['Refuted', I.x], unchecked: ['Not verified', I.q] };
const EV_LONG = { confirmed: 'Confirmed. Still available, and the text is the same as in the index. Full weight.', changed: 'Content changed. The text differs from what was indexed. Lower weight, but not removed.', refuted: 'Refuted. No longer available. The index vote is not counted.', unchecked: 'Not verified. There is not enough evidence to confirm it. Lower weight.' };
const COLS = [
  ['semantic', 'Semantic search only', 'Finds similar text. Trusts the index completely.', 'Semantic search finds text with a similar meaning. It reads a vector index: a saved copy of the text, stored as numbers. It always returns the nearest texts, even when nothing fits well.'],
  ['rrf', 'Standard fusion (RRF)', 'Mixes the index with a RANK from Gold. Trusts both equally.', 'RRF, or Reciprocal Rank Fusion, joins two ranked lists. It looks only at positions, never at the age of the data.'],
  ['mosaic', 'MOSAIC', 'Mixes the same two lists, but checks each index result against Gold first.', 'MOSAIC uses the fresher data to confirm, demote or remove each result from the older index.']
];
const STAGE = { source: ['Source', 'The live databases, MySQL and PostgreSQL. This is the truth.'], kafka: ['Kafka', 'A stream that carries every change, in order.'], bronze: ['Bronze', 'Raw change events, stored exactly as they arrived.'], silver: ['Silver', 'Cleaned tables that hold the current state.'], gold: ['Gold', 'Business tables, ready for search and reports.'], index: ['Semantic index', 'Text stored as vectors for similarity search. Slow to rebuild.'] };
const NODES = [['MySQL', 'nd h a', 'MySQL holds the live orders and payments.'], ['PostgreSQL', 'nd h b', 'PostgreSQL holds the live products, stock, users and job postings.'], ['Debezium', 'nd', 'Debezium reads each database log and turns every change into an event. It hides private data first.'], ['Kafka', 'nd', 'Kafka carries the change events in order, with one topic for each table.'], ['Bronze', 'nd', 'Bronze keeps every raw change event, so the history can be checked or replayed.'], ['Silver', 'nd', 'Silver turns the events into clean tables that show the current state.'], ['Gold', 'nd g', 'Gold joins and summarises Silver into business tables. MOSAIC uses it to check the index.'], ['Trino', 'nd h y z', 'Trino runs SQL on Gold. It supplies the exact ranking and the evidence for each result.'], ['pgvector index', 'nd h x z', 'The pgvector index stores Gold text as vectors for semantic search. It is rebuilt less often than Gold.']];
const STATES = { fresh: ['Fresh', 'chip confirmed', I.check], idle: ['No recent changes', 'chip', I.pause], stalled: ['Falling behind', 'chip changed', I.warn], unproven: ['Not enough evidence', 'chip unchecked', I.q] };
const span = (s) => { if (s == null) return 'Not known'; s = Math.max(0, Math.floor(s)); return s < 60 ? s + ' s' : s < 3600 ? Math.floor(s / 60) + ' min' : s < 86400 ? Math.floor(s / 3600) + ' h ' + Math.floor((s % 3600) / 60) + ' min' : Math.floor(s / 86400) + (s < 172800 ? ' day' : ' days'); };
const old = (s) => (s == null ? 'Age not known' : span(Math.max(1, s)) + ' old');
const ticks = (s) => s == null ? '0px' : Math.max(1, Math.min(12, Math.round(Math.log2(s + 1) * 0.85))) * 5 - 3 + 'px';
const calm = () => typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;

class Component extends DCLogic {
  constructor(p) {
    super(p);
    this.rootRef = (n) => { this.root = n; };
    this.seq = 0; this.pos = {};
    const config = p.config, first = config.domains[0];
    this.config = config; this.words = Object.fromEntries(config.domains.map((d) => [d.id, d]));
    this.api = config.mode === 'live' ? new LiveAdapter() : new SampleAdapter();
    this.state = { domain: first.id, screen: 'try', draft: first.examples[0], query: first.examples[0], view: 'all', status: 'loading', data: null, fresh: null, sel: null, why: null, tour: -1, node: 'Gold', searched: 0 };
  }
  /* The wording of one domain, by default the one on screen. */
  w(domain) { return this.words[domain || this.state.domain]; }
  /* The live record of a result on screen, or of the last change. */
  record(id) {
    const { data } = this.state, d = this.dom(), rows = data ? Object.values(data).flatMap((c) => [...c.results, ...c.demoted]) : [];
    const hit = rows.find((r) => r.id === id);
    return hit ? hit.live : d && d.change && d.change.id === id ? d.change.live : null;
  }
  async componentDidMount() { await this.poll(); this.find(true); }
  componentWillUnmount() { clearTimeout(this.timer); this.dead = true; }
  put(s) { return new Promise((r) => this.setState(s, r)); }
  async poll() {
    clearTimeout(this.timer);
    if (this.dead) return;
    let next = 5000;
    try {
      const fresh = await this.api.getFreshness();
      const moving = fresh.job || Object.values(fresh.domains).some((d) => d.travelling);
      const was = this.state.fresh;
      if (was && was.job && !fresh.job) await this.find();      // new results first, then the sentence about them
      const back = this.state.offline;
      this.setState({ fresh, offline: false }); if (back) this.find(true);      // reconnected, by itself or by the button if (moving) next = this.config.mode === 'live' ? 1000 : 400;
    } catch (e) { this.setState({ offline: true }); }
    clearTimeout(this.timer); this.timer = setTimeout(() => this.poll(), next);
  }
  async find(show) {
    const n = ++this.seq, { domain, query } = this.state;
    if (show) this.setState({ status: 'loading' });
    try {
      const data = await this.api.search(domain, query);
      if (n === this.seq) this.setState({ data, offline: false, status: data.semantic.results.length ? 'ok' : 'empty' });
    } catch (e) { if (n === this.seq) this.setState({ status: e.message === 'offline' ? 'offline' : 'failed', offline: e.message === 'offline' }); }
  }
  async go(text) { this.seq++; await this.put({ draft: text, query: text.trim(), why: null, searched: this.state.searched + 1 }); if (text.trim()) this.find(true); else this.setState({ status: 'empty', data: null }); }
  /* Run one action. A refusal is shown beside the buttons; the state is read again either way. */
  async act(call) {
    this.setState({ refused: '', sending: true });
    try { await call(); } catch (e) { this.setState(e.message === 'offline' ? { offline: true } : { refused: e.message }); }
    await this.put({ sending: false }); await this.poll(); await this.find();
  }
  change(action) { const { sel, domain } = this.state; return sel == null ? null : this.act(() => this.api.changeEntity(domain, sel, action)); }
  update(stage) { return this.act(() => this.api.runUpdate(this.state.domain, stage)); }
  async doReset() { await this.put({ why: null, sel: null }); return this.act(() => this.api.reset()); }
  async setDomain(domain) { if (domain === this.state.domain) return; const text = this.w(domain).examples[0]; await this.put({ domain, sel: null, why: null, data: null, refused: '', draft: text, query: text }); this.find(true); }
  openWhy(id) { this.back = document.activeElement; this.setState({ why: id }); }
  closeWhy() { this.setState({ why: null }, () => { if (this.back && this.back.focus) this.back.focus(); }); }
  whyKeys(e) {
    if (e.key === 'Escape') { e.preventDefault(); this.closeWhy(); return; }
    if (e.key !== 'Tab') return;
    const f = [...this.root.querySelectorAll('.drawer button, .drawer summary')], a = document.activeElement;
    if (e.shiftKey && a === f[0]) { e.preventDefault(); f[f.length - 1].focus(); } else if (!e.shiftKey && a === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
  }
  /* Tour: each step points at a real control and moves on when that action is done. */
  tourSteps() {
    const s = this.state, d = this.dom(), act = d && d.change && d.change.action, ph = d && d.phase;
    const [one, two] = this.config.domains, w = one, first = () => s.data && s.data.mosaic.results[0] && s.data.mosaic.results[0].id;
    return [
      { on: 'search', now: 'Step 1 of 4. Search for a ' + w.thing + '. Try the first example.', done: s.searched > 0 && s.status === 'ok', run: () => this.go(w.examples[0]) },
      { on: 'sell', now: 'Step 2 of 4. We selected the first result for you. Now choose “' + w.sellout.button + '”.', pick: first, done: act === 'sellout', run: () => this.change('sellout') },
      { on: 'gold', now: 'All three searches are wrong now, MOSAIC too: the change has not reached Gold. Choose “Update Gold”.', done: act === 'sellout' && ph === 2, run: () => this.update('gold') },
      { on: 'cols', now: 'Gold knows it is ' + w.sellout.state + '. Standard fusion and MOSAIC dropped it. Semantic search still shows it.' },
      { on: 'content', now: 'Step 3 of 4. Availability is only one kind of change. We selected another result. Choose “' + w.content_button + '”.', pick: first, done: act === 'content', run: () => this.change('content') },
      { on: 'gold', now: 'The source has new content. Choose “Update Gold” again.', done: act === 'content' && ph === 2, run: () => this.update('gold') },
      { on: 'cols', now: 'It is still available, so an availability check finds nothing wrong. Only MOSAIC compares the text and moves it down.' },
      { on: 'domain', now: 'Step 4 of 4. The same engine works in another field. Switch to “' + two.label + '”.', done: s.domain === two.id, run: () => this.setDomain(two.id) },
      { on: 'cols', now: 'Same engine, different data. Change a result here to see the same effect. Choose “Reset demo” when you are done. That is the end of the tour.', last: true }
    ];
  }
  async startTour() {
    const w = this.config.domains[0];
    await this.put({ screen: 'try', domain: w.id, view: 'all', draft: '', query: w.examples[0], sel: null, why: null, searched: 0, tour: 0, waiting: true });
    const domains = this.state.fresh ? Object.values(this.state.fresh.domains) : [];
    if (domains.some((d) => d.phase)) { await this.act(() => this.api.reset()); while (this.state.fresh && this.state.fresh.job && !this.state.offline) await new Promise((r) => setTimeout(r, 400)); }
    await this.put({ waiting: false }); await this.find(); this.point();
  }
  point() {
    const st = this.tourSteps()[this.state.tour]; if (!st) return;
    if (st.pick && st.pick()) this.setState({ sel: st.pick() });
    const el = this.root && this.root.querySelector('[data-tour=' + st.on + ']');
    if (el && el.scrollIntoView && st.on !== 'cols') el.scrollIntoView({ block: 'center', behavior: calm() ? 'auto' : 'smooth' });
  }
  dom() { return this.state.fresh && this.state.fresh.domains[this.state.domain]; }
  componentDidUpdate(prev, was) {
    const w = was || {};
    if (this.state.tour >= 0 && !this.moving && !this.state.waiting) {
      const st = this.tourSteps()[this.state.tour];
      if (st && st.done) { this.moving = true; this.setState({ tour: this.state.tour + 1 }, () => { this.moving = false; this.point(); }); }
    }
    if (this.state.why && !this.shown) { const b = this.root && this.root.querySelector('[data-close]'); if (b && this.back) b.focus({ preventScroll: true }); }
    this.shown = this.state.why; this.flip();
  }
  /* Move cards from their old place to their new place when ranks change. */
  flip() {
    if (!this.root) return;
    const next = {}, box = this.root.getBoundingClientRect(), k = this.root.offsetWidth ? box.width / this.root.offsetWidth : 1;
    this.root.querySelectorAll('[data-flip]').forEach((el) => {
      const r = el.getBoundingClientRect(), id = el.getAttribute('data-flip'), y = el.offsetTop, was = this.pos[id];
      next[id] = y; void r;
      if (calm() || !el.animate || !this.pos.ready) return;
      if (was === undefined) el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 450 });
      else if (Math.abs(was - y) > 40 / k) el.animate([{ transform: 'translateY(' + (was - y) + 'px)', zIndex: 2 }, { transform: 'none', zIndex: 2 }], { duration: 650, easing: 'cubic-bezier(.2,.7,.2,1)' });
    });
    next.ready = Object.keys(next).length > 0; this.pos = next;
  }
  chip(r, method) {
    if (r.wrong) return ['chip wrongc', I.x, r.wrong === 'soldout' ? this.w().sellout.chip : 'Wrong: now ' + r.live.category];
    if (method === 'mosaic') return ['chip ' + r.evidence, EV[r.evidence][1], EV[r.evidence][0]];
    return ['chip', I.check, 'Up to date'];
  }
  guideText(d) {
    const s = this.state, w = this.w(), c = d && d.change;
    if (s.offline) return ['The demo is not connected, so nothing here is up to date.', 'Next: try to reconnect.'];
    if (s.status === 'loading' || !d) return ['Searching with all three methods.', ''];
    if (s.status === 'failed') return ['The search did not finish, so there are no results to compare.', 'Next: try the search again.'];
    if (s.status === 'empty') return ['Nothing matches this search.', 'Next: try one of the examples above.'];
    const j = s.fresh.job;
    if (j) return [j.stage === 'gold' ? 'Gold is updating. Until it finishes, every search uses the old Gold.' : j.stage === 'index' ? 'The index is updating. Until it finishes, search uses the old index.' : 'The demo is going back to its original data.', j.steps[j.step] + '.'];
    if (d.phase === 0) return ['Everything is in sync. No result is out of date.', s.sel ? 'Next: choose “' + w.sellout.button + '” or “' + w.content_button + '”.' : 'Next: select any result, then change it.'];
    const sold = c.action === 'sellout', it = '“' + c.oldName + '”', seen = (m) => s.data && s.data[m].results.some((r) => r.id === c.id && r.wrong);
    const happened = it + ' ' + (sold ? w.sellout.happened : 'swapped its text with “' + c.swappedWith + '”') + '.';
    if (d.phase === 3) return ['The index is up to date again, so no search is wrong.', 'Next: reset the demo and try a different change.'];
    const hit = seen('semantic') || seen('rrf') || seen('mosaic');
    if (d.phase === 1) return [happened + ' MOSAIC doesn’t know yet either. The change hasn’t reached Gold.', 'Next: update Gold and watch MOSAIC.'];
    if (!hit) return [happened + ' The index doesn’t know yet, but this search is not affected.', 'Next: search “' + w.examples[0] + '”, or update the index.'];
    if (sold) return [happened + ' Gold knows, the index doesn’t. ' + (seen('rrf') ? 'Only MOSAIC dropped it.' : 'Standard fusion and MOSAIC dropped it. Semantic search still shows it.'), 'Next: ask MOSAIC “Why?”, or update the index.'];
    return [happened + (seen('mosaic') ? ' The index still has the old text. MOSAIC gave it less weight.' : ' The index still has the old text. ' + (seen('rrf') ? 'Only MOSAIC noticed and moved it down.' : 'MOSAIC noticed and moved it down.')), 'Next: ask MOSAIC “Why?”, or update the index.'];
  }
  whyView(d) {
    const s = this.state, m = s.data && s.data.mosaic; if (!s.why || !m || !d) return null;
    const r = [...m.results, ...m.demoted].find((x) => x.id === s.why); if (!r) return null;
    const w = this.w(), e = r.evidence, down = !r.rank || r.rank > 5;
    const say = e === 'refuted' ? 'The index still believes: ' + r.index.status + '. Gold shows this ' + w.thing + ' is ' + w.sellout.state + ', so MOSAIC removed this result.'
      : e === 'changed' ? 'The index still has the old text, “' + r.index.name + '”. Gold shows the content has changed, so MOSAIC trusts the index less' + (down ? ' and moved this result down.' : ' for this result.')
      : e === 'unchecked' ? 'Gold has no text record for this ' + w.thing + ' yet. MOSAIC can’t check the index here, so the index counts for less.'
      : 'Gold agrees with the index: this ' + w.thing + ' is still available and its text is the same. MOSAIC gives the index full weight.';
    const st = (id) => d.stages.find((x) => x.id === id).age, n = (v) => v.toFixed(4);
    return { name: r.gold.name, chip: EV[e][0], chipIcon: EV[e][1], chipCls: 'chip ' + e, say,
      caveat: r.wrong && e === 'confirmed' ? 'This result is wrong. The source has changed since, but the change hasn’t reached Gold, so MOSAIC can’t see it yet.' : '',
      indexAge: old(st('index')), indexTicks: ticks(st('index')), goldAge: 'Gold, ' + old(st('gold')), goldTicks: ticks(st('gold')),
      fields: [['Name', (x) => x.name], ['Category', (x) => x.category], [w.status_label, (x) => x.status], ['Description', (x) => x.description]].map(([label, f]) => ({ label, index: f(r.index), gold: f(r.gold), cls: f(r.index) === f(r.gold) ? '' : 'diff' })),
      annRank: '#' + r.annRank, annW: +r.annW.toFixed(3), rankName: w.rank_name, sampleNote: this.config.mode === 'live' ? '' : ' Sample weights and sample scores.', annAdd: n(r.annAdd), sqlRank: r.sqlRank ? '#' + r.sqlRank : 'Not listed', sqlW: r.sqlRank ? +r.sqlW.toFixed(3) : 0, sqlAdd: n(r.sqlAdd), score: n(r.score), place: r.rank ? 'rank ' + r.rank : 'removed', evidence: EV_LONG[e] };
  }
  renderVals() {
    const s = this.state, d = this.dom(), w = this.w(), first = this.config.domains[0], c = d && d.change, job = s.fresh && s.fresh.job, busy = !!job || !!s.sending || !!s.waiting, ph = d ? d.phase : 0;
    const steps = this.tourSteps(), tour = steps[s.tour], touring = !!tour, on = (k) => (tour && tour.on === k ? ' tour-on' : '');
    const [now, next] = this.guideText(d), ok = s.status === 'ok' && s.data && !s.offline;
    const columns = COLS.filter((k) => s.view === 'all' || k[0] === 'mosaic').map(([id, title, line, tip]) => {
      const res = ok ? s.data[id] : { results: [], demoted: [] }, bad = res.results.filter((r) => r.wrong).length;
      return { id, title, tip, line: line.replace('RANK', w.rank_name), loading: s.status === 'loading' && !s.offline,
        cls: 'col' + (id === 'mosaic' ? ' main' : ''), count: s.status === 'loading' ? 'Searching…' : 'Wrong results: ' + bad + ' of ' + res.results.length, countCls: 'count' + (bad ? ' bad' : ''), countIcon: s.status === 'loading' ? I.clock : bad ? I.x : I.check,
        results: res.results.map((r) => { const [chipCls, chipIcon, chip] = this.chip(r, id), factA = r.live.detail, factB = r.live.status;
          return { rank: r.rank, flip: id + '-' + r.id, name: r.live.name, was: r.live.name !== r.index.name ? r.index.name : '', category: r.live.category, factA, factB, icon: I.item, chip, chipCls, chipIcon, selected: s.sel === r.id, cls: 'card' + (r.wrong ? ' wrong' : '') + (s.sel === r.id ? ' sel' : ''), select: () => this.setState({ sel: r.id }), why: id === 'mosaic' ? () => this.openWhy(r.id) : null, whyLabel: 'Why is ' + r.live.name + ' here?' }; }),
        showDemoted: id === 'mosaic' && ok, noneDemoted: !res.demoted.length,
        demoted: res.demoted.map((r) => ({ name: r.live.name, chip: EV[r.evidence][0], chipIcon: EV[r.evidence][1], chipCls: 'chip ' + r.evidence, note: r.evidence === 'refuted' ? 'Removed. The index had it at #' + r.annRank + '.' : 'Moved down to #' + r.rank + '. The index had it at #' + r.annRank + '.', why: () => this.openWhy(r.id), whyLabel: 'Why was ' + r.live.name + ' removed or demoted?' })) };
    });
    const live = d && s.sel != null && this.record(s.sel), sold = live && !live.available, same = c && c.id === s.sel && c.action === 'content', lock = s.offline || busy;
    const nx = lock || s.status !== 'ok' ? '' : ph === 1 ? 'gold' : ph === 2 ? 'index' : ph === 3 ? 'reset' : 'change', pri = (k) => 'btn' + (nx === k ? ' pri' : '');
    const act = {
      nextChange: nx === 'change', nextGold: nx === 'gold', nextIndex: nx === 'index',
      sellLabel: w.sellout.button, contentLabel: w.content_button,
      sell: () => this.change('sellout'), content: () => this.change('content'), gold: () => this.update('gold'), index: () => this.update('index'), reset: () => this.doReset(),
      sellOff: lock || !live || sold, contentOff: lock || !live || !!same || sold, goldOff: lock || ph !== 1, indexOff: lock || ph !== 2, resetOff: lock || !s.fresh || Object.values(s.fresh.domains).every((x) => !x.phase),
      sellCls: 'btn' + (nx === 'change' && live ? ' pri' : '') + on('sell'), contentCls: 'btn' + on('content'), goldCls: pri('gold') + on('gold'), indexCls: pri('index'), resetCls: pri('reset') + on('reset'),
      changeNote: s.offline ? 'Not available while disconnected.' : busy ? 'Wait for the update to finish.' : !live ? 'Select a result first.' : sold ? w.sellout.already : same ? 'This content has already changed.' : 'This changes the live database.',
      goldNote: s.offline ? 'Not available while disconnected.' : busy ? (!job ? 'One moment.' : job.stage === 'gold' ? 'Running now.' : 'Wait for the running step.') : ph === 1 ? 'Loads the change into Silver, then Gold.' : 'Nothing to load. Gold has the latest change.',
      indexNote: s.offline ? 'Not available while disconnected.' : busy ? (!job ? 'One moment.' : job.stage === 'index' ? 'Running now.' : 'Wait for the running step.') : ph === 2 ? 'Reads the text from Gold again and rebuilds every vector.' : ph === 1 ? 'Update Gold first. The index reads from Gold.' : 'Nothing to rebuild. The index matches Gold.'
    };
    const reach = d ? d.stages.reduce((m, x, i) => (x.knows ? i : m), 0) : 0, isSold = c && c.action === 'sellout';
    const newFact = c && (isSold ? w.sellout.state : c.category), oldFact = c && (isSold ? c.oldStatus.toLowerCase() : c.oldCategory);
    const stages = d ? d.stages.map((x, i) => ({ name: STAGE[x.id][0], tip: STAGE[x.id][1], age: x.id === 'source' ? 'Live now' : old(x.age), ticks: ticks(x.age), termCls: 'term' + (i > 3 ? ' r' : ''), cls: 'st' + (!c ? '' : x.knows ? ' has' : ' old'), icon: !c ? I.check : x.knows ? I.check : I.clock, know: !c ? 'Up to date' : x.knows ? 'Knows: ' + newFact : 'Still believes: ' + oldFact })) : [];
    const msg = s.offline ? { title: 'Not connected', body: 'Results are hidden because we can’t check how old they are.', label: 'Try to reconnect', act: () => this.retry() }
      : s.status === 'failed' ? { title: 'The search failed', body: 'One of the search methods did not answer. Your data has not changed.', label: 'Try again', act: () => this.retry() }
      : s.status === 'empty' ? { title: s.query ? 'No results for “' + s.query + '”' : 'Type something to search', body: this.config.mode === 'live' ? w.collection : 'The sample data is small. Try one of the examples.', label: 'Search “' + w.examples[0] + '”', act: () => this.go(w.examples[0]) } : null;
    return {
      rootRef: this.rootRef, badge: this.config.mode === 'live' ? 'Live data' : 'Sample data', domains: this.config.domains.map((x) => ({ label: x.label, on: x.id === s.domain, go: () => this.setDomain(x.id) })), isTry: s.screen === 'try', isHood: s.screen === 'hood', domainSegClass: 'seg' + on('domain'), hl: { search: on('search') },
      goTry: () => this.setState({ screen: 'try' }), goHood: () => this.setState({ screen: 'hood', why: null, tour: -1 }), startTour: () => this.startTour(), endTour: () => this.setState({ tour: -1 }),
      offline: !!s.offline, retry: () => this.retry(), draft: s.draft, typing: (e) => this.setState({ draft: e.target.value }), submit: (e) => { e.preventDefault(); this.go(this.state.draft); }, placeholder: w.placeholder,
      examples: w.examples.map((text) => ({ text, on: text === s.query && s.draft === s.query, go: () => this.go(text) })),
      guideNow: touring && !job ? tour.now : now, guideNext: touring && !job ? '' : next, touring, busy, tourLabel: tour ? (tour.last ? 'Finish' : tour.run ? 'Do it for me' : 'Next') : '',
      tourDo: () => { const t = this.tourSteps()[this.state.tour]; if (!t) return; if (t.last) this.setState({ tour: -1 }); else if (t.run) t.run(); else this.setState({ tour: this.state.tour + 1 }, () => this.point()); },
      resultsTitle: s.query ? 'Top 5 for “' + s.query + '”' : 'Results', compare: s.view === 'all', single: s.view === 'one', showAll: () => this.setState({ view: 'all' }), showOne: () => this.setState({ view: 'one' }),
      message: msg, columns: msg ? [] : columns, colsClass: 'cols' + (s.view === 'one' ? ' one' : '') + on('cols'), skeleton: ['80%', '66%', '74%', '58%', '70%'].map((w) => ({ w })),
      selectedLine: live ? 'Selected: ' + live.name : 'Select any result to change it.', act,
      jobError: s.refused || (s.fresh && s.fresh.error ? 'The last step failed: ' + s.fresh.error.message : ''),
      job: job ? { title: job.stage === 'gold' ? 'Updating Gold' : job.stage === 'index' ? 'Updating the index' : 'Resetting the demo', elapsed: 'Running for ' + span(job.elapsed), steps: job.steps.map((text, i) => ({ text, cls: i === job.step ? 'on' : '', icls: i === job.step ? 'spin' : '', icon: i < job.step ? I.check : i === job.step ? I.spin : I.dot })) } : null,
      showJourney: !!d && !s.offline, stages, token: c ? (isSold ? w.sellout.token : 'Content changed') : '', tokenLeft: (reach + 0.5) * 16.6667 + '%', reachPct: (c ? reach * 20 : 100) + '%',
      journeyLine: !c ? 'No change is waiting. More ticks mean older data.' : ph === 3 ? 'The change has reached every stage. More ticks mean older data.' : 'The change has reached ' + STAGE[d.stages[reach].id][0] + '. Dashed stages still believe the old fact. More ticks mean older data.',
      datasets: d ? d.datasets.map((x) => ({ name: x.name, layer: x.layer, state: STATES[x.state][0], cls: STATES[x.state][1], icon: STATES[x.state][2], last: x.last === null ? 'Not known' : span(x.last) + ' ago', through: x.through === null ? 'Not known' : span(x.through) + ' ago', ticks: x.through === null ? '0px' : ticks(x.through), sla: x.sla === null ? 'None' : span(x.sla) })) : [],
      nodes: NODES.map(([name, cls]) => ({ name, cls, on: s.node === name, pick: () => this.setState({ node: name }) })), nodeRole: NODES.find((x) => x[0] === s.node)[2],
      evidence: this.config.domains.flatMap((x) => [['RRF', x.evidence.rrf, '#a9200f'], ['MOSAIC', x.evidence.mosaic, '#0a6150']].map(([name, v, color]) => ({ name: x.label + ', ' + name, value: v.toFixed(1) + '%', bar: 'width: ' + v * 5 + '%; background: ' + color }))),
      why: this.whyView(d), closeWhy: () => this.closeWhy(), whyKeys: (e) => this.whyKeys(e)
    };
  }
  async retry() { await this.poll(); if (!this.state.offline && this.state.status !== 'loading') this.find(true); }
}

(async () => {
  const config = await (await fetch('/demo/config')).json();
  mount(Component, document.getElementById('view'), document.getElementById('app'), { config });
})();
