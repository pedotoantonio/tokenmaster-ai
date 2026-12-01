# Configurazione

## Dove si trovano le impostazioni

Le impostazioni vengono fuse in quest'ordine; le voci successive prevalgono:

1. `config/defaults.json` nel plugin.
2. Globale: `~/.tokenmaster/config.json`.
3. File di repository `.tokenmaster.json` nella radice del progetto (facoltativo, valori predefiniti del team). Sono accettate solo queste chiavi di primo livello: `mode`, `index`, `terminal`, `reader`, `dedupe`, `memory`, `checkpoint`.
4. Progetto: `~/.tokenmaster/projects/<id>/config.json`.
5. Variabile d'ambiente `TOKENMASTER_MODE`, solo per la modalità.

Una modalità sconosciuta ricade su `auto`. Le impostazioni di progetto sono salvate nella directory dei dati, mai nel repository.

## Comandi

```
tm config                      # impostazioni effettive (senza la sezione modules)
tm config get terminal.min_chars
tm config set terminal.min_chars 2000            # questo progetto
tm config set logging.level debug --global       # ogni progetto
tm config path                                   # le tre posizioni dei file
tm reset config --yes [--global]                 # elimina il file di progetto (o globale)
```

`set` accetta solo chiavi presenti in `defaults.json`; i valori vengono convertiti (`true`/`false`, interi, decimali, array e oggetti JSON). Chiavi e modalità sconosciute vengono rifiutate.

Tre chiavi non possono essere modificate con `tm config set`, perché potrebbero eseguire un comando o esporre dati: `statusline.chain`, `dashboard.host` e `telemetry`. Vengono modificate solo dall'installer o modificando personalmente il file globale `~/.tokenmaster/config.json`.

## Modalità

```
tm <mode> [--global]
```

| Modalità | `response` | `terminal` | `reader` | `dedupe` | `max_lines` | `large_file_lines` | `resume_tokens` |
|---|---|---|---|---|---|---|---|
| off | off | 0 | off | off | 0 | 0 | 0 |
| lite | lite | 1 | off | off | 400 | 0 | 250 |
| balanced | standard | 2 | guide | on | 200 | 1500 | 300 |
| eco | terse | 2 | guide | on | 150 | 1000 | 250 |
| aggressive | terse | 3 | guide | on | 100 | 800 | 200 |
| maximum | ultra | 3 | guide | on | 60 | 500 | 150 |
| development | standard | 2 | guide | on | 200 | 1500 | 300 |
| debug | lite | 1 | advise | off | 600 | 3000 | 400 |
| documentation | off | 2 | guide | on | 200 | 1500 | 300 |
| security | lite | 1 | off | off | 800 | 0 | 400 |
| research | lite | 2 | advise | on | 250 | 2000 | 400 |
| architect | lite | 2 | advise | on | 250 | 2000 | 400 |
| auto | lite | 2 | guide | on | 250 | 2000 | 300 |

Significato delle colonne:

- `response`: livello di stile delle risposte (`off`, `lite`, `standard`, `terse`, `ultra`).
- `terminal`: 0 spento, 1 pulizia e compressione delle righe identiche, 2 filtri per famiglia, 3 filtri per famiglia più raggruppamento per modello degli output lunghi.
- `reader`: `off`; `advise` (solo avviso di rilettura di file invariati); `guide` (anche outline prima della lettura per file molto grandi).
- `dedupe`: avviso sui duplicati per Grep, Glob e Bash di sola lettura.
- `max_lines`: limite di righe di un output di comando ottimizzato (comandi di contenuto: quattro volte questo valore).
- `large_file_lines`: le letture complete di file con almeno questo numero di righe ricevono prima un outline (0 = mai).
- `resume_tokens`: budget del blocco di ripresa dopo la compattazione.

In `auto` viene applicata la riga con il nome dell'attività classificata; vedi [architecture.md](architecture.md). I profili si trovano in `config/modes.json` e non sono modificabili con `tm config`.

## Chiavi

