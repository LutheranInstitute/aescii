// SPDX-License-Identifier: MIT
// «æscii» 0.1 · JavaScript reference. No dependencies; runs in browsers and Node.
// Mirrors aescii/ (Python). Error codes and positions are identical; messages may differ.
//
// Layer 0 checkText, canonicalize · Layer 1 encodeBytes, decodeBytes
// Layer 2 encodeName, decodeName, checkProfile · Layer 3 verify · Layer 4 Document
// Document is NOT a security sandbox: isolating agent code is the host's job (SECURITY.md).

export const VERSION = '0.1.0';
export const SPEC_VERSION = '0.1';

export class AesciiError extends Error {
  constructor(code, message, { position, line, col } = {}) {
    let where = '';
    if (line !== undefined) where = `line ${line}` + (col !== undefined ? `, col ${col}` : '') + ': ';
    else if (position !== undefined) where = `position ${position}: `;
    super(`${where}${code}: ${message}`);
    this.name = 'AesciiError';
    this.code = code;
    this.detail = message;
    this.position = position;
    this.line = line;
    this.col = col;
  }
}

const hex4 = (o) => 'U+' + o.toString(16).toUpperCase().padStart(4, '0');
const cpOf = (ch) => hex4(ch.codePointAt(0));

// ---------------------------------------------------------------- Layer 0 · Plain
export const MAX_TEXT_BYTES = 16 * 1024 * 1024;
const BIDI = new Set([0x061C, 0x200E, 0x200F, 0x202A, 0x202B, 0x202C, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069]);
const INVISIBLE = new Set([0x180E, 0x200B, 0x2060, 0x2061, 0x2062, 0x2063, 0x2064, 0xFEFF]);

export function classify(o) {
  if (o === 0x0A) return null;
  if (o < 0x20 || (o >= 0x7F && o <= 0x9F)) return 'E_TEXT_CONTROL';
  if (BIDI.has(o)) return 'E_TEXT_BIDI';
  if (INVISIBLE.has(o)) return 'E_TEXT_INVISIBLE';
  if (o === 0x2028 || o === 0x2029) return 'E_TEXT_SEPARATOR';
  if (o >= 0xD800 && o <= 0xDFFF) return 'E_TEXT_SURROGATE';
  return null;
}

const NAMES = {
  E_TEXT_CONTROL: 'control character',
  E_TEXT_BIDI: 'bidirectional control',
  E_TEXT_INVISIBLE: 'invisible character',
  E_TEXT_SEPARATOR: 'line/paragraph separator (only LF ends a line)',
  E_TEXT_SURROGATE: 'lone surrogate',
};

export function checkText(s) {
  if (typeof s !== 'string') throw new AesciiError('E_TYPE', 'text must be a string');
  let line = 1, col = 0;
  for (const ch of s) {
    const o = ch.codePointAt(0);
    if (o === 0x0A) { line++; col = 0; continue; }
    col++;
    const code = classify(o);
    if (code === 'E_TEXT_INVISIBLE' && o === 0xFEFF && line === 1 && col === 1)
      throw new AesciiError('E_TEXT_BOM', 'U+FEFF byte order mark is not allowed', { line: 1, col: 1 });
    if (code) throw new AesciiError(code, `${hex4(o)} is a ${NAMES[code]}`, { line, col });
  }
  if (s.normalize('NFC') !== s) {
    const lines = s.split('\n');
    for (let i = 0; i < lines.length; i++)
      if (lines[i].normalize('NFC') !== lines[i])
        throw new AesciiError('E_TEXT_NOT_NFC', 'text is not in Unicode NFC', { line: i + 1 });
  }
}

// Offset of the first byte of the first ill-formed UTF-8 sequence, or -1 (Unicode Table 3-7).
function utf8ErrorAt(b) {
  let i = 0;
  const n = b.length;
  while (i < n) {
    const c = b[i];
    if (c < 0x80) { i++; continue; }
    let need, lo = 0x80, hi = 0xBF;
    if (c >= 0xC2 && c <= 0xDF) need = 1;
    else if (c >= 0xE0 && c <= 0xEF) { need = 2; if (c === 0xE0) lo = 0xA0; if (c === 0xED) hi = 0x9F; }
    else if (c >= 0xF0 && c <= 0xF4) { need = 3; if (c === 0xF0) lo = 0x90; if (c === 0xF4) hi = 0x8F; }
    else return i;
    const b1 = b[i + 1];
    if (b1 === undefined || b1 < lo || b1 > hi) return i;
    for (let k = 2; k <= need; k++) { const bk = b[i + k]; if (bk === undefined || bk < 0x80 || bk > 0xBF) return i; }
    i += need + 1;
  }
  return -1;
}

