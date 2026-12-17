"""Velas diarias de Pepperstone desde cTrader (17 dic 2026, Andrés aprobó: no depender del PC para los precios).

Solo lectura. Por cada símbolo de simbolos.json baja las velas D1 de los últimos DIAS días y las guarda en
velas_ctrader/<SIMBOLO>_D1.csv con el mismo formato que la lectura MT5 del PC (time,open,high,low,close,tick_volume,spread).
Con --chequeo además arma el día con velas H1 (cierre 5 PM Nueva York) para comparar con la D1 de cTrader.
Uso: python velas.py [--chequeo]
"""
import csv
import json
import os
import sys
import time
from datetime import datetime, timezone

from ctrader_api import Cliente

BASE = os.path.dirname(os.path.abspath(__file__))
SIM = json.load(open(os.path.join(BASE, 'simbolos.json')))
OUT = os.path.join(BASE, 'velas_ctrader')
DIAS = 400
P = 100000


def barras(c, cid, sid, periodo, desde):
    r = c.pedir(2137, {'ctidTraderAccountId': cid, 'symbolId': sid, 'period': periodo,
                       'fromTimestamp': int(desde * 1000), 'toTimestamp': int(time.time() * 1000)})
    out = []
    for b in r.get('trendbar', []):
        lo = b['low']
        out.append((datetime.fromtimestamp(b['utcTimestampInMinutes'] * 60, timezone.utc), (lo + b.get('deltaOpen', 0)) / P,
                    (lo + b.get('deltaHigh', 0)) / P, lo / P, (lo + b.get('deltaClose', 0)) / P, b.get('volume', 0)))
    return out


def main():
    chequeo = '--chequeo' in sys.argv
    os.makedirs(OUT, exist_ok=True)
    c = Cliente()
    try:
        c.app()
        demo = [a for a in c.cuentas() if not a.get('isLive')]
        cid = demo[0]['ctidTraderAccountId']
        c.entrar(cid)
        for k, v in SIM.items():
            try:
                d1 = barras(c, cid, v['id'], 12, time.time() - DIAS * 86400)
            except Exception as e:
                print('sin D1', k, e)
                continue
            dig = v.get('digits') or 5
            with open(os.path.join(OUT, f'{k}_D1.csv'), 'w', newline='') as fh:
                w = csv.writer(fh)
                w.writerow(['time', 'open', 'high', 'low', 'close', 'tick_volume', 'spread'])
                for t, o, h, l, cl, vo in d1:
                    w.writerow([t.strftime('%Y-%m-%d %H:%M:%S+00:00'), round(o, dig), round(h, dig), round(l, dig), round(cl, dig), vo, 0])
            print(k, len(d1), 'velas D1; última', d1[-1][0] if d1 else None, d1[-1][1:5] if d1 else '')
            if chequeo and k in ('EURUSD', 'XAUUSD', 'US500', 'BTCUSD', 'SpotCrude', 'GER40'):
                h1 = barras(c, cid, v['id'], 9, time.time() - 8 * 86400)
                print('  H1 (hora UTC, cierre):', [(t.strftime('%m-%d %H'), round(cl, dig)) for t, o, h, l, cl, vo in h1 if t.hour in (21, 22, 23, 0)][-12:])
                print('  D1 últimas:', [(t.strftime('%m-%d %H:%M'), round(cl, dig)) for t, o, h, l, cl, vo in d1[-6:]])
            time.sleep(0.3)
    finally:
        c.cerrar()


if __name__ == '__main__':
    main()
