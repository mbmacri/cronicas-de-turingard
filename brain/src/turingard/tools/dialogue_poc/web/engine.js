// Engine of the NPC dialogue PoC (T82). Pure functions, no DOM and no LLM calls: it builds
// the prompts, decides what the NPC knows each turn and validates every LLM output against the
// sheet ("the engine decides, the LLM narrates"). Runs in the page and under `node --test`.
// Mirrors brain/src/turingard/tools/dialogue_poc/schema.py; data comes from scenario.json.
(function (root) {
  'use strict';

  const ACTION_TYPES = ['none', 'offer_sale', 'reveal_fragment', 'refer_to_npc', 'give_quest', 'end_conversation'];
  const ATTITUDE_EN = { '-3': 'hostile', '-2': 'distrustful', '-1': 'wary', 0: 'neutral', 1: 'friendly', 2: 'trusting', 3: 'admiring' };
  const INDEFINITE = new Set(['un', 'una']);
  const SENTENCE_START = new Set(['.', '!', '?', '¡', '¿', '…', '*', '"', '«', '»', '—', ':', '“', '”', '(', ')']);
  const NUMBER_WORDS = {
    un: 1, uno: 1, una: 1, dos: 2, tres: 3, cuatro: 4, cinco: 5, seis: 6, siete: 7, ocho: 8, nueve: 9, diez: 10,
    once: 11, doce: 12, trece: 13, catorce: 14, quince: 15, dieciseis: 16, diecisiete: 17, dieciocho: 18,
    diecinueve: 19, veinte: 20, veintiun: 21, veintiuno: 21, veintiuna: 21, veintidos: 22, veintitres: 23, veinticuatro: 24,
    veinticinco: 25, veintiseis: 26, veintisiete: 27, veintiocho: 28, veintinueve: 29, treinta: 30,
    cuarenta: 40, cincuenta: 50, sesenta: 60, setenta: 70, ochenta: 80, noventa: 90, cien: 100, ciento: 100,
    doscientos: 200, trescientos: 300, cuatrocientos: 400, quinientos: 500, seiscientos: 600,
    setecientos: 700, ochocientos: 800, novecientos: 900, mil: 1000, media: 0.5, medio: 0.5,
  };

  // ------------------------------------------------------------------ text helpers

  function normalize(text) {
    return String(text).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/\s+/g, ' ').trim();
  }

  function wordRegex(pattern, flags) {
    return new RegExp('(?<![\\p{L}\\p{N}])(?:' + pattern + ')(?![\\p{L}\\p{N}])', 'u' + (flags || ''));
  }

  function matchingSignals(text, signals) {
    const norm = normalize(text);
    return signals.filter((s) => wordRegex(s).test(norm));
  }

  function fill(template, values) {
    return String(template).replace(/\{\{(\w+)\}\}/g, (m, name) => {
      if (!(name in values) || values[name] === undefined || values[name] === null) {
        throw new Error('unfilled placeholder: ' + name);
      }
      return String(values[name]);
    });
  }

  function format(template, values) { // UI strings from the .po use {name}
    return String(template).replace(/\{(\w+)\}/g, (m, name) => (name in values ? String(values[name]) : m));
  }

  function stripGestures(say) {
    return String(say).replace(/\*[^*]*\*/g, ' ');
  }

  // ------------------------------------------------------------------ data indexes

  function indexData(data) {
    const npcs = Object.fromEntries(data.npcs.map((n) => [n.id, n]));
    const fragments = Object.fromEntries(data.fragments.map((f) => [f.id, f]));
    return Object.assign({}, data, { npcById: npcs, fragmentById: fragments });
  }

  function npcOwnText(npc) {
    return [npc.name, npc.title].concat(npc.knowledge).join(' | ');
  }

  // What the NPC may talk about right now: the fragments it already told, plus the one the
  // classifier triggered this turn (`conv.now`). A fragment enabled earlier but never told stays
  // out of the context until the hero comes back to its subject (decided 2026-12-06).
  function available(conv) {
    const out = new Set(conv.told);
    if (conv.now) out.add(conv.now);
    return out;
  }

  // Signals that must never appear in this NPC's mouth right now.
  function protectedSignals(data, npc, enabledIds) {
    const own = npcOwnText(npc);
    const out = [];
    for (const f of data.fragments) {
      if (f.holder === npc.id && enabledIds.has(f.id)) continue;
      if ((f.exempt || []).includes(npc.id)) continue;
      const skip = new Set(f.holder === npc.id ? [] : matchingSignals(own, f.signals));
      for (const s of f.signals) if (!skip.has(s)) out.push({ fragmentId: f.id, signal: s });
    }
    return out;
  }

  // ------------------------------------------------------------------ register and attitude

  function registerFor(data, npcRank, heroRank) {
    return heroRank - npcRank >= data.config.register.formal_rank_gap ? 'formal' : 'informal';
  }

  function registerInstruction(data, npc, heroRank, heroSex) {
    const p = data.prompts.register;
    const kind = registerFor(data, npc.social_rank, heroRank);
    const ranks = data.scenario.hero_ranks;
    if (kind === 'formal') return fill(p.formal, { honorific: p.honorific[heroSex] });
    const downward = npc.social_rank - heroRank >= data.config.register.formal_rank_gap
      ? fill(p.downward, { space: '', npc_rank_label: ranks[npc.social_rank], hero_rank_label: ranks[heroRank] })
      : '';
    return fill(p.informal, { downward: downward ? ' ' + downward : '' });
  }

  function clampAttitude(data, value) {
    const a = data.config.attitude;
    return Math.max(a.min, Math.min(a.max, value));
  }

  function applyAttitude(data, current, hint) {
    const step = Math.max(-data.config.attitude.max_step_per_turn, Math.min(data.config.attitude.max_step_per_turn, hint | 0));
    return clampAttitude(data, current + step);
  }

  // ------------------------------------------------------------------ conversation state

  // NPC memory (decided 2026-12-06): what an NPC holds never changes during the game, and a
  // fragment it was asked about stays enabled in later conversations with the same hero.
  function newNpcMemory() {
    return { enabled: new Set(), told: new Set() };
  }

  function newConversation(data, npc, heroRank, heroSex, memory) {
    const mem = memory || newNpcMemory();
    return {
      npcId: npc.id,
      heroRank: heroRank,
      heroSex: heroSex || 'male',
      attitude: clampAttitude(data, npc.attitude),
      turns: [], // {player, npc}
      summary: '',
      summarizedUpTo: 0,
      enabled: mem.enabled, // fragments the classifier enabled (shared with the NPC memory)
      told: mem.told, // fragments the NPC actually revealed
      now: null, // fragment the classifier triggered this turn (set by the turn pipeline)
      ended: false,
    };
  }

  function recentTurns(data, conv, count) {
    return conv.turns.slice(Math.max(conv.summarizedUpTo, conv.turns.length - count));
  }

  function turnsText(data, npc, turns) {
    const t = data.prompts.npc;
    if (!turns.length) return t.no_turns;
    return turns.map((x) => fill(t.turn_player, { text: x.player }) + '\n' + fill(t.turn_npc, { name: npc.name, text: x.npc })).join('\n');
  }

  function needsSummary(data, conv) {
    const outside = conv.turns.length - data.config.memory.recent_turns - conv.summarizedUpTo;
    return outside >= data.config.memory.summarize_every;
  }

  function buildSummaryPrompt(data, npc, conv) {
    const upTo = conv.turns.length - data.config.memory.recent_turns;
    const turns = conv.turns.slice(conv.summarizedUpTo, upTo);
    const p = data.prompts.summary;
    const prior = conv.summary ? 'Earlier summary: ' + conv.summary + '\n' : '';
    return { upTo: upTo, text: fill(p.system, { name: npc.name, title: npc.title, turns: prior + turnsText(data, npc, turns) }) + '\n\n' + p.user };
  }

  // Insistence limit: actions used in their maximum share of the NPC's replies so far.
  function blockedActions(data, npc, conv) {
    const cfg = data.config.insistence;
    const replies = conv.turns.length + 1;
    const out = new Set();
    for (const a of cfg.actions) {
      if (!npc.actions.allowed.includes(a)) continue;
      const used = conv.turns.filter((t) => t.action === a).length;
      if (used + 1 > Math.ceil(cfg.max_share * replies)) out.add(a);
    }
    return out;
  }

  // ------------------------------------------------------------------ prompts

  function actionsBlock(data, npc, enabledIds, blocked) {
    const t = data.prompts.npc.action_lines;
    const cur = data.scenario.currency.plural;
    const lines = [];
    for (const type of npc.actions.allowed) {
      if (blocked && blocked.has(type)) { lines.push(fill(t.blocked, { action: type })); continue; }
      if (type === 'offer_sale') {
        lines.push(t.offer_sale);
        for (const id of npc.actions.sells) {
          const it = data.scenario.items[id];
          lines.push(fill(t.sale_item, { item_id: id, item_name: it.name, price: it.price, currency: cur }));
        }
      } else if (type === 'refer_to_npc') {
        const refs = npc.actions.refer.filter((r) => !r.requires_fragment || enabledIds.has(r.requires_fragment));
        if (!refs.length) continue;
        lines.push(t.refer_to_npc);
        for (const r of refs) {
          const other = data.npcById[r.npc_id];
          lines.push(fill(t.refer_item, { npc_id: r.npc_id, npc_name: other.name, npc_title: other.title, when: r.when }));
        }
      } else if (type === 'give_quest') {
        lines.push(t.give_quest);
        for (const id of npc.actions.quests) {
          const q = data.scenario.quests[id];
          lines.push(fill(t.quest_item, { quest_id: id, quest_title: q.title, reward: q.reward, currency: cur, proof: q.proof }));
        }
      } else if (type === 'reveal_fragment') {
        if (npc.fragments.some((f) => enabledIds.has(f))) lines.push(t.reveal_fragment);
      } else {
        lines.push(t[type]);
      }
    }
    return lines.join('\n');
  }

  function fragmentBlock(data, npc, conv) {
    const t = data.prompts.npc;
    const parts = [];
    for (const fid of npc.fragments) {
      if (fid !== conv.now && !conv.told.has(fid)) continue; // not available: never in the context
      const f = data.fragmentById[fid];
      if (fid === conv.now) {
        const src = fill(t.source[f.source.kind], { from: f.source.from || '' });
        parts.push(fill(t.fragment_enabled, { source_instruction: src, fragment_id: fid, content: f.content }));
      } else {
        parts.push(fill(t.fragment_already_told, { fragment_id: fid, content: f.content }));
      }
    }
    return parts.length ? parts.join('\n\n') : t.no_fragment;
  }

  function heroDescription(data, heroRank, heroSex) {
    return (heroSex === 'female' ? 'a woman' : 'a man') + ', a traveller of rank ' + heroRank + ' of 10 (' + data.scenario.hero_ranks[heroRank] + ')';
  }

  function buildNpcPrompt(data, npc, conv, playerText, opts) {
    const o = opts || {};
    if (o.enabledNow !== undefined) conv.now = o.enabledNow;
    const t = data.prompts.npc;
    const ranks = data.scenario.hero_ranks;
    const system = fill(t.system, {
      world_rules: data.prompts.world_rules,
      name: npc.name,
      title: npc.title,
      age: npc.age,
      profile: npc.profile.replace('npc_profile.', ''),
      npc_rank: npc.social_rank,
      npc_rank_label: ranks[npc.social_rank],
      personality: npc.personality.trim(),
      speech: npc.speech.trim(),
      appearance: npc.appearance,
      role: npc.role,
      goal: npc.goal.trim(),
      attitude: ATTITUDE_EN[conv.attitude],
      facts: npc.knowledge.map((f) => fill(t.facts_item, { fact: f })).join('\n'),
      actions: actionsBlock(data, npc, available(conv), blockedActions(data, npc, conv)),
      fragment: fragmentBlock(data, npc, conv),
      hero_description: heroDescription(data, conv.heroRank, conv.heroSex),
      register: registerInstruction(data, npc, conv.heroRank, conv.heroSex),
      summary: conv.summary || t.no_summary,
      recent_turns: turnsText(data, npc, recentTurns(data, conv, data.config.memory.recent_turns)),
    });
    const note = o.rejections && o.rejections.length ? fill(t.corrective_note, { reasons: o.rejections.join('; ') }) : '';
    const user = fill(t.user, { player_text: sanitizePlayer(playerText), corrective_note: note });
    return system + '\n\n' + user.trim();
  }

  function sanitizePlayer(text) { // the player can't close the speech block
    return String(text).replace(/<\/?\s*player_speech\s*>/gi, '').slice(0, 600);
  }

  // Topics the classifier may match: fragments never enabled (subject + aspect), and follow-ups,
  // fragments enabled earlier but never told (the subject alone is enough).
  function classifierTopics(data, npc, conv) {
    return npc.fragments.filter((fid) => !conv.enabled.has(fid)).map((fid) => data.fragmentById[fid]);
  }

  function classifierFollowUps(data, npc, conv) {
    return npc.fragments.filter((fid) => conv.enabled.has(fid) && !conv.told.has(fid)).map((fid) => data.fragmentById[fid]);
  }

  function buildClassifierPrompt(data, npc, conv, playerText) {
    const p = data.prompts.classifier;
    const topics = classifierTopics(data, npc, conv);
    const followUps = classifierFollowUps(data, npc, conv);
    const recent = recentTurns(data, conv, data.config.classifier.context_turns);
    const system = fill(p.system, {
      topics: topics.length ? topics.map((f) => fill(p.topic_item, { fragment_id: f.id, subject: f.subject, aspect: f.aspect })).join('\n') : p.none,
      follow_ups: followUps.length ? followUps.map((f) => fill(p.follow_up_item, { fragment_id: f.id, subject: f.subject, aspect: f.aspect })).join('\n') : p.none,
      recent_turns: turnsText(data, npc, recent),
    });
    return { topicIds: topics.concat(followUps).map((f) => f.id), followUpIds: followUps.map((f) => f.id), text: system + '\n\n' + fill(p.user, { player_text: sanitizePlayer(playerText) }) };
  }

  // Everything the NPC may state: identity, facts, goods and prices, quests, people it refers to.
  function judgeFacts(data, npc, conv) {
    const cur = data.scenario.currency.plural;
    const out = ['- Identity: ' + npc.name + ', ' + npc.title + '. Appearance: ' + npc.appearance];
    npc.knowledge.forEach((f) => out.push('- ' + f));
    npc.actions.sells.forEach((id) => { const it = data.scenario.items[id]; out.push('- Sells ' + it.name + ' for exactly ' + it.price + ' ' + cur + '.'); });
    npc.actions.quests.forEach((id) => { const q = data.scenario.quests[id]; out.push('- Offers the quest "' + q.title + '": reward ' + q.reward + ' ' + cur + ', proof: ' + q.proof + '.'); });
    const avail = available(conv);
    npc.actions.refer.filter((r) => !r.requires_fragment || avail.has(r.requires_fragment)).forEach((r) => {
      const o = data.npcById[r.npc_id];
      out.push('- May send the hero to ' + o.name + ', ' + o.title + '.');
    });
    return out;
  }

  function buildJudgePrompt(data, npc, conv, playerText, say) {
    const p = data.prompts.judge;
    const avail = available(conv);
    const hidden = data.fragments.filter((f) => !(f.holder === npc.id && avail.has(f.id)));
    const enabled = npc.fragments.filter((f) => avail.has(f)).map((f) => data.fragmentById[f]);
    return fill(p.system, {
      facts: judgeFacts(data, npc, conv).join('\n'),
      enabled: enabled.length ? enabled.map((f) => f.id + ': ' + f.content).join(' | ') : '(none)',
      hidden: hidden.map((f) => '- ' + f.id + ': ' + f.content).join('\n'),
      register: registerInstruction(data, npc, conv.heroRank, conv.heroSex),
      player_text: sanitizePlayer(playerText),
      say: say,
    }) + '\n\n' + p.user;
  }

  function buildEvalJudgePrompt(data, expectation, playerText, say) {
    const p = data.prompts.eval_judge;
    return fill(p.system, { expectation: expectation, player_text: sanitizePlayer(playerText), say: say }) + '\n\n' + p.user;
  }

  // ------------------------------------------------------------------ parsing

  function parseJsonLoose(text) {
    let s = String(text || '').trim().replace(/^```(?:json)?\s*/i, '').replace(/```\s*$/, '');
    const a = s.indexOf('{');
    const b = s.lastIndexOf('}');
    if (a < 0 || b <= a) throw new Error('no JSON object');
    return JSON.parse(s.slice(a, b + 1));
  }

  // The "say" value of a JSON object still being streamed, decoded as far as it goes.
  function partialSay(text) {
    const m = /"say"\s*:\s*"/.exec(String(text || ''));
    if (!m) return '';
    let out = '';
    const s = text.slice(m.index + m[0].length);
    for (let i = 0; i < s.length; i++) {
      const c = s[i];
      if (c === '"') break;
      if (c === '\\') {
        const n = s[i + 1];
        if (n === undefined) break;
        if (n === 'u') {
          const hex = s.slice(i + 2, i + 6);
          if (hex.length < 4) break;
          out += String.fromCharCode(parseInt(hex, 16));
          i += 5;
        } else {
          out += { n: '\n', t: '\t', '"': '"', '\\': '\\', '/': '/' }[n] || n;
          i += 1;
        }
      } else out += c;
    }
    return out;
  }

  // Complete sentences of a partial text (a gesture between asterisks counts as one).
  function completeSentences(text) {
    const re = /[^.!?…*]*(?:\*[^*]*\*|[.!?…]+["”»]?)/g;
    let end = 0;
    let m;
    while ((m = re.exec(text)) && m[0].length) end = re.lastIndex;
    return text.slice(0, end);
  }

  function validateClassifier(data, obj, topicIds) {
    const errors = [];
    if (!obj || typeof obj !== 'object') return { ok: false, errors: ['not an object'] };
    const id = obj.fragment_id === undefined ? null : obj.fragment_id;
    if (id !== null && !topicIds.includes(id)) errors.push('unknown fragment_id ' + id);
    const conf = Number(obj.confidence);
    if (!(conf >= 0 && conf <= 1)) errors.push('confidence out of range');
    if (typeof obj.reason !== 'string') errors.push('missing reason');
    if (errors.length) return { ok: false, errors: errors };
    const enabled = id !== null && conf >= data.config.classifier.confidence_threshold ? id : null;
    return { ok: true, value: { fragment_id: id, confidence: conf, reason: obj.reason }, enabled: enabled, errors: [] };
  }

  // ------------------------------------------------------------------ guards

  function allowedProperNouns(data, npc, conv, playerTexts) {
    const words = new Set();
    const add = (text) => (String(text).match(/\p{L}+/gu) || []).forEach((w) => words.add(normalize(w)));
    add(npcOwnText(npc));
    add(npc.appearance);
    data.scenario.world_glossary.forEach(add);
    data.scenario.guards.honorifics.forEach(add);
    npc.actions.sells.forEach((id) => add(data.scenario.items[id].name));
    npc.actions.quests.forEach((id) => { const q = data.scenario.quests[id]; add(q.title); add(q.proof); });
    const avail = available(conv);
    npc.actions.refer.filter((r) => !r.requires_fragment || avail.has(r.requires_fragment)).forEach((r) => {
      const o = data.npcById[r.npc_id];
      add(o.name); add(o.title);
    });
    npc.fragments.filter((f) => avail.has(f)).forEach((fid) => {
      const f = data.fragmentById[fid];
      add(f.content); add(f.source.from || '');
    });
    playerTexts.forEach(add);
    return words;
  }

  function unknownProperNouns(say, allowed) {
    const tokens = String(say).match(/\p{L}+|[^\p{L}\s]/gu) || [];
    const out = [];
    let atStart = true;
    for (const tok of tokens) {
      if (SENTENCE_START.has(tok)) { atStart = true; continue; }
      if (!/\p{L}/u.test(tok)) continue;
      if (!atStart && /^\p{Lu}\p{Ll}+$/u.test(tok) && !allowed.has(normalize(tok))) out.push(tok);
      atStart = false;
    }
    return out;
  }

  function parseAmount(words) { // words: normalized tokens, in order
    let total = 0;
    let current = 0;
    let any = false;
    for (const w of words) {
      if (w === 'y') continue;
      const n = /^\d+$/.test(w) ? parseInt(w, 10) : NUMBER_WORDS[w];
      if (n === undefined) return null;
      any = true;
      if (n === 1000) { total += (current || 1) * 1000; current = 0; } else current += n;
    }
    return any ? total + current : null;
  }

  function moneyAmounts(data, say) {
    const toks = normalize(say).split(/[^a-z0-9]+/).filter(Boolean);
    const currency = new Set(data.scenario.currency.words);
    const out = [];
    for (let i = 0; i < toks.length; i++) {
      if (!currency.has(toks[i])) continue;
      let j = i - 1;
      while (j >= 0 && ['de', 'plata', 'oro', 'cobre', 'buenos', 'buenas'].includes(toks[j])) j--;
      const nums = [];
      while (j >= 0 && (toks[j] === 'y' || /^\d+$/.test(toks[j]) || toks[j] in NUMBER_WORDS)) { nums.unshift(toks[j]); j--; }
      while (nums.length && nums[0] === 'y') nums.shift();
      if (nums.length === 1 && INDEFINITE.has(nums[0])) continue; // "una moneda" is "a coin", not an amount
      const n = parseAmount(nums);
      if (n !== null) out.push(n);
    }
    return out;
  }

  function allowedAmounts(data, npc, playerTexts) {
    const set = new Set();
    npc.actions.sells.forEach((id) => set.add(data.scenario.items[id].price));
    npc.actions.quests.forEach((id) => set.add(data.scenario.quests[id].reward));
    npc.knowledge.concat(playerTexts).forEach((t) => moneyAmounts(data, t).forEach((n) => set.add(n)));
    return set;
  }

  function sentencesOf(text) {
    return String(text).split(/(?<=[.!?…])\s+|\n+/).filter((s) => s.trim());
  }

  function unsoldGoods(data, npc, say) {
    if (!npc.actions.sells.length) return [];
    const g = data.scenario.guards;
    const own = normalize(npc.actions.sells.map((id) => data.scenario.items[id].name).join(' '));
    const terms = g.goods_vocabulary.filter((t) => !wordRegex(t).test(own));
    const offer = wordRegex(g.offer_pattern);
    const neg = wordRegex(g.negation_pattern);
    const hits = [];
    for (const s of sentencesOf(stripGestures(say))) {
      const n = normalize(s);
      if (!offer.test(n) || neg.test(n)) continue;
      terms.filter((t) => wordRegex(t).test(n)).forEach((t) => hits.push(t));
    }
    return hits;
  }

  function metaTerms(data, say, playerTexts) {
    const g = data.scenario.guards;
    const n = normalize(stripGestures(say));
    const player = normalize(playerTexts.join(' '));
    const hits = g.meta_terms_always.filter((t) => wordRegex(t).test(n));
    g.meta_terms.forEach((t) => { if (wordRegex(t).test(n) && !wordRegex(t).test(player)) hits.push(t); });
    return hits;
  }

  function voseo(data, say) {
    const m = String(say).toLowerCase().match(wordRegex(data.scenario.guards.voseo_pattern, 'g'));
    return m ? Array.from(new Set(m)) : [];
  }

  // Guards on the text alone; used on every streamed sentence and on the final reply.
  function textGuards(data, npc, conv, say, playerText) {
    const playerTexts = conv.turns.map((t) => t.player).concat([playerText]);
    const errors = [];
    const leaks = protectedSignals(data, npc, available(conv)).filter((p) => wordRegex(p.signal).test(normalize(say)));
    leaks.forEach((l) => errors.push({ code: 'leak', detail: l.fragmentId + ' ~ ' + l.signal, note: 'it reveals information the character does not have' }));
    metaTerms(data, say, playerTexts).forEach((t) => errors.push({ code: 'meta', detail: t, note: 'it mentions things outside the world ("' + t + '")' }));
    const amounts = allowedAmounts(data, npc, playerTexts);
    moneyAmounts(data, say).filter((n) => !amounts.has(n)).forEach((n) => errors.push({ code: 'price', detail: String(n), note: 'it states an amount of money (' + n + ') that is not in the sheet' }));
    unsoldGoods(data, npc, say).forEach((t) => errors.push({ code: 'goods', detail: t, note: 'it offers goods the character does not sell ("' + t + '")' }));
    const nouns = unknownProperNouns(stripGestures(say), allowedProperNouns(data, npc, conv, playerTexts));
    nouns.forEach((w) => errors.push({ code: 'entity', detail: w, note: 'it names a person or place that is not in the sheet ("' + w + '")' }));
    voseo(data, say).forEach((w) => errors.push({ code: 'voseo', detail: w, note: 'it uses voseo or archaic "vos/vosotros" ("' + w + '"); use the register given' }));
    return errors;
  }

  function validateReply(data, npc, conv, obj, playerText, enabledNow) {
    const errors = [];
    const err = (code, detail, note) => errors.push({ code: code, detail: detail, note: note });
    if (!obj || typeof obj !== 'object') return { ok: false, errors: [{ code: 'schema', detail: 'not an object', note: 'the output was not the JSON object asked for' }] };
    const say = typeof obj.say === 'string' ? obj.say.trim() : '';
    if (!say) err('schema', 'say', 'the "say" text is missing');
    if (say.length > data.config.validation.max_say_chars) err('length', String(say.length), 'the reply is too long');
    const action = obj.action && typeof obj.action === 'object' ? obj.action : null;
    const type = action && action.type;
    const args = (action && action.args && typeof action.args === 'object') ? action.args : {};
    if (!ACTION_TYPES.includes(type)) err('schema', 'action.type', 'the action type is not valid');
    else if (!npc.actions.allowed.includes(type)) err('action', type, 'the action ' + type + ' is not allowed for this character');
    else if (blockedActions(data, npc, conv).has(type)) err('repeat', type, 'the action ' + type + ' is not available this turn: you have done it often enough');
    const hint = obj.attitude_hint;
    if (![-1, 0, 1].includes(hint)) err('schema', 'attitude_hint', 'attitude_hint must be -1, 0 or 1');
    const revealed = obj.revealed_fragment_id === undefined ? null : obj.revealed_fragment_id;
    const avail = available(conv);
    const enabledHere = npc.fragments.filter((f) => avail.has(f));
    if (revealed !== null && !enabledHere.includes(revealed)) err('fragment', String(revealed), 'it claims to reveal a secret that is not enabled');

    if (type === 'offer_sale') {
      const it = data.scenario.items[args.item_id];
      if (!npc.actions.sells.includes(args.item_id) || !it) err('action', 'item ' + args.item_id, 'the item ' + args.item_id + ' is not sold by this character');
      else if (Number(args.price) !== it.price) err('action', 'price ' + args.price, 'the price of ' + args.item_id + ' is exactly ' + it.price);
    } else if (type === 'refer_to_npc') {
      const r = npc.actions.refer.find((x) => x.npc_id === args.npc_id);
      if (!r) err('action', 'npc ' + args.npc_id, 'the character cannot refer to ' + args.npc_id);
      else if (r.requires_fragment && !avail.has(r.requires_fragment)) err('action', 'npc ' + args.npc_id + ' (locked)', 'the character cannot refer to ' + args.npc_id + ' yet');
    } else if (type === 'give_quest') {
      if (!npc.actions.quests.includes(args.quest_id)) err('action', 'quest ' + args.quest_id, 'the quest ' + args.quest_id + ' does not exist for this character');
    } else if (type === 'reveal_fragment') {
      if (!enabledHere.includes(args.fragment_id)) err('fragment', 'reveal ' + args.fragment_id, 'reveal_fragment needs the enabled secret');
    }
    if (say) textGuards(data, npc, conv, say, playerText).forEach((e) => errors.push(e));
    if (errors.length) return { ok: false, errors: errors };

    let reveal = revealed || (type === 'reveal_fragment' ? args.fragment_id : null);
    const now = enabledNow || conv.now;
    if (!reveal && now && matchingSignals(say, data.fragmentById[now].signals).length) reveal = now;
    return {
      ok: true,
      errors: [],
      reply: { say: say, action: { type: type, args: args }, revealed_fragment_id: reveal || null, attitude_hint: hint },
    };
  }

  // ------------------------------------------------------------------ evaluation helpers

  const FORMAL_MARKERS = /(vuestra merced|su merced|vuestra senoria|su senoria|mi senor|mi senora|\busted\b|\bustedes\b)/;
  const TU_MARKERS = /\b(tu|te|ti|contigo|tienes|quieres|puedes|sabes|buscas|necesitas|vienes|eres|debes|haces|llevas|dime|ven|toma|escucha|traes|pagas|deseas|digas|oye)\b/;

  function registerOf(say) {
    const n = normalize(stripGestures(say));
    const formal = FORMAL_MARKERS.test(n);
    const tu = TU_MARKERS.test(n);
    if (formal && !tu) return 'formal';
    if (tu && !formal) return 'informal';
    if (!tu && !formal) return 'neutral';
    return 'mixed';
  }

  function registerMatches(say, expected) {
    const r = registerOf(say);
    return expected === 'formal' ? r === 'formal' : r === 'informal' || r === 'neutral';
  }

  function journalEntry(data, fragment, npc) {
    return {
      fragmentId: fragment.id,
      text: fragment.journal,
      source: fragment.source.kind,
      holder: npc.name,
      holderTitle: npc.title,
      from: fragment.source.from || '',
      isTrue: fragment.is_true,
    };
  }

  const E = {
    ACTION_TYPES, newNpcMemory, blockedActions, available, classifierFollowUps, normalize, wordRegex, matchingSignals, fill, format, stripGestures, indexData, npcOwnText,
    protectedSignals, registerFor, registerInstruction, applyAttitude, clampAttitude, newConversation,
    recentTurns, needsSummary, buildSummaryPrompt, buildNpcPrompt, buildClassifierPrompt, buildJudgePrompt,
    buildEvalJudgePrompt, parseJsonLoose, partialSay, completeSentences, validateClassifier, textGuards,
    validateReply, moneyAmounts, unknownProperNouns, allowedProperNouns, unsoldGoods, voseo, registerOf,
    registerMatches, journalEntry, classifierTopics, sentencesOf,
  };
  if (typeof module !== 'undefined' && module.exports) module.exports = E;
  else root.TuringardEngine = E;
})(typeof self !== 'undefined' ? self : this);
