# Manuale tecnico

## Struttura del repository

```
.claude-plugin/plugin.json        manifest del plugin (nome, versione, licenza)
.claude-plugin/marketplace.json   manifest del marketplace, source del plugin "./"
hooks/hooks.json                  otto eventi hook -> scripts/hook.py
scripts/hook.py                   punto di ingresso degli hook (esce sempre con 0)
scripts/tm.py                     riga di comando
scripts/statusline.py             status line
scripts/installer.py              installer usato da install.* / uninstall.*
scripts/package.py                checksum, verifica, build
core/                             engine, config, registry, db, classify, paths, shell, tokens, log
modules/<id>/module.json|module.py   i 14 moduli
config/defaults.json, modes.json  impostazioni predefinite e profili delle modalità
skills/tokenmaster/               skill e relativi riferimenti
agents/tm-scout.md, tm-worker.md  subagent (haiku, sonnet)
adapters/                         rilevamento di altri strumenti; adapter Tree-sitter facoltativo
dashboard/server.py, index.html   dashboard locale facoltativa
benchmarks/                       corpus, benchmark offline, harness live opt-in
tests/                            suite unittest
bin/tm, bin/tm.cmd                launcher
```

Dipendenze a runtime: nessuna oltre a Python 3.9+ e al suo SQLite con FTS5.

## Contratto degli hook

