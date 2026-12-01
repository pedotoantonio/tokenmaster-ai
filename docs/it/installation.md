# Installazione

## Prerequisiti

| Requisito | Note |
|---|---|
| Claude Code 2.1.0 o successivo | L'installer controlla la versione (hook dei plugin con `updatedToolOutput`) |
| Python 3.9 o successivo nel `PATH` | Solo libreria standard; SQLite deve includere FTS5 |
| Shell POSIX per gli hook | Su Windows installare Git for Windows (`bash`). Senza, gli hook non vengono eseguiti |
| git (facoltativo) | Gestione esatta di `.gitignore` per l'indice del codice e `tm update --check` |

Non è richiesto alcun pacchetto Python di terze parti. Non viene installato alcun server MCP.

## Installer

Dalla radice del repository:

```
./install.sh                 # Linux, macOS, WSL2, Git Bash
.\install.ps1                # Windows 10/11, PowerShell 5.1+
```

Entrambi gli script cercano un interprete Python 3.9+ ed eseguono `scripts/installer.py` con gli stessi argomenti.

| Opzione | Effetto |
|---|---|
| `--scope user\|project\|local` | Scope passato a `claude plugin install` (predefinito `user`) |
| `--statusline` | Configura anche la status line di TokenMaster (vedi sotto) |
| `--dry-run` | Stampa ogni azione senza eseguirne nessuna |
| `--yes` | Conferma i passaggi distruttivi (necessario con `--purge-data`) |
| `--update` | Aggiorna il marketplace ed esegue `claude plugin update` |
| `--reinstall`, `--repair` | Disinstalla (mantenendo i dati) e reinstalla; le due opzioni sono equivalenti |
| `--uninstall [--purge-data]` | Vedi [uninstallation.md](uninstallation.md) |
| `--rollback` | Ripristina il backup più recente, vedi [updates.md](updates.md) |
| `-h`, `--help` | Stampa l'uso |

L'installer è idempotente: una seconda esecuzione riporta "plugin already installed - nothing to do".

### Cosa fa l'installer

1. Riporta sistema operativo e versione di Python.
2. Verifica che la CLI `claude` esista e sia almeno la 2.1.0. In caso contrario si ferma.
3. Legge `settings.json` (in `~/.claude`, oppure `CLAUDE_CONFIG_DIR`) e riporta hook, plugin, status line, skill esistenti e il numero di server MCP. Non modifica nulla.
4. Segnala altri ottimizzatori che si sovrappongono (Caveman, RTK, Context Mode) con un consiglio.
5. Controlla Python, SQLite FTS5, git e, su Windows, `bash`.
6. Esegue `claude plugin marketplace add <radice del repository>` e `claude plugin install tokenmaster-ai@tokenmaster --scope <scope> --yes`.
7. Elenca gli eventi hook registrati dal plugin, la skill e i due subagent, e carica i 14 moduli.
8. Facoltativamente imposta la status line.
9. Esegue `tm doctor` e stampa ogni riga che non è OK.
10. Scrive un report in `~/.tokenmaster/install-report-<timestamp>.md` (non in dry run).

L'installer non scrive mai hook in `settings.json`: hook e skill appartengono al sistema dei plugin di Claude Code. L'unica chiave che può modificare è `statusLine`, e solo con `--statusline`.

### Scope

Lo scope viene passato a Claude Code senza modifiche: `user` abilita il plugin per tutti i propri progetti, `project` per il repository corrente (impostazioni condivise), `local` per il repository corrente solo sulla propria macchina.

## Installazione manuale (marketplace locale)

```
claude plugin marketplace add <percorso-del-repository>
claude plugin install tokenmaster-ai@tokenmaster
```

Il marketplace si chiama `tokenmaster`; il suo manifest è `.claude-plugin/marketplace.json`.

## Prova per una sola sessione

```
claude --plugin-dir <percorso-del-repository>
```

Il plugin è attivo solo per quella sessione. Non viene registrato nulla.

## Dry run

```
./install.sh --dry-run --statusline
```

I comandi `claude` che modificano qualcosa vengono stampati come "would run", `settings.json` non viene scritto e la directory dei dati non viene creata (la diagnostica usa una directory temporanea).

## Status line

`--statusline` imposta `statusLine` in `settings.json` su un comando che esegue `scripts/statusline.py`. Esempio di output:

```
TM AUTO | Sonnet 5.5 | CTX 28% | saved ~12.3k (41%) | idx 412 | mem 14 | SEC ON | 5h 23% 7d 9%
```

- `settings.json` viene copiato in `~/.tokenmaster/backups/<timestamp>/` prima della modifica.
- Una status line esistente viene preservata tramite concatenazione: il suo comando è salvato in `statusline.chain` (configurazione globale) e in `~/.tokenmaster/statusline-previous.json`; viene eseguito con lo stesso input e la prima riga del suo output è aggiunta dopo ` | `.
- La status line salva anche in cache la percentuale reale di contesto, che la modalità AUTO usa per stringere i limiti dell'output (vedi [architecture.md](architecture.md)).

## Verifica

Avviare una nuova sessione di Claude Code, quindi eseguire:

```
/tokenmaster-ai:tokenmaster doctor
/tokenmaster-ai:tokenmaster status
```

`doctor` controlla Python, FTS5, la directory dei dati, i manifest, i 14 moduli, l'integrità del database, un vero ciclo hook PostToolUse in una directory dati isolata, la latenza degli hook (avviso sopra 1000 ms), la CLI `claude`, git, `bash` su Windows, gli ottimizzatori sovrapposti e la status line. Esce con 1 solo quando un controllo fallisce; gli avvisi non lo fanno fallire.

Dal proprio terminale la CLI è `python3 <repository>/scripts/tm.py <comando>`. Dentro Claude Code, `tm` è nel `PATH` dello strumento Bash finché il plugin è abilitato.
