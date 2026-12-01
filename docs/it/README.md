# Documentazione di TokenMaster AI

TokenMaster AI – Intelligent Adaptive Token Optimization System (`tokenmaster-ai`, versione 1.0.0, autore Antonio Pedoto, Apache-2.0) è un plugin per Claude Code. Funziona in locale, usa solo la libreria standard di Python e SQLite e non effettua chiamate proprie a modelli.

Cosa fa, in un paragrafo: riduce l'output rumoroso dei comandi dopo che il comando è stato eseguito, avvisa una volta contro letture e ricerche ripetute identiche, mantiene un indice locale del codice, una memoria per progetto e i checkpoint di sessione, e riporta l'uso reale dei token accanto ai risparmi stimati.

Da leggere prima di tutto:

- I risparmi di token sono stime (circa 4 caratteri per token). L'uso reale proviene solo dai campi `usage` dei transcript di Claude Code. I risparmi non sono una riduzione garantita della quota dell'abbonamento. Il valore 30–70% è un obiettivo sperimentale, non una garanzia.
- I numeri in [benchmarks.md](benchmarks.md) provengono da un corpus sintetico offline e riguardano solo l'output degli strumenti.

## Guide

| Guida | Contenuto |
|---|---|
| [installation.md](installation.md) | Prerequisiti, opzioni dell'installer, scope, status line, verifica |
| [user-manual.md](user-manual.md) | Uso quotidiano: modalità, recupero dell'output, memoria, piani, esempi |
| [admin-manual.md](admin-manual.md) | Procedure operative: distribuzione, dati, conservazione, controlli |
| [technical-manual.md](technical-manual.md) | Punti di ingresso, contratto degli hook, schema del database, test |
| [architecture.md](architecture.md) | Flusso degli hook, regole di coordinamento, profilo AUTO, regole adattive |
| [modules.md](modules.md) | I 14 moduli: scopo, eventi, CLI, configurazione, limiti |
| [configuration.md](configuration.md) | File di configurazione, chiavi, modalità, variabili d'ambiente |
| [security.md](security.md) | Modello di sicurezza, redazione, dashboard, limiti noti |
| [troubleshooting.md](troubleshooting.md) | Sintomi e soluzioni |
| [module-development.md](module-development.md) | Come aggiungere un modulo |
| [benchmarks.md](benchmarks.md) | Metodologia, numeri misurati, come leggerli |
| [publishing-github.md](publishing-github.md) | Pubblicare il repository come marketplace |
| [updates.md](updates.md) | Aggiornamento, verifica di integrità, rollback |
| [uninstallation.md](uninstallation.md) | Rimozione del plugin e dei suoi dati |
| [third-party-licenses.md](third-party-licenses.md) | Progetti studiati e relative licenze |

## Riferimento rapido

```
tm status                 modalità, moduli, indice, memoria, risparmi della sessione
tm <mode> [--global]      auto, eco, lite, balanced, aggressive, maximum, development,
                          debug, documentation, security, research, architect, off
tm stats                  uso reale e risparmi stimati
tm raw <id>               testo completo di un output di comando ridotto
tm doctor                 autodiagnosi
tm off                    disabilita ogni ottimizzazione per questo progetto
```

Dentro Claude Code gli stessi comandi sono disponibili tramite la skill: `/tokenmaster-ai:tokenmaster <argomenti>`.

Interruttori di emergenza: `tm off`, variabile d'ambiente `TOKENMASTER_DISABLE=1`, variabile d'ambiente `TOKENMASTER_MODE=<mode>`.
