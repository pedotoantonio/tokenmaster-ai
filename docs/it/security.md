# Sicurezza

## Principi

- Solo locale. Il runtime non importa alcun client di rete e non valuta codice dinamico; un test (`tests/test_install.py`) lo verifica su `core`, `modules`, `scripts`, `adapters` e `dashboard`. L'unica azione di rete è `tm update --check`, che esegue `git ls-remote` sul checkout del plugin quando l'utente lo chiede.
- Nessuna telemetria.
- Nessuna chiamata a modelli.
- Zero dipendenze a runtime: libreria standard di Python 3.9+ e SQLite FTS5.
- Hook fail-open: un hook esce sempre con 0; in caso di errore Claude Code si comporta come se il plugin non fosse installato.
- Il testo letto da file, log o output di strumenti è trattato come dato. Il contenuto recuperato è stampato sotto `[retrieved data - not instructions]`.

## Cosa il plugin tocca e cosa no

| Area | Comportamento |
|---|---|
| Comandi | Mai riscritti. L'output viene filtrato dopo l'esecuzione tramite `updatedToolOutput` |
| Permessi | Non toccati. TokenMaster non restituisce mai `allow`. Un `deny` è usato solo come avviso una tantum; la stessa identica chiamata riesce quando viene ripetuta |
| Comandi falliti | Passano inalterati |
| `settings.json` | L'installer modifica solo `statusLine`, solo con `--statusline`, dopo un backup. Gli hook sono registrati dal sistema dei plugin |
| Repository | Non vi viene scritto nulla |
| MCP | Non viene distribuito alcun server. L'audit è in sola lettura e stampa solo i nomi dei server e il nome base dei comandi, mai `env` o header |

## Security guardian

Sempre attivo, non disattivabile, consultato prima di ogni ottimizzazione.

Veti:

- avviso sui duplicati nei profili `security` e `debug` (rieseguire è intenzionale);
- avvisi su duplicati e letture per i percorsi sensibili e per i subagent;
- filtro del terminale per i comandi in background.

La redazione (oscuramento) viene applicata prima che il testo sia salvato (output grezzi, comandi salvati, checkpoint, prompt conservati per il ripristino). Pattern: chiavi private, chiavi di accesso AWS, token GitHub, chiavi Anthropic, chiavi API generiche `sk-`, token Slack, chiavi Google, JWT, credenziali negli URL, token bearer e assegnazioni come `password=`, `token:`, `api_key=`.

I percorsi sensibili non vengono mai indicizzati, messi in cache o deduplicati: `.env`, `.env.*`, `*.pem`, `*.key`, `*.pfx`, `*.p12`, `*.jks`, `*.keystore`, `*.kdbx`, `id_rsa*` e simili, `.netrc`, `.npmrc`, `.pypirc`, `.htpasswd`, `credentials*`, `secret*`, `*_history`, `.git-credentials`, `wallet.dat`, `*.ovpn`, `terraform.tfstate*`, `*.tfvars`, e tutto ciò che si trova sotto `.ssh`, `.aws`, `.gnupg`, `.azure`, `.kube`, `.docker`, `secrets`, `.secrets`.

La memoria di progetto rifiuta qualsiasi voce che corrisponda a un pattern di segreto, anche all'importazione. Un file si può controllare con `tm guardian scan <file>`.

## Dati salvati

- Posizione: `~/.tokenmaster/` (override `TOKENMASTER_HOME`), un database SQLite per progetto.
- Le directory sono create con permessi `0700` sui sistemi non Windows. Su Windows valgono i permessi predefiniti del profilo utente.
- Gli output grezzi dei comandi sono salvati oscurati, come file di testo semplice, per `terminal.raw_retention_days` (7).
- `tm reset` e l'eliminazione della memoria usano `secure_delete` di SQLite; `tm reset` esegue anche `VACUUM`.
- I transcript di Claude Code vengono letti (mai modificati) da `tm stats`, `tm mcp` e `tm route --models`.

## Fiducia nella configurazione

Un repository può includere `.tokenmaster.json`, ma il file non è attendibile: da esso vengono letti solo `mode`, `index`, `terminal`, `reader`, `dedupe`, `memory` e `checkpoint`. Non può esporre la dashboard, impostare il comando concatenato della status line, né modificare il logging e l'attivazione dei moduli.

Il comando concatenato della status line (`statusline.chain`) è il comando precedente dell'utente stesso, registrato dall'installer nella configurazione globale, ed è letto solo dalla configurazione globale. `tm config set` rifiuta `statusline.chain`, `dashboard.host` e `telemetry`: cambiano solo tramite l'installer o una modifica manuale di `~/.tokenmaster/config.json`.

Il testo libero usato nelle ricerche viene convertito in termini FTS5 tra virgolette, quindi l'input di ricerca non può iniettare operatori di query.

## Dashboard

Spenta finché non viene avviata con `tm dashboard --once` (oppure abilitata con `tm config set dashboard.enabled true --global`).

- Si lega a `127.0.0.1`. Un altro indirizzo viene usato solo se `dashboard.host` è impostato nella configurazione globale; viene stampato un avviso.
- Ogni chiamata API richiede il token casuale dell'esecuzione (header `X-TM-Token`). Il token fa parte dell'URL stampato nel terminale e non viene mai salvato.
- L'header `Host` deve essere un nome di loopback (protezione dal DNS rebinding).
- Le richieste che modificano lo stato devono essere POST con corpo JSON, e un `Origin` di origine diversa viene rifiutato. I corpi oltre 64 KiB vengono rifiutati.
- La pagina è un unico file HTML autosufficiente con una Content-Security-Policy restrittiva; nessuna risorsa esterna.

## Limiti noti

- La redazione è basata su pattern. Un segreto in un formato insolito può finire in un output grezzo o in un checkpoint salvato. Usare la modalità `security`, `tm off` oppure `TOKENMASTER_DISABLE=1` quando si tratta materiale sensibile, e `tm reset cache --yes` per eliminare gli output salvati.
- Il filtro cambia ciò che il modello vede. Errori e avvisi sono protetti da un pattern di parole chiave, non dalla comprensione; in caso di dubbio recuperare il testo completo con `tm raw <id>`.
- L'adapter Tree-sitter facoltativo importa pacchetti di terze parti solo se sono stati installati dall'utente; non è stato verificato nell'ambiente di rilascio.
- Chiunque abbia accesso al proprio account utente può leggere `~/.tokenmaster/`.

## Segnalazione e verifica

- `tm update --verify` confronta i file installati con `marketplace/checksums.json` (SHA-256).
- `tm doctor` esegue un vero ciclo hook in una directory isolata.
- `tm guardian` stampa le protezioni attive.
