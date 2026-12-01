# Disinstallazione

## Alternative temporanee

Se si vuole solo togliere di mezzo TokenMaster, non serve disinstallare:

| Ambito | Come |
|---|---|
| Una sessione o shell | variabile d'ambiente `TOKENMASTER_DISABLE=1` |
| Un progetto | `tm off` |
| Tutti i progetti | `tm off --global` |

Con la modalità `off` gli hook restano installati e non fanno nulla.

## Uninstaller

Dalla radice del repository:

```
./uninstall.sh                # Linux, macOS, WSL2, Git Bash
.\uninstall.ps1               # Windows 10/11, PowerShell 5.1+
```

| Opzione | Effetto |
|---|---|
| `--scope user\|project\|local` | scope con cui il plugin era stato installato (predefinito `user`) |
| `--dry-run` | stampa ogni azione senza eseguirne nessuna |
| `--purge-data --yes` | elimina anche la directory dei dati di TokenMaster |
| `--rollback` | ripristina invece il backup più recente (vedi [updates.md](updates.md)) |

Passaggi eseguiti:

1. `claude plugin uninstall tokenmaster-ai@tokenmaster --scope <scope> --yes` (con `--keep-data`, salvo `--purge-data`), se il plugin è installato.
2. `claude plugin marketplace remove tokenmaster`, se il marketplace è registrato.
3. Status line: se `statusLine` in `settings.json` è quella di TokenMaster, viene prima fatto un backup di `settings.json`; la status line precedente viene ripristinata da `~/.tokenmaster/statusline-previous.json`, oppure la chiave `statusLine` viene rimossa se non ce n'era una. Una status line che non è di TokenMaster non viene toccata.
4. Dati: conservati per impostazione predefinita. Ne viene stampata la posizione.

Hook e skill scompaiono con il plugin, perché erano registrati dal sistema dei plugin di Claude Code e non sono mai stati scritti in `settings.json`.

## Rimuovere i dati

```
./uninstall.sh --purge-data --yes
```

Elimina tutto ciò che si trova in `~/.tokenmaster/` (o `TOKENMASTER_HOME`): configurazione globale, ogni database di progetto (memoria, indice, statistiche, checkpoint, piani), output grezzi, log, backup precedenti e report dell'installer. Viene conservato solo il backup creato durante questa stessa esecuzione. Senza `--yes` l'uninstaller si ferma, spiega cosa verrebbe eliminato ed esce con codice 2.

Anteprima:

```
./uninstall.sh --purge-data --dry-run
```

Per conservare qualcosa, esportarlo prima dell'eliminazione:

```
tm memory export memory-backup.json
tm report -o report.md
```

## Rimuovere i dati di un solo progetto

Da eseguire dentro quel progetto, finché il plugin è ancora installato:

```
tm reset all --yes
tm memory wipe --yes
```

## Disinstallazione manuale

Se il repository non è più disponibile:

```
claude plugin uninstall tokenmaster-ai@tokenmaster
claude plugin marketplace remove tokenmaster
```

Poi:

- se si usava la status line di TokenMaster, rimuovere o sostituire la chiave `statusLine` in `settings.json` (in `~/.claude`, oppure `CLAUDE_CONFIG_DIR`). Quella precedente, se esisteva, è salvata in `~/.tokenmaster/statusline-previous.json`;
- eliminare `~/.tokenmaster/` per rimuovere i dati.

## Cosa non viene toccato

- I propri hook, skill, altri plugin e la configurazione MCP.
- I transcript di Claude Code (TokenMaster li legge soltanto).
- I repository: TokenMaster non vi salva nulla. Un file di team `.tokenmaster.json`, se è stato creato, va eliminato dall'utente.

## Verifica

```
claude plugin list
```

`tokenmaster-ai` non dovrebbe più comparire. In una nuova sessione le righe finali `[tokenmaster: ...]` non appaiono più e `/tokenmaster-ai:tokenmaster` non è più disponibile.

Un report di disinstallazione viene scritto in `~/.tokenmaster/install-report-<timestamp>.md`, salvo in dry run.
