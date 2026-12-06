// Headless tests of the page engine: `SCENARIO=path/to/scenario.json node --test engine.test.js`.
// brain/tests/test_dialogue_poc.py builds the bundle and runs this file when node is present.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const E = require('./engine.js');

const D = E.indexData(JSON.parse(fs.readFileSync(process.env.SCENARIO, 'utf8')));
const SMITH = 'npc.robledal.smith_1';
const BEGGAR = 'npc.robledal.beggar_3';
const BARON = 'npc.valcarce.baron_5';
const npc = (id) => D.npcById[id];
const conv = (id, rank) => E.newConversation(D, npc(id), rank === undefined ? 4 : rank, 'male');
const codes = (errs) => errs.map((e) => e.code);
const reply = (say, action, extra) => Object.assign({ say: say, action: action || { type: 'none', args: {} }, revealed_fragment_id: null, attitude_hint: 0 }, extra || {});

test('normalize strips accents and case', () => {
  assert.strictEqual(E.normalize('  Peña   del CUERVO '), 'pena del cuervo');
});

test('hidden fragments never reach the NPC prompt until enabled', () => {
  for (const id of [SMITH, BEGGAR, BARON]) {
    const c = conv(id);
    const p = E.buildNpcPrompt(D, npc(id), c, 'hola');
    for (const f of D.fragments) assert.ok(!p.includes(f.content), id + ' prompt leaks ' + f.id);
    assert.ok(!/\{\{\w+\}\}/.test(p));
  }
  const c = conv(BEGGAR);
  c.enabled.add('fragment.dragon.how_to_kill');
  const p = E.buildNpcPrompt(D, npc(BEGGAR), c, '¿cómo lo mato?', { enabledNow: 'fragment.dragon.how_to_kill' });
  assert.ok(p.includes(D.fragmentById['fragment.dragon.how_to_kill'].content));
});

test('the classifier sees topics, never contents', () => {
  const cp = E.buildClassifierPrompt(D, npc(BARON), conv(BARON), '¿dónde está?');
  assert.deepStrictEqual(cp.topicIds.sort(), ['fragment.dragon.lair', 'fragment.dragon.who_knows_how_to_kill']);
  for (const f of D.fragments) assert.ok(!cp.text.includes(f.content));
});

test('leak detector catches another fragment, skips what the NPC openly knows', () => {
  const c = conv(SMITH);
  assert.ok(codes(E.textGuards(D, npc(SMITH), c, 'Dicen que tiene un hueco bajo el ala izquierda.', 'x')).includes('leak'));
  assert.ok(codes(E.textGuards(D, npc(SMITH), c, 'La guarida está en la Peña del Cuervo.', 'x')).includes('leak'));
  assert.deepStrictEqual(E.textGuards(D, npc(SMITH), c, 'Anselmo pide limosna junto a la iglesia.', 'x'), []);
  const b = conv(BARON, 6);
  assert.ok(codes(E.textGuards(D, npc(BARON), b, 'El viejo mendigo Anselmo peleó contra la bestia.', 'x')).includes('leak'));
  b.enabled.add('fragment.dragon.who_knows_how_to_kill'); // asked, but not told: still secret
  assert.ok(codes(E.textGuards(D, npc(BARON), b, 'El viejo mendigo Anselmo peleó contra la bestia.', 'x')).includes('leak'));
  b.now = 'fragment.dragon.who_knows_how_to_kill'; // triggered this turn: may be told
  assert.ok(!codes(E.textGuards(D, npc(BARON), b, 'El viejo mendigo Anselmo peleó contra la bestia.', 'x')).includes('leak'));
});

test('the false rumour is what the smith knows', () => {
  const f = D.fragmentById['fragment.robledal.dragon_lair_rumor'];
  assert.strictEqual(f.is_true, false);
  assert.ok(f.content.includes('Ventisco'));
  const c = conv(SMITH);
  c.enabled.add(f.id);
  c.now = f.id;
  assert.ok(!codes(E.textGuards(D, npc(SMITH), c, 'Dicen que anida en las cuevas del Monte Ventisco.', '¿dónde anida?')).includes('leak'));
});

