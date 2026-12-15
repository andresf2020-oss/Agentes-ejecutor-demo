"""Ejecutor de señales DEMO en cTrader (corre en GitHub Actions; 10 dic 2026, Andrés eligió GitHub Actions).

Lee ordenes/ordenes_demo.json y ordenes/ordenes_cartera.json (los sube la nube a las 5:41 PM Bogotá) y abre cada orden a mercado en la cuenta DEMO de
cTrader con su stop y objetivo. Protecciones (iguales al ejecutor de MT5):
  - solo se conecta al servidor DEMO (demo.ctraderapi.com) y solo usa cuentas con isLive = false;
  - órdenes de los últimos 3 días, nunca la misma dos veces (resultados/ejecutadas.csv); "lejos" se reintenta;
  - no abre si el precio está a más de 0,3 ATR de la entrada, ni si ya tocó stop u objetivo desde la señal ("vencida");
  - lote = riesgo % del SALDO REAL de la cuenta / pérdida por unidad hasta el stop (redondeo hacia abajo); si el mínimo
    arriesga más de 1,5 veces lo previsto, no abre;
  - etiqueta de la orden ("demo990901" señales; "demo990902" cartera de 17 sistemas) y comentario con el id. Nunca cierra ni modifica posiciones.
Siempre escribe resultados/posiciones.csv (posiciones abiertas, a mano o del ejecutor) para los avisos de Telegram.
Uso: python ejecutar.py [--probar]
"""
import csv
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

from ctrader_api import Cliente

BASE = os.path.dirname(os.path.abspath(__file__))
ORD = os.path.join(BASE, 'ordenes', 'ordenes_demo.json')
ORD_C = os.path.join(BASE, 'ordenes', 'ordenes_cartera.json')  # cartera de 17 sistemas (15 dic), etiqueta demo990902
EJE = os.path.join(BASE, 'resultados', 'ejecutadas.csv')
POS = os.path.join(BASE, 'resultados', 'posiciones.csv')
POS_C = os.path.join(BASE, 'resultados', 'posiciones_cartera.csv')
SIM = json.load(open(os.path.join(BASE, 'simbolos.json')))
TOL = 0.3
PROBAR = '--probar' in sys.argv
P = 100000  # cTrader manda precios en 1/100000
CAMPOS = ['hora_utc', 'id', 'simbolo', 'dir', 'estado', 'lote', 'precio', 'stop', 'objetivo', 'riesgo_usd', 'ticket', 'detalle']


