# Architettura

## Scelte di progetto

- Un motore, molti moduli. Un'invocazione di hook è una chiamata a `core.engine.handle()`; i moduli sono importati in modo lazy e solo per gli eventi e gli strumenti che dichiarano.
- L'output dei comandi viene filtrato dopo l'esecuzione, tramite PostToolUse e `updatedToolOutput`. I comandi non vengono mai riscritti e il flusso dei permessi non viene toccato.
- Non viene distribuito alcun server MCP: gli schemi degli strumenti aggiungerebbero un costo fisso a ogni contesto.
- Il blocco di stile delle risposte viene iniettato una volta per contesto, senza promemoria a ogni turno.
- Locale e deterministico: nessuna chiamata a modelli, nessuna rete, solo libreria standard di Python e SQLite FTS5.

## Flusso degli hook

```mermaid
flowchart TD
    A[Evento hook di Claude Code] --> B["hooks/hooks.json esegue scripts/hook.py EVENT"]
    B --> C{TOKENMASTER_DISABLE=1?}
    C -- sì --> Z[exit 0, nessun output]
    C -- no --> D["core.engine.handle(event, payload)"]
    D --> E["Context: config, profilo effettivo, stato di sessione, SQLite"]
    E --> F{mode off?}
    F -- sì --> Z
    F -- no --> G["Bookkeeping: epoch, mut_seq, turn, task"]
    G --> H["registry.for_event: moduli abilitati per questo evento e strumento"]
    H --> I["Handler dei moduli in ordine di priorità, entro il budget di tempo"]
    I --> J["Fusione: additionalContext, deny, updatedToolOutput, testo di compattazione"]
    J --> K[Un documento JSON su stdout, exit 0]
```

Ordine di priorità (il valore più basso viene eseguito prima): `security-guardian` 1, `adaptive-engine` 15, `duplicate-prevention` 20, `response-compression` 20, `intelligent-file-reader` 25, `terminal-optimizer` 30, `context-manager` 40, `session-recovery` 45, `project-memory` 50, `task-planner` 55, `codebase-intelligence` 60, `model-router` 70, `mcp-optimizer` 80, `token-analytics` 90. Il guardian e il motore adattivo non sottoscrivono alcun evento: sono gli altri moduli a chiamarli (`ctx.veto()`, `adaptive.decide()`).

## Regole di coordinamento

Sono applicate dal motore, non dai moduli:

| Regola | Implementazione |
|---|---|
| Fail-open | Qualsiasi eccezione in un modulo o nel motore viene registrata nel log e significa "nessuna ottimizzazione"; l'hook esce comunque con 0 |
| Una decisione per chiamata di strumento | Il primo `deny_once()` vince e ferma lo smistamento; i moduli successivi vengono saltati |
| Una trasformazione per contenuto | `replace_output()` riesce solo per il primo chiamante |
| Contesto iniettato limitato | Budget rigido in caratteri per evento (SessionStart 2400, UserPromptSubmit 600, PreToolUse 1800, PostToolUse 600) |
| Prima il guardian | Un modulo chiede `ctx.veto(<ottimizzazione>)` prima di agire; se il guardian stesso fallisce, l'ottimizzazione viene vietata |
| Budget di tempo | Lo smistamento si ferma al superamento di `hooks.time_budget_ms` (1500), tranne a SessionStart |

"Avvisa una volta, non bloccare mai due volte" è una politica a livello di modulo costruita sulla prima regola: una chiamata Read, Grep, Glob o Bash rifiutata riesce sempre quando viene ripetuta identica, e quella ripetizione viene registrata come recupero.

## Bookkeeping condiviso

| Contatore | Cambia quando | Usato per |
|---|---|---|
| `epoch` | SessionStart con source `compact` o `clear` | i risultati precedenti non sono più nel contesto: il tracciamento di letture e duplicati viene invalidato |
| `mut_seq` | Edit, Write, MultiEdit, NotebookEdit, oppure un comando Bash non di sola lettura | una ricerca o un comando può dare un risultato diverso: il tracciamento dei duplicati viene invalidato |
| `turn` | ogni prompt dell'utente | dati dei checkpoint |
| `task` | classificazione del prompt | selezione del profilo AUTO |

## Selezione del profilo AUTO

