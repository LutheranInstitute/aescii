// SPDX-License-Identifier: MIT
// «æscii» playground. Uses the same reference module as the tests (docs/aescii.js is a copy of js/aescii.mjs).
import * as A from './aescii.js';

const $ = (id) => document.getElementById(id);
const hex = (b) => Array.from(b, (x) => x.toString(16).padStart(2, '0')).join(' ');

function show(el, fn) {
  try { el.textContent = fn(); el.className = 'ok'; } catch (e) {
    el.textContent = e instanceof A.AesciiError ? e.message : String(e);
    el.className = 'err';
  }
}

function names() {
  const v = $('name-in').value;
  show($('name-gh'), () => A.encodeName(v, { profile: 'github' }));
  show($('name-hf'), () => A.encodeName(v, { profile: 'hf' }));
}
function slug() { show($('slug-out'), () => A.decodeName($('slug-in').value, { profile: 'github' })); }
function bytes() {
  const b = A.utf8($('bytes-in').value);
  show($('bytes-out'), () => A.encodeBytes(b, { wrap: 32 }));
  $('bytes-hex').textContent = `${b.length} bytes · ${hex(b)}`;
}
function cells() {
  show($('cells-out'), () => {
    const b = A.decodeBytes($('cells-in').value, { wrapped: true });
    let text = '';
    try { text = ' · texto: ' + A.decodeUtf8(b); } catch { text = ' · (no es UTF-8)'; }
    return `${b.length} bytes · ${hex(b)}${text}`;
  });
}
function log() {
  show($('log-out'), () => {
    const r = A.verify($('log-in').value);
    return `ok · ${r.commits} commits · ${r.holds} holds · ${r.undos} undos · ${r.pending} pending · RECEIPT ${r.receipt}`;
  });
}

const d = new A.Document();
d.intent('título: scoræ');
d.set('title', 'scoræ');
d.commit();
d.set('title', 'x\u202e');
d.commit();
d.undo();
$('log-in').value = d.logText();

for (const [id, fn] of [['name-in', names], ['slug-in', slug], ['bytes-in', bytes], ['cells-in', cells], ['log-in', log]]) {
  $(id).addEventListener('input', fn);
  fn();
}