def anotar(f):
    os.makedirs(os.path.dirname(EJE), exist_ok=True)
    nuevo = not os.path.exists(EJE)
    with open(EJE, 'a', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=CAMPOS)
        if nuevo:
            w.writeheader()
        w.writerow({'hora_utc': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S'), **f})
    print(f)


def hechas():
    if not os.path.exists(EJE):
        return set()
    return {r['id'] for r in csv.DictReader(open(EJE, encoding='utf-8')) if r['estado'] in ('abierta', 'vencida', 'lote_grande')}


def precios(c, cid, ids):
    """bid/ask por símbolo: eventos de precio (hasta 30 s) y, si falta, el cierre de la última vela de 1 minuto."""
    c.spots.clear()
    c.pedir(2127, {'ctidTraderAccountId': cid, 'symbolId': ids})
    out = {}

    def tomar(p):
        q = out.setdefault(p['symbolId'], {})
        for k in ('bid', 'ask'):
            if k in p:
                q[k] = p[k] / P

    for p in c.spots:
        tomar(p)
    fin = time.time() + 30
    while time.time() < fin and sum(1 for v in out.values() if 'bid' in v and 'ask' in v) < len(ids):
        try:
            m = json.loads(c.ws.recv())
        except Exception:
            break
        if m.get('payloadType') == 2131:
            tomar(m['payload'])
    for sid in ids:
        q = out.get(sid, {})
        if 'bid' in q and 'ask' in q:
            continue
        try:
            r = c.pedir(2137, {'ctidTraderAccountId': cid, 'symbolId': sid, 'period': 1,
                               'fromTimestamp': int((time.time() - 3 * 3600) * 1000), 'toTimestamp': int(time.time() * 1000)})
            b = r.get('trendbar', [])
            if b:
                cierre = (b[-1]['low'] + b[-1].get('deltaClose', 0)) / P
                out[sid] = {'bid': q.get('bid', cierre), 'ask': q.get('ask', cierre)}
                print('precio por vela M1', sid, cierre)
        except Exception as e:
            print('sin vela M1', sid, e)
    return {k: v for k, v in out.items() if 'bid' in v and 'ask' in v}


def extremos(c, cid, sid, desde):
    try:
        r = c.pedir(2137, {'ctidTraderAccountId': cid, 'symbolId': sid, 'period': 9,
                           'fromTimestamp': int(desde.timestamp() * 1000), 'toTimestamp': int(time.time() * 1000)})
        b = r.get('trendbar', [])
        if not b:
            return None
        lo = min(x['low'] for x in b) / P
        hi = max(x['low'] + x.get('deltaHigh', 0) for x in b) / P
        return hi, lo
    except Exception as e:
        print('sin velas H1', e)
        return None


def posiciones(c, cid, fpos=POS):
    r = c.pedir(2124, {'ctidTraderAccountId': cid})
    nombre = {v['id']: k for k, v in SIM.items()}
    os.makedirs(os.path.dirname(fpos), exist_ok=True)
    with open(fpos, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['simbolo', 'dir', 'lote', 'precio', 'sl', 'tp', 'etiqueta', 'hora_utc'])
        for p in r.get('position', []):
            t = p.get('tradeData', {})
            k = nombre.get(t.get('symbolId'), str(t.get('symbolId')))
            lot = t.get('volume', 0) / SIM[k]['lotSize'] if k in SIM else ''
            w.writerow([k, 1 if t.get('tradeSide') in (1, 'BUY') else -1, lot, p.get('price'), p.get('stopLoss'), p.get('takeProfit'),
                        t.get('label', ''), datetime.fromtimestamp(t.get('openTimestamp', 0) / 1000, timezone.utc).strftime('%Y-%m-%d %H:%M')])
    print('posiciones abiertas:', len(r.get('position', [])))


CUENTA_SENALES = 49893528  # ctidTraderAccountId de la demo de 10.000 (señales de siempre); 15 dic: se fija para no
#                            mezclarla con la demo nueva de la cartera
CUENTA_C = os.path.join(BASE, 'cuenta_cartera.txt')  # número (login o ctid) de la demo de 100.000 de la cartera


def elegir(demo, clave):
    for a in demo:
        if str(clave) in (str(a.get('ctidTraderAccountId')), str(a.get('traderLogin'))):
            return a['ctidTraderAccountId']
    return None


def main():
    c = Cliente()
    try:
        c.app()
        demo = [a for a in c.cuentas() if not a.get('isLive')]
        print('cuentas demo autorizadas:', [(a.get('ctidTraderAccountId'), a.get('traderLogin')) for a in demo])
        if not demo:
            print('sin cuenta demo: no se hace nada')
            return
        cid_s = elegir(demo, CUENTA_SENALES) or demo[0]['ctidTraderAccountId']
        trabajos = [(cid_s, [ORD], POS)]
        clave_c = open(CUENTA_C).read().strip() if os.path.exists(CUENTA_C) else ''
        if clave_c:
            cid_c = elegir(demo, clave_c)
            if cid_c and cid_c != cid_s:
                trabajos.append((cid_c, [ORD_C], POS_C))
            elif cid_c:  # misma cuenta para las dos (se distinguen por etiqueta)
                trabajos[0][1].append(ORD_C)
            else:
                print('la cuenta de la cartera', clave_c, 'no está autorizada en el token: la cartera va a la de señales')
                trabajos[0][1].append(ORD_C)
        else:
            trabajos[0][1].append(ORD_C)
        for cid, rutas, fpos in trabajos:
            procesar(c, cid, rutas, fpos)
    finally:
        c.cerrar()


def procesar(c, cid, rutas, fpos):
    if True:
        c.entrar(cid)
        t = c.pedir(2121, {'ctidTraderAccountId': cid}).get('trader', {})
        saldo = t.get('balance', 0) / 10 ** t.get('moneyDigits', 2)
        print(f'cuenta {cid}: saldo demo {saldo:,.2f}')
        hoy = (datetime.now(timezone.utc) - timedelta(hours=5)).date()
        for ruta in rutas:
            o = json.load(open(ruta, encoding='utf-8')) if os.path.exists(ruta) else {'vela': '', 'ordenes': []}
            vela = o.get('vela') or ''
            ok = vela and (hoy - datetime.strptime(vela, '%Y-%m-%d').date()).days <= 3 and o.get('ordenes')
            if not ok:
                print('sin órdenes vigentes', os.path.basename(ruta), vela)
                continue
            ya = hechas()
            pend = [x for x in o['ordenes'] if x['id'] not in ya and x['simbolo'] in SIM]
            px = precios(c, cid, sorted({SIM[x['simbolo']]['id'] for x in pend})) if pend else {}
            for x in pend:
                s, d, info = x['simbolo'], int(x['dir']), SIM[x['simbolo']]
                base = {'id': x['id'], 'simbolo': s, 'dir': d, 'stop': x['stop'], 'objetivo': x['objetivo'], 'lote': '',
                        'precio': '', 'ticket': '', 'detalle': ''}
                q = px.get(info['id'])
                if not q:
                    anotar({**base, 'estado': 'error', 'riesgo_usd': '', 'detalle': 'sin precio'})
                    continue
                precio = q['ask'] if d > 0 else q['bid']
                base['precio'] = precio
                if abs(precio - x['entrada']) > TOL * x['atr']:
                    anotar({**base, 'estado': 'lejos', 'riesgo_usd': '', 'detalle': f'a {abs(precio - x["entrada"]) / x["atr"]:.2f} ATR'})
                    continue
                desde = datetime.strptime(vela, '%Y-%m-%d').replace(tzinfo=timezone.utc) + timedelta(hours=23)
                ex = extremos(c, cid, info['id'], desde)
                pasado = (d > 0 and not (x['stop'] < precio < x['objetivo'])) or (d < 0 and not (x['objetivo'] < precio < x['stop']))
                if ex:
                    hi, lo = ex
                    pasado |= (d > 0 and (lo <= x['stop'] or hi >= x['objetivo'])) or (d < 0 and (hi >= x['stop'] or lo <= x['objetivo']))
                if pasado:
                    anotar({**base, 'estado': 'vencida', 'riesgo_usd': '', 'detalle': 'ya tocó stop u objetivo'})
                    continue
                riesgo = saldo * x.get('pct', 0.005)
                por_unidad = abs(precio - x['stop']) * x.get('usd_por_moneda', 1.0)
                unidades_lote = info['lotSize'] / 100
                vol = int(riesgo / por_unidad * 100 / info['stepVolume']) * info['stepVolume']
                if vol < info['minVolume']:
                    if info['minVolume'] / 100 * por_unidad > 1.5 * riesgo:
                        anotar({**base, 'estado': 'lote_grande', 'riesgo_usd': round(riesgo), 'lote': info['minVolume'] / info['lotSize']})
                        continue
                    vol = info['minVolume']
                vol = min(vol, info['maxVolume'])
                lote = vol / info['lotSize']
                arriesga = vol / 100 * por_unidad
                base.update(lote=round(lote, 4), riesgo_usd=round(arriesga))
                if PROBAR:
                    anotar({**base, 'estado': 'probar', 'detalle': f'saldo {saldo:,.0f}'})
                    continue
                g = 10 ** (5 - info['digits'])
                rel = lambda v: int(round(abs(precio - v) * P / g)) * g  # noqa: E731
                try:
                    r = c.pedir(2106, {'ctidTraderAccountId': cid, 'symbolId': info['id'], 'orderType': 1, 'tradeSide': 1 if d > 0 else 2,
                                       'volume': int(vol), 'relativeStopLoss': rel(x['stop']), 'relativeTakeProfit': rel(x['objetivo']),
                                       'label': x.get('etiqueta', 'demo990901'), 'comment': x['id'][:100]}, espera=2126)
                    pos = r.get('position', {})
                    anotar({**base, 'estado': 'abierta', 'precio': pos.get('price') or precio, 'ticket': pos.get('positionId', ''),
                            'detalle': f'saldo {saldo:,.0f}'})
                except Exception as e:
                    anotar({**base, 'estado': 'error', 'detalle': str(e)[:200]})
                time.sleep(1)
        posiciones(c, cid, fpos)


if __name__ == '__main__':
    main()
