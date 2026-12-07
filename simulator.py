"""Modello giornaliero Shan & Sun (2019); importi USD, potenza W, energia MWh.

n(t) è il numero equivalente di macchine operative per 24 ore: non va
arrotondato. N è invece il numero intero di macchine acquistate.
"""
from dataclasses import dataclass, replace
import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Machine:
    name: str
    hashrate_TH: float
    power_W: float
    cost_usd: float


MACHINES = {m.name: m for m in [
    Machine('T17', 40,   2200, 1125),
    Machine('S9J', 14.5, 1350,  403),
    Machine('S9',  14,   1273,  600),
    Machine('T9',  12.5, 1576,  636),
    Machine('S7',  4.27, 1293,  189),
]}

BTC_PER_DAY    = 1800.0
EMISSION_FACTOR = 0.237


def inputs(df, machine):
    m = MACHINES[machine] if isinstance(machine, str) else machine

    if not all(np.isfinite(x) and x > 0 for x in [m.hashrate_TH, m.power_W, m.cost_usd]):
        raise ValueError('Parametri macchina non validi')

    a = df[['curtailment_MWh', 'price_btc_usd', 'hashrate_TH_s']].to_numpy(dtype=float)

    if (len(a) == 0
            or not np.isfinite(a).all()
            or (a[:, 0] < 0).any()
            or (a[:, 1] < 0).any()
            or (a[:, 2] <= 0).any()):
        raise ValueError('Energia/prezzo negativi, hashrate nullo o dati non finiti')

    dates = pd.to_datetime(df['date'])
    if dates.isna().any() or dates.duplicated().any():
        raise ValueError('Date mancanti o duplicate')

    return m, a


def check_n(N):
    if not np.isfinite(N) or N < 0 or int(N) != N:
        raise ValueError('N deve essere un intero non negativo')


def summarize(df, N, m, used):
    equivalent = used / (m.power_W / 1e6 * 24)
    btc        = equivalent * m.hashrate_TH / df.hashrate_TH_s.to_numpy() * BTC_PER_DAY
    revenue    = btc * df.price_btc_usd.to_numpy()
    investment = N * m.cost_usd
    available  = float(df.curtailment_MWh.sum())

    return {
        'machine':              m.name,
        'N':                    int(N),
        'BTC_mined':            float(btc.sum()),
        'revenue_usd':          float(revenue.sum()),
        'investment_usd':       investment,
        'profit_usd':           float(revenue.sum() - investment),
        'ROR':                  float(revenue.sum() / investment - 1) if investment else float('nan'),
        'energy_MWh':           float(used.sum()),
        'curtailment_usage':    float(used.sum() / available) if available else float('nan'),
        'capacity_factor':      float(equivalent.mean() / N) if N else float('nan'),
        'CO2_counterfactual_t': float(used.sum() * EMISSION_FACTOR),
    }


def simulate(df, N, machine='S9'):
    """Modello aggregato, con 24 ore convenzionali per giornata come nel paper."""
    check_n(N)
    m, a = inputs(df, machine)
    used = np.minimum(a[:, 0], N * m.power_W / 1e6 * 24)
    return summarize(df, N, m, used)


def optimize(df, machine='S9'):
    """Massimo globale intero, includendo non investire (N=0).

    Profitto concavo lineare a tratti. Un massimo intero si trova fra floor/ceil
    dei punti E_t/(24 P) e zero. Oltre l'ultimo punto i ricavi sono costanti.
    In caso di parità viene scelto il minor investimento.
    """
    m, a = inputs(df, machine)
    thresholds = a[:, 0] / (24 * m.power_W / 1e6)
    candidates = np.unique(np.r_[0, np.floor(thresholds), np.ceil(thresholds)]).astype(np.int64)
    daily_revenue = m.hashrate_TH / a[:, 2] * BTC_PER_DAY * a[:, 1]
    profits = np.minimum(candidates[:, None], thresholds) @ daily_revenue - candidates * m.cost_usd
    return simulate(df, int(candidates[np.argmax(profits)]), m)