Con la modalità `auto`, ogni prompt viene classificato da `core/classify.py`: punteggio per parole chiave in inglese e italiano, nessuna chiamata a modelli. Le categorie sono `security`, `debug`, `architect`, `research`, `documentation`, `development` (i pareggi si risolvono in quest'ordine; documentation e research cedono a development quando i verbi d'azione sono almeno altrettanto frequenti). I prompt brevi senza parole chiave ("ok", "continua") mantengono l'attività corrente.

Per le attività specializzate (`security`, `debug`, `architect`, `research`, `documentation`) viene applicato il profilo di `config/modes.json` con lo stesso nome. Il normale lavoro di `development`, e il periodo che precede la classificazione del primo prompt, usano il profilo conservativo `auto`. Quando l'attività passa a un profilo rilassato o ne esce, `response-compression` lo comunica al modello una volta.

Il classificatore produce anche una complessità (da 1 a 3) e un livello raccomandato (haiku, sonnet, opus) usati dal model router.

Regola della pressione sul contesto: quando è installata la status line di TokenMaster, questa salva in cache la percentuale reale di contesto riportata da Claude Code. Se quel valore ha meno di 30 minuti ed è almeno 70%, e il profilo non è `debug` o `security`, `max_lines` viene moltiplicato per 0,6 (minimo 40) e `large_file_lines` per 0,6 (minimo 300). Vale solo in AUTO.

Una modalità esplicita scelta dall'utente viene applicata esattamente come configurata: nessun cambio di attività, nessuna regola di pressione, nessun adattamento.

## Regole adattive

`adaptive-engine` mantiene un registro mobile per (modulo, famiglia), per esempio (`terminal-optimizer`, `pip`) oppure (`intelligent-file-reader`, `reread`). Le regole sono locali e deterministiche e agiscono solo in AUTO.

| Regola | Condizione | Effetto |
|---|---|---|
| R1 bassa resa | almeno `adaptive.min_samples` (8) osservazioni e risparmio sotto `adaptive.min_saving_pct` (5%) | la famiglia viene esclusa (bypass): il filtro non viene eseguito |
| R2 segnale di qualità | recuperi divisi per osservazioni sopra `adaptive.max_recovery_rate` (0,3) | l'ottimizzazione viene ammorbidita di un livello per quella famiglia (`level_delta` -1, al massimo -2) |
| R3 nuova prova | `adaptive.reprobe_after` (50) chiamate saltate su una famiglia esclusa | la famiglia viene riprovata con una finestra di misura nuova |

Un recupero è l'unico segnale di perdita di qualità misurabile in locale: `tm raw <id>`, oppure la ripetizione di una chiamata dopo un avviso. I contatori vengono dimezzati dopo 200 osservazioni, così la finestra resta recente.

## Disposizione dei dati

```
~/.tokenmaster/                         (override: TOKENMASTER_HOME)
|-- config.json                         configurazione globale
|-- statusline/<session>.json           % reale di contesto e % dei limiti (cache)
|-- statusline/last.json
|-- statusline-previous.json            status line precedente, se concatenata
|-- install-report-<timestamp>.md
|-- backups/<timestamp>/                copia di settings.json + manifest.json
|-- logs/tokenmaster.log                (+ tokenmaster.log.1)
`-- projects/<id>/                      id = primi 16 caratteri hex di SHA-256(percorso del progetto)
    |-- meta.json                       percorso e nome del progetto
    |-- config.json                     configurazione di progetto
    |-- tm.db                           SQLite: eventi, stato, memoria, indice, checkpoint, piani
    `-- raw/<n>.txt                     output completi dei comandi (oscurati, con scadenza)
```

La radice del progetto è la directory antenata più vicina che contiene `.git`, altrimenti la directory di lavoro. Nulla viene scritto nel repository.

## Limiti noti del progetto

- Gli hook non possono cambiare il modello della sessione; il router raccomanda e i subagent `tm-scout` (haiku) e `tm-worker` (sonnet) effettuano l'instradamento.
- Ogni hook è un nuovo processo Python (vedi [benchmarks.md](benchmarks.md) per l'overhead misurato).
- I comandi degli hook richiedono una shell POSIX.
- La ricerca è FTS5/BM25; la ricerca semantica o per embedding non è implementata.