export function decodeUtf8(bytes, { maxBytes = MAX_TEXT_BYTES } = {}) {
  if (!(bytes instanceof Uint8Array)) throw new AesciiError('E_TYPE', 'bytes must be a Uint8Array');
  if (bytes.length > maxBytes) throw new AesciiError('E_TOO_LARGE', `${bytes.length} bytes exceeds the ${maxBytes}-byte limit`);
  const at = utf8ErrorAt(bytes);
  if (at >= 0) throw new AesciiError('E_TEXT_UTF8', `invalid UTF-8 at byte ${at}`, { position: at });
  return new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(bytes);
}

const enc = new TextEncoder();
export const utf8 = (s) => enc.encode(s);

export function canonicalize(bytes, opts = {}) {
  let s = decodeUtf8(bytes, opts);
  if (s.startsWith('\uFEFF')) s = s.slice(1);
  s = s.replaceAll('\r\n', '\n');
  const i = s.indexOf('\r');
  if (i >= 0) {
    const before = s.slice(0, i);
    const line = before.split('\n').length;
    const col = [...before.slice(before.lastIndexOf('\n') + 1)].length + 1;
    throw new AesciiError('E_TEXT_CONTROL', 'lone CR (U+000D) without LF', { line, col });
  }
  s = s.normalize('NFC');
  checkText(s);
  return utf8(s);
}

// ---------------------------------------------------------------- Layer 1 · Visible bytes
export const MAX_BYTES = 16 * 1024 * 1024;

export function encodeBytes(data, { wrap = null, maxBytes = MAX_BYTES } = {}) {
  if (!(data instanceof Uint8Array)) throw new AesciiError('E_TYPE', 'data must be a Uint8Array');
  if (data.length > maxBytes) throw new AesciiError('E_TOO_LARGE', `${data.length} bytes exceeds the ${maxBytes}-byte limit`);
  if (wrap !== null && !(Number.isInteger(wrap) && wrap >= 1)) throw new AesciiError('E_WRAP', 'wrap must be a positive integer');
  const parts = [];
  const CHUNK = 8192;
  for (let i = 0; i < data.length; i += CHUNK) {
    const codes = new Array(Math.min(CHUNK, data.length - i));
    for (let k = 0; k < codes.length; k++) codes[k] = 0x2800 + data[i + k];
    parts.push(String.fromCharCode.apply(null, codes));
  }
  const cells = parts.join('');
  if (wrap === null) return cells;
  const lines = [];
  for (let i = 0; i < cells.length; i += wrap) lines.push(cells.slice(i, i + wrap));
  return lines.join('\n');
}

export function decodeBytes(text, { wrapped = false, maxBytes = MAX_BYTES } = {}) {
  if (typeof text !== 'string') throw new AesciiError('E_TYPE', 'text must be a string');
  if (text.length > maxBytes * (wrapped ? 3 : 1)) throw new AesciiError('E_TOO_LARGE', `input longer than the ${maxBytes}-byte limit allows`);
  const out = new Uint8Array(text.length);
  let n = 0, pos = 0;
  for (let i = 0; i < text.length; i++, pos++) {
    const u = text.charCodeAt(i);
    if (u >= 0x2800 && u <= 0x28FF) { out[n++] = u - 0x2800; continue; }
    if (wrapped && u === 0x0A) continue;
    if (wrapped && u === 0x0D && text.charCodeAt(i + 1) === 0x0A) { i++; pos++; continue; }
    const ch = String.fromCodePoint(text.codePointAt(i));
    const extra = wrapped ? ' (wrapped mode ignores only LF and CR+LF)' : '';
    throw new AesciiError('E_BYTES_CHAR', `${cpOf(ch)} is outside U+2800–U+28FF${extra}`, { position: pos });
  }
  if (n > maxBytes) throw new AesciiError('E_TOO_LARGE', `${n} bytes exceeds the ${maxBytes}-byte limit`);
  return out.slice(0, n);
}

