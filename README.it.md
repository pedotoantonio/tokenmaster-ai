# TokenMaster AI

**Intelligent Adaptive Token Optimization System per Claude Code** · v1.0.0 · Apache-2.0 · di Antonio Pedoto
[English](README.md) · [Descrizione del sistema](SYSTEM_OVERVIEW.md) · [Documentazione](docs/it/README.md)

TokenMaster è un unico plugin per Claude Code con un unico motore che decide, in locale e in modo deterministico, quando
risparmiare token conviene e quando no. Tiene fuori dalla conversazione l'output rumoroso degli strumenti, le letture
ripetute e il contesto perso, e si fa da parte ogni volta che un'ottimizzazione potrebbe nascondere qualcosa che serve.

La qualità del risultato ha sempre priorità sul risparmio.

## Cosa fa

| Ambito | Modulo | In pratica |
|---|---|---|
| Output dei comandi | terminal-optimizer | `pip`, `npm`, test, build, Docker, log: il rumore di avanzamento viene ripiegato, errori e riepiloghi restano, l'output completo è a un `tm raw <id>` di distanza |
| Lettura dei file | intelligent-file-reader, duplicate-prevention | un file invariato letto due volte, o la stessa ricerca ripetuta senza modifiche, viene segnalato una sola volta; i file molto grandi ricevono prima un indice |
| Ricerca nel codice | codebase-intelligence | indice incrementale di simboli, import e testo: `tm index search`, `symbol`, `outline`, `map` |
| Documenti estesi | context-manager | indice FTS locale; si recupera solo la sezione necessaria |
| Continuità | session-recovery, task-planner, project-memory | i checkpoint sopravvivono alla compattazione; blocco di ripresa compatto; memoria per progetto ricercabile |
| Risposte | response-compression | un blocco di stile da 60–130 token, inserito una volta per contesto |
| Modelli | model-router | raccomandazione deterministica del livello e subagent `tm-scout` (Haiku) e `tm-worker` (Sonnet) |
| Analisi | token-analytics, mcp-optimizer | consumi reali dalle trascrizioni, risparmi stimati, audit MCP in sola lettura |
| Controllo | adaptive-engine, security-guardian | misura ogni strategia per famiglia di comandi e disattiva ciò che non rende; blocca ciò che è rischioso |

## Scelte progettuali diverse dagli strumenti simili

- **I comandi non vengono mai riscritti.** L'output è filtrato dopo l'esecuzione tramite il campo ufficiale
  `updatedToolOutput` di `PostToolUse`: riga di comando, exit status e regole di permesso restano intatti.
- **Nessun server MCP.** Gli schemi degli strumenti costano contesto a ogni richiesta; TokenMaster usa hook e una CLI (`tm`).
- **Nessun promemoria a ogni turno.** Il blocco di stile viene inserito una volta per contesto.
- **Avvisa una volta, non blocca mai due volte.** Una chiamata Read/Grep/Glob/Bash rifiutata riesce sempre se ripetuta.
- **I comandi falliti non vengono mai toccati**, e l'output di `cat` / `grep` / `git diff` / SQL viene solo ripulito.
- **Zero dipendenze.** Libreria standard di Python 3.9+ e SQLite FTS5. Nessuna telemetria, rete o proxy.

## Installazione

```sh
git clone https://github.com/pedotoantonio/tokenmaster-ai.git && cd tokenmaster-ai
./install.sh --dry-run          # mostra ogni passo, non modifica nulla
./install.sh                    # ambito utente; aggiungi --statusline per la status line
```

Windows: `.\install.ps1` (per gli hook serve Git for Windows). Alternativa manuale:

```sh
claude plugin marketplace add /percorso/di/tokenmaster-ai
claude plugin install tokenmaster-ai@tokenmaster
```

Prova per una sola sessione senza installare: `claude --plugin-dir /percorso/di/tokenmaster-ai`.

## Utilizzo

```
/tokenmaster-ai:tokenmaster            stato
/tokenmaster-ai:tokenmaster eco        cambia modalità (auto, eco, lite, balanced, aggressive, maximum,
                                       development, debug, documentation, security, research, architect, off)
/tokenmaster-ai:tokenmaster stats      consumi reali + risparmi stimati
/tokenmaster-ai:tokenmaster doctor     autodiagnosi
```

Tutto è disponibile anche da shell come `tm <comando>` (`tm help`).

## Risultati misurati (benchmark offline, questo repository)

`tm benchmark` fa passare nei filtri un corpus sintetico di 16 output di comandi realistici. Ogni modalità deve superare
un controllo di qualità: nessuna riga marcata come essenziale (errori, test falliti, riepiloghi) può andare persa.

| Modalità | Token di output strumenti esclusi (stima) | Controllo qualità |
|---|---:|---|
| lite | 36,5% | superato |
| auto / balanced / eco | 84,3% | superato |
| aggressive | 88,5% | superato |
| maximum | 91,2% | superato |
| debug | 21,4% | superato |
| security | 10,0% | superato |

Un carico di lavoro simulato (letture, riletture, ricerche, build, test), eseguito attraverso gli hook reali: 63,4% dei token di output esclusi in AUTO, 77,9% in ECO.

Come leggere questi numeri: sono stime (~4 caratteri per token) sul **solo output degli strumenti**, da un corpus
sintetico. Una sessione reale contiene anche prompt, ragionamento, modifiche e contesto in cache che TokenMaster non
tocca: il risparmio sull'intera sessione è più basso e dipende dal lavoro svolto. Non è una riduzione garantita della
quota dell'abbonamento. Usa `tm stats` per i tuoi dati. Non è stato eseguito alcun confronto dal vivo con altri
strumenti; vedi [benchmark](docs/it/benchmarks.md).

## Limiti da conoscere

- Ogni hook è un breve processo Python: circa 160–280 ms per chiamata sulla macchina di sviluppo Windows 11, a seconda dell'interprete Python (40–75 ms sono il solo avvio dell'interprete).
- Gli hook non possono cambiare il modello di una sessione in corso; il router raccomanda, i subagent instradano.
- I linguaggi diversi da Python sono indicizzati con espressioni regolari (adattatore Tree-sitter opzionale e sperimentale).
- La ricerca è lessicale (FTS5/BM25); non c'è ricerca semantica basata su embedding.

## Sviluppo

```sh
python3 -m unittest discover -s tests     # 79 test
python3 scripts/tm.py benchmark --save
python3 scripts/package.py build          # zip + sha256 + checksum
```

Vedi [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) e
[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
