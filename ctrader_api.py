"""Cliente mínimo de cTrader Open API (JSON por WebSocket, puerto 5036). Llaves por variables de entorno (secretos del repo)."""
import base64
import hashlib
import json
import os
import time
import urllib.parse
import urllib.request
import uuid

import websocket

HOST = 'wss://demo.ctraderapi.com:5036'  # SOLO demo: este repositorio nunca se conecta al servidor real


class Cliente:
    def __init__(self):
        self.ws = websocket.create_connection(HOST, timeout=30)
        self.spots = []
        self.k = {n: os.environ.get(n, '') for n in ('CTRADER_CLIENT_ID', 'CTRADER_SECRET', 'CTRADER_ACCESS_TOKEN')}
        t = leer_tokens()
        if t:
            if t['expira'] - time.time() < 7 * 86400:
                t = refrescar(t)
            self.k['CTRADER_ACCESS_TOKEN'] = t['access']

    def pedir(self, tipo, payload, espera=None):
        """Si cTrader responde "rate limited" (no hizo nada), espera y repite hasta 4 veces (15 dic: muchas órdenes juntas)."""
        for intento in range(5):
            try:
                return self._pedir(tipo, payload, espera)
            except RuntimeError as e:
                info = e.args[0] if e.args and isinstance(e.args[0], dict) else {}
                if intento == 4 or 'rate limit' not in str(info.get('description', '')).lower():
                    raise
                time.sleep(float(info.get('retryAfter', 1)) + 0.5)

    def _pedir(self, tipo, payload, espera=None):
        mid = uuid.uuid4().hex[:12]
        self.ws.send(json.dumps({'clientMsgId': mid, 'payloadType': tipo, 'payload': payload}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get('payloadType') == 2131:  # precios que llegan mientras se espera otra respuesta
                self.spots.append(m.get('payload', {}))
            if m.get('clientMsgId') == mid or (espera and m.get('payloadType') == espera):
                if m.get('payloadType') in (2142, 2132, 50):
                    raise RuntimeError(m.get('payload'))
                return m.get('payload', {})

    def app(self):
        return self.pedir(2100, {'clientId': self.k['CTRADER_CLIENT_ID'], 'clientSecret': self.k['CTRADER_SECRET']})

    def cuentas(self):
        return self.pedir(2149, {'accessToken': self.k['CTRADER_ACCESS_TOKEN']}).get('ctidTraderAccount', [])

    def entrar(self, cuenta):
        return self.pedir(2102, {'ctidTraderAccountId': cuenta, 'accessToken': self.k['CTRADER_ACCESS_TOKEN']})

    def cerrar(self):
        self.ws.close()


# Tokens: tokens.enc va cifrado con una clave derivada de CTRADER_SECRET (secreto del repo); se renueva solo cuando
# faltan menos de 7 días y el workflow sube el archivo nuevo. Así nadie tiene que volver a pegar el token cada mes.
ARCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tokens.enc')


def _f():
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(os.environ['CTRADER_SECRET'].encode()).digest()))


def leer_tokens():
    if not os.path.exists(ARCH):
        return None
    return json.loads(_f().decrypt(open(ARCH, 'rb').read()))


def refrescar(t):
    q = urllib.parse.urlencode({'grant_type': 'refresh_token', 'refresh_token': t['refresh'],
                                'client_id': os.environ['CTRADER_CLIENT_ID'], 'client_secret': os.environ['CTRADER_SECRET']})
    d = json.load(urllib.request.urlopen(f'https://openapi.ctrader.com/apps/token?{q}', timeout=30))
    if not d.get('accessToken'):
        raise RuntimeError(f"no se pudo renovar el token: {d.get('errorCode')} {d.get('description')}")
    t = {'access': d['accessToken'], 'refresh': d['refreshToken'], 'expira': int(time.time()) + int(d['expiresIn'])}
    open(ARCH, 'wb').write(_f().encrypt(json.dumps(t).encode()))
    print('token renovado')
    return t
