# Benchmark

## Cosa sono questi numeri

Tutti i valori di questa pagina provengono dal benchmark offline (`benchmarks/run.py`). Non effettua chiamate API e usa un corpus sintetico. I valori dei token sono stime (circa 4 caratteri per token). Riguardano solo l'output degli strumenti, non un'intera sessione, e non sono una riduzione garantita della quota dell'abbonamento. Il valore 30–70% sull'intera sessione è un obiettivo sperimentale, non una garanzia.

## Metodologia

| Sezione | Cosa viene misurato |
|---|---|
| A | Filtri del terminale sul corpus sintetico (16 casi), per modalità: token stimati prima e dopo, tempo di filtro, quality gate |
| B | Overhead degli hook: tempo reale di un vero processo hook, da inizio a fine, mediana di 12 esecuzioni |
| C | Un carico di lavoro simulato (letture, letture ripetute, ricerche, modifiche, comandi) riprodotto attraverso gli hook reali: token che entrano nel contesto con e senza TokenMaster. È un modello di sessione, non una registrazione |
| D | Costo fisso: token stimati del blocco di stile iniettato una volta per contesto, per modalità |
| E | Indice del codice: tempo di costruzione e dimensione dell'outline rispetto alla lettura completa di un file grande |
| F | Altri strumenti: non misurati; valori pubblicati citati come dichiarati dagli autori |

Il corpus (`benchmarks/corpus.py`) è deterministico. Ogni caso riproduce la forma dell'output di uno strumento reale (rumore di avanzamento, righe ripetute, poche righe che contano) e non contiene dati privati.

### Quality gate

Ogni caso elenca le sottostringhe `must_keep`: le informazioni di cui uno sviluppatore ha bisogno (messaggi di errore, nomi dei test falliti, riepiloghi). Una modalità passa solo se ogni stringa `must_keep` di ogni caso sopravvive al filtro. Una modalità che fallisce viene riportata come `FAILED` e il benchmark esce con 1, qualunque sia il risparmio. Viene applicata la stessa regola di sostituzione dell'hook: un output viene sostituito solo quando si risparmiano almeno 60 token stimati e il 10%.

## Esecuzione

```
tm benchmark                 # stampa il report
tm benchmark --save          # scrive anche benchmarks/results/latest.txt e latest.json
tm benchmark --json          # formato leggibile da programmi
tm benchmark --runs=20       # ripetizioni per la sezione B (minimo 3)
```

Fuori da Claude Code: `python3 benchmarks/run.py --save`.

## Risultati

Esecuzione salvata: 2026-11-30, Python 3.13.5, Windows (la macchina di sviluppo). Contenuto esatto di `benchmarks/results/latest.txt`:

```
TokenMaster AI offline benchmark  (estimates, ~4 chars/token; no API calls)

A. Terminal filters on the synthetic corpus (16 cases)
   mode           before     after    saved filter ms  quality gate
   lite            90902     57730    36.5%      83.7  PASS
   auto            90902     14302    84.3%     151.2  PASS
   balanced        90902     14302    84.3%     147.2  PASS
   eco             90902     14302    84.3%     143.6  PASS
   aggressive      90902     10428    88.5%     148.3  PASS
   maximum         90902      7980    91.2%     152.9  PASS
   debug           90902     71444    21.4%      47.3  PASS
   security        90902     81776    10.0%      30.1  PASS

   per case, mode auto:
   pip install                                pip             5522 ->    499   91.0%
   npm install                                npm             3583 ->    129   96.4%
   pytest (all pass, verbose)                 pytest         10950 ->    170   98.4%
   pytest (failures)                          pytest           744 ->    450   39.5%
   cargo build (error)                        cargo           2272 ->    160   93.0%
   docker build (error)                       docker          9142 ->    250   97.3%
   git clone                                  git-transfer    4842 ->     91   98.1%
   mvn package (error)                        maven           7653 ->    189   97.5%
   go test -v (one failure)                   go              5535 ->    366   93.4%
   application log (kubectl logs)             log            25825 ->    184   99.3%
   tsc (70 errors)                            compiler        1991 ->   1991    0.0%
   jest (one failure)                         jest            1909 ->    151   92.1%
   gradle build (test failure)                gradle          1423 ->    161   88.7%
   psql query (500 rows)                      sql             8784 ->   8784    0.0%
   git diff (content, must stay verbatim)     generic          714 ->    714    0.0%
   short output (must not be touched)         git-status        13 ->     13    0.0%

B. Hook overhead (real process, median of 12 runs)
   PreToolUse (Read)                          188.8 ms (max 237.2)
   PostToolUse (small Bash output)            202.0 ms (max 210.8)
   PostToolUse (large Bash output)            278.0 ms (max 335.5)
   UserPromptSubmit                           215.0 ms (max 253.8)
   python interpreter start (reference)        70.6 ms (max 70.6)

C. Scripted workload replayed through the hooks (a model, not a recorded session)
   auto  tool output without TokenMaster: 91747 tok | entering context with TokenMaster: 33554 tok | saved 63.4%  (18 calls, 2 advised once, 6 outputs trimmed)
   eco   tool output without TokenMaster: 92675 tok | entering context with TokenMaster: 20468 tok | saved 77.9%  (20 calls, 3 advised once, 6 outputs trimmed)

D. Fixed cost: style block injected once per context (tokens)
   off 0, lite 88, balanced 117, eco 108, aggressive 108, maximum 109, development 117, debug 88, documentation 0, security 88, research 88, architect 88, auto 88

E. Code index: 12 files, 700 symbols | first build 214 ms | incremental 29 ms
   large file: full read ~14494 tok | outline ~403 tok | one 60-line range ~447 tok

F. Other tools - NOT measured here (not installed; live A/B runs consume quota and need consent):
   Caveman       terse voice ~3% shorter than a plain 'answer concisely' baseline; ruleset ~1,160 input tokens  [project README/benchmarks (author-reported)]
   RTK           60-90% of Bash output bytes on supported commands (bytes/4 estimate)  [project docs (author-reported)]
   Context Mode  median 99.4% of output bytes on rows >= 10 KB; +2.2% total cost on six short tasks (issue #1426)  [project benchmark and issue tracker (author-reported)]

Reading the numbers: A and C apply to tool output only. A session also contains prompts, reasoning, file edits and
cached context that TokenMaster does not touch, so whole-session savings are lower. Measure yours with `tm stats`.
```