// ---------------------------------------------------------------- Layer 2 · Names
export const MAX_NAME_CHARS = 256;
const ASCII_OK = /^[A-Za-z0-9._-]$/;
const isAsciiOk = (ch) => ch.length === 1 && ASCII_OK.test(ch);
const isNameOk = (ch) => isAsciiOk(ch) || ch === '\u00E6' || ch === '\u00C6';

export const PROFILES = Object.freeze({
  github: Object.freeze({ max: 100, edge: '', noRuns: [], reserved: ['.', '..'] }),
  hf: Object.freeze({ max: 96, edge: '-.', noRuns: ['--', '..'], reserved: [] }),
});

function profileOf(name) {
  if (name === null) return null;
  if (!Object.prototype.hasOwnProperty.call(PROFILES, name))
    throw new AesciiError('E_PROFILE_UNKNOWN', `unknown profile ${JSON.stringify(name)}; use github or hf`);
  return PROFILES[name];
}

export function checkProfile(slug, profile) {
  const p = profileOf(profile);
  if (slug === '') throw new AesciiError('E_NAME_EMPTY', 'name is empty');
  let i = 0;
  for (const ch of slug) {
    if (!isAsciiOk(ch)) throw new AesciiError('E_PROFILE_CHAR', `${cpOf(ch)} is not allowed in a ${profile} name`, { position: i });
    i++;
  }
  if (slug.length > p.max) throw new AesciiError('E_PROFILE_LENGTH', `${slug.length} characters; ${profile} allows at most ${p.max}`);
  if (p.reserved.includes(slug)) throw new AesciiError('E_PROFILE_RESERVED', `${JSON.stringify(slug)} is reserved on ${profile}`);
  for (const run of p.noRuns) {
    const j = slug.indexOf(run);
    if (j >= 0) throw new AesciiError('E_PROFILE_RUN', `${JSON.stringify(run)} is not allowed on ${profile}`, { position: j });
  }
  if (p.edge.includes(slug[0])) throw new AesciiError('E_PROFILE_EDGE', `${profile} names cannot start with ${JSON.stringify(slug[0])}`, { position: 0 });
  if (p.edge.includes(slug[slug.length - 1])) throw new AesciiError('E_PROFILE_EDGE', `${profile} names cannot end with ${JSON.stringify(slug[slug.length - 1])}`, { position: slug.length - 1 });
  if (slug.toLowerCase().endsWith('.git')) throw new AesciiError('E_PROFILE_GIT_SUFFIX', `${profile} names cannot end with .git`, { position: slug.length - 4 });
}

function codePoints(s, cap, code, what) {
  // Bounded: more than 2*cap UTF-16 units always means more than cap code points.
  if (s.length > 2 * cap) throw new AesciiError(code, `${what} longer than ${cap} characters`);
  const cps = [...s];
  if (cps.length > cap) throw new AesciiError(code, `${cps.length} characters; ${what} capped at ${cap}`);
  return cps;
}

function checkName(name) {
  if (typeof name !== 'string') throw new AesciiError('E_TYPE', 'name must be a string');
  const cps = codePoints(name, MAX_NAME_CHARS, 'E_NAME_TOO_LONG', 'names are');
  if (cps.length === 0) throw new AesciiError('E_NAME_EMPTY', 'name is empty');
  for (let i = 0; i < cps.length; i++) {
    if (isNameOk(cps[i])) continue;
    const nfc = name.normalize('NFC');
    if ([...nfc].every(isNameOk))
      throw new AesciiError('E_NAME_NOT_NFC', `${cpOf(cps[i])} is only canonically equivalent to an allowed character; write the NFC form ${JSON.stringify(nfc)}`, { position: i });
    throw new AesciiError('E_NAME_CHAR', `${cpOf(cps[i])} is not allowed (only A–Z a–z 0–9 . _ - æ Æ; nothing is transliterated)`, { position: i });
  }
  const m = /[aA]\.[eE]/.exec(name);
  if (m) throw new AesciiError('E_NAME_RESERVED_SEQ', `${JSON.stringify(m[0])} is reserved: it is how a literal ${JSON.stringify(m[0][0] + m[0][2])} is written`, { position: m.index });
}

const isA = (c) => c === 'a' || c === 'A';
const isE = (c) => c === 'e' || c === 'E';

function encodeRaw(name) {
  let out = '';
  for (let i = 0; i < name.length; i++) {
    const ch = name[i];
    if (ch === '\u00E6') out += 'ae';
    else if (ch === '\u00C6') out += 'AE';
    else if (isA(ch) && isE(name[i + 1])) { out += ch + '.' + name[i + 1]; i++; }
    else out += ch;
  }
  return out;
}

