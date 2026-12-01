# Sviluppo di moduli

Un modulo è una cartella `modules/<id>/` con un manifest `module.json` e un'implementazione `module.py`. Il registry lo scopre automaticamente; i moduli sono importati in modo lazy e solo per gli eventi e gli strumenti che dichiarano.

## 1. Creare la cartella e il manifest

`modules/my-module/module.json`:

```json
{
  "id": "my-module",
  "number": 15,
  "name": "My Module",
  "version": "1.0.0",
  "priority": 35,
  "events": ["PostToolUse"],
  "tools": {"PostToolUse": ["Bash"]},
  "description": "One line shown by `tm modules`."
}
```

| Campo | Significato |
|---|---|
| `id` | identificatore del modulo; per impostazione predefinita il nome della cartella |
| `number` | ordine di visualizzazione in `tm modules` |
| `priority` | ordine di smistamento, prima il valore più basso; predefinito 50 |
| `events` | eventi hook sottoscritti dal modulo; predefinito nessuno |
| `tools` | mappa facoltativa evento -> nomi di strumenti; il modulo non viene importato per altri strumenti |
| `name`, `version`, `description` | mostrati negli elenchi |

Un nuovo evento o strumento deve essere coperto anche dai matcher di `hooks/hooks.json`, altrimenti Claude Code non chiama mai l'hook per quel caso.

## 2. Scrivere gli handler

I nomi degli handler provengono da `engine.HANDLERS`:

| Evento | Funzione in `module.py` |
|---|---|
| SessionStart | `on_session_start(ctx)` |
| UserPromptSubmit | `on_prompt(ctx)` |
| PreToolUse | `pre_tool(ctx)` |
| PostToolUse | `post_tool(ctx)` |
| PostToolUseFailure | `post_tool_failure(ctx)` |
| PreCompact | `pre_compact(ctx)` |
| Stop | `on_stop(ctx)` |
| SessionEnd | `on_session_end(ctx)` |

`modules/my-module/module.py`:

```python
"""Module 15 - My Module. One paragraph describing the behaviour."""
from core import tokens

ID = "my-module"


def post_tool(ctx) -> None:
    if ctx.tool != "Bash" or ctx.veto("terminal"):
        return
    text = ctx.output_text()
    if not text:
        return
    new = text  # ... transform ...
    if new != text and ctx.replace_output(new, ID):
        ctx.event_log(ID, "optimize", "my-family", tokens.estimate(text), tokens.estimate(new))


def cli(args, ctx) -> int:
    print("my-module: nothing to show")
    return 0
```

## 3. API del Context

| Membro | Uso |
|---|---|
| `ctx.event`, `ctx.payload`, `ctx.tool`, `ctx.tool_input` | l'input dell'hook |
| `ctx.cfg`, `ctx.profile` | configurazione fusa e profilo effettivo della modalità |
| `ctx.state` | dizionario per sessione, salvato quando cambia |
| `ctx.con`, `ctx.root`, `ctx.session` | connessione SQLite del progetto, radice del progetto, id di sessione |
| `ctx.add_context(text, module)` | aggiunge testo a `additionalContext` (soggetto al budget in caratteri dell'evento) |
| `ctx.deny_once(reason, module)` | rifiuta questa chiamata PreToolUse con una spiegazione; vince il primo chiamante |
| `ctx.output_text()` | testo dell'output dello strumento, oppure `None` |
| `ctx.replace_output(text, module)` | sostituisce l'output dello strumento; restituisce `False` se un altro modulo lo ha già fatto |
| `ctx.veto(optimization)` | interroga il guardian; una risposta non vuota significa non ottimizzare |
| `ctx.guardian()` | il modulo guardian (`redact`, `scan_secrets`, `is_sensitive_path`, `IMPORTANT`) |
| `ctx.event_log(module, kind, family, orig, opt, ms, meta)` | registra un evento per le analytics |
| `ctx.compact_instructions` | elenco di stringhe emesse a PreCompact |
| `ctx.elapsed_ms()` | tempo trascorso in questa chiamata hook |

## 4. Regole che un modulo deve rispettare

- Avvisa una volta, non bloccare mai due volte. Se si chiama `deny_once()`, bisogna registrare di aver avvisato (per esempio in `tool_calls` con `warned=1`) e lasciar passare la chiamata identica la volta successiva.
- Chiamare `ctx.veto()` prima di ottimizzare e rispettare la risposta.
- Oscurare con `ctx.guardian().redact()` prima di salvare testo; saltare i percorsi sensibili.
- Non eliminare mai righe che corrispondono a `guardian.IMPORTANT`; lasciare un marcatore visibile con un conteggio per ogni omissione.
- Non chiamare la rete o un modello. Usare solo la libreria standard.
- Le eccezioni sono intercettate dal motore e significano "nessuna ottimizzazione", ma non vanno usate per il controllo del flusso.
- Registrare i risparmi con i kind che le analytics comprendono: `optimize`, `duplicate-avoided`, `reread-avoided`, `outline-first` (risparmi), `retry`, `recovery` (token rientrati), `inject`, `resume` (token aggiunti).
- Per partecipare all'adattamento, chiamare `registry.load("adaptive-engine").decide(ctx, ID, family)` prima di agire e `.record(ctx, ID, family, orig, opt, ms)` dopo.

## 5. Registrare il flag di attivazione

Aggiungere il modulo a `config/defaults.json`, così `tm modules enable|disable` e `tm config set` lo accettano:

```json
"modules": {
  "my-module": {"enabled": true}
}
```

## 6. Aggiungere un comando (facoltativo)

Definire `cli(args, ctx) -> int` e mappare un nome di comando sull'id del modulo in `MODULE_COMMANDS` in `scripts/tm.py`. Restituire 0 in caso di successo, 1 in caso di errore, 2 per errori d'uso.

## 7. Scrivere i test

`tests/helpers.py` fornisce `TMTestCase`, che crea una directory dati e un progetto temporanei, imposta la modalità (attributo di classe `mode`, predefinito `balanced`) e invia un SessionStart.

```python
from helpers import TMTestCase


class MyModule(TMTestCase):
    mode = "balanced"

    def test_large_output_is_replaced(self):
        out = "\n".join("line %d" % i for i in range(2000))
        res = self.hook("PostToolUse", tool_name="Bash", tool_input={"command": "mytool run"},
                        tool_response={"stdout": out, "stderr": ""})
        new = self.hso(res).get("updatedToolOutput")
        self.assertIsNotNone(new)
```

Helper: `self.hook(event, **payload)`, `self.hso(result)`, `self.ctx()`, `self.write(rel, text)`, `self.read_tool(path, offset, limit)`, `self.tm(*args)`.

Eseguire la suite:

```
python3 -m unittest discover -s tests
```

## 8. Cosa fa fallire i test esistenti

- `tm doctor` si aspetta esattamente 14 moduli (l'installer stampa `n/14`) e `tests/test_install.py` si aspetta i numeri di modulo da 1 a 14. Aggiungere un modulo significa aggiornare questi controlli.
- Ogni evento elencato in `events` deve avere la propria funzione handler.
- `import socket`, `urllib.request`, `eval(`, `exec(`, `os.system(` oppure `shell=True` nel codice di runtime fanno fallire il test local-first.
- Dopo aver modificato file distribuiti, rigenerare i checksum: `python3 scripts/package.py checksums`.
