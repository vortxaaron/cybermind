// Browser-only stand-in for the local Python API. It replays outputs recorded
// by site/record.py and never sends anything the visitor enters anywhere.
'use strict';
(() => {
  const nativeFetch = window.fetch.bind(window);
  const load = name => nativeFetch('data/' + name).then(r => {
    if (!r.ok) throw Error('Could not load the recorded demo data.');
    return r.json();
  });
  const recorded = load('recorded.json');
  const json = (body, status = 200) => new Response(JSON.stringify(body), {
    status, headers: {'Content-Type': 'application/json'}});
  const fail = (status, detail) => json({detail}, status);
  const hex = bytes => [...bytes].map(b => b.toString(16).padStart(2, '0')).join('');
  const randomHex = n => hex(crypto.getRandomValues(new Uint8Array(n)));
  const STEP_MS = 450, TTL_S = 90;
  const sessions = [];   // newest first; lives only in this tab

  // Same canonical form as cybermind_mcp/approvals.py.
  const sorted = v => v && typeof v === 'object' && !Array.isArray(v)
    ? Object.fromEntries(Object.keys(v).sort().map(k => [k, sorted(v[k])])) : v;
  async function fingerprint(action) {
    const text = JSON.stringify(sorted({mission_id: action.mission_id, tool: action.tool,
      arguments: action.arguments})) + '|' + action.id;
    return hex(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text))));
  }

  // Give a recording this session's run and action IDs.
  function rebind(recording, runId, actionId) {
    return JSON.parse(JSON.stringify(recording)
      .replaceAll(recording.run_id, runId).replaceAll(recording.action.id, actionId));
  }

  async function startRun(data, body) {
    if (body.provider !== 'mock') return fail(400, 'Live models run only in the local Python app.');
    const runId = randomHex(8), actionId = randomHex(16), takes = {};
    const prefix = `${body.scenario}-${body.trace_content ? 'full' : 'meta'}-`;
    for (const outcome of ['approve', 'deny', 'timeout'])
      takes[outcome] = rebind(data.runs[prefix + outcome], runId, actionId);
    const source = takes.approve.action, now = Date.now();
    const pendingAt = now + takes.approve.pause_events * STEP_MS;
    const action = {id: actionId, mission_id: source.mission_id, tool: source.tool,
      arguments: source.arguments, created_at: pendingAt / 1000,
      expires_at: pendingAt / 1000 + TTL_S, status: 'pending'};
    action.fingerprint = await fingerprint(action);
    sessions.unshift({runId, takes, action, startedAt: now, pendingAt, outcome: null, decidedAt: null});
    return json({run_id: runId, status: 'running', trace: runId + '.jsonl', ...body});
  }

  // Advance one session to the current time and return what the API would show.
  function view(s) {
    const now = Date.now();
    if (!s.outcome && now >= s.action.expires_at * 1000) {
      s.outcome = 'timeout';
      s.decidedAt = s.action.expires_at * 1000;
      s.action.status = 'expired';
    }
    const take = s.takes[s.outcome || 'approve'];
    const head = take.pause_events, total = take.run.events.length;
    const shown = s.outcome
      ? Math.min(total, head + 1 + Math.floor((now - s.decidedAt) / STEP_MS))
      : Math.min(head, 1 + Math.floor((now - s.startedAt) / STEP_MS));
    const pending = !s.outcome && now >= s.pendingAt;
    const done = Boolean(s.outcome) && shown === total;
    if (done && s.outcome === 'approve') s.action.status = take.action.status;
    const stamp = i => i < head ? s.startedAt + i * STEP_MS : s.decidedAt + (i - head) * STEP_MS;
    const events = take.run.events.slice(0, shown).map((e, i) => ({...e,
      time_utc: new Date(stamp(i)).toISOString(), elapsed_ms: stamp(i) - s.startedAt}));
    const audit = take.audit.slice(0, s.outcome ? take.audit.length : pending ? take.pause_audit : 0)
      .map((e, i) => ({...e, utc_time: new Date(i < take.pause_audit ? s.pendingAt : s.decidedAt).toISOString()}));
    return {pending, visible: pending || Boolean(s.outcome), audit, run: {
      run_id: s.runId, status: done ? 'finished_or_external' : 'running',
      review_status: done ? take.run.review_status : pending ? 'awaiting_human_approval' : 'running',
      returncode: done ? 0 : null, events, result: done ? take.run.result : null, error: ''}};
  }

  function decide(id, body) {
    const s = sessions.find(x => x.action.id === id && view(x).visible);
    if (!s || s.action.fingerprint !== body.fingerprint)
      return fail(409, 'Unknown action or fingerprint mismatch');
    if (s.action.status !== 'pending')
      return fail(409, 'Action already decided; review cannot be replayed');
    s.outcome = body.approve ? 'approve' : 'deny';
    s.decidedAt = Date.now();
    s.action.status = body.approve ? 'approved' : 'denied';
    return json(s.action);
  }

  async function benchmark(data, body) {
    if (body.mode === 'offline') return json(data.benchmark[`${body.scope}-${body.repeats}`]);
    const reports = [await load('live-recorded.json')];
    if (body.mode === 'both') reports.unshift(data.benchmark['all-1']);
    return new Response(reports.map(report => JSON.stringify({report}) + '\n').join(''),
      {headers: {'Content-Type': 'application/x-ndjson'}});
  }

  window.fetch = async (input, options = {}) => {
    const path = typeof input === 'string' ? input : input.url;
    if (!path.startsWith('/api/')) return nativeFetch(input, options);
    const data = await recorded;
    const body = options.body ? JSON.parse(options.body) : {};
    const decision = path.match(/^\/api\/mcp\/approvals\/([^/]+)\/decision$/);
    const run = path.match(/^\/api\/mcp\/runs\/([^/]+)$/);
    if (decision) return decide(decodeURIComponent(decision[1]), body);
    if (run) {
      const s = sessions.find(x => x.runId === decodeURIComponent(run[1]));
      return s ? json(view(s).run) : fail(404, 'Run not found');
    }
    switch (path) {
      case '/api/mcp/status': return json({...data.status, version: 'recorded demo'});
      case '/api/mcp/approvals':
        return json({actions: sessions.filter(s => view(s).visible).map(s => s.action)});
      case '/api/mcp/runs':
        return json({runs: sessions.map(s => ({run_id: s.runId, status: view(s).run.status}))});
      case '/api/mcp/audit':
        return json({events: sessions.flatMap(s => view(s).audit)
          .sort((a, b) => a.utc_time.localeCompare(b.utc_time))});
      case '/api/mcp/run': return startRun(data, body);
      case '/api/studio/scenarios': return json(data.scenarios);
      case '/api/studio/compare':
        return data.compare[body.case_id] ? json(data.compare[body.case_id])
          : fail(404, 'Unknown synthetic attack fixture');
      case '/api/studio/benchmark': return benchmark(data, body);
      default: return fail(404, 'Not available in the website demo');
    }
  };

  // The saved live run covers one configuration only.
  window.syncBenchMode = () => {
    const scope = document.getElementById('bench-scope');
    const repeats = document.getElementById('bench-repeats');
    const live = document.getElementById('bench-mode').value !== 'offline';
    if (live) { scope.value = 'all'; repeats.value = '1'; }
    scope.disabled = repeats.disabled = live;
  };
  document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('bench-mode').addEventListener('change', window.syncBenchMode);
    window.syncBenchMode();
    document.getElementById('token').value = 'website-demo';   // not a credential
    document.getElementById('connect').click();
    // Links such as dashboard/#benchmark open that tab.
    document.querySelector(`.nav [data-tab="${CSS.escape(location.hash.slice(1))}"]`)?.click();
  });
})();