export function encodeName(name, { profile = 'github' } = {}) {
  checkName(name);
  profileOf(profile);
  const slug = encodeRaw(name); // name is ASCII + æ/Æ here: one UTF-16 unit per character
  if (profile !== null) checkProfile(slug, profile);
  return slug;
}

export function decodeName(slug, { profile = 'github' } = {}) {
  if (typeof slug !== 'string') throw new AesciiError('E_TYPE', 'slug must be a string');
  if (slug.length > 3 * MAX_NAME_CHARS) throw new AesciiError('E_NAME_TOO_LONG', `${slug.length} characters is longer than any encoded name`);
  if (slug === '') throw new AesciiError('E_NAME_EMPTY', 'name is empty');
  if (profile !== null) checkProfile(slug, profile);
  else {
    let i = 0;
    for (const ch of slug) {
      if (!isAsciiOk(ch)) throw new AesciiError('E_PROFILE_CHAR', `${cpOf(ch)} cannot appear in an encoded name`, { position: i });
      i++;
    }
  }
  let out = '';
  for (let i = 0; i < slug.length;) {
    const ch = slug[i];
    if (isA(ch) && slug[i + 1] === '.' && isE(slug[i + 2])) { out += ch + slug[i + 2]; i += 3; continue; }
    if (isA(ch) && isE(slug[i + 1])) {
      const pair = ch + slug[i + 1];
      if (pair === 'ae') out += '\u00E6';
      else if (pair === 'AE') out += '\u00C6';
      else throw new AesciiError('E_NAME_MIXED_PAIR', `${JSON.stringify(pair)} is never produced by the encoder; write ${JSON.stringify(pair[0] + '.' + pair[1])} for the letters or 'ae'/'AE' for æ/Æ`, { position: i });
      i += 2; continue;
    }
    out += ch; i++;
  }
  if (out.length > MAX_NAME_CHARS) throw new AesciiError('E_NAME_TOO_LONG', `decoded name has ${out.length} characters`);
  if (encodeRaw(out) !== slug) throw new AesciiError('E_NAME_NONCANONICAL', 'slug is not the encoding of any name');
  return out;
}

// ---------------------------------------------------------------- SHA-256 (FIPS 180-4), sync, no deps
const K = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2]);

export function sha256Hex(bytes) {
  const len = bytes.length;
  const total = ((len + 9 + 63) >> 6) << 6;
  const m = new Uint8Array(total);
  m.set(bytes);
  m[len] = 0x80;
  const dv = new DataView(m.buffer);
  dv.setUint32(total - 8, Math.floor(len / 0x20000000));
  dv.setUint32(total - 4, (len << 3) >>> 0);
  const H = new Uint32Array([0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]);
  const W = new Uint32Array(64);
  for (let off = 0; off < total; off += 64) {
    for (let t = 0; t < 16; t++) W[t] = dv.getUint32(off + 4 * t);
    for (let t = 16; t < 64; t++) {
      const x = W[t - 15], y = W[t - 2];
      const s0 = ((x >>> 7) | (x << 25)) ^ ((x >>> 18) | (x << 14)) ^ (x >>> 3);
      const s1 = ((y >>> 17) | (y << 15)) ^ ((y >>> 19) | (y << 13)) ^ (y >>> 10);
      W[t] = (W[t - 16] + s0 + W[t - 7] + s1) >>> 0;
    }
    let a = H[0], b = H[1], c = H[2], d = H[3], e = H[4], f = H[5], g = H[6], h = H[7];
    for (let t = 0; t < 64; t++) {
      const S1 = ((e >>> 6) | (e << 26)) ^ ((e >>> 11) | (e << 21)) ^ ((e >>> 25) | (e << 7));
      const t1 = (h + S1 + ((e & f) ^ (~e & g)) + K[t] + W[t]) >>> 0;
      const S0 = ((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10));
      const t2 = (S0 + ((a & b) ^ (a & c) ^ (b & c))) >>> 0;
      h = g; g = f; f = e; e = (d + t1) >>> 0; d = c; c = b; b = a; a = (t1 + t2) >>> 0;
    }
    H[0] += a; H[1] += b; H[2] += c; H[3] += d; H[4] += e; H[5] += f; H[6] += g; H[7] += h;
  }
  return Array.from(H, (w) => w.toString(16).padStart(8, '0')).join('');
}

