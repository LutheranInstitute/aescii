// SPDX-License-Identifier: MIT
// node --test js/test.mjs · shared vectors + seeded property tests for the JS reference.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import * as A from './aescii.mjs';

const V = {};
for (const n of ['text', 'bytes', 'names', 'log', 'document'])
  V[n] = JSON.parse(readFileSync(new URL(`../vectors/${n}.json`, import.meta.url), 'utf8'));

let cases = 0;
const hex = (h) => Uint8Array.from(h.match(/../g) || [], (x) => parseInt(x, 16));
const toHex = (b) => Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
const genStr = (c, key) => c.gen ? (c.gen.prefix || '') + c.gen.repeat.repeat(c.gen.count) + (c.gen.suffix || '') : c[key];
const genBytes = (c) => {
  if (!c.gen) return hex(c.hex);
  const unit = hex(c.gen.repeat_hex);
  const out = new Uint8Array(unit.length * c.gen.count);
  for (let i = 0; i < out.length; i += unit.length) out.set(unit, i);
  return out;
};

function rejects(fn, c) {
  cases++;
  let err;
  try { fn(); } catch (e) { err = e; }
  assert.ok(err instanceof A.AesciiError, `expected ${c.error}, got ${err}`);
  assert.equal(err.code, c.error, err.message);
  for (const k of ['position', 'line', 'col']) if (k in c) assert.equal(err[k], c[k], `${k}: ${err.message}`);
  assert.ok(!err.message.includes('\u202e'), 'messages never echo raw bidi controls');
}

