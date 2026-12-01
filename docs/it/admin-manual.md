# Manuale dell'amministratore

Procedure operative per chi installa e mantiene TokenMaster AI su una o più macchine.

## Distribuzione

1. Eseguire l'installer in dry run e leggere il report: `./install.sh --dry-run`.
2. Installare con lo scope desiderato: `./install.sh --scope user` (vedi [installation.md](installation.md)).
3. Avviare una nuova sessione ed eseguire `/tokenmaster-ai:tokenmaster doctor`.
4. Lasciare la modalità su `auto` per i primi giorni e controllare `tm stats` e `tm adaptive`.

I valori predefiniti del team possono essere distribuiti nel repository come `.tokenmaster.json`. Il file è letto come dato non attendibile e può impostare solo queste chiavi di primo livello: `mode`, `index`, `terminal`, `reader`, `dedupe`, `memory`, `checkpoint`. Non può modificare dashboard, status line, logging o l'attivazione dei moduli. L'impostazione di progetto o globale dell'utente per la stessa chiave lo sovrascrive o ne sta alla base, come descritto in [configuration.md](configuration.md).

## Coesistenza con altri ottimizzatori

`tm doctor` e l'installer rilevano tre strumenti e avvisano quando due ottimizzatori agirebbero sullo stesso contenuto:

| Strumento rilevato | Si sovrappone a | Consiglio stampato |
|---|---|---|
| Caveman (skill o plugin) | `response-compression` | `tm modules disable response-compression --global` mentre la modalità Caveman è attiva |
| RTK (binario o hook) | `terminal-optimizer` | mantenere l'hook di RTK oppure `tm modules disable terminal-optimizer --global` |
| Context Mode (plugin) | `context-manager`, `intelligent-file-reader` | disabilitare uno dei due plugin oppure `tm modules disable intelligent-file-reader --global` |

Il rilevamento è in sola lettura. TokenMaster non include, non incapsula e non modifica questi strumenti.

## Dati e conservazione

Tutto si trova in `~/.tokenmaster/` (modificabile con `TOKENMASTER_HOME`). C'è un database SQLite per progetto. Nulla viene scritto nel repository e non esiste telemetria.

| Dato | Posizione | Conservazione |
|---|---|---|
| Configurazione globale | `config.json` | finché non viene modificata |
| Database di progetto | `projects/<id>/tm.db` | fino al reset |
| Output grezzi dei comandi | `projects/<id>/raw/<n>.txt` | `terminal.raw_retention_days` (7); pulizia ogni 20 output salvati |
| Checkpoint | in `tm.db` | i `checkpoint.keep` (30) più recenti |
| Memoria | in `tm.db` | fino all'eliminazione, o alla scadenza della singola voce |
| Log | `logs/tokenmaster.log` | rotazione a 1 MB, un file precedente (`tokenmaster.log.1`) |
| Backup e report dell'installer | `backups/<timestamp>/`, `install-report-*.md` | fino all'eliminazione |
| Cache della status line | `statusline/<session>.json`, `last.json` | sovrascritta |

`<id>` corrisponde ai primi 16 caratteri esadecimali dello SHA-256 del percorso del progetto; `projects/<id>/meta.json` contiene percorso e nome.

Backup: copiare `~/.tokenmaster/` quando nessuna sessione è in esecuzione. La sola memoria si esporta con `tm memory export memory.json` e si ripristina con `tm memory import memory.json` (i segreti vengono rifiutati all'importazione).

## Procedure di routine

Controllo dello stato:

```
tm doctor            # codice di uscita 1 quando un controllo fallisce
tm doctor --json
```

Esaminare le decisioni del motore adattivo (solo in modalità AUTO):

```
tm adaptive          # per modulo/famiglia: campioni, % di risparmio, recuperi, stato, delta di livello
tm adaptive reset
```

Audit dei server MCP (sola lettura, non modifica mai la configurazione, non stampa mai valori di `env` o header):

```
tm mcp --days=30
```

Disabilitare o abilitare un modulo:

```
tm modules                       # elenco con on/off
tm modules disable duplicate-prevention
tm modules enable duplicate-prevention --global
```

Il security guardian non può essere disabilitato.

Reset dei dati del progetto corrente (tutti richiedono `--yes`):

| Comando | Elimina |
|---|---|
| `tm reset stats --yes` | eventi e cache dell'uso |
| `tm reset adaptive --yes` | decisioni adattive apprese |
| `tm reset cache --yes` | tracciamento di duplicati/letture e output grezzi |
| `tm reset index --yes` | indice del codice e dei documenti |
| `tm reset config --yes` | impostazioni di progetto (`--global` per quelle globali) |
| `tm reset all --yes` | tutto quanto sopra; la memoria è conservata |
| `tm memory wipe --yes` | memoria di progetto |

I reset usano `secure_delete` e `VACUUM` di SQLite.

Alzare il livello di log durante un'indagine, poi ripristinarlo:

```
tm config set logging.level debug --global
tm config set logging.level warn --global
```

## Dashboard

La dashboard è spenta finché non viene avviata:

```
tm dashboard --once [--port N]
```

Stampa un URL contenente un token casuale valido solo per quell'esecuzione, si lega a `127.0.0.1` (porta predefinita 8765) e non effettua chiamate a modelli. Mostra uso, risparmi, moduli, tabella adattiva, memoria, log, benchmark salvato, informazioni di doctor e di aggiornamento, e può cambiare modalità, attivare o disattivare un modulo, eliminare una voce di memoria e ricostruire l'indice. Si ferma con Ctrl+C. Dettagli in [security.md](security.md).

## Aspettative sulle prestazioni

Ogni hook è un processo Python separato. Nell'esecuzione di benchmark salvata, sulla macchina di sviluppo Windows 11, la mediana è stata di 189–278 ms per chiamata hook, contro 70,6 ms per il solo avvio dell'interprete; i tempi variano da un'esecuzione all'altra (vedi [benchmarks.md](benchmarks.md)). Il motore smette di invocare i moduli quando viene superato `hooks.time_budget_ms` (1500), tranne a SessionStart. I timeout degli hook in `hooks/hooks.json` sono 15 s per SessionStart e 10 s per gli altri.

## Arresto di emergenza

- Un progetto: `tm off`.
- Una shell o un job di CI: `TOKENMASTER_DISABLE=1` (l'hook esce immediatamente).
- Tutto: disinstallare, vedi [uninstallation.md](uninstallation.md).

Gli hook escono sempre con 0. In caso di qualsiasi errore interno TokenMaster non produce output e Claude Code si comporta come se il plugin non fosse installato.