// ---------------------------------------------------------------- Layer 3 + 4 · document model
export const DOC_HEADER = '\u00E6scii-doc 0.1\n';
export const LOG_HEADER = '\u00E6scii-log 0.1';
export const MAX_KEYS = 1024;
export const MAX_VALUE_BYTES = 64 * 1024;
export const MAX_DOC_BYTES = 1024 * 1024;
export const MAX_OPS_PER_COMMIT = 1024;
export const MAX_REASON_CHARS = 200;
const KEY = /^[a-z0-9][a-z0-9._-]{0,63}$/;
const ROLE = /^(human|agent|host)(?::[A-Za-z0-9._-]{1,64})?$/;

export function checkKey(key) {
  if (typeof key !== 'string' || !KEY.test(key)) throw new AesciiError('E_DOC_KEY', 'key must match [a-z0-9][a-z0-9._-]{0,63}');
  return key;
}
export function checkValue(value) {
  if (typeof value !== 'string') throw new AesciiError('E_TYPE', 'value must be a string');
  if (value.length > MAX_VALUE_BYTES || utf8(value).length > MAX_VALUE_BYTES)
    throw new AesciiError('E_DOC_VALUE_SIZE', `value exceeds ${MAX_VALUE_BYTES} UTF-8 bytes`);
  checkText(value);
  return value;
}
export function checkRole(role) {
  if (typeof role !== 'string' || !ROLE.test(role)) throw new AesciiError('E_LOG_ROLE', 'role must be human, agent or host, optionally :id ([A-Za-z0-9._-]{1,64})');
  return role;
}
export const roleKind = (role) => role.split(':', 1)[0];

export const literal = (v) => '"' + v.replaceAll('\\', '\\\\').replaceAll('"', '\\"').replaceAll('\n', '\\n') + '"';

export function parseLiteral(s, i) {
  if (s[i] !== '"') throw new AesciiError('E_LOG_SYNTAX', 'expected a literal starting with "');
  let out = '';
  let j = i + 1;
  while (j < s.length) {
    let k = j;
    while (k < s.length && s[k] !== '"' && s[k] !== '\\') k++;
    out += s.slice(j, k);
    if (k >= s.length) break;
    if (s[k] === '"') return [out, k + 1];
    if (k + 1 >= s.length) break;
    const e = s[k + 1];
    if (e === '\\') out += '\\';
    else if (e === '"') out += '"';
    else if (e === 'n') out += '\n';
    else throw new AesciiError('E_LOG_ESCAPE', `unknown escape \\${cpOf(String.fromCodePoint(s.codePointAt(k + 1)))}; only \\\\ \\" \\n exist`);
    j = k + 2;
  }
  throw new AesciiError('E_LOG_SYNTAX', 'unterminated literal');
}

export function visible(s, limit = MAX_REASON_CHARS) {
  let cps = [];
  for (const ch of String(s)) {
    const o = ch.codePointAt(0);
    if (o === 0x0A || classify(o)) for (const c of hex4(o)) cps.push(c);
    else cps.push(ch);
  }
  if (cps.length > limit) cps = cps.slice(0, limit - 1).concat(['\u2026']);
  return cps.join('').normalize('NFC');
}

export function canonicalBytes(state) {
  let s = DOC_HEADER;
  for (const k of Object.keys(state).sort()) s += k + ' ' + literal(state[k]) + '\n';
  return utf8(s);
}
export const receipt = (state) => sha256Hex(canonicalBytes(state));

const own = (o, k) => Object.prototype.hasOwnProperty.call(o, k);

