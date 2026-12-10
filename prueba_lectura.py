"""Prueba de SOLO LECTURA: autentica la app, lista cuentas, entra a la demo y lee saldo y posiciones. No envía órdenes."""
from ctrader_api import Cliente


def main():
    c = Cliente()
    try:
        c.app()
        print('1) app autenticada OK')
        cs = c.cuentas()
        print(f'2) cuentas del token: {len(cs)}')
        for a in cs:
            print(f'   - cuenta …{str(a.get("ctidTraderAccountId"))[-3:]}  demo={not a.get("isLive")}  bróker={a.get("brokerTitleShort")}')
        demo = [a for a in cs if not a.get('isLive')]
        if not demo:
            print('   sin cuentas demo'); return
        cid = demo[0]['ctidTraderAccountId']
        c.entrar(cid)
        print('3) cuenta demo autenticada OK')
        t = c.pedir(2121, {'ctidTraderAccountId': cid}).get('trader', {})
        md = t.get('moneyDigits', 2)
        print(f'4) saldo demo: {t.get("balance", 0) / 10 ** md:,.2f}')
        r = c.pedir(2124, {'ctidTraderAccountId': cid})
        print(f'5) posiciones abiertas: {len(r.get("position", []))}, órdenes pendientes: {len(r.get("order", []))}')
        s = c.pedir(2114, {'ctidTraderAccountId': cid}).get('symbol', [])
        print(f'6) símbolos disponibles: {len(s)}')
    finally:
        c.cerrar()


if __name__ == '__main__':
    main()