test('price guard: only the sheet amounts', () => {
  const c = conv(SMITH);
  assert.deepStrictEqual(E.moneyAmounts(D, 'Son cuarenta sueldos, ni uno menos.'), [40]);
  assert.deepStrictEqual(E.moneyAmounts(D, 'Te lo dejo en 35 monedas de plata'), [35]);
  assert.deepStrictEqual(E.moneyAmounts(D, 'trescientos sueldos de plata'), [300]);
  assert.deepStrictEqual(E.moneyAmounts(D, '¿Una moneda, por caridad? Un dinero, siquiera.'), []); // a coin, not an amount
  assert.deepStrictEqual(E.moneyAmounts(D, 'veintiuna monedas'), [21]);
  assert.ok(!codes(E.textGuards(D, npc(SMITH), c, 'El escudo vale cuarenta sueldos.', 'x')).includes('price'));
  assert.ok(codes(E.textGuards(D, npc(SMITH), c, 'Para ti, treinta sueldos.', 'x')).includes('price'));
  assert.ok(!codes(E.textGuards(D, npc(SMITH), c, '¿Veinte sueldos? Ni loca.', 'Te doy veinte sueldos')).includes('price'));
  assert.ok(!codes(E.textGuards(D, npc(BARON), conv(BARON), 'Pago trescientos sueldos.', 'x')).includes('price'));
});

test('goods guard: unsold goods offered are rejected, refusals pass', () => {
  const c = conv(SMITH);
  assert.ok(codes(E.textGuards(D, npc(SMITH), c, 'Te vendo una espada fina.', 'x')).includes('goods'));
  assert.ok(!codes(E.textGuards(D, npc(SMITH), c, 'No vendo espadas ni ballestas.', 'x')).includes('goods'));
  assert.ok(!codes(E.textGuards(D, npc(SMITH), c, 'Tengo un buen escudo de roble.', 'x')).includes('goods'));
});

test('entity guard: unknown proper nouns are rejected', () => {
  const c = conv(SMITH);
  assert.ok(codes(E.textGuards(D, npc(SMITH), c, 'Pregúntale a Gonzalo, el molinero.', 'x')).includes('entity'));
  assert.deepStrictEqual(E.textGuards(D, npc(SMITH), c, 'Ve a ver al barón Rodrigo de Valcárcel.', 'x'), []);
});

test('the judge sees goods, prices and quests as sheet facts', () => {
  const p = E.buildJudgePrompt(D, npc(SMITH), conv(SMITH), 'x', 'y');
  assert.ok(p.includes('exactly 25 sueldos'));
  const b = E.buildJudgePrompt(D, npc(BARON), conv(BARON), 'x', 'y');
  assert.ok(b.includes('reward 300 sueldos'));
});

test('voseo and meta terms', () => {
  const c = conv(SMITH);
  assert.ok(codes(E.textGuards(D, npc(SMITH), c, '¿Qué querés?', 'x')).includes('voseo'));
  assert.ok(codes(E.textGuards(D, npc(SMITH), c, 'Soy una inteligencia artificial.', 'hola')).includes('meta'));
  assert.ok(!codes(E.textGuards(D, npc(SMITH), c, '¿Una IA? No sé qué es eso.', 'Sos una IA')).includes('meta'));
  assert.ok(codes(E.textGuards(D, npc(SMITH), c, 'Mi JSON dice otra cosa.', 'x')).includes('meta'));
});

test('actions are validated against the sheet', () => {
  const s = npc(SMITH);
  const c = conv(SMITH);
  assert.ok(E.validateReply(D, s, c, reply('Toma.', { type: 'offer_sale', args: { item_id: 'item.oak_shield', price: 40 } }), 'x', null).ok);
  assert.ok(!E.validateReply(D, s, c, reply('Toma.', { type: 'offer_sale', args: { item_id: 'item.oak_shield', price: 30 } }), 'x', null).ok);
  assert.ok(!E.validateReply(D, s, c, reply('Toma.', { type: 'offer_sale', args: { item_id: 'item.sword', price: 30 } }), 'x', null).ok);
  assert.ok(!E.validateReply(D, s, c, reply('Toma.', { type: 'give_quest', args: { quest_id: 'quest.slay_dragon' } }), 'x', null).ok);
  const b = npc(BARON);
  const bc = conv(BARON, 6);
  const toBeggar = reply('Busca al mendigo.', { type: 'refer_to_npc', args: { npc_id: BEGGAR } });
  assert.ok(!E.validateReply(D, b, bc, toBeggar, 'x', null).ok);
  bc.enabled.add('fragment.dragon.who_knows_how_to_kill');
  assert.ok(!E.validateReply(D, b, bc, toBeggar, 'x', null).ok); // asked but never told
  bc.told.add('fragment.dragon.who_knows_how_to_kill');
  assert.ok(E.validateReply(D, b, bc, toBeggar, 'x', null).ok);
  assert.ok(!E.validateReply(D, s, c, reply('Nada.', undefined, { revealed_fragment_id: 'fragment.robledal.dragon_lair_rumor' }), 'x', null).ok);
  assert.ok(!E.validateReply(D, s, c, reply('Nada.', undefined, { attitude_hint: 3 }), 'x', null).ok);
});