| Chiave | Predefinito | Significato |
|---|---|---|
| `mode` | `auto` | modalità attiva |
| `modules.<id>.enabled` | `true` | attivazione del modulo (`tm modules enable\|disable <id>`); ignorata per `security-guardian` |
| `terminal.min_chars` | 1200 | gli output più corti non vengono mai toccati |
| `terminal.raw_retention_days` | 7 | durata degli output grezzi salvati |
| `terminal.raw_max_bytes` | 5000000 | limite di un singolo output grezzo salvato |
| `reader.min_lines_for_dedupe` | 40 | i file più piccoli non sono mai soggetti all'avviso di rilettura |
| `dedupe.ttl_seconds` | 120 | una ricerca o un comando è un duplicato solo entro questa finestra |
| `memory.inject_budget_tokens` | 150 | budget del digest della memoria all'avvio della sessione |
| `memory.default_ttl_days` | 0 | scadenza predefinita delle nuove voci (0 = mai) |
| `checkpoint.auto` | `true` | checkpoint automatici (PreCompact, Stop, SessionEnd) |
| `checkpoint.min_interval_seconds` | 300 | intervallo minimo tra checkpoint automatici a Stop |
| `checkpoint.keep` | 30 | checkpoint conservati per progetto |
| `index.auto_refresh` | `true` | aggiornamento dell'indice in background all'avvio della sessione |
| `index.max_file_bytes` | 600000 | i file più grandi non vengono indicizzati |
| `index.max_files` | 20000 | numero massimo di file indicizzati |
| `index.extra_exclude` | `[]` | pattern glob aggiuntivi da escludere |
| `adaptive.min_samples` | 8 | osservazioni prima che valgano le regole R1/R2 |
| `adaptive.min_saving_pct` | 5.0 | soglia di R1 |
| `adaptive.max_recovery_rate` | 0.3 | soglia di R2 |
| `adaptive.reprobe_after` | 50 | R3: chiamate saltate prima di un nuovo tentativo |
| `hooks.time_budget_ms` | 1500 | budget di smistamento per chiamata hook |
| `logging.level` | `warn` | `debug`, `info`, `warn`, `error`, `off` |
| `dashboard.host` | `127.0.0.1` | indirizzo di ascolto; letto solo dalla configurazione globale |
| `dashboard.port` | 8765 | porta predefinita (`tm dashboard --once --port N` la sovrascrive) |
| `statusline.segments` | `["mode","model","ctx","saved","idx","mem","sec","limits"]` | segmenti e loro ordine |
| `statusline.chain` | `""` | comando di una status line precedente, impostato dall'installer |

`dashboard.enabled` (false) regola `tm dashboard`: se false la dashboard parte solo con `tm dashboard --once`. `logging.retention_days` (30) viene applicato all'avvio della sessione. `telemetry` è solo una dichiarazione: viene mostrata da `tm guardian` e non esiste codice di telemetria. `statusline.chain`, `dashboard.host` e `telemetry` non si possono modificare con `tm config set`.

## Variabili d'ambiente

| Variabile | Effetto |
|---|---|
| `TOKENMASTER_HOME` | directory dei dati al posto di `~/.tokenmaster` |
| `TOKENMASTER_DISABLE=1` | ogni hook esce immediatamente |
| `TOKENMASTER_MODE=<mode>` | sovrascrive la modalità configurata |
| `TOKENMASTER_NO_BACKGROUND=1` | nessuna costruzione dell'indice in background all'avvio della sessione |
| `CLAUDE_PROJECT_DIR` | directory di progetto usata per individuare la radice del progetto |
| `CLAUDE_CONFIG_DIR` | directory di configurazione di Claude Code al posto di `~/.claude` |

## Esempi

Valore predefinito del team nel repository (`.tokenmaster.json`):

```json
{"mode": "balanced", "index": {"extra_exclude": ["fixtures/*", "*.generated.ts"]}}
```

Avviso sui duplicati meno aggressivo per un progetto:

```
tm config set dedupe.ttl_seconds 60
tm config set reader.min_lines_for_dedupe 200
```

Status line più corta:

```
tm config set statusline.segments '["mode","ctx","saved"]' --global
```
