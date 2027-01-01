// SPDX-License-Identifier: MIT
// Parity driver: reads a JSON list of cases on stdin, answers with the JS reference's results.
// Used by tests/test_parity.py so Python and JS are compared on the same random inputs.
import * as A from '../js/aescii.mjs';

const chunks = [];
for await (const c of process.stdin) chunks.push(c);
const cases = JSON.parse(Buffer.concat(chunks).toString('utf8'));

const hexToBytes = (h) => Uint8Array.from(h.match(/../g) || [], (x) => parseInt(x, 16));
const bytesToHex = (b) => Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');

function run(c) {
  switch (c.op) {
    case 'name-encode': return A.encodeName(c.input, { profile: c.profile });
    case 'name-decode': return A.decodeName(c.input, { profile: c.profile });
    case 'bytes-encode': return A.encodeBytes(hexToBytes(c.input), { wrap: c.wrap ?? null });
    case 'bytes-decode': return bytesToHex(A.decodeBytes(c.input, { wrapped: c.wrapped }));
    case 'text-check': A.checkText(c.input); return 'ok';
    case 'canonicalize': return bytesToHex(A.canonicalize(hexToBytes(c.input)));
    case 'log-verify': { const r = A.verify(c.input); return `${r.commits}/${r.holds}/${r.undos}/${r.pending}/${r.receipt}`; }
    case 'session': {
      const d = new A.Document();
      for (const s of c.input) {
        try {
          if (s[0] === 'intent') d.intent(s[1]);
          else if (s[0] === 'set') d.set(s[1], s[2]);
          else if (s[0] === 'clear') d.clear(s[1]);
          else if (s[0] === 'commit') d.commit();
          else if (s[0] === 'undo') d.undo();
        } catch (e) { if (!(e instanceof A.AesciiError)) throw e; }
      }
      return d.logText();
    }
    default: throw new Error('unknown op ' + c.op);
  }
}

const out = cases.map((c) => {
  try { return { ok: run(c) }; } catch (e) {
    if (e instanceof A.AesciiError) return { error: e.code, position: e.position ?? null, line: e.line ?? null, col: e.col ?? null };
    return { crash: String(e && e.stack || e) };
  }
});
process.stdout.write(JSON.stringify(out));
