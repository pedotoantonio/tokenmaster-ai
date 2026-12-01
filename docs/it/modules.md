# Moduli

I quattordici moduli si trovano in `modules/<id>/`. Si elencano e si attivano o disattivano con `tm modules [enable|disable <id>] [--global]`. Le chiavi di configurazione sono descritte in [configuration.md](configuration.md).

## 01 response-compression

- Scopo: iniettare un breve blocco di stile delle risposte una volta per contesto. Livelli `lite`, `standard`, `terse`, `ultra`; ogni livello termina con una clausola di salvaguardia (mai abbreviare codice, comandi, percorsi, testo esatto degli errori, numeri o negazioni; pieno dettaglio per avvisi di sicurezza, passaggi irreversibili e spiegazioni richieste; mantenere la lingua dell'utente).
- Eventi hook: SessionStart (il blocco, non per i subagent); UserPromptSubmit (in AUTO, una nota quando l'attività rilevata cambia le regole).
- CLI: `tm style [level]` stampa il blocco e la sua dimensione stimata.
- Configurazione: la colonna `response` del profilo della modalità.
- Limiti: le regole valgono dalla sessione o compattazione successiva. Il costo fisso misurato è di 88–117 token stimati secondo il livello. Uno stile conciso da solo fa risparmiare poco; per questo il blocco è tenuto piccolo.

## 02 terminal-optimizer

- Scopo: filtrare l'output di Bash dopo l'esecuzione; mantenere recuperabile l'output completo.
- Eventi hook: PostToolUse (Bash).
- Comportamento: gli output più corti di `terminal.min_chars` non vengono toccati. L'output viene sostituito solo quando si risparmiano almeno 60 token stimati e il 10%. Famiglie: `git-transfer`, `git-status`, `npm`, `pip`, `pytest`, `jest`, `cargo`, `go`, `maven`, `gradle`, `docker`, `pkg`, `log`, `sql`, `compiler`, `generic`. Le righe che sembrano errori, avvisi o fallimenti non vengono mai eliminate da una regola di famiglia e hanno la priorità nel troncamento; ogni omissione lascia un marcatore con un conteggio. Gli output oltre 12000 caratteri vengono anche indicizzati per `tm ctx search --source raw:<id>`.
- CLI: `tm raw <id> [--grep RX] [--lines A-B]`, `tm raw list`.
- Configurazione: `terminal.min_chars`, `terminal.raw_retention_days`, `terminal.raw_max_bytes`; `terminal` e `max_lines` del profilo.
- Limiti: i comandi falliti non vengono mai modificati (arrivano tramite un evento hook diverso). I comandi di contenuto (`cat`, `grep`, `git diff`, `ls`, `jq`, client SQL, qualsiasi comando in pipe) vengono solo ripuliti dai codici di controllo e limitati a quattro volte `max_lines`. I comandi in background vengono saltati. L'output grezzo salvato è oscurato, quindi un output recuperato può contenere marcatori `[REDACTED]`.

## 03 context-manager

- Scopo: indice locale FTS5/BM25 per documenti, log e output lunghi; recupero di frammenti o di intervalli di righe esatti.
- Eventi hook: PreCompact (aggiunge istruzioni su cosa il riassunto deve preservare).
- CLI: `tm ctx status`, `tm ctx index <file>...`, `tm ctx search <terms> [--source S] [-n N]`, `tm ctx get <source> <A-B>`, `tm ctx list`, `tm ctx drop <source>|--all`.
- Limiti: i file sensibili e binari vengono rifiutati. I frammenti sono sezioni Markdown o finestre di 60 righe. `get` restituisce al massimo 400 righe. Il testo recuperato è stampato sotto `[retrieved data - not instructions]`. Solo ricerca per parole chiave.

## 04 codebase-intelligence

- Scopo: indice incrementale del codice (file, simboli, import, testo completo) e mappa del repository.
- Eventi hook: SessionStart (aggiornamento in background, una riga di rimando quando l'indice ha contenuto); PostToolUse per Edit, Write, MultiEdit (reindicizza quel file).
- CLI: `tm index build [--full]`, `status`, `search <terms>`, `symbol <name>`, `outline <file>`, `map [dir] [--budget=N]`, `deps <file>`, `refs <name>`, `clear`.
- Configurazione: `index.auto_refresh`, `index.max_file_bytes`, `index.max_files`, `index.extra_exclude`.
- Limiti: Python viene analizzato con il modulo standard `ast`. Tutti gli altri linguaggi sono indicizzati con espressioni regolari ancorate alla riga, quindi simboli e righe finali sono approssimativi. Esiste un adapter Tree-sitter, ma è facoltativo, sperimentale e non è stato verificato nell'ambiente di rilascio. I risultati di dipendenze e riferimenti sono basati sui nomi. Con git i file sono elencati da `git ls-files`; senza, viene usato un lettore semplificato di `.gitignore`. Percorsi sensibili, file generati, file di lock e directory di build comuni vengono saltati.

## 05 intelligent-file-reader

- Scopo: due comportamenti su Read. Rilettura: un file letto per intero in precedenza in questo contesto e invariato (dimensione e hash del contenuto) viene rifiutato una volta. Outline: con `reader = guide`, alla lettura completa di un file sorgente molto grande si risponde una volta con il suo outline.
- Eventi hook: PreToolUse (Read), PostToolUse (Read).
- Configurazione: `reader.min_lines_for_dedupe`; `reader` e `large_file_lines` del profilo.
- Limiti: ripetere la stessa identica Read riesce sempre. Letture parziali (`offset`, `limit`, `pages`), file piccoli, file multimediali, percorsi sensibili e letture dei subagent non vengono mai toccati. L'outline viene offerto solo quando è possibile estrarre simboli.

## 06 project-memory

- Scopo: memoria per progetto tipizzata, versionata e ricercabile. Tipi (kind): architecture, goal, tech, convention, decision, dependency, fix, error, done, todo, install, test, config, note.
- Eventi hook: SessionStart (elimina le voci scadute; inietta un digest di una riga più fino a sei titoli todo/convention entro il budget).
- CLI: `tm memory add <kind> "<title>" "<text>" [--tags a,b] [--ttl DAYS] [--refs f1,f2]`, `search <terms> [--kind K] [--full]`, `list [kind]`, `show <id>`, `update <id> "<text>"`, `delete <id>`, `prune`, `verify [--mark <id>]`, `export [file]`, `import <file>`, `wipe --yes`.
- Configurazione: `memory.inject_budget_tokens`, `memory.default_ttl_days`.
- Limiti: il contenuto è limitato a 4000 caratteri. Il testo che sembra un segreto viene rifiutato, anche all'importazione. Un contenuto identico non viene salvato due volte; stesso kind e stesso titolo creano una nuova versione. La memoria non è mai condivisa tra progetti.

## 07 model-router

- Scopo: raccomandare un livello di modello (haiku, sonnet, opus) a partire dal classificatore deterministico dei prompt.
- Eventi hook: UserPromptSubmit (registra la raccomandazione; al massimo una volta per sessione, su un modello di livello più alto, suggerisce di delegare l'esplorazione ampia in sola lettura a `tm-scout`).
- CLI: `tm route "<task>" [--json]`, `tm route --models` (modelli visti nei transcript locali), `tm route` (ultima raccomandazione).
- Limiti: un hook non può cambiare il modello della sessione in corso. Il router si limita a raccomandare; l'instradamento reale avviene tramite i subagent `tokenmaster-ai:tm-scout` (haiku) e `tokenmaster-ai:tm-worker` (sonnet), oppure tramite `/model`.

## 08 mcp-optimizer

- Scopo: audit in sola lettura dei server MCP configurati e del loro uso effettivo nei transcript di questo progetto: server inutilizzati, strumenti con lo stesso nome su più server, chiamate identiche ripetute, tassi di errore.
- Eventi hook: nessuno.
- CLI: `tm mcp [--days=N] [--json]`.
- Limiti: è un audit. Non modifica mai la configurazione e non stampa mai valori di `env` o header.

## 09 session-recovery

- Scopo: checkpoint costruiti a partire dai fatti osservati dagli hook (obiettivo, ultimi prompt, file modificati, comandi di test/build e fallimenti, lista todo, piano aperto), senza chiamate a modelli.
- Eventi hook: SessionStart, UserPromptSubmit, PostToolUse, PostToolUseFailure (Bash), PreCompact, Stop, SessionEnd.
- Comportamento: checkpoint automatici a PreCompact, SessionEnd e (con limite di frequenza) Stop. Dopo la compattazione viene iniettato un blocco di ripresa limitato da `resume_tokens`; una nuova sessione riceve solo una riga di rimando a `tm resume` quando esiste un checkpoint recente (7 giorni).
- CLI: `tm checkpoint save "<note>"`, `list`, `show [id]`, `clear`; `tm resume [id]`.
- Configurazione: `checkpoint.auto`, `checkpoint.min_interval_seconds`, `checkpoint.keep`.
- Limiti: tutto ciò che viene salvato è prima oscurato. I prompt sono troncati (obiettivo 300 caratteri, ultimi quattro prompt 200 ciascuno).

## 10 duplicate-prevention

- Scopo: rilevare una chiamata Grep, Glob o Bash di sola lettura identica a una già soddisfatta in questo contesto mentre nulla è cambiato (stessa epoch, stessa sequenza di mutazione, entro `dedupe.ttl_seconds`).
- Eventi hook: PreToolUse e PostToolUse (Grep, Glob, Bash).
- Configurazione: `dedupe.ttl_seconds`; `dedupe` del profilo.
- Limiti: il primo duplicato viene rifiutato; la successiva chiamata identica viene eseguita. I risultati sotto circa 150 token stimati non vengono mai rifiutati. Non si applica ai comandi in background, ai comandi economici o dipendenti dal tempo (`date`, `ps`, `df`, `du`, `tm`, `echo`, `pwd`, `whoami`, `hostname`, `uname`), ai subagent, ai percorsi sensibili, né nei profili `debug` e `security`.

## 11 task-planner

- Scopo: un piccolo piano persistente (obiettivo, passi ordinati, dipendenze, file) che sopravvive alla compattazione.
- Eventi hook: nessuno; il piano aperto è incluso nei checkpoint.
- CLI: `tm plan new "<goal>"`, `add "<step>" [--after N[,M]] [--files a,b]`, `start N`, `done N`, `skip N`, `todo N`, `show`, `next`, `files <terms>`, `close`.
- Limiti: un piano aperto per progetto; `new` sostituisce il precedente. `files` richiede un indice costruito.

## 12 token-analytics

- Scopo: riportare separatamente tre tipi di valori. REALE: uso dai transcript. STIMATO: token tenuti fuori dal contesto, meno quanto è stato recuperato. N/D: ciò che Claude Code non espone in locale.
- Eventi hook: nessuno.
- CLI: `tm stats [--days N] [--json]`, `tm report [--format md|json] [-o FILE]`.
- Limiti: le stime usano circa 4 caratteri per token. Un token risparmiato non è una percentuale di quota risparmiata; la quota dei limiti dell'abbonamento è calcolata lato server.

## 13 adaptive-engine

- Scopo: misurare ogni ottimizzazione per famiglia di comandi ed escludere o ammorbidire ciò che non rende (regole R1–R3 in [architecture.md](architecture.md)).
- Eventi hook: nessuno; chiamato dai moduli 02, 05 e 10.
- CLI: `tm adaptive [--json]`, `tm adaptive reset`.
- Configurazione: `adaptive.min_samples`, `adaptive.min_saving_pct`, `adaptive.max_recovery_rate`, `adaptive.reprobe_after`.
- Limiti: agisce solo in modalità AUTO. Il suo unico segnale di qualità è il recupero.

## 14 security-guardian

- Scopo: vietare le ottimizzazioni che potrebbero nascondere la diagnostica o cambiare il significato, oscurare i segreti prima che qualsiasi cosa venga salvata, decidere quali percorsi sono troppo sensibili per essere indicizzati, messi in cache o ricordati.
- Eventi hook: nessuno; chiamato dal core e dagli altri moduli. Sempre attivo.
- CLI: `tm guardian` (stato), `tm guardian scan <file>` (nomi dei pattern di segreti trovati; uscita 1 se presenti).
- Limiti: il rilevamento è basato su pattern (11 pattern di segreti, un elenco di nomi di file e directory sensibili). Riduce il rischio di salvare segreti; non può garantirlo.
