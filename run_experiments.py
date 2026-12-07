"""Esegue gli esperimenti offline e salva tabelle CSV e figure PNG."""
from pathlib import Path
from dataclasses import replace
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from simulator import MACHINES, simulate, optimize


ROOT = Path(__file__).resolve().parent
OUT  = ROOT / 'results'


def save(fig, name):
    fig.tight_layout()
    fig.savefig(OUT / (name + '.png'), dpi=190)
    plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True)

    plt.rcParams.update({
        'font.size': 10,
        'axes.spines.top': False,
        'axes.spines.right': False,
        'axes.grid': True,
        'grid.alpha': .2,
        'figure.figsize': (8, 4.8),
    })

    # Carica i dati
    df = pd.read_csv(ROOT / 'data/daily_2018.csv')
    if len(df) != 365 or set(df.date) != set(pd.date_range('2018-01-01', '2018-12-31').strftime('%Y-%m-%d')):
        raise ValueError('Anno incompleto')

    # Scenario base S9
    base = optimize(df, 'S9')
    m    = MACHINES['S9']

    # Tabella 1 — scenari S9
    n_all  = int(np.ceil(df.curtailment_MWh.max() / (m.power_W / 1e6 * 24)))
    table1 = pd.DataFrame([
        {'scenario': 'massimo_profitto',           **base},
        {'scenario': 'consumo_totale_giornaliero', **simulate(df, n_all, 'S9')},
    ])
    table1.to_csv(OUT / 'table1.csv', index=False)

    # Tabella 2 e curve profitto — tutti i modelli
    rows   = []
    curves = {}
    for name, machine in MACHINES.items():
        rows.append({
            **optimize(df, machine),
            'hashrate_TH_s':   machine.hashrate_TH,
            'power_W':         machine.power_W,
            'efficiency_J_TH': machine.power_W / machine.hashrate_TH,
            'unit_price_usd':  machine.cost_usd,
        })
        limit = int(np.ceil(df.curtailment_MWh.max() / (machine.power_W / 1e6 * 24)))
        ns    = np.unique(np.r_[np.geomspace(1, limit, 360).astype(int), optimize(df, machine)['N'], limit])
        curves[name] = pd.DataFrame([simulate(df, int(n), machine) for n in ns])

    table2 = pd.DataFrame(rows)
    table2.to_csv(OUT / 'table2.csv', index=False)

    # Sensibilità al costo unitario (dati per figura 1)
    costs = []
    for change in np.linspace(-.8, .8, 33):
        costs.append({'cost_change': change, **optimize(df, replace(m, cost_usd=m.cost_usd * (1 + change)))})
    costs = pd.DataFrame(costs)

    # --- Figura 1: sensibilità al costo delle macchine ---
    fig, ax = plt.subplots()
    for col, label in [('N', 'Numero ottimale'), ('investment_usd', 'Investimento'), ('profit_usd', 'Profitto')]:
        ax.plot(costs.cost_change * 100, (costs[col] / base[col] - 1) * 100, label=label)
    ax.set(
        xlabel='Variazione costo unitario (%)',
        ylabel='Variazione rispetto allo scenario base (%)',
        title='1. Sensibilità al costo delle macchine S9',
    )
    ax.legend()
    save(fig, 'figure1_machine_cost')

    # --- Figura 2: break-even prezzo vs hashrate ---
    fig, ax = plt.subplots()
    ax.scatter(df.price_btc_usd, df.hashrate_TH_s / 1e6, s=12, alpha=.55, label='Giorni 2018')
    prices = np.linspace(0, df.price_btc_usd.max() * 1.05, 100)
    for cf in [.2, .4, .6, .8, 1.]:
        critical = prices * m.hashrate_TH * 1800 * 365 * cf / m.cost_usd / 1e6
        ax.plot(prices, critical, label=f'CF {cf:.0%}')
    ax.set(
        xlabel='Prezzo BTC (USD)',
        ylabel='Hashrate rete (EH/s)',
        title='2. Soglie giornaliere di pareggio S9',
        ylim=(0, df.hashrate_TH_s.max() / 1e6 * 1.3),
    )
    ax.legend(ncol=2)
    save(fig, 'figure2_break_even')

    # --- Figura 3: capacity factor e profitto ---
    fig, ax = plt.subplots()
    for name, curve in curves.items():
        ax.plot(curve.capacity_factor * 100, curve.profit_usd / 1e6, label=name)
    ax.axhline(0, color='black', linewidth=.7)
    ax.set(
        xlabel='Capacity factor medio (%)',
        ylabel='Profitto annuo (milioni USD)',
        title='3. Utilizzo delle macchine e profitto',
    )
    ax.legend()
    save(fig, 'figure3_capacity_profit')

    # --- Figura 4: tradeoff CF / curtailment ---
    fig, ax = plt.subplots()
    curve = curves['S9']
    ax.plot(curve.capacity_factor * 100, curve.curtailment_usage * 100, label='CAISO 2018, modello giornaliero')
    # Energia costante: CF=1 finché la capacità è inferiore all'energia;
    # uso=1 quando la capacità è sufficiente. La frontiera è a L, non diagonale.
    ax.plot([0, 100, 100], [100, 100, 0], '--', color='#bd5131', label='Energia giornaliera costante (ideale continuo)')
    ax.set(
        xlabel='Capacity factor medio (%)',
        ylabel='Curtailment utilizzato (%)',
        title='4. Utilizzo flotta e recupero energetico',
        xlim=(0, 103),
        ylim=(0, 103),
    )
    ax.legend()
    save(fig, 'figure4_tradeoff')

    # --- Figura 7: curtailment mensile ---
    monthly = df.assign(month=pd.to_datetime(df.date).dt.month).groupby('month').curtailment_MWh.sum()
    fig, ax = plt.subplots()
    ax.bar(monthly.index, monthly / 1000, color='#227d89')
    ax.set(xlabel='Mese 2018', ylabel='Curtailment (GWh)', title='7. Disponibilità mensile CAISO', xticks=range(1, 13))
    save(fig, 'figure7_monthly')

    # Confronto con i valori pubblicati nel paper
    benchmark = {'N': 41539, 'BTC_mined': 5345, 'profit_usd': 18.9e6, 'ROR': .758, 'curtailment_usage': .6121}
    comparison = pd.DataFrame([
        {'metric': k, 'paper': v, 'reconstruction': base[k], 'difference_percent': (base[k] / v - 1) * 100}
        for k, v in benchmark.items()
    ])
    comparison.to_csv(OUT / 'paper_comparison.csv', index=False)

    # Invarianti fisiche ed economiche sui risultati prodotti
    for c in [table1, table2, *curves.values()]:
        assert c.capacity_factor.dropna().between(0, 1 + 1e-12).all()
        assert c.curtailment_usage.dropna().between(0, 1 + 1e-12).all()
        assert np.allclose(c.revenue_usd - c.investment_usd, c.profit_usd)
    assert abs(table1.iloc[1].curtailment_usage - 1) < 1e-12

    summary = {
        'base_S9':              base,
        'total_curtailment_MWh': float(df.curtailment_MWh.sum()),
        'model':                'Ricostruzione indipendente; non replica numerica esatta degli autori',
    }
    (OUT / 'summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False))

    # Output terminale
    sep = '━' * 58
    r1, r2 = table1.iloc[0], table1.iloc[1]

    print(f'\n{sep}')
    print('  RISULTATI — Bitcoin Mining / Curtailment CAISO 2018')
    print(sep)

    print('\n  Scenari S9 (AntMiner S9 · $600/macchina)')
    print(f'  {"Scenario":<28} {"N":>8}  {"Profitto":>9}  {"ROR":>6}  {"Energia":>7}')
    print(f'  {"-"*28} {"-"*8}  {"-"*9}  {"-"*6}  {"-"*7}')
    print(f'  {"Massimo profitto":<28} {int(r1.N):>8,}  ${r1.profit_usd/1e6:>7.1f}M  {r1.ROR:>5.1%}  {r1.curtailment_usage:>6.1%}')
    print(f'  {"Consumo totale curtailment":<28} {int(r2.N):>8,}  ${r2.profit_usd/1e6:>7.1f}M  {r2.ROR:>5.1%}  {r2.curtailment_usage:>6.1%}')

    print('\n  Confronto hardware — scenario ottimale')
    print(f'  {"Modello":<8} {"N ottimale":>10}  {"Profitto":>9}  {"ROR":>6}  {"Energia":>7}')
    print(f'  {"-"*8} {"-"*10}  {"-"*9}  {"-"*6}  {"-"*7}')
    for _, row in table2.iterrows():
        tag = ' ★' if row.machine == 'S9' else '  '
        print(f'  {row.machine+tag:<8} {int(row.N):>10,}  ${row.profit_usd/1e6:>7.1f}M  {row.ROR:>5.1%}  {row.curtailment_usage:>6.1%}')

    print(f'\n  Curtailment totale 2018: {df.curtailment_MWh.sum()/1e3:.0f} GWh')
    print(f'  Output: results/figure[1-4,7].png  |  table1.csv  table2.csv  paper_comparison.csv')
    print(f'{sep}\n')


if __name__ == '__main__':
    main()
