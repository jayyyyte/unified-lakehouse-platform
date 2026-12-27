'use strict';
/* adapter.js: the live system, through services/demo/server.py. adapter.sample.js has the same functions. */
async function call(path, body) {
  let answer, data;
  try {
    answer = await fetch(path, body && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    data = await answer.json();
  } catch (e) { throw new Error('offline'); }
  if (!answer.ok) throw new Error(data.error || 'The request failed.');
  return data;
}
class LiveAdapter {
  getFreshness() { return call('/demo/state'); }
  search(domain, text) { return call('/demo/search', { domain, text }); }
  changeEntity(domain, id, action) { return call('/demo/change', { domain, id, action }); }
  runUpdate(domain, stage) { return call('/demo/update', { domain, stage }); }
  reset() { return call('/demo/reset', {}); }
}
