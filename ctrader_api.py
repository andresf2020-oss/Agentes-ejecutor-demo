"""Cliente mínimo de cTrader Open API (JSON por WebSocket, puerto 5036). Llaves por variables de entorno (secretos del repo)."""
import json
import os
import uuid

import websocket

HOST = 'wss://demo.ctraderapi.com:5036'  # SOLO demo: este repositorio nunca se conecta al servidor real


class Cliente:
    def __init__(self):
        self.ws = websocket.create_connection(HOST, timeout=30)
        self.k = {n: os.environ[n] for n in ('CTRADER_CLIENT_ID', 'CTRADER_SECRET', 'CTRADER_ACCESS_TOKEN')}

    def pedir(self, tipo, payload, espera=None):
        mid = uuid.uuid4().hex[:12]
        self.ws.send(json.dumps({'clientMsgId': mid, 'payloadType': tipo, 'payload': payload}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get('clientMsgId') == mid or (espera and m.get('payloadType') == espera):
                if m.get('payloadType') in (2142, 50):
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
