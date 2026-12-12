"""Historia de velas de 1 hora desde Dukascopy (gratis, desde 2003) para backtests (fase 2, 3 dic 2026).

Uso: python3 -I dukascopy.py [--desde 2014] [PAR ...]
  Sin pares, baja los 28 pares + oro y plata. Guarda /mnt/project-files/datos/velas/h1/<PAR>.parquet
  con columnas t (UTC), o, h, l, c, v. Reanuda donde quedó (no vuelve a bajar meses que ya tiene).
  Solo meses completos: el mes en curso lo dan las velas de Yahoo (agente_tecnico/velas.py).

Notas verificadas 3 dic 2026:
  - Archivo mensual: datafeed/<PAR>/<AÑO>/<MES 00-11>/BID_candles_hour_1.bi5 (LZMA, registros de 24 bytes:
    segundos desde inicio de mes, apertura, cierre, mínimo, máximo como enteros, volumen float).
  - Precio = entero / 10^decimales (5 en pares normales, 3 en pares con JPY y en el oro, 3 en la plata).
  - Dukascopy corta conexiones si se piden muchas seguidas: pausa entre pedidos y reintentos.
  - Precios BID (sin spread); el backtest debe sumar el spread.
"""
import argparse
import io
import lzma
import os
import struct
import sys
import time
import urllib.request
from datetime import datetime, timezone

import pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))
SALIDA = os.environ.get('SALIDA_H1', os.path.join(AQUI, 'velas', 'h1'))
PARES = ['EURUSD', 'GBPUSD', 'AUDUSD', 'NZDUSD', 'USDJPY', 'USDCHF', 'USDCAD',
         'EURGBP', 'EURJPY', 'EURCHF', 'EURAUD', 'EURNZD', 'EURCAD',
         'GBPJPY', 'GBPCHF', 'GBPAUD', 'GBPNZD', 'GBPCAD',
         'AUDJPY', 'AUDCHF', 'AUDNZD', 'AUDCAD', 'NZDJPY', 'NZDCHF', 'NZDCAD',
         'CADJPY', 'CADCHF', 'CHFJPY', 'XAUUSD', 'XAGUSD']
PAUSA = 1.5


def decimales(par):
    return 3 if par.endswith('JPY') or par in ('XAUUSD', 'XAGUSD') else 5


def bajar_mes(par, anio, mes):
    url = f'https://datafeed.dukascopy.com/datafeed/{par}/{anio}/{mes - 1:02d}/BID_candles_hour_1.bi5'
    for intento in range(6):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            datos = urllib.request.urlopen(req, timeout=40).read()
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return []
            time.sleep(5 * (intento + 1))
        except Exception:
            time.sleep(5 * (intento + 1))
    else:
        raise RuntimeError(f'sin respuesta: {par} {anio}-{mes:02d}')
    if not datos:
        return []
    crudo = lzma.decompress(datos)
    base = datetime(anio, mes, 1, tzinfo=timezone.utc).timestamp()
    div = 10 ** decimales(par)
    filas = []
    for i in range(len(crudo) // 24):
        s, o, c, l, h, v = struct.unpack('>5if', crudo[i * 24:(i + 1) * 24])
        if v <= 0:  # horas sin operaciones (fines de semana) vienen planas con volumen 0
            continue
        filas.append((base + s, o / div, h / div, l / div, c / div, v))
    return filas


def bajar_par(par, desde):
    ruta = os.path.join(SALIDA, f'{par}.parquet')
    previo = pd.read_parquet(ruta) if os.path.exists(ruta) else None
    hoy = datetime.now(timezone.utc)
    meses = [(a, m) for a in range(desde, hoy.year + 1) for m in range(1, 13) if (a, m) < (hoy.year, hoy.month)]
    if previo is not None and len(previo):
        tengo = {(t.year, t.month) for t in previo['t']}
        meses = [x for x in meses if x not in tengo]
    nuevas, error = [], None
    for a, m in meses:
        try:
            nuevas += bajar_mes(par, a, m)
        except Exception as e:  # guarda lo que ya bajó y se reanuda en la próxima corrida
            error = e
            break
        time.sleep(PAUSA)
    guardar(par, ruta, previo, nuevas)
    if error:
        raise error


def guardar(par, ruta, previo, nuevas):
    if not nuevas:
        print(f'{par}: al día')
        return
    df = pd.DataFrame(nuevas, columns=['t', 'o', 'h', 'l', 'c', 'v'])
    df['t'] = pd.to_datetime(df['t'], unit='s', utc=True)
    if previo is not None:
        df = pd.concat([previo, df])
    df = df.drop_duplicates('t').sort_values('t').reset_index(drop=True)
    os.makedirs(SALIDA, exist_ok=True)
    df.to_parquet(ruta + '.tmp', index=False)
    os.replace(ruta + '.tmp', ruta)
    print(f'{par}: {len(nuevas)} velas nuevas, total {len(df)} ({df.t.min():%Y-%m} a {df.t.max():%Y-%m})', flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--desde', type=int, default=2014)
    p.add_argument('pares', nargs='*')
    a = p.parse_args()
    for par in (a.pares or PARES):
        try:
            bajar_par(par.upper(), a.desde)
        except Exception as e:  # sigue con el siguiente par; al reintentar reanuda
            print(f'{par}: ERROR {e}', file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()
