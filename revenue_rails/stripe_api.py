import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import stripe
from fastapi import FastAPI, HTTPException, Request, Depends
from pydantic import BaseModel, ConfigDict, Field
from revenue_rails.ledger import Ledger
from revenue_rails.customer import customer

stripe.api_key = os.getenv('STRIPE_SECRET_KEY', '')
WEBHOOK_SECRET = os.getenv('STRIPE_WEBHOOK_SECRET', '')
QUOTE_TTL_MINUTES = 15

ledger = Ledger(os.getenv('REVENUE_PG_DSN', ''), os.getenv('COMMERCEOS_DB') or None)

@asynccontextmanager
async def lifespan(app):
    await ledger.start()
    yield
    await ledger.stop()

app = FastAPI(title='Revenue rails', version='0.2.0', lifespan=lifespan)

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)

class CheckoutIn(Strict):
    offer_id: str = Field(min_length=1, max_length=64)

async def _account_for(conn, sub):
    return await conn.fetchval(
        """INSERT INTO accounts(external_subject) VALUES($1)
           ON CONFLICT (external_subject) DO UPDATE SET external_subject=EXCLUDED.external_subject
           RETURNING id""", sub)

@app.post('/v1/checkout/stripe')
async def create_checkout(body: CheckoutIn, sub=Depends(customer)):
    async with ledger.pool.acquire() as conn:
        offer = await conn.fetchrow(
            "SELECT * FROM offers WHERE id=$1 AND status='active' AND asset='USD'", body.offer_id)
        if not offer:
            raise HTTPException(404, 'offer not available')
        account_id = await _account_for(conn, sub)
        order_id = await conn.fetchval(
            """INSERT INTO orders(account_id,offer_id,rail,asset,chain_id,amount_base,status)
               VALUES($1,$2,'stripe','USD',0,$3,'awaiting_payment') RETURNING id""",
            account_id, body.offer_id, offer['amount_base'])
    try:
        session = stripe.checkout.Session.create(
            mode='payment',
            line_items=[{'price_data': {
                'currency': 'usd',
                'unit_amount': offer['amount_base'],
                'product_data': {'name': offer['name']}}, 'quantity': 1}],
            metadata={'order_id': str(order_id)},
            payment_intent_data={'metadata': {'order_id': str(order_id)}},
            success_url=os.getenv('CHECKOUT_SUCCESS_URL', 'https://example.test/success'),
            cancel_url=os.getenv('CHECKOUT_CANCEL_URL', 'https://example.test/cancel'))
    except stripe.error.StripeError as e:
        raise HTTPException(502, f'stripe error: {e}')
    return {'checkout_url': session.url, 'order_id': str(order_id),
            'amount_cents': offer['amount_base']}

@app.post('/v1/offers/{offer_id}/quote')
async def create_quote(offer_id: str, sub=Depends(customer)):
    default_chain = int(os.getenv('ONCHAIN_CHAIN_ID', '84532'))
    async with ledger.pool.acquire() as conn:
        offer = await conn.fetchrow(
            "SELECT * FROM offers WHERE id=$1 AND status='active'", offer_id)
        if not offer:
            raise HTTPException(404, 'offer not available')
        if offer['asset'] == 'USD':
            raise HTTPException(409, 'fiat offer: use /v1/checkout/stripe')
        if offer['asset'] == 'ETH' and not os.getenv('ETH_PRICE_SOURCE'):
            raise HTTPException(503, 'ETH price source not configured')
        chain = offer['chain_id'] if offer['chain_id'] != 0 else default_chain
        await conn.execute("UPDATE quotes SET status='expired' WHERE status='active' AND expires_at < now()")
        await conn.execute(
            """UPDATE orders SET status='expired' WHERE status='awaiting_payment'
               AND id IN (SELECT order_id FROM quotes WHERE status='expired')""")
        account_id = await _account_for(conn, sub)
        order_id = await conn.fetchval(
            """INSERT INTO orders(account_id,offer_id,rail,asset,chain_id,amount_base,status,quote_expires_at)
               VALUES($1,$2,'onchain',$3,$4,$5,'awaiting_payment',now() + make_interval(mins => $6))
               RETURNING id""",
            account_id, offer_id, offer['asset'], chain, offer['amount_base'], QUOTE_TTL_MINUTES)
        quote_id = await conn.fetchval(
            """INSERT INTO quotes(offer_id,order_id,asset,chain_id,amount_base,expires_at)
               VALUES($1,$2,$3,$4,$5,now() + make_interval(mins => $6)) RETURNING id""",
            offer_id, order_id, offer['asset'], chain, offer['amount_base'], QUOTE_TTL_MINUTES)
    return {'order_id': str(order_id), 'quote_id': str(quote_id),
            'asset': offer['asset'], 'chain_id': chain,
            'amount_base': offer['amount_base'],
            'expires_at': (datetime.now(timezone.utc) + timedelta(minutes=QUOTE_TTL_MINUTES)).isoformat(),
            'deposit_address': None,
            'note': 'address issuance pending custody configuration (architecture decision record)'}

@app.post('/v1/webhooks/stripe')
async def stripe_webhook(request: Request):
    payload = await request.body()
    signature = request.headers.get('stripe-signature', '')
    if not WEBHOOK_SECRET:
        raise HTTPException(503, 'webhook secret not configured')
    try:
        event = stripe.Webhook.construct_event(payload, signature, WEBHOOK_SECRET)
    except (ValueError, stripe.error.SignatureVerificationError):
        raise HTTPException(400, 'invalid signature')
    if event['type'] in ('checkout.session.completed', 'payment_intent.succeeded'):
        obj = event['data']['object']
        meta = obj.get('metadata') or {}
        amount = obj.get('amount_total') or obj.get('amount_received') or obj.get('amount')
        currency = (obj.get('currency') or '').lower()
        order_id = meta.get('order_id')
        if order_id and amount and currency == 'usd':
            async with ledger.pool.acquire() as conn:
                order = await conn.fetchrow("SELECT * FROM orders WHERE id=$1", order_id)
            if order and order['status'] in ('pending', 'awaiting_payment'):
                if amount != order['amount_base']:
                    return {'received': True, 'skipped': 'amount mismatch vs stored order'}
                result = await ledger.credit_payment(
                    rail='stripe',
                    provider_ref=obj.get('payment_intent') or obj['id'],
                    account_id=order['account_id'],
                    order_id=order['id'],
                    asset='USD', chain_id=0,
                    amount_base=order['amount_base'])
                return {'received': True, **result}
    return {'received': True}

@app.get('/health')
async def health():
    return {'status': 'ok', 'rails': ['stripe', 'onchain'], 'live_execution': False}
