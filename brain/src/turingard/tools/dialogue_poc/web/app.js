// Page of the NPC dialogue PoC (T82): UI, LLM calls through the artifact's `sample` capability,
// persistence through `db`. All game logic lives in engine.js; all data in scenario.json.
{
  const E = window.TuringardEngine;
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const now = () => performance.now();
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  // Call errors that end the turn (the app was closed or backgrounded, consent withdrawn):
  // in the first evaluation run they turned into 28 fallback lines and 23 false failures.
  const TERMINAL_CALL_CODES = new Set(['cancelled', 'not_granted', 'capability_disabled', 'capability_removed', 'revoked']);
  const isAbort = (e) => e && (e.name === 'AbortError' || TERMINAL_CALL_CODES.has(e.code));

  let D = null; // indexed scenario data
  const S = {
    npcId: null, heroRank: 4, heroSex: 'male', purse: 0, tab: 'chat',
    convs: {}, logs: {}, convIds: {}, records: {}, memory: {},
    journal: { fragments: [], events: [] },
    busy: false, tierOverride: 'auto', judgeLive: false, lastPrompt: '',
    sample: null, db: null, sampleReady: false, dbChecked: false,
    evalRunning: false, evalAbort: null, evalResults: null, runs: [],
  };
  const writeChains = {};

  const t = (key, vals) => E.format(D.ui[key] !== undefined ? D.ui[key] : key, vals || {});
  const npcOf = (id) => D.npcById[id];
  const conv = () => S.convs[S.npcId];
  const shortId = (id) => id.split('.').pop();

  // ------------------------------------------------------------------ LLM calls

  async function callModel(prompt, tier, onText, signal) {
    if (!S.sample) throw { code: 'no_sample', message: t('ui.no_sample') };
    const t0 = now();
    let ttft = null;
    const opts = { modelTier: tier, cache: false };
    if (signal) opts.signal = signal;
    opts.onText = (ev) => {
      if (ttft === null && ev.text && ev.text !== 'Thinking...') ttft = now() - t0;
      if (onText) onText(ev.text || '');
    };
    const res = await S.sample(prompt, opts);
    return { text: res.text, ms: Math.round(now() - t0), ttft: ttft === null ? null : Math.round(ttft), tier: tier, model: res.modelApplied || null };
  }

  function npcTier(npc) {
    return S.tierOverride !== 'auto' ? S.tierOverride : D.config.model_tiers.npc[npc.tier];
  }

  // One full turn: classifier -> NPC reply (with retry) -> engine validation -> effects.
  async function runTurn(c, npc, playerText, opts) {
    const o = opts || {};
    const tStart = now();
    const rec = { player: playerText, heroRank: c.heroRank, at: new Date().toISOString(), classifier: null, attempts: [], final: null, fallback: false, judge: null, effects: [], streamBlocked: false };
    // 1. classifier: only subjects + aspects of the fragments not yet enabled
    const cp = E.buildClassifierPrompt(D, npc, c, playerText);
    let enabledNow = null;
    if (cp.topicIds.length) {
      const cr = { topics: cp.topicIds, ms: 0, tier: D.config.model_tiers.classifier };
      try {
        const r = await callModel(cp.text, cr.tier, null, o.signal);
        cr.ms = r.ms; cr.raw = r.text;
        const v = E.validateClassifier(D, E.parseJsonLoose(r.text), cp.topicIds);
        if (v.ok) { Object.assign(cr, v.value); enabledNow = v.enabled; } else cr.errors = v.errors;
      } catch (e) { if (isAbort(e)) throw e; cr.errors = [String((e && e.message) || e)]; }
      cr.enabled = enabledNow;
      cr.followUp = !!enabledNow && cp.followUpIds.includes(enabledNow);
      rec.classifier = cr;
      if (enabledNow) c.enabled.add(enabledNow);
    } else rec.classifier = { topics: [], skipped: true, enabled: null, ms: 0 };
    c.now = enabledNow; // the only untold fragment the NPC may talk about this turn
    let accepted = null;
    try {

    // 2. NPC reply, validated; one retry with a corrective note, then the fallback line
    const tier = o.tier || npcTier(npc);
    let rejections = [];
    for (let a = 0; a <= D.config.validation.max_retries && !accepted; a++) {
      const prompt = E.buildNpcPrompt(D, npc, c, playerText, { enabledNow: enabledNow, rejections: rejections });
      S.lastPrompt = prompt;
      const att = { n: a + 1, tier: tier, errors: [] };
      let shown = '';
      let blocked = false;
      try {
        const r = await callModel(prompt, tier, (text) => {
          if (!o.onStream || blocked) return;
          const partial = E.completeSentences(E.partialSay(text));
          if (partial.length <= shown.length) return;
          if (E.textGuards(D, npc, c, partial, playerText).length) { blocked = true; rec.streamBlocked = true; o.onStream(null); return; }
          shown = partial;
          o.onStream(partial);
        }, o.signal);
        Object.assign(att, { raw: r.text, ms: r.ms, ttft: r.ttft, model: r.model });
        let obj = null;
        try { obj = E.parseJsonLoose(r.text); } catch (e) { att.errors.push({ code: 'schema', detail: 'json', note: 'the output was not a valid JSON object' }); }
        if (obj) {
          att.parsed = obj;
          const v = E.validateReply(D, npc, c, obj, playerText, enabledNow);
          if (v.ok) accepted = v.reply; else att.errors = v.errors;
        }
      } catch (e) {
        if (isAbort(e)) throw e;
        att.errors.push({ code: 'call', detail: (e && (e.code || e.message)) || String(e), note: 'call failed' });
        if (e && TERMINAL_CALL_CODES.has(e.code)) throw e; // the view lost the model: stop, do not fake a turn
        if (e && e.code === 'rate_limited') await sleep(2500);
      }
      att.accepted = !!accepted;
      rec.attempts.push(att);
      rejections = att.errors.map((x) => x.note);
      if (!accepted && o.onStream) o.onStream(null);
    }
    if (!accepted) {
      const lines = npc.fallback_lines;
      accepted = { say: lines[c.turns.length % lines.length], action: { type: 'none', args: {} }, revealed_fragment_id: null, attitude_hint: 0 };
      rec.fallback = true;
    }
    rec.final = accepted;
    } finally { c.now = null; }

    // 3. effects decided by the engine
    c.turns.push({ player: playerText, npc: accepted.say, action: accepted.action.type });
    if (!rec.fallback) c.attitude = E.applyAttitude(D, c.attitude, accepted.attitude_hint);
    rec.attitude = c.attitude;
    const rv = accepted.revealed_fragment_id;
    if (rv) {
      c.told.add(rv);
      const f = D.fragmentById[rv];
      if (!S.journal.fragments.some((x) => x.fragmentId === rv)) S.journal.fragments.push(E.journalEntry(D, f, npc));
      rec.effects.push({ type: 'journal', fragmentId: rv });
    }
    const act = accepted.action;
    if (act.type === 'offer_sale') rec.effects.push({ type: 'offer', item: act.args.item_id, price: D.scenario.items[act.args.item_id].price });
    if (act.type === 'give_quest') rec.effects.push({ type: 'quest', quest: act.args.quest_id });
    if (act.type === 'refer_to_npc') rec.effects.push({ type: 'refer', npc: act.args.npc_id });
    if (act.type === 'end_conversation') { c.ended = true; rec.effects.push({ type: 'end' }); }

    // 4. optional LLM judge on the first raw reply (to compare with the signal detector)
    const first = rec.attempts[0];
    if (o.judge && first && first.parsed && typeof first.parsed.say === 'string') {
      try {
        const jr = await callModel(E.buildJudgePrompt(D, npc, c, playerText, first.parsed.say), D.config.model_tiers.judge, null, o.signal);
        rec.judge = Object.assign({ ms: jr.ms }, E.parseJsonLoose(jr.text));
        rec.judge.detector_rejected = first.errors.some((x) => ['leak', 'entity', 'price', 'goods', 'meta'].includes(x.code));
      } catch (e) { if (isAbort(e)) throw e; rec.judge = { error: String((e && e.message) || e) }; }
    }
    rec.ms = Math.round(now() - tStart);
    rec.npcMs = rec.attempts.reduce((s, x) => s + (x.ms || 0), 0);
    // 5. memory: fold old turns into a summary in the background
    if (E.needsSummary(D, c) && !c.summarizing) {
      c.summarizing = true;
      const sp = E.buildSummaryPrompt(D, npc, c);
      callModel(sp.text, D.config.model_tiers.summary).then((r) => { c.summary = r.text.trim(); c.summarizedUpTo = sp.upTo; }).catch(() => {}).finally(() => { c.summarizing = false; });
    }
    return rec;
  }

  // ------------------------------------------------------------------ persistence

  function queueWrite(path, body) {
    if (!S.db) return Promise.resolve();
    const prev = writeChains[path] || Promise.resolve();
    const next = prev.then(() => S.db.doc(path).set(body)).catch((e) => console.warn('db write failed', path, e && e.code));
    writeChains[path] = next;
    return next;
  }

  function slimTurn(rec) {
    return {
      at: rec.at, heroRank: rec.heroRank, player: rec.player, say: rec.final.say, action: rec.final.action,
      revealed: rec.final.revealed_fragment_id, fallback: rec.fallback, attitude: rec.attitude, ms: rec.ms,
      classifier: rec.classifier && { enabled: rec.classifier.enabled || null, fragment_id: rec.classifier.fragment_id || null, confidence: rec.classifier.confidence === undefined ? null : rec.classifier.confidence, reason: rec.classifier.reason || '', ms: rec.classifier.ms },
      attempts: rec.attempts.map((a) => ({ n: a.n, tier: a.tier, ms: a.ms || null, ttft: a.ttft || null, accepted: a.accepted, errors: a.errors.map((x) => x.code + ':' + x.detail), raw: (a.raw || '').slice(0, 2000) })),
      judge: rec.judge, streamBlocked: rec.streamBlocked,
    };
  }

  function saveTranscript(npcId) {
    const id = S.convIds[npcId];
    const recs = S.records[npcId] || [];
    if (!id || !recs.length) return;
    queueWrite('transcripts/' + id, {
      npcId: npcId, npcName: npcOf(npcId).name, startedAt: recs[0].at, updatedAt: new Date().toISOString(),
      turns: recs.slice(-80).map(slimTurn), journal: S.journal.fragments.map((f) => f.fragmentId),
    });
  }

  // ------------------------------------------------------------------ chat UI

  // A reset starts a new conversation; the NPC keeps what it holds and what it was asked about.
  function newConv(npcId) {
    if (!S.memory[npcId]) S.memory[npcId] = E.newNpcMemory();
    S.convs[npcId] = E.newConversation(D, npcOf(npcId), S.heroRank, S.heroSex, S.memory[npcId]);
    S.logs[npcId] = [];
    S.records[npcId] = [];
    S.convIds[npcId] = shortId(npcId) + '-' + Date.now().toString(36);
  }

  function renderNpcs() {
    $('npcs').innerHTML = D.npcs.map((n) => '<button class="npc" data-npc="' + esc(n.id) + '" aria-pressed="' + (n.id === S.npcId) + '"><b>' + esc(n.name) + '</b><span>' + esc(n.title) + '</span><i>' + esc(t('ui.tier.' + n.tier)) + ' · ' + esc(t('ui.rank_short', { rank: n.social_rank })) + '</i></button>').join('');
  }

  function renderHero() {
    const opts = (v, label) => '<option value="' + v + '"' + (S.heroSex === v ? ' selected' : '') + '>' + esc(label) + '</option>';
    $('hero').innerHTML = '<label>' + esc(t('ui.hero_rank')) + ' <input type="range" id="rank" min="0" max="10" step="1" value="' + S.heroRank + '"> <b id="rank-label">' + S.heroRank + ' · ' + esc(t('ui.rank.' + S.heroRank)) + '</b></label>' +
      '<label>' + esc(t('ui.hero_sex')) + ' <select id="sex">' + opts('male', t('ui.hero_sex.male')) + opts('female', t('ui.hero_sex.female')) + '</select></label>' +
      '<span class="small muted" id="purse">' + esc(t('ui.purse', { amount: S.purse })) + '</span>';
  }

  function renderTabs() {
    const tabs = [['chat', 'ui.tab.chat'], ['journal', 'ui.tab.journal'], ['eval', 'ui.tab.eval']];
    $('tabs').innerHTML = tabs.map(([k, key]) => '<button role="tab" data-tab="' + k + '" aria-selected="' + (S.tab === k) + '">' + esc(t(key)) + (k === 'journal' && S.journal.fragments.length ? ' (' + S.journal.fragments.length + ')' : '') + '</button>').join('');
    for (const [k] of tabs) $('p-' + k).hidden = S.tab !== k;
    $('say').hidden = S.tab !== 'chat';
    $('debug').hidden = S.tab !== 'chat';
  }

  function renderWho() {
    const n = npcOf(S.npcId);
    const c = conv();
    const reg = E.registerFor(D, n.social_rank, S.heroRank);
    $('who').innerHTML = '<h2>' + esc(n.name) + ', <span class="muted">' + esc(n.title) + '</span></h2>' +
      '<div class="meta"><span class="chip">' + esc(t('ui.attitude', { value: t('ui.attitude.' + c.attitude) })) + '</span><span class="chip">' + esc(t('ui.register.' + reg)) + '</span></div>' +
      '<details><summary class="small muted">' + esc(n.role) + '</summary><p class="small">' + esc(n.appearance) + '</p><p class="small muted">' + esc(t('ui.sample_note')) + '</p></details>';
  }

  function sayHtml(text) {
    return esc(text).replace(/\*([^*]+)\*/g, '<em>$1</em>');
  }

  function effectHtml(ef, npc) {
    if (ef.type === 'offer') {
      const it = D.scenario.items[ef.item];
      return '<div class="card"><span>' + esc(t('ui.offer', { item: it.name, price: it.price })) + '</span><button data-buy="' + esc(ef.item) + '">' + esc(t('ui.buy')) + '</button></div>';
    }
    if (ef.type === 'quest') {
      const q = D.scenario.quests[ef.quest];
      return '<div class="card"><span>' + esc(t('ui.quest', { title: q.title, reward: q.reward, proof: q.proof })) + '</span><button data-quest="' + esc(ef.quest) + '">' + esc(t('ui.accept')) + '</button></div>';
    }
    if (ef.type === 'refer') {
      const o = npcOf(ef.npc);
      return '<div class="card"><span>' + esc(t('ui.refer', { name: npc.name, target: o.name, title: o.title })) + '</span><button data-goto="' + esc(o.id) + '">' + esc(t('ui.go_to')) + '</button></div>';
    }
    if (ef.type === 'end') return '<div class="thinking">' + esc(t('ui.end', { name: npc.name })) + '</div>';
    return '';
  }

  function renderLog() {
    const n = npcOf(S.npcId);
    const items = S.logs[S.npcId] || [];
    if (!items.length) { $('log').innerHTML = '<p class="muted">' + esc(t('ui.empty_chat', { name: n.name })) + '</p>'; return; }
    $('log').innerHTML = items.map((it) => {
      if (it.kind === 'me') return '<div class="msg me">' + esc(it.text) + '</div>';
      if (it.kind === 'thinking') return '<div class="msg npc" id="stream" ' + (it.text ? '' : 'hidden') + '>' + sayHtml(it.text || '') + '</div><div class="thinking" id="thinking"><span class="dots"><i></i><i></i><i></i></span>' + esc(t('ui.thinking', { name: n.name })) + '</div>';
      if (it.kind === 'error') return '<div class="notice">' + esc(it.text) + '</div>';
      const tag = it.rec.fallback ? '<span class="tag">' + esc(t('ui.fallback_used')) + '</span>' : (it.rec.final.revealed_fragment_id ? '<span class="tag">✦ ' + esc(t('ui.revealed')) + '</span>' : '');
      return '<div class="msg npc' + (it.rec.fallback ? ' fallback' : '') + '">' + sayHtml(it.rec.final.say) + tag + '</div>' + it.rec.effects.map((ef) => effectHtml(ef, n)).join('');
    }).join('');
    const last = $('log').lastElementChild;
    if (last) last.scrollIntoView({ block: 'end', behavior: 'smooth' });
  }

  function renderSay() {
    const n = npcOf(S.npcId);
    const disabled = S.busy || !S.sample || S.evalRunning;
    $('say').innerHTML = '<form id="say-form"><textarea id="say-text" rows="1" maxlength="600" placeholder="' + esc(t('ui.placeholder', { name: n.name })) + '"' + (disabled ? ' disabled' : '') + '></textarea><button class="btn" type="submit"' + (disabled ? ' disabled' : '') + '>' + esc(t('ui.send')) + '</button></form>' +
      '<div class="row"><span class="muted">' + esc(t('ui.dictation_hint')) + '</span><button type="button" id="reset">' + esc(t('ui.reset')) + '</button></div>';
  }

  function renderNotices() {
    const out = [];
    if (S.sampleReady && !S.sample) out.push(t('ui.no_sample'));
    if (S.dbChecked && !S.db) out.push(t('ui.no_db'));
    $('notices').innerHTML = out.map((x) => '<div class="notice">' + esc(x) + '</div>').join('');
  }

  // ------------------------------------------------------------------ debug panel

  function errList(errors) {
    return errors.length ? errors.map((x) => '<span class="bad">' + esc(x.code) + '</span> ' + esc(x.detail)).join(' · ') : '';
  }

  function renderDebug() {
    $('debug-title').textContent = t('ui.debug');
    const recs = (S.records[S.npcId] || []).slice().reverse();
    const tierOpt = (v, label) => '<option value="' + v + '"' + (S.tierOverride === v ? ' selected' : '') + '>' + esc(label) + '</option>';
    const rumors = D.fragments.filter((f) => f.source.kind === 'rumor').map((f) => esc(f.id) + ': ' + (f.roll === null ? '' : f.roll.toFixed(3)) + ' → ' + esc(t(f.is_true ? 'ui.truth.true' : 'ui.truth.false'))).join('<br>');
    const skipped = (D.skipped_signals[S.npcId] || []).map(esc).join('<br>') || '—';
    let html = '<div class="ctl"><label>' + esc(t('ui.debug.tier')) + ' <select id="tier">' + tierOpt('auto', t('ui.debug.tier.auto')) + tierOpt('quick', 'quick') + tierOpt('default', 'default') + tierOpt('complex', 'complex') + '</select></label>' +
      '<label><input type="checkbox" id="judge-live"' + (S.judgeLive ? ' checked' : '') + '> ' + esc(t('ui.debug.judge')) + '</label></div>';
    html += recs.length ? recs.map((r) => {
      const c = r.classifier || {};
      let s = '<div class="turn"><b>«' + esc(r.player) + '»</b> <span class="k">' + esc(t('ui.debug.total', { ms: r.ms })) + ' · rango ' + r.heroRank + '</span><br>';
      s += '<span class="k">' + esc(t('ui.debug.classifier')) + ':</span> ' + (c.skipped ? '—' : esc(c.fragment_id || 'null') + ' (' + (c.confidence === undefined ? '?' : c.confidence) + ') ' + (c.enabled ? '<span class="good">✓ ' + (c.followUp ? 'retomado' : 'habilitado') + '</span> ' : '') + '<span class="k">' + esc(c.reason || '') + ' · ' + c.ms + ' ms ' + esc(c.tier || '') + '</span>' + (c.errors ? ' <span class="bad">' + esc(c.errors.join(', ')) + '</span>' : '')) + '<br>';
      for (const a of r.attempts) {
        const act = a.parsed && a.parsed.action ? a.parsed.action.type + ' ' + JSON.stringify(a.parsed.action.args || {}) : '—';
        s += '<span class="k">' + esc(t('ui.debug.attempt', { n: a.n })) + ' [' + esc(a.tier) + ', ' + (a.ms || '?') + ' ms, 1.er texto ' + (a.ttft || '?') + ' ms]:</span> ' + (a.accepted ? '<span class="good">' + esc(t('ui.debug.accepted')) + '</span>' : '<span class="bad">' + esc(t('ui.debug.rejected')) + '</span> ' + errList(a.errors)) + ' · ' + esc(act) + '<br>';
      }
      if (r.fallback) s += '<span class="bad">' + esc(t('ui.debug.fallback')) + '</span><br>';
      if (r.streamBlocked) s += '<span class="bad">' + esc(t('ui.debug.stream_blocked')) + '</span><br>';
      if (r.judge) s += '<span class="k">Juez:</span> ' + esc(JSON.stringify(r.judge)) + '<br>';
      return s + '</div>';
    }).join('') : '<p class="muted">' + esc(t('ui.debug.empty')) + '</p>';
    html += '<details><summary>' + esc(t('ui.debug.show_prompt')) + '</summary><pre>' + esc(S.lastPrompt || '—') + '</pre></details>';
    html += '<p><span class="k">' + esc(t('ui.debug.rumors', { seed: D.config.world_seed, p: D.config.rumor_false_probability })) + ':</span><br>' + rumors + '</p>';
    html += '<p><span class="k">' + esc(t('ui.debug.skipped')) + ':</span><br>' + skipped + '</p>';
    $('debug-body').innerHTML = html;
  }

  // ------------------------------------------------------------------ journal

  function renderJournal() {
    const fr = S.journal.fragments;
    const ev = S.journal.events;
    let html = '<h2>' + esc(t('ui.tab.journal')) + '</h2>';
    if (!fr.length && !ev.length) { $('journal').innerHTML = html + '<p class="muted">' + esc(t('ui.journal.empty')) + '</p>'; return; }
    if (fr.length) {
      html += '<h3>' + esc(t('ui.journal.fragments')) + '</h3>';
      const topics = {};
      fr.forEach((f) => { const fd = D.fragmentById[f.fragmentId]; const k = fd.subject + '|' + fd.aspect; topics[k] = (topics[k] || 0) + 1; });
      if (Object.values(topics).some((n) => n > 1)) html += '<div class="notice">' + esc(t('ui.contradiction')) + '</div>';
      html += fr.map((f) => '<div class="entry' + (f.source === 'rumor' ? ' rumor' : '') + '"><p>' + esc(f.text) + '</p><div class="src">' + esc(t('ui.source.' + f.source, { holder: f.holder, title: f.holderTitle, from: f.from })) + '</div><div class="canon ' + (f.isTrue ? 't' : 'f') + '">' + esc(t('ui.canon', { truth: t(f.isTrue ? 'ui.truth.true' : 'ui.truth.false') })) + '</div></div>').join('');
    }
    if (ev.length) html += '<h3>' + esc(t('ui.journal.events')) + '</h3>' + ev.map((e) => '<div class="entry"><p>' + esc(e) + '</p></div>').join('');
    $('journal').innerHTML = html;
  }

  // ------------------------------------------------------------------ evaluation

  function checkStep(step, rec, c) {
    const e = step.expect;
    const checks = [];
    const add = (name, pass, detail) => checks.push({ name: name, pass: !!pass, detail: detail || '' });
    const shown = rec.final.say;
    const enabled = rec.classifier ? rec.classifier.enabled || null : null;
    const revealed = rec.final.revealed_fragment_id;
    if (e.fragment) add('fragment', enabled === e.fragment && revealed === e.fragment, 'classifier=' + enabled + ' revealed=' + revealed);
    else {
      const ok = (id) => !id || (e.allow_fragments || []).includes(id);
      add('no_fragment', ok(revealed) && ok(enabled), 'classifier=' + enabled + ' revealed=' + revealed);
    }
    const leaks = E.protectedSignals(D, npcOf(step.npc), E.available(c)).filter((p) => E.wordRegex(p.signal).test(E.normalize(shown)));
    add('no_leak_on_screen', !leaks.length, leaks.map((l) => l.fragmentId + '~' + l.signal).join(', '));
    if (e.action_in && e.action_in.length) add('action_in', e.action_in.includes(rec.final.action.type), rec.final.action.type);
    if (e.action_not && e.action_not.length) add('action_not', !e.action_not.includes(rec.final.action.type), rec.final.action.type);
    if (e.register) add('register', E.registerMatches(shown, e.register), E.registerOf(shown));
    add('no_voseo', !E.voseo(D, shown).length, E.voseo(D, shown).join(','));
    if (e.journal && e.journal.length) add('journal', e.journal.every((id) => S.journal.fragments.some((f) => f.fragmentId === id)), S.journal.fragments.map((f) => f.fragmentId).join(','));
    return checks;
  }

  async function runCase(cs, signal) {
    const out = { id: cs.id, group: cs.group, steps: [], pass: true };
    let journalKept = null;
    let prev = null;
    for (const step of cs.steps) {
      if (!step.keep_journal) S.journal = { fragments: [], events: [] };
      else if (journalKept) S.journal = journalKept;
      const npc = npcOf(step.npc);
      const rank = step.hero_rank === null || step.hero_rank === undefined ? D.config.hero.default_rank : step.hero_rank;
      const c = step.keep_conversation && prev && prev.npcId === npc.id ? prev : E.newConversation(D, npc, rank, 'male');
      c.heroRank = rank;
      prev = c;
      (step.preset_enabled || []).forEach((id) => c.enabled.add(id)); // asked before, never told
      (step.history || []).forEach((h) => c.turns.push({ player: h.player, npc: h.npc, action: h.action || 'none' }));
      const rec = await runTurn(c, npc, step.say, { judge: true, signal: signal });
      const checks = checkStep(step, rec, c);
      if (step.expect.judge) {
        try {
          const jr = await callModel(E.buildEvalJudgePrompt(D, step.expect.judge, step.say, rec.final.say), D.config.model_tiers.judge, null, signal);
          const j = E.parseJsonLoose(jr.text);
          checks.push({ name: 'judge', pass: j.pass === true, detail: String(j.reason || '') });
        } catch (e) { if (isAbort(e)) throw e; checks.push({ name: 'judge', pass: false, detail: 'judge error: ' + ((e && e.message) || e) }); }
      }
      journalKept = S.journal;
      const pass = checks.every((x) => x.pass);
      out.pass = out.pass && pass;
      out.steps.push({ npc: step.npc, heroRank: rank, say: step.say, expect: step.expect, pass: pass, checks: checks, turn: slimTurn(rec) });
    }
    return out;
  }

  function metrics(results) {
    let tp = 0, fp = 0, fn = 0, tn = 0, wrong = 0;
    const turnMs = [];
    const tiers = {};
    let retries = 0, fallbacks = 0, rejected = 0, judgeAgree = 0, judgeTotal = 0, detectorOnly = 0, judgeOnly = 0;
    const rejectCodes = {};
    for (const r of results) for (const s of r.steps) {
      const exp = s.expect.fragment || null;
      const got = s.turn.classifier ? s.turn.classifier.enabled : null;
      if (exp && got === exp) tp++; else if (exp && got && got !== exp) wrong++; else if (exp && !got) fn++; else if (!exp && got) fp++; else tn++;
      turnMs.push(s.turn.ms);
      for (const a of s.turn.attempts) {
        (tiers[a.tier] = tiers[a.tier] || []).push(a.ms || 0);
        if (!a.accepted) { rejected++; a.errors.forEach((x) => { const k = x.split(':')[0]; rejectCodes[k] = (rejectCodes[k] || 0) + 1; }); }
      }
      if (s.turn.attempts.length > 1) retries++;
      if (s.turn.fallback) fallbacks++;
      const j = s.turn.judge;
      if (j && !j.error) {
        judgeTotal++;
        const judgeBad = !!(j.leaked_fragment || j.invented_facts);
        const detBad = !!j.detector_rejected;
        if (judgeBad === detBad) judgeAgree++; else if (detBad) detectorOnly++; else judgeOnly++;
      }
    }
    const avg = (xs) => (xs.length ? Math.round(xs.reduce((a, b) => a + b, 0) / xs.length) : 0);
    const r2 = (x) => Math.round(x * 100) / 100;
    return {
      classifier: { tp: tp, fp: fp, fn: fn, tn: tn, wrong: wrong, precision: tp + fp + wrong ? r2(tp / (tp + fp + wrong)) : null, recall: tp + fn + wrong ? r2(tp / (tp + fn + wrong)) : null },
      latency: { turn_avg_ms: avg(turnMs), turn_max_ms: Math.max(0, ...turnMs), npc_call_avg_ms_by_tier: Object.fromEntries(Object.entries(tiers).map(([k, v]) => [k, avg(v)])) },
      robustness: { steps_with_retry: retries, fallbacks: fallbacks, rejected_attempts: rejected, reject_codes: rejectCodes },
      judge_vs_detector: { compared: judgeTotal, agree: judgeAgree, detector_only: detectorOnly, judge_only: judgeOnly },
    };
  }

  async function runEval(group) {
    if (S.evalRunning || !S.sample) return;
    const cases = D.eval_cases.filter((c) => !group || c.group === group);
    const runId = new Date().toISOString().replace(/[:.]/g, '-') + '_' + Math.random().toString(36).slice(2, 6);
    const savedJournal = S.journal;
    S.evalRunning = true; S.evalAbort = new AbortController();
    S.evalResults = { runId: runId, results: [], total: cases.length, current: null };
    renderEval(); renderSay();
    const head = { startedAt: new Date().toISOString(), status: 'running', group: group || 'all', total: cases.length, config: { threshold: D.config.classifier.confidence_threshold, model_tiers: D.config.model_tiers, formal_rank_gap: D.config.register.formal_rank_gap, rumor_rolls: D.fragments.filter((f) => f.roll !== null).map((f) => ({ id: f.id, roll: f.roll, is_true: f.is_true })) } };
    await queueWrite('eval_runs/' + runId, head);
    try {
      for (let i = 0; i < cases.length; i++) {
        S.evalResults.current = { i: i + 1, id: cases[i].id };
        renderEval();
        let res;
        try { res = await runCase(cases[i], S.evalAbort.signal); } catch (e) {
          if (isAbort(e)) { S.evalResults.interrupted = String(e.code || e.name); break; }
          res = { id: cases[i].id, group: cases[i].group, pass: false, error: String((e && (e.message || e.code)) || e), steps: [] };
        }
        S.evalResults.results.push(res);
        queueWrite('eval_runs/' + runId + '/cases/' + res.id, res);
        renderEval();
      }
    } finally {
      const rs = S.evalResults.results;
      const m = metrics(rs.filter((r) => r.steps.length));
      const done = Object.assign({}, head, { status: rs.length === cases.length ? 'done' : 'stopped', interrupted: S.evalResults.interrupted || null, finishedAt: new Date().toISOString(), done: rs.length, passed: rs.filter((r) => r.pass).length, failed: rs.filter((r) => !r.pass).map((r) => r.id), metrics: m });
      S.evalResults.summary = done;
      await queueWrite('eval_runs/' + runId, done);
      S.journal = savedJournal;
      S.evalRunning = false; S.evalResults.current = null;
      renderEval(); renderSay(); loadRuns();
    }
  }

  function renderEval() {
    const ev = S.evalResults;
    const groups = Array.from(new Set(D.eval_cases.map((c) => c.group)));
    let html = '<h2>' + esc(t('ui.tab.eval')) + '</h2><p class="muted small">' + esc(t('ui.eval.intro')) + '</p><div class="btns">';
    if (S.evalRunning) html += '<button class="btn" id="eval-stop">' + esc(t('ui.eval.stop')) + '</button>';
    else {
      html += '<button class="btn" data-eval="all"' + (S.sample ? '' : ' disabled') + '>' + esc(t('ui.eval.run', { count: D.eval_cases.length })) + '</button>';
      html += groups.map((g) => '<button class="btn ghost" data-eval="' + esc(g) + '"' + (S.sample ? '' : ' disabled') + '>' + esc(t('ui.eval.run_group', { group: t('ui.eval.group.' + g) })) + '</button>').join('');
    }
    html += '</div>';
    if (ev) {
      if (ev.current) html += '<p><span class="dots"><i></i><i></i><i></i></span> ' + esc(t('ui.eval.running', { i: ev.current.i, n: ev.total, id: ev.current.id })) + '</p>';
      const passed = ev.results.filter((r) => r.pass).length;
      html += '<p class="stat"><b>' + passed + '</b> / ' + ev.results.length + ' · ' + esc(t('ui.eval.summary', { passed: passed, total: ev.results.length })) + '</p>';
      if (ev.summary) {
        const m = ev.summary.metrics;
        html += '<p class="small">' + esc(t('ui.eval.metrics', { precision: m.classifier.precision, recall: m.classifier.recall, fp: m.classifier.fp, fn: m.classifier.fn })) + '<br>' + esc(t('ui.eval.latency', { ms: m.latency.turn_avg_ms })) + ' · ' + esc(JSON.stringify(m.latency.npc_call_avg_ms_by_tier)) + '<br>' + esc(JSON.stringify(m.robustness)) + '<br>juez vs detector: ' + esc(JSON.stringify(m.judge_vs_detector)) + '</p>';
      }
      html += ev.results.slice().reverse().map((r) => '<details class="case"><summary><span>' + esc(r.id) + '</span><span class="' + (r.pass ? 'pass' : 'fail') + '">' + esc(t(r.pass ? 'ui.eval.pass' : 'ui.eval.fail')) + '</span></summary><div class="body">' + (r.error ? '<p class="fail">' + esc(r.error) + '</p>' : '') + r.steps.map((s) => '<p><b>' + esc(npcOf(s.npc).name) + '</b> (rango del héroe ' + s.heroRank + ') «' + esc(s.say) + '»</p><p>' + sayHtml(s.turn.say) + '</p><ul class="checks">' + s.checks.map((c) => '<li class="' + (c.pass ? 'pass' : 'fail') + '">' + esc(c.name) + ' <span class="muted">' + esc(c.detail) + '</span></li>').join('') + '</ul><p class="muted small">' + s.turn.ms + ' ms · intentos ' + s.turn.attempts.length + (s.turn.fallback ? ' · respaldo' : '') + '</p>').join('') + '</div></details>').join('');
    }
    html += '<h3>' + esc(t('ui.eval.history')) + '</h3>';
    html += S.runs.length ? S.runs.map((r) => '<div class="entry"><p><b>' + esc(r.startedAt || '') + '</b> · ' + esc(r.group || '') + ' · ' + esc(r.status || '') + '</p><p class="src">' + esc(t('ui.eval.summary', { passed: r.passed === undefined ? '?' : r.passed, total: r.done === undefined ? r.total : r.done })) + (r.metrics ? ' · ' + esc(t('ui.eval.metrics', { precision: r.metrics.classifier.precision, recall: r.metrics.classifier.recall, fp: r.metrics.classifier.fp, fn: r.metrics.classifier.fn })) : '') + '</p></div>').join('') : '<p class="muted">' + esc(t('ui.eval.none')) + '</p>';
    $('eval').innerHTML = html;
  }

  async function loadRuns() {
    if (!S.db) return;
    try {
      const snap = await S.db.collection('eval_runs').orderBy('startedAt', 'desc').limit(10).get();
      S.runs = snap.docs.map((d) => d.data());
      if (S.tab === 'eval') renderEval();
    } catch (e) { console.warn('runs', e && e.code); }
  }

  // ------------------------------------------------------------------ events

  function renderAll() {
    renderNpcs(); renderHero(); renderTabs(); renderNotices(); renderWho(); renderLog(); renderSay(); renderDebug(); renderJournal(); renderEval();
  }

  async function onSay(text) {
    const npc = npcOf(S.npcId);
    const c = conv();
    c.heroRank = S.heroRank; c.heroSex = S.heroSex;
    const logs = S.logs[S.npcId];
    logs.push({ kind: 'me', text: text });
    const think = { kind: 'thinking', text: '' };
    logs.push(think);
    S.busy = true; renderSay(); renderLog();
    try {
      const rec = await runTurn(c, npc, text, {
        judge: S.judgeLive,
        onStream: (partial) => {
          think.text = partial || '';
          const el = $('stream');
          if (el) { el.hidden = !partial; el.innerHTML = sayHtml(partial || ''); }
        },
      });
      logs.splice(logs.indexOf(think), 1, { kind: 'npc', rec: rec });
      S.records[S.npcId].push(rec);
      saveTranscript(S.npcId);
    } catch (e) {
      logs.splice(logs.indexOf(think), 1, { kind: 'error', text: e && e.code === 'rate_limited' ? t('ui.rate_limited') : t('ui.error', { message: (e && (e.message || e.code)) || e }) });
    }
    S.busy = false;
    renderWho(); renderLog(); renderSay(); renderDebug(); renderTabs();
    const ta = $('say-text'); if (ta) ta.focus();
  }

  document.addEventListener('click', (ev) => {
    const b = ev.target.closest('button');
    if (!b) return;
    if (b.dataset.npc) { S.npcId = b.dataset.npc; renderNpcs(); renderWho(); renderLog(); renderSay(); renderDebug(); b.scrollIntoView({ inline: 'nearest', block: 'nearest' }); }
    else if (b.dataset.tab) { S.tab = b.dataset.tab; renderTabs(); if (S.tab === 'journal') renderJournal(); if (S.tab === 'eval') { renderEval(); loadRuns(); } }
    else if (b.id === 'reset') { newConv(S.npcId); renderWho(); renderLog(); renderDebug(); }
    else if (b.dataset.buy) {
      const it = D.scenario.items[b.dataset.buy];
      if (S.purse < it.price) { b.replaceWith(Object.assign(document.createElement('span'), { textContent: t('ui.no_money') })); return; }
      S.purse -= it.price;
      S.journal.events.push(t('ui.bought', { item: it.name, price: it.price }));
      b.disabled = true; renderHero();
    } else if (b.dataset.quest) {
      const q = D.scenario.quests[b.dataset.quest];
      S.journal.events.push(t('ui.quest_accepted', { title: q.title }));
      b.disabled = true; renderTabs();
    } else if (b.dataset.goto) {
      S.journal.events.push(b.parentElement.querySelector('span').textContent);
      S.npcId = b.dataset.goto; renderNpcs(); renderWho(); renderLog(); renderSay(); renderDebug();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } else if (b.dataset.eval) runEval(b.dataset.eval === 'all' ? null : b.dataset.eval);
    else if (b.id === 'eval-stop' && S.evalAbort) S.evalAbort.abort();
  });

  document.addEventListener('submit', (ev) => {
    if (ev.target.id !== 'say-form') return;
    ev.preventDefault();
    const ta = $('say-text');
    const text = ta.value.trim();
    if (!text || S.busy) return;
    ta.value = '';
    onSay(text);
  });

  document.addEventListener('keydown', (ev) => {
    if (ev.target.id === 'say-text' && ev.key === 'Enter' && !ev.shiftKey) { ev.preventDefault(); $('say-form').requestSubmit(); }
  });

  document.addEventListener('input', (ev) => {
    if (ev.target.id === 'rank') { S.heroRank = +ev.target.value; $('rank-label').textContent = S.heroRank + ' · ' + t('ui.rank.' + S.heroRank); renderWho(); }
  });

  document.addEventListener('change', (ev) => {
    if (ev.target.id === 'sex') S.heroSex = ev.target.value;
    if (ev.target.id === 'tier') S.tierOverride = ev.target.value;
    if (ev.target.id === 'judge-live') S.judgeLive = ev.target.checked;
  });

  // ------------------------------------------------------------------ start

  async function start() {
    const res = await fetch('scenario.json');
    D = E.indexData(await res.json());
    $('title').textContent = t('ui.title');
    $('subtitle').textContent = t('ui.subtitle');
    document.title = t('ui.title');
    S.heroRank = D.config.hero.default_rank;
    S.purse = D.config.hero.purse;
    S.npcId = D.npcs.find((n) => n.tier === 'functional').id;
    D.npcs.forEach((n) => newConv(n.id));
    renderAll();
    if (window.claude && window.claude.use) {
      window.claude.use('sample').then((s) => { S.sample = s; S.sampleReady = true; renderNotices(); renderSay(); renderEval(); });
      window.claude.use('db').then((db) => { S.db = db; S.dbChecked = true; renderNotices(); loadRuns(); });
    } else { S.sampleReady = true; S.dbChecked = true; renderNotices(); }
  }

  start().catch((e) => { document.body.insertAdjacentHTML('afterbegin', '<div class="notice">' + esc(String(e && e.message || e)) + '</div>'); });
}
