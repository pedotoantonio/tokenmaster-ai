# Aggiornamenti

Gli aggiornamenti non vengono mai applicati automaticamente e TokenMaster non contatta mai un server di propria iniziativa.

## Controllare la versione installata

```
tm update
```

Stampa la versione, la versione dello schema del database, le istruzioni di aggiornamento e il percorso di `CHANGELOG.md` nella radice del plugin.

```
tm update --verify
```

Confronta ogni file installato con `marketplace/checksums.json` (SHA-256, file di testo con fine riga LF). L'output è `integrity: OK` oppure un elenco di voci `modified`, `missing` e `not in manifest`; il codice di uscita è 1 in caso di discrepanza. Se la copia non ha `marketplace/checksums.json`, il controllo segnala che il file manca.

```
tm update --check
```

Solo quando la directory del plugin è un checkout git e git è installato: esegue `git ls-remote --tags --refs origin` e stampa l'ultimo tag pubblicato. È l'unico comando di TokenMaster che usa la rete, e solo quando viene eseguito dall'utente. Per una copia installata dalla cache di un marketplace stampa che gli aggiornamenti passano dal marketplace.

## Aggiornare

Tramite Claude Code:

```
claude plugin marketplace update tokenmaster
claude plugin update tokenmaster-ai@tokenmaster
```

Oppure tramite l'installer, dal repository (aggiornato):

```
git pull                    # quando il marketplace è un clone locale
./install.sh --update       # Windows: .\install.ps1 --update
```

`--update` aggiorna il marketplace ed esegue `claude plugin update tokenmaster-ai@tokenmaster --scope <scope>`, poi esegue la diagnostica. Aggiungere `--scope` se il plugin non era stato installato con scope user, e `--dry-run` per vedere prima i comandi.

Avviare poi una nuova sessione di Claude Code ed eseguire `/tokenmaster-ai:tokenmaster doctor`.

## Cosa viene preservato

| Elemento | All'aggiornamento |
|---|---|
| Configurazione (`~/.tokenmaster/config.json`, `config.json` di progetto) | conservata |
| Database di progetto (memoria, indice, statistiche, checkpoint, piani) | conservati; migrati automaticamente alla prima apertura |
| Output grezzi, log, backup | conservati |
| Impostazione della status line | conservata; se il percorso del plugin è cambiato, rieseguire l'installer con `--statusline` per puntare al nuovo percorso |

Lo schema del database è versionato (`PRAGMA user_version`, versione 1 nella release 1.0.0). Le migrazioni sono solo in avanti: un plugin più recente aggiorna il database; un plugin più vecchio non lo riporta indietro.

## Riparazione e reinstallazione

```
./install.sh --reinstall      # equivalente a --repair
```

Disinstalla il plugin mantenendone i dati, poi lo reinstalla dal marketplace registrato. Da usare quando `tm doctor` segnala manifest o moduli falliti, oppure dopo che `tm update --verify` ha segnalato file modificati.

## Rollback

```
./install.sh --rollback       # oppure ./uninstall.sh --rollback
```

Ripristina i file registrati nel backup più recente in `~/.tokenmaster/backups/<timestamp>/` e disinstalla il plugin, mantenendo i dati. L'installer crea un backup solo quando modifica un file dell'utente, cosa che nella versione 1.0.0 significa `settings.json` durante `--statusline`. Se non esiste alcun backup, il comando lo segnala ed esce con 1.

Per tornare a una versione precedente del plugin, fare il checkout del tag corrispondente nel clone del marketplace e reinstallare:

```
git checkout v1.0.0
./install.sh --reinstall
```

## Prima di un aggiornamento importante

1. `tm doctor` sulla versione corrente.
2. Esportare la memoria dei progetti che interessano: `tm memory export memory-backup.json`.
3. Copiare `~/.tokenmaster/` se si vuole un backup completo.
4. Aggiornare, avviare una nuova sessione, eseguire `tm doctor` e `tm status`.

## Dopo un aggiornamento

- Le regole di stile di una nuova versione valgono dalla sessione o compattazione successiva.
- `tm index build` aggiorna l'indice del codice se l'indicizzatore è cambiato.
- `tm adaptive reset` azzera le decisioni apprese se i filtri sono cambiati e si desidera una misura nuova.
