# Bitcoin Mining e Curtailment delle Rinnovabili

Ricostruzione del modello di Shan e Sun (2019) su dati CAISO e Bitcoin 2018.

> Shan, R.; Sun, Y. (2019). _Bitcoin mining to reduce the renewable curtailment:
> a case study of CAISO_. SSRN 3452015.

## Descrizione

Il progetto studia l'impiego di macchine ASIC per il mining di Bitcoin come carico
flessibile alimentato da energia rinnovabile soggetta a curtailment (produzione
potenziale non immessa in rete). A partire dalle equazioni del paper, si implementa
un simulatore Python e si eseguono esperimenti riproducibili su dati ufficiali
relativi alla California nel 2018.

## Requisiti

Python 3.9 o successivo.

## Installazione ed esecuzione

```sh
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python prepare_data.py                    # prepara i dati
python run_experiments.py                 # genera figure e tabelle
```

I dati originali sono già inclusi in `data/raw/`: l'esecuzione funziona
**offline**, senza scaricare nulla. Per riscaricare dalle fonti ufficiali:

```sh
python prepare_data.py --download
```

## Struttura

```
├── simulator.py          Modello matematico: equazioni giornaliere e
│                         ottimizzazione del numero di macchine.
├── prepare_data.py       Conversione e normalizzazione dei dati CAISO e Blockchain.
├── run_experiments.py    Esperimenti, figure (PNG) e tabelle (CSV).
├── data/
│   ├── daily_2018.csv    Serie giornaliere allineate (curtailment, prezzo, hashrate).
│   ├── provenance.json   URL e SHA-256 dei file originali.
│   └── raw/              Archivi originali (CAISO xlsx, Blockchain.com JSON).
├── results/
│   ├── table1.csv        Scenari S9: massimo profitto e consumo totale.
│   ├── table2.csv        Confronto ottimale tra i cinque modelli hardware.
│   ├── paper_comparison.csv  Differenze rispetto ai valori pubblicati.
│   ├── summary.json      Riepilogo numerico completo.
│   └── figure[1-4,7].png Figure generate dal simulatore.
└── docs/
    ├── Relazione.docx    Relazione finale.
    └── Presentazione.pptx  Presentazione.
```

## Modello matematico

Siano _N_ il numero di macchine, _P_ la potenza (MW), _H_m_ l'hashrate (TH/s),
_c_ il costo unitario, _E(t)_ il curtailment giornaliero (MWh), _H(t)_ l'hashrate
di rete, _p(t)_ il prezzo BTC.

```
U(t)      = min( E(t), 24·N·P )
n(t)      = U(t) / (24·P)
BTC(t)    = ( H_m · n(t) / H(t) ) × 1800
Profitto  = Σ_t [ BTC(t) · p(t) ] − N · c
```

L'ottimizzazione su _N_ sfrutta la concavità lineare a tratti del profitto:
il massimo intero si trova tra i floor/ceil dei punti _E(t)/(24P)_ e _N=0_.

## Ipotesi e limiti

- Energia gratuita; vita economica delle macchine pari a un anno; valore residuo nullo.
- Nessun costo operativo (raffreddamento, personale, connessione, pool).
- Hashrate di rete trattato come grandezza esogena (dati storici Blockchain.com).
- I BTC sono valori attesi; la variabilità stocastica del singolo miner non è simulata.
- Il modello assume disponibilità energetica uniforme nelle 24 ore (limite dichiarato
  dagli autori del paper a p. 3).
- Il T17 è incluso come confronto tecnologico retrospettivo: fu commercializzato
  da BITMAIN nel 2019, non nel 2018.

## Fonti

| Dato                   | Fonte                                        |
| ---------------------- | -------------------------------------------- |
| Curtailment CAISO 2018 | caiso.com (Production and Curtailments Data) |
| Prezzo BTC giornaliero | Blockchain.com — serie `market-price`        |
| Hashrate di rete       | Blockchain.com — serie `hash-rate`           |

URL esatti e impronte SHA-256 in `data/provenance.json`.