export function applyOps(state, ops) {
  if (!ops.length) throw new AesciiError('E_DOC_EMPTY_COMMIT', 'nothing to commit');
  if (ops.length > MAX_OPS_PER_COMMIT) throw new AesciiError('E_DOC_TOO_MANY_OPS', `more than ${MAX_OPS_PER_COMMIT} proposals in one commit`);
  const next = Object.assign(Object.create(null), state);
  const undo = [];
  ops.forEach((op, idx) => {
    try {
      const key = checkKey(op[1]);
      if (op[0] === 'set') {
        const value = checkValue(op[2]);
        undo.push([key, own(next, key) ? next[key] : null]);
        next[key] = value;
      } else if (op[0] === 'clear') {
        if (!own(next, key)) throw new AesciiError('E_DOC_CLEAR_MISSING', `clear of ${JSON.stringify(key)}, which does not exist`);
        undo.push([key, next[key]]);
        delete next[key];
      } else throw new AesciiError('E_DOC_OP', 'unknown operation');
    } catch (e) {
      if (!(e instanceof AesciiError)) throw e;
      const err = new AesciiError(e.code, `proposal ${idx + 1}: ${e.detail}`);
      err.proposal = idx + 1;
      throw err;
    }
  });
  if (Object.keys(next).length > MAX_KEYS) throw new AesciiError('E_DOC_TOO_MANY_KEYS', `more than ${MAX_KEYS} keys`);
  const size = canonicalBytes(next).length;
  if (size > MAX_DOC_BYTES) throw new AesciiError('E_DOC_TOO_LARGE', `canonical document would be ${size} bytes (limit ${MAX_DOC_BYTES})`);
  undo.reverse();
  return [next, undo];
}

export function revert(state, undo) {
  const next = Object.assign(Object.create(null), state);
  for (const [key, old] of undo) { if (old === null) delete next[key]; else next[key] = old; }
  return next;
}

export class Document {
  #state = Object.create(null);
  #staged = [];
  #overflow = false;
  #undo = [];
  #hasIntent = false;
  #host;
  #log = [LOG_HEADER];

