# Pubblicazione su GitHub

Questa guida descrive come pubblicare il repository affinché altri possano aggiungerlo come marketplace di Claude Code. Non afferma che il progetto sia stato pubblicato.

## Come funziona il marketplace

Il repository è sia il marketplace sia il plugin:

- `.claude-plugin/marketplace.json` dichiara il marketplace `tokenmaster` con un solo plugin, `tokenmaster-ai`, il cui `source` è `./` (la radice del repository).
- `.claude-plugin/plugin.json` dichiara nome, versione e licenza del plugin.

Gli utenti installano quindi `tokenmaster-ai@tokenmaster`.

## Prima di pubblicare

1. Versione. Deve essere la stessa in `core/__init__.py` (`__version__`), `.claude-plugin/plugin.json` e `.claude-plugin/marketplace.json`. Un test controlla i primi due.
2. Test:

   ```
   python3 -m unittest discover -s tests
   ```

3. Diagnostica e quality gate del benchmark:

   ```
   python3 scripts/tm.py doctor
   python3 scripts/tm.py benchmark
   ```

4. Controllare che nell'albero non ci sia nulla di privato. `.gitignore` esclude già `__pycache__/`, `*.pyc`, `dist/`, `.pytest_cache/`, `*.tmp` e `.tokenmaster.json`. I dati dell'utente si trovano in `~/.tokenmaster/`, fuori dal repository.

## Costruire il pacchetto

```
python3 scripts/package.py build
```

Questo comando:

- scrive `marketplace/checksums.json` con lo SHA-256 di ogni file distribuito (i file di testo sono sottoposti a hash con fine riga LF, quindi anche un checkout con conversione CRLF risulta valido);
- crea `dist/tokenmaster-ai-1.0.0.zip` con tutti i file sotto una cartella `tokenmaster-ai/` e timestamp fissi (archivio riproducibile);
- scrive `dist/tokenmaster-ai-1.0.0.zip.sha256`;
- stampa il numero di file e il digest dell'archivio.

Non distribuiti: `.git`, `__pycache__`, `dist`, cartelle degli editor, `*.pyc`, `*.tmp`, `*.log` e `benchmarks/results/`.

Comandi correlati:

```
python3 scripts/package.py checksums   # riscrive solo marketplace/checksums.json
python3 scripts/package.py verify      # confronta l'albero con marketplace/checksums.json
```

Eseguire il commit di `marketplace/checksums.json` prima del tag, così gli utenti possono eseguire `tm update --verify`. Ogni modifica successiva a un file distribuito, documentazione compresa, richiede di rigenerarlo.

## Creare il repository ed eseguire il push

1. Creare un repository vuoto su GitHub (per esempio `<owner>/tokenmaster-ai`).
2. Dalla radice del progetto:

   ```
   git init                                   # se la cartella non è ancora un repository
   git add .
   git commit -m "TokenMaster AI 1.0.0"
   git branch -M main
   git remote add origin https://github.com/<owner>/<repo>.git
   git push -u origin main
   ```

## Creare il tag della release

```
git tag v1.0.0
git push origin v1.0.0
```

`tm update --check` elenca i tag di `origin` e riporta la versione più alta, quindi i tag dovrebbero seguire la forma `vMAJOR.MINOR.PATCH`.

Facoltativamente creare una release GitHub per il tag e allegare `dist/tokenmaster-ai-1.0.0.zip` e `dist/tokenmaster-ai-1.0.0.zip.sha256`. Chi scarica l'archivio può verificarlo:

```
sha256sum -c tokenmaster-ai-1.0.0.zip.sha256
```

## Come lo installano gli utenti

```
claude plugin marketplace add <owner>/<repo>
claude plugin install tokenmaster-ai@tokenmaster
```

Poi, in una nuova sessione: `/tokenmaster-ai:tokenmaster doctor`.

Chi preferisce l'installer (status line, dry run, report) clona il repository ed esegue `./install.sh` oppure `.\install.ps1`; vedi [installation.md](installation.md). L'installer registra il clone locale come marketplace.

## Pubblicare un aggiornamento

1. Cambiare la versione nei tre file elencati sopra.
2. Eseguire i test e il benchmark.
3. `python3 scripts/package.py build`, commit, tag `v<version>`, push del branch e del tag.
4. Gli utenti aggiornano con:

   ```
   claude plugin marketplace update tokenmaster
   claude plugin update tokenmaster-ai@tokenmaster
   ```

Le modifiche allo schema del database vanno aggiunte come nuova migrazione solo in avanti in `core/db.py`; i database esistenti vengono migrati alla prima apertura.

## Cosa dichiarare onestamente nella descrizione del repository

- I risparmi sono stime; l'uso reale proviene dai transcript; nessuna riduzione garantita della quota.
- I numeri del benchmark sono offline, sintetici e riguardano solo l'output degli strumenti.
- Non è stato eseguito alcun benchmark A/B dal vivo contro altri strumenti; i valori di terze parti sono dichiarati dai rispettivi autori.
- Gli hook richiedono una shell POSIX (Git for Windows su Windows) e ogni chiamata hook avvia un processo Python.
- Licenza: Apache-2.0 (`LICENSE`). Note sulle terze parti: [third-party-licenses.md](third-party-licenses.md).
