"""Solo lectura: busca los símbolos del sistema en cTrader y guarda sus detalles (id, lote, volumen mínimo/paso, dígitos)."""
import json
from ctrader_api import Cliente

NUESTROS = ['EURUSD', 'GBPUSD', 'AUDUSD', 'NZDUSD', 'USDCAD', 'USDCHF', 'USDJPY', 'EURGBP', 'EURAUD', 'EURNZD', 'EURCAD', 'EURCHF',
            'EURJPY', 'GBPAUD', 'GBPNZD', 'GBPCAD', 'GBPCHF', 'GBPJPY', 'AUDNZD', 'AUDCAD', 'AUDCHF', 'AUDJPY', 'NZDCAD', 'NZDCHF',
            'NZDJPY', 'CADCHF', 'CADJPY', 'CHFJPY', 'XAUUSD', 'XAGUSD', 'Copper', 'XPTUSD', 'SpotCrude', 'SpotBrent', 'NatGas',
            'US500', 'NAS100', 'US30', 'GER40', 'BTCUSD', 'ETHUSD']


def main():
    c = Cliente()
    try:
        c.app()
        cid = [a for a in c.cuentas() if not a.get('isLive')][0]['ctidTraderAccountId']
        c.entrar(cid)
        s = c.pedir(2114, {'ctidTraderAccountId': cid}).get('symbol', [])
        nombre = {x.get('symbolName', ''): x['symbolId'] for x in s}
        norm = {k.replace(' ', '').replace('.', '').upper(): k for k in nombre}
        mapa, falta = {}, []
        for n in NUESTROS:
            k = nombre.get(n) and n or norm.get(n.upper())
            if k:
                mapa[n] = {'nombre_ct': k, 'id': nombre[k]}
            else:
                falta.append(n)
        det = c.pedir(2116, {'ctidTraderAccountId': cid, 'symbolId': [v['id'] for v in mapa.values()]}).get('symbol', [])
        por_id = {d['symbolId']: d for d in det}
        for n, v in mapa.items():
            d = por_id.get(v['id'], {})
            v.update({k: d.get(k) for k in ('digits', 'pipPosition', 'lotSize', 'minVolume', 'maxVolume', 'stepVolume',
                                              'swapLong', 'swapShort', 'swapCalculationType', 'measurementUnits')})
        json.dump(mapa, open('simbolos.json', 'w'), indent=1, ensure_ascii=False)
        print('encontrados', len(mapa), 'faltan', falta)
        parecidos = [k for k in nombre if any(f.upper()[:3] in k.upper() for f in falta)][:40]
        print('nombres parecidos a los que faltan:', parecidos)
        t = c.pedir(2121, {'ctidTraderAccountId': cid}).get('trader', {})
        print('moneda depósito id:', t.get('depositAssetId'), 'apalancamiento:', t.get('leverageInCents'))
    finally:
        c.cerrar()


if __name__ == '__main__':
    main()
