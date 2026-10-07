import os,re
from x402.http import FacilitatorConfig, HTTPFacilitatorClient, PaymentOption
from x402.http.middleware.fastapi import PaymentMiddlewareASGI
from x402.http.types import RouteConfig
from x402.mechanisms.evm.exact import ExactEvmServerScheme
from x402.server import x402ResourceServer

NETWORK='eip155:84532'
def install(app):
    recipient=os.getenv('X402_PAY_TO','')
    if not re.fullmatch(r'0x[0-9a-fA-F]{40}',recipient) or int(recipient,16)==0:
        raise RuntimeError('valid nonzero receiving address required')
    if len(bytes.fromhex(os.getenv('RECEIPT_KEY_HEX','')))!=32:
        raise RuntimeError('32-byte receipt signing key required')
    facilitator=HTTPFacilitatorClient(FacilitatorConfig(url='https://x402.org/facilitator'))
    server=x402ResourceServer(facilitator)
    server.register(NETWORK,ExactEvmServerScheme())
    routes={'POST /api/validate':RouteConfig(accepts=[PaymentOption(scheme='exact',pay_to=recipient,price='$0.01',network=NETWORK)],mime_type='application/json',description='Bounded JSON/schema validation report')}
    app.add_middleware(PaymentMiddlewareASGI,routes=routes,server=server)
