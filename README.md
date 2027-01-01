# «æscii»

**ASCII para la era del code mode agéntico.** La gente lo lee, los agentes lo escriben, las máquinas lo corren.
*People read it, agents write it, machines run it.* · #opensourceware

En 1963 ASCII le dio a todas las máquinas una tabla pequeña, fija y visible en la que podían ponerse de acuerdo.
«æscii» hace la misma apuesta para los agentes: texto plano, nada invisible, nada adivinado, y un registro
visible de quién pidió qué, qué se propuso, qué se aplicó y cómo deshacerlo.

- 📜 Especificación: [SPEC.md](SPEC.md) (0.1, con MUST/MAY)
- 🧪 Vectores de conformidad: [vectors/](vectors/) — los corren Python **y** JavaScript
- 🔍 Revisión de código: [REVIEW.md](REVIEW.md) · 🔐 [SECURITY.md](SECURITY.md)
- 🕹️ Playground (sin red, sin CDN): https://lutheraninstitute.github.io/aescii/

## Las capas

| Capa | Qué hace | Ejemplo |
| --- | --- | --- |
| 0 · Plain | Todo archivo ASCII con solo LF ya es æscii. UTF-8, NFC, LF, sin caracteres invisibles. | `hola\n` ✓ · `hola\t` ✗ `E_TEXT_CONTROL` |
| 1 · Bytes visibles | byte `b` ↔ `U+2800 + b`: 256 celdas braille, 8 puntos = 8 bits. Binario sin pérdida como texto escaneable. | `hola` → `⡨⡯⡬⡡` |
| 2 · Nombres | nombres con æ ↔ slugs ASCII para GitHub y Hugging Face | `scoræ → scorae → scoræ` · `aerial → a.erial → aerial` |
| 3 · Controles de agente | las nuevas C0: `INTENT` `PROPOSE` `HOLD` `COMMIT` `RECEIPT` `UNDO`, en un log verificable | ver abajo |
| 4 · Code mode | el agente escribe un programa corto contra `read` `set` `clear` `commit`; nada se aplica sin validar, y el humano puede deshacer | ver abajo |

### Capa 3 · un log

```
æscii-log 0.1
INTENT human "título: scoræ"
PROPOSE agent set title "scoræ"
COMMIT host
RECEIPT host 3d25efd610d6ff5eaad04bf0b0f3e831c68a3cd28c3737bc3b00951e45002be8
HOLD host "E_TEXT_BIDI at proposal 1; 1 proposal(s) discarded"
UNDO human
RECEIPT host f3216fe9b02acc41973ff07990a18520bd85294db2024f19ca67323af92d8e54
```

Solo el humano escribe `INTENT` y `UNDO`. **Evidence ≠ Authority:** el log y los RECEIPT son evidencia; la
autoridad es humana. Y lo decimos claro: el log registra roles declarados, no prueba identidad (sin firmas en
0.1).

### Capa 4 · code mode

```python
from aescii import Document
from aescii.codemode import run_program

doc = Document()
doc.intent("pon el título")                      # el humano dice qué quiere
r = run_program('doc.set("title", "scoræ")\ndoc.commit()', doc)
print(r.status, r.receipt)                       # COMMIT <sha-256>
doc.undo()                                       # el humano siempre puede deshacer
print(doc.log_text())
```

⚠️ `run_program` **no es un sandbox de seguridad**: limita tiempo, memoria y salida, pero el programa puede leer
archivos y usar la red. El aislamiento real es trabajo del host. Ver [SECURITY.md](SECURITY.md).

## CLI

Python 3.10+, solo biblioteca estándar:

```sh
python -m aescii name-encode scoræ --profile hf        # scorae
python -m aescii name-decode a.erial --profile github  # aerial
python -m aescii bytes-encode --wrap 64 < foto.png > foto.txt
python -m aescii bytes-decode --wrapped < foto.txt > foto.png
python -m aescii log-verify registro.log               # recalcula cada RECEIPT
python -m aescii text-check archivo.md                 # ¿es texto æscii estricto?
```

Salida: `0` aceptado, `1` rechazado (el motivo va a stderr con código, línea y columna), `2` error de uso.

JavaScript (Node 22+ o cualquier navegador moderno, sin dependencias):

```js
import { encodeName, decodeBytes, verify, Document } from './js/aescii.mjs';
encodeName('scoræ', { profile: 'hf' }); // 'scorae'
```

## Pruebas

```sh
python -m unittest discover -s tests -v   # vectores, propiedades, fuzz, paridad Python↔JS, CLI
node --test js/test.mjs                   # vectores y propiedades en JS
```

## Orbit Score y scoræ

La capa 1 nació de **Orbit Score 0.1**, la notación de ritmo donde una celda braille es una semicorchea y cada
bit es una voz: una celda de Orbit es exactamente un byte æscii. Con ella se compuso la película
«scoræ · partitura hecha de código»: https://lutheraninstitute.github.io/molt-photos/films/scorae-es/ — y el
propio nombre `scoræ` viaja a GitHub como `scorae` gracias a la capa 2.

## Reglas

1. Lo visible sobre lo invisible.
2. Rechazar, nunca adivinar.
3. Evidence ≠ Authority: la supervisión informa, el humano decide.
4. Funciona en cualquier sistema OSW: archivos planos, offline, sin CDN, sin APIs de un proveedor.

---

## English

«æscii» is ASCII for the agentic code-mode era: five small layers on plain text so a person, an agent and a
machine can work on the same file with nothing hidden in it.

- **Layer 0 · Plain** — UTF-8, NFC, LF only, no invisible or bidi control characters. Any ASCII file whose only
  control character is LF is already æscii.
- **Layer 1 · Visible bytes** — byte `b` ↔ U+2800 + `b` (braille: 8 dots = 8 bits). Strict decoding rejects
  anything outside U+2800–U+28FF; an opt-in wrapped mode ignores only LF and CR LF.
- **Layer 2 · Names** — `æ` ↔ `ae`, literal `ae` ↔ `a.e` (and `Æ` ↔ `AE`, `Ae` ↔ `A.e` …), then the GitHub or
  Hugging Face rules. Lossless, injective, proven by exhaustive tests; nothing is transliterated.
- **Layer 3 · Agent controls** — INTENT, PROPOSE, HOLD, COMMIT, RECEIPT, UNDO in a strict line-based log; `verify`
  replays it and recomputes every SHA-256 receipt over canonical bytes. Only the human role writes INTENT and
  UNDO. The log records claimed roles; it proves nothing about identity.
- **Layer 4 · Code mode** — an agent writes one short program against `read`/`set`/`clear`/`commit`; nothing
  applies until the commit validates, and the human can undo. The reference runner is **not** a security
  sandbox; isolation is the host's job.

Start with [SPEC.md](SPEC.md), then [REVIEW.md](REVIEW.md) for the self-review and what was fixed. Code is MIT;
the specification text is CC BY 4.0 ([NOTICE](NOTICE)).

---

«Yæl Méndez · #opensourceware · Lutheran Institute»
