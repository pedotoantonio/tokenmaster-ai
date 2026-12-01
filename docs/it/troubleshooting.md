# Risoluzione dei problemi

Iniziare con:

```
tm doctor
```

Riporta ogni controllo come OK, FAIL, WARN o INFO, esegue un vero ciclo hook in una directory dati isolata e ne stampa la latenza. Fuori da Claude Code usare `python3 <repository>/scripts/tm.py doctor`.

## Sintomi e soluzioni

| Sintomo | Causa e soluzione |
|---|---|
| L'output sembra troncato e manca qualcosa | Usare `tm raw <id>` (l'id è nella riga finale), oppure `tm raw <id> --grep <regex>` / `--lines A-B` |
| `raw output N not found (expired or never stored)` | Gli output grezzi scadono dopo `terminal.raw_retention_days` (7); rieseguire il comando |
| Una chiamata Read, Grep, Glob o Bash è stata rifiutata da TokenMaster | Ripetere la stessa identica chiamata: la seconda volta passa sempre |
| I rifiuti non sono desiderati per questo lavoro | `tm debug` oppure `tm security` (nessun avviso sui duplicati), oppure `tm modules disable duplicate-prevention` / `intelligent-file-reader` |
| Lo stile delle risposte non è cambiato dopo il cambio di modalità | Le regole di stile vengono iniettate all'avvio della sessione e dopo la compattazione; avviare una nuova sessione o compattare |
| Non viene ottimizzato nulla | Controllare `tm status`: la modalità può essere `off`, può essere impostato `TOKENMASTER_DISABLE=1`, oppure l'output è sotto `terminal.min_chars` (1200) |
| La modalità è diversa da quella appena impostata | `TOKENMASTER_MODE` sovrascrive la configurazione; un'impostazione di progetto sovrascrive quella globale. `tm <mode>` stampa la modalità effettiva |
| Gli hook non vengono eseguiti su Windows | I comandi degli hook richiedono una shell POSIX: installare Git for Windows. `tm doctor` mostra `bash available for hooks` |
| `tm` non viene trovato nel proprio terminale | `tm` è solo nel `PATH` dello strumento Bash. Usare `python3 <repository>/scripts/tm.py ...` (su Windows: `python <repository>\scripts\tm.py ...`) |
| L'indice è vuoto o non aggiornato | `tm index build`, oppure `tm index build --full` per ricostruirlo da zero |
| `tm index search` non trova nulla in un file atteso | Il file può essere escluso: più grande di `index.max_file_bytes`, ignorato da git, file di lock o generato, oppure percorso sensibile |
| Simboli mancanti o intervalli errati per codice non Python | I linguaggi diversi da Python usano espressioni regolari; gli intervalli sono approssimativi |
| `tm stats` mostra "not available" per l'uso reale | Nessun transcript di questo progetto è stato trovato per il periodo in `~/.claude/projects` (o `CLAUDE_CONFIG_DIR`) |
| `context: n/a` in `tm status` | La percentuale reale di contesto proviene dalla status line di TokenMaster; installarla con l'opzione `--statusline` dell'installer |
| La status line precedente è scomparsa | È concatenata dopo quella di TokenMaster; controllare `tm config get statusline.chain`. La disinstallazione la ripristina |
| `tm update --verify` riporta `checksums.json is missing or unreadable` | La copia non ha `marketplace/checksums.json`; generarlo con `python3 scripts/package.py checksums` in un checkout attendibile |
| `doctor` avvisa di ottimizzatori sovrapposti | Un altro strumento agisce sullo stesso contenuto; seguire il consiglio stampato (vedi [admin-manual.md](admin-manual.md)) |
| `doctor` avvisa `hook latency < 1000 ms` | L'avvio di Python è lento su questa macchina; gli hook funzionano comunque, ogni chiamata richiede solo più tempo |
| `module X is disabled` | `tm modules enable X` |
| Dashboard: `cannot listen on ...` | La porta è occupata: `tm dashboard --once --port N` |
| La dashboard mostra una pagina 403 | Aprire l'URL completo stampato nel terminale; contiene il token di accesso |
| Voce di memoria rifiutata | Corrisponde a un pattern di segreto, oppure il contenuto supera i 4000 caratteri: salvare un riassunto e un riferimento a file |

## Disattivazione rapida

| Ambito | Comando |
|---|---|
| Una sessione o shell | `TOKENMASTER_DISABLE=1` |
| Questo progetto | `tm off` |
| Tutti i progetti | `tm off --global` (i progetti con una propria modalità la mantengono) |

## Log

```
tm config set logging.level debug --global
```

Il file di log è `~/.tokenmaster/logs/tokenmaster.log`. Gli errori interni a un hook vengono scritti lì e non sono mai mostrati a Claude Code. Al termine riportare il livello a `warn`.

## Ripartire da zero

```
tm reset all --yes        # statistiche, dati adattivi, cache, indice, impostazioni di progetto
tm memory wipe --yes      # memoria di progetto (conservata da reset all)
```

I dati si trovano in `~/.tokenmaster/` (override con `TOKENMASTER_HOME`).

## Segnalare un problema

Includere l'output di `tm doctor`, `tm status`, le righe pertinenti del file di log e, per i problemi dei filtri, il comando, la riga finale e se `tm raw <id>` mostrava il testo mancante.
