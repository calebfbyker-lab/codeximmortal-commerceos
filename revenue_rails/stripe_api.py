import os
from contextlib import asynccontextmanager
import stripe
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from revenue_rails.ledger import Ledger

stripe.api_key = os.getenv('STRIPE_SECRET_KEY', '')
WEBHOOK_SECRET = os.getenv('STRIPE_WEBHOOK_SECRET', '')

ledger = Ledger(os.getenv('REVENUE_PG_DSN', ''), os.getenv('COMMERCEOS_DB') or None)

@asynccontextmanager
async def lifespan(app):
    await ledger.start()
    yield
    await ledger.stop()

app = FastAPI(title='Revenue rails', version='0.1.0', lifespan=lifespan)

class CheckoutIn(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    offer_id: str = Field(min_length=1, max_length=64)
    account_id: str = Field(min_length=36, max_length=36)
    amount_cents: int = Field(gt=0, le=10**9)

@app.post('/v1/checkout/stripe')
async def create_checkout(body: CheckoutIn):
    try:
        session = stripe.checkout.Session.create(
            mode='payment',
            line_items=[{'price_data': {
                'currency': 'usd',
                'unit_amount': body.amount_cents,
                'product_data': {'name': body.offer_id}}, 'quantity': 1}],
            metadata={'offer_id': body.offer_id, 'account_id': body.account_id},
            payment_intent_data={'metadata': {
                'offer_id': body.offer_id, 'account_id': body.account_id}},
            success_url=os.getenv('CHECKOUT_SUCCESS_URL', 'https://example.test/success'),
            cancel_url=os.getenv('CHECKOUT_CANCEL_URL', 'https://example.test/cancel'))
    except stripe.error.StripeError as e:
        raise HTTPException(502, f'stripe error: {e}')
    return {'checkout_url': session.url, 'session_id': session.id}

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
        account_id = meta.get('account_id')
        amount = obj.get('amount_total') or obj.get('amount_received') or obj.get('amount')
        currency = (obj.get('currency') or '').lower()
        if account_id and amount and currency == 'usd':
            result = await ledger.credit_payment(
                rail='stripe',
                provider_ref=obj.get('payment_intent') or obj['id'],
                account_id=account_id,
                order_id=meta.get('order_id'),
                asset='USD', chain_id=0, amount_base=amount)
            return {'received': True, **result}
    return {'received': True}

@app.get('/health')
async def health():
    return {'status': 'ok', 'rails': ['stripe'], 'live_execution': False}