## Come leggerli

- La sezione A è un caso favorevole per comandi rumorosi: il corpus è fatto di output lunghi e ripetitivi. Le righe con 0,0% sono volute: 70 errori di compilazione distinti, righe di una query, un diff e un output breve devono restare come sono.
- `debug` e `security` risparmiano poco per scelta.
- La sezione B è il prezzo di ogni chiamata hook su quella macchina: mediana di 189–278 ms; il solo avvio dell'interprete ha richiesto 70,6 ms nella stessa esecuzione. Su un'altra macchina i valori saranno diversi; `tm doctor` stampa il proprio valore.
- Le colonne dei token sono deterministiche. I tempi (filter ms, sezione B, tempi di costruzione in E) cambiano da un'esecuzione all'altra, anche sulla stessa macchina.
- La sezione C conta solo l'output degli strumenti. Prompt, ragionamento, modifiche ai file e contesto in cache non vengono toccati, quindi i risparmi sull'intera sessione sono inferiori.
- La sezione D è ciò che TokenMaster aggiunge a ogni contesto prima di far risparmiare qualcosa.
- La sezione F non è un confronto. Quegli strumenti non erano installati e non è stata eseguita alcuna prova A/B dal vivo contro di essi; i valori sono dichiarati dai rispettivi autori e non sono stati riprodotti.

## Cosa non viene misurato

- Sessioni reali di Claude e consumo reale della quota.
- La qualità delle risposte. Il quality gate verifica che le righe richieste sopravvivano, non che il modello arrivi alla stessa conclusione.
- Qualsiasi strumento di terze parti.
- L'adapter Tree-sitter facoltativo.

Per misurare le proprie sessioni usare `tm stats` (uso reale dai transcript accanto ai risparmi stimati).

## Harness live opt-in

`benchmarks/live.py` esegue sessioni reali di Claude Code e quindi consuma quota dell'abbonamento o credito API. Non parte mai da solo e rifiuta di avviarsi senza un flag esplicito:

```
python3 benchmarks/live.py --i-accept-quota-usage [--repeat 3] [--model sonnet] [--repo PATH]
```

Esegue cinque attività fisse in due bracci, su una copia nuova del repository per ogni esecuzione: `off` (`TOKENMASTER_DISABLE=1`) e `on` (modalità AUTO). I valori dei token sono letti dall'oggetto `usage` di `claude -p ... --output-format json` (dati reali); vengono riportate le mediane per attività, salvate in `benchmarks/results/live-<timestamp>.json`. Con meno di 3 ripetizioni il risultato è un aneddoto, non una misura.

Stato: questo harness non è stato eseguito per la release 1.0.0. Va considerato non testato finché non lo si è eseguito una volta.