`hooks/hooks.json` registra un comando per evento:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/hook.py" <Event> 2>/dev/null || python "${CLAUDE_PLUGIN_ROOT}/scripts/hook.py" <Event>
```

| Evento | Matcher | Timeout |
|---|---|---|
| SessionStart | tutti | 15 s |
| UserPromptSubmit | tutti | 10 s |
| PreToolUse | `Read\|Grep\|Glob\|Bash` | 10 s |
| PostToolUse | `Bash\|Read\|Grep\|Glob\|Edit\|Write\|MultiEdit\|NotebookEdit\|TodoWrite` | 10 s |
| PostToolUseFailure | `Bash` | 10 s |
| PreCompact, Stop, SessionEnd | tutti | 10 s |

`hook.py` legge il payload JSON da stdin, chiama `core.engine.handle(event, payload)` e scrive il risultato. Esce con 0 in ogni caso; con `TOKENMASTER_DISABLE=1` esce prima di leggere qualsiasi cosa.

Output di `handle()`:

- `None`: non viene stampato nulla.
- PreCompact: testo semplice (al massimo 9000 caratteri) usato come istruzioni di compattazione.
- Altrimenti un oggetto JSON `{"hookSpecificOutput": {"hookEventName": ...}}` con uno o più di:
  - `additionalContext` (SessionStart, UserPromptSubmit, PreToolUse, PostToolUse);
  - `permissionDecision: "deny"` più `permissionDecisionReason` (solo PreToolUse). TokenMaster non emette mai `allow`;
  - `updatedToolOutput` (solo PostToolUse): l'oggetto di risposta originale con `stdout` sostituito, oppure una stringa quando la risposta era una stringa.

Budget in caratteri per `additionalContext`: SessionStart 2400, UserPromptSubmit 600, PreToolUse 1800, PostToolUse 600.

## Stato di sessione

Salvato come JSON nella tabella `session_state`, scritto solo quando è cambiato. Chiavi impostate dal core: `epoch`, `mut_seq`, `turn`, `task`, `task_prev`, `route`, `source`, `started`, `model`. I moduli aggiungono `style`, `task_noted`, `route_hinted`, `goal`, `prompts`, `files`, `checks`, `todos`, `last_checkpoint`.

- `epoch` aumenta a SessionStart con source `compact` o `clear`.
- `mut_seq` aumenta dopo Edit, Write, MultiEdit, NotebookEdit e dopo ogni comando Bash che `core/shell.py` non classifica come di sola lettura.
- `turn` aumenta a ogni UserPromptSubmit.

## Database

Un file per progetto: `~/.tokenmaster/projects/<id>/tm.db`, modalità WAL, versione dello schema 1 (`PRAGMA user_version`), migrazioni solo in avanti applicate all'apertura.

| Tabella | Contenuto |
|---|---|
| `events` | una riga per ottimizzazione, iniezione, checkpoint, decisione adattiva (modulo, kind, famiglia, token originali e consegnati, ms) |
| `session_state` | stato per sessione |
| `tool_calls` | tracciamento di duplicati e letture (key, epoch, mut_seq, state, warned) |
| `raw_outputs` | metadati degli output grezzi salvati |
| `memory`, `memory_fts`, `memory_history` | memoria di progetto, indice FTS5, versioni precedenti |
| `files`, `symbols`, `imports`, `code_fts` | indice del codice |
| `docs`, `doc_fts` | indice di documenti e output lunghi |
| `checkpoints` | checkpoint di sessione |
| `plans`, `plan_steps` | piani di attività |
| `adaptive` | statistiche e stato per (modulo, famiglia) |
| `usage_cache` | uso estratto dai transcript, indicizzato per mtime e dimensione del file |

Kind di evento contati come risparmio: `optimize`, `duplicate-avoided`, `reread-avoided`, `outline-first`; `retry` e `recovery` portano i token rientrati e vengono sottratti. `inject` e `resume` sono token aggiunti da TokenMaster.

## Valori dei token

`core/tokens.py` stima `len(text) / 4`, con un rapporto più denso (fino a 2,5) per testo non ASCII misurato sui primi 4000 caratteri. Ogni valore derivato è una stima. L'uso reale viene letto da `token-analytics` dalle righe dei transcript di tipo `assistant` con un oggetto `message.usage`, deduplicate per id del messaggio e id della richiesta.

## Analisi della shell

`core/shell.py` non esegue mai nulla. Divide una riga di comando su `;`, `&&`, `||`, `|` fuori dalle virgolette, rimuove i wrapper (`sudo`, `env`, `npx`, `uv run`, `python -m`, ...) e decide se un comando è di sola lettura (elenchi fissi; le redirezioni su file, `$(` e i backtick lo rendono non di sola lettura).

## Riga di comando

`tm.py` smista i comandi del core (modalità, `status`, `modules`, `config`, `reset`, `doctor`, `update`, `resume`) e i comandi dei moduli (`raw`, `ctx`/`context`, `index`, `memory`, `route`, `mcp`, `checkpoint`, `plan`, `stats`, `report`, `adaptive`, `guardian`, `style`). `benchmark`, `dashboard` e `statusline` caricano i propri script. I comandi CLI si agganciano alla sessione attiva più recente del progetto. Codici di uscita: 0 successo, 1 errore o nessun risultato, 2 errore d'uso.

## Logging

`~/.tokenmaster/logs/tokenmaster.log`, livello da `logging.level` (`debug`, `info`, `warn`, `error`, `off`; predefinito `warn`). Le righe sono limitate a 2000 caratteri; il file ruota a 1 MB.

## Test

```
python3 -m unittest discover -s tests
```

78 metodi di test in cinque file. Ogni test gira su una directory dati temporanea e un progetto temporaneo. Cosa viene verificato:

| File | Oggetto |
|---|---|
| `test_filters.py` | quality gate per livello di filtro, comandi di contenuto inalterati, nulla di inventato, gli errori sopravvivono al troncamento, errori distinti non uniti, analisi della shell |
| `test_engine.py` | sostituzione e recupero di output grandi, modalità off e interruttore di disattivazione, redazione dell'output salvato, comportamento "avvisa una volta" per letture e ricerche, invalidazione per modifiche e TTL, chiamate dei subagent ignorate, ciclo di vita della sessione, punto di ingresso fail-open, regole adattive |
| `test_modules.py` | guardian, memoria, indice del codice, context manager, analytics, precedenza della configurazione, classificatore, CLI, status line, planner, audit MCP senza segreti |
| `test_install.py` | concatenazione e ripristino della status line, dry run, rollback, coerenza dei manifest, ciclo dei checksum, nessun client di rete o codice dinamico a runtime, adapter Tree-sitter facoltativo |
| `test_dashboard.py` | controllo degli accessi, pagina autosufficiente, panoramica e azioni |

Il test di Tree-sitter viene saltato quando nessun pacchetto di grammatiche è installato.

## Packaging

`python3 scripts/package.py checksums|verify|build`. Vedi [publishing-github.md](publishing-github.md) e [updates.md](updates.md).
