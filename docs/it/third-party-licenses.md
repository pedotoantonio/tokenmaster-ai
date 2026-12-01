# Licenze di terze parti

## Sintesi

- TokenMaster AI è distribuito con licenza Apache-2.0 (vedi `LICENSE` nella radice del repository). Autore: Antonio Pedoto.
- Ha zero dipendenze a runtime: usa solo la libreria standard di Python (Python 3.9 o successivo) e l'estensione SQLite FTS5 inclusa in Python.
- Nessun codice di terze parti è incluso, incorporato, incapsulato o copiato.
- Non vengono distribuiti né server MCP né binari.

## Progetti studiati

I seguenti progetti sono stati studiati per trarne idee durante la progettazione di TokenMaster. Solo idee: nessun codice sorgente è stato copiato da alcuno di essi, e TokenMaster reimplementa ciò che usa. Le licenze sono elencate come erano note al momento della preparazione della versione 1.0.0; verificare i termini attuali di ciascun progetto. Il file di avvisi distribuito con il codice è `THIRD_PARTY_LICENSES.md` nella radice del repository; in caso di differenze prevale quel file.

| Progetto | Licenza | Area correlata di TokenMaster |
|---|---|---|
| Caveman | Apache-2.0 (dalla v3) | stile delle risposte (`response-compression`) |
| RTK | Apache-2.0 per la CLI; engine/proxy sotto BUSL-1.1 | filtro dell'output dei comandi (`terminal-optimizer`) |
| Context Mode | Elastic License 2.0 (solo idee) | indicizzazione di output grandi (`context-manager`, `intelligent-file-reader`) |
| ccusage | MIT | uso dai transcript (`token-analytics`) |
| claude-mem | Apache-2.0 | memoria di progetto (`project-memory`) |
| codebase-memory-mcp | MIT | indice del codice (`codebase-intelligence`) |
| aider repo-map | Apache-2.0 | mappa del repository (`tm index map`) |
| Serena | GPL-3.0 (applicazione) | navigazione a livello di simboli (`codebase-intelligence`) |
| claude-context | MIT | ricerca nel codice (`codebase-intelligence`) |
| claude-code-router | MIT | raccomandazione del modello (`model-router`) |

Note sulle licenze restrittive:

- Context Mode è sotto Elastic License 2.0 e parti di RTK sono sotto BUSL-1.1. Non si è fatto affidamento su nessuna delle due licenze: sono state considerate solo idee descritte pubblicamente e nulla è stato derivato dal loro codice sorgente.
- Serena è distribuito sotto GPL-3.0. Nessun codice GPL è incluso in TokenMaster né collegato da esso.

## Differenze di progetto

TokenMaster non è un fork né un wrapper di questi strumenti e se ne differenzia volutamente in tre punti:

- L'output dei comandi viene filtrato dopo l'esecuzione tramite l'hook PostToolUse e `updatedToolOutput`. I comandi non vengono mai riscritti e i permessi non vengono toccati.
- Non viene distribuito alcun server MCP, perché gli schemi degli strumenti aggiungerebbero un costo fisso a ogni contesto.
- Il blocco di stile delle risposte viene iniettato una volta per contesto, senza promemoria a ogni turno.

## Rilevamento di altri strumenti

`adapters/external.py` si limita a rilevare Caveman, RTK e Context Mode (cercando una cartella di skill, il nome di un plugin installato, un binario nel `PATH` o un riferimento a un hook in `settings.json`), affinché l'installer e `tm doctor` possano avvisare quando due ottimizzatori agiscono sullo stesso contenuto. Non li esegue, non li modifica e non li configura.

## Pacchetti facoltativi

L'adapter Tree-sitter sperimentale (`adapters/treesitter_adapter.py`) viene usato solo se l'utente ha installato personalmente uno dei pacchetti di grammatiche `tree_sitter_language_pack` o `tree_sitter_languages`. Non sono richiesti, non sono inclusi e non vengono installati da TokenMaster, e hanno licenze proprie. L'adapter non è stato verificato nell'ambiente di rilascio della 1.0.0.

## Valori di terze parti

Il benchmark offline cita valori pubblicati per tre strumenti. Sono dichiarati dagli autori di quegli strumenti e non sono stati riprodotti: gli strumenti non erano installati e non è stato eseguito alcun benchmark A/B dal vivo contro di essi.

| Strumento | Valore citato | Fonte come citata |
|---|---|---|
| Caveman | voce concisa circa il 3% più corta rispetto a una semplice istruzione "answer concisely"; insieme di regole di circa 1.160 token di input | project README/benchmarks (author-reported) |
| RTK | 60–90% dei byte dell'output di Bash sui comandi supportati (stima byte/4) | project docs (author-reported) |
| Context Mode | mediana del 99,4% dei byte di output sulle righe di almeno 10 KB; +2,2% di costo totale su sei attività brevi (issue #1426) | project benchmark and issue tracker (author-reported) |

## Marchi

Claude e Claude Code sono prodotti di Anthropic. I nomi dei progetti citati appartengono ai rispettivi titolari. La loro menzione non implica approvazione o affiliazione.
