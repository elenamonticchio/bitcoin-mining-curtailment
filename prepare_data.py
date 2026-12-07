"""Normalizza gli archivi ufficiali, senza calibrazione sui risultati del paper."""
from pathlib import Path
from datetime import datetime, timezone
import argparse
import hashlib
import json
import numpy as np
import pandas as pd
import openpyxl
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parent

SOURCES = {
    'caiso_2018.xlsx':  'https://www.caiso.com/documents/productionandcurtailmentsdata_2018.xlsx',
    'market-price.json': 'https://api.blockchain.info/charts/market-price?timespan=365days&start=2018-01-01&format=json&sampled=false',
    'hash-rate.json':    'https://api.blockchain.info/charts/hash-rate?timespan=365days&start=2018-01-01&format=json&sampled=false',
}


def main(download=False):
    raw = ROOT / 'data/raw'
    raw.mkdir(parents=True, exist_ok=True)

    # Scarica gli archivi originali se richiesto o mancanti
    for name, url in SOURCES.items():
        path = raw / name
        if download or not path.exists():
            with urlopen(url, timeout=120) as response:
                path.write_bytes(response.read())

    # --- Curtailment CAISO ---
    w = openpyxl.load_workbook(raw / 'caiso_2018.xlsx', read_only=True, data_only=True)
    readme = w['Read_me']['A1'].value
    (raw / 'caiso_readme.txt').write_text(readme)

    rows = []
    for d, h, i, wind, solar in list(w['Curtailments'].values)[1:]:
        if d is None:
            continue
        if d.year != 2018:
            raise ValueError('Anno CAISO inatteso')
        rows.append((d.strftime('%Y-%m-%d'), int(h), int(i), float(wind or 0), float(solar or 0)))

    ints = pd.DataFrame(rows, columns=['date', 'hour', 'interval', 'wind_MW', 'solar_MW'])

    if ints.duplicated(['date', 'hour', 'interval']).any():
        raise ValueError('Intervalli duplicati')
    if not ints.hour.between(1, 25).all() or not ints.interval.between(1, 12).all():
        raise ValueError('Indice temporale non valido')
    if not np.isfinite(ints[['wind_MW', 'solar_MW']]).all().all() or (ints[['wind_MW', 'solar_MW']] < 0).any().any():
        raise ValueError('Potenza non valida')

    ints['power_MW'] = ints.wind_MW + ints.solar_MW
    dates = pd.Index(pd.date_range('2018-01-01', '2018-12-31').strftime('%Y-%m-%d'), name='date')

    # Read_me: sono elencati soltanto gli intervalli con curtailment osservato.
    daily = (
        ints.groupby('date').power_MW.sum() / 12
    ).reindex(dates, fill_value=0).rename('curtailment_MWh').to_frame()

    daily.to_csv(ROOT / 'data/curtailment_2018.csv')

    # --- Prezzo BTC e hashrate di rete ---
    for name, column, unit in [
        ('market-price', 'price_btc_usd', 'USD'),
        ('hash-rate',    'hashrate_TH_s', 'Hash Rate TH/s'),
    ]:
        obj = json.loads((raw / (name + '.json')).read_text())

        if obj.get('unit') != unit:
            raise ValueError(f'Unità inattesa: {obj.get("unit")}')

        series = pd.Series(
            {datetime.fromtimestamp(v['x'], timezone.utc).strftime('%Y-%m-%d'): v['y']
             for v in obj['values']},
            name=column,
        )

        if len(series) != len(obj['values']):
            raise ValueError('Date Bitcoin duplicate')

        series = series.reindex(dates)

        if series.isna().any() or not np.isfinite(series).all() or (series <= 0).any():
            raise ValueError('Dati Bitcoin mancanti o non positivi')

        series.to_csv(ROOT / 'data' / f'{name}_2018.csv')
        daily[column] = series

    daily.to_csv(ROOT / 'data/daily_2018.csv')

    # --- Provenance ---
    audit = {
        'prepared_at_utc':    datetime.now(timezone.utc).isoformat(),
        'days':               len(daily),
        'intervals_observed': len(ints),
        'curtailment_MWh':    float(daily.curtailment_MWh.sum()),
        'zero_days':          int((daily.curtailment_MWh == 0).sum()),
        'missing_data_policy': (
            'CAISO: zero per intervalli non elencati secondo Read_me; '
            'Bitcoin: errore, nessuna interpolazione.'
        ),
        'date_alignment': (
            'Data CAISO locale con data giornaliera UTC Blockchain.com; '
            'convenzione del modello giornaliero, non sincronizzazione intraday del mercato.'
        ),
        'sources': [
            {'file': name, 'url': url, 'sha256': hashlib.sha256((raw / name).read_bytes()).hexdigest()}
            for name, url in SOURCES.items()
        ],
    }

    (ROOT / 'data/provenance.json').write_text(json.dumps(audit, indent=2))
    print(json.dumps({k: v for k, v in audit.items() if k != 'sources'}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--download', action='store_true', help='Riscarica e sostituisce gli archivi locali')
    main(parser.parse_args().download)
