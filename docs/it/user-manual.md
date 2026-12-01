# Manuale utente

## Cosa cambia quando il plugin è abilitato

- L'output lungo dei comandi Bash viene ridotto dopo l'esecuzione del comando. Una riga finale indica come ottenere il testo completo.
- La prima ripetizione identica di una chiamata Read, Grep, Glob o Bash di sola lettura su stato invariato viene rifiutata con una spiegazione. Ripetere di nuovo la stessa identica chiamata riesce sempre ("avvisa una volta, non bloccare mai due volte").
- Un breve blocco di stile delle risposte viene aggiunto una volta per contesto (avvio della sessione e dopo compattazione o clear). Non c'è alcun promemoria a ogni turno.
- All'avvio della sessione Claude riceve una riga sull'indice del codice e una sulla memoria di progetto, quando hanno contenuto.
- I checkpoint vengono presi automaticamente, così il lavoro sopravvive alla compattazione.

Cosa non cambia: i comandi non vengono mai riscritti, i permessi non vengono toccati, i comandi falliti passano inalterati, e l'output dei comandi di contenuto (`cat`, `grep`, `git diff`, client SQL, comandi in pipe) viene solo ripulito dai codici di controllo e, se estremamente lungo, limitato con un marcatore visibile.

I risparmi mostrati ovunque sono stime (circa 4 caratteri per token). Non sono una riduzione garantita della quota dell'abbonamento.

## Eseguire i comandi

Dentro Claude Code:

```
/tokenmaster-ai:tokenmaster status
/tokenmaster-ai:tokenmaster eco
/tokenmaster-ai:tokenmaster stats
```

La skill esegue `tm <argomenti>` e riporta il risultato. Senza argomenti esegue `tm status`. I comandi di sola lettura e i cambi di modalità sono pre-approvati per la skill; `reset`, `config set` e le modifiche a `memory` non lo sono, quindi Claude Code chiede conferma. Si può anche chiedere a Claude di eseguire direttamente `tm ...`, oppure usare `python3 <repository>/scripts/tm.py ...` nel proprio terminale dalla directory del progetto.

## Scegliere una modalità

```
tm auto            # predefinita: profilo scelto per ogni prompt
tm eco             # risposte concise, filtri per famiglia, limite 150 righe
tm debug           # filtro leggero, nessun avviso sui duplicati, limite 600 righe
tm off             # tutto disabilitato per questo progetto
tm eco --global    # per ogni progetto senza una propria impostazione
```

La modalità è salvata per progetto, salvo `--global`. Le regole di stile valgono dalla sessione o compattazione successiva; i filtri dell'output valgono subito. La tabella completa è in [configuration.md](configuration.md).

Usare `debug` o `security` quando serve il massimo dettaglio: gli avvisi sui duplicati sono disattivati e i limiti dell'output sono alti. Usare `documentation` quando si vogliono risposte in prosa completa.

## Leggere un output ridotto

```
[tokenmaster: 1840->96 lines, ~21000->1100 tokens (est.) | full output: tm raw 12]
```

```
tm raw 12                       # l'output completo (segreti oscurati)
tm raw 12 --grep "test_login"   # righe corrispondenti con numero di riga
tm raw 12 --lines 200-260       # un intervallo di righe
tm raw list                     # gli ultimi 20 output salvati
```

Nel testo le omissioni sono sempre marcate, per esempio `... [118 already-satisfied requirements omitted]` oppure `... [40 lines omitted]`. Gli output grezzi scadono dopo 7 giorni per impostazione predefinita.

## Quando una chiamata viene rifiutata

Il testo del rifiuto inizia con `TokenMaster:` e spiega il motivo (file invariato già letto per intero, ricerca identica senza alcuna modifica, oppure file molto grande per cui viene offerto un outline). Si può:

- usare il risultato precedente, oppure leggere un intervallo con `offset`/`limit`;
- ripetere la stessa identica chiamata: viene eseguita.

## Casi d'uso

Trovare codice senza leggere i file:

```
tm index search "retry backoff"      # file ordinati per rilevanza con simboli/righe corrispondenti
tm index symbol parse_config         # definizione con intervallo di righe
tm index outline src/server.py       # simboli e intervalli, poi Read con offset/limit
tm index map src/                    # mappa compatta di una directory
```

Conservare conoscenza durevole:

```
tm memory add convention "API errors" "Handlers return problem+json; never raise through the router" --refs src/api/errors.py
tm memory search "error handling"
tm memory verify                     # voci i cui file di riferimento sono cambiati
```

Attività lunga attraverso le compattazioni:

```
tm plan new "Migrate auth to OIDC"
tm plan add "Add OIDC client" --files src/auth/oidc.py
tm plan add "Switch login route" --after 1
tm plan done 1
tm checkpoint save "client done, route next"
tm resume                            # blocco di stato compatto
```

Documento o log di grandi dimensioni:

```
tm ctx index docs/spec.md
tm ctx search "rate limit headers"
tm ctx get docs/spec.md 120-160
```

Quale modello per un'attività:

```
tm route "rename the config loader and update its tests"
```

Il router si limita a raccomandare. Gli hook non possono cambiare il modello della sessione; l'instradamento effettivo avviene delegando ai subagent `tm-scout` (Haiku, ricerca in sola lettura) e `tm-worker` (Sonnet, modifiche ben specificate).

## Verificare l'effetto

```
tm status      # modalità, profilo, % di contesto, risparmi di questa sessione e di 30 giorni
tm stats       # uso REALE dai transcript e risparmi STIMATI, tenuti separati
tm report -o report.md
```

`tm stats` mostra anche i token che TokenMaster stesso ha aggiunto (blocco di stile, blocco di ripresa, digest) e il valore netto. La quota dei limiti dell'abbonamento consumata non è disponibile in locale.

## Disattivarlo

| Ambito | Come |
|---|---|
| Questo progetto | `tm off` (riattivare con `tm auto`) |
| Una sessione o shell | variabile d'ambiente `TOKENMASTER_DISABLE=1` |
| Forzare una modalità dall'ambiente | `TOKENMASTER_MODE=<mode>` |
| Un modulo | `tm modules disable <id>` |