// mulberry32: small seeded PRNG so runs are reproducible
function rng(seed) {
  return () => {
    seed |= 0; seed = (seed + 0x6D2B79F5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

test('vectors · Layer 0 text', () => {
  for (const s of V.text.valid) { cases++; A.checkText(s); }
  for (const c of V.text.invalid) rejects(() => A.checkText(c.text), c);
  for (const c of V.text.canonicalize) {
    if (c.error) rejects(() => A.canonicalize(hex(c.hex)), c);
    else { cases++; assert.equal(toHex(A.canonicalize(hex(c.hex))), c.out_hex); }
  }
});

test('vectors · Layer 1 bytes', () => {
  for (const c of V.bytes.valid) {
    cases++;
    const data = hex(c.hex);
    const wrap = c.wrap ?? null;
    assert.equal(A.encodeBytes(data, { wrap }), c.text, c.name);
    assert.deepEqual(A.decodeBytes(c.text, { wrapped: wrap !== null }), data);
  }
  for (const c of V.bytes.decode_valid) { cases++; assert.equal(toHex(A.decodeBytes(c.text, { wrapped: c.wrapped })), c.hex, c.name); }
  for (const c of V.bytes.invalid_decode) rejects(() => A.decodeBytes(genStr(c, 'text'), { wrapped: c.wrapped }), c);
  for (const c of V.bytes.invalid_encode) rejects(() => A.encodeBytes(genBytes(c), { wrap: c.wrap ?? null }), c);
});

test('vectors · Layer 2 names', () => {
  for (const c of V.names.valid) {
    for (const p of ['github', 'hf', null]) {
      cases++;
      if (p === null || c.profiles.includes(p)) {
        assert.equal(A.encodeName(c.name, { profile: p }), c.slug, `${c.name} ${p}`);
        assert.equal(A.decodeName(c.slug, { profile: p }), c.name);
      } else {
        assert.throws(() => A.encodeName(c.name, { profile: p }), A.AesciiError);
        assert.throws(() => A.decodeName(c.slug, { profile: p }), A.AesciiError);
      }
    }
  }
  for (const c of V.names.invalid_encode) rejects(() => A.encodeName(genStr(c, 'name'), { profile: c.profile }), c);
  for (const c of V.names.invalid_decode) rejects(() => A.decodeName(genStr(c, 'slug'), { profile: c.profile }), c);
  for (const c of V.names.decode_valid) {
    cases++;
    assert.equal(A.decodeName(c.slug, { profile: c.profile }), c.name);
    assert.equal(A.encodeName(c.name, { profile: c.profile }), c.slug);
  }
});

test('vectors · Layer 3 logs', () => {
  for (const c of V.log.valid) {
    cases++;
    const r = A.verify(c.log);
    assert.deepEqual(A.verify(A.utf8(c.log)), r);
    for (const [k, v] of Object.entries(c.report)) assert.equal(r[k], v, `${c.name} ${k}`);
  }
  for (const c of V.log.invalid) rejects(() => A.verify(genStr(c, 'log')), c);
});

test('vectors · Layer 4 document', () => {
  for (const sc of V.document.scenarios) {
    cases++;
    const d = new A.Document();
    for (const s of sc.steps) {
      const [op] = s;
      if (op === 'intent') d.intent(s[1]);
      else if (op === 'intent_error') assert.throws(() => d.intent(s[1]), (e) => e.code === s[2]);
      else if (op === 'set') d.set(s[1], s[2]);
      else if (op === 'set_repeat') for (let i = 0; i < s[1]; i++) d.set(`k${i}`, 'v');
      else if (op === 'set_big') d.set(s[1], 'x'.repeat(s[2]));
      else if (op === 'set_number') d.set(s[1], 42);
      else if (op === 'clear') d.clear(s[1]);
      else if (op === 'read') assert.equal(d.read(s[1]), s[2]);
      else if (op === 'commit') {
        const r = d.commit();
        assert.equal(r.status, s[1].status, sc.name);
        if (s[1].code) assert.equal(r.code, s[1].code);
        if (s[1].receipt) assert.equal(r.receipt, s[1].receipt);
      } else if (op === 'undo') {
        if (s[1].error) assert.throws(() => d.undo(), (e) => e.code === s[1].error);
        else assert.equal(d.undo(), s[1].receipt);
      } else assert.fail(op);
    }
    assert.equal(d.receipt(), sc.receipt);
    if (sc.log) assert.equal(d.logText(), sc.log);
    const rep = A.verify(d.logText());
    assert.equal(rep.receipt, d.receipt());
    assert.deepEqual(rep.state, d.state);
  }
});

test('property · sha256 matches node:crypto', () => {
  const r = rng(256);
  for (let i = 0; i < 500; i++) {
    const b = new Uint8Array(Math.floor(r() * 300));
    for (let k = 0; k < b.length; k++) b[k] = Math.floor(r() * 256);
    assert.equal(A.sha256Hex(b), createHash('sha256').update(b).digest('hex'));
  }
});

test('property · bytes round-trip (3000 random)', () => {
  const r = rng(1963);
  for (let i = 0; i < 3000; i++) {
    const b = new Uint8Array(Math.floor(r() * 300));
    for (let k = 0; k < b.length; k++) b[k] = Math.floor(r() * 256);
    const wrap = [null, 1, 7, 64][Math.floor(r() * 4)];
    const t = A.encodeBytes(b, { wrap });
    assert.deepEqual(A.decodeBytes(t, { wrapped: wrap !== null }), b);
    if (wrap) assert.deepEqual(A.decodeBytes(t.replaceAll('\n', '\r\n'), { wrapped: true }), b);
  }
});

test('property · names exhaustive up to length 5 over aAeE.æÆx', () => {
  const alpha = [...'aAeE.æÆx'];
  const seen = new Map();
  let accepted = 0;
  const walk = (prefix, depth) => {
    if (prefix) {
      let slug = null;
      try { slug = A.encodeName(prefix, { profile: null }); } catch (e) { assert.equal(e.code, 'E_NAME_RESERVED_SEQ'); }
      if (slug !== null) {
        accepted++;
        assert.equal(A.decodeName(slug, { profile: null }), prefix);
        assert.ok(!seen.has(slug), `collision ${prefix} ${seen.get(slug)}`);
        seen.set(slug, prefix);
      }
    }
    if (depth) for (const c of alpha) walk(prefix + c, depth - 1);
  };
  walk('', 5);
  assert.ok(accepted > 20000);
});

test('property · names random round-trip (9000 random)', () => {
  const r = rng(2027);
  const alpha = [...'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-æÆaeAE'];
  let ok = 0;
  for (let i = 0; i < 9000; i++) {
    let name = '';
    const n = 1 + Math.floor(r() * 60);
    for (let k = 0; k < n; k++) name += alpha[Math.floor(r() * alpha.length)];
    for (const p of ['github', 'hf', null]) {
      let slug;
      try { slug = A.encodeName(name, { profile: p }); } catch { continue; }
      ok++;
      assert.equal(A.decodeName(slug, { profile: p }), name);
      assert.ok(/^[\x20-\x7e]+$/.test(slug));
    }
  }
  assert.ok(ok > 3000);
});

test('property · random sessions verify and tampering is caught', () => {
  const r = rng(128);
  const pick = (a) => a[Math.floor(r() * a.length)];
  const keys = ['title', 'body', 'a', 'b.c', 'x-1'];
  const values = ['scoræ', '', 'línea\nnueva', 'comillas "y" \\', '⠁⠂', 'bad\u202e', 'e\u0301'];
  for (let i = 0; i < 300; i++) {
    const d = new A.Document();
    d.intent('objetivo');
    const steps = 1 + Math.floor(r() * 25);
    for (let k = 0; k < steps; k++) {
      const a = r();
      if (a < 0.5) d.set(pick(keys), pick(values));
      else if (a < 0.65) d.clear(pick(keys));
      else if (a < 0.9) d.commit();
      else { try { d.undo(); } catch (e) { assert.ok(['E_LOG_NOTHING_TO_UNDO', 'E_LOG_STATE'].includes(e.code)); } }
    }
    d.commit();
    const log = d.logText();
    const rep = A.verify(log);
    assert.equal(rep.receipt, d.receipt());
    const lines = log.split('\n');
    const idx = lines.map((l, j) => l.startsWith('RECEIPT ') ? j : -1).filter((j) => j >= 0);
    if (idx.length) {
      const j = pick(idx);
      const bad = lines.slice();
      bad[j] = bad[j].slice(0, -1) + (bad[j].endsWith('0') ? '1' : '0');
      assert.throws(() => A.verify(bad.join('\n')), (e) => e.code === 'E_LOG_RECEIPT_MISMATCH' && e.line === j + 1);
    }
  }
});

test('property · mutated logs never crash (3000 random)', () => {
  const r = rng(1024);
  const d = new A.Document();
  d.intent('x'); d.set('title', 'scoræ'); d.commit(); d.undo();
  const base = [...d.logText()];
  const alpha = ['"', '\\', ' ', '\n', '#', 'a', '\u202e', '\r', '\t', 'RECEIPT', 'COMMIT host', 'æ'];
  for (let i = 0; i < 3000; i++) {
    const s = base.slice();
    const m = 1 + Math.floor(r() * 4);
    for (let k = 0; k < m; k++) {
      const at = Math.floor(r() * (s.length + 1));
      if (r() < 0.5 && s.length) s.splice(Math.min(at, s.length - 1), 1);
      else s.splice(at, 0, alpha[Math.floor(r() * alpha.length)]);
    }
    try { A.verify(s.join('')); } catch (e) { assert.ok(e instanceof A.AesciiError, String(e)); }
  }
});

test('summary', () => {
  console.log(`[vectors] js ran ${cases} vector cases`);
});