  constructor({ host = 'host' } = {}) {
    this.#host = checkRole(host);
    if (roleKind(host) !== 'host') throw new AesciiError('E_LOG_ROLE', 'host role must be host[:id]');
  }
  get state() { return Object.assign({}, this.#state); }
  get pending() { return this.#staged.length; }
  receipt() { return receipt(this.#state); }
  logText() { return this.#log.join('\n') + '\n'; }

  intent(text, { who = 'human' } = {}) {
    checkRole(who);
    if (roleKind(who) !== 'human') throw new AesciiError('E_LOG_ROLE_VERB', 'only the human role may state an INTENT');
    if (this.#staged.length) throw new AesciiError('E_LOG_STATE', 'INTENT while proposals are pending; commit or hold first');
    checkValue(text);
    if (text === '') throw new AesciiError('E_LOG_EMPTY_INTENT', 'an INTENT must state a goal');
    this.#hasIntent = true;
    this.#log.push(`INTENT ${who} ${literal(text)}`);
  }
  undo({ who = 'human' } = {}) {
    checkRole(who);
    if (roleKind(who) !== 'human') throw new AesciiError('E_LOG_ROLE_VERB', 'only the human role may UNDO');
    if (this.#staged.length) throw new AesciiError('E_LOG_STATE', 'UNDO while proposals are pending; commit or hold first');
    if (!this.#undo.length) throw new AesciiError('E_LOG_NOTHING_TO_UNDO', 'there is no commit to undo');
    this.#state = revert(this.#state, this.#undo.pop());
    const r = receipt(this.#state);
    this.#log.push(`UNDO ${who}`, `RECEIPT ${this.#host} ${r}`);
    return r;
  }
  read(key) {
    let view = own(this.#state, key) ? this.#state[key] : null;
    for (const op of this.#staged) if (op[1] === key) view = op[0] === 'set' ? op[2] : null;
    return view;
  }
  set(key, value) { this.#stage(['set', key, value]); }
  clear(key) { this.#stage(['clear', key]); }
  #stage(op) {
    if (this.#staged.length >= MAX_OPS_PER_COMMIT) { this.#overflow = true; return; }
    this.#staged.push(op);
  }
  commit({ who = 'agent' } = {}) {
    checkRole(who);
    if (roleKind(who) !== 'agent') throw new AesciiError('E_LOG_ROLE_VERB', 'only the agent role may PROPOSE');
    const ops = this.#staged, overflow = this.#overflow;
    this.#staged = []; this.#overflow = false;
    let next, undo;
    try {
      if (!this.#hasIntent) throw new AesciiError('E_LOG_NO_INTENT', 'no INTENT yet: a human states the goal first');
      if (overflow) throw new AesciiError('E_DOC_TOO_MANY_OPS', `more than ${MAX_OPS_PER_COMMIT} proposals in one commit`);
      [next, undo] = applyOps(this.#state, ops);
    } catch (e) {
      if (!(e instanceof AesciiError)) throw e;
      // Built only from the code and the proposal number, so every implementation writes the same bytes.
      const reason = `${e.code}${e.proposal ? ` at proposal ${e.proposal}` : ''}; ${ops.length} proposal(s) discarded`;
      this.#log.push(`HOLD ${this.#host} ${literal(reason)}`);
      return { status: 'HOLD', receipt: null, reason, code: e.code };
    }
    for (const op of ops) this.#log.push(op[0] === 'set' ? `PROPOSE ${who} set ${op[1]} ${literal(op[2])}` : `PROPOSE ${who} clear ${op[1]}`);
    this.#state = next;
    this.#undo.push(undo);
    const r = receipt(next);
    this.#log.push(`COMMIT ${this.#host}`, `RECEIPT ${this.#host} ${r}`);
    return { status: 'COMMIT', receipt: r, reason: null, code: null };
  }
  hold(reason) {
    const n = this.#staged.length;
    this.#staged = []; this.#overflow = false;
    const r = visible(`${reason}; ${n} proposal(s) discarded`);
    this.#log.push(`HOLD ${this.#host} ${literal(r)}`);
    return { status: 'HOLD', receipt: null, reason: r, code: 'E_HOLD' };
  }
}

// ---------------------------------------------------------------- Layer 3 · log verify
export const MAX_LOG_BYTES = 16 * 1024 * 1024;
export const MAX_LINE_BYTES = 256 * 1024;
export const MAX_HASH_BYTES = 256 * 1024 * 1024;
const VERB_ROLES = { INTENT: 'human', UNDO: 'human', PROPOSE: 'agent', HOLD: 'host', COMMIT: 'host', RECEIPT: 'host' };
const HEX64 = /^[0-9a-f]{64}$/;

function partition(s) {
  const i = s.indexOf(' ');
  return i < 0 ? [s, ''] : [s.slice(0, i), s.slice(i + 1)];
}
function endAt(s, j, what) { if (j !== s.length) throw new AesciiError('E_LOG_SYNTAX', `unexpected text after ${what}`); }

export function parseLine(s) {
  if (s.startsWith(' ') || s.endsWith(' ')) throw new AesciiError('E_LOG_SPACE', 'no leading or trailing spaces');
  let [verb, rest] = partition(s);
  if (!own(VERB_ROLES, verb)) throw new AesciiError('E_LOG_VERB', 'unknown verb; expected INTENT PROPOSE HOLD COMMIT RECEIPT UNDO');
  let role;
  [role, rest] = partition(rest);
  checkRole(role);
  if (roleKind(role) !== VERB_ROLES[verb]) throw new AesciiError('E_LOG_ROLE_VERB', `${verb} may only come from the ${VERB_ROLES[verb]} role`);
  if (verb === 'INTENT' || verb === 'HOLD') {
    const [v, j] = parseLiteral(rest, 0);
    endAt(rest, j, 'the literal');
    if (verb === 'INTENT' && v === '') throw new AesciiError('E_LOG_EMPTY_INTENT', 'an INTENT must state a goal');
    return [verb, role, [checkValue(v)]];
  }
  if (verb === 'COMMIT' || verb === 'UNDO') {
    if (rest) throw new AesciiError('E_LOG_SYNTAX', `${verb} takes no arguments`);
    return [verb, role, []];
  }
  if (verb === 'RECEIPT') {
    if (!HEX64.test(rest)) throw new AesciiError('E_LOG_SYNTAX', 'RECEIPT needs 64 lowercase hex digits');
    return [verb, role, [rest]];
  }
  let op;
  [op, rest] = partition(rest);
  if (op === 'set') {
    let key;
    [key, rest] = partition(rest);
    checkKey(key);
    const [v, j] = parseLiteral(rest, 0);
    endAt(rest, j, 'the literal');
    return [verb, role, ['set', key, checkValue(v)]];
  }
  if (op === 'clear') { checkKey(rest); return [verb, role, ['clear', rest]]; }
  throw new AesciiError('E_LOG_SYNTAX', 'PROPOSE needs \'set <key> "value"\' or \'clear <key>\'');
}

export function verify(data) {
  let text;
  if (data instanceof Uint8Array) {
    if (data.length > MAX_LOG_BYTES) throw new AesciiError('E_TOO_LARGE', `log exceeds ${MAX_LOG_BYTES} bytes`);
    text = decodeUtf8(data, { maxBytes: MAX_LOG_BYTES });
  } else if (typeof data === 'string') {
    if (data.length > MAX_LOG_BYTES) throw new AesciiError('E_TOO_LARGE', `log exceeds ${MAX_LOG_BYTES} characters`);
    text = data;
  } else throw new AesciiError('E_TYPE', 'log must be a Uint8Array or a string');
  checkText(text);
  const lines = text.split('\n');
  if (lines.length && lines[lines.length - 1] === '') lines.pop();
  if (!lines.length || lines[0] !== LOG_HEADER) throw new AesciiError('E_LOG_HEADER', `first line must be exactly ${JSON.stringify(LOG_HEADER)}`, { line: 1 });

  const rep = { lines: 0, intents: 0, proposals: 0, commits: 0, holds: 0, undos: 0, pending: 0, receipt: '', state: {} };
  let state = Object.create(null);
  const undoStack = [];
  let pending = [];
  let needReceipt = null;
  let hashed = 0;
  rep.receipt = receipt(state);

  for (let idx = 1; idx < lines.length; idx++) {
    const n = idx + 1;
    const s = lines[idx];
    if (utf8(s).length > MAX_LINE_BYTES) throw new AesciiError('E_TOO_LARGE', `line exceeds ${MAX_LINE_BYTES} bytes`, { line: n });
    const skip = s === '' || s.startsWith('#');
    if (needReceipt && skip) throw new AesciiError('E_LOG_MISSING_RECEIPT', `RECEIPT must directly follow ${needReceipt}`, { line: n });
    if (skip) continue;
    let verb, role, args;
    try { [verb, role, args] = parseLine(s); } catch (e) {
      if (e instanceof AesciiError) throw new AesciiError(e.code, e.detail, { line: n });
      throw e;
    }
    if (needReceipt && verb !== 'RECEIPT') throw new AesciiError('E_LOG_MISSING_RECEIPT', `RECEIPT must directly follow ${needReceipt}`, { line: n });
    if (verb === 'INTENT') {
      if (pending.length) throw new AesciiError('E_LOG_STATE', 'INTENT while proposals are pending', { line: n });
      rep.intents++;
    } else if (verb === 'PROPOSE') {
      if (!rep.intents) throw new AesciiError('E_LOG_NO_INTENT', 'PROPOSE before any INTENT', { line: n });
      if (pending.length >= MAX_OPS_PER_COMMIT) throw new AesciiError('E_DOC_TOO_MANY_OPS', `more than ${MAX_OPS_PER_COMMIT} pending proposals`, { line: n });
      pending.push(args);
      rep.proposals++;
    } else if (verb === 'HOLD') {
      pending = [];
      rep.holds++;
    } else if (verb === 'COMMIT') {
      let undo;
      try { [state, undo] = applyOps(state, pending); } catch (e) {
        if (e instanceof AesciiError) throw new AesciiError(e.code, `COMMIT of an invalid change (the host should HOLD): ${e.detail}`, { line: n });
        throw e;
      }
      pending = [];
      undoStack.push(undo);
      rep.commits++;
      needReceipt = 'COMMIT';
    } else if (verb === 'UNDO') {
      if (pending.length) throw new AesciiError('E_LOG_STATE', 'UNDO while proposals are pending', { line: n });
      if (!undoStack.length) throw new AesciiError('E_LOG_NOTHING_TO_UNDO', 'UNDO with no commit to undo', { line: n });
      state = revert(state, undoStack.pop());
      rep.undos++;
      needReceipt = 'UNDO';
    } else if (verb === 'RECEIPT') {
      if (!needReceipt) throw new AesciiError('E_LOG_STATE', 'RECEIPT must directly follow COMMIT or UNDO', { line: n });
      const canon = canonicalBytes(state);
      hashed += canon.length;
      if (hashed > MAX_HASH_BYTES) throw new AesciiError('E_TOO_LARGE', 'log needs more hashing than the verify budget allows', { line: n });
      const expected = sha256Hex(canon);
      if (args[0] !== expected) throw new AesciiError('E_LOG_RECEIPT_MISMATCH', `RECEIPT ${args[0]} does not match the document; expected ${expected}`, { line: n });
      rep.receipt = expected;
      needReceipt = null;
    }
  }
  if (needReceipt) throw new AesciiError('E_LOG_MISSING_RECEIPT', `log ends after ${needReceipt} without a RECEIPT`, { line: lines.length + 1 });
  rep.lines = lines.length;
  rep.pending = pending.length;
  rep.state = Object.assign({}, state);
  return rep;
}