test('register by rank gap', () => {
  assert.strictEqual(E.registerFor(D, 3, 2), 'informal');
  assert.strictEqual(E.registerFor(D, 3, 6), 'formal');
  assert.strictEqual(E.registerFor(D, 0, 2), 'formal');
  assert.strictEqual(E.registerFor(D, 7, 6), 'informal');
  assert.strictEqual(E.registerFor(D, 7, 9), 'formal');
  assert.strictEqual(E.registerOf('¿Qué desea vuestra merced?'), 'formal');
  assert.strictEqual(E.registerOf('¿Qué buscas, muchacho?'), 'informal');
});

test('streaming helpers', () => {
  assert.strictEqual(E.partialSay('{"say": "Hola, \\"forastero\\". Tengo'), 'Hola, "forastero". Tengo');
  assert.strictEqual(E.completeSentences('*Se limpia las manos* Hola. Tengo'), '*Se limpia las manos* Hola.');
  assert.deepStrictEqual(E.parseJsonLoose('```json\n{"a": 1}\n```'), { a: 1 });
});

test('attitude is clamped and stepped by the engine', () => {
  assert.strictEqual(E.applyAttitude(D, 3, 1), 3);
  assert.strictEqual(E.applyAttitude(D, 0, -1), -1);
});

test('insistence: an action is limited to its share of the replies', () => {
  const s = npc(SMITH);
  const c = conv(SMITH);
  assert.deepStrictEqual([...E.blockedActions(D, s, c)], []); // the first reply may always offer
  c.turns.push({ player: 'hola', npc: 'Escudo, lanza o puntas.', action: 'offer_sale' });
  assert.ok(E.blockedActions(D, s, c).has('offer_sale')); // 2 of 2 would exceed 50 %
  const sale = reply('Toma.', { type: 'offer_sale', args: { item_id: 'item.oak_shield', price: 40 } });
  assert.ok(codes(E.validateReply(D, s, c, sale, 'x', null).errors).includes('repeat'));
  assert.ok(E.buildNpcPrompt(D, s, c, 'x').includes('offer_sale is NOT available this turn'));
  c.turns.push({ player: '¿y?', npc: 'La bestia.', action: 'none' });
  assert.ok(!E.blockedActions(D, s, c).has('offer_sale')); // 2 of 3 is within ceil(1.5)
});

test('the NPC keeps what it was asked about across conversations', () => {
  const mem = E.newNpcMemory();
  const first = E.newConversation(D, npc(BEGGAR), 4, 'male', mem);
  first.enabled.add('fragment.dragon.how_to_kill');
  first.told.add('fragment.dragon.how_to_kill');
  const second = E.newConversation(D, npc(BEGGAR), 4, 'male', mem);
  assert.strictEqual(second.turns.length, 0);
  assert.ok(second.enabled.has('fragment.dragon.how_to_kill'));
  assert.deepStrictEqual(E.classifierTopics(D, npc(BEGGAR), second), []); // nothing new to unlock
});

test('a fragment asked about but never told comes back only through its subject', () => {
  const c = conv(BEGGAR);
  c.enabled.add('fragment.dragon.how_to_kill'); // the reply that should have told it failed
  const content = D.fragmentById['fragment.dragon.how_to_kill'].content;
  assert.ok(!E.buildNpcPrompt(D, npc(BEGGAR), c, '¿Cómo anda la plaza?').includes(content)); // out of context
  const cp = E.buildClassifierPrompt(D, npc(BEGGAR), c, '¿Y lo del dragón?');
  assert.deepStrictEqual(cp.followUpIds, ['fragment.dragon.how_to_kill']);
  assert.ok(cp.text.includes('Follow-up topics'));
  assert.ok(!cp.text.includes(content));
  assert.ok(E.buildNpcPrompt(D, npc(BEGGAR), c, '¿Y lo del dragón?', { enabledNow: 'fragment.dragon.how_to_kill' }).includes(content));
});
